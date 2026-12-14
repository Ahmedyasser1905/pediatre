"""Tests unitaires SQLite pour Enfant, DossierMedical, Consultation et Ordonnance."""

import datetime
import tempfile
import unittest
from pathlib import Path

from database.db import configure_db
from database.migrations import apply_migrations
from exceptions import TransitionInvalideError
from models.enfant import Enfant
from models.parent import Parent
from models.pediatre import Pediatre
from models.statut_facture import StatutFacture
from models.statut_rdv import StatutRDV
from repositories.consultation_repository import ConsultationRepository
from repositories.dossier_medical_repository import DossierMedicalRepository
from repositories.enfant_repository import EnfantRepository
from repositories.facture_repository import FactureRepository
from repositories.notification_repository import NotificationRepository
from repositories.ordonnance_repository import OrdonnanceRepository
from repositories.parent_repository import ParentRepository
from repositories.pediatre_repository import PediatreRepository
from repositories.rendez_vous_repository import RendezVousRepository
from services.consultation_service import ConsultationService
from services.enfant_service import EnfantService
from services.facturation_service import FacturationService
from services.notification_service import NotificationService
from services.rendez_vous_service import RendezVousService


class TestConsultationEtDossierSQLite(unittest.TestCase):
    """Vérifie get_age, suppression en cascade, consultation, ordonnance et facture."""

    def setUp(self) -> None:
        """Crée une base SQLite temporaire isolée."""
        self._tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp_dir.name) / "test_consultation.db"
        self.db = configure_db(self.db_path)
        apply_migrations(self.db)

        self.parent_repo = ParentRepository(self.db)
        self.pediatre_repo = PediatreRepository(self.db)
        self.enfant_repo = EnfantRepository(self.db)
        self.dossier_repo = DossierMedicalRepository(self.db)
        self.rdv_repo = RendezVousRepository(self.db)
        self.consultation_repo = ConsultationRepository(self.db)
        self.ordonnance_repo = OrdonnanceRepository(self.db)
        self.facture_repo = FactureRepository(self.db)
        self.notif_service = NotificationService(
            NotificationRepository(self.db), db=self.db
        )

        self.enfant_service = EnfantService(
            self.enfant_repo, self.dossier_repo, self.parent_repo, db=self.db
        )
        self.rdv_service = RendezVousService(
            self.rdv_repo, self.notif_service, db=self.db
        )
        self.facturation_service = FacturationService(
            self.facture_repo, self.notif_service, db=self.db
        )
        self.consultation_service = ConsultationService(
            self.consultation_repo,
            self.ordonnance_repo,
            self.rdv_repo,
            self.facturation_service,
            self.notif_service,
            db=self.db,
        )

        self.parent = self.parent_repo.add(
            Parent(
                nom="Dupont",
                prenom="Claire",
                telephone="0601020304",
                adresse="14 rue des Lilas",
            )
        )
        self.pediatre = self.pediatre_repo.add(
            Pediatre(
                nom="Morel",
                prenom="Samira",
                telephone="0478000001",
                matricule="PED-101",
                specialite="Pédiatrie générale",
            )
        )

    def tearDown(self) -> None:
        """Ferme les connexions SQLite et nettoie le fichier temporaire."""
        self.db.close_all()
        self._tmp_dir.cleanup()

    def test_get_age_cas_limites_anniversaire(self) -> None:
        """Vérifie get_age la veille, le jour et le lendemain de l'anniversaire."""
        enfant = Enfant(
            nom="Dupont",
            prenom="Léo",
            date_naissance=datetime.date(2020, 6, 15),
            sexe="M",
        )
        self.assertEqual(enfant.get_age(datetime.date(2026, 6, 14)), 5)
        self.assertEqual(enfant.get_age(datetime.date(2026, 6, 15)), 6)
        self.assertEqual(enfant.get_age(datetime.date(2026, 6, 16)), 6)

    def test_cascade_suppression_enfant_supprime_dossier_medical(self) -> None:
        """Supprimer un Enfant supprime son DossierMedical en cascade (ON DELETE CASCADE)."""
        enfant = self.enfant_service.ajouter_enfant(
            parent=self.parent,
            nom="Dupont",
            prenom="Chloé",
            date_naissance=datetime.date(2023, 3, 10),
            sexe="F",
            allergies=["Lactose"],
            antecedents=["Otite séreuse"],
            vaccinations=["ROR (2024)"],
        )
        dossier = enfant.dossier_medical
        self.assertEqual(dossier.numero, "DM-0001")
        self.assertIsNotNone(dossier.id)

        self.enfant_service.ajouter_antecedent(enfant.id, "Varicelle")  # type: ignore[arg-type]
        dossier_lu = self.dossier_repo.get_by_id(dossier.id)  # type: ignore[arg-type]
        self.assertIsNotNone(dossier_lu)
        assert dossier_lu is not None
        self.assertIn("Varicelle", dossier_lu.antecedents)

        dossier_id = dossier.id
        self.assertTrue(self.enfant_service.supprimer_enfant(enfant.id))  # type: ignore[arg-type]
        self.assertIsNone(self.dossier_repo.get_by_id(dossier_id))  # type: ignore[arg-type]
        self.assertEqual(self.dossier_repo.get_all(), [])

    def test_consultation_cree_ordonnance_facture_et_bloque_double_demarrage(self) -> None:
        """Créer une consultation génère ordonnance, facture F-AAAA-0001 et termine le RDV."""
        enfant = self.enfant_service.ajouter_enfant(
            parent=self.parent,
            nom="Dupont",
            prenom="Léo",
            date_naissance=datetime.date(2022, 4, 15),
            sexe="M",
        )
        date_rdv = datetime.date.today() + datetime.timedelta(days=1)
        rdv = self.rdv_service.prendre_rdv(
            parent=self.parent,
            enfant=enfant,
            pediatre=self.pediatre,
            date=date_rdv,
            heure=datetime.time(10, 0),
            motif="Angine",
        )
        rdv = self.rdv_service.confirmer_rdv(rdv.id)  # type: ignore[arg-type]

        # Un RDV prévu un autre jour que la date de consultation est refusé
        with self.assertRaises(TransitionInvalideError):
            self.consultation_service.creer_consultation(
                pediatre=self.pediatre,
                enfant=enfant,
                diagnostic="Trop tôt",
                observations="RAS",
                poids=15.2,
                rdv=rdv,
            )

        consultation = self.consultation_service.creer_consultation(
            pediatre=self.pediatre,
            enfant=enfant,
            diagnostic="Angine virale",
            observations="Gorge rouge, pas d'otite.",
            poids=15.2,
            rdv=rdv,
            medicaments=["Paracétamol sirop"],
            posologie="1 dose-poids toutes les 6h si fièvre.",
            montant_facture=60.0,
            date_consultation=date_rdv,
        )

        self.assertEqual(rdv.statut, StatutRDV.TERMINE)
        self.assertIsNotNone(consultation.ordonnance)
        self.assertIsNotNone(consultation.facture)
        assert consultation.facture is not None
        self.assertEqual(
            consultation.facture.numero,
            f"F-{datetime.date.today().year}-0001",
        )
        self.assertEqual(consultation.facture.statut, StatutFacture.EN_ATTENTE)

        # Impossible de redémarrer une consultation sur un RDV déjà TERMINE
        rdv_stale = self.rdv_repo.get_by_id(rdv.id)  # type: ignore[arg-type]
        with self.assertRaises(TransitionInvalideError):
            self.consultation_service.creer_consultation(
                pediatre=self.pediatre,
                enfant=enfant,
                diagnostic="Doublon",
                observations="RAS",
                poids=15.2,
                rdv=rdv_stale,
            )


if __name__ == "__main__":
    unittest.main()
