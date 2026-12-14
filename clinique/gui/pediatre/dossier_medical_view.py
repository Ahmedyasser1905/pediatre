"""Vue Dossier médical (antécédents, vaccinations, historique des consultations)."""

import tkinter as tk
from tkinter import messagebox, ttk

from gui.widgets import COLORS, SearchTable, show_text_popup
from models.consultation import Consultation
from models.enfant import Enfant
from services.consultation_service import ConsultationService
from services.enfant_service import EnfantService


class DossierMedicalViewFrame(ttk.Frame):
    """Permet de consulter et mettre à jour le dossier médical complet d'un enfant."""

    def __init__(
        self,
        master: tk.Misc,
        enfant_service: EnfantService,
        consultation_service: ConsultationService,
    ) -> None:
        """Initialise la vue dossier médical."""
        super().__init__(master, padding=14)
        self._enfant_service = enfant_service
        self._consultation_service = consultation_service
        self._enfants_map: dict[str, Enfant] = {}
        self._consultations_by_id: dict[str, Consultation] = {}

        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        """Construit la sélection d'enfant, antécédents/vaccins et l'historique."""
        top = ttk.Frame(self)
        top.pack(fill="x", pady=(0, 10))
        ttk.Label(top, text="Enfant :", style="Subtitle.TLabel").pack(side="left", padx=(0, 8))
        self._enfant_var = tk.StringVar()
        self._enfant_cb = ttk.Combobox(
            top, textvariable=self._enfant_var, state="readonly", width=38
        )
        self._enfant_cb.pack(side="left", padx=(0, 12))
        self._enfant_cb.bind("<<ComboboxSelected>>", lambda _e: self._load_dossier())

        self._header_var = tk.StringVar()
        ttk.Label(top, textvariable=self._header_var, style="Muted.TLabel").pack(
            side="left", padx=(8, 0)
        )
        ttk.Button(top, text="Actualiser", command=self.refresh).pack(side="right")

        mid = ttk.Frame(self)
        mid.pack(fill="x", pady=(0, 10))
        mid.columnconfigure(0, weight=1)
        mid.columnconfigure(1, weight=1)

        # Antécédents
        ant_card = ttk.Frame(mid, style="Card.TFrame", padding=12)
        ant_card.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        ttk.Label(
            ant_card, text="Antécédents médicaux", style="Subtitle.TLabel", background=COLORS["card"]
        ).pack(anchor="w", pady=(0, 6))
        self._ant_list = tk.Listbox(ant_card, height=5, font=("Segoe UI", 9))
        self._ant_list.pack(fill="x", pady=(0, 6))
        ant_row = ttk.Frame(ant_card, style="Card.TFrame")
        ant_row.pack(fill="x")
        self._ant_var = tk.StringVar()
        ttk.Entry(ant_row, textvariable=self._ant_var).pack(
            side="left", fill="x", expand=True, padx=(0, 6)
        )
        ttk.Button(ant_row, text="Ajouter", command=self._add_antecedent).pack(
            side="left", padx=(0, 4)
        )
        ttk.Button(ant_row, text="Supprimer", command=self._remove_antecedent).pack(side="left")

        # Vaccinations
        vac_card = ttk.Frame(mid, style="Card.TFrame", padding=12)
        vac_card.grid(row=0, column=1, sticky="nsew")
        ttk.Label(
            vac_card, text="Vaccinations", style="Subtitle.TLabel", background=COLORS["card"]
        ).pack(anchor="w", pady=(0, 6))
        self._vac_list = tk.Listbox(vac_card, height=5, font=("Segoe UI", 9))
        self._vac_list.pack(fill="x", pady=(0, 6))
        vac_row = ttk.Frame(vac_card, style="Card.TFrame")
        vac_row.pack(fill="x")
        self._vac_var = tk.StringVar()
        ttk.Entry(vac_row, textvariable=self._vac_var).pack(
            side="left", fill="x", expand=True, padx=(0, 6)
        )
        ttk.Button(vac_row, text="Ajouter", command=self._add_vaccination).pack(side="left")

        # Historique consultations
        ttk.Label(self, text="Historique des consultations", style="Subtitle.TLabel").pack(
            anchor="w", pady=(4, 6)
        )
        self._table = SearchTable(
            self,
            columns=[
                ("id", "ID", 45),
                ("date", "Date", 90),
                ("pediatre", "Pédiatre", 150),
                ("poids", "Poids", 70),
                ("diagnostic", "Diagnostic", 240),
                ("ordonnance", "Ordonnance", 140),
            ],
            searchable=False,
            height=8,
            on_double_click=lambda _iid: self._voir_compte_rendu(),
        )
        self._table.pack(fill="both", expand=True)

        btns = ttk.Frame(self)
        btns.pack(fill="x", pady=(8, 0))
        ttk.Button(
            btns,
            text="Voir compte-rendu",
            style="Primary.TButton",
            command=self._voir_compte_rendu,
        ).pack(side="left", padx=(0, 8))
        ttk.Button(
            btns, text="Imprimer ordonnance", command=self._imprimer_ordonnance
        ).pack(side="left")

    def refresh(self) -> None:
        """Recharge la liste des enfants et le dossier courant."""
        enfants = self._enfant_service.get_tous_enfants()
        self._enfants_map.clear()
        labels: list[str] = []
        for e in enfants:
            label = f"{e.get_nom_complet()} ({e.dossier_medical.numero})"
            self._enfants_map[label] = e
            labels.append(label)
        self._enfant_cb["values"] = labels
        if labels and self._enfant_var.get() not in self._enfants_map:
            self._enfant_var.set(labels[0])
        self._load_dossier()

    def _get_current_enfant(self) -> Enfant | None:
        """Retourne l'enfant actuellement sélectionné."""
        return self._enfants_map.get(self._enfant_var.get())

    def _load_dossier(self) -> None:
        """Affiche les antécédents, vaccins et consultations de l'enfant choisi."""
        enfant = self._get_current_enfant()
        self._ant_list.delete(0, "end")
        self._vac_list.delete(0, "end")
        self._consultations_by_id.clear()
        if enfant is None or enfant.id is None:
            self._table.set_rows([])
            return

        allergies = ", ".join(enfant.allergies) if enfant.allergies else "Aucune"
        dossier = enfant.dossier_medical
        self._header_var.set(
            f"Dossier {dossier.numero} | Âge : {enfant.get_age()} ans | Allergies : {allergies}"
        )

        for ant in dossier.antecedents:
            self._ant_list.insert("end", ant)
        for vac in dossier.get_vaccinations():
            self._vac_list.insert("end", vac)

        consultations = self._consultation_service.get_consultations_enfant(enfant.id)
        rows = []
        for c in consultations:
            iid = str(c.id)
            self._consultations_by_id[iid] = c
            ordo_txt = (
                ", ".join(c.ordonnance.medicaments)
                if c.ordonnance is not None
                else "Aucune"
            )
            rows.append(
                (
                    iid,
                    (
                        c.id,
                        c.date.strftime("%d/%m/%Y"),
                        f"Dr. {c.pediatre.get_nom_complet()}",
                        f"{c.poids:.1f} kg",
                        c.diagnostic,
                        ordo_txt,
                    ),
                    "",
                )
            )
        self._table.set_rows(rows)

    def _add_antecedent(self) -> None:
        """Ajoute un antécédent au dossier médical via EnfantService."""
        enfant = self._get_current_enfant()
        if enfant is None or enfant.id is None:
            return
        try:
            self._enfant_service.ajouter_antecedent(enfant.id, self._ant_var.get())
        except ValueError as exc:
            messagebox.showerror("Erreur", str(exc))
            return
        self._ant_var.set("")
        self._load_dossier()

    def _remove_antecedent(self) -> None:
        """Supprime l'antécédent sélectionné."""
        enfant = self._get_current_enfant()
        sel = self._ant_list.curselection()
        if enfant is None or enfant.id is None or not sel:
            return
        val = str(self._ant_list.get(sel[0]))
        self._enfant_service.supprimer_antecedent(enfant.id, val)
        self._load_dossier()

    def _add_vaccination(self) -> None:
        """Ajoute une vaccination au dossier médical."""
        enfant = self._get_current_enfant()
        if enfant is None or enfant.id is None:
            return
        try:
            self._enfant_service.ajouter_vaccination(enfant.id, self._vac_var.get())
        except ValueError as exc:
            messagebox.showerror("Erreur", str(exc))
            return
        self._vac_var.set("")
        self._load_dossier()

    def _get_selected_consultation(self) -> Consultation | None:
        """Retourne la consultation sélectionnée dans l'historique."""
        iid = self._table.get_selected_iid()
        if iid is None or iid not in self._consultations_by_id:
            messagebox.showwarning(
                "Sélection requise",
                "Veuillez sélectionner une consultation dans l'historique.",
            )
            return None
        return self._consultations_by_id[iid]

    def _voir_compte_rendu(self) -> None:
        """Affiche le compte-rendu détaillé dans une popup."""
        c = self._get_selected_consultation()
        if c is None:
            return
        show_text_popup(
            self,
            f"Compte-rendu #{c.id}",
            c.generer_compte_rendu(),
        )

    def _imprimer_ordonnance(self) -> None:
        """Affiche l'ordonnance associée si elle existe."""
        c = self._get_selected_consultation()
        if c is None:
            return
        if c.ordonnance is None:
            messagebox.showinfo(
                "Aucune ordonnance",
                "Aucune ordonnance n'a été rédigée lors de cette consultation.",
            )
            return
        show_text_popup(
            self,
            f"Ordonnance — {c.enfant.get_nom_complet()}",
            c.ordonnance.imprimer(),
        )
