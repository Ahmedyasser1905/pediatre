"""Stratégie de paiement par assurance maladie / mutuelle."""

from exceptions import PaiementError
from models.paiement.strategie_paiement import StrategiePaiement


class PaiementAssurance(StrategiePaiement):
    """Implémentation du paiement via assurance avec taux de couverture configurable."""

    def __init__(
        self,
        numero_assurance: str,
        taux_couverture: float = 80.0,
        organisme: str = "Assurance Santé",
    ) -> None:
        """Initialise et valide un paiement par assurance."""
        numero_propre = numero_assurance.strip()
        if len(numero_propre) < 5 or not all(
            ch.isalnum() or ch in "-_" for ch in numero_propre
        ):
            raise PaiementError(
                "Le numéro d'assurance doit contenir au moins 5 caractères alphanumériques."
            )
        if not (0.0 < taux_couverture <= 100.0):
            raise PaiementError(
                "Le taux de couverture d'assurance doit être compris entre 0 et 100 %."
            )
        self._numero_assurance: str = numero_propre
        self._taux_couverture: float = float(taux_couverture)
        self._organisme: str = organisme.strip() or "Assurance Santé"

    @property
    def numero_assurance(self) -> str:
        """Retourne le numéro d'assuré."""
        return self._numero_assurance

    @property
    def taux_couverture(self) -> float:
        """Retourne le pourcentage de prise en charge."""
        return self._taux_couverture

    @property
    def organisme(self) -> str:
        """Retourne le nom de l'organisme assureur."""
        return self._organisme

    def get_libelle(self) -> str:
        """Retourne le libellé du mode de paiement."""
        return f"Assurance ({self._taux_couverture:.0f}%)"

    def payer(self, montant: float) -> str:
        """Calcule la part couverte par l'assurance et le reste à charge."""
        self._valider_montant(montant)
        part_assurance = round(montant * (self._taux_couverture / 100.0), 2)
        reste_a_charge = round(montant - part_assurance, 2)
        return (
            f"Prise en charge {self._organisme} n°{self._numero_assurance} "
            f"({self._taux_couverture:.0f}%) : {part_assurance:.2f} € couverts, "
            f"reste à charge réglé : {reste_a_charge:.2f} €"
        )
