"""Classe abstraite représentant une personne de la clinique."""

from abc import ABC


class Personne(ABC):
    """Classe de base abstraite pour Parent, Secretaire et Pediatre."""

    def __init__(
        self,
        nom: str,
        prenom: str,
        telephone: str,
        id: int | None = None,
        email: str | None = None,
        password_hash: str | None = None,
        must_change_password: bool = False,
    ) -> None:
        """Initialise les attributs communs d'une personne."""
        self._id: int | None = id
        self._nom: str = nom
        self._prenom: str = prenom
        self._telephone: str = telephone
        self._email: str | None = email.strip().lower() if email else None
        self._password_hash: str | None = password_hash
        self._must_change_password: bool = bool(must_change_password)

    @property
    def id(self) -> int | None:
        """Retourne l'identifiant de la personne."""
        return self._id

    @id.setter
    def id(self, value: int) -> None:
        """Définit l'identifiant de la personne."""
        self._id = value

    @property
    def nom(self) -> str:
        """Retourne le nom de famille."""
        return self._nom

    @nom.setter
    def nom(self, value: str) -> None:
        """Définit le nom de famille."""
        self._nom = value

    @property
    def prenom(self) -> str:
        """Retourne le prénom."""
        return self._prenom

    @prenom.setter
    def prenom(self, value: str) -> None:
        """Définit le prénom."""
        self._prenom = value

    @property
    def telephone(self) -> str:
        """Retourne le numéro de téléphone."""
        return self._telephone

    @telephone.setter
    def telephone(self, value: str) -> None:
        """Définit le numéro de téléphone."""
        self._telephone = value

    @property
    def email(self) -> str | None:
        """Retourne l'adresse email de connexion."""
        return self._email

    @email.setter
    def email(self, value: str | None) -> None:
        """Définit l'adresse email normalisée."""
        self._email = value.strip().lower() if value else None

    @property
    def password_hash(self) -> str | None:
        """Retourne le hash du mot de passe."""
        return self._password_hash

    @password_hash.setter
    def password_hash(self, value: str | None) -> None:
        """Définit le hash du mot de passe."""
        self._password_hash = value

    @property
    def must_change_password(self) -> bool:
        """Indique si l'utilisateur doit changer son mot de passe."""
        return self._must_change_password

    @must_change_password.setter
    def must_change_password(self, value: bool) -> None:
        """Définit l'indicateur de changement de mot de passe obligatoire."""
        self._must_change_password = bool(value)

    def get_nom_complet(self) -> str:
        """Retourne le prénom et le nom complet de la personne."""
        return f"{self._prenom} {self._nom}".strip()

    def __repr__(self) -> str:
        """Retourne une représentation technique de la personne."""
        return (
            f"{self.__class__.__name__}(id={self._id!r}, "
            f"nom={self._nom!r}, prenom={self._prenom!r})"
        )
