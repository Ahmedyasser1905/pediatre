"""Service de notifications (fan-out transactionnel), détection de changements et sessions."""

import sqlite3
from typing import Any

from database.db import DatabaseManager, get_db
from repositories.notification_repository import (
    NotificationRecord,
    NotificationRepository,
)
from repositories.session_repository import SessionRepository
from services.notification_rules import (
    NOTIFICATION_RULES,
    format_notification_message,
)


class NotificationService:
    """Gère les notifications ciblées par (role, id), le polling et les sessions."""

    def __init__(
        self,
        notif_repo: NotificationRepository | None = None,
        session_repo: SessionRepository | None = None,
        db: DatabaseManager | None = None,
    ) -> None:
        """Initialise le service avec les repositories notifications et sessions."""
        manager = db if db is not None else get_db()
        self._notif_repo = (
            notif_repo if notif_repo is not None else NotificationRepository(manager)
        )
        self._session_repo = (
            session_repo if session_repo is not None else SessionRepository(manager)
        )

    def notify(
        self,
        conn: sqlite3.Connection,
        notif_type: str,
        rdv: Any,
        actor_role: str,
        actor_id: int | None,
        extra_info: dict[str, Any] | None = None,
    ) -> list[int]:
        """Crée les notifications atomiquement sur la transaction ouverte selon les règles."""
        actor_role_norm = actor_role.upper()
        targets = NOTIFICATION_RULES.get((notif_type, actor_role_norm), ())
        if not targets:
            return []

        recipients: list[tuple[str, int]] = []
        for target in targets:
            if target == "ALL_SECRETAIRES":
                for sec_id in self._notif_repo.get_all_secretaire_ids(conn):
                    recipients.append(("SECRETAIRE", sec_id))
            elif target == "RDV_PARENT":
                if rdv.parent is not None and rdv.parent.id is not None:
                    recipients.append(("PARENT", int(rdv.parent.id)))
            elif target == "RDV_PEDIATRE":
                if rdv.pediatre is not None and rdv.pediatre.id is not None:
                    recipients.append(("PEDIATRE", int(rdv.pediatre.id)))

        # Déduplication et interdiction stricte de s'auto-notifier
        seen: set[tuple[str, int]] = set()
        rows_to_insert: list[
            tuple[str, int, str, str, int | None, str | None, int | None]
        ] = []
        for rec_role, rec_id in recipients:
            if (rec_role, rec_id) == (actor_role_norm, actor_id):
                continue
            if (rec_role, rec_id) in seen:
                continue
            seen.add((rec_role, rec_id))
            msg = format_notification_message(
                notif_type=notif_type,
                recipient_role=rec_role,
                actor_role=actor_role_norm,
                rdv=rdv,
                extra_info=extra_info,
            )
            rows_to_insert.append(
                (
                    rec_role,
                    rec_id,
                    notif_type,
                    msg,
                    rdv.id,
                    actor_role_norm,
                    actor_id,
                )
            )

        if not rows_to_insert:
            return []
        return self._notif_repo.insert_many(conn, rows_to_insert)

    def get_for(
        self,
        role: str,
        user_id: int,
        only_unread: bool = False,
        after_id: int = 0,
        limit: int = 50,
    ) -> list[NotificationRecord]:
        """Retourne les notifications pour la paire (role, user_id)."""
        return self._notif_repo.get_for(
            role=role,
            user_id=user_id,
            only_unread=only_unread,
            after_id=after_id,
            limit=limit,
        )

    def count_unread(self, role: str, user_id: int) -> int:
        """Retourne le nombre de notifications non lues pour (role, user_id)."""
        return self._notif_repo.count_unread(role=role, user_id=user_id)

    def mark_read(self, role: str, user_id: int, notification_id: int) -> bool:
        """Marque une notification comme lue si elle appartient à (role, user_id)."""
        return self._notif_repo.mark_read(
            role=role,
            user_id=user_id,
            notification_id=notification_id,
        )

    def mark_all_read(self, role: str, user_id: int) -> int:
        """Marque toutes les notifications de (role, user_id) comme lues."""
        return self._notif_repo.mark_all_read(role=role, user_id=user_id)

    def get_change_token(self) -> str:
        """Retourne un jeton léger représentant l'état courant des données."""
        return self._notif_repo.get_change_token()

    def get_parent_change_token(self, parent_id: int) -> str:
        """Retourne un jeton léger scoped aux données du parent connecté."""
        return self._notif_repo.get_parent_change_token(parent_id)

    def send_heartbeat(self, session_id: str, user_id: int, role: str) -> None:
        """Met à jour la présence de l'utilisateur connecté dans la table sessions."""
        self._session_repo.upsert_heartbeat(
            session_id=session_id, user_id=user_id, role=role
        )

    def end_session(self, session_id: str) -> None:
        """Supprime la session à la déconnexion ou fermeture."""
        self._session_repo.remove_session(session_id)

    def get_connected_counts(self, max_age_seconds: int = 30) -> dict[str, int]:
        """Retourne le nombre de sessions actives par rôle."""
        return self._session_repo.count_active_by_role(max_age_seconds=max_age_seconds)

    def get_connected_summary(self, max_age_seconds: int = 30) -> str:
        """Formate la bannière des utilisateurs connectés pour le tableau de bord."""
        counts = self.get_connected_counts(max_age_seconds=max_age_seconds)
        p = counts.get("Parent", 0)
        ped = counts.get("Pediatre", 0)
        sec = counts.get("Secretaire", 0)
        return (
            f"Connectés : {p} parent{'s' if p > 1 else ''}, "
            f"{ped} pédiatre{'s' if ped > 1 else ''}, "
            f"{sec} secrétaire{'s' if sec > 1 else ''}"
        )
