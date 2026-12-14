# Clinique Pédiatrique — Application Multi-Utilisateurs (Tkinter + SQLite)

Application desktop complète en **Python 3.10+** et **Tkinter / ttk** (bibliothèque standard uniquement : `sqlite3`, `threading`, `multiprocessing`, `tkinter`, `unittest`, `uuid`) basée sur le diagramme de classes UML, avec base de données SQLite partagée en mode **WAL**.

## Architecture en couches

```text
models/  ──▶  repositories/ (SQLite)  ──▶  services/  ──▶  gui/ (Tkinter : Secrétaire & Pédiatre)
                                                      └──▶  web/ (Flask : Portail Parent)
```

- **`database/db.py`, `database/schema.sql`, `database/migrations.py`** : gestionnaire de connexions SQLite thread-safe (`threading.local`), `PRAGMA journal_mode=WAL`, `PRAGMA foreign_keys=ON`, `PRAGMA busy_timeout=5000`, retry sur verrou (`database is locked`), contraintes `CHECK`/`UNIQUE`/`ON DELETE CASCADE`, verrouillage optimiste (`version`, `updated_at`), et tables `events` + `sessions` + `sequences`.
- **`repositories/`** : requêtes SQL strictement paramétrées (`?`), mappers ligne ↔ objet avec relations paresseuses, protection atomique contre la double réservation.
- **`services/`** : transactions `BEGIN IMMEDIATE` pour `prendre_rdv`, `reprogrammer`, `creer_consultation` et `emettre_facture`/`payer_facture`, génération atomique des numéros (`DM-0001`, `F-2026-0001`), verrouillage optimiste (`ConflitDeMiseAJourError`) et émission de notifications (`events`).
- **`gui/`** : synchronisation automatique toutes les 3 secondes (sans perte de sélection, de scroll ou de saisie, en pause si un dialogue modal est ouvert), cloche de notifications + barre d'état, heartbeat de session toutes les 10 secondes.

## Liste des classes du diagramme UML

| Classe UML | Implémentation | Rôle & Relations |
|---|---|---|
| `Personne` *(abstraite)* | `models/personne.py` | Classe mère `ABC` stockée dans la table `personnes` (`role`). |
| `Parent` | `models/parent.py` | Responsable `1..*` `Enfant`, prend `0..*` `RendezVous`. |
| `Secretaire` | `models/secretaire.py` | Gère le planning, enregistre les RDV (`..>` dépendance), encaisse les factures. |
| `Pediatre` | `models/pediatre.py` | Reçoit `0..*` `RendezVous`, effectue `0..*` `Consultation`, rédige des ordonnances. |
| `Enfant` | `models/enfant.py` | `get_age()`, référence vers `Parent`, possède `1` `DossierMedical` (`1*--1`, `ON DELETE CASCADE`). |
| `DossierMedical` | `models/dossier_medical.py` | Numéro `DM-XXXX` généré en base, antécédents et vaccinations. |
| `RendezVous` | `models/rendez_vous.py` | Validations métier, `chevauche()`, transitions `StatutRDV`, `version` optimiste + index unique partiel SQLite. |
| `Consultation` | `models/consultation.py` | Liée au `Pediatre`, à l'`Enfant` et au `RendezVous` (`UNIQUE`), génère compte-rendu, `Ordonnance` (`0..1`) et `Facture` (`1`). |
| `Ordonnance` | `models/ordonnance.py` | Prescriptions médicamenteuses et `imprimer()`. |
| `Facture` | `models/facture.py` | Numéro `F-AAAA-XXXX` généré en base, `UNIQUE(consultation_id)`, `StatutFacture`, `version` optimiste. |
| `StrategiePaiement` *(abstraite)* | `models/paiement/` | Patron Strategy (`PaiementEspeces`, `PaiementCarte`, `PaiementAssurance`) persisté dans `paiements`. |

## Données partagées

### 1. Lancer plusieurs fenêtres en local

Vous pouvez ouvrir plusieurs processus pointant vers le même fichier SQLite (`data/clinique.db` par défaut) :

```bash
cd clinique
python launch_demo.py
```

`launch_demo.py` lance simultanément 3 fenêtres indépendantes (**Parent**, **Secrétaire**, **Pédiatre**) connectées au même fichier `.db`. Chaque action (prise de RDV, confirmation, consultation, paiement) est visible dans les autres fenêtres sous 3 secondes avec notification sur l'icône cloche et la barre d'état.

Vous pouvez aussi lancer manuellement plusieurs instances :

```bash
python main.py
```

### 2. Partager la base entre plusieurs ordinateurs

