"""Lance le serveur web Parent + 2 fenêtres Tkinter (Secrétaire, Pédiatre)."""

import argparse
import subprocess
import sys
from pathlib import Path

from database.db import configure_db
from main import create_services
from seed import seed_demo_data


def main() -> None:
    """Initialise la base SQLite puis démarre le serveur web et les postes desktop."""
    parser = argparse.ArgumentParser(
        description="Démo complète : serveur web Parent + fenêtres Secrétaire & Pédiatre."
    )
    parser.add_argument("--db", help="Chemin vers le fichier SQLite partagé")
    args = parser.parse_args()

    db = configure_db(args.db)
    seed_demo_data(db=db, force=False)
    auth_service, *_ = create_services(db)

    secretaires = auth_service.get_secretaires()
    pediatres = auth_service.get_pediatres()
    db.close_all()

    base_dir = Path(__file__).resolve().parent
    db_arg = str(db.db_path)

    web_proc = subprocess.Popen(
        [sys.executable, str(base_dir / "run_web.py"), "--db", db_arg],
        cwd=str(base_dir),
    )

    desktop_procs: list[subprocess.Popen[bytes]] = []
    targets: list[tuple[str, int | None]] = [
        ("Secretaire", secretaires[0].id if secretaires else None),
        ("Pediatre", pediatres[0].id if pediatres else None),
    ]
    for role, uid in targets:
        cmd = [sys.executable, str(base_dir / "main.py"), "--db", db_arg, "--role", role]
        if uid is not None:
            cmd.extend(["--user-id", str(uid)])
        desktop_procs.append(subprocess.Popen(cmd, cwd=str(base_dir)))

    print(f"Base partagée : {db_arg}")
    print("Portail web Parent : http://localhost:5000 (parent1@demo.dz / Demo12345!)")
    print("Fermez les fenêtres desktop pour arrêter la démonstration.")

    try:
        for proc in desktop_procs:
            proc.wait()
    finally:
        if web_proc.poll() is None:
            web_proc.terminate()
            web_proc.wait(timeout=5)


if __name__ == "__main__":
    main()
