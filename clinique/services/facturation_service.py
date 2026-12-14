"""Service métier de facturation et encaissement."""

import datetime
from types import SimpleNamespace

from database.db import DatabaseManager, get_db
from exceptions import ConflitDeMiseAJourError, PaiementError
from models.consultation import Consultation
from models.facture import Facture
from models.paiement.strategie_paiement import StrategiePaiement
from models.statut_facture import StatutFacture
from repositories.facture_repository import FactureRepository
from services.notification_service import NotificationService


class FacturationService:
    """Gère l'émission atomique des factures, l'encaissement et l'édition de reçus."""

    def __init__(
        self,
        facture_repo: FactureRepository | None = None,
        notification_service: NotificationService | None = None,
        db: DatabaseManager | None = None,
    ) -> None:
        """Initialise le service avec ses repositories SQLite."""
        manager = db if db is not None else get_db()
        self._db = manager
        self._facture_repo = (
            facture_repo if facture_repo is not None else FactureRepository(manager)
        )
        self._notif_service = (
            notification_service
            if notification_service is not None
            else NotificationService(db=manager)
        )

    def emettre_facture(
        self,
        consultation: Consultation,
        montant: float = 50.0,
        emit_event: bool = True,
        acteur_role: str | None = None,
        acteur_id: int | None = None,
    ) -> Facture:
        """Crée une facture unique (UNIQUE consultation_id) avec n° F-AAAA-XXXX et notifie."""
        if consultation.id is None:
            raise PaiementError("La consultation doit être enregistrée avant la facturation.")
        with self._db.transaction(immediate=True) as conn:
            existante = self._facture_repo.get_by_consultation_id(consultation.id)
            if existante is not None:
                raise PaiementError(
                    f"Une facture ({existante.numero}) existe déjà pour cette consultation."
                )
            facture = Facture(montant=montant, consultation=consultation)
            self._facture_repo.add_for_consultation(facture, consultation.id)
            consultation.facture = facture
            if emit_event and acteur_role is not None:
                rdv_ctx = consultation.rendez_vous
                if rdv_ctx is None and consultation.enfant.parent is not None:
                    rdv_ctx = SimpleNamespace(
                        id=None,
                        date=consultation.date,
                        heure=datetime.time(0, 0),
                        parent=consultation.enfant.parent,
                        pediatre=consultation.pediatre,
                        enfant=consultation.enfant,
                    )
                if rdv_ctx is not None:
                    self._notif_service.notify(
                        conn=conn,
                        notif_type="FACTURE_EMISE",
                        rdv=rdv_ctx,
                        actor_role=acteur_role,
                        actor_id=acteur_id,
                        extra_info={
                            "numero": facture.numero,
                            "montant": facture.montant,
                        },
                    )
        return facture

    def payer_facture(
        self,
        facture_id: int,
        strategie: StrategiePaiement,
        expected_version: int | None = None,
        emit_event: bool = True,
    ) -> str:
        """Règle une facture sous BEGIN IMMEDIATE + verrouillage optimiste et retourne le reçu."""
        with self._db.transaction(immediate=True):
            facture = self.get_facture_by_id(facture_id)
            if expected_version is not None and facture.version != expected_version:
                raise ConflitDeMiseAJourError(
                    "Cette facture a été modifiée par un autre utilisateur, la liste va être actualisée"
                )
            facture.payer(strategie)
            self._facture_repo.update(facture)
            self._facture_repo.save_paiement(facture, strategie)
            return facture.generer_recu()

    def generer_recu(self, facture_id: int) -> str:
        """Retourne le reçu d'une facture déjà réglée."""
        facture = self.get_facture_by_id(facture_id)
        return facture.generer_recu()

    def get_facture_by_id(self, facture_id: int) -> Facture:
        """Recherche une facture par ID ou lève PaiementError."""
        facture = self._facture_repo.get_by_id(facture_id)
        if facture is None:
            raise PaiementError(f"Facture introuvable (id={facture_id}).")
        return facture

    def get_factures_impayees(self) -> list[Facture]:
        """Retourne toutes les factures en attente de paiement."""
        return self._facture_repo.get_by_statut(StatutFacture.EN_ATTENTE)

    def get_toutes_factures(self) -> list[Facture]:
        """Retourne toutes les factures enregistrées."""
        return self._facture_repo.get_all()

    def get_factures_parent(self, parent_id: int) -> list[Facture]:
        """Retourne toutes les factures des enfants d'un parent donné."""
        return self._facture_repo.get_by_parent(parent_id)
