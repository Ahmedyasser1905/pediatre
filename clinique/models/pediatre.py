"""Modèle représentant un pédiatre de la clinique."""

from __future__ import annotations

import datetime
from typing import TYPE_CHECKING, Any, Callable

from models.consultation import Consultation
from models.ordonnance import Ordonnance
from models.personne import Personne

if TYPE_CHECKING:
    from models.enfant import Enfant
    from models.rendez_vous import RendezVous
    from services.consultation_service import ConsultationService


class Pediatre(Personne):
    """Médecin pédiatre recevant les rendez-vous et effectuant les consultations."""

    def __init__(
        self,
        nom: str,
        prenom: str,
        telephone: str,
        matricule: str,
        specialite: str,
        service_consultation: ConsultationService | None = None,
        id: int | None = None,
        email: str | None = None,
        password_hash: str | None = None,
        must_change_password: bool = False,
    ) -> None:
        """Initialise un pédiatre avec son matricule et sa spécialité."""
        super().__init__(
            nom=nom,
            prenom=prenom,
            telephone=telephone,
            id=id,
            email=email,
            password_hash=password_hash,
            must_change_password=must_change_password,
        )
        self._matricule: str = matricule
        self._specialite: str = specialite
        self._rendez_vous: list[RendezVous] = []
        self._rdv_loader: Callable[[], list[RendezVous]] | None = None
        self._consultations: list[Consultation] = []
        self._consultations_loader: Callable[[], list[Consultation]] | None = None
        self._service_consultation: ConsultationService | None = service_consultation

    @property
    def matricule(self) -> str:
        """Retourne le matricule professionnel du pédiatre."""
        return self._matricule

    @matricule.setter
    def matricule(self, value: str) -> None:
        """Définit le matricule professionnel du pédiatre."""
        self._matricule = value

    @property
    def specialite(self) -> str:
        """Retourne la spécialité médicale du pédiatre."""
        return self._specialite

    @specialite.setter
    def specialite(self, value: str) -> None:
        """Définit la spécialité médicale du pédiatre."""
        self._specialite = value

    @property
    def rendez_vous(self) -> list[RendezVous]:
        """Retourne la liste des rendez-vous reçus par le pédiatre."""
        if not self._rendez_vous and self._rdv_loader is not None:
            return self._rdv_loader()
        return list(self._rendez_vous)

    def set_rdv_loader(self, loader: Callable[[], list[RendezVous]]) -> None:
        """Configure un chargeur paresseux pour les rendez-vous du pédiatre."""
        self._rdv_loader = loader

    @property
    def consultations(self) -> list[Consultation]:
        """Retourne la liste des consultations effectuées par le pédiatre."""
        if not self._consultations and self._consultations_loader is not None:
            return self._consultations_loader()
        return list(self._consultations)

    def set_consultations_loader(self, loader: Callable[[], list[Consultation]]) -> None:
        """Configure un chargeur paresseux pour les consultations du pédiatre."""
        self._consultations_loader = loader

    def set_service_consultation(self, service: ConsultationService) -> None:
        """Associe un service de consultation au pédiatre."""
        self._service_consultation = service

    def ajouter_rendez_vous(self, rdv: RendezVous) -> None:
        """Ajoute un rendez-vous à la liste du pédiatre."""
        if rdv not in self._rendez_vous:
            self._rendez_vous.append(rdv)

    def ajouter_consultation(self, consultation: Consultation) -> None:
        """Ajoute une consultation effectuée par ce pédiatre."""
        if consultation not in self._consultations:
            self._consultations.append(consultation)

    def examiner(self, enfant: Enfant) -> dict[str, Any]:
        """Retourne les informations cliniques clés de l'enfant avant diagnostic."""
        dossier = enfant.dossier_medical
        return {
            "enfant": enfant.get_nom_complet(),
            "age": enfant.get_age(),
            "sexe": enfant.sexe,
            "allergies": enfant.allergies,
            "antecedents": dossier.antecedents,
            "vaccinations": dossier.get_vaccinations(),
            "nb_consultations": len(enfant.consultations),
        }

    def consulter(
        self,
        enfant: Enfant,
        diagnostic: str = "Examen pédiatrique satisfaisant",
        observations: str = "Constantes normales.",
        poids: float = 12.0,
        rdv: RendezVous | None = None,
        service: ConsultationService | None = None,
    ) -> Consultation:
        """Réalise une consultation pour un enfant et l'enregistre."""
        svc = service or self._service_consultation
        if svc is not None:
            return svc.creer_consultation(
                pediatre=self,
                enfant=enfant,
                diagnostic=diagnostic,
                observations=observations,
                poids=poids,
                rdv=rdv,
            )
        consultation = Consultation(
            date=datetime.date.today(),
            diagnostic=diagnostic,
            observations=observations,
            poids=poids,
            pediatre=self,
            enfant=enfant,
            rendez_vous=rdv,
        )
        self.ajouter_consultation(consultation)
        enfant.ajouter_consultation(consultation)
        if rdv is not None:
            rdv.terminer()
        return consultation

    def rediger_ordonnance(
        self,
        consultation: Consultation,
        medicaments: list[str],
        posologie: str,
    ) -> Ordonnance:
        """Rédige et rattache une ordonnance médicale à une consultation."""
        ordonnance = Ordonnance(
            date_emission=datetime.date.today(),
            medicaments=medicaments,
            posologie=posologie,
        )
        consultation.ordonnance = ordonnance
        return ordonnance

    def __str__(self) -> str:
        """Retourne une représentation lisible du pédiatre."""
        return f"Dr. {self.get_nom_complet()} ({self._specialite})"
