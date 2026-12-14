"""Repository SQLite pour le suivi des sessions actives (heartbeat)."""

import datetime

from database.db import DatabaseManager, get_db


class SessionRepository:
    """Gère les présences utilisateur dans la table sessions."""

    def __init__(self, db: DatabaseManager | None = None) -> None:
        """Initialise le repository avec le gestionnaire SQLite."""
        self._db: DatabaseManager = db if db is not None else get_db()

    def upsert_heartbeat(self, session_id: str, user_id: int, role: str) -> None:
        """Enregistre ou rafraîchit l'horodatage last_seen d'une session active."""
        now_iso = datetime.datetime.now().isoformat()
        with self._db.transaction(immediate=True) as conn:
            self._db._exec_with_retry(
                conn,
                "INSERT INTO sessions (session_id, user_id, role, last_seen) "
                "VALUES (?, ?, ?, ?) "
                "ON CONFLICT(session_id) DO UPDATE SET "
                "user_id = excluded.user_id, role = excluded.role, last_seen = excluded.last_seen;",
                (session_id, user_id, role, now_iso),
            )

    def remove_session(self, session_id: str) -> None:
        """Supprime une session lors de la déconnexion ou fermeture de fenêtre."""
        with self._db.transaction(immediate=True) as conn:
            self._db._exec_with_retry(
                conn,
                "DELETE FROM sessions WHERE session_id = ?;",
                (session_id,),
            )

    def count_active_by_role(self, max_age_seconds: int = 30) -> dict[str, int]:
        """Compte les sessions actives récentes par rôle."""
        seuil = (
            datetime.datetime.now() - datetime.timedelta(seconds=max_age_seconds)
        ).isoformat()
        rows = self._db.fetch_all(
            "SELECT role, COUNT(*) AS cnt FROM sessions "
            "WHERE last_seen >= ? GROUP BY role;",
            (seuil,),
        )
        counts = {"Parent": 0, "Secretaire": 0, "Pediatre": 0}
        for r in rows:
            counts[str(r["role"])] = int(r["cnt"])
        return counts
