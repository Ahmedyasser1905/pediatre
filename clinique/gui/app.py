"""Fenêtre principale de l'application Tkinter Clinique Pédiatrique."""

import tkinter as tk
from tkinter import messagebox, ttk
import uuid
from typing import Callable

from exceptions import BaseDeDonneesVerrouilleeError
from gui.login_frame import LoginFrame
from gui.pediatre.pediatre_dashboard import PediatreDashboard
from gui.secretaire.secretaire_dashboard import SecretaireDashboard
from gui.widgets import COLORS, configure_style
from models.pediatre import Pediatre
from models.personne import Personne
from models.secretaire import Secretaire
from services.auth_service import AuthService
from services.consultation_service import ConsultationService
from services.enfant_service import EnfantService
from services.facturation_service import FacturationService
from services.notification_service import NotificationService
from services.rendez_vous_service import RendezVousService


class CliniqueApp(tk.Tk):
    """Fenêtre principale gérant navigation par rôle, polling temps réel et sessions."""

    POLL_INTERVAL_MS = 3000
    HEARTBEAT_INTERVAL_MS = 10000

    def __init__(
        self,
        auth_service: AuthService,
        rdv_service: RendezVousService,
        enfant_service: EnfantService,
        consultation_service: ConsultationService,
        facturation_service: FacturationService,
        notification_service: NotificationService,
        on_reset_demo: Callable[[], None] | None = None,
        on_cleanup: Callable[[], None] | None = None,
        initial_role: str | None = None,
        initial_user_id: int | None = None,
    ) -> None:
        """Initialise la fenêtre principale avec les services injectés."""
        super().__init__()
        self.title("Clinique Pédiatrique — Base partagée SQLite")
        self.geometry("1160x760")
        self.minsize(960, 620)
        configure_style(self)

        self._auth_service = auth_service
        self._rdv_service = rdv_service
        self._enfant_service = enfant_service
        self._consultation_service = consultation_service
        self._facturation_service = facturation_service
        self._notification_service = notification_service
        self._on_reset_demo = on_reset_demo
        self._on_cleanup = on_cleanup

        self._session_id: str = str(uuid.uuid4())
        self._current_view: ttk.Frame | None = None
        self._last_change_token: str = self._notification_service.get_change_token()
        self._last_notif_id: int = 0
        self._unread_count: int = 0
        self._poll_job: str | None = None
        self._heartbeat_job: str | None = None

        self._build_menu()
        self._build_topbar()

        self._content = ttk.Frame(self)
        self._content.pack(fill="both", expand=True)

        self._build_statusbar()

        self.protocol("WM_DELETE_WINDOW", self._on_close)

        if initial_role is not None and initial_user_id is not None:
            try:
                user = self._auth_service.connecter(initial_role, initial_user_id)
                self._on_login_success(initial_role, user)
            except Exception:
                self._show_login()
        else:
            self._show_login()

        self._schedule_poll()
        self._schedule_heartbeat()

    def _build_menu(self) -> None:
        """Crée la barre de menu Fichier (Réinitialiser, Quitter)."""
        menubar = tk.Menu(self)
        fichier_menu = tk.Menu(menubar, tearoff=0)
        fichier_menu.add_command(
            label="Réinitialiser les données de démo",
            command=self._reset_demo,
        )
        fichier_menu.add_separator()
        fichier_menu.add_command(label="Quitter", command=self._on_close)
        menubar.add_cascade(label="Fichier", menu=fichier_menu)
        self.configure(menu=menubar)

    def _build_topbar(self) -> None:
        """Crée la barre supérieure avec utilisateur, rôle, cloche de notifications et déconnexion."""
        self._topbar = ttk.Frame(self, style="Header.TFrame", padding=(14, 10))
        self._user_label = ttk.Label(
            self._topbar,
            text="",
            style="Header.TLabel",
        )
        self._user_label.pack(side="left")

        self._role_badge = tk.Label(
            self._topbar,
            text="",
            bg="#FFFFFF",
            fg=COLORS["primary_dark"],
            font=("Segoe UI", 9, "bold"),
            padx=10,
            pady=2,
        )
        self._role_badge.pack(side="left", padx=(12, 0))

        ttk.Button(
            self._topbar,
            text="Déconnexion",
            command=self._logout,
        ).pack(side="right")

        self._bell_btn = tk.Button(
            self._topbar,
            text="🔔 0",
            bg="#FFFFFF",
            fg=COLORS["primary_dark"],
            font=("Segoe UI", 9, "bold"),
            padx=10,
            pady=2,
            relief="flat",
            cursor="hand2",
            command=self._open_notifications,
        )
        self._bell_btn.pack(side="right", padx=(0, 10))

    def _build_statusbar(self) -> None:
        """Crée la barre d'état en bas de fenêtre pour les alertes temps réel."""
        bar = ttk.Frame(self, padding=(12, 5))
        bar.pack(fill="x", side="bottom")
        ttk.Separator(self, orient="horizontal").pack(fill="x", side="bottom")
        self._status_var = tk.StringVar(
            value="Synchronisation active (base SQLite partagée)."
        )
        ttk.Label(bar, textvariable=self._status_var, style="Muted.TLabel").pack(
            side="left"
        )

    def _notif_identity(self) -> tuple[str, int] | None:
        """Retourne (ROLE_UPPER, user_id) pour l'utilisateur connecté."""
        user = self._auth_service.utilisateur_courant
        role = self._auth_service.role_courant
        if user is None or user.id is None or role is None:
            return None
        return (role.upper(), user.id)

    def _update_bell(self) -> None:
        """Met à jour le compteur sur l'icône cloche."""
        if self._unread_count > 0:
            self._bell_btn.configure(
                text=f"🔔 {self._unread_count}",
                bg=COLORS["EN_ATTENTE_bg"],
                fg=COLORS["EN_ATTENTE_fg"],
            )
        else:
            self._bell_btn.configure(
                text="🔔 0",
                bg="#FFFFFF",
                fg=COLORS["primary_dark"],
            )

    def _open_notifications(self) -> None:
        """Ouvre la fenêtre des notifications avec double-clic sur RDV et tout marquer lu."""
        ident = self._notif_identity()
        if ident is None:
            return
        notif_role, user_id = ident

        win = tk.Toplevel(self)
        win.title("Mes notifications")
        win.geometry("760x420")
        win.transient(self)
        win.grab_set()

        frame = ttk.Frame(win, padding=14)
        frame.pack(fill="both", expand=True)

        ttk.Label(
            frame,
            text="Double-cliquez sur une notification pour ouvrir/sélectionner le rendez-vous associé.",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(0, 8))

        cols = ("etat", "date", "type", "message")
        tree = ttk.Treeview(frame, columns=cols, show="headings", selectmode="browse")
        tree.heading("etat", text="État")
        tree.heading("date", text="Date")
        tree.heading("type", text="Type")
        tree.heading("message", text="Message")
        tree.column("etat", width=75, anchor="center")
        tree.column("date", width=135, anchor="w")
        tree.column("type", width=120, anchor="w")
        tree.column("message", width=390, anchor="w")
        tree.tag_configure("UNREAD", font=("Segoe UI", 9, "bold"), background="#FFFBEB")
        tree.tag_configure("READ", font=("Segoe UI", 9), background="#FFFFFF")

        vsb = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=vsb.set)
        tree.pack(side="top", fill="both", expand=True)
        vsb.place(in_=tree, relx=1.0, rely=0.0, relheight=1.0, anchor="ne")

        records_by_iid: dict[str, object] = {}

        def load_rows() -> None:
            for item in tree.get_children():
                tree.delete(item)
            records_by_iid.clear()
            items = self._notification_service.get_for(notif_role, user_id, limit=50)
            for rec in items:
                iid = str(rec.id)
                records_by_iid[iid] = rec
                tag = "READ" if rec.is_read else "UNREAD"
                etat = "Lu" if rec.is_read else "Non lu"
                date_txt = rec.created_at[:19].replace("T", " ")
                tree.insert(
                    "",
                    "end",
                    iid=iid,
                    values=(etat, date_txt, rec.type, rec.message),
                    tags=(tag,),
                )
            self._unread_count = self._notification_service.count_unread(notif_role, user_id)
            self._update_bell()

        def on_double_click(_event: object) -> None:
            sel = tree.selection()
            if not sel:
                return
            iid = str(sel[0])
            rec = records_by_iid.get(iid)
            if rec is None:
                return
            self._notification_service.mark_read(notif_role, user_id, rec.id)  # type: ignore[attr-defined]
            load_rows()
            rdv_id = getattr(rec, "rdv_id", None)
            if rdv_id is not None:
                focus_fn = getattr(self._current_view, "focus_rdv", None)
                if callable(focus_fn):
                    win.destroy()
                    focus_fn(rdv_id)

        def mark_all() -> None:
            self._notification_service.mark_all_read(notif_role, user_id)
            load_rows()

        tree.bind("<Double-1>", on_double_click)
        load_rows()

        btn_bar = ttk.Frame(frame)
        btn_bar.pack(fill="x", pady=(10, 0))
        ttk.Button(
            btn_bar,
            text="Tout marquer comme lu",
            style="Primary.TButton",
            command=mark_all,
        ).pack(side="left")
        ttk.Button(btn_bar, text="Fermer", command=win.destroy).pack(side="right")

    def _clear_content(self) -> None:
        """Détruit la vue courante avant d'en afficher une nouvelle."""
        if self._current_view is not None:
            self._current_view.destroy()
            self._current_view = None

    def _show_login(self) -> None:
        """Affiche l'écran de connexion et masque la barre supérieure."""
        self._topbar.pack_forget()
        self._clear_content()
        login = LoginFrame(
            self._content,
            auth_service=self._auth_service,
            on_login=self._on_login_success,
        )
        login.pack(fill="both", expand=True)
        self._current_view = login

    def _on_login_success(self, role: str, user: Personne) -> None:
        """Affiche le tableau de bord du personnel et initialise les notifications."""
        self.title(f"Clinique Pédiatrique — {role} : {user.get_nom_complet()}")
        self._user_label.configure(text=f"Connecté : {user.get_nom_complet()}")
        self._role_badge.configure(text=role.upper())
        self._topbar.pack(fill="x", before=self._content)

        if user.id is not None:
            try:
                self._notification_service.send_heartbeat(
                    session_id=self._session_id,
                    user_id=user.id,
                    role=role,
                )
            except BaseDeDonneesVerrouilleeError:
                pass

            notif_role = role.upper()
            latest = self._notification_service.get_for(notif_role, user.id, limit=1)
            self._last_notif_id = latest[0].id if latest else 0
            self._unread_count = self._notification_service.count_unread(
                notif_role, user.id
            )
            self._update_bell()

        self._clear_content()
        if role == "Secretaire" and isinstance(user, Secretaire):
            view: ttk.Frame = SecretaireDashboard(
                self._content,
                secretaire=user,
                auth_service=self._auth_service,
                enfant_service=self._enfant_service,
                rdv_service=self._rdv_service,
                consultation_service=self._consultation_service,
                facturation_service=self._facturation_service,
                notification_service=self._notification_service,
            )
        elif role == "Pediatre" and isinstance(user, Pediatre):
            view = PediatreDashboard(
                self._content,
                pediatre=user,
                rdv_service=self._rdv_service,
                enfant_service=self._enfant_service,
                consultation_service=self._consultation_service,
            )
        else:
            messagebox.showerror(
                "Accès réservé",
                "L'application desktop est réservée aux Secrétaires et Pédiatres. "
                "Les Parents utilisent le portail web.",
            )
            self._show_login()
            return

        view.pack(fill="both", expand=True)
        self._current_view = view
        self._last_change_token = self._notification_service.get_change_token()

    def _schedule_poll(self) -> None:
        """Programme la vérification périodique toutes les 3 secondes."""
        self._poll_job = self.after(self.POLL_INTERVAL_MS, self._poll_updates)

    def _poll_updates(self) -> None:
        """Rafraîchit l'interface et poll les nouvelles notifications de l'utilisateur."""
        try:
            if self.grab_current() is None:
                ident = self._notif_identity()
                if ident is not None:
                    notif_role, user_id = ident
                    new_notifs = self._notification_service.get_for(
                        notif_role,
                        user_id,
                        after_id=self._last_notif_id,
                        limit=20,
                    )
                    if new_notifs:
                        self._last_notif_id = max(n.id for n in new_notifs)
                        # new_notifs est trié DESC -> [0] est le plus récent
                        self._status_var.set(f"🔔 {new_notifs[0].message}")

                    self._unread_count = self._notification_service.count_unread(
                        notif_role, user_id
                    )
                    self._update_bell()

                new_token = self._notification_service.get_change_token()
                if new_token != self._last_change_token:
                    self._last_change_token = new_token
                    auto_fn = getattr(self._current_view, "auto_refresh", None)
                    if callable(auto_fn):
                        auto_fn()
                elif isinstance(self._current_view, SecretaireDashboard):
                    self._current_view._connected_var.set(
                        self._notification_service.get_connected_summary()
                    )
        except BaseDeDonneesVerrouilleeError:
            self._status_var.set(
                "Base temporairement occupée — nouvelle tentative automatique..."
            )
        finally:
            self._schedule_poll()

    def _schedule_heartbeat(self) -> None:
        """Programme le heartbeat de session toutes les 10 secondes."""
        self._heartbeat_job = self.after(
            self.HEARTBEAT_INTERVAL_MS, self._heartbeat_tick
        )

    def _heartbeat_tick(self) -> None:
        """Envoie le heartbeat pour l'utilisateur actuellement connecté."""
        try:
            user = self._auth_service.utilisateur_courant
            role = self._auth_service.role_courant
            if user is not None and user.id is not None and role is not None:
                self._notification_service.send_heartbeat(
                    session_id=self._session_id,
                    user_id=user.id,
                    role=role,
                )
        except BaseDeDonneesVerrouilleeError:
            pass
        finally:
            self._schedule_heartbeat()

    def _logout(self) -> None:
        """Supprime la session active, déconnecte et revient à l'écran de connexion."""
        try:
            self._notification_service.end_session(self._session_id)
        except BaseDeDonneesVerrouilleeError:
            pass
        self._auth_service.deconnecter()
        self._last_notif_id = 0
        self._unread_count = 0
        self.title("Clinique Pédiatrique — Base partagée SQLite")
        self._show_login()

    def _reset_demo(self) -> None:
        """Réinitialise les données de démonstration après confirmation."""
        if not messagebox.askyesno(
            "Réinitialiser",
            "Voulez-vous restaurer toutes les données de démonstration initiales ?",
        ):
            return
        if self._on_reset_demo is not None:
            self._on_reset_demo()
        self._auth_service.deconnecter()
        self._last_notif_id = 0
        self._unread_count = 0
        self._update_bell()
        self._last_change_token = self._notification_service.get_change_token()
        self._show_login()
        messagebox.showinfo(
            "Données réinitialisées",
            "Les données de démonstration ont été restaurées.",
        )

    def _on_close(self) -> None:
        """Annule les timers, supprime la session active et ferme proprement."""
        if self._poll_job is not None:
            self.after_cancel(self._poll_job)
            self._poll_job = None
        if self._heartbeat_job is not None:
            self.after_cancel(self._heartbeat_job)
            self._heartbeat_job = None
        try:
            self._notification_service.end_session(self._session_id)
        except Exception:
            pass
        if self._on_cleanup is not None:
            self._on_cleanup()
        self.destroy()
