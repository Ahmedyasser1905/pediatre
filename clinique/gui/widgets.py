"""Composants graphiques réutilisables et thème visuel Tkinter/ttk."""

import datetime
import tkinter as tk
from tkinter import ttk
from typing import Any, Callable

COLORS: dict[str, str] = {
    "primary": "#1D6FA5",
    "primary_dark": "#14527A",
    "primary_light": "#E6F2FA",
    "bg": "#F4F7FA",
    "card": "#FFFFFF",
    "text": "#1E293B",
    "muted": "#64748B",
    "border": "#CBD5E1",
    "EN_ATTENTE_bg": "#FEF3C7",
    "EN_ATTENTE_fg": "#B45309",
    "CONFIRME_bg": "#D1FAE5",
    "CONFIRME_fg": "#047857",
    "ANNULE_bg": "#FEE2E2",
    "ANNULE_fg": "#B91C1C",
    "TERMINE_bg": "#E2E8F0",
    "TERMINE_fg": "#475569",
    "PAYEE_bg": "#D1FAE5",
    "PAYEE_fg": "#047857",
}


def configure_style(root: tk.Misc) -> None:
    """Configure un thème ttk cohérent et moderne pour toute l'application."""
    style = ttk.Style(root)
    if "clam" in style.theme_names():
        style.theme_use("clam")

    style.configure(".", font=("Segoe UI", 10), background=COLORS["bg"], foreground=COLORS["text"])
    style.configure("TFrame", background=COLORS["bg"])
    style.configure("Card.TFrame", background=COLORS["card"], relief="solid", borderwidth=1)
    style.configure("Header.TFrame", background=COLORS["primary"])

    style.configure("TLabel", background=COLORS["bg"], foreground=COLORS["text"])
    style.configure("Card.TLabel", background=COLORS["card"], foreground=COLORS["text"])
    style.configure("Muted.TLabel", background=COLORS["bg"], foreground=COLORS["muted"], font=("Segoe UI", 9))
    style.configure("Title.TLabel", font=("Segoe UI", 15, "bold"), foreground=COLORS["primary_dark"])
    style.configure("Subtitle.TLabel", font=("Segoe UI", 11, "bold"), foreground=COLORS["text"])
    style.configure("Header.TLabel", background=COLORS["primary"], foreground="#FFFFFF", font=("Segoe UI", 11, "bold"))

    style.configure(
        "Primary.TButton",
        background=COLORS["primary"],
        foreground="#FFFFFF",
        font=("Segoe UI", 10, "bold"),
        padding=(12, 6),
    )
    style.map(
        "Primary.TButton",
        background=[("active", COLORS["primary_dark"]), ("disabled", "#94A3B8")],
    )
    style.configure("TButton", padding=(10, 5))
    style.configure("TNotebook.Tab", padding=(14, 7), font=("Segoe UI", 10, "bold"))
    style.configure("Treeview", rowheight=28, font=("Segoe UI", 9))
    style.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"))


class StatusBadge(tk.Label):
    """Badge coloré affichant un statut de rendez-vous ou de facture."""

    def __init__(self, master: tk.Misc, status: str = "EN_ATTENTE", **kwargs: Any) -> None:
        """Initialise un badge avec les couleurs correspondant au statut."""
        super().__init__(
            master,
            text=status,
            font=("Segoe UI", 9, "bold"),
            padx=8,
            pady=2,
            relief="flat",
            **kwargs,
        )
        self.set_status(status)

    def set_status(self, status: str) -> None:
        """Met à jour le texte et les couleurs du badge."""
        bg = COLORS.get(f"{status}_bg", "#E2E8F0")
        fg = COLORS.get(f"{status}_fg", "#334155")
        self.configure(text=status, bg=bg, fg=fg)


