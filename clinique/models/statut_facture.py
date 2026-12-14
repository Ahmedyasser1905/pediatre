"""Énumération des statuts possibles d'une facture."""

from enum import Enum


class StatutFacture(Enum):
    """Statut de règlement d'une facture."""

    EN_ATTENTE = "EN_ATTENTE"
    PAYEE = "PAYEE"
