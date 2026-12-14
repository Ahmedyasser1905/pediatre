"""Script d'initialisation des données de démonstration dans SQLite."""

import argparse
import datetime

from database.db import DatabaseManager, configure_db, get_db
from database.migrations import apply_migrations, clear_all_data, is_database_empty
from werkzeug.security import generate_password_hash
from models.paiement.paiement_carte import PaiementCarte
from models.parent import Parent
from models.pediatre import Pediatre
from models.secretaire import Secretaire
from repositories.consultation_repository import ConsultationRepository
from repositories.dossier_medical_repository import DossierMedicalRepository
from repositories.enfant_repository import EnfantRepository
from repositories.facture_repository import FactureRepository
from repositories.ordonnance_repository import OrdonnanceRepository
from repositories.parent_repository import ParentRepository
from repositories.pediatre_repository import PediatreRepository
from repositories.rendez_vous_repository import RendezVousRepository
from repositories.secretaire_repository import SecretaireRepository
from services.consultation_service import ConsultationService
from services.enfant_service import EnfantService
from services.facturation_service import FacturationService
from services.rendez_vous_service import RendezVousService


def _prochain_creneau_valide(
    maintenant: datetime.datetime,
    decalage_heures: int,
) -> tuple[datetime.date, datetime.time]:
    """Calcule un créneau futur dans la journée si possible, sinon le lendemain."""
    cible = (maintenant + datetime.timedelta(hours=decalage_heures)).replace(
        minute=0, second=0, microsecond=0
    )
    if (
        cible.date() == maintenant.date()
        and datetime.time(9, 0) <= cible.time() <= datetime.time(16, 30)
    ):
        return cible.date(), cible.time()
    if cible.date() == maintenant.date() and maintenant.hour < 9:
        return maintenant.date(), datetime.time(9 + decalage_heures - 1, 0)
    demain = maintenant.date() + datetime.timedelta(days=1)
    return demain, datetime.time(9 + (decalage_heures % 6), 0)


def _backfill_demo_credentials(manager: DatabaseManager) -> None:
    """Complète email/mot de passe sur les comptes démo d'une base migrée."""
    demo_parent_hash = generate_password_hash("Demo12345!")
    demo_staff_hash = generate_password_hash("Staff1234!")
    with manager.transaction(immediate=True) as conn:
        c1 = conn.execute(
            "UPDATE personnes SET email = ?, password_hash = ?, must_change_password = 0 "
            "WHERE role = 'Parent' AND nom = 'Dupont' AND prenom = 'Claire' "
            "AND email IS NULL AND password_hash IS NULL;",
            ("parent1@demo.dz", demo_parent_hash),
        )
        c2 = conn.execute(
            "UPDATE personnes SET email = ?, password_hash = ?, must_change_password = 0 "
            "WHERE role = 'Parent' AND nom = 'Benali' AND prenom = 'Karim' "
            "AND email IS NULL AND password_hash IS NULL;",
            ("parent2@demo.dz", demo_parent_hash),
        )
        conn.execute(
            "UPDATE personnes SET password_hash = ? "
            "WHERE role IN ('Secretaire', 'Pediatre') AND password_hash IS NULL;",
            (demo_staff_hash,),
        )
        if c1.rowcount > 0 or c2.rowcount > 0:
            conn.execute(
                "DELETE FROM login_attempts WHERE key LIKE 'parent1@demo.dz|%' OR key LIKE 'parent2@demo.dz|%';"
            )


