"""Repository SQLite pour l'entité Secretaire."""

import sqlite3

from models.secretaire import Secretaire
from repositories.base_repository import BaseRepository


class SecretaireRepository(BaseRepository[Secretaire]):
    """Repository SQL gérant la persistance des secrétaires dans la table personnes."""

    def _map_row(self, row: sqlite3.Row) -> Secretaire:
        """Transforme une ligne SQLite en objet Secretaire."""
        return Secretaire(
            id=int(row["id"]),
            nom=str(row["nom"]),
            prenom=str(row["prenom"]),
            telephone=str(row["telephone"]),
            email=str(row["email"]) if row["email"] else None,
            password_hash=str(row["password_hash"]) if row["password_hash"] else None,
            must_change_password=bool(row["must_change_password"]),
        )

    def add(self, entity: Secretaire) -> Secretaire:
        """Insère une nouvelle secrétaire dans la table personnes."""
        with self._db.transaction(immediate=True) as conn:
            cur = self._db._exec_with_retry(
                conn,
                "INSERT INTO personnes (role, nom, prenom, telephone, email, password_hash, must_change_password) "
                "VALUES ('Secretaire', ?, ?, ?, ?, ?, ?);",
                (
                    entity.nom,
                    entity.prenom,
                    entity.telephone,
                    entity.email,
                    entity.password_hash,
                    int(entity.must_change_password),
                ),
            )
            entity.id = int(cur.lastrowid)
        return entity

    def get_by_id(self, entity_id: int) -> Secretaire | None:
        """Retourne une secrétaire par son identifiant."""
        row = self._db.fetch_one(
            "SELECT * FROM personnes WHERE id = ? AND role = 'Secretaire';",
            (entity_id,),
        )
        return self._map_row(row) if row is not None else None

    def get_all(self) -> list[Secretaire]:
        """Retourne toutes les secrétaires enregistrées."""
        rows = self._db.fetch_all(
            "SELECT * FROM personnes WHERE role = 'Secretaire' ORDER BY nom, prenom;"
        )
        return [self._map_row(r) for r in rows]

    def update(self, entity: Secretaire) -> Secretaire:
        """Met à jour une secrétaire existante."""
        if entity.id is None:
            return self.add(entity)
        with self._db.transaction(immediate=True) as conn:
            self._db._exec_with_retry(
                conn,
                "UPDATE personnes SET nom = ?, prenom = ?, telephone = ? "
                "WHERE id = ? AND role = 'Secretaire';",
                (entity.nom, entity.prenom, entity.telephone, entity.id),
            )
        return entity

    def delete(self, entity_id: int) -> bool:
        """Supprime une secrétaire par son identifiant."""
        with self._db.transaction(immediate=True) as conn:
            cur = self._db._exec_with_retry(
                conn,
                "DELETE FROM personnes WHERE id = ? AND role = 'Secretaire';",
                (entity_id,),
            )
            return cur.rowcount > 0
