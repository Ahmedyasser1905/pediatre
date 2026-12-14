"""Outil de diagnostic affichant les 20 dernières notifications SQLite."""

import argparse
import sys
from pathlib import Path

# Permet l'exécution directe : python tools/debug_notifications.py
_ROOT_DIR = Path(__file__).resolve().parent.parent
if str(_ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(_ROOT_DIR))

from database.db import configure_db
from database.migrations import apply_migrations


def main() -> None:
    """Affiche les dernières lignes de la table notifications."""
    parser = argparse.ArgumentParser(
        description="Affiche les dernières lignes de la table notifications."
    )
    parser.add_argument("--db", help="Chemin vers le fichier SQLite (.db)")
    parser.add_argument("--limit", type=int, default=20, help="Nombre de lignes à afficher")
    args = parser.parse_args()

    db = configure_db(args.db)
    apply_migrations(db)
    rows = db.fetch_all(
        "SELECT id, recipient_role, recipient_id, type, message, is_read, rdv_id, "
        "actor_role, actor_id, created_at "
        "FROM notifications ORDER BY id DESC LIMIT ?;",
        (args.limit,),
    )
    if not rows:
        print("(aucune notification dans la table notifications)")
    else:
        for r in rows:
            print(
                f"#{r['id']} | {r['recipient_role']}:{r['recipient_id']} | "
                f"{r['type']} | read={r['is_read']} | rdv={r['rdv_id']} | "
                f"actor={r['actor_role']}:{r['actor_id']} | {r['message']}"
            )
    db.close_all()


if __name__ == "__main__":
    main()