class DatePicker(ttk.Frame):
    """Sélecteur de date simple avec champ YYYY-MM-DD et boutons de navigation."""

    def __init__(
        self,
        master: tk.Misc,
        initial_date: datetime.date | None = None,
        on_change: Callable[[datetime.date], None] | None = None,
    ) -> None:
        """Initialise le sélecteur de date."""
        super().__init__(master)
        self._on_change = on_change
        init = initial_date or datetime.date.today()
        self._last_notified_date: datetime.date = init
        self._var = tk.StringVar(value=init.strftime("%Y-%m-%d"))

        ttk.Button(self, text="◀", width=3, command=lambda: self._shift(-1)).pack(side="left", padx=(0, 3))
        self._entry = ttk.Entry(self, textvariable=self._var, width=12, justify="center")
        self._entry.pack(side="left")
        ttk.Button(self, text="▶", width=3, command=lambda: self._shift(1)).pack(side="left", padx=(3, 4))
        ttk.Button(self, text="Aujourd'hui", command=self.set_today).pack(side="left")

        self._entry.bind("<Return>", lambda _e: self._notify())
        self._entry.bind("<FocusOut>", lambda _e: self._notify_if_valid())

    def _shift(self, days: int) -> None:
        """Décale la date affichée d'un nombre de jours."""
        try:
            current = self.get_date()
        except ValueError:
            current = datetime.date.today()
        self.set_date(current + datetime.timedelta(days=days))

    def set_today(self) -> None:
        """Positionne la date sur aujourd'hui."""
        self.set_date(datetime.date.today())

    def set_date(self, value: datetime.date) -> None:
        """Définit la date et déclenche le callback si configuré."""
        self._var.set(value.strftime("%Y-%m-%d"))
        self._notify()

    def get_date(self) -> datetime.date:
        """Analyse et retourne la date saisie ou lève ValueError en français."""
        texte = self._var.get().strip()
        try:
            return datetime.date.fromisoformat(texte)
        except ValueError as exc:
            raise ValueError(
                f"Date invalide '{texte}'. Format attendu : AAAA-MM-JJ (ex. 2026-12-20)."
            ) from exc

    def _notify_if_valid(self) -> None:
        """Notifie uniquement si la date est valide et a réellement changé."""
        try:
            date_val = self.get_date()
        except ValueError:
            return
        if date_val != self._last_notified_date:
            self._last_notified_date = date_val
            if self._on_change is not None:
                self._on_change(date_val)

    def _notify(self) -> None:
        """Valide et déclenche le callback on_change."""
        try:
            date_val = self.get_date()
        except ValueError:
            return
        self._last_notified_date = date_val
        if self._on_change is not None:
            self._on_change(date_val)


class TimePicker(ttk.Frame):
    """Sélecteur d'heure par listes déroulantes (heures et minutes)."""

    def __init__(
        self,
        master: tk.Misc,
        initial_time: datetime.time = datetime.time(9, 0),
    ) -> None:
        """Initialise les combobox heures et minutes."""
        super().__init__(master)
        self._hour_var = tk.StringVar(value=f"{initial_time.hour:02d}")
        self._min_var = tk.StringVar(value=f"{initial_time.minute:02d}")

        heures = [f"{h:02d}" for h in range(8, 20)]
        minutes = ["00", "15", "30", "45"]

        self._hour_cb = ttk.Combobox(
            self, textvariable=self._hour_var, values=heures, width=4, state="readonly"
        )
        self._hour_cb.pack(side="left")
        ttk.Label(self, text=" h ").pack(side="left")
        self._min_cb = ttk.Combobox(
            self, textvariable=self._min_var, values=minutes, width=4, state="readonly"
        )
        self._min_cb.pack(side="left")

    def get_time(self) -> datetime.time:
        """Retourne l'objet datetime.time sélectionné."""
        return datetime.time(int(self._hour_var.get()), int(self._min_var.get()))

    def set_time(self, value: datetime.time) -> None:
        """Met à jour l'heure affichée."""
        self._hour_var.set(f"{value.hour:02d}")
        self._min_var.set(f"{value.minute:02d}")


