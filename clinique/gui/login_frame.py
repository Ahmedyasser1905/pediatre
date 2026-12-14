"""Écran de connexion desktop réservé au personnel (Secrétaire / Pédiatre)."""

import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable

from exceptions import AuthentificationError
from gui.widgets import COLORS
from models.personne import Personne
from services.auth_service import AuthService, is_staff_password_required


class LoginFrame(ttk.Frame):
    """Écran d'accueil permettant au personnel de choisir un rôle et un compte."""

    def __init__(
        self,
        master: tk.Misc,
        auth_service: AuthService,
        on_login: Callable[[str, Personne], None],
    ) -> None:
        """Initialise la vue de connexion du personnel."""
        super().__init__(master, padding=24)
        self._auth_service = auth_service
        self._on_login = on_login
        self._users_map: dict[str, Personne] = {}
        self._require_password = is_staff_password_required()

        self._build_ui()
        self._refresh_users()

    def _build_ui(self) -> None:
        """Construit la carte centrale de connexion du personnel."""
        container = ttk.Frame(self)
        container.place(relx=0.5, rely=0.5, anchor="center")

        card = ttk.Frame(container, style="Card.TFrame", padding=30)
        card.pack()

        ttk.Label(
            card,
            text="Clinique Pédiatrique — Espace Personnel",
            style="Title.TLabel",
            background=COLORS["card"],
        ).pack(pady=(0, 4))
        subtitle = (
            "Authentification requise (REQUIRE_STAFF_PASSWORD=True)"
            if self._require_password
            else "Poste clinique — Secrétaire & Pédiatre (Parents via portail web)"
        )
        ttk.Label(
            card,
            text=subtitle,
            style="Muted.TLabel",
            background=COLORS["card"],
        ).pack(pady=(0, 20))

        form = ttk.Frame(card, style="Card.TFrame")
        form.pack(fill="x")

        ttk.Label(form, text="Rôle :", style="Card.TLabel").grid(
            row=0, column=0, sticky="w", pady=8, padx=(0, 12)
        )
        self._role_var = tk.StringVar(value=AuthService.STAFF_ROLES[0])
        role_cb = ttk.Combobox(
            form,
            textvariable=self._role_var,
            values=list(AuthService.STAFF_ROLES),
            state="readonly",
            width=28,
        )
        role_cb.grid(row=0, column=1, sticky="ew", pady=8)
        role_cb.bind("<<ComboboxSelected>>", lambda _e: self._refresh_users())

        ttk.Label(form, text="Utilisateur :", style="Card.TLabel").grid(
            row=1, column=0, sticky="w", pady=8, padx=(0, 12)
        )
        self._user_var = tk.StringVar()
        self._user_cb = ttk.Combobox(
            form,
            textvariable=self._user_var,
            state="readonly",
            width=28,
        )
        self._user_cb.grid(row=1, column=1, sticky="ew", pady=8)

        self._password_var = tk.StringVar()
        if self._require_password:
            ttk.Label(form, text="Mot de passe :", style="Card.TLabel").grid(
                row=2, column=0, sticky="w", pady=8, padx=(0, 12)
            )
            pwd_entry = ttk.Entry(
                form,
                textvariable=self._password_var,
                show="*",
                width=30,
            )
            pwd_entry.grid(row=2, column=1, sticky="ew", pady=8)
            pwd_entry.bind("<Return>", lambda _e: self._submit())

        ttk.Button(
            card,
            text="Se connecter",
            style="Primary.TButton",
            command=self._submit,
        ).pack(fill="x", pady=(20, 0))

    def refresh(self) -> None:
        """Recharge la liste des utilisateurs du personnel."""
        self._refresh_users()

    def _refresh_users(self) -> None:
        """Met à jour la liste déroulante selon le rôle sélectionné."""
        role = self._role_var.get()
        try:
            users = self._auth_service.get_utilisateurs_par_role(role)
        except AuthentificationError as exc:
            messagebox.showerror("Erreur d'authentification", str(exc))
            return

        self._users_map.clear()
        labels: list[str] = []
        for u in users:
            label = f"{u.get_nom_complet()} (ID #{u.id})"
            self._users_map[label] = u
            labels.append(label)

        self._user_cb["values"] = labels
        if labels:
            self._user_var.set(labels[0])
        else:
            self._user_var.set("")

    def _submit(self) -> None:
        """Valide le choix et connecte le membre du personnel sélectionné."""
        role = self._role_var.get()
        label = self._user_var.get()
        user = self._users_map.get(label)
        if user is None or user.id is None:
            messagebox.showwarning(
                "Sélection requise",
                "Veuillez sélectionner un utilisateur valide.",
            )
            return
        try:
            password = self._password_var.get() if self._require_password else None
            connecte = self._auth_service.connecter(role, user.id, password=password)
        except AuthentificationError as exc:
            messagebox.showerror("Erreur de connexion", str(exc))
            return
        self._password_var.set("")
        self._on_login(role, connecte)
