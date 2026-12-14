"""Onglet de gestion complète des rendez-vous avec filtres pour la secrétaire."""

import datetime
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable

from exceptions import (
    BaseDeDonneesVerrouilleeError,
    ConflitDeMiseAJourError,
    RendezVousError,
)
from gui.widgets import DatePicker, SearchTable, TimePicker
from models.pediatre import Pediatre
from models.rendez_vous import RendezVous
from models.secretaire import Secretaire
from models.statut_rdv import StatutRDV
from services.auth_service import AuthService
from services.rendez_vous_service import RendezVousService


class GestionRdvFrame(ttk.Frame):
    """Tableau complet des rendez-vous filtrable par statut, pédiatre, dates et texte."""

    def __init__(
        self,
        master: tk.Misc,
        secretaire: Secretaire,
        auth_service: AuthService,
        rdv_service: RendezVousService,
        on_changed: Callable[[], None] | None = None,
    ) -> None:
        """Initialise l'écran de gestion des rendez-vous."""
        super().__init__(master, padding=14)
        self._secretaire = secretaire
        self._auth_service = auth_service
        self._rdv_service = rdv_service
        self._on_changed = on_changed

        self._pediatres_map: dict[str, Pediatre | None] = {}
        self._rdvs_by_id: dict[str, RendezVous] = {}

        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        """Construit les filtres, le tableau et les boutons d'action."""
        filters = ttk.LabelFrame(self, text="Filtres de recherche", padding=10)
        filters.pack(fill="x", pady=(0, 10))

        ttk.Label(filters, text="Statut :").grid(row=0, column=0, sticky="w", padx=(0, 6), pady=4)
        self._statut_var = tk.StringVar(value="Tous")
        statuts = ["Tous"] + [s.value for s in StatutRDV]
        statut_cb = ttk.Combobox(
            filters, textvariable=self._statut_var, values=statuts, state="readonly", width=15
        )
        statut_cb.grid(row=0, column=1, sticky="w", padx=(0, 14), pady=4)
        statut_cb.bind("<<ComboboxSelected>>", lambda _e: self._apply_filters())

        ttk.Label(filters, text="Pédiatre :").grid(row=0, column=2, sticky="w", padx=(0, 6), pady=4)
        self._ped_var = tk.StringVar(value="Tous")
        self._ped_cb = ttk.Combobox(
            filters, textvariable=self._ped_var, state="readonly", width=26
        )
        self._ped_cb.grid(row=0, column=3, sticky="w", padx=(0, 14), pady=4)
        self._ped_cb.bind("<<ComboboxSelected>>", lambda _e: self._apply_filters())

        ttk.Label(filters, text="Recherche :").grid(row=0, column=4, sticky="w", padx=(0, 6), pady=4)
        self._search_var = tk.StringVar()
        self._search_var.trace_add("write", lambda *_: self._apply_filters())
        ttk.Entry(filters, textvariable=self._search_var, width=22).grid(
            row=0, column=5, sticky="w", pady=4
        )

        ttk.Label(filters, text="Du (AAAA-MM-JJ) :").grid(row=1, column=0, sticky="w", padx=(0, 6), pady=4)
        self._date_debut_var = tk.StringVar()
        ttk.Entry(filters, textvariable=self._date_debut_var, width=15).grid(
            row=1, column=1, sticky="w", padx=(0, 14), pady=4
        )

        ttk.Label(filters, text="Au (AAAA-MM-JJ) :").grid(row=1, column=2, sticky="w", padx=(0, 6), pady=4)
        self._date_fin_var = tk.StringVar()
        ttk.Entry(filters, textvariable=self._date_fin_var, width=15).grid(
            row=1, column=3, sticky="w", padx=(0, 14), pady=4
        )

        btn_f = ttk.Frame(filters)
        btn_f.grid(row=1, column=4, columnspan=2, sticky="w", pady=4)
        ttk.Button(btn_f, text="Filtrer", command=self._apply_filters).pack(side="left", padx=(0, 6))
        ttk.Button(btn_f, text="Réinitialiser", command=self._reset_filters).pack(side="left")

        self._table = SearchTable(
            self,
            columns=[
                ("id", "ID", 45),
                ("date", "Date", 90),
                ("heure", "Heure", 65),
                ("enfant", "Enfant", 145),
                ("parent", "Parent", 145),
                ("pediatre", "Pédiatre", 150),
                ("motif", "Motif", 200),
                ("statut", "Statut", 100),
            ],
            searchable=False,
        )
        self._table.pack(fill="both", expand=True)

        actions = ttk.Frame(self)
        actions.pack(fill="x", pady=(10, 0))
        ttk.Button(
            actions, text="Confirmer", style="Primary.TButton", command=self._confirmer
        ).pack(side="left", padx=(0, 8))
        ttk.Button(actions, text="Reprogrammer", command=self._reprogrammer).pack(
            side="left", padx=(0, 8)
        )
        ttk.Button(actions, text="Annuler", command=self._annuler).pack(side="left")
        ttk.Button(actions, text="Actualiser", command=self.refresh).pack(side="right")

    def refresh(self) -> None:
        """Recharge la liste des pédiatres et applique les filtres."""
        self._pediatres_map = {"Tous": None}
        for p in self._auth_service.get_pediatres():
            self._pediatres_map[f"Dr. {p.get_nom_complet()}"] = p
        self._ped_cb["values"] = list(self._pediatres_map.keys())
        if self._ped_var.get() not in self._pediatres_map:
            self._ped_var.set("Tous")
        self._apply_filters()

    def _reset_filters(self) -> None:
        """Efface tous les filtres actifs."""
        self._statut_var.set("Tous")
        self._ped_var.set("Tous")
        self._search_var.set("")
        self._date_debut_var.set("")
        self._date_fin_var.set("")
        self._apply_filters()

    def _apply_filters(self) -> None:
        """Interroge RendezVousService.rechercher_rdv et met à jour la table."""
        statut_txt = self._statut_var.get()
        statut = StatutRDV(statut_txt) if statut_txt != "Tous" else None
        ped = self._pediatres_map.get(self._ped_var.get())
        ped_id = ped.id if ped is not None else None

        date_debut: datetime.date | None = None
        date_fin: datetime.date | None = None
        try:
            if self._date_debut_var.get().strip():
                date_debut = datetime.date.fromisoformat(self._date_debut_var.get().strip())
            if self._date_fin_var.get().strip():
                date_fin = datetime.date.fromisoformat(self._date_fin_var.get().strip())
        except ValueError:
            messagebox.showerror(
                "Date invalide",
                "Format de date attendu dans les filtres : AAAA-MM-JJ.",
            )
            return

        rdvs = self._rdv_service.rechercher_rdv(
            statut=statut,
            pediatre_id=ped_id,
            date_debut=date_debut,
            date_fin=date_fin,
            recherche=self._search_var.get(),
        )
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
                        rdv.parent.get_nom_complet(),
                        f"Dr. {rdv.pediatre.get_nom_complet()}",
                        rdv.motif,
                        rdv.statut.value,
                    ),
                    rdv.statut.value,
                )
            )
        self._table.set_rows(rows)

    def select_rdv_by_id(self, rdv_id: int) -> None:
        """Réinitialise les filtres si besoin et sélectionne un RDV par ID."""
        self._reset_filters()
        iid = str(rdv_id)
        if iid in self._rdvs_by_id:
            self._table._tree.selection_set(iid)
            self._table._tree.focus(iid)
            self._table._tree.see(iid)

    def _get_selected(self) -> RendezVous | None:
        """Retourne le rendez-vous sélectionné ou alerte l'utilisateur."""
        iid = self._table.get_selected_iid()
        if iid is None or iid not in self._rdvs_by_id:
            messagebox.showwarning("Sélection requise", "Veuillez sélectionner un rendez-vous.")
            return None
        return self._rdvs_by_id[iid]

    def _confirmer(self) -> None:
        """Confirme le rendez-vous sélectionné."""
        rdv = self._get_selected()
        if rdv is None or rdv.id is None:
            return
        try:
            self._secretaire.confirmer_rdv(
                rdv.id, service=self._rdv_service, expected_version=rdv.version
            )
        except ConflitDeMiseAJourError as exc:
            messagebox.showwarning("Conflit de mise à jour", str(exc))
            self._apply_filters()
            if self._on_changed is not None:
                self._on_changed()
            return
        except (RendezVousError, BaseDeDonneesVerrouilleeError) as exc:
            messagebox.showerror("Action impossible", str(exc))
            return
        self._apply_filters()
        if self._on_changed is not None:
            self._on_changed()

    def _annuler(self) -> None:
        """Annule le rendez-vous sélectionné."""
        rdv = self._get_selected()
        if rdv is None or rdv.id is None:
            return
        try:
            self._rdv_service.annuler_rdv(
                rdv.id,
                expected_version=rdv.version,
                acteur_role="SECRETAIRE",
                acteur_id=self._secretaire.id,
            )
        except ConflitDeMiseAJourError as exc:
            messagebox.showwarning("Conflit de mise à jour", str(exc))
            self._apply_filters()
            if self._on_changed is not None:
                self._on_changed()
            return
        except (RendezVousError, BaseDeDonneesVerrouilleeError) as exc:
            messagebox.showerror("Action impossible", str(exc))
            return
        self._apply_filters()
        if self._on_changed is not None:
            self._on_changed()

    def _reprogrammer(self) -> None:
        """Ouvre une fenêtre modale pour reprogrammer le rendez-vous."""
        rdv = self._get_selected()
        if rdv is None or rdv.id is None:
            return

        win = tk.Toplevel(self)
        win.title(f"Reprogrammer RDV #{rdv.id}")
        win.geometry("360x190")
        win.transient(self.winfo_toplevel())
        win.grab_set()

        frame = ttk.Frame(win, padding=16)
        frame.pack(fill="both", expand=True)

        r1 = ttk.Frame(frame)
        r1.pack(fill="x", pady=6)
        ttk.Label(r1, text="Date :", width=10).pack(side="left")
        dp = DatePicker(r1, initial_date=rdv.date)
        dp.pack(side="left")

        r2 = ttk.Frame(frame)
        r2.pack(fill="x", pady=6)
        ttk.Label(r2, text="Heure :", width=10).pack(side="left")
        tp = TimePicker(r2, initial_time=rdv.heure)
        tp.pack(side="left")

        def valider() -> None:
            try:
                self._rdv_service.reprogrammer(
                    rdv.id,  # type: ignore[arg-type]
                    dp.get_date(),
                    tp.get_time(),
                    expected_version=rdv.version,
                    acteur_role="SECRETAIRE",
                    acteur_id=self._secretaire.id,
                )
            except ConflitDeMiseAJourError as exc:
                messagebox.showwarning("Conflit de mise à jour", str(exc), parent=win)
                win.destroy()
                self._apply_filters()
                if self._on_changed is not None:
                    self._on_changed()
                return
            except (RendezVousError, BaseDeDonneesVerrouilleeError, ValueError) as exc:
                messagebox.showerror("Erreur", str(exc), parent=win)
                return
            win.destroy()
            self._apply_filters()
            if self._on_changed is not None:
                self._on_changed()

        ttk.Button(frame, text="Valider", style="Primary.TButton", command=valider).pack(
            anchor="e", pady=(12, 0)
        )