def seed_demo_data(
    db: DatabaseManager | None = None,
    force: bool = False,
) -> bool:
    """Peuple la base SQLite si elle est vide (ou toujours si force=True)."""
    manager = db if db is not None else get_db()
    apply_migrations(manager)

    if not force and not is_database_empty(manager):
        _backfill_demo_credentials(manager)
        return False

    with manager.transaction(immediate=True):
        if force:
            clear_all_data(manager)

        parent_repo = ParentRepository(manager)
        secretaire_repo = SecretaireRepository(manager)
        pediatre_repo = PediatreRepository(manager)
        enfant_repo = EnfantRepository(manager)
        dossier_repo = DossierMedicalRepository(manager)
        rdv_repo = RendezVousRepository(manager)
        consultation_repo = ConsultationRepository(manager)
        ordonnance_repo = OrdonnanceRepository(manager)
        facture_repo = FactureRepository(manager)

        rdv_service = RendezVousService(rdv_repo, db=manager)
        enfant_service = EnfantService(
            enfant_repo, dossier_repo, parent_repo, db=manager
        )
        facturation_service = FacturationService(facture_repo, db=manager)
        consultation_service = ConsultationService(
            consultation_repo, ordonnance_repo, rdv_repo, facturation_service, db=manager
        )

        demo_parent_hash = generate_password_hash("Demo12345!")
        demo_staff_hash = generate_password_hash("Staff1234!")

        parent_claire = parent_repo.add(
            Parent(
                nom="Dupont",
                prenom="Claire",
                telephone="06 11 22 33 44",
                adresse="14 rue des Lilas, 69003 Lyon",
                email="parent1@demo.dz",
                password_hash=demo_parent_hash,
                must_change_password=False,
            )
        )
        parent_karim = parent_repo.add(
            Parent(
                nom="Benali",
                prenom="Karim",
                telephone="06 55 66 77 88",
                adresse="8 avenue Jean Jaurès, 69007 Lyon",
                email="parent2@demo.dz",
                password_hash=demo_parent_hash,
                must_change_password=False,
            )
        )

        dr_morel = pediatre_repo.add(
            Pediatre(
                nom="Morel",
                prenom="Samira",
                telephone="04 78 10 20 30",
                matricule="PED-101",
                specialite="Pédiatrie générale",
                email="morel@clinique.dz",
                password_hash=demo_staff_hash,
            )
        )
        dr_lefevre = pediatre_repo.add(
            Pediatre(
                nom="Lefèvre",
                prenom="Marc",
                telephone="04 78 10 20 31",
                matricule="PED-102",
                specialite="Allergologie pédiatrique",
                email="lefevre@clinique.dz",
                password_hash=demo_staff_hash,
            )
        )

        secretaire_repo.add(
            Secretaire(
                nom="Martin",
                prenom="Julie",
                telephone="04 78 10 20 00",
                email="secretaire@clinique.dz",
                password_hash=demo_staff_hash,
            )
        )

        leo = enfant_service.ajouter_enfant(
            parent=parent_claire,
            nom="Dupont",
            prenom="Léo",
            date_naissance=datetime.date(2022, 5, 14),
            sexe="M",
            allergies=["Arachides"],
            antecedents=["Bronchiolite à 8 mois"],
            vaccinations=["DT-Polio (2022)", "ROR (2023)"],
        )
        chloe = enfant_service.ajouter_enfant(
            parent=parent_claire,
            nom="Dupont",
            prenom="Chloé",
            date_naissance=datetime.date(2024, 2, 2),
            sexe="F",
            allergies=[],
            antecedents=[],
            vaccinations=["BCG (2024)", "Hexavalent (2024)"],
        )
        yanis = enfant_service.ajouter_enfant(
            parent=parent_karim,
            nom="Benali",
            prenom="Yanis",
            date_naissance=datetime.date(2020, 11, 19),
            sexe="M",
            allergies=["Pénicilline"],
            antecedents=["Asthme léger"],
            vaccinations=["DT-Polio (2021)", "ROR (2022)", "Méningocoque C (2023)"],
        )

        maintenant = datetime.datetime.now()
        aujourd_hui = maintenant.date()
        demain = aujourd_hui + datetime.timedelta(days=1)
        apres_demain = aujourd_hui + datetime.timedelta(days=2)

        d1, h1 = _prochain_creneau_valide(maintenant, 1)
        d2, h2 = _prochain_creneau_valide(maintenant, 2)
        if (d1, h1) == (d2, h2):
            h2 = datetime.time(min(h1.hour + 1, 16), 30)

        # 1. RDV terminé avec consultation + ordonnance + facture payée
        rdv_termine = rdv_service.prendre_rdv(
            parent=parent_claire,
            enfant=chloe,
            pediatre=dr_morel,
            date=apres_demain,
            heure=datetime.time(16, 30),
            motif="Visite de suivi 24 mois",
            emit_event=False,
        )
        rdv_termine = rdv_service.confirmer_rdv(rdv_termine.id, emit_event=False)  # type: ignore[arg-type]
        consultation_init = consultation_service.creer_consultation(
            pediatre=dr_morel,
            enfant=chloe,
            diagnostic="Croissance staturo-pondérale normale",
            observations="Bon développement psychomoteur, auscultation claire.",
            poids=12.4,
            rdv=rdv_termine,
            medicaments=["Vitamine D3 800 UI"],
            posologie="1 dose par jour le matin pendant 3 mois.",
            montant_facture=55.0,
            date_consultation=rdv_termine.date,
            emit_event=False,
        )
        if consultation_init.facture is not None and consultation_init.facture.id is not None:
            facturation_service.payer_facture(
                consultation_init.facture.id,
                PaiementCarte("4532 1234 5678 9012", titulaire="Claire Dupont"),
                emit_event=False,
            )

        # 2. RDV confirmés pour l'agenda du jour
        rdv_conf_1 = rdv_service.prendre_rdv(
            parent=parent_claire,
            enfant=leo,
            pediatre=dr_morel,
            date=d1,
            heure=h1,
            motif="Contrôle fièvre et toux",
            emit_event=False,
        )
        rdv_service.confirmer_rdv(
            rdv_conf_1.id,  # type: ignore[arg-type]
            emit_event=False,
        )

        rdv_conf_2 = rdv_service.prendre_rdv(
            parent=parent_karim,
            enfant=yanis,
            pediatre=dr_lefevre,
            date=d2,
            heure=h2,
            motif="Bilan allergologique annuel",
            emit_event=False,
        )
        rdv_service.confirmer_rdv(rdv_conf_2.id, emit_event=False)  # type: ignore[arg-type]

        # 3. RDV en attente + annulé
        rdv_service.prendre_rdv(
            parent=parent_karim,
            enfant=yanis,
            pediatre=dr_morel,
            date=demain,
            heure=datetime.time(10, 0),
            motif="Renouvellement traitement asthme",
            emit_event=False,
        )
        rdv_service.prendre_rdv(
            parent=parent_claire,
            enfant=leo,
            pediatre=dr_lefevre,
            date=demain,
            heure=datetime.time(14, 30),
            motif="Test allergie alimentaire",
            emit_event=False,
        )
        rdv_annule = rdv_service.prendre_rdv(
            parent=parent_claire,
            enfant=chloe,
            pediatre=dr_morel,
            date=apres_demain,
            heure=datetime.time(11, 0),
            motif="Rappel vaccination",
            emit_event=False,
        )
        rdv_service.annuler_rdv(rdv_annule.id, emit_event=False)  # type: ignore[arg-type]

    return True


def main() -> None:
    """Point d'entrée CLI pour initialiser la base SQLite."""
    parser = argparse.ArgumentParser(description="Initialise la base SQLite de la clinique.")
    parser.add_argument("--db", help="Chemin vers le fichier SQLite (.db)")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Réinitialise même si la base contient déjà des données.",
    )
    args = parser.parse_args()

    db = configure_db(args.db)
    seeded = seed_demo_data(db=db, force=args.force)
    if seeded:
        print(f"Données de démonstration initialisées dans {db.db_path}")
    else:
        print(f"La base {db.db_path} contient déjà des données (utilisez --force pour réinitialiser).")
    db.close_all()


if __name__ == "__main__":
    main()
