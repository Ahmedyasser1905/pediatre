"""Onglet de facturation et d'encaissement pour la secrétaire."""

import tkinter as tk
from tkinter import messagebox, simpledialog, ttk
from typing import Callable

from exceptions import (
    BaseDeDonneesVerrouilleeError,
    ConflitDeMiseAJourError,
    PaiementError,
)
from gui.widgets import COLORS, SearchTable, show_text_popup
from models.consultation import Consultation
from models.paiement.paiement_assurance import PaiementAssurance
from models.paiement.paiement_carte import PaiementCarte
from models.paiement.paiement_especes import PaiementEspeces
from models.paiement.strategie_paiement import StrategiePaiement
from models.secretaire import Secretaire
from models.statut_facture import StatutFacture
from services.consultation_service import ConsultationService
from services.facturation_service import FacturationService


class FacturationFrame(ttk.Frame):
    """Gère l'émission de factures et le paiement selon 3 stratégies."""

    def __init__(
        self,
        master: tk.Misc,
        secretaire: Secretaire,
        consultation_service: ConsultationService,
        facturation_service: FacturationService,
        on_changed: Callable[[], None] | None = None,
    ) -> None:
        """Initialise l'écran de facturation."""
        super().__init__(master, padding=14)
        self._secretaire = secretaire
        self._consultation_service = consultation_service
        self._facturation_service = facturation_service
        self._on_changed = on_changed
        self._consultations_by_id: dict[str, Consultation] = {}

        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        """Construit le tableau des consultations/factures et le panneau de paiement."""
        self.columnconfigure(0, weight=3)
        self.columnconfigure(1, weight=2)
        self.rowconfigure(0, weight=1)

        left = ttk.Frame(self)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        ttk.Label(
            left, text="Consultations et factures", style="Subtitle.TLabel"
        ).pack(anchor="w", pady=(0, 8))

        self._table = SearchTable(
            left,
            columns=[
                ("id", "Cons.", 50),
                ("date", "Date", 85),
                ("enfant", "Enfant", 130),
                ("pediatre", "Pédiatre", 130),
                ("facture", "N° Facture", 105),
                ("montant", "Montant", 75),
                ("statut", "Statut", 95),
            ],
            on_select=self._on_select,
        )
        self._table.pack(fill="both", expand=True)

        btn_left = ttk.Frame(left)
        btn_left.pack(fill="x", pady=(8, 0))
        ttk.Button(
            btn_left,
            text="Émettre facture",
            command=self._emettre_facture,
        ).pack(side="left", padx=(0, 8))
        ttk.Button(
            btn_left,
            text="Voir reçu",
            command=self._voir_recu,
        ).pack(side="left")
        ttk.Button(btn_left, text="Actualiser", command=self.refresh).pack(side="right")

        right = ttk.Frame(self, style="Card.TFrame", padding=16)
        right.grid(row=0, column=1, sticky="nsew")

        ttk.Label(
            right,
            text="Encaisser un paiement",
            style="Subtitle.TLabel",
            background=COLORS["card"],
        ).pack(anchor="w", pady=(0, 10))

        self._info_var = tk.StringVar(value="Sélectionnez une consultation à gauche.")
        ttk.Label(
            right,
            textvariable=self._info_var,
            style="Muted.TLabel",
            background=COLORS["card"],
            wraplength=280,
        ).pack(anchor="w", pady=(0, 12))

        mode_box = ttk.Frame(right, style="Card.TFrame")
        mode_box.pack(fill="x", pady=(0, 10))
        ttk.Label(mode_box, text="Mode de paiement :", style="Card.TLabel").pack(
            anchor="w", pady=(0, 4)
        )
        self._mode_var = tk.StringVar(value="Especes")
        for label, val in (
            ("Espèces", "Especes"),
            ("Carte bancaire", "Carte"),
            ("Assurance", "Assurance"),
        ):
            ttk.Radiobutton(
                mode_box,
                text=label,
                value=val,
                variable=self._mode_var,
                command=self._render_strategy_fields,
            ).pack(anchor="w")

        self._fields_frame = ttk.Frame(right, style="Card.TFrame")
        self._fields_frame.pack(fill="x", pady=(6, 16))

        self._especes_recu_var = tk.StringVar()
        self._carte_num_var = tk.StringVar()
        self._carte_titulaire_var = tk.StringVar()
        self._assur_num_var = tk.StringVar()
        self._assur_taux_var = tk.StringVar(value="80")
        self._assur_org_var = tk.StringVar(value="Mutuelle Santé")

        self._render_strategy_fields()

        ttk.Button(
            right,
            text="Payer la facture",
            style="Primary.TButton",
            command=self._payer,
        ).pack(fill="x")

    def _render_strategy_fields(self) -> None:
        """Affiche les champs spécifiques à la stratégie de paiement sélectionnée."""
        for child in self._fields_frame.winfo_children():
            child.destroy()

        mode = self._mode_var.get()
        if mode == "Especes":
            ttk.Label(
                self._fields_frame,
                text="Montant remis (€, optionnel) :",
                style="Card.TLabel",
            ).pack(anchor="w", pady=(0, 4))
            ttk.Entry(self._fields_frame, textvariable=self._especes_recu_var).pack(
                fill="x"
            )
        elif mode == "Carte":
            ttk.Label(
                self._fields_frame,
                text="Numéro de carte (16 chiffres) :",
                style="Card.TLabel",
            ).pack(anchor="w", pady=(0, 4))
            ttk.Entry(self._fields_frame, textvariable=self._carte_num_var).pack(
                fill="x", pady=(0, 8)
            )
            ttk.Label(
                self._fields_frame,
                text="Titulaire (optionnel) :",
                style="Card.TLabel",
            ).pack(anchor="w", pady=(0, 4))
            ttk.Entry(self._fields_frame, textvariable=self._carte_titulaire_var).pack(
                fill="x"
            )
        elif mode == "Assurance":
            ttk.Label(
                self._fields_frame,
                text="Numéro d'assurance :",
                style="Card.TLabel",
            ).pack(anchor="w", pady=(0, 4))
            ttk.Entry(self._fields_frame, textvariable=self._assur_num_var).pack(
                fill="x", pady=(0, 8)
            )
            ttk.Label(
                self._fields_frame,
                text="Taux de couverture (%) :",
                style="Card.TLabel",
            ).pack(anchor="w", pady=(0, 4))
            ttk.Entry(self._fields_frame, textvariable=self._assur_taux_var).pack(
                fill="x", pady=(0, 8)
            )
            ttk.Label(
                self._fields_frame,
                text="Organisme :",
                style="Card.TLabel",
            ).pack(anchor="w", pady=(0, 4))
            ttk.Entry(self._fields_frame, textvariable=self._assur_org_var).pack(
                fill="x"
            )

    def refresh(self) -> None:
        """Recharge la liste des consultations et factures associées."""
        consultations = self._consultation_service.get_toutes_consultations()
        self._consultations_by_id.clear()
        rows = []
        for c in consultations:
            iid = str(c.id)
            self._consultations_by_id[iid] = c
            f = c.facture
            num_f = f.numero if f is not None else "Non émise"
            montant = f"{f.montant:.2f} €" if f is not None else "-"
            statut = f.statut.value if f is not None else "SANS_FACTURE"
            tag = statut if statut in ("EN_ATTENTE", "PAYEE") else ""
            rows.append(
                (
                    iid,
                    (
                        c.id,
                        c.date.strftime("%d/%m/%Y"),
                        c.enfant.get_nom_complet(),
                        f"Dr. {c.pediatre.get_nom_complet()}",
                        num_f,
                        montant,
                        statut,
                    ),
                    tag,
                )
            )
        self._table.set_rows(rows)

    def _on_select(self, iid: str | None) -> None:
        """Met à jour le texte récapitulatif de la facture sélectionnée."""
        if iid is None or iid not in self._consultations_by_id:
            return
        c = self._consultations_by_id[iid]
        if c.facture is None:
            self._info_var.set(
                f"Consultation #{c.id} ({c.enfant.get_nom_complet()}) : aucune facture émise."
            )
        else:
            self._info_var.set(
                f"Facture {c.facture.numero} | {c.enfant.get_nom_complet()}\n"
                f"Montant : {c.facture.montant:.2f} € | Statut : {c.facture.statut.value}"
            )

    def _get_selected_consultation(self) -> Consultation | None:
        """Retourne la consultation sélectionnée ou alerte."""
        iid = self._table.get_selected_iid()
        if iid is None or iid not in self._consultations_by_id:
            messagebox.showwarning("Sélection requise", "Veuillez sélectionner une consultation.")
            return None
        return self._consultations_by_id[iid]

    def _emettre_facture(self) -> None:
        """Émet une facture pour une consultation qui n'en a pas encore."""
        c = self._get_selected_consultation()
        if c is None:
            return
        if c.facture is not None:
            messagebox.showinfo(
                "Facture existante",
                f"La facture {c.facture.numero} ({c.facture.montant:.2f} €) existe déjà.",
            )
            return
        montant = simpledialog.askfloat(
            "Montant de la facture",
            "Entrez le montant de la consultation (€) :",
            initialvalue=50.0,
            minvalue=1.0,
            parent=self,
        )
        if montant is None:
            return
        try:
            facture = self._secretaire.emettre_facture(
                c, montant=montant, service=self._facturation_service
            )
        except PaiementError as exc:
            messagebox.showerror("Erreur", str(exc))
            return
        self.refresh()
        if self._on_changed is not None:
            self._on_changed()
        messagebox.showinfo("Facture émise", f"Facture {facture.numero} émise avec succès.")

    def _build_strategy(self) -> StrategiePaiement:
        """Construit et valide la stratégie de paiement depuis le formulaire."""
        mode = self._mode_var.get()
        if mode == "Especes":
            recu_txt = self._especes_recu_var.get().strip().replace(",", ".")
            if not recu_txt:
                return PaiementEspeces()
            try:
                recu = float(recu_txt)
            except ValueError as exc:
                raise PaiementError("Le montant remis en espèces doit être un nombre.") from exc
            return PaiementEspeces(montant_recu=recu)

        if mode == "Carte":
            return PaiementCarte(
                numero_carte=self._carte_num_var.get(),
                titulaire=self._carte_titulaire_var.get(),
            )

        taux_txt = self._assur_taux_var.get().strip().replace(",", ".")
        try:
            taux = float(taux_txt)
        except ValueError as exc:
            raise PaiementError("Le taux de couverture doit être un nombre.") from exc
        return PaiementAssurance(
            numero_assurance=self._assur_num_var.get(),
            taux_couverture=taux,
            organisme=self._assur_org_var.get(),
        )

    def _payer(self) -> None:
        """Encaisse la facture sélectionnée et affiche le reçu."""
        c = self._get_selected_consultation()
        if c is None:
            return
        if c.facture is None or c.facture.id is None:
            messagebox.showwarning(
                "Facture manquante",
                "Veuillez d'abord émettre une facture pour cette consultation.",
            )
            return
        try:
            strategie = self._build_strategy()
            recu = self._facturation_service.payer_facture(
                c.facture.id,
                strategie,
                expected_version=c.facture.version,
            )
        except ConflitDeMiseAJourError as exc:
            messagebox.showwarning("Conflit de mise à jour", str(exc))
            self.refresh()
            if self._on_changed is not None:
                self._on_changed()
            return
        except (PaiementError, BaseDeDonneesVerrouilleeError) as exc:
            messagebox.showerror("Paiement refusé", str(exc))
            return

        self.refresh()
        if self._on_changed is not None:
            self._on_changed()
        show_text_popup(self, f"Reçu — {c.facture.numero}", recu)

    def _voir_recu(self) -> None:
        """Affiche le reçu d'une facture déjà réglée."""
        c = self._get_selected_consultation()
        if c is None or c.facture is None or c.facture.id is None:
            return
        try:
            recu = self._facturation_service.generer_recu(c.facture.id)
        except PaiementError as exc:
            messagebox.showwarning("Reçu indisponible", str(exc))
            return
        show_text_popup(self, f"Reçu — {c.facture.numero}", recu)
