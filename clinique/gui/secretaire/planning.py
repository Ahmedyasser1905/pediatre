"""Vue Planning journalier (09h00-17h00 par tranches de 30 min) pour la secrétaire."""

import datetime
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable

from exceptions import (
    BaseDeDonneesVerrouilleeError,
    ConflitDeMiseAJourError,
    RendezVousError,
)
from gui.widgets import COLORS, DatePicker, SearchTable, TimePicker
from models.enfant import Enfant
from models.parent import Parent
from models.pediatre import Pediatre
from models.rendez_vous import RendezVous
from models.secretaire import Secretaire
from services.auth_service import AuthService
from services.enfant_service import EnfantService
from services.rendez_vous_service import RendezVousService


class PlanningFrame(ttk.Frame):
    """Grille horaire journalière permettant de réserver ou gérer un créneau par double-clic."""

    def __init__(
        self,
        master: tk.Misc,
        secretaire: Secretaire,
        auth_service: AuthService,
        enfant_service: EnfantService,
        rdv_service: RendezVousService,
        on_changed: Callable[[], None] | None = None,
    ) -> None:
        """Initialise la vue planning de la secrétaire."""
        super().__init__(master, padding=14)
        self._secretaire = secretaire
        self._auth_service = auth_service
        self._enfant_service = enfant_service
        self._rdv_service = rdv_service
        self._on_changed = on_changed

        self._pediatres_map: dict[str, Pediatre] = {}
        self._slots_data: dict[str, tuple[datetime.time, RendezVous | None]] = {}

        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        """Construit les filtres pédiatre/date et la grille horaire."""
        controls = ttk.Frame(self)
        controls.pack(fill="x", pady=(0, 10))

        ttk.Label(controls, text="Pédiatre :").pack(side="left", padx=(0, 6))
        self._ped_var = tk.StringVar()
        self._ped_cb = ttk.Combobox(
            controls, textvariable=self._ped_var, state="readonly", width=30
        )
        self._ped_cb.pack(side="left", padx=(0, 16))
        self._ped_cb.bind("<<ComboboxSelected>>", lambda _e: self._load_grid())

        ttk.Label(controls, text="Date :").pack(side="left", padx=(0, 6))
        self._date_picker = DatePicker(
            controls, initial_date=datetime.date.today(), on_change=lambda _d: self._load_grid()
        )
        self._date_picker.pack(side="left", padx=(0, 12))

        ttk.Button(controls, text="Actualiser", command=self.refresh).pack(side="right")

        ttk.Label(
            self,
            text="Astuce : double-cliquez sur un créneau libre pour réserver, ou sur un créneau réservé pour le gérer.",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(0, 6))

        self._table = SearchTable(
            self,
            columns=[
                ("heure", "Créneau", 90),
                ("etat", "Disponibilité", 110),
                ("enfant", "Enfant", 155),
                ("parent", "Parent", 155),
                ("motif", "Motif", 230),
                ("statut", "Statut", 105),
            ],
            searchable=False,
            height=16,
            on_double_click=self._on_double_click_slot,
        )
        self._table.pack(fill="both", expand=True)

    def refresh(self) -> None:
        """Recharge la liste des pédiatres et la grille du jour."""
        pediatres = self._auth_service.get_pediatres()
        self._pediatres_map.clear()
        labels: list[str] = []
        for p in pediatres:
            label = f"Dr. {p.get_nom_complet()} ({p.specialite})"
            self._pediatres_map[label] = p
            labels.append(label)
        self._ped_cb["values"] = labels
        if labels and self._ped_var.get() not in self._pediatres_map:
            self._ped_var.set(labels[0])
        self._load_grid()

    def _load_grid(self) -> None:
        """Génère les 16 lignes de 09h00 à 17h00 et y place les RDV actifs."""
        pediatre = self._pediatres_map.get(self._ped_var.get())
        if pediatre is None:
            return
        try:
            date_cible = self._date_picker.get_date()
        except ValueError as exc:
            messagebox.showerror("Date invalide", str(exc))
            return

        rdvs = self._secretaire.gerer_planning(pediatre, date_cible, service=self._rdv_service)
        self._slots_data.clear()
        rows: list[tuple[str, tuple[str, ...], str]] = []

        curseur = datetime.datetime.combine(date_cible, datetime.time(9, 0))
        limite = datetime.datetime.combine(date_cible, datetime.time(17, 0))
        pas = datetime.timedelta(minutes=30)

        while curseur < limite:
            slot_time = curseur.time()
            fin_slot = curseur + pas
            trouve: RendezVous | None = None
            for rdv in rdvs:
                rdv_debut = datetime.datetime.combine(rdv.date, rdv.heure)
                rdv_fin = rdv_debut + datetime.timedelta(minutes=rdv.duree_minutes)
                if curseur < rdv_fin and rdv_debut < fin_slot:
                    trouve = rdv
                    break

            iid = slot_time.strftime("%H:%M")
            self._slots_data[iid] = (slot_time, trouve)
            if trouve is None:
                rows.append(
                    (
                        iid,
                        (
                            f"{slot_time.strftime('%H:%M')} - {fin_slot.strftime('%H:%M')}",
                            "Libre",
                            "-",
                            "-",
                            "-",
                            "LIBRE",
                        ),
                        "LIBRE",
                    )
                )
            else:
                rows.append(
                    (
                        iid,
                        (
                            f"{slot_time.strftime('%H:%M')} - {fin_slot.strftime('%H:%M')}",
                            "Réservé",
                            trouve.enfant.get_nom_complet(),
                            trouve.parent.get_nom_complet(),
                            trouve.motif,
                            trouve.statut.value,
                        ),
                        trouve.statut.value,
                    )
                )
            curseur = fin_slot

        self._table.set_rows(rows)

    def _on_double_click_slot(self, iid: str) -> None:
        """Ouvre le dialogue de réservation ou de gestion selon l'état du créneau."""
        if iid not in self._slots_data:
            return
        pediatre = self._pediatres_map.get(self._ped_var.get())
        if pediatre is None:
            return
        try:
            date_cible = self._date_picker.get_date()
        except ValueError:
            return

        slot_time, rdv = self._slots_data[iid]
        if rdv is None:
            self._open_book_dialog(pediatre, date_cible, slot_time)
        else:
            self._open_manage_dialog(rdv)

    def _open_book_dialog(
        self,
        pediatre: Pediatre,
        date_cible: datetime.date,
        slot_time: datetime.time,
    ) -> None:
        """Dialogue pour enregistrer un rendez-vous au nom d'un parent."""
        parents = self._auth_service.get_parents()
        if not parents:
            messagebox.showwarning("Aucun parent", "Aucun parent enregistré.")
            return

        win = tk.Toplevel(self)
        win.title(f"Enregistrer un RDV — {date_cible.strftime('%d/%m/%Y')} à {slot_time.strftime('%H:%M')}")
        win.geometry("430x270")
        win.transient(self.winfo_toplevel())
        win.grab_set()

        frame = ttk.Frame(win, padding=16)
        frame.pack(fill="both", expand=True)

        ttk.Label(
            frame,
            text=f"Dr. {pediatre.get_nom_complet()} | {date_cible.strftime('%d/%m/%Y')} à {slot_time.strftime('%H:%M')}",
            style="Subtitle.TLabel",
        ).pack(anchor="w", pady=(0, 12))

        form = ttk.Frame(frame)
        form.pack(fill="x")

        parents_map = {f"{p.get_nom_complet()} (ID #{p.id})": p for p in parents}
        parent_var = tk.StringVar(value=next(iter(parents_map)))
        enfant_var = tk.StringVar()
        enfants_map: dict[str, Enfant] = {}

        ttk.Label(form, text="Parent :").grid(row=0, column=0, sticky="w", pady=6, padx=(0, 10))
        parent_cb = ttk.Combobox(
            form, textvariable=parent_var, values=list(parents_map.keys()), state="readonly", width=30
        )
        parent_cb.grid(row=0, column=1, sticky="ew", pady=6)

        ttk.Label(form, text="Enfant :").grid(row=1, column=0, sticky="w", pady=6, padx=(0, 10))
        enfant_cb = ttk.Combobox(form, textvariable=enfant_var, state="readonly", width=30)
        enfant_cb.grid(row=1, column=1, sticky="ew", pady=6)

        def refresh_enfants(*_args: object) -> None:
            p = parents_map.get(parent_var.get())
            enfants_map.clear()
            if p is not None and p.id is not None:
                liste = self._enfant_service.get_enfants_parent(p.id)
                for e in liste:
                    enfants_map[e.get_nom_complet()] = e
            vals = list(enfants_map.keys())
            enfant_cb["values"] = vals
            enfant_var.set(vals[0] if vals else "")

        parent_cb.bind("<<ComboboxSelected>>", refresh_enfants)
        refresh_enfants()

        ttk.Label(form, text="Motif :").grid(row=2, column=0, sticky="w", pady=6, padx=(0, 10))
        motif_var = tk.StringVar()
        ttk.Entry(form, textvariable=motif_var, width=32).grid(row=2, column=1, sticky="ew", pady=6)

        def enregistrer() -> None:
            p = parents_map.get(parent_var.get())
            e = enfants_map.get(enfant_var.get())
            if p is None or e is None:
                messagebox.showwarning("Sélection requise", "Veuillez choisir un parent et un enfant.", parent=win)
                return
            try:
                self._secretaire.enregistrer_rdv(
                    parent=p,
                    enfant=e,
                    pediatre=pediatre,
                    date=date_cible,
                    heure=slot_time,
                    motif=motif_var.get(),
                    service=self._rdv_service,
                )
            except RendezVousError as exc:
                messagebox.showerror("Erreur de réservation", str(exc), parent=win)
                return
            win.destroy()
            self._load_grid()
            if self._on_changed is not None:
                self._on_changed()
            messagebox.showinfo("RDV enregistré", "Le rendez-vous a été ajouté au planning.")

        ttk.Button(frame, text="Enregistrer", style="Primary.TButton", command=enregistrer).pack(
            anchor="e", pady=(16, 0)
        )

    def _open_manage_dialog(self, rdv: RendezVous) -> None:
        """Dialogue pour confirmer, annuler ou reprogrammer un créneau réservé."""
        if rdv.id is None:
            return
        win = tk.Toplevel(self)
        win.title(f"Gérer RDV #{rdv.id}")
        win.geometry("430x270")
        win.transient(self.winfo_toplevel())
        win.grab_set()

        frame = ttk.Frame(win, padding=16)
        frame.pack(fill="both", expand=True)

        ttk.Label(
            frame,
            text=f"RDV #{rdv.id} — {rdv.enfant.get_nom_complet()} ({rdv.statut.value})",
            style="Subtitle.TLabel",
        ).pack(anchor="w", pady=(0, 4))
        ttk.Label(
            frame,
            text=f"Parent : {rdv.parent.get_nom_complet()} | Motif : {rdv.motif}",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(0, 12))

        reprog_box = ttk.LabelFrame(frame, text="Reprogrammer", padding=10)
        reprog_box.pack(fill="x", pady=(0, 12))

        r1 = ttk.Frame(reprog_box)
        r1.pack(fill="x", pady=4)
        ttk.Label(r1, text="Date :", width=10).pack(side="left")
        dp = DatePicker(r1, initial_date=rdv.date)
        dp.pack(side="left")

        r2 = ttk.Frame(reprog_box)
        r2.pack(fill="x", pady=4)
        ttk.Label(r2, text="Heure :", width=10).pack(side="left")
        tp = TimePicker(r2, initial_time=rdv.heure)
        tp.pack(side="left")

        btns = ttk.Frame(frame)
        btns.pack(fill="x")

        def confirmer() -> None:
            try:
                self._secretaire.confirmer_rdv(
                    rdv.id,  # type: ignore[arg-type]
                    service=self._rdv_service,
                    expected_version=rdv.version,
                )
            except ConflitDeMiseAJourError as exc:
                messagebox.showwarning("Conflit de mise à jour", str(exc), parent=win)
                win.destroy()
                self._load_grid()
                if self._on_changed is not None:
                    self._on_changed()
                return
            except (RendezVousError, BaseDeDonneesVerrouilleeError) as exc:
                messagebox.showerror("Erreur", str(exc), parent=win)
                return
            win.destroy()
            self._load_grid()
            if self._on_changed is not None:
                self._on_changed()

        def annuler() -> None:
            try:
                self._rdv_service.annuler_rdv(
                    rdv.id,  # type: ignore[arg-type]
                    expected_version=rdv.version,
                    acteur_role="SECRETAIRE",
                    acteur_id=self._secretaire.id,
                )
            except ConflitDeMiseAJourError as exc:
                messagebox.showwarning("Conflit de mise à jour", str(exc), parent=win)
                win.destroy()
                self._load_grid()
                if self._on_changed is not None:
                    self._on_changed()
                return
            except (RendezVousError, BaseDeDonneesVerrouilleeError) as exc:
                messagebox.showerror("Erreur", str(exc), parent=win)
                return
            win.destroy()
            self._load_grid()
            if self._on_changed is not None:
                self._on_changed()

        def reprogrammer() -> None:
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
                self._load_grid()
                if self._on_changed is not None:
                    self._on_changed()
                return
            except (RendezVousError, BaseDeDonneesVerrouilleeError, ValueError) as exc:
                messagebox.showerror("Erreur", str(exc), parent=win)
                return
            win.destroy()
            self._load_grid()
            if self._on_changed is not None:
                self._on_changed()

        ttk.Button(btns, text="Confirmer", style="Primary.TButton", command=confirmer).pack(
            side="left", padx=(0, 6)
        )
        ttk.Button(btns, text="Reprogrammer", command=reprogrammer).pack(
            side="left", padx=(0, 6)
        )
        ttk.Button(btns, text="Annuler RDV", command=annuler).pack(side="left")
