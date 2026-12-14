"""Modèle représentant une facture générée par une consultation."""

from __future__ import annotations

import datetime
from typing import TYPE_CHECKING, Callable

from exceptions import PaiementError
from models.statut_facture import StatutFacture

if TYPE_CHECKING:
    from models.consultation import Consultation
    from models.paiement.strategie_paiement import StrategiePaiement


class Facture:
    """Facture associée à une consultation médicale (1..1)."""

    def __init__(
        self,
        montant: float,
        numero: str = "",
        statut: StatutFacture = StatutFacture.EN_ATTENTE,
        strategie_paiement: StrategiePaiement | None = None,
        consultation: Consultation | None = None,
        date_emission: datetime.date | None = None,
        date_paiement: datetime.datetime | None = None,
        details_paiement: str = "",
        id: int | None = None,
        version: int = 1,
        updated_at: datetime.datetime | None = None,
    ) -> None:
        """Initialise une facture avec montant validé et numéro optionnel."""
        if montant <= 0:
            raise PaiementError("Le montant d'une facture doit être strictement positif.")

        self._id: int | None = id
        self._date_emission: datetime.date = (
            date_emission if date_emission is not None else datetime.date.today()
        )
        self._numero: str = numero
        self._montant: float = round(float(montant), 2)
        self._statut: StatutFacture = statut
        self._strategie_paiement: StrategiePaiement | None = strategie_paiement
        self._consultation: Consultation | None = consultation
        self._consultation_loader: Callable[[], Consultation | None] | None = None
        self._date_paiement: datetime.datetime | None = date_paiement
        self._details_paiement: str = details_paiement
        self._version: int = version
        self._updated_at: datetime.datetime = (
            updated_at if updated_at is not None else datetime.datetime.now()
        )

    @property
    def id(self) -> int | None:
        """Retourne l'identifiant de la facture."""
        return self._id

    @id.setter
    def id(self, value: int) -> None:
        """Définit l'identifiant de la facture."""
        self._id = value

    @property
    def numero(self) -> str:
        """Retourne le numéro de facture."""
        return self._numero

    @numero.setter
    def numero(self, value: str) -> None:
        """Définit le numéro de facture."""
        self._numero = value

    @property
    def montant(self) -> float:
        """Retourne le montant de la facture."""
        return self._montant

    @property
    def statut(self) -> StatutFacture:
        """Retourne le statut de paiement de la facture."""
        return self._statut

    @property
    def strategie_paiement(self) -> StrategiePaiement | None:
        """Retourne la stratégie de paiement utilisée."""
        return self._strategie_paiement

    @strategie_paiement.setter
    def strategie_paiement(self, value: StrategiePaiement | None) -> None:
        """Définit la stratégie de paiement de la facture."""
        self._strategie_paiement = value

    @property
    def consultation(self) -> Consultation | None:
        """Retourne la consultation associée à la facture."""
        if self._consultation is None and self._consultation_loader is not None:
            self._consultation = self._consultation_loader()
        return self._consultation

    @consultation.setter
    def consultation(self, value: Consultation | None) -> None:
        """Associe une consultation à la facture."""
        self._consultation = value

    def set_consultation_loader(self, loader: Callable[[], Consultation | None]) -> None:
        """Configure un chargeur paresseux pour la consultation associée."""
        self._consultation_loader = loader

    @property
    def date_emission(self) -> datetime.date:
        """Retourne la date d'émission de la facture."""
        return self._date_emission

    @property
    def date_paiement(self) -> datetime.datetime | None:
        """Retourne la date et l'heure du paiement si payée."""
        return self._date_paiement

    @property
    def details_paiement(self) -> str:
        """Retourne le détail du règlement."""
        return self._details_paiement

    @property
    def version(self) -> int:
        """Retourne le numéro de version pour le verrouillage optimiste."""
        return self._version

    @version.setter
    def version(self, value: int) -> None:
        """Met à jour le numéro de version."""
        self._version = value

    @property
    def updated_at(self) -> datetime.datetime:
        """Retourne l'horodatage de dernière modification."""
        return self._updated_at

    @updated_at.setter
    def updated_at(self, value: datetime.datetime) -> None:
        """Met à jour l'horodatage de dernière modification."""
        self._updated_at = value

    def payer(self, strategie: StrategiePaiement | None = None) -> str:
        """Règle la facture en exécutant la stratégie de paiement configurée."""
        if self._statut == StatutFacture.PAYEE:
            raise PaiementError(f"La facture {self._numero} est déjà payée.")
        strat = strategie if strategie is not None else self._strategie_paiement
        if strat is None:
            raise PaiementError("Aucune stratégie de paiement n'a été fournie.")

        details = strat.payer(self._montant)
        self._strategie_paiement = strat
        self._statut = StatutFacture.PAYEE
        self._date_paiement = datetime.datetime.now()
        self._details_paiement = details
        return details

    def generer_recu(self) -> str:
        """Génère le reçu détaillé d'une facture payée."""
        if self._statut != StatutFacture.PAYEE:
            raise PaiementError(
                f"Impossible de générer un reçu : la facture {self._numero} est en attente."
            )
        mode = (
            self._strategie_paiement.get_libelle()
            if self._strategie_paiement is not None
            else "Non précisé"
        )
        date_p = (
            self._date_paiement.strftime("%d/%m/%Y à %H:%M")
            if self._date_paiement is not None
            else "-"
        )
        patient_ligne = ""
        cons = self.consultation
        if cons is not None:
            patient_ligne = (
                f"Patient        : {cons.enfant.get_nom_complet()}\n"
                f"Pédiatre       : Dr. {cons.pediatre.get_nom_complet()}\n"
            )
        return (
            "=========================================\n"
            "         CLINIQUE PÉDIATRIQUE            \n"
            "           REÇU DE PAIEMENT              \n"
            "=========================================\n"
            f"Facture n°     : {self._numero}\n"
            f"Date d'émission: {self._date_emission.strftime('%d/%m/%Y')}\n"
            f"Date paiement  : {date_p}\n"
            f"{patient_ligne}"
            f"Montant total  : {self._montant:.2f} €\n"
            f"Mode paiement  : {mode}\n"
            f"Détail         : {self._details_paiement}\n"
            f"Statut         : {self._statut.value}\n"
            "========================================="
        )

    def __str__(self) -> str:
        """Retourne une représentation lisible de la facture."""
        return f"Facture {self._numero} - {self._montant:.2f} € [{self._statut.value}]"

    def __repr__(self) -> str:
        """Retourne une représentation technique de la facture."""
        return (
            f"Facture(id={self._id!r}, numero={self._numero!r}, "
            f"montant={self._montant!r}, statut={self._statut!r})"
        )
