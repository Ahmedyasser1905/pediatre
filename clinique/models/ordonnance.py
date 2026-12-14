"""Modèle représentant une ordonnance médicale."""

import datetime


class Ordonnance:
    """Ordonnance produite à l'issue d'une consultation."""

    def __init__(
        self,
        date_emission: datetime.date,
        medicaments: list[str],
        posologie: str,
        id: int | None = None,
    ) -> None:
        """Initialise et valide une ordonnance médicale."""
        meds_propres = [m.strip() for m in medicaments if m and m.strip()]
        if not meds_propres:
            raise ValueError("Une ordonnance doit contenir au moins un médicament.")
        if not posologie or not posologie.strip():
            raise ValueError("La posologie de l'ordonnance ne peut pas être vide.")

        self._id: int | None = id
        self._date_emission: datetime.date = date_emission
        self._medicaments: list[str] = meds_propres
        self._posologie: str = posologie.strip()

    @property
    def id(self) -> int | None:
        """Retourne l'identifiant de l'ordonnance."""
        return self._id

    @id.setter
    def id(self, value: int) -> None:
        """Définit l'identifiant de l'ordonnance."""
        self._id = value

    @property
    def date_emission(self) -> datetime.date:
        """Retourne la date d'émission de l'ordonnance."""
        return self._date_emission

    @property
    def medicaments(self) -> list[str]:
        """Retourne la liste des médicaments prescrits."""
        return list(self._medicaments)

    @property
    def posologie(self) -> str:
        """Retourne la posologie associée à l'ordonnance."""
        return self._posologie

    def imprimer(self) -> str:
        """Formate et retourne le texte complet de l'ordonnance prête à imprimer."""
        lignes = [
            "=========================================",
            "         CLINIQUE PÉDIATRIQUE            ",
            "              ORDONNANCE                 ",
            "=========================================",
            f"Date d'émission : {self._date_emission.strftime('%d/%m/%Y')}",
            "",
            "Médicaments prescrits :",
        ]
        for idx, med in enumerate(self._medicaments, start=1):
            lignes.append(f"  {idx}. {med}")
        lignes.extend(
            [
                "",
                "Posologie :",
                f"  {self._posologie}",
                "=========================================",
            ]
        )
        return "\n".join(lignes)

    def __str__(self) -> str:
        """Retourne un résumé lisible de l'ordonnance."""
        return (
            f"Ordonnance du {self._date_emission.isoformat()} : "
            f"{', '.join(self._medicaments)}"
        )

    def __repr__(self) -> str:
        """Retourne une représentation technique de l'ordonnance."""
        return f"Ordonnance(id={self._id!r}, date_emission={self._date_emission!r})"
