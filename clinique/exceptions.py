"""Exceptions métier personnalisées pour l'application de la clinique."""


class RendezVousError(Exception):
    """Exception de base pour les erreurs liées aux rendez-vous."""


class CreneauIndisponibleError(RendezVousError):
    """Levée lorsque le créneau demandé chevauche un rendez-vous existant."""


class TransitionInvalideError(RendezVousError):
    """Levée lors d'une transition d'état invalide sur un rendez-vous."""


class EnfantNonAutoriseError(RendezVousError):
    """Levée lorsque l'enfant concerné n'est pas rattaché au parent."""


class RendezVousIntrouvableError(RendezVousError):
    """Levée lorsqu'un rendez-vous demandé est introuvable."""


class ConflitDeMiseAJourError(RendezVousError):
    """Levée lors d'un conflit de verrouillage optimiste (version obsolète)."""


class PaiementError(Exception):
    """Levée lors d'une erreur de validation ou de traitement d'un paiement."""


class AuthentificationError(Exception):
    """Levée lorsqu'une tentative d'authentification échoue."""


class BaseDeDonneesVerrouilleeError(Exception):
    """Levée lorsque SQLite reste verrouillé après plusieurs tentatives."""
