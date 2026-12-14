"""Onglet de prise de rendez-vous pour le parent avec créneaux cliquables."""

import datetime
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable

from exceptions import (
    BaseDeDonneesVerrouilleeError,
    ConflitDeMiseAJourError,
    CreneauIndisponibleError,
    RendezVousError,
)
from gui.widgets import COLORS, DatePicker
from models.enfant import Enfant
from models.parent import Parent
from models.pediatre import Pediatre
from services.auth_service import AuthService
from services.enfant_service import EnfantService
from services.rendez_vous_service import RendezVousService


class PrendreRdvFrame(ttk.Frame):
    """Permet à un parent de choisir enfant, pédiatre, date, créneau libre et motif."""

    def __init__(
        self,
        master: tk.Misc,
        parent: Parent,
        auth_service: AuthService,
        enfant_service: EnfantService,
        rdv_service: RendezVousService,
        on_booked: Callable[[], None] | None = None,
    ) -> None:
        """Initialise le formulaire interactif de prise de rendez-vous."""
        super().__init__(master, padding=16)
        self._parent = parent
        self._auth_service = auth_service
        self._enfant_service = enfant_service
        self._rdv_service = rdv_service
        self._on_booked = on_booked

        self._enfants_map: dict[str, Enfant] = {}
        self._pediatres_map: dict[str, Pediatre] = {}
        self._selected_slot: datetime.time | None = None
        self._slot_buttons: dict[datetime.time, tk.Button] = {}

        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        """Construit le formulaire de sélection et la grille de créneaux."""
        card = ttk.Frame(self, style="Card.TFrame", padding=20)
        card.pack(fill="both", expand=True)

        ttk.Label(
            card,
            text="Prendre un rendez-vous",
            style="Title.TLabel",
            background=COLORS["card"],
        ).pack(anchor="w", pady=(0, 12))

        form = ttk.Frame(card, style="Card.TFrame")
        form.pack(fill="x")

        ttk.Label(form, text="Enfant :", style="Card.TLabel").grid(
            row=0, column=0, sticky="w", pady=6, padx=(0, 12)
        )
        self._enfant_var = tk.StringVar()
        self._enfant_cb = ttk.Combobox(
            form, textvariable=self._enfant_var, state="readonly", width=34
        )
        self._enfant_cb.grid(row=0, column=1, sticky="w", pady=6)

        ttk.Label(form, text="Pédiatre :", style="Card.TLabel").grid(
            row=1, column=0, sticky="w", pady=6, padx=(0, 12)
        )
        self._pediatre_var = tk.StringVar()
        self._pediatre_cb = ttk.Combobox(
            form, textvariable=self._pediatre_var, state="readonly", width=34
        )
        self._pediatre_cb.grid(row=1, column=1, sticky="w", pady=6)
        self._pediatre_cb.bind("<<ComboboxSelected>>", lambda _e: self._load_slots())

        ttk.Label(form, text="Date :", style="Card.TLabel").grid(
            row=2, column=0, sticky="w", pady=6, padx=(0, 12)
        )
        demain = datetime.date.today() + datetime.timedelta(days=1)
        self._date_picker = DatePicker(
            form, initial_date=demain, on_change=lambda _d: self._load_slots()
        )
        self._date_picker.grid(row=2, column=1, sticky="w", pady=6)

        ttk.Label(form, text="Motif :", style="Card.TLabel").grid(
            row=3, column=0, sticky="w", pady=6, padx=(0, 12)
        )
        self._motif_var = tk.StringVar()
        self._motif_entry = ttk.Entry(form, textvariable=self._motif_var, width=42)
        self._motif_entry.grid(row=3, column=1, sticky="w", pady=6)
        ttk.Label(
            form,
            text="(ex. Visite de suivi, Fièvre, Vaccination)",
            style="Muted.TLabel",
            background=COLORS["card"],
        ).grid(row=3, column=2, sticky="w", padx=(8, 0), pady=6)

        ttk.Label(
            card,
            text="Créneaux disponibles (cliquez pour sélectionner) :",
            style="Subtitle.TLabel",
            background=COLORS["card"],
        ).pack(anchor="w", pady=(16, 8))

        self._slots_frame = ttk.Frame(card, style="Card.TFrame")
        self._slots_frame.pack(fill="x", pady=(0, 12))

        self._selected_label = ttk.Label(
            card,
            text="Aucun créneau sélectionné",
            style="Muted.TLabel",
            background=COLORS["card"],
        )
        self._selected_label.pack(anchor="w", pady=(0, 12))

        ttk.Button(
            card,
            text="Confirmer le rendez-vous",
            style="Primary.TButton",
            command=self._submit,
        ).pack(anchor="w")

    def refresh(self, preserve_input: bool = False) -> None:
        """Recharge les listes d'enfants, de pédiatres et les créneaux."""
        if self._parent.id is not None:
            enfants = self._enfant_service.get_enfants_parent(self._parent.id)
        else:
            enfants = self._parent.enfants

        self._enfants_map.clear()
        e_labels: list[str] = []
        for e in enfants:
            label = f"{e.get_nom_complet()} ({e.get_age()} ans)"
            self._enfants_map[label] = e
            e_labels.append(label)
        self._enfant_cb["values"] = e_labels
        if e_labels and self._enfant_var.get() not in self._enfants_map:
            self._enfant_var.set(e_labels[0])

        pediatres = self._auth_service.get_pediatres()
        self._pediatres_map.clear()
        p_labels: list[str] = []
        for p in pediatres:
            label = f"Dr. {p.get_nom_complet()} — {p.specialite}"
            self._pediatres_map[label] = p
            p_labels.append(label)
        self._pediatre_cb["values"] = p_labels
        if p_labels and self._pediatre_var.get() not in self._pediatres_map:
            self._pediatre_var.set(p_labels[0])

        self._load_slots(preserve_selection=preserve_input)

    def _load_slots(self, preserve_selection: bool = False) -> None:
        """Interroge get_creneaux_libres et affiche un bouton par créneau."""
        prev_slot = self._selected_slot if preserve_selection else None
        for child in self._slots_frame.winfo_children():
            child.destroy()
        self._slot_buttons.clear()
        self._selected_slot = None
        self._selected_label.configure(text="Aucun créneau sélectionné")

        pediatre = self._pediatres_map.get(self._pediatre_var.get())
        if pediatre is None or pediatre.id is None:
            return
        try:
            date_rdv = self._date_picker.get_date()
        except ValueError as exc:
            ttk.Label(
                self._slots_frame, text=str(exc), style="Muted.TLabel", background=COLORS["card"]
            ).pack(anchor="w")
            return

        creneaux = self._rdv_service.get_creneaux_libres(pediatre.id, date_rdv)
        maintenant = datetime.datetime.now()
        creneaux = [
            c for c in creneaux if datetime.datetime.combine(date_rdv, c) >= maintenant
        ]

        if not creneaux:
            ttk.Label(
                self._slots_frame,
                text="Aucun créneau disponible pour cette date.",
                style="Muted.TLabel",
                background=COLORS["card"],
            ).pack(anchor="w")
            return

        cols = 6
        for idx, slot in enumerate(creneaux):
            btn = tk.Button(
                self._slots_frame,
                text=slot.strftime("%H:%M"),
                width=9,
                pady=6,
                relief="solid",
                borderwidth=1,
                bg=COLORS["primary_light"],
                fg=COLORS["primary_dark"],
                font=("Segoe UI", 9, "bold"),
                cursor="hand2",
                command=lambda s=slot: self._select_slot(s),
            )
            btn.grid(row=idx // cols, column=idx % cols, padx=4, pady=4)
            self._slot_buttons[slot] = btn

        if prev_slot is not None and prev_slot in self._slot_buttons:
            self._select_slot(prev_slot)

    def _select_slot(self, slot: datetime.time) -> None:
        """Met en évidence le créneau horaire choisi."""
        self._selected_slot = slot
        for s, btn in self._slot_buttons.items():
            if s == slot:
                btn.configure(bg=COLORS["primary"], fg="#FFFFFF")
            else:
                btn.configure(bg=COLORS["primary_light"], fg=COLORS["primary_dark"])
        self._selected_label.configure(
            text=f"Créneau sélectionné : {slot.strftime('%H:%M')}"
        )

    def _submit(self) -> None:
        """Valide le formulaire et appelle Parent.prendre_rdv."""
        enfant = self._enfants_map.get(self._enfant_var.get())
        pediatre = self._pediatres_map.get(self._pediatre_var.get())
        if enfant is None:
            messagebox.showwarning(
                "Enfant manquant",
                "Veuillez d'abord inscrire ou sélectionner un enfant.",
            )
            return
        if pediatre is None:
            messagebox.showwarning("Pédiatre manquant", "Veuillez sélectionner un pédiatre.")
            return
        try:
            date_rdv = self._date_picker.get_date()
        except ValueError as exc:
            messagebox.showerror("Date invalide", str(exc))
            return
        if self._selected_slot is None:
            messagebox.showwarning(
                "Créneau requis",
                "Veuillez cliquer sur un créneau horaire disponible.",
            )
            return

        motif = self._motif_var.get().strip()
        if not motif:
            messagebox.showwarning(
                "Motif requis",
                "Veuillez saisir le motif du rendez-vous avant de confirmer.",
            )
            self._motif_entry.focus_set()
            return
        # Re-vérifier les créneaux libres juste avant de confirmer
        if pediatre.id is not None:
            libres = self._rdv_service.get_creneaux_libres(pediatre.id, date_rdv)
            if self._selected_slot not in libres:
                self._load_slots()
                messagebox.showerror(
                    "Réservation impossible",
                    "Ce créneau vient d'être réservé par quelqu'un d'autre. "
                    "Les créneaux disponibles ont été actualisés.",
                )
                return

        try:
            rdv = self._parent.prendre_rdv(
                enfant=enfant,
                pediatre=pediatre,
                date=date_rdv,
                heure=self._selected_slot,
                motif=motif,
                service=self._rdv_service,
            )
        except (CreneauIndisponibleError, ConflitDeMiseAJourError, RendezVousError, BaseDeDonneesVerrouilleeError) as exc:
            messagebox.showerror("Réservation impossible", str(exc))
            self._load_slots()
            return

        self._motif_var.set("")
        self._load_slots()
        messagebox.showinfo(
            "Rendez-vous enregistré",
            f"Rendez-vous #{rdv.id} créé pour {enfant.get_nom_complet()} "
            f"le {rdv.date.strftime('%d/%m/%Y')} à {rdv.heure.strftime('%H:%M')} "
            f"(statut : {rdv.statut.value}).",
        )
        if self._on_booked is not None:
            self._on_booked()
