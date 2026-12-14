"""Modèle principal représentant un rendez-vous médical pédiatrique."""

from __future__ import annotations

import datetime
from typing import TYPE_CHECKING

from exceptions import (
    EnfantNonAutoriseError,
    RendezVousError,
    TransitionInvalideError,
)
from models.statut_rdv import StatutRDV

if TYPE_CHECKING:
    from models.enfant import Enfant
    from models.parent import Parent
    from models.pediatre import Pediatre


class RendezVous:
    """Rendez-vous pris par un parent pour un enfant auprès d'un pédiatre."""

    def __init__(
        self,
        date: datetime.date,
        heure: datetime.time,
        motif: str,
        parent: Parent,
        pediatre: Pediatre,
        enfant: Enfant,
        duree_minutes: int = 30,
        statut: StatutRDV = StatutRDV.EN_ATTENTE,
        id: int | None = None,
        date_creation: datetime.datetime | None = None,
        version: int = 1,
        updated_at: datetime.datetime | None = None,
        validate_future: bool = True,
    ) -> None:
        """Initialise et valide un nouveau rendez-vous."""
        if not isinstance(motif, str) or not motif.strip():
            raise RendezVousError("Le motif du rendez-vous ne peut pas être vide.")
        if duree_minutes <= 0:
            raise RendezVousError("La durée du rendez-vous doit être positive.")
        if validate_future and id is None:
            if datetime.datetime.combine(date, heure) < datetime.datetime.now():
                raise RendezVousError(
                    "La date et l'heure du rendez-vous ne peuvent pas être dans le passé."
                )

        enfant_autorise = (
            any(e.id == enfant.id for e in parent.enfants if e.id is not None)
            if enfant.id is not None
            else (enfant in parent.enfants)
        )
        if not enfant_autorise:
            raise EnfantNonAutoriseError(
                f"L'enfant {enfant.get_nom_complet()} n'est pas rattaché au parent "
                f"{parent.get_nom_complet()}."
            )

        self._id: int | None = id
        self._date: datetime.date = date
        self._heure: datetime.time = heure
        self._motif: str = motif.strip()
        self._statut: StatutRDV = statut
        self._parent: Parent = parent
        self._pediatre: Pediatre = pediatre
        self._enfant: Enfant = enfant
        self._duree_minutes: int = duree_minutes
        self._date_creation: datetime.datetime = (
            date_creation if date_creation is not None else datetime.datetime.now()
        )
        self._version: int = version
        self._updated_at: datetime.datetime = (
            updated_at if updated_at is not None else datetime.datetime.now()
        )

    @property
    def id(self) -> int | None:
        """Retourne l'identifiant du rendez-vous."""
        return self._id

    @id.setter
    def id(self, value: int) -> None:
        """Définit l'identifiant du rendez-vous."""
        self._id = value

    @property
    def date(self) -> datetime.date:
        """Retourne la date du rendez-vous."""
        return self._date

    @property
    def heure(self) -> datetime.time:
        """Retourne l'heure de début du rendez-vous."""
        return self._heure

    @property
    def motif(self) -> str:
        """Retourne le motif de la consultation."""
        return self._motif

    @property
    def statut(self) -> StatutRDV:
        """Retourne le statut actuel du rendez-vous."""
        return self._statut

    @property
    def parent(self) -> Parent:
        """Retourne le parent qui a pris le rendez-vous."""
        return self._parent

    @property
    def pediatre(self) -> Pediatre:
        """Retourne le pédiatre qui reçoit le rendez-vous."""
        return self._pediatre

    @property
    def enfant(self) -> Enfant:
        """Retourne l'enfant concerné par le rendez-vous."""
        return self._enfant

    @property
    def duree_minutes(self) -> int:
        """Retourne la durée prévue du rendez-vous en minutes."""
        return self._duree_minutes

    @property
    def date_creation(self) -> datetime.datetime:
        """Retourne la date et l'heure de création du rendez-vous."""
        return self._date_creation

    @property
    def version(self) -> int:
        """Retourne le numéro de version pour le verrouillage optimiste."""
        return self._version

    @version.setter
    def version(self, value: int) -> None:
        """Met à jour le numéro de version."""
        self._version = value

    @property
    def updated_at(self) -> datetime.datetime:
        """Retourne l'horodatage de dernière modification."""
        return self._updated_at

    @updated_at.setter
    def updated_at(self, value: datetime.datetime) -> None:
        """Met à jour l'horodatage de dernière modification."""
        self._updated_at = value

    def confirmer(self) -> None:
        """Confirme un rendez-vous actuellement en attente."""
        if self._statut != StatutRDV.EN_ATTENTE:
            raise TransitionInvalideError(
                f"Impossible de confirmer un rendez-vous au statut {self._statut.value}."
            )
        self._statut = StatutRDV.CONFIRME

    def annuler(self) -> None:
        """Annule un rendez-vous en attente ou confirmé s'il n'est pas passé."""
        if self._statut in (StatutRDV.ANNULE, StatutRDV.TERMINE):
            raise TransitionInvalideError(
                f"Impossible d'annuler un rendez-vous au statut {self._statut.value}."
            )
        if self.est_passe():
            raise TransitionInvalideError(
                "Impossible d'annuler un rendez-vous déjà passé."
            )
        self._statut = StatutRDV.ANNULE

    def terminer(self) -> None:
        """Marque un rendez-vous confirmé comme terminé après la consultation."""
        if self._statut != StatutRDV.CONFIRME:
            raise TransitionInvalideError(
                f"Impossible de terminer un rendez-vous au statut {self._statut.value}."
            )
        self._statut = StatutRDV.TERMINE

    def reprogrammer(
        self,
        nouvelle_date: datetime.date,
        nouvelle_heure: datetime.time,
    ) -> None:
        """Met à jour la date et l'heure d'un rendez-vous actif."""
        if self._statut in (StatutRDV.ANNULE, StatutRDV.TERMINE):
            raise TransitionInvalideError(
                f"Impossible de reprogrammer un rendez-vous au statut {self._statut.value}."
            )
        if datetime.datetime.combine(nouvelle_date, nouvelle_heure) < datetime.datetime.now():
            raise RendezVousError(
                "La nouvelle date et heure ne peuvent pas être dans le passé."
            )
        self._date = nouvelle_date
        self._heure = nouvelle_heure

    def est_passe(self) -> bool:
        """Indique si la date et l'heure du rendez-vous sont antérieures à maintenant."""
        return datetime.datetime.combine(self._date, self._heure) < datetime.datetime.now()

    def chevauche(self, autre: RendezVous) -> bool:
        """Retourne True si deux rendez-vous ont lieu le même jour et se chevauchent."""
        if self._date != autre._date:
            return False
        debut_1 = datetime.datetime.combine(self._date, self._heure)
        fin_1 = debut_1 + datetime.timedelta(minutes=self._duree_minutes)
        debut_2 = datetime.datetime.combine(autre._date, autre._heure)
        fin_2 = debut_2 + datetime.timedelta(minutes=autre._duree_minutes)
        return debut_1 < fin_2 and debut_2 < fin_1

    def __str__(self) -> str:
        """Retourne une représentation lisible du rendez-vous."""
        rdv_id = f"#{self._id}" if self._id is not None else "#nouveau"
        return (
            f"RDV {rdv_id} [{self._statut.value}] - "
            f"{self._date.isoformat()} à {self._heure.strftime('%H:%M')} "
            f"({self._duree_minutes} min) | Enfant: {self._enfant.get_nom_complet()} | "
            f"Parent: {self._parent.get_nom_complet()} | "
            f"Pédiatre: {self._pediatre.get_nom_complet()} | Motif: {self._motif}"
        )

    def __repr__(self) -> str:
        """Retourne une représentation technique du rendez-vous."""
        return (
            f"RendezVous(id={self._id!r}, date={self._date!r}, "
            f"heure={self._heure!r}, statut={self._statut!r}, motif={self._motif!r})"
        )
