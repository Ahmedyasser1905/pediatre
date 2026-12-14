"""Modèle représentant une secrétaire médicale de la clinique."""

from __future__ import annotations

import datetime
from typing import TYPE_CHECKING

from models.facture import Facture
from models.personne import Personne

if TYPE_CHECKING:
    from models.consultation import Consultation
    from models.enfant import Enfant
    from models.parent import Parent
    from models.pediatre import Pediatre
    from models.rendez_vous import RendezVous
    from services.facturation_service import FacturationService
    from services.rendez_vous_service import RendezVousService


class Secretaire(Personne):
    """Secrétaire gérant le planning, les rendez-vous et la facturation."""

    def __init__(
        self,
        nom: str,
        prenom: str,
        telephone: str,
        service_rdv: RendezVousService | None = None,
        service_facturation: FacturationService | None = None,
        id: int | None = None,
        email: str | None = None,
        password_hash: str | None = None,
        must_change_password: bool = False,
    ) -> None:
        """Initialise une secrétaire (dépendance uniquement sur RendezVous)."""
        super().__init__(
            nom=nom,
            prenom=prenom,
            telephone=telephone,
            id=id,
            email=email,
            password_hash=password_hash,
            must_change_password=must_change_password,
        )
        self._service_rdv: RendezVousService | None = service_rdv
        self._service_facturation: FacturationService | None = service_facturation

    def set_service_rdv(self, service: RendezVousService) -> None:
        """Associe un service de gestion des rendez-vous à la secrétaire."""
        self._service_rdv = service

    def set_service_facturation(self, service: FacturationService) -> None:
        """Associe un service de facturation à la secrétaire."""
        self._service_facturation = service

    def gerer_planning(
        self,
        pediatre: Pediatre,
        date: datetime.date,
        service: RendezVousService | None = None,
    ) -> list[RendezVous]:
        """Consulte et retourne le planning du jour d'un pédiatre."""
        svc = service or self._service_rdv
        if svc is None:
            raise ValueError(
                "Un RendezVousService doit être fourni ou configuré sur la secrétaire."
            )
        return svc.planning_du_jour(pediatre=pediatre, date=date)

    def enregistrer_rdv(
        self,
        parent: Parent,
        enfant: Enfant,
        pediatre: Pediatre,
        date: datetime.date,
        heure: datetime.time,
        motif: str,
        duree_minutes: int = 30,
        service: RendezVousService | None = None,
    ) -> RendezVous:
        """Enregistre un rendez-vous pour le compte d'un parent."""
        svc = service or self._service_rdv
        if svc is None:
            raise ValueError(
                "Un RendezVousService doit être fourni ou configuré sur la secrétaire."
            )
        return svc.prendre_rdv(
            parent=parent,
            enfant=enfant,
            pediatre=pediatre,
            date=date,
            heure=heure,
            motif=motif,
            duree_minutes=duree_minutes,
            acteur_role="SECRETAIRE",
            acteur_id=self._id,
        )

    def confirmer_rdv(
        self,
        rdv_id: int,
        service: RendezVousService | None = None,
        expected_version: int | None = None,
    ) -> RendezVous:
        """Confirme un rendez-vous via RendezVousService."""
        svc = service or self._service_rdv
        if svc is None:
            raise ValueError(
                "Un RendezVousService doit être fourni ou configuré sur la secrétaire."
            )
        return svc.confirmer_rdv(
            rdv_id,
            expected_version=expected_version,
            acteur_role="SECRETAIRE",
            acteur_id=self._id,
        )

    def emettre_facture(
        self,
        consultation: Consultation,
        montant: float = 50.0,
        service: FacturationService | None = None,
    ) -> Facture:
        """Émet une facture à partir d'une consultation."""
        svc = service or self._service_facturation
        if svc is not None:
            return svc.emettre_facture(
                consultation=consultation,
                montant=montant,
                acteur_role="SECRETAIRE",
                acteur_id=self._id,
            )
        if consultation.facture is not None:
            return consultation.facture
        facture = Facture(montant=montant, consultation=consultation)
        consultation.facture = facture
        return facture

    def __str__(self) -> str:
        """Retourne une représentation lisible de la secrétaire."""
        return f"Secrétaire: {self.get_nom_complet()}"
