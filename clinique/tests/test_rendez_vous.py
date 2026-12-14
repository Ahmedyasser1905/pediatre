"""Tests unitaires et de concurrence (SQLite WAL) pour RendezVous."""

import datetime
import multiprocessing
import tempfile
import threading
import unittest
from pathlib import Path

from database.db import configure_db, get_db
from database.migrations import apply_migrations
from exceptions import (
    ConflitDeMiseAJourError,
    CreneauIndisponibleError,
    EnfantNonAutoriseError,
    RendezVousError,
    RendezVousIntrouvableError,
    TransitionInvalideError,
)
from models.enfant import Enfant
from models.parent import Parent
from models.pediatre import Pediatre
from models.rendez_vous import RendezVous
from models.secretaire import Secretaire
from models.statut_rdv import StatutRDV
from repositories.enfant_repository import EnfantRepository
from repositories.notification_repository import NotificationRepository
from repositories.parent_repository import ParentRepository
from repositories.pediatre_repository import PediatreRepository
from repositories.rendez_vous_repository import RendezVousRepository
from repositories.secretaire_repository import SecretaireRepository
from services.enfant_service import EnfantService
from services.notification_service import NotificationService
from services.rendez_vous_service import RendezVousService


def _mp_book_worker(
    db_path: str,
    parent_id: int,
    enfant_id: int,
    pediatre_id: int,
    date_iso: str,
    heure_iso: str,
    barrier: object,
    result_queue: object,
) -> None:
    """Worker multiprocessing tentant de réserver exactement le même créneau."""
    db = configure_db(db_path)
    try:
        parent = ParentRepository(db).get_by_id(parent_id)
        enfant = EnfantRepository(db).get_by_id(enfant_id)
        pediatre = PediatreRepository(db).get_by_id(pediatre_id)
        service = RendezVousService(
            RendezVousRepository(db),
            NotificationService(NotificationRepository(db), db=db),
            db=db,
        )
        assert parent is not None and enfant is not None and pediatre is not None
        barrier.wait(timeout=10)  # type: ignore[attr-defined]
        service.prendre_rdv(
            parent=parent,
            enfant=enfant,
            pediatre=pediatre,
            date=datetime.date.fromisoformat(date_iso),
            heure=datetime.time.fromisoformat(heure_iso),
            motif="Concurrence MP",
        )
        result_queue.put("OK")  # type: ignore[attr-defined]
    except CreneauIndisponibleError:
        result_queue.put("CONFLICT")  # type: ignore[attr-defined]
    except Exception as exc:  # pragma: no cover
        result_queue.put(f"ERR:{type(exc).__name__}:{exc}")  # type: ignore[attr-defined]
    finally:
        db.close_all()


