-- Schéma SQLite de la Clinique Pédiatrique

CREATE TABLE IF NOT EXISTS personnes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    role TEXT NOT NULL CHECK (role IN ('Parent', 'Secretaire', 'Pediatre')),
    nom TEXT NOT NULL,
    prenom TEXT NOT NULL,
    telephone TEXT NOT NULL,
    adresse TEXT,
    matricule TEXT,
    specialite TEXT,
    email TEXT,
    password_hash TEXT,
    must_change_password INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%f', 'now'))
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_personnes_matricule
    ON personnes(matricule) WHERE matricule IS NOT NULL;

CREATE TABLE IF NOT EXISTS enfants (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    parent_id INTEGER NOT NULL REFERENCES personnes(id) ON DELETE RESTRICT,
    nom TEXT NOT NULL,
    prenom TEXT NOT NULL,
    date_naissance TEXT NOT NULL,
    sexe TEXT NOT NULL,
    allergies TEXT NOT NULL DEFAULT '[]'
);

CREATE INDEX IF NOT EXISTS idx_enfants_parent_id
    ON enfants(parent_id);

CREATE TABLE IF NOT EXISTS dossiers_medicaux (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    enfant_id INTEGER NOT NULL UNIQUE REFERENCES enfants(id) ON DELETE CASCADE,
    numero TEXT NOT NULL UNIQUE,
    antecedents TEXT NOT NULL DEFAULT '[]',
    vaccinations TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS rendez_vous (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    parent_id INTEGER NOT NULL REFERENCES personnes(id),
    pediatre_id INTEGER NOT NULL REFERENCES personnes(id),
    enfant_id INTEGER NOT NULL REFERENCES enfants(id) ON DELETE CASCADE,
    date TEXT NOT NULL,
    heure TEXT NOT NULL,
    duree_minutes INTEGER NOT NULL DEFAULT 30 CHECK (duree_minutes > 0),
    motif TEXT NOT NULL,
    statut TEXT NOT NULL DEFAULT 'EN_ATTENTE'
        CHECK (statut IN ('EN_ATTENTE', 'CONFIRME', 'ANNULE', 'TERMINE')),
    date_creation TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%f', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_rdv_pediatre_date
    ON rendez_vous(pediatre_id, date);
CREATE INDEX IF NOT EXISTS idx_rdv_parent_id
    ON rendez_vous(parent_id);
CREATE INDEX IF NOT EXISTS idx_rdv_enfant_id
    ON rendez_vous(enfant_id);
CREATE INDEX IF NOT EXISTS idx_rdv_statut
    ON rendez_vous(statut);
CREATE UNIQUE INDEX IF NOT EXISTS idx_rdv_unique_creneau
    ON rendez_vous(pediatre_id, date, heure) WHERE statut != 'ANNULE';

CREATE TABLE IF NOT EXISTS consultations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pediatre_id INTEGER NOT NULL REFERENCES personnes(id),
    enfant_id INTEGER NOT NULL REFERENCES enfants(id) ON DELETE CASCADE,
    rendez_vous_id INTEGER UNIQUE REFERENCES rendez_vous(id),
    date TEXT NOT NULL,
    diagnostic TEXT NOT NULL,
    observations TEXT NOT NULL DEFAULT '',
    poids REAL NOT NULL CHECK (poids > 0),
    version INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%f', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_consultations_enfant
    ON consultations(enfant_id);
CREATE INDEX IF NOT EXISTS idx_consultations_pediatre
    ON consultations(pediatre_id);

CREATE TABLE IF NOT EXISTS ordonnances (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    consultation_id INTEGER NOT NULL UNIQUE REFERENCES consultations(id) ON DELETE CASCADE,
    date_emission TEXT NOT NULL,
    medicaments TEXT NOT NULL,
    posologie TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS factures (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    consultation_id INTEGER NOT NULL UNIQUE REFERENCES consultations(id) ON DELETE CASCADE,
    numero TEXT NOT NULL UNIQUE,
    montant REAL NOT NULL CHECK (montant > 0),
    statut TEXT NOT NULL DEFAULT 'EN_ATTENTE'
        CHECK (statut IN ('EN_ATTENTE', 'PAYEE')),
    date_emission TEXT NOT NULL,
    date_paiement TEXT,
    details_paiement TEXT NOT NULL DEFAULT '',
    version INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%f', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_factures_statut
    ON factures(statut);

CREATE TABLE IF NOT EXISTS paiements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    facture_id INTEGER NOT NULL UNIQUE REFERENCES factures(id) ON DELETE CASCADE,
    mode TEXT NOT NULL CHECK (mode IN ('ESPECES', 'CARTE', 'ASSURANCE')),
    montant REAL NOT NULL CHECK (montant > 0),
    metadata TEXT NOT NULL DEFAULT '{}',
    details TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%f', 'now'))
);

CREATE TABLE IF NOT EXISTS sequences (
    name TEXT PRIMARY KEY,
    val INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    recipient_role TEXT NOT NULL CHECK (recipient_role IN ('PARENT', 'SECRETAIRE', 'PEDIATRE')),
    recipient_id INTEGER NOT NULL,
    type TEXT NOT NULL CHECK (type IN (
        'RDV_CREE', 'RDV_CONFIRME', 'RDV_ANNULE',
        'RDV_REPROGRAMME', 'RDV_TERMINE', 'FACTURE_EMISE'
    )),
    message TEXT NOT NULL,
    rdv_id INTEGER NULL REFERENCES rendez_vous(id) ON DELETE SET NULL,
    actor_role TEXT,
    actor_id INTEGER,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_read INTEGER NOT NULL DEFAULT 0,
    read_at TIMESTAMP NULL
);

CREATE INDEX IF NOT EXISTS idx_notifications_unread
    ON notifications(recipient_role, recipient_id, is_read);
CREATE INDEX IF NOT EXISTS idx_notifications_recipient_id
    ON notifications(recipient_role, recipient_id, id);

CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL UNIQUE,
    user_id INTEGER NOT NULL REFERENCES personnes(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('Parent', 'Secretaire', 'Pediatre')),
    last_seen TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_sessions_last_seen
    ON sessions(last_seen);

CREATE TABLE IF NOT EXISTS login_attempts (
    key TEXT PRIMARY KEY,
    failures INTEGER NOT NULL DEFAULT 0,
    locked_until TEXT,
    updated_at TEXT NOT NULL
);
