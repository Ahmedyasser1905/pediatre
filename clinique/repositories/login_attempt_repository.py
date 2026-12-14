"""Repository SQLite pour le suivi des tentatives de connexion (rate limiting)."""

import datetime

from database.db import DatabaseManager, get_db


class LoginAttemptRepository:
    """Gère le verrouillage temporaire après échecs de connexion répétés."""

    MAX_FAILURES = 5
    LOCK_MINUTES = 5

    def __init__(self, db: DatabaseManager | None = None) -> None:
        """Initialise le repository avec le gestionnaire SQLite."""
        self._db: DatabaseManager = db if db is not None else get_db()

    def is_locked(self, email: str, ip_address: str) -> datetime.datetime | None:
        """Retourne l'horodatage de fin de blocage s'il est encore actif, sinon None."""
        key = f"{email.strip().lower()}|{ip_address.strip()}"
        row = self._db.fetch_one(
            "SELECT locked_until FROM login_attempts WHERE key = ?;",
            (key,),
        )
        if row is None or not row["locked_until"]:
            return None
        locked_until = datetime.datetime.fromisoformat(str(row["locked_until"]))
        if locked_until > datetime.datetime.now():
            return locked_until
        return None

    def record_failure(self, email: str, ip_address: str) -> int:
        """Incrémente le compteur d'échecs et verrouille 5 min au 5e échec."""
        key = f"{email.strip().lower()}|{ip_address.strip()}"
        now = datetime.datetime.now()
        now_iso = now.isoformat()
        with self._db.transaction(immediate=True) as conn:
            row = self._db.fetch_one(
                "SELECT failures, locked_until FROM login_attempts WHERE key = ?;",
                (key,),
            )
            failures = 0
            if row is not None:
                if row["locked_until"]:
                    prev_lock = datetime.datetime.fromisoformat(str(row["locked_until"]))
                    if prev_lock > now:
                        return int(row["failures"])
                    # Le verrou précédent a expiré -> repartir à zéro
                    failures = 0
                else:
                    failures = int(row["failures"])

            failures += 1
            locked_until = (
                (now + datetime.timedelta(minutes=self.LOCK_MINUTES)).isoformat()
                if failures >= self.MAX_FAILURES
                else None
            )
            self._db._exec_with_retry(
                conn,
                "INSERT INTO login_attempts (key, failures, locked_until, updated_at) "
                "VALUES (?, ?, ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET "
                "failures = excluded.failures, locked_until = excluded.locked_until, "
                "updated_at = excluded.updated_at;",
                (key, failures, locked_until, now_iso),
            )
            return failures

    def clear(self, email: str, ip_address: str) -> None:
        """Réinitialise les tentatives après une connexion réussie."""
        key = f"{email.strip().lower()}|{ip_address.strip()}"
        with self._db.transaction(immediate=True) as conn:
            self._db._exec_with_retry(
                conn,
                "DELETE FROM login_attempts WHERE key = ?;",
                (key,),
            )
