"""Exports des modèles du domaine de la clinique pédiatrique."""

from models.consultation import Consultation
from models.dossier_medical import DossierMedical
from models.enfant import Enfant
from models.facture import Facture
from models.ordonnance import Ordonnance
from models.paiement import (
    PaiementAssurance,
    PaiementCarte,
    PaiementEspeces,
    StrategiePaiement,
)
from models.parent import Parent
from models.pediatre import Pediatre
from models.personne import Personne
from models.rendez_vous import RendezVous
from models.secretaire import Secretaire
from models.statut_facture import StatutFacture
from models.statut_rdv import StatutRDV

__all__ = [
    "Consultation",
    "DossierMedical",
    "Enfant",
    "Facture",
    "Ordonnance",
    "PaiementAssurance",
    "PaiementCarte",
    "PaiementEspeces",
    "Parent",
    "Pediatre",
    "Personne",
    "RendezVous",
    "Secretaire",
    "StatutFacture",
    "StatutRDV",
    "StrategiePaiement",
]
