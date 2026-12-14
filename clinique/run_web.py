"""Point d'entrée du serveur web Flask pour le portail Parent."""

import argparse
import os

from database.db import configure_db
from web import create_app


def main() -> None:
    """Lance le serveur Flask connecté à la base SQLite partagée."""
    parser = argparse.ArgumentParser(description="Portail Web Parent — Clinique Pédiatrique")
    parser.add_argument("--db", help="Chemin du fichier SQLite partagé (sinon CLINIQUE_DB)")
    parser.add_argument("--host", default=os.environ.get("HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "5000")))
    args = parser.parse_args()

    db = configure_db(args.db)
    app = create_app(db=db)
    print(f"Portail web Parent démarré sur http://{args.host}:{args.port} (DB: {db.db_path})")
    try:
        app.run(host=args.host, port=args.port, threaded=True, use_reloader=False)
    finally:
        db.close_all()


if __name__ == "__main__":
    main()
