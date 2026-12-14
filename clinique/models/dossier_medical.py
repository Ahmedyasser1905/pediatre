"""Modèle représentant le dossier médical d'un enfant."""


class DossierMedical:
    """Dossier médical détenu par un enfant (composition 1..1)."""

    def __init__(
        self,
        numero: str = "",
        antecedents: list[str] | None = None,
        vaccinations: list[str] | None = None,
        id: int | None = None,
    ) -> None:
        """Initialise un dossier médical avec numéro, antécédents et vaccins."""
        self._id: int | None = id
        self._numero: str = numero
        self._antecedents: list[str] = (
            [a.strip() for a in antecedents if a.strip()] if antecedents else []
        )
        self._vaccinations: list[str] = (
            [v.strip() for v in vaccinations if v.strip()] if vaccinations else []
        )

    @property
    def id(self) -> int | None:
        """Retourne l'identifiant du dossier médical."""
        return self._id

    @id.setter
    def id(self, value: int) -> None:
        """Définit l'identifiant du dossier médical."""
        self._id = value

    @property
    def numero(self) -> str:
        """Retourne le numéro unique du dossier médical."""
        return self._numero

    @numero.setter
    def numero(self, value: str) -> None:
        """Définit le numéro du dossier médical."""
        self._numero = value

    @property
    def antecedents(self) -> list[str]:
        """Retourne la liste des antécédents médicaux."""
        return list(self._antecedents)

    def add_antecedent(self, antecedent: str) -> None:
        """Ajoute un antécédent médical au dossier s'il est valide et absent."""
        propre = antecedent.strip()
        if not propre:
            raise ValueError("L'antécédent médical ne peut pas être vide.")
        if propre not in self._antecedents:
            self._antecedents.append(propre)

    def remove_antecedent(self, antecedent: str) -> None:
        """Supprime un antécédent médical du dossier s'il existe."""
        propre = antecedent.strip()
        if propre in self._antecedents:
            self._antecedents.remove(propre)

    def add_vaccination(self, vaccination: str) -> None:
        """Ajoute une vaccination au dossier médical."""
        propre = vaccination.strip()
        if not propre:
            raise ValueError("Le libellé de la vaccination ne peut pas être vide.")
        if propre not in self._vaccinations:
            self._vaccinations.append(propre)

    def get_vaccinations(self) -> list[str]:
        """Retourne l'historique des vaccinations de l'enfant."""
        return list(self._vaccinations)

    def __str__(self) -> str:
        """Retourne une description lisible du dossier médical."""
        return (
            f"Dossier {self._numero} | Antécédents: {len(self._antecedents)} | "
            f"Vaccinations: {len(self._vaccinations)}"
        )

    def __repr__(self) -> str:
        """Retourne une représentation technique du dossier médical."""
        return f"DossierMedical(id={self._id!r}, numero={self._numero!r})"
