"""Service d'authentification (parents web avec mot de passe + personnel desktop)."""

import os
import re

from werkzeug.security import check_password_hash, generate_password_hash

from exceptions import AuthentificationError
from models.parent import Parent
from models.pediatre import Pediatre
from models.personne import Personne
from models.secretaire import Secretaire
from repositories.login_attempt_repository import LoginAttemptRepository
from repositories.parent_repository import ParentRepository
from repositories.pediatre_repository import PediatreRepository
from repositories.secretaire_repository import SecretaireRepository

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def is_staff_password_required() -> bool:
    """Indique si la connexion desktop (Secretaire/Pediatre) exige un mot de passe."""
    return os.environ.get("REQUIRE_STAFF_PASSWORD", "false").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    )


class AuthService:
    """Gère l'authentification web sécurisée des parents et la session du personnel."""

    ROLES: tuple[str, ...] = ("Parent", "Secretaire", "Pediatre")
    STAFF_ROLES: tuple[str, ...] = ("Secretaire", "Pediatre")

    def __init__(
        self,
        parent_repo: ParentRepository | None = None,
        secretaire_repo: SecretaireRepository | None = None,
        pediatre_repo: PediatreRepository | None = None,
        login_attempt_repo: LoginAttemptRepository | None = None,
    ) -> None:
        """Initialise le service avec les repositories des acteurs et tentatives."""
        self._parent_repo = parent_repo if parent_repo is not None else ParentRepository()
        self._secretaire_repo = (
            secretaire_repo if secretaire_repo is not None else SecretaireRepository()
        )
        self._pediatre_repo = (
            pediatre_repo if pediatre_repo is not None else PediatreRepository()
        )
        self._login_attempt_repo = (
            login_attempt_repo
            if login_attempt_repo is not None
            else LoginAttemptRepository()
        )
        self._utilisateur_courant: Personne | None = None
        self._role_courant: str | None = None

    @property
    def utilisateur_courant(self) -> Personne | None:
        """Retourne l'utilisateur actuellement connecté sur l'interface desktop."""
        return self._utilisateur_courant

    @property
    def role_courant(self) -> str | None:
        """Retourne le rôle de l'utilisateur connecté sur l'interface desktop."""
        return self._role_courant

    def get_utilisateurs_par_role(self, role: str) -> list[Personne]:
        """Retourne la liste des utilisateurs disponibles pour un rôle donné."""
        if role == "Parent":
            return list(self._parent_repo.get_all())
        if role == "Secretaire":
            return list(self._secretaire_repo.get_all())
        if role == "Pediatre":
            return list(self._pediatre_repo.get_all())
        raise AuthentificationError(f"Rôle inconnu : {role}")

    def get_parents(self) -> list[Parent]:
        """Retourne tous les parents enregistrés."""
        return self._parent_repo.get_all()

    def get_parent_by_id(self, parent_id: int) -> Parent | None:
        """Retourne un parent par son identifiant."""
        return self._parent_repo.get_by_id(parent_id)

    def get_secretaires(self) -> list[Secretaire]:
        """Retourne toutes les secrétaires enregistrées."""
        return self._secretaire_repo.get_all()

    def get_pediatres(self) -> list[Pediatre]:
        """Retourne tous les pédiatres enregistrés."""
        return self._pediatre_repo.get_all()

    def connecter(
        self,
        role: str,
        user_id: int,
        password: str | None = None,
    ) -> Personne:
        """Connecte un utilisateur desktop (vérifie le mot de passe si REQUIRE_STAFF_PASSWORD=true)."""
        utilisateurs = self.get_utilisateurs_par_role(role)
        for user in utilisateurs:
            if user.id == user_id:
                if role in self.STAFF_ROLES and is_staff_password_required():
                    if not password or not user.password_hash or not check_password_hash(
                        user.password_hash, password
                    ):
                        raise AuthentificationError("Mot de passe du personnel incorrect.")
                self._utilisateur_courant = user
                self._role_courant = role
                return user
        raise AuthentificationError(
            f"Aucun utilisateur trouvé pour le rôle {role} avec l'id {user_id}."
        )

    def deconnecter(self) -> None:
        """Ferme la session courante."""
        self._utilisateur_courant = None
        self._role_courant = None

    def register_parent(
        self,
        nom: str,
        prenom: str,
        telephone: str,
        email: str,
        adresse: str,
        password: str,
    ) -> Parent:
        """Inscrit un nouveau compte parent web avec mot de passe haché."""
        nom_p = nom.strip()
        prenom_p = prenom.strip()
        tel_p = telephone.strip()
        email_p = email.strip().lower()
        adresse_p = adresse.strip()

        if not nom_p or not prenom_p or not tel_p or not adresse_p:
            raise AuthentificationError(
                "Tous les champs (nom, prénom, téléphone, adresse, email) sont obligatoires."
            )
        if not _EMAIL_RE.match(email_p):
            raise AuthentificationError("Veuillez saisir une adresse email valide.")
        if len(password) < 8:
            raise AuthentificationError(
                "Le mot de passe doit contenir au moins 8 caractères."
            )
        if self._parent_repo.get_by_email(email_p) is not None:
            raise AuthentificationError(
                "Cette adresse email est déjà utilisée par un autre compte."
            )

        parent = Parent(
            nom=nom_p,
            prenom=prenom_p,
            telephone=tel_p,
            adresse=adresse_p,
            email=email_p,
            password_hash=generate_password_hash(password),
            must_change_password=False,
        )
        return self._parent_repo.add(parent)

    def authenticate_parent(
        self,
        email: str,
        password: str,
        ip_address: str = "127.0.0.1",
    ) -> Parent:
        """Authentifie un parent par email/mot de passe avec limitation à 5 échecs / 5 min."""
        email_p = email.strip().lower()
        if not email_p or not password:
            raise AuthentificationError("Veuillez saisir votre email et votre mot de passe.")

        locked_until = self._login_attempt_repo.is_locked(email_p, ip_address)
        if locked_until is not None:
            raise AuthentificationError(
                "Trop de tentatives échouées. Compte temporairement bloqué pendant 5 minutes "
                f"(jusqu'à {locked_until.strftime('%H:%M:%S')})."
            )

        parent = self._parent_repo.get_by_email(email_p)
        if (
            parent is None
            or not parent.password_hash
            or not check_password_hash(parent.password_hash, password)
        ):
            failures = self._login_attempt_repo.record_failure(email_p, ip_address)
            if failures >= LoginAttemptRepository.MAX_FAILURES:
                raise AuthentificationError(
                    "Trop de tentatives échouées. Compte temporairement bloqué pendant 5 minutes."
                )
            restant = LoginAttemptRepository.MAX_FAILURES - failures
            raise AuthentificationError(
                f"Email ou mot de passe incorrect ({restant} tentative(s) restante(s))."
            )

        self._login_attempt_repo.clear(email_p, ip_address)
        return parent

    def change_parent_password(
        self,
        parent_id: int,
        old_password: str,
        new_password: str,
    ) -> None:
        """Modifie le mot de passe d'un parent après vérification de l'ancien."""
        parent = self._parent_repo.get_by_id(parent_id)
        if parent is None:
            raise AuthentificationError("Compte parent introuvable.")
        if not parent.password_hash or not check_password_hash(
            parent.password_hash, old_password
        ):
            raise AuthentificationError("Le mot de passe actuel est incorrect.")
        if len(new_password) < 8:
            raise AuthentificationError(
                "Le nouveau mot de passe doit contenir au moins 8 caractères."
            )
        parent.password_hash = generate_password_hash(new_password)
        parent.must_change_password = False
        self._parent_repo.update(parent)