class TestRendezVousSQLite(unittest.TestCase):
    """Vérifie la logique RDV, la persistance SQLite et la concurrence."""

    def setUp(self) -> None:
        """Crée un fichier SQLite temporaire isolé pour chaque test."""
        self._tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp_dir.name) / "test_clinique.db"
        self.db = configure_db(self.db_path)
        apply_migrations(self.db)

        self.parent_repo = ParentRepository(self.db)
        self.enfant_repo = EnfantRepository(self.db)
        self.pediatre_repo = PediatreRepository(self.db)
        self.secretaire_repo = SecretaireRepository(self.db)
        self.rdv_repo = RendezVousRepository(self.db)
        self.notif_repo = NotificationRepository(self.db)
        self.notif_service = NotificationService(self.notif_repo, db=self.db)

        self.enfant_service = EnfantService(self.enfant_repo, db=self.db)
        self.service = RendezVousService(self.rdv_repo, self.notif_service, db=self.db)

        self.parent1 = self.parent_repo.add(
            Parent(
                nom="Dupont",
                prenom="Claire",
                telephone="0601020304",
                adresse="12 rue des Lilas",
                service_rdv=self.service,
            )
        )
        self.parent2 = self.parent_repo.add(
            Parent(
                nom="Martin",
                prenom="Paul",
                telephone="0605060708",
                adresse="8 avenue Pasteur",
                service_rdv=self.service,
            )
        )

        self.enfant1 = self.enfant_service.ajouter_enfant(
            parent=self.parent1,
            nom="Dupont",
            prenom="Léo",
            date_naissance=datetime.date(2022, 5, 10),
            sexe="M",
        )
        self.enfant2 = self.enfant_service.ajouter_enfant(
            parent=self.parent2,
            nom="Martin",
            prenom="Chloé",
            date_naissance=datetime.date(2021, 9, 3),
            sexe="F",
        )

        self.pediatre1 = self.pediatre_repo.add(
            Pediatre(
                nom="Benali",
                prenom="Samira",
                telephone="0142000001",
                matricule="PED-001",
                specialite="Pédiatrie générale",
            )
        )
        self.pediatre2 = self.pediatre_repo.add(
            Pediatre(
                nom="Lefèvre",
                prenom="Marc",
                telephone="0142000002",
                matricule="PED-002",
                specialite="Néonatologie",
            )
        )
        self.secretaire = self.secretaire_repo.add(
            Secretaire(
                nom="Moreau",
                prenom="Julie",
                telephone="0142000099",
                service_rdv=self.service,
            )
        )
        self.date_future = datetime.date.today() + datetime.timedelta(days=7)

    def tearDown(self) -> None:
        """Ferme toutes les connexions SQLite et supprime le répertoire temporaire."""
        self.db.close_all()
        self._tmp_dir.cleanup()

    def test_creer_rdv_valide_et_events_remplis(self) -> None:
        """Créer, confirmer et annuler un RDV remplit la table notifications."""
        rdv = self.parent1.prendre_rdv(
            enfant=self.enfant1,
            pediatre=self.pediatre1,
            date=self.date_future,
            heure=datetime.time(10, 0),
            motif="Visite des 4 ans",
        )
        self.assertIsNotNone(rdv.id)
        self.assertEqual(rdv.statut, StatutRDV.EN_ATTENTE)

        self.service.confirmer_rdv(
            rdv.id,  # type: ignore[arg-type]
            acteur_role="SECRETAIRE",
            acteur_id=self.secretaire.id,
        )
        self.service.annuler_rdv(
            rdv.id,  # type: ignore[arg-type]
            acteur_role="SECRETAIRE",
            acteur_id=self.secretaire.id,
        )

        sec_notifs = self.notif_service.get_for("SECRETAIRE", self.secretaire.id)  # type: ignore[arg-type]
        parent_notifs = self.notif_service.get_for("PARENT", self.parent1.id)  # type: ignore[arg-type]
        self.assertIn("RDV_CREE", {n.type for n in sec_notifs})
        self.assertIn("RDV_CONFIRME", {n.type for n in parent_notifs})
        self.assertIn("RDV_ANNULE", {n.type for n in parent_notifs})

    def test_conflit_chevauchement_et_pediatre_different_et_annule(self) -> None:
        """Chevauchement refusé, autre pédiatre OK, annulation libère le créneau."""
        rdv1 = self.service.prendre_rdv(
            parent=self.parent1,
            enfant=self.enfant1,
            pediatre=self.pediatre1,
            date=self.date_future,
            heure=datetime.time(9, 0),
            motif="Contrôle",
        )
        with self.assertRaises(CreneauIndisponibleError):
            self.service.prendre_rdv(
                parent=self.parent2,
                enfant=self.enfant2,
                pediatre=self.pediatre1,
                date=self.date_future,
                heure=datetime.time(9, 15),
                motif="Fièvre",
            )

        # Même heure, autre pédiatre -> OK
        rdv_autre = self.service.prendre_rdv(
            parent=self.parent2,
            enfant=self.enfant2,
            pediatre=self.pediatre2,
            date=self.date_future,
            heure=datetime.time(9, 0),
            motif="Allergie",
        )
        self.assertNotEqual(rdv_autre.pediatre.id, rdv1.pediatre.id)

        # Annuler rdv1 libère 09:00 pour pediatre1
        self.service.annuler_rdv(rdv1.id)  # type: ignore[arg-type]
        libres = self.rdv_repo.get_creneaux_libres(
            self.pediatre1.id,  # type: ignore[arg-type]
            self.date_future,
            debut=datetime.time(9, 0),
            fin=datetime.time(10, 0),
        )
        self.assertIn(datetime.time(9, 0), libres)

    def test_validations_enfant_date_passee_motif_et_transitions(self) -> None:
        """Vérifie EnfantNonAutoriseError, date passée, motif vide et transitions."""
        with self.assertRaises(EnfantNonAutoriseError):
            self.service.prendre_rdv(
                parent=self.parent1,
                enfant=self.enfant2,
                pediatre=self.pediatre1,
                date=self.date_future,
                heure=datetime.time(11, 0),
                motif="Test",
            )
        with self.assertRaises(RendezVousError):
            self.service.prendre_rdv(
                parent=self.parent1,
                enfant=self.enfant1,
                pediatre=self.pediatre1,
                date=datetime.date.today() - datetime.timedelta(days=1),
                heure=datetime.time(11, 0),
                motif="Passé",
            )
        with self.assertRaises(RendezVousError):
            RendezVous(
                date=self.date_future,
                heure=datetime.time(11, 0),
                motif="   ",
                parent=self.parent1,
                pediatre=self.pediatre1,
                enfant=self.enfant1,
            )

        rdv = self.service.prendre_rdv(
            parent=self.parent1,
            enfant=self.enfant1,
            pediatre=self.pediatre1,
            date=self.date_future,
            heure=datetime.time(11, 0),
            motif="Bilan",
        )
        self.service.confirmer_rdv(rdv.id)  # type: ignore[arg-type]
        self.service.terminer_rdv(rdv.id)  # type: ignore[arg-type]
        with self.assertRaises(TransitionInvalideError):
            self.service.annuler_rdv(rdv.id)  # type: ignore[arg-type]

        with self.assertRaises(RendezVousIntrouvableError):
            self.service.confirmer_rdv(99999)

    def test_verrouillage_optimiste_conflit_mise_a_jour(self) -> None:
        """Deux utilisateurs modifiant le même RDV : le second reçoit ConflitDeMiseAJourError."""
        rdv = self.service.prendre_rdv(
            parent=self.parent1,
            enfant=self.enfant1,
            pediatre=self.pediatre1,
            date=self.date_future,
            heure=datetime.time(14, 0),
            motif="Vaccin",
        )
        assert rdv.id is not None
        copie_sec = self.rdv_repo.get_by_id(rdv.id)
        copie_parent = self.rdv_repo.get_by_id(rdv.id)
        assert copie_sec is not None and copie_parent is not None

        # La secrétaire confirme d'abord (version 1 -> 2)
        self.service.confirmer_rdv(
            copie_sec.id,  # type: ignore[arg-type]
            expected_version=copie_sec.version,
        )

        # Le parent tente d'annuler avec l'ancienne version 1 -> ConflitDeMiseAJourError
        with self.assertRaises(ConflitDeMiseAJourError):
            self.service.annuler_rdv(
                copie_parent.id,  # type: ignore[arg-type]
                expected_version=copie_parent.version,
            )

    def test_persistance_apres_fermeture_et_reouverture(self) -> None:
        """Les données restent intactes après fermeture et réouverture de la connexion."""
        rdv = self.service.prendre_rdv(
            parent=self.parent1,
            enfant=self.enfant1,
            pediatre=self.pediatre1,
            date=self.date_future,
            heure=datetime.time(15, 30),
            motif="Persistance",
        )
        rdv_id = rdv.id
        self.db.close_all()

        reopened = configure_db(self.db_path)
        self.db = reopened
        rdv_lu = RendezVousRepository(reopened).get_by_id(rdv_id)  # type: ignore[arg-type]
        self.assertIsNotNone(rdv_lu)
        assert rdv_lu is not None
        self.assertEqual(rdv_lu.motif, "Persistance")
        self.assertEqual(rdv_lu.enfant.get_nom_complet(), "Léo Dupont")

    def test_concurrence_threads_50_fois_un_seul_gagnant(self) -> None:
        """50 exécutions : 2 threads réservent le même créneau simultanément -> 1 succès, 1 conflit."""
        for i in range(50):
            date_cible = datetime.date.today() + datetime.timedelta(days=10 + i)
            heure_cible = datetime.time(10, 0)
            barrier = threading.Barrier(2)
            outcomes: list[str] = []
            lock = threading.Lock()

            def worker(p_id: int, e_id: int) -> None:
                try:
                    p = ParentRepository(self.db).get_by_id(p_id)
                    e = EnfantRepository(self.db).get_by_id(e_id)
                    ped = PediatreRepository(self.db).get_by_id(self.pediatre1.id)  # type: ignore[arg-type]
                    svc = RendezVousService(
                        RendezVousRepository(self.db),
                        NotificationService(NotificationRepository(self.db), db=self.db),
                        db=self.db,
                    )
                    assert p is not None and e is not None and ped is not None
                    barrier.wait(timeout=5)
                    svc.prendre_rdv(
                        parent=p,
                        enfant=e,
                        pediatre=ped,
                        date=date_cible,
                        heure=heure_cible,
                        motif=f"Course #{i}",
                    )
                    with lock:
                        outcomes.append("OK")
                except CreneauIndisponibleError:
                    with lock:
                        outcomes.append("CONFLICT")
                finally:
                    self.db.close_thread_connection()

            t1 = threading.Thread(
                target=worker, args=(self.parent1.id, self.enfant1.id)
            )
            t2 = threading.Thread(
                target=worker, args=(self.parent2.id, self.enfant2.id)
            )
            t1.start()
            t2.start()
            t1.join(timeout=10)
            t2.join(timeout=10)

            self.assertEqual(
                sorted(outcomes),
                ["CONFLICT", "OK"],
                f"Échec de concurrence à l'itération {i}: {outcomes}",
            )

    def test_concurrence_deux_processus_multiprocessing(self) -> None:
        """2 processus tentent de réserver le même créneau -> exactement 1 succès, 1 conflit."""
        ctx = multiprocessing.get_context("spawn")
        date_cible = datetime.date.today() + datetime.timedelta(days=80)
        heure_cible = datetime.time(11, 30)

        barrier = ctx.Barrier(2)
        queue = ctx.Queue()

        p1 = ctx.Process(
            target=_mp_book_worker,
            args=(
                str(self.db_path),
                self.parent1.id,
                self.enfant1.id,
                self.pediatre1.id,
                date_cible.isoformat(),
                heure_cible.strftime("%H:%M:%S"),
                barrier,
                queue,
            ),
        )
        p2 = ctx.Process(
            target=_mp_book_worker,
            args=(
                str(self.db_path),
                self.parent2.id,
                self.enfant2.id,
                self.pediatre1.id,
                date_cible.isoformat(),
                heure_cible.strftime("%H:%M:%S"),
                barrier,
                queue,
            ),
        )
        p1.start()
        p2.start()
        p1.join(timeout=20)
        p2.join(timeout=20)

        self.assertEqual(p1.exitcode, 0)
        self.assertEqual(p2.exitcode, 0)
        results = sorted([queue.get(timeout=5), queue.get(timeout=5)])
        self.assertEqual(results, ["CONFLICT", "OK"])


if __name__ == "__main__":
    unittest.main()
