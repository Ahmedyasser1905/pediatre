"""Interface abstraite pour les stratégies de paiement."""

from abc import ABC, abstractmethod

from exceptions import PaiementError


class StrategiePaiement(ABC):
    """Interface du patron Strategy pour le règlement d'une facture."""

    def _valider_montant(self, montant: float) -> None:
        """Vérifie que le montant à payer est strictement positif."""
        if montant <= 0:
            raise PaiementError("Le montant à payer doit être strictement positif.")

    @abstractmethod
    def payer(self, montant: float) -> str:
        """Effectue le paiement du montant donné et retourne un libellé de confirmation."""

    @abstractmethod
    def get_libelle(self) -> str:
        """Retourne le nom lisible du moyen de paiement."""
