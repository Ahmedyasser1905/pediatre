"""Formulaire de consultation médicale avec ordonnance optionnelle."""

import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable

from exceptions import (
    BaseDeDonneesVerrouilleeError,
    ConflitDeMiseAJourError,
    PaiementError,
    RendezVousError,
)
from gui.widgets import COLORS, show_text_popup
from models.enfant import Enfant
from models.pediatre import Pediatre
from models.rendez_vous import RendezVous
from services.consultation_service import ConsultationService
from services.enfant_service import EnfantService


class ConsultationFormFrame(ttk.Frame):
    """Permet au pédiatre de saisir une consultation et une ordonnance éventuelle."""

    def __init__(
        self,
        master: tk.Misc,
        pediatre: Pediatre,
        enfant_service: EnfantService,
        consultation_service: ConsultationService,
        on_saved: Callable[[], None] | None = None,
    ) -> None:
        """Initialise le formulaire de consultation."""
        super().__init__(master, padding=14)
        self._pediatre = pediatre
        self._enfant_service = enfant_service
        self._consultation_service = consultation_service
        self._on_saved = on_saved

        self._active_rdv: RendezVous | None = None
        self._enfants_map: dict[str, Enfant] = {}
        self._medicaments: list[str] = []

        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        """Construit le résumé patient, les champs cliniques et le bloc ordonnance."""
        self.columnconfigure(0, weight=3)
        self.columnconfigure(1, weight=2)
        self.rowconfigure(0, weight=1)

        left = ttk.Frame(self, style="Card.TFrame", padding=16)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))

        ttk.Label(
            left,
            text="Nouvelle consultation",
            style="Title.TLabel",
            background=COLORS["card"],
        ).pack(anchor="w", pady=(0, 8))

        self._rdv_banner_var = tk.StringVar(value="Consultation libre (sans RDV lié)")
        ttk.Label(
            left,
            textvariable=self._rdv_banner_var,
            style="Muted.TLabel",
            background=COLORS["card"],
        ).pack(anchor="w", pady=(0, 10))

        sel_row = ttk.Frame(left, style="Card.TFrame")
        sel_row.pack(fill="x", pady=(0, 8))
        ttk.Label(sel_row, text="Patient (Enfant) :", style="Card.TLabel").pack(
            side="left", padx=(0, 8)
        )
        self._enfant_var = tk.StringVar()
        self._enfant_cb = ttk.Combobox(
            sel_row, textvariable=self._enfant_var, state="readonly", width=34
        )
        self._enfant_cb.pack(side="left", fill="x", expand=True)
        self._enfant_cb.bind("<<ComboboxSelected>>", lambda _e: self._update_patient_info())

        self._patient_info_var = tk.StringVar()
        ttk.Label(
            left,
            textvariable=self._patient_info_var,
            background=COLORS["primary_light"],
            foreground=COLORS["primary_dark"],
            padding=10,
            justify="left",
            wraplength=460,
        ).pack(fill="x", pady=(4, 12))

        grid_f = ttk.Frame(left, style="Card.TFrame")
        grid_f.pack(fill="both", expand=True)
        grid_f.columnconfigure(1, weight=1)

        ttk.Label(grid_f, text="Poids (kg) :", style="Card.TLabel").grid(
            row=0, column=0, sticky="w", pady=6, padx=(0, 10)
        )
        self._poids_var = tk.StringVar(value="14.5")
        ttk.Entry(grid_f, textvariable=self._poids_var, width=14).grid(
            row=0, column=1, sticky="w", pady=6
        )

        ttk.Label(grid_f, text="Diagnostic :", style="Card.TLabel").grid(
            row=1, column=0, sticky="w", pady=6, padx=(0, 10)
        )
        self._diagnostic_var = tk.StringVar()
        ttk.Entry(grid_f, textvariable=self._diagnostic_var).grid(
            row=1, column=1, sticky="ew", pady=6
        )

        ttk.Label(grid_f, text="Observations :", style="Card.TLabel").grid(
            row=2, column=0, sticky="nw", pady=6, padx=(0, 10)
        )
        self._obs_text = tk.Text(grid_f, height=5, font=("Segoe UI", 10))
        self._obs_text.grid(row=2, column=1, sticky="nsew", pady=6)
        grid_f.rowconfigure(2, weight=1)

        ttk.Label(grid_f, text="Honoraires (€) :", style="Card.TLabel").grid(
            row=3, column=0, sticky="w", pady=6, padx=(0, 10)
        )
        self._montant_var = tk.StringVar(value="50.0")
        ttk.Entry(grid_f, textvariable=self._montant_var, width=14).grid(
            row=3, column=1, sticky="w", pady=6
        )

        # Colonne droite : Ordonnance optionnelle
        right = ttk.Frame(self, style="Card.TFrame", padding=16)
        right.grid(row=0, column=1, sticky="nsew")

        ttk.Label(
            right,
            text="Ordonnance (optionnelle)",
            style="Subtitle.TLabel",
            background=COLORS["card"],
        ).pack(anchor="w", pady=(0, 8))

        add_row = ttk.Frame(right, style="Card.TFrame")
        add_row.pack(fill="x", pady=(0, 8))
        self._med_entry_var = tk.StringVar()
        ttk.Entry(add_row, textvariable=self._med_entry_var).pack(
            side="left", fill="x", expand=True, padx=(0, 6)
        )
        ttk.Button(add_row, text="+ Ajouter", command=self._add_med).pack(side="left")

        self._med_listbox = tk.Listbox(right, height=7, font=("Segoe UI", 9))
        self._med_listbox.pack(fill="x", pady=(0, 6))
        ttk.Button(
            right, text="Retirer le médicament sélectionné", command=self._remove_med
        ).pack(anchor="w", pady=(0, 10))

        ttk.Label(right, text="Posologie :", style="Card.TLabel").pack(anchor="w")
        self._posologie_text = tk.Text(right, height=5, font=("Segoe UI", 10))
        self._posologie_text.pack(fill="both", expand=True, pady=(4, 14))

        ttk.Button(
            right,
            text="Enregistrer la consultation",
            style="Primary.TButton",
            command=self._save,
        ).pack(fill="x")

    def load_rendez_vous(self, rdv: RendezVous) -> None:
        """Pré-remplit le formulaire avec un rendez-vous confirmé issu de l'agenda."""
        self.refresh()
        self._active_rdv = rdv
        self._rdv_banner_var.set(
            f"RDV #{rdv.id} du {rdv.date.strftime('%d/%m/%Y')} à {rdv.heure.strftime('%H:%M')} "
            f"— Motif : {rdv.motif}"
        )
        for label, enfant in self._enfants_map.items():
            if enfant.id == rdv.enfant.id:
                self._enfant_var.set(label)
                break
        self._update_patient_info()

    def refresh(self) -> None:
        """Recharge la liste de tous les enfants disponibles."""
        enfants = self._enfant_service.get_tous_enfants()
        self._enfants_map.clear()
        labels: list[str] = []
        for e in enfants:
            label = f"{e.get_nom_complet()} (ID #{e.id})"
            self._enfants_map[label] = e
            labels.append(label)
        self._enfant_cb["values"] = labels
        if labels and self._enfant_var.get() not in self._enfants_map:
            self._enfant_var.set(labels[0])
        self._update_patient_info()

    def _update_patient_info(self) -> None:
        """Interroge Pediatre.examiner(enfant) et affiche les infos cliniques."""
        enfant = self._enfants_map.get(self._enfant_var.get())
        if enfant is None:
            self._patient_info_var.set("Aucun patient sélectionné.")
            return
        infos = self._pediatre.examiner(enfant)
        allergies = ", ".join(infos["allergies"]) if infos["allergies"] else "Aucune"
        antecedents = ", ".join(infos["antecedents"]) if infos["antecedents"] else "Aucun"
        self._patient_info_var.set(
            f"Patient : {infos['enfant']} | Âge : {infos['age']} ans | Sexe : {infos['sexe']}\n"
            f"Allergies : {allergies}\n"
            f"Antécédents : {antecedents}"
        )

    def _add_med(self) -> None:
        """Ajoute un médicament à la liste dynamique."""
        med = self._med_entry_var.get().strip()
        if not med:
            return
        self._medicaments.append(med)
        self._med_listbox.insert("end", med)
        self._med_entry_var.set("")

    def _remove_med(self) -> None:
        """Retire le médicament sélectionné de l'ordonnance."""
        sel = self._med_listbox.curselection()
        if not sel:
            return
        idx = int(sel[0])
        self._med_listbox.delete(idx)
        self._medicaments.pop(idx)

    def _reset_form(self) -> None:
        """Réinitialise le formulaire après enregistrement."""
        self._active_rdv = None
        self._rdv_banner_var.set("Consultation libre (sans RDV lié)")
        self._diagnostic_var.set("")
        self._obs_text.delete("1.0", "end")
        self._medicaments.clear()
        self._med_listbox.delete(0, "end")
        self._posologie_text.delete("1.0", "end")

    def _save(self) -> None:
        """Valide et crée la consultation, termine le RDV et déclenche la facture."""
        enfant = self._enfants_map.get(self._enfant_var.get())
        if enfant is None:
            messagebox.showwarning("Patient requis", "Veuillez sélectionner un enfant.")
            return

        try:
            poids = float(self._poids_var.get().strip().replace(",", "."))
        except ValueError:
            messagebox.showerror("Saisie invalide", "Le poids doit être un nombre valide.")
            return

        try:
            montant = float(self._montant_var.get().strip().replace(",", "."))
        except ValueError:
            messagebox.showerror("Saisie invalide", "Les honoraires doivent être un nombre valide.")
            return

        diagnostic = self._diagnostic_var.get().strip()
        observations = self._obs_text.get("1.0", "end").strip()
        posologie = self._posologie_text.get("1.0", "end").strip()
        meds = list(self._medicaments) if self._medicaments else None

        if meds and not posologie:
            messagebox.showwarning(
                "Posologie manquante",
                "Veuillez saisir une posologie pour les médicaments prescrits.",
            )
            return

        rdv_lie = self._active_rdv
        if rdv_lie is not None and rdv_lie.enfant.id != enfant.id:
            rdv_lie = None

        try:
            consultation = self._consultation_service.creer_consultation(
                pediatre=self._pediatre,
                enfant=enfant,
                diagnostic=diagnostic,
                observations=observations,
                poids=poids,
                rdv=rdv_lie,
                medicaments=meds,
                posologie=posologie,
                montant_facture=montant,
            )
        except ConflitDeMiseAJourError as exc:
            messagebox.showwarning("Conflit de mise à jour", str(exc))
            self._active_rdv = None
            self._rdv_banner_var.set("Consultation libre (sans RDV lié)")
            if self._on_saved is not None:
                self._on_saved()
            return
        except (ValueError, RendezVousError, PaiementError, BaseDeDonneesVerrouilleeError) as exc:
            messagebox.showerror("Enregistrement impossible", str(exc))
            return

        self._reset_form()
        if self._on_saved is not None:
            self._on_saved()

        if consultation.ordonnance is not None:
            show_text_popup(
                self,
                f"Ordonnance — {enfant.get_nom_complet()}",
                consultation.ordonnance.imprimer(),
            )
        else:
            show_text_popup(
                self,
                f"Compte-rendu — {enfant.get_nom_complet()}",
                consultation.generer_compte_rendu(),
            )
