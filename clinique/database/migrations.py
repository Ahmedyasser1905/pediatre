"""Initialisation et migrations idempotentes du schéma SQLite."""

from pathlib import Path

from database.db import DatabaseManager, get_db

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def apply_migrations(db: DatabaseManager | None = None) -> None:
    """Exécute schema.sql et migre proprement les anciennes tables sans perte de données."""
    manager = db if db is not None else get_db()
    sql_script = SCHEMA_PATH.read_text(encoding="utf-8")
    conn = manager.get_connection()
    conn.executescript(sql_script)

    cols = {
        str(row["name"])
        for row in manager.fetch_all("PRAGMA table_info(personnes);")
    }
    with manager.transaction(immediate=True) as tx_conn:
        if "email" not in cols:
            tx_conn.execute("ALTER TABLE personnes ADD COLUMN email TEXT;")
        if "password_hash" not in cols:
            tx_conn.execute("ALTER TABLE personnes ADD COLUMN password_hash TEXT;")
        if "must_change_password" not in cols:
            tx_conn.execute(
                "ALTER TABLE personnes ADD COLUMN must_change_password INTEGER NOT NULL DEFAULT 0;"
            )
        tx_conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_personnes_email "
            "ON personnes(email) WHERE email IS NOT NULL;"
        )

        # Suppression propre de l'ancien mécanisme events / event_reads
        tx_conn.execute("DROP TABLE IF EXISTS event_reads;")
        tx_conn.execute("DROP TABLE IF EXISTS events;")

    manager._configure_pragmas(conn)


def is_database_empty(db: DatabaseManager | None = None) -> bool:
    """Indique si la base ne contient encore aucune personne."""
    manager = db if db is not None else get_db()
    row = manager.fetch_one("SELECT COUNT(*) AS cnt FROM personnes;")
    return row is None or int(row["cnt"]) == 0


def clear_all_data(db: DatabaseManager | None = None) -> None:
    """Vide toutes les tables et réinitialise les compteurs AUTOINCREMENT."""
    manager = db if db is not None else get_db()
    tables = (
        "login_attempts",
        "notifications",
        "sessions",
        "paiements",
        "factures",
        "ordonnances",
        "consultations",
        "rendez_vous",
        "dossiers_medicaux",
        "enfants",
        "personnes",
        "sequences",
    )
    with manager.transaction(immediate=True) as conn:
        for tbl in tables:
            conn.execute(f"DELETE FROM {tbl};")
        conn.execute("DELETE FROM sqlite_sequence;")
