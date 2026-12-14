"""Repository SQLite pour l'entité Pediatre."""

import sqlite3

from models.pediatre import Pediatre
from repositories.base_repository import BaseRepository


class PediatreRepository(BaseRepository[Pediatre]):
    """Repository SQL gérant la persistance des pédiatres dans la table personnes."""

    def _map_row(self, row: sqlite3.Row) -> Pediatre:
        """Transforme une ligne SQLite en objet Pediatre avec relations paresseuses."""
        pediatre = Pediatre(
            id=int(row["id"]),
            nom=str(row["nom"]),
            prenom=str(row["prenom"]),
            telephone=str(row["telephone"]),
            matricule=str(row["matricule"] or ""),
            specialite=str(row["specialite"] or ""),
            email=str(row["email"]) if row["email"] else None,
            password_hash=str(row["password_hash"]) if row["password_hash"] else None,
            must_change_password=bool(row["must_change_password"]),
        )
        ped_id = int(row["id"])
        db = self._db

        def load_rdvs():
            from repositories.rendez_vous_repository import RendezVousRepository

            rows = db.fetch_all(
                "SELECT * FROM rendez_vous WHERE pediatre_id = ? ORDER BY date, heure;",
                (ped_id,),
            )
            repo = RendezVousRepository(db)
            return [repo._map_row(r) for r in rows]

        def load_consultations():
            from repositories.consultation_repository import ConsultationRepository

            return ConsultationRepository(db).get_by_pediatre(ped_id)

        pediatre.set_rdv_loader(load_rdvs)
        pediatre.set_consultations_loader(load_consultations)
        return pediatre

    def add(self, entity: Pediatre) -> Pediatre:
        """Insère un nouveau pédiatre dans la table personnes."""
        with self._db.transaction(immediate=True) as conn:
            cur = self._db._exec_with_retry(
                conn,
                "INSERT INTO personnes ("
                "role, nom, prenom, telephone, matricule, specialite, email, password_hash, must_change_password"
                ") VALUES ('Pediatre', ?, ?, ?, ?, ?, ?, ?, ?);",
                (
                    entity.nom,
                    entity.prenom,
                    entity.telephone,
                    entity.matricule,
                    entity.specialite,
                    entity.email,
                    entity.password_hash,
                    int(entity.must_change_password),
                ),
            )
            entity.id = int(cur.lastrowid)
        return entity

    def get_by_id(self, entity_id: int) -> Pediatre | None:
        """Retourne un pédiatre par son identifiant."""
        row = self._db.fetch_one(
            "SELECT * FROM personnes WHERE id = ? AND role = 'Pediatre';",
            (entity_id,),
        )
        return self._map_row(row) if row is not None else None

    def get_all(self) -> list[Pediatre]:
        """Retourne tous les pédiatres enregistrés."""
        rows = self._db.fetch_all(
            "SELECT * FROM personnes WHERE role = 'Pediatre' ORDER BY nom, prenom;"
        )
        return [self._map_row(r) for r in rows]

    def update(self, entity: Pediatre) -> Pediatre:
        """Met à jour un pédiatre existant."""
        if entity.id is None:
            return self.add(entity)
        with self._db.transaction(immediate=True) as conn:
            self._db._exec_with_retry(
                conn,
                "UPDATE personnes SET nom = ?, prenom = ?, telephone = ?, "
                "matricule = ?, specialite = ? WHERE id = ? AND role = 'Pediatre';",
                (
                    entity.nom,
                    entity.prenom,
                    entity.telephone,
                    entity.matricule,
                    entity.specialite,
                    entity.id,
                ),
            )
        return entity

    def delete(self, entity_id: int) -> bool:
        """Supprime un pédiatre par son identifiant."""
        with self._db.transaction(immediate=True) as conn:
            cur = self._db._exec_with_retry(
                conn,
                "DELETE FROM personnes WHERE id = ? AND role = 'Pediatre';",
                (entity_id,),
            )
            return cur.rowcount > 0
