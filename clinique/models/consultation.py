"""Modèle représentant une consultation médicale pédiatrique."""

from __future__ import annotations

import datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from models.enfant import Enfant
    from models.facture import Facture
    from models.ordonnance import Ordonnance
    from models.pediatre import Pediatre
    from models.rendez_vous import RendezVous


class Consultation:
    """Consultation effectuée par un pédiatre pour un enfant."""

    def __init__(
        self,
        date: datetime.date,
        diagnostic: str,
        observations: str,
        poids: float,
        pediatre: Pediatre,
        enfant: Enfant,
        rendez_vous: RendezVous | None = None,
        ordonnance: Ordonnance | None = None,
        facture: Facture | None = None,
        id: int | None = None,
        version: int = 1,
        updated_at: datetime.datetime | None = None,
    ) -> None:
        """Initialise et valide une consultation médicale."""
        if not diagnostic or not diagnostic.strip():
            raise ValueError("Le diagnostic ne peut pas être vide.")
        if poids <= 0:
            raise ValueError("Le poids mesuré doit être strictement positif.")

        self._id: int | None = id
        self._date: datetime.date = date
        self._diagnostic: str = diagnostic.strip()
        self._observations: str = observations.strip() if observations else ""
        self._poids: float = round(float(poids), 2)
        self._pediatre: Pediatre = pediatre
        self._enfant: Enfant = enfant
        self._rendez_vous: RendezVous | None = rendez_vous
        self._ordonnance: Ordonnance | None = ordonnance
        self._facture: Facture | None = facture
        self._version: int = version
        self._updated_at: datetime.datetime = (
            updated_at if updated_at is not None else datetime.datetime.now()
        )

    @property
    def id(self) -> int | None:
        """Retourne l'identifiant de la consultation."""
        return self._id

    @id.setter
    def id(self, value: int) -> None:
        """Définit l'identifiant de la consultation."""
        self._id = value

    @property
    def date(self) -> datetime.date:
        """Retourne la date de la consultation."""
        return self._date

    @property
    def diagnostic(self) -> str:
        """Retourne le diagnostic posé."""
        return self._diagnostic

    @property
    def observations(self) -> str:
        """Retourne les observations cliniques."""
        return self._observations

    @property
    def poids(self) -> float:
        """Retourne le poids mesuré lors de la consultation (en kg)."""
        return self._poids

    @property
    def pediatre(self) -> Pediatre:
        """Retourne le pédiatre ayant effectué la consultation."""
        return self._pediatre

    @property
    def enfant(self) -> Enfant:
        """Retourne l'enfant ayant subi la consultation."""
        return self._enfant

    @property
    def rendez_vous(self) -> RendezVous | None:
        """Retourne le rendez-vous associé à cette consultation."""
        return self._rendez_vous

    @property
    def ordonnance(self) -> Ordonnance | None:
        """Retourne l'ordonnance éventuellement produite."""
        return self._ordonnance

    @ordonnance.setter
    def ordonnance(self, value: Ordonnance | None) -> None:
        """Associe une ordonnance à la consultation."""
        self._ordonnance = value

    @property
    def facture(self) -> Facture | None:
        """Retourne la facture générée pour la consultation."""
        return self._facture

    @facture.setter
    def facture(self, value: Facture | None) -> None:
        """Associe une facture à la consultation."""
        self._facture = value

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

    def generer_compte_rendu(self) -> str:
        """Génère le compte-rendu complet et formaté de la consultation."""
        lignes = [
            "=========================================",
            "      COMPTE-RENDU DE CONSULTATION       ",
            "=========================================",
            f"Date         : {self._date.strftime('%d/%m/%Y')}",
            f"Patient      : {self._enfant.get_nom_complet()} ({self._enfant.get_age()} ans)",
            f"Pédiatre     : Dr. {self._pediatre.get_nom_complet()} ({self._pediatre.specialite})",
            f"Poids mesuré : {self._poids:.2f} kg",
            f"Diagnostic   : {self._diagnostic}",
            f"Observations : {self._observations or 'Aucune observation particulière.'}",
        ]
        if self._ordonnance is not None:
            lignes.extend(
                [
                    "",
                    "Ordonnance associée :",
                    f"  Médicaments : {', '.join(self._ordonnance.medicaments)}",
                    f"  Posologie   : {self._ordonnance.posologie}",
                ]
            )
        if self._facture is not None:
            lignes.append(
                f"\nFacture      : {self._facture.numero} ({self._facture.montant:.2f} € - {self._facture.statut.value})"
            )
        lignes.append("=========================================")
        return "\n".join(lignes)

    def __str__(self) -> str:
        """Retourne une représentation lisible de la consultation."""
        return (
            f"Consultation du {self._date.strftime('%d/%m/%Y')} - "
            f"{self._enfant.get_nom_complet()} ({self._diagnostic})"
        )

    def __repr__(self) -> str:
        """Retourne une représentation technique de la consultation."""
        return f"Consultation(id={self._id!r}, date={self._date!r}, poids={self._poids!r})"
