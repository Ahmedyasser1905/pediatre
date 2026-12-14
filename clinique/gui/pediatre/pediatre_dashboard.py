"""Tableau de bord principal pour l'espace Pédiatre."""

import tkinter as tk
from tkinter import ttk

from gui.pediatre.agenda import AgendaFrame
from gui.pediatre.consultation_form import ConsultationFormFrame
from gui.pediatre.dossier_medical_view import DossierMedicalViewFrame
from models.pediatre import Pediatre
from models.rendez_vous import RendezVous
from services.consultation_service import ConsultationService
from services.enfant_service import EnfantService
from services.rendez_vous_service import RendezVousService


class PediatreDashboard(ttk.Frame):
    """Regroupe les onglets Agenda, Consultation et Dossier médical."""

    def __init__(
        self,
        master: tk.Misc,
        pediatre: Pediatre,
        rdv_service: RendezVousService,
        enfant_service: EnfantService,
        consultation_service: ConsultationService,
    ) -> None:
        """Initialise le tableau de bord du pédiatre connecté."""
        super().__init__(master, padding=12)
        self._notebook = ttk.Notebook(self)
        self._notebook.pack(fill="both", expand=True)

        self._agenda_tab = AgendaFrame(
            self._notebook,
            pediatre=pediatre,
            rdv_service=rdv_service,
            on_start_consultation=self._open_consultation_from_rdv,
        )
        self._consultation_tab = ConsultationFormFrame(
            self._notebook,
            pediatre=pediatre,
            enfant_service=enfant_service,
            consultation_service=consultation_service,
            on_saved=self.refresh_all,
        )
        self._dossier_tab = DossierMedicalViewFrame(
            self._notebook,
            enfant_service=enfant_service,
            consultation_service=consultation_service,
        )

        self._notebook.add(self._agenda_tab, text="Mon agenda")
        self._notebook.add(self._consultation_tab, text="Consultation")
        self._notebook.add(self._dossier_tab, text="Dossier médical")

    def _open_consultation_from_rdv(self, rdv: RendezVous) -> None:
        """Bascule vers l'onglet Consultation pré-rempli avec le RDV choisi."""
        self._consultation_tab.load_rendez_vous(rdv)
        self._notebook.select(self._consultation_tab)

    def refresh_all(self) -> None:
        """Rafraîchit tous les onglets du pédiatre."""
        self._agenda_tab.refresh()
        self._consultation_tab.refresh()
        self._dossier_tab.refresh()

    def auto_refresh(self) -> None:
        """Actualisation automatique sans perturber la consultation en cours."""
        self._agenda_tab.refresh()
        self._dossier_tab.refresh()

    def focus_rdv(self, rdv_id: int) -> None:
        """Bascule sur l'agenda et sélectionne le rendez-vous ciblé."""
        self._notebook.select(self._agenda_tab)
        self._agenda_tab.refresh()
        self._agenda_tab.select_rdv_by_id(rdv_id)
