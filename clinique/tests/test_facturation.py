"""Tests unitaires SQLite pour Facture, unicité 1..1, paiements et verrouillage."""

import datetime
import sqlite3
import tempfile
import unittest
from pathlib import Path

from database.db import configure_db
from database.migrations import apply_migrations
from exceptions import ConflitDeMiseAJourError, PaiementError
from models.consultation import Consultation
from models.paiement.paiement_assurance import PaiementAssurance
from models.paiement.paiement_carte import PaiementCarte
from models.paiement.paiement_especes import PaiementEspeces
from models.parent import Parent
from models.pediatre import Pediatre
from models.statut_facture import StatutFacture
from repositories.consultation_repository import ConsultationRepository
from repositories.dossier_medical_repository import DossierMedicalRepository
from repositories.enfant_repository import EnfantRepository
from repositories.facture_repository import FactureRepository
from repositories.notification_repository import NotificationRepository
from repositories.parent_repository import ParentRepository
from repositories.pediatre_repository import PediatreRepository
from services.enfant_service import EnfantService
from services.facturation_service import FacturationService
from services.notification_service import NotificationService


class TestFacturationSQLite(unittest.TestCase):
    """Vérifie Facture UNIQUE(consultation_id), double paiement refusé et stratégies."""

    def setUp(self) -> None:
        """Crée une base SQLite temporaire et une consultation enregistrée."""
        self._tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp_dir.name) / "test_facturation.db"
        self.db = configure_db(self.db_path)
        apply_migrations(self.db)

        self.parent_repo = ParentRepository(self.db)
        self.pediatre_repo = PediatreRepository(self.db)
        self.enfant_repo = EnfantRepository(self.db)
        self.dossier_repo = DossierMedicalRepository(self.db)
        self.consultation_repo = ConsultationRepository(self.db)
        self.facture_repo = FactureRepository(self.db)
        self.notif_service = NotificationService(
            NotificationRepository(self.db), db=self.db
        )

        self.enfant_service = EnfantService(
            self.enfant_repo, self.dossier_repo, self.parent_repo, db=self.db
        )
        self.service = FacturationService(
            self.facture_repo, self.notif_service, db=self.db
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
        self.enfant = self.enfant_service.ajouter_enfant(
            parent=self.parent,
            nom="Dupont",
            prenom="Léo",
            date_naissance=datetime.date(2022, 5, 14),
            sexe="M",
        )
        self.consultation = self.consultation_repo.add(
            Consultation(
                date=datetime.date.today(),
                diagnostic="Contrôle général",
                observations="RAS",
                poids=14.0,
                pediatre=self.pediatre,
                enfant=self.enfant,
            )
        )

    def tearDown(self) -> None:
        """Ferme les connexions SQLite et supprime le répertoire temporaire."""
        self.db.close_all()
        self._tmp_dir.cleanup()

    def test_une_seule_facture_par_consultation_et_contrainte_sql(self) -> None:
        """Une seule facture autorisée par consultation (service + contrainte UNIQUE SQL)."""
        facture = self.service.emettre_facture(self.consultation, montant=55.0)
        self.assertEqual(
            facture.numero, f"F-{datetime.date.today().year}-0001"
        )
        self.assertEqual(facture.statut, StatutFacture.EN_ATTENTE)

        with self.assertRaises(PaiementError):
            self.service.emettre_facture(self.consultation, montant=55.0)

        # Filet de sécurité SQL direct : UNIQUE(consultation_id)
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute(
                "INSERT INTO factures (consultation_id, numero, montant, statut, date_emission) "
                "VALUES (?, 'F-MANUAL-9999', 50.0, 'EN_ATTENTE', ?);",
                (self.consultation.id, datetime.date.today().isoformat()),
            )

    def test_double_paiement_refuse_et_verrouillage_optimiste(self) -> None:
        """Refuse le double paiement et détecte un conflit de version sur Facture."""
        facture = self.service.emettre_facture(self.consultation, montant=60.0)
        assert facture.id is not None

        copie_a = self.facture_repo.get_by_id(facture.id)
        copie_b = self.facture_repo.get_by_id(facture.id)
        assert copie_a is not None and copie_b is not None

        recu = self.service.payer_facture(
            copie_a.id,  # type: ignore[arg-type]
            PaiementEspeces(montant_recu=70.0),
            expected_version=copie_a.version,
        )
        self.assertIn("rendu : 10.00 €", recu)

        # Double paiement via copie obsolète -> ConflitDeMiseAJourError
        with self.assertRaises(ConflitDeMiseAJourError):
            self.service.payer_facture(
                copie_b.id,  # type: ignore[arg-type]
                PaiementCarte("4532123456789012"),
                expected_version=copie_b.version,
            )

        # Double paiement sans expected_version -> PaiementError (déjà PAYEE)
        with self.assertRaises(PaiementError):
            self.service.payer_facture(
                facture.id,
                PaiementCarte("4532123456789012"),
            )

    def test_strategies_carte_et_assurance_valides_et_invalides(self) -> None:
        """Vérifie PaiementCarte (16 chiffres) et PaiementAssurance (% configurable)."""
        with self.assertRaises(PaiementError):
            PaiementCarte("1234")
        with self.assertRaises(PaiementError):
            PaiementAssurance("12", taux_couverture=80.0)
        with self.assertRaises(PaiementError):
            PaiementAssurance("ASSUR-9988", taux_couverture=150.0)

        facture = self.service.emettre_facture(self.consultation, montant=100.0)
        assert facture.id is not None
        recu = self.service.payer_facture(
            facture.id,
            PaiementAssurance("ASSUR-9988", taux_couverture=75.0, organisme="MGEN"),
        )
        self.assertIn("75.00 € couverts", recu)
        self.assertIn("reste à charge réglé : 25.00 €", recu)

        # Vérifie rechargement depuis SQLite avec stratégie restaurée
        reloaded = self.facture_repo.get_by_id(facture.id)
        self.assertIsNotNone(reloaded)
        assert reloaded is not None
        self.assertEqual(reloaded.statut, StatutFacture.PAYEE)
        self.assertIsInstance(reloaded.strategie_paiement, PaiementAssurance)


if __name__ == "__main__":
    unittest.main()
