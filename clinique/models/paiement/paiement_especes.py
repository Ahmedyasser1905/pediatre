"""Stratégie de paiement en espèces."""

from exceptions import PaiementError
from models.paiement.strategie_paiement import StrategiePaiement


class PaiementEspeces(StrategiePaiement):
    """Implémentation du paiement en espèces avec calcul éventuel de la monnaie."""

    def __init__(self, montant_recu: float | None = None) -> None:
        """Initialise un paiement en espèces avec le montant remis optionnel."""
        self._montant_recu: float | None = montant_recu

    @property
    def montant_recu(self) -> float | None:
        """Retourne le montant remis en espèces, ou None si paiement exact."""
        return self._montant_recu

    def get_libelle(self) -> str:
        """Retourne le libellé du mode de paiement."""
        return "Espèces"

    def payer(self, montant: float) -> str:
        """Valide et encaisse le paiement en espèces."""
        self._valider_montant(montant)
        if self._montant_recu is not None:
            if self._montant_recu < montant:
                raise PaiementError(
                    f"Montant remis insuffisant ({self._montant_recu:.2f} € < {montant:.2f} €)."
                )
            monnaie = self._montant_recu - montant
            return (
                f"Paiement en espèces de {montant:.2f} € "
                f"(reçu : {self._montant_recu:.2f} €, rendu : {monnaie:.2f} €)"
            )
        return f"Paiement en espèces de {montant:.2f} €"
