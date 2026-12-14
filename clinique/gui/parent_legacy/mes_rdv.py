"""Onglet Mes rendez-vous pour le parent (statut, annulation, reprogrammation)."""

import datetime
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable

from exceptions import (
    BaseDeDonneesVerrouilleeError,
    ConflitDeMiseAJourError,
    RendezVousError,
)
from gui.widgets import DatePicker, SearchTable, StatusBadge, TimePicker
from models.parent import Parent
from models.rendez_vous import RendezVous
from services.rendez_vous_service import RendezVousService


class MesRdvFrame(ttk.Frame):
    """Affiche les rendez-vous du parent et permet d'annuler ou reprogrammer."""

    def __init__(
        self,
        master: tk.Misc,
        parent: Parent,
        rdv_service: RendezVousService,
        on_changed: Callable[[], None] | None = None,
    ) -> None:
        """Initialise la vue de suivi des rendez-vous du parent."""
        super().__init__(master, padding=14)
        self._parent = parent
        self._rdv_service = rdv_service
        self._on_changed = on_changed
        self._rdvs_by_id: dict[str, RendezVous] = {}

        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        """Construit le tableau des rendez-vous et la barre d'actions."""
        top = ttk.Frame(self)
        top.pack(fill="x", pady=(0, 8))
        ttk.Label(top, text="Mes rendez-vous", style="Subtitle.TLabel").pack(side="left")

        badge_wrap = ttk.Frame(top)
        badge_wrap.pack(side="right")
        ttk.Label(badge_wrap, text="Statut sélectionné : ").pack(side="left")
        self._badge = StatusBadge(badge_wrap, "EN_ATTENTE")
        self._badge.pack(side="left")

        self._table = SearchTable(
            self,
            columns=[
                ("id", "ID", 45),
                ("date", "Date", 95),
                ("heure", "Heure", 70),
                ("enfant", "Enfant", 150),
                ("pediatre", "Pédiatre", 160),
                ("motif", "Motif", 220),
                ("statut", "Statut", 105),
            ],
            on_select=self._on_select,
        )
        self._table.pack(fill="both", expand=True)

        actions = ttk.Frame(self)
        actions.pack(fill="x", pady=(10, 0))
        ttk.Button(
            actions,
            text="Reprogrammer",
            style="Primary.TButton",
            command=self._reprogrammer_selected,
        ).pack(side="left", padx=(0, 8))
        ttk.Button(
            actions,
            text="Annuler le rendez-vous",
            command=self._cancel_selected,
        ).pack(side="left", padx=(0, 8))
        ttk.Button(actions, text="Actualiser", command=self.refresh).pack(side="right")

    def refresh(self) -> None:
        """Recharge les rendez-vous du parent."""
        if self._parent.id is None:
            return
        rdvs = self._rdv_service.get_rdv_parent(self._parent.id)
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
                        rdv.date.strftime("%d/%m/%Y"),
                        rdv.heure.strftime("%H:%M"),
                        rdv.enfant.get_nom_complet(),
                        f"Dr. {rdv.pediatre.get_nom_complet()}",
                        rdv.motif,
                        rdv.statut.value,
                    ),
                    rdv.statut.value,
                )
            )
        self._table.set_rows(rows)

    def _on_select(self, iid: str | None) -> None:
        """Met à jour le StatusBadge lors de la sélection d'une ligne."""
        if iid is not None and iid in self._rdvs_by_id:
            self._badge.set_status(self._rdvs_by_id[iid].statut.value)

    def _get_selected_rdv(self) -> RendezVous | None:
        """Retourne le RDV sélectionné ou affiche un avertissement."""
        iid = self._table.get_selected_iid()
        if iid is None or iid not in self._rdvs_by_id:
            messagebox.showwarning(
                "Sélection requise",
                "Veuillez sélectionner un rendez-vous dans le tableau.",
            )
            return None
        return self._rdvs_by_id[iid]

    def _cancel_selected(self) -> None:
        """Annule le rendez-vous sélectionné via Parent.annuler_rdv."""
        rdv = self._get_selected_rdv()
        if rdv is None:
            return
        if not messagebox.askyesno(
            "Confirmation",
            f"Voulez-vous annuler le rendez-vous #{rdv.id} du {rdv.date.strftime('%d/%m/%Y')} ?",
        ):
            return
        try:
            self._parent.annuler_rdv(rdv, service=self._rdv_service)
        except ConflitDeMiseAJourError as exc:
            messagebox.showwarning("Conflit de mise à jour", str(exc))
            self.refresh()
            if self._on_changed is not None:
                self._on_changed()
            return
        except (RendezVousError, BaseDeDonneesVerrouilleeError) as exc:
            messagebox.showerror("Annulation impossible", str(exc))
            return
        self.refresh()
        if self._on_changed is not None:
            self._on_changed()
        messagebox.showinfo("Rendez-vous annulé", f"Le rendez-vous #{rdv.id} a été annulé.")

    def _reprogrammer_selected(self) -> None:
        """Ouvre une fenêtre pour reprogrammer le rendez-vous sélectionné."""
        rdv = self._get_selected_rdv()
        if rdv is None or rdv.id is None:
            return

        win = tk.Toplevel(self)
        win.title(f"Reprogrammer RDV #{rdv.id}")
        win.geometry("380x210")
        win.transient(self.winfo_toplevel())
        win.grab_set()

        frame = ttk.Frame(win, padding=16)
        frame.pack(fill="both", expand=True)

        ttk.Label(
            frame,
            text=f"Enfant : {rdv.enfant.get_nom_complet()} | Dr. {rdv.pediatre.get_nom_complet()}",
            style="Subtitle.TLabel",
        ).pack(anchor="w", pady=(0, 12))

        row1 = ttk.Frame(frame)
        row1.pack(fill="x", pady=6)
        ttk.Label(row1, text="Nouvelle date :", width=14).pack(side="left")
        date_picker = DatePicker(row1, initial_date=rdv.date)
        date_picker.pack(side="left")

        row2 = ttk.Frame(frame)
        row2.pack(fill="x", pady=6)
        ttk.Label(row2, text="Nouvelle heure :", width=14).pack(side="left")
        time_picker = TimePicker(row2, initial_time=rdv.heure)
        time_picker.pack(side="left")

        def valider() -> None:
            try:
                nouvelle_date = date_picker.get_date()
                nouvelle_heure = time_picker.get_time()
                self._rdv_service.reprogrammer(
                    rdv.id,  # type: ignore[arg-type]
                    nouvelle_date,
                    nouvelle_heure,
                    expected_version=rdv.version,
                )
            except ConflitDeMiseAJourError as exc:
                messagebox.showwarning("Conflit de mise à jour", str(exc), parent=win)
                win.destroy()
                self.refresh()
                if self._on_changed is not None:
                    self._on_changed()
                return
            except (RendezVousError, BaseDeDonneesVerrouilleeError, ValueError) as exc:
                messagebox.showerror("Reprogrammation impossible", str(exc), parent=win)
                return
            win.destroy()
            self.refresh()
            if self._on_changed is not None:
                self._on_changed()
            messagebox.showinfo(
                "Reprogrammé",
                f"Rendez-vous #{rdv.id} déplacé au {nouvelle_date.strftime('%d/%m/%Y')} à {nouvelle_heure.strftime('%H:%M')}.",
            )

        ttk.Button(frame, text="Valider", style="Primary.TButton", command=valider).pack(
            anchor="e", pady=(14, 0)
        )
