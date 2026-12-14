"""Service métier gérant les consultations et ordonnances."""

import datetime

from database.db import DatabaseManager, get_db
from exceptions import ConflitDeMiseAJourError, TransitionInvalideError
from models.consultation import Consultation
from models.enfant import Enfant
from models.ordonnance import Ordonnance
from models.pediatre import Pediatre
from models.rendez_vous import RendezVous
from models.statut_rdv import StatutRDV
from repositories.consultation_repository import ConsultationRepository
from repositories.ordonnance_repository import OrdonnanceRepository
from repositories.rendez_vous_repository import RendezVousRepository
from services.facturation_service import FacturationService
from services.notification_service import NotificationService


class ConsultationService:
    """Orchestre les consultations, ordonnances, clôture de RDV et facturation atomiques."""

    def __init__(
        self,
        consultation_repo: ConsultationRepository | None = None,
        ordonnance_repo: OrdonnanceRepository | None = None,
        rdv_repo: RendezVousRepository | None = None,
        facturation_service: FacturationService | None = None,
        notification_service: NotificationService | None = None,
        db: DatabaseManager | None = None,
    ) -> None:
        """Initialise le service avec ses repositories SQLite."""
        manager = db if db is not None else get_db()
        self._db = manager
        self._consultation_repo = (
            consultation_repo
            if consultation_repo is not None
            else ConsultationRepository(manager)
        )
        self._ordonnance_repo = (
            ordonnance_repo
            if ordonnance_repo is not None
            else OrdonnanceRepository(manager)
        )
        self._rdv_repo = (
            rdv_repo if rdv_repo is not None else RendezVousRepository(manager)
        )
        self._notif_service = (
            notification_service
            if notification_service is not None
            else NotificationService(db=manager)
        )
        self._facturation_service = (
            facturation_service
            if facturation_service is not None
            else FacturationService(notification_service=self._notif_service, db=manager)
        )

    def creer_consultation(
        self,
        pediatre: Pediatre,
        enfant: Enfant,
        diagnostic: str,
        observations: str,
        poids: float,
        rdv: RendezVous | None = None,
        medicaments: list[str] | None = None,
        posologie: str = "",
        montant_facture: float = 50.0,
        date_consultation: datetime.date | None = None,
        emit_event: bool = True,
    ) -> Consultation:
        """Enregistre consultation, ordonnance, termine le RDV, émet facture et notifie."""
        date_c = date_consultation if date_consultation is not None else datetime.date.today()

        ordonnance: Ordonnance | None = None
        if medicaments:
            ordonnance = Ordonnance(
                date_emission=date_c,
                medicaments=medicaments,
                posologie=posologie,
            )

        with self._db.transaction(immediate=True) as conn:
            rdv_db: RendezVous | None = None
            if rdv is not None and rdv.id is not None:
                rdv_db = self._rdv_repo.get_by_id(rdv.id)
                if rdv_db is None:
                    raise TransitionInvalideError("Le rendez-vous lié est introuvable.")
                if rdv_db.version != rdv.version:
                    raise ConflitDeMiseAJourError(
                        "Ce rendez-vous a été modifié par un autre utilisateur, la liste va être actualisée"
                    )
                if rdv_db.statut != StatutRDV.CONFIRME:
                    raise TransitionInvalideError(
                        f"Impossible de démarrer une consultation sur un RDV au statut {rdv_db.statut.value}."
                    )
                if rdv_db.date != date_c:
                    raise TransitionInvalideError(
                        f"Impossible de démarrer la consultation : le rendez-vous est prévu le "
                        f"{rdv_db.date.strftime('%d/%m/%Y')} et non le {date_c.strftime('%d/%m/%Y')}."
                    )
            elif rdv is not None:
                rdv_db = rdv

            consultation = Consultation(
                date=date_c,
                diagnostic=diagnostic,
                observations=observations,
                poids=poids,
                pediatre=pediatre,
                enfant=enfant,
                rendez_vous=rdv_db,
                ordonnance=ordonnance,
            )
            self._consultation_repo.add(consultation)

            if ordonnance is not None and consultation.id is not None:
                self._ordonnance_repo.add_for_consultation(ordonnance, consultation.id)

            if rdv_db is not None:
                rdv_db.terminer()
                self._rdv_repo.update(rdv_db)
                if rdv is not None:
                    rdv._statut = rdv_db.statut
                    rdv.version = rdv_db.version
                if emit_event:
                    self._notif_service.notify(
                        conn=conn,
                        notif_type="RDV_TERMINE",
                        rdv=rdv_db,
                        actor_role="PEDIATRE",
                        actor_id=pediatre.id,
                    )

            self._facturation_service.emettre_facture(
                consultation=consultation,
                montant=montant_facture,
                emit_event=emit_event,
                acteur_role="PEDIATRE",
                acteur_id=pediatre.id,
            )

        pediatre.ajouter_consultation(consultation)
        enfant.ajouter_consultation(consultation)
        return consultation

    def get_consultations_enfant(self, enfant_id: int) -> list[Consultation]:
        """Retourne les consultations d'un enfant donné."""
        return self._consultation_repo.get_by_enfant(enfant_id)

    def get_consultations_pediatre(self, pediatre_id: int) -> list[Consultation]:
        """Retourne les consultations effectuées par un pédiatre donné."""
        return self._consultation_repo.get_by_pediatre(pediatre_id)

    def get_toutes_consultations(self) -> list[Consultation]:
        """Retourne toutes les consultations triées par date décroissante."""
        return self._consultation_repo.get_all()

    def get_consultation_by_id(self, consultation_id: int) -> Consultation:
        """Retourne une consultation par son identifiant."""
        consultation = self._consultation_repo.get_by_id(consultation_id)
        if consultation is None:
            raise ValueError(f"Consultation introuvable (id={consultation_id}).")
        return consultation
