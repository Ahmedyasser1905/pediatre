"""Onglet Mes enfants pour le parent."""

import datetime
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable

from gui.widgets import COLORS, SearchTable
from models.enfant import Enfant
from models.parent import Parent
from services.enfant_service import EnfantService


class MesEnfantsFrame(ttk.Frame):
    """Affiche les enfants du parent avec formulaire d'ajout et modification."""

    def __init__(
        self,
        master: tk.Misc,
        parent: Parent,
        enfant_service: EnfantService,
        on_data_changed: Callable[[], None] | None = None,
    ) -> None:
        """Initialise l'écran de gestion des enfants du parent."""
        super().__init__(master, padding=14)
        self._parent = parent
        self._enfant_service = enfant_service
        self._on_data_changed = on_data_changed
        self._enfants_by_id: dict[str, Enfant] = {}
        self._editing_id: int | None = None

        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        """Construit le tableau des enfants et le formulaire latéral."""
        self.columnconfigure(0, weight=3)
        self.columnconfigure(1, weight=2)
        self.rowconfigure(0, weight=1)

        left = ttk.Frame(self)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        ttk.Label(left, text="Mes enfants inscrits", style="Subtitle.TLabel").pack(
            anchor="w", pady=(0, 8)
        )
        self._table = SearchTable(
            left,
            columns=[
                ("id", "ID", 45),
                ("nom", "Nom complet", 160),
                ("naissance", "Naissance", 95),
                ("age", "Âge", 60),
                ("sexe", "Sexe", 50),
                ("allergies", "Allergies", 160),
                ("dossier", "Dossier", 85),
            ],
            on_select=self._on_select_row,
        )
        self._table.pack(fill="both", expand=True)

        right = ttk.Frame(self, style="Card.TFrame", padding=16)
        right.grid(row=0, column=1, sticky="nsew")

        self._form_title = ttk.Label(
            right,
            text="Ajouter un enfant",
            style="Subtitle.TLabel",
            background=COLORS["card"],
        )
        self._form_title.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 12))

        self._nom_var = tk.StringVar()
        self._prenom_var = tk.StringVar()
        self._dob_var = tk.StringVar(value="2023-01-15")
        self._sexe_var = tk.StringVar(value="M")
        self._allergies_var = tk.StringVar()

        fields = [
            ("Nom :", self._nom_var),
            ("Prénom :", self._prenom_var),
            ("Date naissance (AAAA-MM-JJ) :", self._dob_var),
        ]
        for row_idx, (label, var) in enumerate(fields, start=1):
            ttk.Label(right, text=label, style="Card.TLabel").grid(
                row=row_idx, column=0, sticky="w", pady=6, padx=(0, 8)
            )
            ttk.Entry(right, textvariable=var, width=24).grid(
                row=row_idx, column=1, sticky="ew", pady=6
            )

        ttk.Label(right, text="Sexe :", style="Card.TLabel").grid(
            row=4, column=0, sticky="w", pady=6, padx=(0, 8)
        )
        ttk.Combobox(
            right,
            textvariable=self._sexe_var,
            values=["M", "F"],
            state="readonly",
            width=21,
        ).grid(row=4, column=1, sticky="ew", pady=6)

        ttk.Label(
            right,
            text="Allergies (séparées par ,) :",
            style="Card.TLabel",
        ).grid(row=5, column=0, sticky="w", pady=6, padx=(0, 8))
        ttk.Entry(right, textvariable=self._allergies_var, width=24).grid(
            row=5, column=1, sticky="ew", pady=6
        )

        btn_bar = ttk.Frame(right, style="Card.TFrame")
        btn_bar.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(16, 0))
        ttk.Button(
            btn_bar,
            text="Enregistrer",
            style="Primary.TButton",
            command=self._save_child,
        ).pack(side="left", padx=(0, 8))
        ttk.Button(btn_bar, text="Nouveau", command=self._reset_form).pack(side="left")

        right.columnconfigure(1, weight=1)

    def refresh(self) -> None:
        """Recharge la liste des enfants du parent."""
        if self._parent.id is None:
            return
        enfants = self._enfant_service.get_enfants_parent(self._parent.id)
        self._enfants_by_id.clear()
        rows = []
        for e in enfants:
            iid = str(e.id)
            self._enfants_by_id[iid] = e
            allergies_txt = ", ".join(e.allergies) if e.allergies else "Aucune"
            rows.append(
                (
                    iid,
                    (
                        e.id,
                        e.get_nom_complet(),
                        e.date_naissance.strftime("%d/%m/%Y"),
                        f"{e.get_age()} ans",
                        e.sexe,
                        allergies_txt,
                        e.dossier_medical.numero,
                    ),
                    "",
                )
            )
        self._table.set_rows(rows)

    def _on_select_row(self, iid: str | None) -> None:
        """Pré-remplit le formulaire avec l'enfant sélectionné."""
        if iid is None or iid not in self._enfants_by_id:
            return
        enfant = self._enfants_by_id[iid]
        self._editing_id = enfant.id
        self._form_title.configure(text=f"Modifier {enfant.get_nom_complet()}")
        self._nom_var.set(enfant.nom)
        self._prenom_var.set(enfant.prenom)
        self._dob_var.set(enfant.date_naissance.isoformat())
        self._sexe_var.set(enfant.sexe)
        self._allergies_var.set(", ".join(enfant.allergies))

    def _reset_form(self) -> None:
        """Réinitialise le formulaire en mode création."""
        self._editing_id = None
        self._form_title.configure(text="Ajouter un enfant")
        self._nom_var.set("")
        self._prenom_var.set("")
        self._dob_var.set("2023-01-15")
        self._sexe_var.set("M")
        self._allergies_var.set("")

    def _save_child(self) -> None:
        """Valide et crée ou met à jour l'enfant via EnfantService."""
        nom = self._nom_var.get().strip()
        prenom = self._prenom_var.get().strip()
        dob_str = self._dob_var.get().strip()
        sexe = self._sexe_var.get().strip()
        allergies = [
            a.strip() for a in self._allergies_var.get().split(",") if a.strip()
        ]

        try:
            dob = datetime.date.fromisoformat(dob_str)
        except ValueError:
            messagebox.showerror(
                "Date invalide",
                "Veuillez saisir la date de naissance au format AAAA-MM-JJ.",
            )
            return

        try:
            if self._editing_id is None:
                self._enfant_service.ajouter_enfant(
                    parent=self._parent,
                    nom=nom,
                    prenom=prenom,
                    date_naissance=dob,
                    sexe=sexe,
                    allergies=allergies,
                )
                messagebox.showinfo(
                    "Enfant inscrit",
                    f"{prenom} {nom} a été inscrit avec son dossier médical.",
                )
            else:
                self._enfant_service.modifier_enfant(
                    enfant_id=self._editing_id,
                    nom=nom,
                    prenom=prenom,
                    date_naissance=dob,
                    sexe=sexe,
                    allergies=allergies,
                )
                messagebox.showinfo(
                    "Enfant modifié",
                    f"Les informations de {prenom} {nom} ont été mises à jour.",
                )
        except ValueError as exc:
            messagebox.showerror("Erreur de validation", str(exc))
            return

        self._reset_form()
        self.refresh()
        if self._on_data_changed is not None:
            self._on_data_changed()
