"""Tests unitaires et d'intégration dédiés au système de notifications fan-out."""

import datetime
import re
import tempfile
import unittest
from pathlib import Path

from werkzeug.security import generate_password_hash

from database.db import configure_db
from database.migrations import apply_migrations
from exceptions import CreneauIndisponibleError
from models.parent import Parent
from models.pediatre import Pediatre
from models.secretaire import Secretaire
from repositories.consultation_repository import ConsultationRepository
from repositories.dossier_medical_repository import DossierMedicalRepository
from repositories.enfant_repository import EnfantRepository
from repositories.facture_repository import FactureRepository
from repositories.notification_repository import NotificationRepository
from repositories.ordonnance_repository import OrdonnanceRepository
from repositories.parent_repository import ParentRepository
from repositories.pediatre_repository import PediatreRepository
from repositories.rendez_vous_repository import RendezVousRepository
from repositories.secretaire_repository import SecretaireRepository
from services.consultation_service import ConsultationService
from services.enfant_service import EnfantService
from services.facturation_service import FacturationService
from services.notification_service import NotificationService
from services.rendez_vous_service import RendezVousService
from web import create_app


def _extract_csrf(html: str) -> str:
    """Extrait le jeton CSRF depuis une réponse HTML."""
    m = re.search(r'<meta name="csrf-token" content="([^"]+)"', html)
    assert m is not None
    return m.group(1)


