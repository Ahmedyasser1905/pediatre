"""Modèle représentant un parent responsable d'un ou plusieurs enfants."""

from __future__ import annotations

import datetime
from typing import TYPE_CHECKING, Callable

from exceptions import RendezVousError, RendezVousIntrouvableError
from models.personne import Personne

if TYPE_CHECKING:
    from models.enfant import Enfant
    from models.pediatre import Pediatre
    from models.rendez_vous import RendezVous
    from services.enfant_service import EnfantService
    from services.rendez_vous_service import RendezVousService


class Parent(Personne):
    """Parent inscrit à la clinique pédiatrique."""

    def __init__(
        self,
        nom: str,
        prenom: str,
        telephone: str,
        adresse: str,
        enfants: list[Enfant] | None = None,
        service_rdv: RendezVousService | None = None,
        service_enfant: EnfantService | None = None,
        id: int | None = None,
        email: str | None = None,
        password_hash: str | None = None,
        must_change_password: bool = False,
    ) -> None:
        """Initialise un parent avec son adresse, email et enfants éventuels."""
        super().__init__(
            nom=nom,
            prenom=prenom,
            telephone=telephone,
            id=id,
            email=email,
            password_hash=password_hash,
            must_change_password=must_change_password,
        )
        self._adresse: str = adresse
        self._enfants: list[Enfant] = []
        self._enfants_loader: Callable[[], list[Enfant]] | None = None
        self._rendez_vous: list[RendezVous] = []
        self._rdv_loader: Callable[[], list[RendezVous]] | None = None
        self._service_rdv: RendezVousService | None = service_rdv
        self._service_enfant: EnfantService | None = service_enfant
        if enfants:
            for enfant in enfants:
                self._attacher_enfant(enfant)

    @property
    def adresse(self) -> str:
        """Retourne l'adresse postale du parent."""
        return self._adresse

    @adresse.setter
    def adresse(self, value: str) -> None:
        """Définit l'adresse postale du parent."""
        self._adresse = value

    @property
    def enfants(self) -> list[Enfant]:
        """Retourne la liste des enfants dont le parent est responsable."""
        if not self._enfants and self._enfants_loader is not None:
            return self._enfants_loader()
        return list(self._enfants)

    def set_enfants_loader(self, loader: Callable[[], list[Enfant]]) -> None:
        """Configure un chargeur paresseux pour les enfants du parent."""
        self._enfants_loader = loader

    @property
    def rendez_vous(self) -> list[RendezVous]:
        """Retourne la liste des rendez-vous pris par le parent."""
        if not self._rendez_vous and self._rdv_loader is not None:
            return self._rdv_loader()
        return list(self._rendez_vous)

    def set_rdv_loader(self, loader: Callable[[], list[RendezVous]]) -> None:
        """Configure un chargeur paresseux pour les rendez-vous du parent."""
        self._rdv_loader = loader

    def set_service_rdv(self, service: RendezVousService) -> None:
        """Associe un service de gestion de rendez-vous au parent."""
        self._service_rdv = service

    def set_service_enfant(self, service: EnfantService) -> None:
        """Associe un service de gestion des enfants au parent."""
        self._service_enfant = service

    def _attacher_enfant(self, enfant: Enfant) -> None:
        """Lie localement l'enfant et maintient la référence inverse."""
        if enfant not in self._enfants:
            self._enfants.append(enfant)
        enfant.parent = self

    def inscrire_enfant(
        self,
        enfant: Enfant,
        service: EnfantService | None = None,
    ) -> Enfant:
        """Inscrit un enfant sous la responsabilité de ce parent."""
        svc = service or self._service_enfant
        if svc is not None:
            return svc.inscrire_enfant(self, enfant)
        self._attacher_enfant(enfant)
        return enfant

    def retirer_enfant(self, enfant: Enfant) -> None:
        """Détache un enfant de la liste du parent."""
        if enfant in self._enfants:
            self._enfants.remove(enfant)
        if enfant.parent is self:
            enfant.parent = None

    def ajouter_rendez_vous(self, rdv: RendezVous) -> None:
        """Enregistre localement un rendez-vous pris par ce parent."""
        if rdv not in self._rendez_vous:
            self._rendez_vous.append(rdv)

    def prendre_rdv(
        self,
        enfant: Enfant,
        pediatre: Pediatre,
        date: datetime.date,
        heure: datetime.time,
        motif: str,
        duree_minutes: int = 30,
        service: RendezVousService | None = None,
    ) -> RendezVous:
        """Prend un rendez-vous via le service RendezVousService."""
        svc = service or self._service_rdv
        if svc is None:
            raise ValueError(
                "Un RendezVousService doit être fourni ou configuré sur le parent."
            )
        return svc.prendre_rdv(
            parent=self,
            enfant=enfant,
            pediatre=pediatre,
            date=date,
            heure=heure,
            motif=motif,
            duree_minutes=duree_minutes,
            acteur_role="PARENT",
            acteur_id=self._id,
        )

    def annuler_rdv(
        self,
        rdv: RendezVous,
        service: RendezVousService | None = None,
    ) -> RendezVous:
        """Annule un rendez-vous appartenant à ce parent via RendezVousService."""
        svc = service or self._service_rdv
        if svc is None:
            raise ValueError(
                "Un RendezVousService doit être fourni ou configuré sur le parent."
            )
        if rdv.parent is not self:
            raise RendezVousError("Ce rendez-vous n'appartient pas à ce parent.")
        if rdv.id is None:
            raise RendezVousIntrouvableError(
                "Ce rendez-vous n'a pas encore été enregistré."
            )
        updated = svc.annuler_rdv(
            rdv.id,
            expected_version=rdv.version,
            acteur_role="PARENT",
            acteur_id=self._id,
        )
        rdv._statut = updated.statut
        rdv.version = updated.version
        return updated

    def __str__(self) -> str:
        """Retourne une représentation lisible du parent."""
        return f"Parent: {self.get_nom_complet()} ({self._telephone})"
