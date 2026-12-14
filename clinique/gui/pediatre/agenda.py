"""Onglet Agenda du pédiatre (rendez-vous confirmés du jour)."""

import datetime
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable

from gui.widgets import DatePicker, SearchTable
from models.pediatre import Pediatre
from models.rendez_vous import RendezVous
from services.rendez_vous_service import RendezVousService


class AgendaFrame(ttk.Frame):
    """Affiche les rendez-vous confirmés du pédiatre pour une date (aujourd'hui par défaut)."""

    def __init__(
        self,
        master: tk.Misc,
        pediatre: Pediatre,
        rdv_service: RendezVousService,
        on_start_consultation: Callable[[RendezVous], None],
    ) -> None:
        """Initialise l'agenda du pédiatre."""
        super().__init__(master, padding=14)
        self._pediatre = pediatre
        self._rdv_service = rdv_service
        self._on_start_consultation = on_start_consultation
        self._rdvs_by_id: dict[str, RendezVous] = {}

        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        """Construit la barre de date, le tableau et le bouton de démarrage."""
        top = ttk.Frame(self)
        top.pack(fill="x", pady=(0, 10))
        ttk.Label(
            top,
            text="Rendez-vous confirmés du jour :",
            style="Subtitle.TLabel",
        ).pack(side="left", padx=(0, 12))

        self._date_picker = DatePicker(
            top,
            initial_date=datetime.date.today(),
            on_change=lambda _d: self.refresh(),
        )
        self._date_picker.pack(side="left")
        ttk.Button(top, text="Actualiser", command=self.refresh).pack(side="right")

        actions = ttk.Frame(self)
        actions.pack(side="bottom", fill="x", pady=(10, 0))
        self._start_btn = ttk.Button(
            actions,
            text="Commencer la consultation",
            style="Primary.TButton",
            command=self._start_selected,
        )
        self._start_btn.pack(side="left")

        self._day_notice_var = tk.StringVar(value="")
        ttk.Label(
            actions,
            textvariable=self._day_notice_var,
            style="Muted.TLabel",
        ).pack(side="left", padx=(12, 0))

        self._table = SearchTable(
            self,
            columns=[
                ("id", "ID", 45),
                ("heure", "Heure", 70),
                ("enfant", "Enfant", 160),
                ("age", "Âge", 65),
                ("parent", "Parent", 155),
                ("motif", "Motif", 240),
                ("statut", "Statut", 100),
            ],
            searchable=False,
        )
        self._table.pack(fill="both", expand=True)

    def refresh(self) -> None:
        """Recharge les rendez-vous confirmés du pédiatre pour la date sélectionnée."""
        try:
            date_cible = self._date_picker.get_date()
        except ValueError as exc:
            messagebox.showerror("Date invalide", str(exc))
            return

        rdvs = self._rdv_service.rdv_confirmes_du_jour(self._pediatre, date_cible)
        self._rdvs_by_id.clear()
        rows = []
        for rdv in rdvs:
            iid = str(rdv.id)
            self._rdvs_by_id[iid] = rdv
            rows.append(
                (
                    iid,
                    (
                        rdv.id,
                        rdv.heure.strftime("%H:%M"),
                        rdv.enfant.get_nom_complet(),
                        f"{rdv.enfant.get_age()} ans",
                        rdv.parent.get_nom_complet(),
                        rdv.motif,
                        rdv.statut.value,
                    ),
                    rdv.statut.value,
                )
            )
        self._table.set_rows(rows)

        if date_cible == datetime.date.today():
            self._start_btn.configure(state="normal")
            self._day_notice_var.set("")
        else:
            self._start_btn.configure(state="disabled")
            self._day_notice_var.set(
                "Consultation autorisée uniquement le jour même du rendez-vous."
            )

    def select_rdv_by_id(self, rdv_id: int) -> None:
        """Sélectionne un rendez-vous dans l'agenda s'il y figure."""
        iid = str(rdv_id)
        if iid in self._rdvs_by_id:
            self._table._tree.selection_set(iid)
            self._table._tree.focus(iid)
            self._table._tree.see(iid)

    def _start_selected(self) -> None:
        """Transmet le rendez-vous confirmé sélectionné au formulaire de consultation."""
        iid = self._table.get_selected_iid()
        if iid is None or iid not in self._rdvs_by_id:
            messagebox.showwarning(
                "Sélection requise",
                "Veuillez sélectionner un rendez-vous confirmé dans votre agenda.",
            )
            return
        rdv = self._rdvs_by_id[iid]
        if rdv.date != datetime.date.today():
            messagebox.showwarning(
                "Date invalide",
                f"Ce rendez-vous est prévu le {rdv.date.strftime('%d/%m/%Y')}. "
                "La consultation ne peut avoir lieu que le jour même du rendez-vous.",
            )
            return
        self._on_start_consultation(rdv)
