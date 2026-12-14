"""Repository SQLite pour la table notifications (modèle fan-out)."""

import sqlite3
from dataclasses import dataclass

from database.db import DatabaseManager, get_db


@dataclass(frozen=True)
class NotificationRecord:
    """Représente une ligne de la table notifications."""

    id: int
    recipient_role: str
    recipient_id: int
    type: str
    message: str
    rdv_id: int | None
    actor_role: str | None
    actor_id: int | None
    created_at: str
    is_read: bool
    read_at: str | None


class NotificationRepository:
    """Accès SQL paramétré à la table notifications."""

    def __init__(self, db: DatabaseManager | None = None) -> None:
        """Initialise le repository avec le gestionnaire SQLite."""
        self._db: DatabaseManager = db if db is not None else get_db()

    def _map_row(self, row: sqlite3.Row) -> NotificationRecord:
        """Transforme une ligne SQLite en NotificationRecord."""
        return NotificationRecord(
            id=int(row["id"]),
            recipient_role=str(row["recipient_role"]),
            recipient_id=int(row["recipient_id"]),
            type=str(row["type"]),
            message=str(row["message"]),
            rdv_id=int(row["rdv_id"]) if row["rdv_id"] is not None else None,
            actor_role=str(row["actor_role"]) if row["actor_role"] else None,
            actor_id=int(row["actor_id"]) if row["actor_id"] is not None else None,
            created_at=str(row["created_at"]),
            is_read=bool(row["is_read"]),
            read_at=str(row["read_at"]) if row["read_at"] else None,
        )

    def get_all_secretaire_ids(self, conn: sqlite3.Connection | None = None) -> list[int]:
        """Retourne les identifiants de toutes les secrétaires enregistrées."""
        if conn is not None:
            cur = self._db._exec_with_retry(
                conn,
                "SELECT id FROM personnes WHERE role = 'Secretaire' ORDER BY id ASC;",
            )
            return [int(r["id"]) for r in cur.fetchall()]
        rows = self._db.fetch_all(
            "SELECT id FROM personnes WHERE role = 'Secretaire' ORDER BY id ASC;"
        )
        return [int(r["id"]) for r in rows]

    def insert_many(
        self,
        conn: sqlite3.Connection,
        rows_data: list[tuple[str, int, str, str, int | None, str | None, int | None]],
    ) -> list[int]:
        """Insère plusieurs notifications sur la connexion/transaction ouverte."""
        inserted_ids: list[int] = []
        for (
            recipient_role,
            recipient_id,
            notif_type,
            message,
            rdv_id,
            actor_role,
            actor_id,
        ) in rows_data:
            cur = self._db._exec_with_retry(
                conn,
                "INSERT INTO notifications ("
                "recipient_role, recipient_id, type, message, rdv_id, actor_role, actor_id"
                ") VALUES (?, ?, ?, ?, ?, ?, ?);",
                (
                    recipient_role,
                    recipient_id,
                    notif_type,
                    message,
                    rdv_id,
                    actor_role,
                    actor_id,
                ),
            )
            inserted_ids.append(int(cur.lastrowid))
        return inserted_ids

    def get_for(
        self,
        role: str,
        user_id: int,
        only_unread: bool = False,
        after_id: int = 0,
        limit: int = 50,
    ) -> list[NotificationRecord]:
        """Retourne les notifications du destinataire identifié par (role, user_id)."""
        role_norm = role.upper()
        if only_unread:
            rows = self._db.fetch_all(
                "SELECT * FROM notifications "
                "WHERE recipient_role = ? AND recipient_id = ? AND is_read = 0 AND id > ? "
                "ORDER BY id DESC LIMIT ?;",
                (role_norm, user_id, after_id, limit),
            )
        else:
            rows = self._db.fetch_all(
                "SELECT * FROM notifications "
                "WHERE recipient_role = ? AND recipient_id = ? AND id > ? "
                "ORDER BY id DESC LIMIT ?;",
                (role_norm, user_id, after_id, limit),
            )
        return [self._map_row(r) for r in rows]

    def count_unread(self, role: str, user_id: int) -> int:
        """Compte les notifications non lues pour (role, user_id)."""
        role_norm = role.upper()
        row = self._db.fetch_one(
            "SELECT COUNT(*) AS cnt FROM notifications "
            "WHERE recipient_role = ? AND recipient_id = ? AND is_read = 0;",
            (role_norm, user_id),
        )
        return int(row["cnt"]) if row is not None else 0

    def mark_read(self, role: str, user_id: int, notification_id: int) -> bool:
        """Marque une notification comme lue uniquement si elle appartient à (role, user_id)."""
        role_norm = role.upper()
        with self._db.transaction(immediate=True) as conn:
            cur = self._db._exec_with_retry(
                conn,
                "UPDATE notifications "
                "SET is_read = 1, read_at = COALESCE(read_at, CURRENT_TIMESTAMP) "
                "WHERE id = ? AND recipient_role = ? AND recipient_id = ?;",
                (notification_id, role_norm, user_id),
            )
            return cur.rowcount > 0

    def mark_all_read(self, role: str, user_id: int) -> int:
        """Marque toutes les notifications d'un destinataire comme lues."""
        role_norm = role.upper()
        with self._db.transaction(immediate=True) as conn:
            cur = self._db._exec_with_retry(
                conn,
                "UPDATE notifications "
                "SET is_read = 1, read_at = COALESCE(read_at, CURRENT_TIMESTAMP) "
                "WHERE recipient_role = ? AND recipient_id = ? AND is_read = 0;",
                (role_norm, user_id),
            )
            return int(cur.rowcount)

    def get_change_token(self) -> str:
        """Calcule un jeton léger détectant toute modification de la base."""
        row = self._db.fetch_one(
            "SELECT "
            "(SELECT COALESCE(MAX(updated_at), '') || ':' || COUNT(*) FROM rendez_vous) || '|' || "
            "(SELECT COALESCE(MAX(updated_at), '') || ':' || COUNT(*) FROM consultations) || '|' || "
            "(SELECT COALESCE(MAX(updated_at), '') || ':' || COUNT(*) FROM factures) || '|' || "
            "(SELECT COUNT(*) FROM enfants) || '|' || "
            "(SELECT COALESCE(MAX(id), 0) || ':' || SUM(is_read) FROM notifications) AS token;"
        )
        return str(row["token"]) if row is not None else ""

    def get_parent_change_token(self, parent_id: int) -> str:
        """Calcule un jeton léger scoped aux données et notifications d'un parent."""
        dv_row = self._db.fetch_one("PRAGMA data_version;")
        dv = str(dv_row[0]) if dv_row is not None else "0"
        row = self._db.fetch_one(
            "SELECT "
            "(SELECT COALESCE(MAX(updated_at), '') || ':' || COUNT(*) FROM rendez_vous WHERE parent_id = ?) || '|' || "
            "(SELECT COUNT(*) FROM enfants WHERE parent_id = ?) || '|' || "
            "(SELECT COALESCE(MAX(f.updated_at), '') || ':' || COUNT(*) FROM factures f "
            "   JOIN consultations c ON c.id = f.consultation_id "
            "   JOIN enfants e ON e.id = c.enfant_id WHERE e.parent_id = ?) || '|' || "
            "(SELECT COALESCE(MAX(id), 0) || ':' || COALESCE(SUM(is_read), 0) FROM notifications "
            "   WHERE recipient_role = 'PARENT' AND recipient_id = ?) AS token;",
            (parent_id, parent_id, parent_id, parent_id),
        )
        body = str(row["token"]) if row is not None else ""
        return f"{dv}|{body}"
