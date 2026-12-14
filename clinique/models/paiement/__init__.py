"""Stratégies de paiement (patron Strategy)."""

from models.paiement.paiement_assurance import PaiementAssurance
from models.paiement.paiement_carte import PaiementCarte
from models.paiement.paiement_especes import PaiementEspeces
from models.paiement.strategie_paiement import StrategiePaiement

__all__ = [
    "PaiementAssurance",
    "PaiementCarte",
    "PaiementEspeces",
    "StrategiePaiement",
]
