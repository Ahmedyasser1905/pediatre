"""Stratégie de paiement par carte bancaire."""

from exceptions import PaiementError
from models.paiement.strategie_paiement import StrategiePaiement


class PaiementCarte(StrategiePaiement):
    """Implémentation du paiement par carte bancaire (16 chiffres validés)."""

    def __init__(
        self,
        numero_carte: str,
        titulaire: str = "",
        date_expiration: str = "",
    ) -> None:
        """Initialise et valide un paiement par carte bancaire."""
        chiffres = numero_carte.replace(" ", "").replace("-", "")
        if len(chiffres) != 16 or not chiffres.isdigit():
            raise PaiementError(
                "Le numéro de carte bancaire doit contenir exactement 16 chiffres."
            )
        self._numero_carte: str = chiffres
        self._titulaire: str = titulaire.strip()
        self._date_expiration: str = date_expiration.strip()

    @property
    def numero_masque(self) -> str:
        """Retourne le numéro de carte masqué (4 derniers chiffres visibles)."""
        return f"**** **** **** {self._numero_carte[-4:]}"

    @property
    def titulaire(self) -> str:
        """Retourne le nom du titulaire de la carte."""
        return self._titulaire

    def get_libelle(self) -> str:
        """Retourne le libellé du mode de paiement."""
        return "Carte bancaire"

    def payer(self, montant: float) -> str:
        """Valide le montant et exécute le paiement par carte bancaire."""
        self._valider_montant(montant)
        titulaire_info = f" - {self._titulaire}" if self._titulaire else ""
        return (
            f"Paiement par carte ({self.numero_masque}{titulaire_info}) "
            f"de {montant:.2f} € accepté"
        )
