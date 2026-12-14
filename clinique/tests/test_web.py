"""Tests unitaires et de concurrence pour le portail web Flask Parent."""

import datetime
import re
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path

from database.db import configure_db
from database.migrations import apply_migrations
from web import create_app


def _extract_csrf(html: str) -> str:
    """Extrait le jeton CSRF depuis la balise meta ou input du HTML."""
    m = re.search(r'<meta name="csrf-token" content="([^"]+)"', html)
    if m:
        return m.group(1)
    m2 = re.search(r'name="csrf_token" value="([^"]+)"', html)
    assert m2 is not None, "Jeton CSRF introuvable dans la réponse HTML."
    return m2.group(1)


class TestWebPortal(unittest.TestCase):
    """Vérifie auth, CSRF, isolation par parent, API RDV, concurrence et sécurité."""

    def setUp(self) -> None:
        """Crée une base SQLite temporaire isolée et l'app Flask de test."""
        self._tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp_dir.name) / "test_web.db"
        self.db = configure_db(self.db_path)
        self.app = create_app(
            db=self.db,
            test_config={"TESTING": True},
        )
        self.services = self.app.extensions["clinique_services"]
        self.date_libre = datetime.date.today() + datetime.timedelta(days=15)

    def tearDown(self) -> None:
        """Ferme toutes les connexions SQLite et nettoie le répertoire temporaire."""
        self.db.close_all()
        self._tmp_dir.cleanup()

    def _login_client(self, email: str, password: str = "Demo12345!"):
        """Retourne un test_client authentifié et son jeton CSRF courant."""
        client = self.app.test_client()
        resp = client.get("/login")
        csrf = _extract_csrf(resp.get_data(as_text=True))
        post_resp = client.post(
            "/login",
            data={"email": email, "password": password, "csrf_token": csrf},
            follow_redirects=True,
        )
        self.assertEqual(post_resp.status_code, 200)
        new_csrf = _extract_csrf(post_resp.get_data(as_text=True))
        return client, new_csrf

    def test_security_headers_and_csrf_missing(self) -> None:
        """Vérifie les en-têtes HTTP de sécurité et le rejet CSRF (403)."""
        client = self.app.test_client()
        resp = client.get("/login")
        self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(resp.headers.get("X-Frame-Options"), "DENY")
        self.assertEqual(resp.headers.get("Content-Security-Policy"), "default-src 'self'")

        # POST /login sans jeton CSRF -> 403
        bad = client.post("/login", data={"email": "parent1@demo.dz", "password": "Demo12345!"})
        self.assertEqual(bad.status_code, 403)

        # POST /api/rdv sans jeton CSRF -> 403 JSON
        auth_client, _csrf = self._login_client("parent1@demo.dz")
        bad_api = auth_client.post(
            "/api/rdv",
            json={"enfant_id": 1, "pediatre_id": 3, "date": self.date_libre.isoformat(), "heure": "09:00", "motif": "Test"},
        )
        self.assertEqual(bad_api.status_code, 403)
        self.assertEqual(bad_api.get_json()["error"], "csrf_invalide")

    def test_register_login_logout_wrong_password_and_rate_limit(self) -> None:
        """Vérifie inscription, connexion, déconnexion et blocage après 5 échecs."""
        client = self.app.test_client()
        csrf = _extract_csrf(client.get("/register").get_data(as_text=True))
        reg = client.post(
            "/register",
            data={
                "csrf_token": csrf,
                "prenom": "Nadia",
                "nom": "Roux",
                "telephone": "0699887766",
                "adresse": "5 rue Voltaire",
                "email": "nadia@demo.dz",
                "password": "Password123!",
                "password_confirm": "Password123!",
            },
            follow_redirects=True,
        )
        self.assertEqual(reg.status_code, 200)
        self.assertIn("Nadia Roux", reg.get_data(as_text=True))

        # Logout
        csrf_logged = _extract_csrf(reg.get_data(as_text=True))
        out = client.post("/logout", data={"csrf_token": csrf_logged}, follow_redirects=True)
        self.assertEqual(out.status_code, 200)
        self.assertIn("Portail Parent", out.get_data(as_text=True))

        # 5 mauvais mots de passe -> blocage 5 minutes
        csrf_login = _extract_csrf(out.get_data(as_text=True))
        for _ in range(5):
            fail = client.post(
                "/login",
                data={
                    "csrf_token": csrf_login,
                    "email": "nadia@demo.dz",
                    "password": "MauvaisPassword",
                },
            )
            self.assertEqual(fail.status_code, 401)

        # Même avec le bon mot de passe, bloqué pendant 5 minutes
        locked = client.post(
            "/login",
            data={
                "csrf_token": csrf_login,
                "email": "nadia@demo.dz",
                "password": "Password123!",
            },
        )
        self.assertEqual(locked.status_code, 401)
        self.assertIn("bloqué", locked.get_data(as_text=True))

    def test_ownership_isolation_between_parents(self) -> None:
        """Parent A ne peut ni lire ni modifier l'enfant, le dossier, le RDV ou la facture de Parent B."""
        parents = {p.email: p for p in self.services["auth"].get_parents()}
        parent1 = parents["parent1@demo.dz"]
        parent2 = parents["parent2@demo.dz"]
        enfant1 = self.services["enfant"].get_enfants_parent(parent1.id)[0]
        enfant2 = self.services["enfant"].get_enfants_parent(parent2.id)[0]
        rdv2 = self.services["rdv"].get_rdv_parent(parent2.id)[0]
        factures1 = self.services["facturation"].get_factures_parent(parent1.id)
        self.assertTrue(len(factures1) >= 1)
        facture1 = factures1[0]
        cons1 = self.services["consultation"].get_consultations_enfant(enfant1.id)[0]

        client_a, csrf_a = self._login_client(parent1.email)  # type: ignore[arg-type]
        client_b, csrf_b = self._login_client(parent2.email)  # type: ignore[arg-type]

        # Parent A ne peut pas voir le dossier médical de l'enfant de Parent B
        self.assertEqual(client_a.get(f"/enfants/{enfant2.id}/dossier").status_code, 403)

        # Parent A ne peut pas annuler ou reprogrammer le RDV de Parent B
        r_cancel = client_a.post(
            f"/api/rdv/{rdv2.id}/annuler",
            json={"version": rdv2.version},
            headers={"X-CSRF-Token": csrf_a},
        )
        self.assertEqual(r_cancel.status_code, 403)

        # Parent A ne peut pas réserver pour l'enfant de Parent B
        ped = self.services["auth"].get_pediatres()[0]
        r_book = client_a.post(
            "/api/rdv",
            json={
                "enfant_id": enfant2.id,
                "pediatre_id": ped.id,
                "date": self.date_libre.isoformat(),
                "heure": "09:00",
                "motif": "Tentative",
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        self.assertEqual(r_book.status_code, 403)

        # Parent B ne peut pas lire la facture, le compte-rendu ou l'ordonnance de Parent A
        self.assertEqual(client_b.get(f"/factures/{facture1.id}/recu").status_code, 403)
        self.assertEqual(client_b.get(f"/consultations/{cons1.id}/compte-rendu").status_code, 403)
        self.assertEqual(client_b.get(f"/consultations/{cons1.id}/ordonnance").status_code, 403)
        self.assertEqual(
            client_b.post(
                f"/enfants/{enfant1.id}/modifier",
                data={
                    "csrf_token": csrf_b,
                    "nom": "Hack",
                    "prenom": "Hack",
                    "date_naissance": "2022-01-01",
                    "sexe": "M",
                    "allergies": "",
                },
            ).status_code,
            403,
        )

    def test_api_booking_conflicts_cancel_reprogram_and_secretaire_sync(self) -> None:
        """Vérifie réservation API, conflit 409, synchro secrétaire, annulation et reprogrammation."""
        parent1, parent2 = self.services["auth"].get_parents()[:2]
        enfant1 = self.services["enfant"].get_enfants_parent(parent1.id)[0]
        enfant2 = self.services["enfant"].get_enfants_parent(parent2.id)[0]
        ped = self.services["auth"].get_pediatres()[0]

        client1, csrf1 = self._login_client(parent1.email)  # type: ignore[arg-type]
        client2, csrf2 = self._login_client(parent2.email)  # type: ignore[arg-type]

        # Date passée rejetée -> 400
        past = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
        resp_past = client1.post(
            "/api/rdv",
            json={
                "enfant_id": enfant1.id,
                "pediatre_id": ped.id,
                "date": past,
                "heure": "10:00",
                "motif": "Passé",
            },
            headers={"X-CSRF-Token": csrf1},
        )
        self.assertEqual(resp_past.status_code, 400)

        # Parent 1 réserve 09:30 -> 201
        resp1 = client1.post(
            "/api/rdv",
            json={
                "enfant_id": enfant1.id,
                "pediatre_id": ped.id,
                "date": self.date_libre.isoformat(),
                "heure": "09:30",
                "motif": "Visite annuelle",
            },
            headers={"X-CSRF-Token": csrf1},
        )
        self.assertEqual(resp1.status_code, 201)
        rdv1 = resp1.get_json()["rdv"]

        # Parent 2 tente 09:30 -> 409
        resp2 = client2.post(
            "/api/rdv",
            json={
                "enfant_id": enfant2.id,
                "pediatre_id": ped.id,
                "date": self.date_libre.isoformat(),
                "heure": "09:30",
                "motif": "Conflit",
            },
            headers={"X-CSRF-Token": csrf2},
        )
        self.assertEqual(resp2.status_code, 409)

        # Réservation faite côté Secrétaire (service) bloque le créneau sur le web
        rdv_sec = self.services["rdv"].prendre_rdv(
            parent=parent2,
            enfant=enfant2,
            pediatre=ped,
            date=self.date_libre,
            heure=datetime.time(11, 0),
            motif="Réservé par secrétaire",
        )
        slots_resp = client1.get(
            f"/api/creneaux?pediatre_id={ped.id}&date={self.date_libre.isoformat()}"
        )
        slots = slots_resp.get_json()["creneaux"]
        self.assertNotIn("11:00", slots)
        self.assertNotIn("09:30", slots)

        # Reprogrammer rdv1 sur 11:00 -> 409 (conflit), puis 14:00 -> 200
        reprog_bad = client1.post(
            f"/api/rdv/{rdv1['id']}/reprogrammer",
            json={"date": self.date_libre.isoformat(), "heure": "11:00", "version": rdv1["version"]},
            headers={"X-CSRF-Token": csrf1},
        )
        self.assertEqual(reprog_bad.status_code, 409)

        reprog_ok = client1.post(
            f"/api/rdv/{rdv1['id']}/reprogrammer",
            json={"date": self.date_libre.isoformat(), "heure": "14:00", "version": rdv1["version"]},
            headers={"X-CSRF-Token": csrf1},
        )
        self.assertEqual(reprog_ok.status_code, 200)
        rdv1_updated = reprog_ok.get_json()["rdv"]

        # Annuler rdv1 -> libère 14:00 ; secrétaire confirme rdv_sec -> notification parent 2
        cancel_ok = client1.post(
            f"/api/rdv/{rdv1['id']}/annuler",
            json={"version": rdv1_updated["version"]},
            headers={"X-CSRF-Token": csrf1},
        )
        self.assertEqual(cancel_ok.status_code, 200)
        slots_after = client1.get(
            f"/api/creneaux?pediatre_id={ped.id}&date={self.date_libre.isoformat()}"
        ).get_json()["creneaux"]
        self.assertIn("14:00", slots_after)

        # Notification créée quand secrétaire confirme rdv_sec -> visible et marquable lu par parent 2
        sec = self.services["auth"].get_secretaires()[0]
        self.services["rdv"].confirmer_rdv(
            rdv_sec.id,  # type: ignore[arg-type]
            acteur_role="SECRETAIRE",
            acteur_id=sec.id,
        )
        notifs_resp = client2.get("/api/notifications")
        notifs_data = notifs_resp.get_json()
        self.assertGreaterEqual(notifs_data["unread_count"], 1)
        notif_id = notifs_data["items"][0]["id"]
        lu_resp = client2.post(
            f"/api/notifications/{notif_id}/lu",
            headers={"X-CSRF-Token": csrf2},
        )
        self.assertEqual(lu_resp.status_code, 200)

    def test_20_requetes_web_concurrentes_un_seul_201_reste_409(self) -> None:
        """20 requêtes web concurrentes (threads) sur le même créneau -> 1 seul 201, 19 409."""
        parent1, parent2 = self.services["auth"].get_parents()[:2]
        enfant1 = self.services["enfant"].get_enfants_parent(parent1.id)[0]
        enfant2 = self.services["enfant"].get_enfants_parent(parent2.id)[0]
        ped = self.services["auth"].get_pediatres()[0]

        date_cible = (datetime.date.today() + datetime.timedelta(days=25)).isoformat()
        barrier = threading.Barrier(20)
        statuses: list[int] = []
        lock = threading.Lock()

        def worker(idx: int) -> None:
            email = parent1.email if idx % 2 == 0 else parent2.email
            enf_id = enfant1.id if idx % 2 == 0 else enfant2.id
            client, csrf = self._login_client(email)  # type: ignore[arg-type]
            barrier.wait(timeout=10)
            resp = client.post(
                "/api/rdv",
                json={
                    "enfant_id": enf_id,
                    "pediatre_id": ped.id,
                    "date": date_cible,
                    "heure": "15:00",
                    "motif": f"Course web #{idx}",
                },
                headers={"X-CSRF-Token": csrf},
            )
            with lock:
                statuses.append(resp.status_code)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(20)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=20)

        self.assertEqual(len(statuses), 20)
        self.assertEqual(statuses.count(201), 1, f"Statuses obtenus : {statuses}")
        self.assertEqual(statuses.count(409), 19, f"Statuses obtenus : {statuses}")

    def test_migration_douce_ancienne_base_sans_colonnes_auth(self) -> None:
        """Vérifie qu'une ancienne table personnes sans email/password_hash migre sans perte."""
        with tempfile.TemporaryDirectory() as tmp:
            legacy_db = Path(tmp) / "legacy.db"
            raw = sqlite3.connect(str(legacy_db))
            raw.execute(
                "CREATE TABLE personnes ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "role TEXT NOT NULL, nom TEXT NOT NULL, prenom TEXT NOT NULL, "
                "telephone TEXT NOT NULL, adresse TEXT, matricule TEXT, specialite TEXT);"
            )
            raw.execute(
                "INSERT INTO personnes (role, nom, prenom, telephone, adresse) "
                "VALUES ('Parent', 'Ancien', 'Test', '0600000000', '1 rue A');"
            )
            raw.commit()
            raw.close()

            mgr = configure_db(legacy_db)
            try:
                apply_migrations(mgr)
                cols = {str(r["name"]) for r in mgr.fetch_all("PRAGMA table_info(personnes);")}
                self.assertIn("email", cols)
                self.assertIn("password_hash", cols)
                self.assertIn("must_change_password", cols)
                row = mgr.fetch_one("SELECT nom FROM personnes WHERE id = 1;")
                self.assertIsNotNone(row)
                self.assertEqual(row["nom"], "Ancien")
            finally:
                mgr.close_all()


if __name__ == "__main__":
    unittest.main()