class SearchTable(ttk.Frame):
    """Tableau Treeview réutilisable avec barre de recherche et coloration par tag."""

    def __init__(
        self,
        master: tk.Misc,
        columns: list[tuple[str, str, int]],
        searchable: bool = True,
        height: int = 12,
        on_select: Callable[[str | None], None] | None = None,
        on_double_click: Callable[[str], None] | None = None,
    ) -> None:
        """Initialise le tableau avec colonnes (id, libellé, largeur)."""
        super().__init__(master)
        self._columns = columns
        self._all_rows: list[tuple[str, tuple[Any, ...], str]] = []
        self._on_select = on_select
        self._on_double_click = on_double_click

        if searchable:
            search_bar = ttk.Frame(self)
            search_bar.pack(fill="x", pady=(0, 6))
            ttk.Label(search_bar, text="Rechercher :").pack(side="left", padx=(0, 6))
            self._search_var = tk.StringVar()
            self._search_var.trace_add("write", lambda *_: self._apply_filter())
            ttk.Entry(search_bar, textvariable=self._search_var, width=32).pack(
                side="left", fill="x", expand=True
            )
        else:
            self._search_var = tk.StringVar()

        table_container = ttk.Frame(self)
        table_container.pack(fill="both", expand=True)

        col_ids = [c[0] for c in columns]
        self._tree = ttk.Treeview(
            table_container,
            columns=col_ids,
            show="headings",
            selectmode="browse",
            height=height,
        )
        for col_id, heading, width in columns:
            self._tree.heading(col_id, text=heading)
            self._tree.column(col_id, width=width, anchor="w")

        vsb = ttk.Scrollbar(table_container, orient="vertical", command=self._tree.yview)
        hsb = ttk.Scrollbar(table_container, orient="horizontal", command=self._tree.xview)
        self._tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        self._tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        table_container.rowconfigure(0, weight=1)
        table_container.columnconfigure(0, weight=1)

        # Tags de statut
        for statut in ("EN_ATTENTE", "CONFIRME", "ANNULE", "TERMINE", "PAYEE"):
            self._tree.tag_configure(
                statut,
                background=COLORS[f"{statut}_bg"],
                foreground=COLORS[f"{statut}_fg"],
            )
        self._tree.tag_configure("LIBRE", background="#F8FAFC", foreground="#475569")

        self._tree.bind("<<TreeviewSelect>>", self._handle_select)
        self._tree.bind("<Double-1>", self._handle_double_click)

    def set_rows(self, rows: list[tuple[str, tuple[Any, ...], str]]) -> None:
        """Remplace les lignes du tableau : liste de (iid, valeurs, tag)."""
        self._all_rows = list(rows)
        self._apply_filter()

    def _apply_filter(self) -> None:
        """Filtre les lignes en préservant la sélection et la position de défilement."""
        selected_iid = self.get_selected_iid()
        y_pos = self._tree.yview()[0] if self._tree.get_children() else 0.0

        for item in self._tree.get_children():
            self._tree.delete(item)
        terme = self._search_var.get().strip().lower()
        inserted_ids: set[str] = set()
        for iid, values, tag in self._all_rows:
            if terme:
                joined = " ".join(str(v).lower() for v in values)
                if terme not in joined:
                    continue
            tags = (tag,) if tag else ()
            iid_str = str(iid)
            self._tree.insert("", "end", iid=iid_str, values=values, tags=tags)
            inserted_ids.add(iid_str)

        if selected_iid is not None and selected_iid in inserted_ids:
            self._tree.selection_set(selected_iid)
            self._tree.focus(selected_iid)
        self._tree.yview_moveto(y_pos)

    def get_selected_iid(self) -> str | None:
        """Retourne l'identifiant (iid) de la ligne sélectionnée ou None."""
        sel = self._tree.selection()
        return str(sel[0]) if sel else None

    def _handle_select(self, _event: "tk.Event[Any]") -> None:
        """Transmet la sélection courante au callback."""
        if self._on_select is not None:
            self._on_select(self.get_selected_iid())

    def _handle_double_click(self, _event: "tk.Event[Any]") -> None:
        """Transmet l'iid double-cliqué au callback."""
        iid = self.get_selected_iid()
        if iid is not None and self._on_double_click is not None:
            self._on_double_click(iid)


def show_text_popup(master: tk.Misc, title: str, content: str) -> None:
    """Affiche un texte formaté (ordonnance, reçu, compte-rendu) dans une fenêtre modale."""
    win = tk.Toplevel(master)
    win.title(title)
    win.geometry("540x430")
    win.transient(master.winfo_toplevel())
    win.grab_set()

    frame = ttk.Frame(win, padding=14)
    frame.pack(fill="both", expand=True)

    text_widget = tk.Text(
        frame,
        wrap="word",
        font=("Consolas", 10),
        bg="#FFFFFF",
        fg=COLORS["text"],
        padx=10,
        pady=10,
        relief="solid",
        borderwidth=1,
    )
    text_widget.insert("1.0", content)
    text_widget.configure(state="disabled")
    text_widget.pack(fill="both", expand=True, pady=(0, 10))

    ttk.Button(frame, text="Fermer", style="Primary.TButton", command=win.destroy).pack(
        anchor="e"
    )
