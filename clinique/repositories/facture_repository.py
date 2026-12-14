"""Repository SQLite pour l'entité Facture et la table paiements."""

import datetime
import json
import sqlite3

from exceptions import ConflitDeMiseAJourError, PaiementError
from models.facture import Facture
from models.paiement.paiement_assurance import PaiementAssurance
from models.paiement.paiement_carte import PaiementCarte
from models.paiement.paiement_especes import PaiementEspeces
from models.paiement.strategie_paiement import StrategiePaiement
from models.statut_facture import StatutFacture
from repositories.base_repository import BaseRepository


class FactureRepository(BaseRepository[Facture]):
    """Repository SQL gérant les factures et paiements avec verrouillage optimiste."""

    def _map_strategie(self, facture_id: int) -> StrategiePaiement | None:
        """Reconstruit la stratégie de paiement depuis la table paiements."""
        row = self._db.fetch_one(
            "SELECT * FROM paiements WHERE facture_id = ?;",
            (facture_id,),
        )
        if row is None:
            return None
        mode = str(row["mode"])
        meta = json.loads(row["metadata"]) if row["metadata"] else {}
        if mode == "ESPECES":
            return PaiementEspeces(montant_recu=meta.get("montant_recu"))
        if mode == "CARTE":
            return PaiementCarte(
                numero_carte=str(meta.get("numero_carte", "0000000000000000")),
                titulaire=str(meta.get("titulaire", "")),
            )
        if mode == "ASSURANCE":
            return PaiementAssurance(
                numero_assurance=str(meta.get("numero_assurance", "ASSUR-0000")),
                taux_couverture=float(meta.get("taux_couverture", 80.0)),
                organisme=str(meta.get("organisme", "Assurance Santé")),
            )
        return None

    def _map_row(self, row: sqlite3.Row) -> Facture:
        """Transforme une ligne SQLite en objet Facture avec stratégie et lazy loader."""
        facture_id = int(row["id"])
        consultation_id = int(row["consultation_id"])
        date_paiement = (
            datetime.datetime.fromisoformat(str(row["date_paiement"]))
            if row["date_paiement"]
            else None
        )
        strategie = self._map_strategie(facture_id)
        facture = Facture(
            id=facture_id,
            numero=str(row["numero"]),
            montant=float(row["montant"]),
            statut=StatutFacture(str(row["statut"])),
            strategie_paiement=strategie,
            date_emission=datetime.date.fromisoformat(str(row["date_emission"])),
            date_paiement=date_paiement,
            details_paiement=str(row["details_paiement"] or ""),
            version=int(row["version"]),
            updated_at=datetime.datetime.fromisoformat(str(row["updated_at"])),
        )
        db = self._db

        def load_consultation():
            from repositories.consultation_repository import ConsultationRepository

            return ConsultationRepository(db).get_by_id(consultation_id)

        facture.set_consultation_loader(load_consultation)
        return facture

    def add(self, entity: Facture) -> Facture:
        """Insère une facture liée à sa consultation (numéro F-AAAA-XXXX atomique)."""
        if entity.consultation is None or entity.consultation.id is None:
            raise PaiementError("La facture doit être rattachée à une consultation enregistrée.")
        return self.add_for_consultation(entity, entity.consultation.id)

    def add_for_consultation(
        self,
        entity: Facture,
        consultation_id: int,
    ) -> Facture:
        """Insère une facture pour une consultation (UNIQUE consultation_id)."""
        now_iso = datetime.datetime.now().isoformat()
        with self._db.transaction(immediate=True) as conn:
            if not entity.numero:
                year = entity.date_emission.year
                seq = self._db.next_sequence(f"facture_{year}")
                entity.numero = f"F-{year}-{seq:04d}"
            try:
                cur = self._db._exec_with_retry(
                    conn,
                    "INSERT INTO factures ("
                    "consultation_id, numero, montant, statut, date_emission, "
                    "date_paiement, details_paiement, version, updated_at"
                    ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);",
                    (
                        consultation_id,
                        entity.numero,
                        entity.montant,
                        entity.statut.value,
                        entity.date_emission.isoformat(),
                        entity.date_paiement.isoformat() if entity.date_paiement else None,
                        entity.details_paiement,
                        entity.version,
                        now_iso,
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise PaiementError(
                    "Une facture existe déjà pour cette consultation."
                ) from exc
            entity.id = int(cur.lastrowid)
            entity.updated_at = datetime.datetime.fromisoformat(now_iso)
        return entity

    def get_by_id(self, entity_id: int) -> Facture | None:
        """Recherche une facture par son identifiant."""
        row = self._db.fetch_one(
            "SELECT * FROM factures WHERE id = ?;",
            (entity_id,),
        )
        return self._map_row(row) if row is not None else None

    def get_by_consultation_id(self, consultation_id: int) -> Facture | None:
        """Recherche la facture associée à une consultation."""
        row = self._db.fetch_one(
            "SELECT * FROM factures WHERE consultation_id = ?;",
            (consultation_id,),
        )
        return self._map_row(row) if row is not None else None

    def get_all(self) -> list[Facture]:
        """Retourne toutes les factures enregistrées."""
        rows = self._db.fetch_all("SELECT * FROM factures ORDER BY id DESC;")
        return [self._map_row(r) for r in rows]

    def get_by_statut(self, statut: StatutFacture) -> list[Facture]:
        """Retourne les factures correspondant à un statut donné."""
        rows = self._db.fetch_all(
            "SELECT * FROM factures WHERE statut = ? ORDER BY id DESC;",
            (statut.value,),
        )
        return [self._map_row(r) for r in rows]

    def get_by_parent(self, parent_id: int) -> list[Facture]:
        """Retourne toutes les factures des enfants d'un parent donné."""
        rows = self._db.fetch_all(
            "SELECT f.* FROM factures f "
            "JOIN consultations c ON c.id = f.consultation_id "
            "JOIN enfants e ON e.id = c.enfant_id "
            "WHERE e.parent_id = ? "
            "ORDER BY f.id DESC;",
            (parent_id,),
        )
        return [self._map_row(r) for r in rows]

    def update(self, entity: Facture) -> Facture:
        """Met à jour une facture avec verrouillage optimiste (version)."""
        if entity.id is None:
            return self.add(entity)
        now_iso = datetime.datetime.now().isoformat()
        with self._db.transaction(immediate=True) as conn:
            cur = self._db._exec_with_retry(
                conn,
                "UPDATE factures SET montant = ?, statut = ?, date_paiement = ?, "
                "details_paiement = ?, version = version + 1, updated_at = ? "
                "WHERE id = ? AND version = ?;",
                (
                    entity.montant,
                    entity.statut.value,
                    entity.date_paiement.isoformat() if entity.date_paiement else None,
                    entity.details_paiement,
                    now_iso,
                    entity.id,
                    entity.version,
                ),
            )
            if cur.rowcount == 0:
                exists = self._db.fetch_one(
                    "SELECT 1 FROM factures WHERE id = ?;", (entity.id,)
                )
                if exists is None:
                    raise PaiementError(f"Facture introuvable (id={entity.id}).")
                raise ConflitDeMiseAJourError(
                    "Cette facture a été modifiée par un autre utilisateur, la liste va être actualisée"
                )
            entity.version += 1
            entity.updated_at = datetime.datetime.fromisoformat(now_iso)
        return entity

    def save_paiement(self, facture: Facture, strategie: StrategiePaiement) -> None:
        """Enregistre la trace du paiement dans la table paiements."""
        if facture.id is None:
            raise PaiementError("La facture doit être enregistrée avant le paiement.")

        if isinstance(strategie, PaiementEspeces):
            mode = "ESPECES"
            meta = {"montant_recu": strategie.montant_recu}
        elif isinstance(strategie, PaiementCarte):
            mode = "CARTE"
            # On ne conserve que le format masqué + derniers chiffres reconstituables
            chiffres = "000000000000" + strategie.numero_masque[-4:]
            meta = {
                "numero_carte": chiffres,
                "numero_masque": strategie.numero_masque,
                "titulaire": strategie.titulaire,
            }
        elif isinstance(strategie, PaiementAssurance):
            mode = "ASSURANCE"
            meta = {
                "numero_assurance": strategie.numero_assurance,
                "taux_couverture": strategie.taux_couverture,
                "organisme": strategie.organisme,
            }
        else:
            raise PaiementError("Stratégie de paiement non supportée.")

        with self._db.transaction(immediate=True) as conn:
            try:
                self._db._exec_with_retry(
                    conn,
                    "INSERT INTO paiements (facture_id, mode, montant, metadata, details) "
                    "VALUES (?, ?, ?, ?, ?);",
                    (
                        facture.id,
                        mode,
                        facture.montant,
                        json.dumps(meta, ensure_ascii=False),
                        facture.details_paiement,
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise PaiementError(
                    f"La facture {facture.numero} a déjà été réglée."
                ) from exc

    def delete(self, entity_id: int) -> bool:
        """Supprime une facture par son identifiant."""
        with self._db.transaction(immediate=True) as conn:
            cur = self._db._exec_with_retry(
                conn,
                "DELETE FROM factures WHERE id = ?;",
                (entity_id,),
            )
            return cur.rowcount > 0
