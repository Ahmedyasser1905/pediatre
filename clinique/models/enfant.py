"""Modèle représentant un enfant patient de la clinique."""

from __future__ import annotations

import datetime
from typing import TYPE_CHECKING, Callable

from models.dossier_medical import DossierMedical

if TYPE_CHECKING:
    from models.consultation import Consultation
    from models.parent import Parent


class Enfant:
    """Enfant pris en charge par la clinique pédiatrique."""

    def __init__(
        self,
        nom: str,
        prenom: str,
        date_naissance: datetime.date,
        sexe: str,
        allergies: list[str] | None = None,
        parent: Parent | None = None,
        antecedents: list[str] | None = None,
        vaccinations: list[str] | None = None,
        id: int | None = None,
    ) -> None:
        """Initialise un enfant et crée son DossierMedical par composition."""
        if not nom or not nom.strip():
            raise ValueError("Le nom de l'enfant ne peut pas être vide.")
        if not prenom or not prenom.strip():
            raise ValueError("Le prénom de l'enfant ne peut pas être vide.")
        if date_naissance > datetime.date.today():
            raise ValueError("La date de naissance ne peut pas être dans le futur.")
        if not sexe or not sexe.strip():
            raise ValueError("Le sexe de l'enfant doit être renseigné.")

        self._id: int | None = id
        self._nom: str = nom.strip()
        self._prenom: str = prenom.strip()
        self._date_naissance: datetime.date = date_naissance
        self._sexe: str = sexe.strip()
        self._allergies: list[str] = (
            [a.strip() for a in allergies if a.strip()] if allergies else []
        )
        self._parent: Parent | None = parent
        self._parent_loader: Callable[[], Parent | None] | None = None
        # Composition 1*--1 : DossierMedical créé à l'instanciation de l'Enfant
        self._dossier_medical: DossierMedical | None = DossierMedical(
            antecedents=antecedents,
            vaccinations=vaccinations,
        )
        self._consultations: list[Consultation] = []
        self._consultations_loader: Callable[[], list[Consultation]] | None = None

    @property
    def id(self) -> int | None:
        """Retourne l'identifiant de l'enfant."""
        return self._id

    @id.setter
    def id(self, value: int) -> None:
        """Définit l'identifiant de l'enfant."""
        self._id = value

    @property
    def nom(self) -> str:
        """Retourne le nom de famille de l'enfant."""
        return self._nom

    @nom.setter
    def nom(self, value: str) -> None:
        """Met à jour le nom de famille de l'enfant."""
        if not value.strip():
            raise ValueError("Le nom de l'enfant ne peut pas être vide.")
        self._nom = value.strip()

    @property
    def prenom(self) -> str:
        """Retourne le prénom de l'enfant."""
        return self._prenom

    @prenom.setter
    def prenom(self, value: str) -> None:
        """Met à jour le prénom de l'enfant."""
        if not value.strip():
            raise ValueError("Le prénom de l'enfant ne peut pas être vide.")
        self._prenom = value.strip()

    @property
    def date_naissance(self) -> datetime.date:
        """Retourne la date de naissance de l'enfant."""
        return self._date_naissance

    @date_naissance.setter
    def date_naissance(self, value: datetime.date) -> None:
        """Met à jour la date de naissance de l'enfant."""
        if value > datetime.date.today():
            raise ValueError("La date de naissance ne peut pas être dans le futur.")
        self._date_naissance = value

    @property
    def sexe(self) -> str:
        """Retourne le sexe de l'enfant."""
        return self._sexe

    @sexe.setter
    def sexe(self, value: str) -> None:
        """Met à jour le sexe de l'enfant."""
        if not value.strip():
            raise ValueError("Le sexe de l'enfant doit être renseigné.")
        self._sexe = value.strip()

    @property
    def allergies(self) -> list[str]:
        """Retourne la liste des allergies connues."""
        return list(self._allergies)

    @allergies.setter
    def allergies(self, value: list[str]) -> None:
        """Remplace la liste des allergies connues."""
        self._allergies = [a.strip() for a in value if a.strip()]

    @property
    def parent(self) -> Parent | None:
        """Retourne le parent responsable de l'enfant (chargement paresseux si configuré)."""
        if self._parent is None and self._parent_loader is not None:
            self._parent = self._parent_loader()
        return self._parent

    @parent.setter
    def parent(self, value: Parent | None) -> None:
        """Définit la référence vers le parent responsable."""
        self._parent = value

    def set_parent_loader(self, loader: Callable[[], Parent | None]) -> None:
        """Configure un chargeur paresseux pour la relation vers Parent."""
        self._parent_loader = loader

    @property
    def dossier_medical(self) -> DossierMedical:
        """Retourne le dossier médical possédé par l'enfant."""
        if self._dossier_medical is None:
            raise ValueError("Le dossier médical de cet enfant a été supprimé.")
        return self._dossier_medical

    @property
    def consultations(self) -> list[Consultation]:
        """Retourne la liste des consultations subies par l'enfant."""
        if not self._consultations and self._consultations_loader is not None:
            return self._consultations_loader()
        return list(self._consultations)

    def set_consultations_loader(self, loader: Callable[[], list[Consultation]]) -> None:
        """Configure un chargeur paresseux pour l'historique des consultations."""
        self._consultations_loader = loader

    def ajouter_consultation(self, consultation: Consultation) -> None:
        """Enregistre une consultation effectuée pour cet enfant."""
        if consultation not in self._consultations:
            self._consultations.append(consultation)

    def get_nom_complet(self) -> str:
        """Retourne le prénom et le nom complet de l'enfant."""
        return f"{self._prenom} {self._nom}".strip()

    def get_age(self, reference_date: datetime.date | None = None) -> int:
        """Calcule l'âge exact en années en tenant compte du jour d'anniversaire."""
        aujourd_hui = reference_date if reference_date is not None else datetime.date.today()
        age = aujourd_hui.year - self._date_naissance.year
        if (aujourd_hui.month, aujourd_hui.day) < (
            self._date_naissance.month,
            self._date_naissance.day,
        ):
            age -= 1
        return max(0, age)

    def detruire_dossier(self) -> None:
        """Détruit explicitement le dossier médical (composition 1*--1)."""
        self._dossier_medical = None

    def __del__(self) -> None:
        """Libère le dossier médical à la destruction de l'enfant."""
        self._dossier_medical = None

    def __str__(self) -> str:
        """Retourne une description lisible de l'enfant."""
        return (
            f"{self.get_nom_complet()} "
            f"({self.get_age()} ans, né(e) le {self._date_naissance.isoformat()})"
        )

    def __repr__(self) -> str:
        """Retourne une représentation technique de l'enfant."""
        return (
            f"Enfant(id={self._id!r}, nom={self._nom!r}, "
            f"prenom={self._prenom!r}, date_naissance={self._date_naissance!r})"
        )
