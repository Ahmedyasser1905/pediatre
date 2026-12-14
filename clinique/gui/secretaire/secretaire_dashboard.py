"""Tableau de bord principal pour l'espace Secrétaire."""

import tkinter as tk
from tkinter import ttk

from gui.secretaire.facturation import FacturationFrame
from gui.secretaire.gestion_rdv import GestionRdvFrame
from gui.secretaire.planning import PlanningFrame
from gui.widgets import COLORS
from models.secretaire import Secretaire
from services.auth_service import AuthService
from services.consultation_service import ConsultationService
from services.enfant_service import EnfantService
from services.facturation_service import FacturationService
from services.notification_service import NotificationService
from services.rendez_vous_service import RendezVousService


class SecretaireDashboard(ttk.Frame):
    """Affiche les compteurs clés, utilisateurs connectés et les onglets Secrétaire."""

    def __init__(
        self,
        master: tk.Misc,
        secretaire: Secretaire,
        auth_service: AuthService,
        enfant_service: EnfantService,
        rdv_service: RendezVousService,
        consultation_service: ConsultationService,
        facturation_service: FacturationService,
        notification_service: NotificationService | None = None,
    ) -> None:
        """Initialise le tableau de bord de la secrétaire."""
        super().__init__(master, padding=12)
        self._rdv_service = rdv_service
        self._facturation_service = facturation_service
        self._notification_service = notification_service

        self._connected_var = tk.StringVar(value="")
        if self._notification_service is not None:
            ttk.Label(
                self,
                textvariable=self._connected_var,
                style="Muted.TLabel",
            ).pack(anchor="w", pady=(0, 6))

        kpi_bar = ttk.Frame(self)
        kpi_bar.pack(fill="x", pady=(0, 10))
        self._kpi_vars: dict[str, tk.StringVar] = {}
        kpis = [
            ("aujourd_hui", "RDV aujourd'hui"),
            ("en_attente", "En attente"),
            ("confirmes", "Confirmés"),
            ("impayees", "Factures impayées"),
        ]
        for idx, (key, title) in enumerate(kpis):
            card = ttk.Frame(kpi_bar, style="Card.TFrame", padding=(14, 10))
            card.grid(row=0, column=idx, sticky="ew", padx=(0 if idx == 0 else 8, 0))
            kpi_bar.columnconfigure(idx, weight=1)
            var = tk.StringVar(value="0")
            self._kpi_vars[key] = var
            ttk.Label(
                card,
                text=title,
                style="Muted.TLabel",
                background=COLORS["card"],
            ).pack(anchor="w")
            ttk.Label(
                card,
                textvariable=var,
                font=("Segoe UI", 16, "bold"),
                foreground=COLORS["primary"],
                background=COLORS["card"],
            ).pack(anchor="w")

        self._notebook = ttk.Notebook(self)
        self._notebook.pack(fill="both", expand=True)

        self._planning_tab = PlanningFrame(
            self._notebook,
            secretaire=secretaire,
            auth_service=auth_service,
            enfant_service=enfant_service,
            rdv_service=rdv_service,
            on_changed=self.refresh_all,
        )
        self._gestion_tab = GestionRdvFrame(
            self._notebook,
            secretaire=secretaire,
            auth_service=auth_service,
            rdv_service=rdv_service,
            on_changed=self.refresh_all,
        )
        self._facturation_tab = FacturationFrame(
            self._notebook,
            secretaire=secretaire,
            consultation_service=consultation_service,
            facturation_service=facturation_service,
            on_changed=self.refresh_all,
        )

        self._notebook.add(self._planning_tab, text="Planning du jour")
        self._notebook.add(self._gestion_tab, text="Gestion des RDV")
        self._notebook.add(self._facturation_tab, text="Facturation")

        self.refresh_all()

    def refresh_all(self) -> None:
        """Met à jour les compteurs KPI, les connectés et rafraîchit tous les onglets."""
        stats = self._rdv_service.statistiques()
        impayees = len(self._facturation_service.get_factures_impayees())
        self._kpi_vars["aujourd_hui"].set(str(stats["aujourd_hui"]))
        self._kpi_vars["en_attente"].set(str(stats["par_statut"]["EN_ATTENTE"]))
        self._kpi_vars["confirmes"].set(str(stats["par_statut"]["CONFIRME"]))
        self._kpi_vars["impayees"].set(str(impayees))
        if self._notification_service is not None:
            self._connected_var.set(self._notification_service.get_connected_summary())

        self._planning_tab.refresh()
        self._gestion_tab.refresh()
        self._facturation_tab.refresh()

    def auto_refresh(self) -> None:
        """Actualisation automatique périodique préservant sélections et formulaires."""
        self.refresh_all()

    def focus_rdv(self, rdv_id: int) -> None:
        """Bascule sur Gestion des RDV et sélectionne le rendez-vous ciblé."""
        self._notebook.select(self._gestion_tab)
        self._gestion_tab.select_rdv_by_id(rdv_id)
