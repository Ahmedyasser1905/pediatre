"""Repository SQLite pour l'entité Ordonnance."""

import datetime
import json
import sqlite3

from models.ordonnance import Ordonnance
from repositories.base_repository import BaseRepository


class OrdonnanceRepository(BaseRepository[Ordonnance]):
    """Repository SQL gérant la table ordonnances."""

    def _map_row(self, row: sqlite3.Row) -> Ordonnance:
        """Transforme une ligne SQLite en objet Ordonnance."""
        meds = json.loads(row["medicaments"]) if row["medicaments"] else []
        return Ordonnance(
            id=int(row["id"]),
            date_emission=datetime.date.fromisoformat(str(row["date_emission"])),
            medicaments=meds,
            posologie=str(row["posologie"]),
        )

    def add(self, entity: Ordonnance) -> Ordonnance:
        """Non utilisé seul (utilisez add_for_consultation)."""
        raise ValueError("Une ordonnance doit être rattachée à une consultation.")

    def add_for_consultation(
        self,
        entity: Ordonnance,
        consultation_id: int,
    ) -> Ordonnance:
        """Insère une ordonnance liée à une consultation."""
        with self._db.transaction(immediate=True) as conn:
            cur = self._db._exec_with_retry(
                conn,
                "INSERT INTO ordonnances (consultation_id, date_emission, medicaments, posologie) "
                "VALUES (?, ?, ?, ?);",
                (
                    consultation_id,
                    entity.date_emission.isoformat(),
                    json.dumps(entity.medicaments, ensure_ascii=False),
                    entity.posologie,
                ),
            )
            entity.id = int(cur.lastrowid)
        return entity

    def get_by_id(self, entity_id: int) -> Ordonnance | None:
        """Recherche une ordonnance par son identifiant."""
        row = self._db.fetch_one(
            "SELECT * FROM ordonnances WHERE id = ?;",
            (entity_id,),
        )
        return self._map_row(row) if row is not None else None

    def get_by_consultation_id(self, consultation_id: int) -> Ordonnance | None:
        """Recherche l'ordonnance associée à une consultation."""
        row = self._db.fetch_one(
            "SELECT * FROM ordonnances WHERE consultation_id = ?;",
            (consultation_id,),
        )
        return self._map_row(row) if row is not None else None

    def get_all(self) -> list[Ordonnance]:
        """Retourne toutes les ordonnances enregistrées."""
        rows = self._db.fetch_all("SELECT * FROM ordonnances ORDER BY id DESC;")
        return [self._map_row(r) for r in rows]

    def update(self, entity: Ordonnance) -> Ordonnance:
        """Met à jour une ordonnance existante."""
        if entity.id is None:
            raise ValueError("Impossible de mettre à jour une ordonnance sans identifiant.")
        with self._db.transaction(immediate=True) as conn:
            self._db._exec_with_retry(
                conn,
                "UPDATE ordonnances SET date_emission = ?, medicaments = ?, posologie = ? "
                "WHERE id = ?;",
                (
                    entity.date_emission.isoformat(),
                    json.dumps(entity.medicaments, ensure_ascii=False),
                    entity.posologie,
                    entity.id,
                ),
            )
        return entity

    def delete(self, entity_id: int) -> bool:
        """Supprime une ordonnance par son identifiant."""
        with self._db.transaction(immediate=True) as conn:
            cur = self._db._exec_with_retry(
                conn,
                "DELETE FROM ordonnances WHERE id = ?;",
                (entity_id,),
            )
            return cur.rowcount > 0
