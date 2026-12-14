"""Repository SQLite dédié à l'accès et aux requêtes sur les rendez-vous."""

import datetime
import sqlite3

from exceptions import (
    ConflitDeMiseAJourError,
    CreneauIndisponibleError,
    RendezVousIntrouvableError,
)
from models.rendez_vous import RendezVous
from models.statut_rdv import StatutRDV
from repositories.base_repository import BaseRepository
from repositories.enfant_repository import EnfantRepository
from repositories.parent_repository import ParentRepository
from repositories.pediatre_repository import PediatreRepository


class RendezVousRepository(BaseRepository[RendezVous]):
    """Repository SQL spécialisé pour la gestion des rendez-vous."""

    def _map_row(self, row: sqlite3.Row) -> RendezVous:
        """Reconstruit un objet RendezVous et ses relations depuis une ligne SQLite."""
        parent_repo = ParentRepository(self._db)
        pediatre_repo = PediatreRepository(self._db)
        enfant_repo = EnfantRepository(self._db)

        parent = parent_repo.get_by_id(int(row["parent_id"]))
        pediatre = pediatre_repo.get_by_id(int(row["pediatre_id"]))
        enfant = enfant_repo.get_by_id(int(row["enfant_id"]))
        if parent is None or pediatre is None or enfant is None:
            raise RendezVousIntrouvableError(
                "Impossible de reconstituer les relations du rendez-vous."
            )
        enfant.parent = parent

        return RendezVous(
            id=int(row["id"]),
            date=datetime.date.fromisoformat(str(row["date"])),
            heure=datetime.time.fromisoformat(str(row["heure"])),
            motif=str(row["motif"]),
            parent=parent,
            pediatre=pediatre,
            enfant=enfant,
            duree_minutes=int(row["duree_minutes"]),
            statut=StatutRDV(str(row["statut"])),
            date_creation=datetime.datetime.fromisoformat(str(row["date_creation"])),
            version=int(row["version"]),
            updated_at=datetime.datetime.fromisoformat(str(row["updated_at"])),
            validate_future=False,
        )

    def add(self, entity: RendezVous) -> RendezVous:
        """Insère un nouveau rendez-vous (protégé par l'index unique partiel)."""
        if entity.parent.id is None or entity.pediatre.id is None or entity.enfant.id is None:
            raise ValueError("Parent, pédiatre et enfant doivent être enregistrés en base.")

        now_iso = datetime.datetime.now().isoformat()
        with self._db.transaction(immediate=True) as conn:
            try:
                cur = self._db._exec_with_retry(
                    conn,
                    "INSERT INTO rendez_vous ("
                    "parent_id, pediatre_id, enfant_id, date, heure, duree_minutes, "
                    "motif, statut, date_creation, version, updated_at"
                    ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);",
                    (
                        entity.parent.id,
                        entity.pediatre.id,
                        entity.enfant.id,
                        entity.date.isoformat(),
                        entity.heure.strftime("%H:%M:%S"),
                        entity.duree_minutes,
                        entity.motif,
                        entity.statut.value,
                        entity.date_creation.isoformat(),
                        entity.version,
                        now_iso,
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise CreneauIndisponibleError(
                    "Ce créneau vient d'être réservé par quelqu'un d'autre"
                ) from exc
            entity.id = int(cur.lastrowid)
            entity.updated_at = datetime.datetime.fromisoformat(now_iso)
        return entity

    def get_by_id(self, entity_id: int) -> RendezVous | None:
        """Recherche un rendez-vous par son identifiant."""
        row = self._db.fetch_one(
            "SELECT * FROM rendez_vous WHERE id = ?;",
            (entity_id,),
        )
        return self._map_row(row) if row is not None else None

    def get_all(self) -> list[RendezVous]:
        """Retourne tous les rendez-vous triés par date et heure."""
        rows = self._db.fetch_all(
            "SELECT * FROM rendez_vous ORDER BY date ASC, heure ASC;"
        )
        return [self._map_row(r) for r in rows]

    def update(self, entity: RendezVous) -> RendezVous:
        """Met à jour un rendez-vous avec verrouillage optimiste (version)."""
        if entity.id is None:
            return self.add(entity)
        if entity.parent.id is None or entity.pediatre.id is None or entity.enfant.id is None:
            raise ValueError("Parent, pédiatre et enfant doivent être enregistrés en base.")

        now_iso = datetime.datetime.now().isoformat()
        with self._db.transaction(immediate=True) as conn:
            try:
                cur = self._db._exec_with_retry(
                    conn,
                    "UPDATE rendez_vous SET "
                    "parent_id = ?, pediatre_id = ?, enfant_id = ?, date = ?, heure = ?, "
                    "duree_minutes = ?, motif = ?, statut = ?, "
                    "version = version + 1, updated_at = ? "
                    "WHERE id = ? AND version = ?;",
                    (
                        entity.parent.id,
                        entity.pediatre.id,
                        entity.enfant.id,
                        entity.date.isoformat(),
                        entity.heure.strftime("%H:%M:%S"),
                        entity.duree_minutes,
                        entity.motif,
                        entity.statut.value,
                        now_iso,
                        entity.id,
                        entity.version,
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise CreneauIndisponibleError(
                    "Ce créneau vient d'être réservé par quelqu'un d'autre"
                ) from exc

            if cur.rowcount == 0:
                exists = self._db.fetch_one(
                    "SELECT 1 FROM rendez_vous WHERE id = ?;", (entity.id,)
                )
                if exists is None:
                    raise RendezVousIntrouvableError(
                        f"Aucun rendez-vous trouvé avec l'identifiant {entity.id}."
                    )
                raise ConflitDeMiseAJourError(
                    "Ce rendez-vous a été modifié par un autre utilisateur, la liste va être actualisée"
                )

            entity.version += 1
            entity.updated_at = datetime.datetime.fromisoformat(now_iso)
        return entity

    def delete(self, entity_id: int) -> bool:
        """Supprime un rendez-vous par son identifiant."""
        with self._db.transaction(immediate=True) as conn:
            cur = self._db._exec_with_retry(
                conn,
                "DELETE FROM rendez_vous WHERE id = ?;",
                (entity_id,),
            )
            return cur.rowcount > 0

    def get_by_pediatre(
        self,
        pediatre_id: int,
        date: datetime.date,
    ) -> list[RendezVous]:
        """Retourne les rendez-vous d'un pédiatre à une date donnée, triés par heure."""
        rows = self._db.fetch_all(
            "SELECT * FROM rendez_vous WHERE pediatre_id = ? AND date = ? ORDER BY heure ASC;",
            (pediatre_id, date.isoformat()),
        )
        return [self._map_row(r) for r in rows]

    def get_by_parent(self, parent_id: int) -> list[RendezVous]:
        """Retourne les rendez-vous pris par un parent donné."""
        rows = self._db.fetch_all(
            "SELECT * FROM rendez_vous WHERE parent_id = ? ORDER BY date ASC, heure ASC;",
            (parent_id,),
        )
        return [self._map_row(r) for r in rows]

    def get_by_enfant(self, enfant_id: int) -> list[RendezVous]:
        """Retourne les rendez-vous concernant un enfant donné."""
        rows = self._db.fetch_all(
            "SELECT * FROM rendez_vous WHERE enfant_id = ? ORDER BY date ASC, heure ASC;",
            (enfant_id,),
        )
        return [self._map_row(r) for r in rows]

    def get_by_statut(self, statut: StatutRDV) -> list[RendezVous]:
        """Retourne les rendez-vous ayant un statut donné."""
        rows = self._db.fetch_all(
            "SELECT * FROM rendez_vous WHERE statut = ? ORDER BY date ASC, heure ASC;",
            (statut.value,),
        )
        return [self._map_row(r) for r in rows]

    def get_creneaux_libres(
        self,
        pediatre_id: int,
        date: datetime.date,
        debut: datetime.time = datetime.time(9, 0),
        fin: datetime.time = datetime.time(17, 0),
        duree: int = 30,
    ) -> list[datetime.time]:
        """Retourne les heures de début disponibles pour un pédiatre à une date donnée."""
        if duree <= 0:
            raise ValueError("La durée d'un créneau doit être strictement positive.")

        rows = self._db.fetch_all(
            "SELECT date, heure, duree_minutes FROM rendez_vous "
            "WHERE pediatre_id = ? AND date = ? AND statut != 'ANNULE' "
            "ORDER BY heure ASC;",
            (pediatre_id, date.isoformat()),
        )

        intervalles: list[tuple[datetime.datetime, datetime.datetime]] = []
        for row in rows:
            d = datetime.date.fromisoformat(str(row["date"]))
            h = datetime.time.fromisoformat(str(row["heure"]))
            rdv_debut = datetime.datetime.combine(d, h)
            rdv_fin = rdv_debut + datetime.timedelta(minutes=int(row["duree_minutes"]))
            intervalles.append((rdv_debut, rdv_fin))

        creneaux_libres: list[datetime.time] = []
        pas = datetime.timedelta(minutes=duree)
        curseur = datetime.datetime.combine(date, debut)
        limite_fin = datetime.datetime.combine(date, fin)

        while curseur + pas <= limite_fin:
            fin_creneau = curseur + pas
            est_occupe = any(
                curseur < rdv_fin and rdv_debut < fin_creneau
                for rdv_debut, rdv_fin in intervalles
            )
            if not est_occupe:
                creneaux_libres.append(curseur.time())
            curseur += pas

        return creneaux_libres
