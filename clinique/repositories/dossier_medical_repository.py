"""Repository SQLite pour l'entité DossierMedical."""

import json
import sqlite3

from models.dossier_medical import DossierMedical
from repositories.base_repository import BaseRepository


class DossierMedicalRepository(BaseRepository[DossierMedical]):
    """Repository SQL gérant la table dossiers_medicaux."""

    def _map_row(self, row: sqlite3.Row) -> DossierMedical:
        """Transforme une ligne SQLite en objet DossierMedical."""
        antecedents = json.loads(row["antecedents"]) if row["antecedents"] else []
        vaccinations = json.loads(row["vaccinations"]) if row["vaccinations"] else []
        return DossierMedical(
            id=int(row["id"]),
            numero=str(row["numero"]),
            antecedents=antecedents,
            vaccinations=vaccinations,
        )

    def add(self, entity: DossierMedical) -> DossierMedical:
        """Non utilisé seul (DossierMedical requiert enfant_id via add_for_enfant)."""
        raise ValueError(
            "DossierMedical est une composition de Enfant : utilisez add_for_enfant(dossier, enfant_id)."
        )

    def add_for_enfant(self, entity: DossierMedical, enfant_id: int) -> DossierMedical:
        """Insère un dossier médical rattaché à un enfant avec numéro DM-XXXX atomique."""
        with self._db.transaction(immediate=True) as conn:
            if not entity.numero:
                seq = self._db.next_sequence("dossier_medical")
                entity.numero = f"DM-{seq:04d}"
            cur = self._db._exec_with_retry(
                conn,
                "INSERT INTO dossiers_medicaux (enfant_id, numero, antecedents, vaccinations) "
                "VALUES (?, ?, ?, ?);",
                (
                    enfant_id,
                    entity.numero,
                    json.dumps(entity.antecedents, ensure_ascii=False),
                    json.dumps(entity.get_vaccinations(), ensure_ascii=False),
                ),
            )
            entity.id = int(cur.lastrowid)
        return entity

    def get_by_id(self, entity_id: int) -> DossierMedical | None:
        """Recherche un dossier médical par son identifiant."""
        row = self._db.fetch_one(
            "SELECT * FROM dossiers_medicaux WHERE id = ?;",
            (entity_id,),
        )
        return self._map_row(row) if row is not None else None

    def get_by_enfant_id(self, enfant_id: int) -> DossierMedical | None:
        """Recherche le dossier médical associé à un enfant."""
        row = self._db.fetch_one(
            "SELECT * FROM dossiers_medicaux WHERE enfant_id = ?;",
            (enfant_id,),
        )
        return self._map_row(row) if row is not None else None

    def get_all(self) -> list[DossierMedical]:
        """Retourne tous les dossiers médicaux."""
        rows = self._db.fetch_all("SELECT * FROM dossiers_medicaux ORDER BY id;")
        return [self._map_row(r) for r in rows]

    def update(self, entity: DossierMedical) -> DossierMedical:
        """Met à jour les antécédents et vaccinations d'un dossier médical."""
        if entity.id is None:
            raise ValueError("Impossible de mettre à jour un DossierMedical sans identifiant.")
        with self._db.transaction(immediate=True) as conn:
            self._db._exec_with_retry(
                conn,
                "UPDATE dossiers_medicaux SET numero = ?, antecedents = ?, vaccinations = ? "
                "WHERE id = ?;",
                (
                    entity.numero,
                    json.dumps(entity.antecedents, ensure_ascii=False),
                    json.dumps(entity.get_vaccinations(), ensure_ascii=False),
                    entity.id,
                ),
            )
        return entity

    def delete(self, entity_id: int) -> bool:
        """Supprime un dossier médical par son identifiant."""
        with self._db.transaction(immediate=True) as conn:
            cur = self._db._exec_with_retry(
                conn,
                "DELETE FROM dossiers_medicaux WHERE id = ?;",
                (entity_id,),
            )
            return cur.rowcount > 0
