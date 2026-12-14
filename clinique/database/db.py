"""Gestionnaire de connexions SQLite thread-safe avec WAL et transactions."""

import os
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Sequence

from exceptions import BaseDeDonneesVerrouilleeError

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "clinique.db"


def resolve_db_path(cli_db: str | Path | None = None) -> Path:
    """Résout le chemin du fichier SQLite via CLI, CLINIQUE_DB ou défaut."""
    if cli_db is not None and str(cli_db).strip():
        return Path(cli_db).expanduser().resolve()
    env_val = os.environ.get("CLINIQUE_DB", "").strip()
    if env_val:
        return Path(env_val).expanduser().resolve()
    return DEFAULT_DB_PATH


class DatabaseManager:
    """Gère une connexion SQLite par thread avec WAL, clés étrangères et retries."""

    _RETRY_DELAYS: tuple[float, ...] = (0.05, 0.15, 0.30)

    def __init__(self, db_path: str | Path | None = None) -> None:
        """Initialise le gestionnaire sur le chemin de base SQLite cible."""
        self._db_path: Path = resolve_db_path(db_path)
        self._local = threading.local()
        self._conn_lock = threading.Lock()
        self._all_connections: list[sqlite3.Connection] = []

    @property
    def db_path(self) -> Path:
        """Retourne le chemin du fichier SQLite utilisé."""
        return self._db_path

    def get_connection(self) -> sqlite3.Connection:
        """Retourne la connexion SQLite dédiée au thread courant."""
        conn: sqlite3.Connection | None = getattr(self._local, "conn", None)
        if conn is not None:
            return conn

        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(
            str(self._db_path),
            timeout=5.0,
            isolation_level=None,
            check_same_thread=True,
        )
        conn.row_factory = sqlite3.Row
        self._configure_pragmas(conn)

        self._local.conn = conn
        self._local.tx_depth = 0
        with self._conn_lock:
            self._all_connections.append(conn)
        return conn

    def _configure_pragmas(self, conn: sqlite3.Connection) -> None:
        """Applique WAL, foreign_keys=ON et busy_timeout=5000 avec retry si occupé."""
        for attempt in range(len(self._RETRY_DELAYS) + 1):
            try:
                conn.execute("PRAGMA journal_mode=WAL;")
                conn.execute("PRAGMA foreign_keys=ON;")
                conn.execute("PRAGMA busy_timeout=5000;")
                return
            except sqlite3.OperationalError as exc:
                if "locked" in str(exc).lower() or "busy" in str(exc).lower():
                    if attempt < len(self._RETRY_DELAYS):
                        time.sleep(self._RETRY_DELAYS[attempt])
                        continue
                    raise BaseDeDonneesVerrouilleeError(
                        "La base de données est temporairement verrouillée par un autre utilisateur. "
                        "Veuillez réessayer."
                    ) from exc
                raise

    def _exec_with_retry(
        self,
        conn: sqlite3.Connection,
        sql: str,
        params: Sequence[Any] = (),
    ) -> sqlite3.Cursor:
        """Exécute une requête SQL en réessayant jusqu'à 3 fois si la base est verrouillée."""
        for attempt in range(len(self._RETRY_DELAYS) + 1):
            try:
                return conn.execute(sql, params)
            except sqlite3.OperationalError as exc:
                msg = str(exc).lower()
                if "locked" in msg or "busy" in msg:
                    if attempt < len(self._RETRY_DELAYS):
                        time.sleep(self._RETRY_DELAYS[attempt])
                        continue
                    raise BaseDeDonneesVerrouilleeError(
                        "La base de données est temporairement verrouillée par un autre utilisateur. "
                        "Veuillez réessayer."
                    ) from exc
                raise
        raise BaseDeDonneesVerrouilleeError(
            "La base de données est temporairement verrouillée par un autre utilisateur."
        )

    @contextmanager
    def transaction(self, immediate: bool = False) -> Iterator[sqlite3.Connection]:
        """Context manager gérant BEGIN / BEGIN IMMEDIATE, COMMIT et ROLLBACK."""
        conn = self.get_connection()
        depth: int = getattr(self._local, "tx_depth", 0)
        if depth == 0:
            begin_stmt = "BEGIN IMMEDIATE;" if immediate else "BEGIN;"
            self._exec_with_retry(conn, begin_stmt)

        self._local.tx_depth = depth + 1
        try:
            yield conn
        except Exception:
            if depth == 0:
                try:
                    conn.execute("ROLLBACK;")
                except sqlite3.Error:
                    pass
            raise
        else:
            if depth == 0:
                self._exec_with_retry(conn, "COMMIT;")
        finally:
            self._local.tx_depth = depth

    def execute(
        self,
        sql: str,
        params: Sequence[Any] = (),
    ) -> sqlite3.Cursor:
        """Exécute une requête paramétrée avec gestion du retry sur verrou."""
        conn = self.get_connection()
        return self._exec_with_retry(conn, sql, params)

    def fetch_one(
        self,
        sql: str,
        params: Sequence[Any] = (),
    ) -> sqlite3.Row | None:
        """Exécute un SELECT paramétré et retourne une ligne ou None."""
        cur = self.execute(sql, params)
        return cur.fetchone()

    def fetch_all(
        self,
        sql: str,
        params: Sequence[Any] = (),
    ) -> list[sqlite3.Row]:
        """Exécute un SELECT paramétré et retourne toutes les lignes."""
        cur = self.execute(sql, params)
        return list(cur.fetchall())

    def next_sequence(self, name: str) -> int:
        """Incrémente atomiquement une séquence nommée dans la base et retourne la valeur."""
        with self.transaction(immediate=True) as conn:
            cur = self._exec_with_retry(
                conn,
                "INSERT INTO sequences(name, val) VALUES (?, 1) "
                "ON CONFLICT(name) DO UPDATE SET val = val + 1 RETURNING val;",
                (name,),
            )
            row = cur.fetchone()
            assert row is not None
            return int(row["val"])

    def close_thread_connection(self) -> None:
        """Ferme la connexion SQLite associée au thread courant."""
        conn: sqlite3.Connection | None = getattr(self._local, "conn", None)
        if conn is not None:
            try:
                conn.close()
            except sqlite3.Error:
                pass
            self._local.conn = None
            self._local.tx_depth = 0
            with self._conn_lock:
                if conn in self._all_connections:
                    self._all_connections.remove(conn)

    def close_all(self) -> None:
        """Ferme toutes les connexions ouvertes (utile à l'arrêt et en fin de test)."""
        with self._conn_lock:
            conns = list(self._all_connections)
            self._all_connections.clear()
        for conn in conns:
            try:
                conn.close()
            except sqlite3.Error:
                pass
        self._local.conn = None
        self._local.tx_depth = 0


_default_db: DatabaseManager | None = None
_default_db_lock = threading.Lock()


def configure_db(db_path: str | Path | None = None) -> DatabaseManager:
    """Configure et retourne l'instance par défaut de DatabaseManager."""
    global _default_db
    with _default_db_lock:
        if _default_db is not None:
            _default_db.close_all()
        _default_db = DatabaseManager(db_path)
        return _default_db


def get_db() -> DatabaseManager:
    """Retourne l'instance par défaut de DatabaseManager (l'initialise si besoin)."""
    global _default_db
    with _default_db_lock:
        if _default_db is None:
            _default_db = DatabaseManager()
        return _default_db
