"""Point d'entrée de l'application desktop Clinique Pédiatrique (SQLite partagé)."""

import argparse

from database.db import DatabaseManager, configure_db, get_db
from database.migrations import apply_migrations
from gui.app import CliniqueApp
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
from repositories.session_repository import SessionRepository
from seed import seed_demo_data
from services.auth_service import AuthService
from services.consultation_service import ConsultationService
from services.enfant_service import EnfantService
from services.facturation_service import FacturationService
from services.notification_service import NotificationService
from services.rendez_vous_service import RendezVousService


def create_services(
    db: DatabaseManager | None = None,
) -> tuple[
    AuthService,
    RendezVousService,
    EnfantService,
    ConsultationService,
    FacturationService,
    NotificationService,
]:
    """Instancie les repositories SQLite et les services partagés."""
    manager = db if db is not None else get_db()
    parent_repo = ParentRepository(manager)
    secretaire_repo = SecretaireRepository(manager)
    pediatre_repo = PediatreRepository(manager)
    enfant_repo = EnfantRepository(manager)
    dossier_repo = DossierMedicalRepository(manager)
    rdv_repo = RendezVousRepository(manager)
    consultation_repo = ConsultationRepository(manager)
    ordonnance_repo = OrdonnanceRepository(manager)
    facture_repo = FactureRepository(manager)
    notif_repo = NotificationRepository(manager)
    session_repo = SessionRepository(manager)

    auth_service = AuthService(parent_repo, secretaire_repo, pediatre_repo)
    notification_service = NotificationService(notif_repo, session_repo, db=manager)
    rdv_service = RendezVousService(rdv_repo, notification_service, db=manager)
    enfant_service = EnfantService(enfant_repo, dossier_repo, parent_repo, db=manager)
    facturation_service = FacturationService(facture_repo, notification_service, db=manager)
    consultation_service = ConsultationService(
        consultation_repo,
        ordonnance_repo,
        rdv_repo,
        facturation_service,
        notification_service,
        db=manager,
    )
    return (
        auth_service,
        rdv_service,
        enfant_service,
        consultation_service,
        facturation_service,
        notification_service,
    )


def main() -> None:
    """Initialise la base SQLite, seed si vide et lance l'interface Tkinter."""
    parser = argparse.ArgumentParser(description="Clinique Pédiatrique (Tkinter + SQLite)")
    parser.add_argument("--db", help="Chemin du fichier SQLite partagé (sinon CLINIQUE_DB)")
    parser.add_argument(
        "--role",
        choices=("Secretaire", "Pediatre"),
        help="Connexion automatique au poste du personnel (utilisé par launch_demo.py)",
    )
    parser.add_argument("--user-id", type=int, help="ID utilisateur pour connexion directe")
    args = parser.parse_args()

    db = configure_db(args.db)
    apply_migrations(db)
    seed_demo_data(db=db, force=False)

    (
        auth_service,
        rdv_service,
        enfant_service,
        consultation_service,
        facturation_service,
        notification_service,
    ) = create_services(db)

    app = CliniqueApp(
        auth_service=auth_service,
        rdv_service=rdv_service,
        enfant_service=enfant_service,
        consultation_service=consultation_service,
        facturation_service=facturation_service,
        notification_service=notification_service,
        on_reset_demo=lambda: seed_demo_data(db=db, force=True),
        on_cleanup=db.close_all,
        initial_role=args.role,
        initial_user_id=args.user_id,
    )
    app.mainloop()


if __name__ == "__main__":
    main()
