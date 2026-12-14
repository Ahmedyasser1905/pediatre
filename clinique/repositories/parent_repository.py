"""Repository SQLite pour l'entité Parent."""

import sqlite3

from exceptions import AuthentificationError
from models.parent import Parent
from repositories.base_repository import BaseRepository


class ParentRepository(BaseRepository[Parent]):
    """Repository SQL gérant la persistance des parents dans la table personnes."""

    def _map_row(self, row: sqlite3.Row) -> Parent:
        """Transforme une ligne SQLite en objet Parent avec relations paresseuses."""
        parent = Parent(
            id=int(row["id"]),
            nom=str(row["nom"]),
            prenom=str(row["prenom"]),
            telephone=str(row["telephone"]),
            adresse=str(row["adresse"] or ""),
            email=str(row["email"]) if row["email"] else None,
            password_hash=str(row["password_hash"]) if row["password_hash"] else None,
            must_change_password=bool(row["must_change_password"]),
        )
        pid = int(row["id"])
        db = self._db

        def load_enfants():
            from repositories.enfant_repository import EnfantRepository

            return EnfantRepository(db).get_by_parent(pid)

        def load_rdvs():
            from repositories.rendez_vous_repository import RendezVousRepository

            return RendezVousRepository(db).get_by_parent(pid)

        parent.set_enfants_loader(load_enfants)
        parent.set_rdv_loader(load_rdvs)
        return parent

    def add(self, entity: Parent) -> Parent:
        """Insère un nouveau parent dans la table personnes."""
        with self._db.transaction(immediate=True) as conn:
            try:
                cur = self._db._exec_with_retry(
                    conn,
                    "INSERT INTO personnes ("
                    "role, nom, prenom, telephone, adresse, email, password_hash, must_change_password"
                    ") VALUES ('Parent', ?, ?, ?, ?, ?, ?, ?);",
                    (
                        entity.nom,
                        entity.prenom,
                        entity.telephone,
                        entity.adresse,
                        entity.email,
                        entity.password_hash,
                        int(entity.must_change_password),
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise AuthentificationError(
                    "Cette adresse email est déjà associée à un compte."
                ) from exc
            entity.id = int(cur.lastrowid)
        return entity

    def get_by_id(self, entity_id: int) -> Parent | None:
        """Retourne un parent par son identifiant."""
        row = self._db.fetch_one(
            "SELECT * FROM personnes WHERE id = ? AND role = 'Parent';",
            (entity_id,),
        )
        return self._map_row(row) if row is not None else None

    def get_by_email(self, email: str) -> Parent | None:
        """Recherche un parent par son adresse email normalisée."""
        row = self._db.fetch_one(
            "SELECT * FROM personnes WHERE LOWER(email) = LOWER(?) AND role = 'Parent';",
            (email.strip(),),
        )
        return self._map_row(row) if row is not None else None

    def get_all(self) -> list[Parent]:
        """Retourne tous les parents enregistrés."""
        rows = self._db.fetch_all(
            "SELECT * FROM personnes WHERE role = 'Parent' ORDER BY nom, prenom;"
        )
        return [self._map_row(r) for r in rows]

    def update(self, entity: Parent) -> Parent:
        """Met à jour les informations d'un parent."""
        if entity.id is None:
            return self.add(entity)
        with self._db.transaction(immediate=True) as conn:
            try:
                self._db._exec_with_retry(
                    conn,
                    "UPDATE personnes SET nom = ?, prenom = ?, telephone = ?, adresse = ?, "
                    "email = ?, password_hash = ?, must_change_password = ? "
                    "WHERE id = ? AND role = 'Parent';",
                    (
                        entity.nom,
                        entity.prenom,
                        entity.telephone,
                        entity.adresse,
                        entity.email,
                        entity.password_hash,
                        int(entity.must_change_password),
                        entity.id,
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise AuthentificationError(
                    "Cette adresse email est déjà associée à un compte."
                ) from exc
        return entity

    def delete(self, entity_id: int) -> bool:
        """Supprime un parent par son identifiant."""
        with self._db.transaction(immediate=True) as conn:
            cur = self._db._exec_with_retry(
                conn,
                "DELETE FROM personnes WHERE id = ? AND role = 'Parent';",
                (entity_id,),
            )
            return cur.rowcount > 0
