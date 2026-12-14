"""Repository SQLite pour l'entité Consultation."""

import datetime
import sqlite3

from exceptions import ConflitDeMiseAJourError, TransitionInvalideError
from models.consultation import Consultation
from repositories.base_repository import BaseRepository
from repositories.enfant_repository import EnfantRepository
from repositories.facture_repository import FactureRepository
from repositories.ordonnance_repository import OrdonnanceRepository
from repositories.pediatre_repository import PediatreRepository
from repositories.rendez_vous_repository import RendezVousRepository


class ConsultationRepository(BaseRepository[Consultation]):
    """Repository SQL gérant les consultations et leurs relations."""

    def _map_row(self, row: sqlite3.Row) -> Consultation:
        """Transforme une ligne SQLite en Consultation avec ses entités liées."""
        pediatre = PediatreRepository(self._db).get_by_id(int(row["pediatre_id"]))
        enfant = EnfantRepository(self._db).get_by_id(int(row["enfant_id"]))
        if pediatre is None or enfant is None:
            raise ValueError("Relations introuvables pour la consultation.")

        rdv = (
            RendezVousRepository(self._db).get_by_id(int(row["rendez_vous_id"]))
            if row["rendez_vous_id"] is not None
            else None
        )
        cons_id = int(row["id"])
        ordonnance = OrdonnanceRepository(self._db).get_by_consultation_id(cons_id)
        facture = FactureRepository(self._db).get_by_consultation_id(cons_id)

        consultation = Consultation(
            id=cons_id,
            date=datetime.date.fromisoformat(str(row["date"])),
            diagnostic=str(row["diagnostic"]),
            observations=str(row["observations"] or ""),
            poids=float(row["poids"]),
            pediatre=pediatre,
            enfant=enfant,
            rendez_vous=rdv,
            ordonnance=ordonnance,
            facture=facture,
            version=int(row["version"]),
            updated_at=datetime.datetime.fromisoformat(str(row["updated_at"])),
        )
        if facture is not None:
            facture.consultation = consultation
        return consultation

    def add(self, entity: Consultation) -> Consultation:
        """Insère une nouvelle consultation en base (unicité sur rendez_vous_id)."""
        if entity.pediatre.id is None or entity.enfant.id is None:
            raise ValueError("Pédiatre et enfant doivent être enregistrés en base.")
        rdv_id = entity.rendez_vous.id if entity.rendez_vous is not None else None
        now_iso = datetime.datetime.now().isoformat()

        with self._db.transaction(immediate=True) as conn:
            try:
                cur = self._db._exec_with_retry(
                    conn,
                    "INSERT INTO consultations ("
                    "pediatre_id, enfant_id, rendez_vous_id, date, diagnostic, "
                    "observations, poids, version, updated_at"
                    ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);",
                    (
                        entity.pediatre.id,
                        entity.enfant.id,
                        rdv_id,
                        entity.date.isoformat(),
                        entity.diagnostic,
                        entity.observations,
                        entity.poids,
                        entity.version,
                        now_iso,
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise TransitionInvalideError(
                    "Une consultation a déjà été enregistrée pour ce rendez-vous."
                ) from exc
            entity.id = int(cur.lastrowid)
            entity.updated_at = datetime.datetime.fromisoformat(now_iso)
        return entity

    def get_by_id(self, entity_id: int) -> Consultation | None:
        """Recherche une consultation par son identifiant."""
        row = self._db.fetch_one(
            "SELECT * FROM consultations WHERE id = ?;",
            (entity_id,),
        )
        return self._map_row(row) if row is not None else None

    def get_all(self) -> list[Consultation]:
        """Retourne toutes les consultations triées par date décroissante."""
        rows = self._db.fetch_all(
            "SELECT * FROM consultations ORDER BY date DESC, id DESC;"
        )
        return [self._map_row(r) for r in rows]

    def get_by_enfant(self, enfant_id: int) -> list[Consultation]:
        """Retourne les consultations d'un enfant triées par date décroissante."""
        rows = self._db.fetch_all(
            "SELECT * FROM consultations WHERE enfant_id = ? ORDER BY date DESC, id DESC;",
            (enfant_id,),
        )
        return [self._map_row(r) for r in rows]

    def get_by_pediatre(self, pediatre_id: int) -> list[Consultation]:
        """Retourne les consultations effectuées par un pédiatre."""
        rows = self._db.fetch_all(
            "SELECT * FROM consultations WHERE pediatre_id = ? ORDER BY date DESC, id DESC;",
            (pediatre_id,),
        )
        return [self._map_row(r) for r in rows]

    def update(self, entity: Consultation) -> Consultation:
        """Met à jour une consultation avec verrouillage optimiste (version)."""
        if entity.id is None:
            return self.add(entity)
        now_iso = datetime.datetime.now().isoformat()
        with self._db.transaction(immediate=True) as conn:
            cur = self._db._exec_with_retry(
                conn,
                "UPDATE consultations SET date = ?, diagnostic = ?, observations = ?, "
                "poids = ?, version = version + 1, updated_at = ? "
                "WHERE id = ? AND version = ?;",
                (
                    entity.date.isoformat(),
                    entity.diagnostic,
                    entity.observations,
                    entity.poids,
                    now_iso,
                    entity.id,
                    entity.version,
                ),
            )
            if cur.rowcount == 0:
                exists = self._db.fetch_one(
                    "SELECT 1 FROM consultations WHERE id = ?;", (entity.id,)
                )
                if exists is None:
                    raise ValueError(f"Consultation introuvable (id={entity.id}).")
                raise ConflitDeMiseAJourError(
                    "Cette consultation a été modifiée par un autre utilisateur, la liste va être actualisée"
                )
            entity.version += 1
            entity.updated_at = datetime.datetime.fromisoformat(now_iso)
        return entity

    def delete(self, entity_id: int) -> bool:
        """Supprime une consultation par son identifiant."""
        with self._db.transaction(immediate=True) as conn:
            cur = self._db._exec_with_retry(
                conn,
                "DELETE FROM consultations WHERE id = ?;",
                (entity_id,),
            )
            return cur.rowcount > 0
