"""Tableau de bord principal pour l'espace Parent."""

import tkinter as tk
from tkinter import ttk

from gui.parent.mes_enfants import MesEnfantsFrame
from gui.parent.mes_rdv import MesRdvFrame
from gui.parent.prendre_rdv import PrendreRdvFrame
from models.parent import Parent
from services.auth_service import AuthService
from services.enfant_service import EnfantService
from services.rendez_vous_service import RendezVousService


class ParentDashboard(ttk.Frame):
    """Regroupe les onglets du Parent : Prendre RDV, Mes RDV, Mes enfants."""

    def __init__(
        self,
        master: tk.Misc,
        parent: Parent,
        auth_service: AuthService,
        enfant_service: EnfantService,
        rdv_service: RendezVousService,
    ) -> None:
        """Initialise le tableau de bord du parent connecté."""
        super().__init__(master, padding=12)
        self._parent = parent
        self._rdv_service = rdv_service

        self._summary_var = tk.StringVar()
        ttk.Label(self, textvariable=self._summary_var, style="Muted.TLabel").pack(
            anchor="w", pady=(0, 8)
        )

        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True)

        self._prendre_rdv_tab = PrendreRdvFrame(
            notebook,
            parent=parent,
            auth_service=auth_service,
            enfant_service=enfant_service,
            rdv_service=rdv_service,
            on_booked=self.refresh_all,
        )
        self._mes_rdv_tab = MesRdvFrame(
            notebook,
            parent=parent,
            rdv_service=rdv_service,
            on_changed=self.refresh_all,
        )
        self._mes_enfants_tab = MesEnfantsFrame(
            notebook,
            parent=parent,
            enfant_service=enfant_service,
            on_data_changed=self.refresh_all,
        )

        notebook.add(self._prendre_rdv_tab, text="Prendre un rendez-vous")
        notebook.add(self._mes_rdv_tab, text="Mes rendez-vous")
        notebook.add(self._mes_enfants_tab, text="Mes enfants")

        self.refresh_all()

    def refresh_all(self, preserve_input: bool = False) -> None:
        """Rafraîchit tous les onglets et le bandeau de synthèse."""
        a_venir = len(self._rdv_service.rdv_a_venir(self._parent))
        nb_enfants = len(self._parent.enfants)
        self._summary_var.set(
            f"Enfants inscrits : {nb_enfants}  |  Rendez-vous à venir : {a_venir}"
        )
        self._prendre_rdv_tab.refresh(preserve_input=preserve_input)
        self._mes_rdv_tab.refresh()
        self._mes_enfants_tab.refresh()

    def auto_refresh(self) -> None:
        """Actualisation automatique sans effacer la saisie en cours."""
        self.refresh_all(preserve_input=True)
