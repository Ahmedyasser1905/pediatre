"""Énumération des statuts possibles d'un rendez-vous."""

from enum import Enum


class StatutRDV(Enum):
    """Statut du cycle de vie d'un rendez-vous."""

    EN_ATTENTE = "EN_ATTENTE"
    CONFIRME = "CONFIRME"
    ANNULE = "ANNULE"
    TERMINE = "TERMINE"