class TestNotificationsFanOut(unittest.TestCase):
    """Vérifie les 8 exigences du routage, fan-out, isolation et transactionnalité."""

    def setUp(self) -> None:
        """Crée une base temporaire avec 2 parents, 2 secrétaires et 1 pédiatre."""
        self._tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp_dir.name) / "test_notifs.db"
        self.db = configure_db(self.db_path)
        apply_migrations(self.db)

        self.parent_repo = ParentRepository(self.db)
        self.secretaire_repo = SecretaireRepository(self.db)
        self.pediatre_repo = PediatreRepository(self.db)
        self.enfant_repo = EnfantRepository(self.db)
        self.dossier_repo = DossierMedicalRepository(self.db)
        self.rdv_repo = RendezVousRepository(self.db)
        self.cons_repo = ConsultationRepository(self.db)
        self.ordo_repo = OrdonnanceRepository(self.db)
        self.fact_repo = FactureRepository(self.db)
        self.notif_repo = NotificationRepository(self.db)

        self.notif_service = NotificationService(self.notif_repo, db=self.db)
        self.enfant_service = EnfantService(
            self.enfant_repo, self.dossier_repo, self.parent_repo, db=self.db
        )
        self.rdv_service = RendezVousService(
            self.rdv_repo, self.notif_service, db=self.db
        )
        self.fact_service = FacturationService(
            self.fact_repo, self.notif_service, db=self.db
        )
        self.cons_service = ConsultationService(
            self.cons_repo,
            self.ordo_repo,
            self.rdv_repo,
            self.fact_service,
            self.notif_service,
            db=self.db,
        )

        pwd_hash = generate_password_hash("Demo12345!")
        # Secrétaire 1 créée en premier (id=1) pour tester aussi la collision d'ID avec Parent!
        self.sec1 = self.secretaire_repo.add(
            Secretaire(nom="Martin", prenom="Julie", telephone="0478000001")
        )
        self.sec2 = self.secretaire_repo.add(
            Secretaire(nom="Laurent", prenom="Sophie", telephone="0478000002")
        )
        self.parent_a = self.parent_repo.add(
            Parent(
                nom="Benali",
                prenom="Sara",
                telephone="0601010101",
                adresse="1 rue A",
                email="sara@demo.dz",
                password_hash=pwd_hash,
            )
        )
        self.parent_b = self.parent_repo.add(
            Parent(
                nom="Dupont",
                prenom="Claire",
                telephone="0602020202",
                adresse="2 rue B",
                email="claire@demo.dz",
                password_hash=pwd_hash,
            )
        )
        self.pediatre = self.pediatre_repo.add(
            Pediatre(
                nom="Amrani",
                prenom="Nabil",
                telephone="0478000010",
                matricule="PED-77",
                specialite="Pédiatrie générale",
            )
        )

        self.enfant_a = self.enfant_service.ajouter_enfant(
            parent=self.parent_a,
            nom="Benali",
            prenom="Yanis",
            date_naissance=datetime.date(2022, 3, 12),
            sexe="M",
        )
        self.enfant_b = self.enfant_service.ajouter_enfant(
            parent=self.parent_b,
            nom="Dupont",
            prenom="Léo",
            date_naissance=datetime.date(2021, 6, 1),
            sexe="M",
        )
        self.date_rdv = datetime.date.today() + datetime.timedelta(days=5)

    def tearDown(self) -> None:
        """Ferme SQLite et nettoie le répertoire temporaire."""
        self.db.close_all()
        self._tmp_dir.cleanup()

    def test_1_parent_books_only_secretaires_notified(self) -> None:
        """1. Parent réserve -> chaque secrétaire reçoit 1 notif, parent 0, pédiatre 0."""
        self.rdv_service.prendre_rdv(
            parent=self.parent_a,
            enfant=self.enfant_a,
            pediatre=self.pediatre,
            date=self.date_rdv,
            heure=datetime.time(10, 0),
            motif="Visite annuelle",
            acteur_role="PARENT",
            acteur_id=self.parent_a.id,
        )

        n_sec1 = self.notif_service.get_for("SECRETAIRE", self.sec1.id)  # type: ignore[arg-type]
        n_sec2 = self.notif_service.get_for("SECRETAIRE", self.sec2.id)  # type: ignore[arg-type]
        n_pa = self.notif_service.get_for("PARENT", self.parent_a.id)  # type: ignore[arg-type]
        n_pb = self.notif_service.get_for("PARENT", self.parent_b.id)  # type: ignore[arg-type]
        n_ped = self.notif_service.get_for("PEDIATRE", self.pediatre.id)  # type: ignore[arg-type]

        self.assertEqual(len(n_sec1), 1)
        self.assertEqual(len(n_sec2), 1)
        self.assertEqual(n_sec1[0].type, "RDV_CREE")
        self.assertIn("Yanis", n_sec1[0].message)
        self.assertEqual(len(n_pa), 0)
        self.assertEqual(len(n_pb), 0)
        self.assertEqual(len(n_ped), 0)

    def test_2_secretaire_confirms_only_owner_parent_notified(self) -> None:
        """2. Secrétaire confirme -> seul le parent propriétaire reçoit 1 notif RDV_CONFIRME."""
        rdv = self.rdv_service.prendre_rdv(
            parent=self.parent_a,
            enfant=self.enfant_a,
            pediatre=self.pediatre,
            date=self.date_rdv,
            heure=datetime.time(10, 0),
            motif="Vaccin",
            acteur_role="PARENT",
            acteur_id=self.parent_a.id,
        )
        # Vider/marquer l'état initial pour isoler la confirmation
        before_sec1 = len(self.notif_service.get_for("SECRETAIRE", self.sec1.id))  # type: ignore[arg-type]

        self.rdv_service.confirmer_rdv(
            rdv.id,  # type: ignore[arg-type]
            acteur_role="SECRETAIRE",
            acteur_id=self.sec1.id,
        )

        n_pa = self.notif_service.get_for("PARENT", self.parent_a.id)  # type: ignore[arg-type]
        n_pb = self.notif_service.get_for("PARENT", self.parent_b.id)  # type: ignore[arg-type]
        after_sec1 = len(self.notif_service.get_for("SECRETAIRE", self.sec1.id))  # type: ignore[arg-type]

        self.assertEqual(len(n_pa), 1)
        self.assertEqual(n_pa[0].type, "RDV_CONFIRME")
        self.assertIn("confirmé par la secrétaire", n_pa[0].message)
        self.assertEqual(len(n_pb), 0)
        self.assertEqual(after_sec1, before_sec1)

    def test_3_two_secretaires_independent_read_state(self) -> None:
        """3. Deux secrétaires : l'une marque lu, l'autre garde son non-lu."""
        self.rdv_service.prendre_rdv(
            parent=self.parent_a,
            enfant=self.enfant_a,
            pediatre=self.pediatre,
            date=self.date_rdv,
            heure=datetime.time(11, 0),
            motif="Fièvre",
            acteur_role="PARENT",
            acteur_id=self.parent_a.id,
        )
        n_sec1 = self.notif_service.get_for("SECRETAIRE", self.sec1.id)  # type: ignore[arg-type]
        n_sec2 = self.notif_service.get_for("SECRETAIRE", self.sec2.id)  # type: ignore[arg-type]
        self.assertEqual(self.notif_service.count_unread("SECRETAIRE", self.sec1.id), 1)  # type: ignore[arg-type]
        self.assertEqual(self.notif_service.count_unread("SECRETAIRE", self.sec2.id), 1)  # type: ignore[arg-type]

        self.assertTrue(
            self.notif_service.mark_read("SECRETAIRE", self.sec1.id, n_sec1[0].id)  # type: ignore[arg-type]
        )
        self.assertEqual(self.notif_service.count_unread("SECRETAIRE", self.sec1.id), 0)  # type: ignore[arg-type]
        self.assertEqual(self.notif_service.count_unread("SECRETAIRE", self.sec2.id), 1)  # type: ignore[arg-type]
        self.assertFalse(n_sec2[0].is_read)

    def test_4_parent_isolation_and_role_id_collision(self) -> None:
        """4. Parent A ne voit jamais les notifs de Parent B ni celles d'une secrétaire de même ID."""
        # Forcer une notification destinée à ('SECRETAIRE', parent_a.id) pour tester la collision d'ID
        with self.db.transaction(immediate=True) as conn:
            self.notif_repo.insert_many(
                conn,
                [
                    (
                        "SECRETAIRE",
                        self.parent_a.id,  # type: ignore[arg-type]
                        "RDV_CREE",
                        "Confidentiel secrétariat",
                        None,
                        "PARENT",
                        self.parent_b.id,
                    )
                ],
            )
        # Notif pour Parent B uniquement
        rdv_b = self.rdv_service.prendre_rdv(
            parent=self.parent_b,
            enfant=self.enfant_b,
            pediatre=self.pediatre,
            date=self.date_rdv,
            heure=datetime.time(14, 0),
            motif="Bilan",
            acteur_role="PARENT",
            acteur_id=self.parent_b.id,
        )
        self.rdv_service.confirmer_rdv(
            rdv_b.id,  # type: ignore[arg-type]
            acteur_role="SECRETAIRE",
            acteur_id=self.sec1.id,
        )

        app = create_app(db=self.db, test_config={"TESTING": True, "SKIP_SEED": True})
        client_a = app.test_client()
        csrf = _extract_csrf(client_a.get("/login").get_data(as_text=True))
        client_a.post(
            "/login",
            data={"email": "sara@demo.dz", "password": "Demo12345!", "csrf_token": csrf},
        )
        resp = client_a.get("/api/notifications")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["items"], [])
        self.assertEqual(data["unread_count"], 0)

    def test_5_failed_booking_creates_no_notification(self) -> None:
        """5. Une réservation qui échoue (CreneauIndisponibleError) ne crée aucune notification."""
        self.rdv_service.prendre_rdv(
            parent=self.parent_a,
            enfant=self.enfant_a,
            pediatre=self.pediatre,
            date=self.date_rdv,
            heure=datetime.time(15, 0),
            motif="Premier",
            acteur_role="PARENT",
            acteur_id=self.parent_a.id,
        )
        total_avant = len(self.db.fetch_all("SELECT id FROM notifications;"))

        with self.assertRaises(CreneauIndisponibleError):
            self.rdv_service.prendre_rdv(
                parent=self.parent_b,
                enfant=self.enfant_b,
                pediatre=self.pediatre,
                date=self.date_rdv,
                heure=datetime.time(15, 0),
                motif="Conflit",
                acteur_role="PARENT",
                acteur_id=self.parent_b.id,
            )

        total_apres = len(self.db.fetch_all("SELECT id FROM notifications;"))
        self.assertEqual(total_apres, total_avant)

    def test_6_cancel_routing_parent_vs_secretaire(self) -> None:
        """6. Parent annule -> secrétaires notifiées ; secrétaire annule -> parent notifié."""
        rdv1 = self.rdv_service.prendre_rdv(
            parent=self.parent_a,
            enfant=self.enfant_a,
            pediatre=self.pediatre,
            date=self.date_rdv,
            heure=datetime.time(9, 0),
            motif="RDV 1",
            acteur_role="PARENT",
            acteur_id=self.parent_a.id,
        )
        rdv2 = self.rdv_service.prendre_rdv(
            parent=self.parent_b,
            enfant=self.enfant_b,
            pediatre=self.pediatre,
            date=self.date_rdv,
            heure=datetime.time(9, 30),
            motif="RDV 2",
            acteur_role="PARENT",
            acteur_id=self.parent_b.id,
        )

        # Parent A annule rdv1 -> secrétaires reçoivent RDV_ANNULE, Parent A reçoit 0
        self.rdv_service.annuler_rdv(
            rdv1.id,  # type: ignore[arg-type]
            acteur_role="PARENT",
            acteur_id=self.parent_a.id,
        )
        self.assertEqual(len(self.notif_service.get_for("PARENT", self.parent_a.id)), 0)  # type: ignore[arg-type]
        sec1_types = [n.type for n in self.notif_service.get_for("SECRETAIRE", self.sec1.id)]  # type: ignore[arg-type]
        self.assertEqual(sec1_types[0], "RDV_ANNULE")

        # Secrétaire 1 annule rdv2 -> Parent B reçoit RDV_ANNULE, secrétaires rien de plus
        sec1_count_before = len(self.notif_service.get_for("SECRETAIRE", self.sec1.id))  # type: ignore[arg-type]
        self.rdv_service.annuler_rdv(
            rdv2.id,  # type: ignore[arg-type]
            acteur_role="SECRETAIRE",
            acteur_id=self.sec1.id,
        )
        pb_notifs = self.notif_service.get_for("PARENT", self.parent_b.id)  # type: ignore[arg-type]
        self.assertEqual(len(pb_notifs), 1)
        self.assertEqual(pb_notifs[0].type, "RDV_ANNULE")
        self.assertEqual(
            len(self.notif_service.get_for("SECRETAIRE", self.sec1.id)),  # type: ignore[arg-type]
            sec1_count_before,
        )

    def test_7_mark_read_on_someone_elses_notification_refused(self) -> None:
        """7. mark_read sur la notification d'un autre utilisateur est refusé (service & API)."""
        rdv = self.rdv_service.prendre_rdv(
            parent=self.parent_b,
            enfant=self.enfant_b,
            pediatre=self.pediatre,
            date=self.date_rdv,
            heure=datetime.time(16, 0),
            motif="Vaccin",
            acteur_role="PARENT",
            acteur_id=self.parent_b.id,
        )
        self.rdv_service.confirmer_rdv(
            rdv.id,  # type: ignore[arg-type]
            acteur_role="SECRETAIRE",
            acteur_id=self.sec1.id,
        )
        notif_b = self.notif_service.get_for("PARENT", self.parent_b.id)[0]  # type: ignore[arg-type]

        # Parent A tente mark_read sur notif de Parent B
        self.assertFalse(
            self.notif_service.mark_read("PARENT", self.parent_a.id, notif_b.id)  # type: ignore[arg-type]
        )
        # Secrétaire 1 tente mark_read sur notif de Parent B
        self.assertFalse(
            self.notif_service.mark_read("SECRETAIRE", self.sec1.id, notif_b.id)  # type: ignore[arg-type]
        )

        # Via Flask API : Parent A -> 404
        app = create_app(db=self.db, test_config={"TESTING": True, "SKIP_SEED": True})
        client_a = app.test_client()
        csrf = _extract_csrf(client_a.get("/login").get_data(as_text=True))
        resp_login = client_a.post(
            "/login",
            data={"email": "sara@demo.dz", "password": "Demo12345!", "csrf_token": csrf},
            follow_redirects=True,
        )
        csrf_a = _extract_csrf(resp_login.get_data(as_text=True))
        resp = client_a.post(
            f"/api/notifications/{notif_b.id}/lu",
            headers={"X-CSRF-Token": csrf_a},
        )
        self.assertEqual(resp.status_code, 404)
        self.assertEqual(self.notif_service.count_unread("PARENT", self.parent_b.id), 1)  # type: ignore[arg-type]

    def test_8_e2e_flask_book_secretaire_confirms_parent_receives(self) -> None:
        """8. E2E : Parent réserve via Flask -> Secrétaire voit via get_for -> confirme -> Parent reçoit via /api/notifications."""
        app = create_app(db=self.db, test_config={"TESTING": True, "SKIP_SEED": True})
        client = app.test_client()
        csrf0 = _extract_csrf(client.get("/login").get_data(as_text=True))
        logged = client.post(
            "/login",
            data={"email": "sara@demo.dz", "password": "Demo12345!", "csrf_token": csrf0},
            follow_redirects=True,
        )
        csrf = _extract_csrf(logged.get_data(as_text=True))

        # 1. Parent réserve via POST /api/rdv
        book_resp = client.post(
            "/api/rdv",
            json={
                "enfant_id": self.enfant_a.id,
                "pediatre_id": self.pediatre.id,
                "date": self.date_rdv.isoformat(),
                "heure": "10:30",
                "motif": "Contrôle E2E",
            },
            headers={"X-CSRF-Token": csrf},
        )
        self.assertEqual(book_resp.status_code, 201)
        rdv_id = book_resp.get_json()["rdv"]["id"]

        # 2. Secrétaire consulte get_for
        sec_notifs = self.notif_service.get_for("SECRETAIRE", self.sec1.id)  # type: ignore[arg-type]
        self.assertEqual(len(sec_notifs), 1)
        self.assertEqual(sec_notifs[0].type, "RDV_CREE")
        self.assertEqual(sec_notifs[0].rdv_id, rdv_id)

        # 3. Secrétaire confirme via RendezVousService
        self.rdv_service.confirmer_rdv(
            rdv_id,
            acteur_role="SECRETAIRE",
            acteur_id=self.sec1.id,
        )

        # 4. Parent interroge GET /api/notifications
        api_notifs = client.get("/api/notifications?after_id=0")
        self.assertEqual(api_notifs.status_code, 200)
        payload = api_notifs.get_json()
        self.assertEqual(payload["unread_count"], 1)
        self.assertEqual(len(payload["items"]), 1)
        self.assertEqual(payload["items"][0]["type"], "RDV_CONFIRME")
        self.assertIn("confirmé par la secrétaire", payload["items"][0]["message"])

        # 5. Secrétaire ne reçoit pas sa propre confirmation
        self.assertEqual(len(self.notif_service.get_for("SECRETAIRE", self.sec1.id)), 1)  # type: ignore[arg-type]

        # 6. Pédiatre termine la consultation -> Parent + Secrétaires reçoivent RDV_TERMINE
        rdv_obj = self.rdv_service.get_rdv_by_id(rdv_id)
        self.cons_service.creer_consultation(
            pediatre=self.pediatre,
            enfant=self.enfant_a,
            diagnostic="Bonne santé",
            observations="RAS",
            poids=14.0,
            rdv=rdv_obj,
            date_consultation=self.date_rdv,
        )
        parent_types = [
            it["type"] for it in client.get("/api/notifications").get_json()["items"]
        ]
        self.assertIn("RDV_TERMINE", parent_types)
        self.assertIn("FACTURE_EMISE", parent_types)
        sec_types = [n.type for n in self.notif_service.get_for("SECRETAIRE", self.sec1.id)]  # type: ignore[arg-type]
        self.assertIn("RDV_TERMINE", sec_types)
        self.assertNotIn("FACTURE_EMISE", sec_types)


if __name__ == "__main__":
    unittest.main()
