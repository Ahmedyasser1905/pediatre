"""Repository SQLite pour l'entité Enfant et son DossierMedical."""

import datetime
import json
import sqlite3

from models.enfant import Enfant
from models.parent import Parent
from repositories.base_repository import BaseRepository
from repositories.dossier_medical_repository import DossierMedicalRepository


class EnfantRepository(BaseRepository[Enfant]):
    """Repository SQL gérant les enfants et la composition avec DossierMedical."""

    def _map_row(
        self,
        row: sqlite3.Row,
        parent: Parent | None = None,
    ) -> Enfant:
        """Transforme une ligne SQLite en Enfant avec son DossierMedical et loaders."""
        allergies = json.loads(row["allergies"]) if row["allergies"] else []
        enfant = Enfant(
            id=int(row["id"]),
            nom=str(row["nom"]),
            prenom=str(row["prenom"]),
            date_naissance=datetime.date.fromisoformat(str(row["date_naissance"])),
            sexe=str(row["sexe"]),
            allergies=allergies,
            parent=parent,
        )
        # Hydrate le DossierMedical créé par composition dans Enfant.__init__
        dossier_row = self._db.fetch_one(
            "SELECT * FROM dossiers_medicaux WHERE enfant_id = ?;",
            (int(row["id"]),),
        )
        if dossier_row is not None:
            dm = enfant.dossier_medical
            dm.id = int(dossier_row["id"])
            dm.numero = str(dossier_row["numero"])
            for ant in json.loads(dossier_row["antecedents"] or "[]"):
                dm.add_antecedent(ant)
            for vac in json.loads(dossier_row["vaccinations"] or "[]"):
                dm.add_vaccination(vac)

        parent_id = int(row["parent_id"])
        enfant_id = int(row["id"])
        db = self._db

        if parent is None:
            def load_parent():
                from repositories.parent_repository import ParentRepository

                return ParentRepository(db).get_by_id(parent_id)

            enfant.set_parent_loader(load_parent)

        def load_consultations():
            from repositories.consultation_repository import ConsultationRepository

            return ConsultationRepository(db).get_by_enfant(enfant_id)

        enfant.set_consultations_loader(load_consultations)
        return enfant

    def add(self, entity: Enfant) -> Enfant:
        """Insère un enfant et son dossier médical dans une transaction atomique."""
        if entity.parent is None or entity.parent.id is None:
            raise ValueError("Un enfant doit être rattaché à un parent enregistré en base.")

        with self._db.transaction(immediate=True) as conn:
            cur = self._db._exec_with_retry(
                conn,
                "INSERT INTO enfants (parent_id, nom, prenom, date_naissance, sexe, allergies) "
                "VALUES (?, ?, ?, ?, ?, ?);",
                (
                    entity.parent.id,
                    entity.nom,
                    entity.prenom,
                    entity.date_naissance.isoformat(),
                    entity.sexe,
                    json.dumps(entity.allergies, ensure_ascii=False),
                ),
            )
            entity.id = int(cur.lastrowid)
            DossierMedicalRepository(self._db).add_for_enfant(
                entity.dossier_medical, entity.id
            )
        return entity

    def get_by_id(self, entity_id: int) -> Enfant | None:
        """Retourne un enfant par son identifiant."""
        row = self._db.fetch_one(
            "SELECT * FROM enfants WHERE id = ?;",
            (entity_id,),
        )
        return self._map_row(row) if row is not None else None

    def get_by_parent(self, parent_id: int) -> list[Enfant]:
        """Retourne les enfants rattachés à un parent donné."""
        rows = self._db.fetch_all(
            "SELECT * FROM enfants WHERE parent_id = ? ORDER BY prenom, nom;",
            (parent_id,),
        )
        return [self._map_row(r) for r in rows]

    def get_all(self) -> list[Enfant]:
        """Retourne tous les enfants inscrits."""
        rows = self._db.fetch_all("SELECT * FROM enfants ORDER BY nom, prenom;")
        return [self._map_row(r) for r in rows]

    def update(self, entity: Enfant) -> Enfant:
        """Met à jour les données personnelles de l'enfant."""
        if entity.id is None:
            return self.add(entity)
        parent_id = entity.parent.id if entity.parent is not None else None
        if parent_id is None:
            raise ValueError("Un enfant doit rester rattaché à un parent enregistré.")
        with self._db.transaction(immediate=True) as conn:
            self._db._exec_with_retry(
                conn,
                "UPDATE enfants SET parent_id = ?, nom = ?, prenom = ?, "
                "date_naissance = ?, sexe = ?, allergies = ? WHERE id = ?;",
                (
                    parent_id,
                    entity.nom,
                    entity.prenom,
                    entity.date_naissance.isoformat(),
                    entity.sexe,
                    json.dumps(entity.allergies, ensure_ascii=False),
                    entity.id,
                ),
            )
        return entity

    def delete(self, entity_id: int) -> bool:
        """Supprime l'enfant (et son dossier médical en cascade via ON DELETE CASCADE)."""
        with self._db.transaction(immediate=True) as conn:
            cur = self._db._exec_with_retry(
                conn,
                "DELETE FROM enfants WHERE id = ?;",
                (entity_id,),
            )
            return cur.rowcount > 0