Pointez toutes les machines vers le même fichier `.db` via la variable d'environnement `CLINIQUE_DB` ou l'option `--db` :

```bash
# Windows (dossier partagé réseau)
set CLINIQUE_DB=\\SERVEUR\CliniquePartage\clinique.db
python main.py

# ou en argument CLI
python main.py --db \\SERVEUR\CliniquePartage\clinique.db
```

Initialiser manuellement les données de démonstration si la base est vide (ou `--force` pour réinitialiser) :

```bash
python seed.py --db path/to/clinique.db
```

### 3. Limites connues de SQLite sur un partage réseau

- **Verrouillage réseau (SMB / NFS)** : SQLite repose sur les verrous de fichiers du système d'exploitation. Sur certains partages réseau (notamment NFS ou SMB mal configurés), le mode **WAL** (`-wal` / `-shm`) peut rencontrer des problèmes de cohérence ou de latence si des clients accèdent à des caches locaux différents.
- **Usage recommandé** : SQLite convient parfaitement pour plusieurs processus sur **une même machine** ou un **petit cabinet sur LAN Windows SMB fiable** avec quelques postes concurrents, grâce à `WAL`, `busy_timeout=5000` et `BEGIN IMMEDIATE`. Au-delà, ou sur réseau instable, un serveur SGBD dédié est préférable.

### 4. Migrer plus tard vers PostgreSQL ou MySQL

Grâce à la séparation stricte des couches (`models -> repositories -> services -> gui`), ni `models/`, ni `services/`, ni `gui/` ne contiennent de SQL :

1. Remplacer `database/db.py` par un gestionnaire de pool PostgreSQL (`psycopg`) ou MySQL (`mysql-connector`), avec gestion équivalente de `transaction()`.
2. Adapter `database/schema.sql` (`SERIAL` / `GENERATED ALWAYS AS IDENTITY` au lieu de `AUTOINCREMENT`, `FOR UPDATE` à la place de `BEGIN IMMEDIATE` si besoin).
3. Mettre à jour uniquement les requêtes SQL dans `clinique/repositories/` (ex. `%s` au lieu de `?`). Les services et l'interface Tkinter restent inchangés.

## Version web (Portail Parent)

L'interface **Parent** est désormais une application web Flask responsive (utilisable sur téléphone), partageant la même base SQLite (`data/clinique.db`) et exactement les mêmes services métier que les fenêtres Tkinter **Secrétaire** et **Pédiatre**.

### Lancer en local ou sur le Wi-Fi du cabinet

```bash
pip install flask
cd clinique
python run_web.py
```

- Sur le PC : ouvrez `http://localhost:5000`
- Depuis un téléphone sur le même Wi-Fi : ouvrez `http://<IP-DU-PC>:5000`
- Compte de démonstration : `parent1@demo.dz` / `Demo12345!` (ou `parent2@demo.dz` / `Demo12345!`)

Variables d'environnement optionnelles :
- `HOST` (défaut `0.0.0.0`), `PORT` (défaut `5000`)
- `CLINIQUE_DB` (chemin vers `clinique.db`)
- `SECRET_KEY` (sinon générée automatiquement dans `data/.secret`)
- `REQUIRE_STAFF_PASSWORD=true` (active l'écran mot de passe sur Tkinter pour Secrétaire/Pédiatre ; mot de passe démo : `Staff1234!`)

Lancer la démo complète (serveur web Parent + fenêtre Secrétaire + fenêtre Pédiatre) :

```bash
cd clinique
python launch_demo.py
```

### Exposer temporairement pour une démo (ngrok / Cloudflare Tunnel)

```bash
# Avec ngrok
ngrok http 5000

# Ou avec Cloudflare Tunnel
cloudflared tunnel --url http://localhost:5000
```

### Notes de mise en production

- Utiliser un serveur WSGI dédié (`gunicorn` sous Linux ou `waitress` sous Windows) derrière un reverse-proxy HTTPS (**nginx** ou **Caddy**).
- Définir une `SECRET_KEY` robuste via variable d'environnement.
- Planifier des sauvegardes régulières de `data/clinique.db` (via `.backup` SQLite à chaud).
- Si le nombre de parents simultanés augmente fortement, basculer vers **PostgreSQL** en ne modifiant que `database/db.py`, `database/schema.sql` et `repositories/`.
- **Limitation importante :** les applications Tkinter (Secrétaire / Pédiatre) doivent s'exécuter sur la machine qui héberge `clinique.db` (ou être migrées plus tard pour consommer une API REST centrale).

## Tests

Exécuter toute la suite de tests (desktop, concurrence SQLite et portail web Flask) :

```bash
cd clinique
python -m unittest discover -v
```
