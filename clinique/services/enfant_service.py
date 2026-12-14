"""Service métier de gestion des enfants et de leurs dossiers médicaux."""

import datetime

from database.db import DatabaseManager, get_db
from models.dossier_medical import DossierMedical
from models.enfant import Enfant
from models.parent import Parent
from repositories.dossier_medical_repository import DossierMedicalRepository
from repositories.enfant_repository import EnfantRepository
from repositories.parent_repository import ParentRepository


class EnfantService:
    """Orchestre la création, modification, suppression et suivi médical des enfants."""

    def __init__(
        self,
        enfant_repo: EnfantRepository | None = None,
        dossier_repo: DossierMedicalRepository | None = None,
        parent_repo: ParentRepository | None = None,
        db: DatabaseManager | None = None,
    ) -> None:
        """Initialise le service avec les repositories SQLite nécessaires."""
        manager = db if db is not None else get_db()
        self._db = manager
        self._enfant_repo = (
            enfant_repo if enfant_repo is not None else EnfantRepository(manager)
        )
        self._dossier_repo = (
            dossier_repo if dossier_repo is not None else DossierMedicalRepository(manager)
        )
        self._parent_repo = (
            parent_repo if parent_repo is not None else ParentRepository(manager)
        )

    def inscrire_enfant(self, parent: Parent, enfant: Enfant) -> Enfant:
        """Enregistre un enfant, génère son dossier DM-XXXX et le rattache au parent."""
        with self._db.transaction(immediate=True):
            parent._attacher_enfant(enfant)
            self._enfant_repo.add(enfant)
        return enfant

    def ajouter_enfant(
        self,
        parent: Parent,
        nom: str,
        prenom: str,
        date_naissance: datetime.date,
        sexe: str,
        allergies: list[str] | None = None,
        antecedents: list[str] | None = None,
        vaccinations: list[str] | None = None,
    ) -> Enfant:
        """Crée un nouvel enfant (et son DossierMedical) et l'inscrit auprès du parent."""
        enfant = Enfant(
            nom=nom,
            prenom=prenom,
            date_naissance=date_naissance,
            sexe=sexe,
            allergies=allergies,
            parent=parent,
            antecedents=antecedents,
            vaccinations=vaccinations,
        )
        return self.inscrire_enfant(parent, enfant)

    def modifier_enfant(
        self,
        enfant_id: int,
        nom: str,
        prenom: str,
        date_naissance: datetime.date,
        sexe: str,
        allergies: list[str],
    ) -> Enfant:
        """Met à jour les informations personnelles et allergies d'un enfant."""
        with self._db.transaction(immediate=True):
            enfant = self.get_enfant_by_id(enfant_id)
            enfant.nom = nom
            enfant.prenom = prenom
            enfant.date_naissance = date_naissance
            enfant.sexe = sexe
            enfant.allergies = allergies
            return self._enfant_repo.update(enfant)

    def supprimer_enfant(self, enfant_id: int) -> bool:
        """Supprime un enfant (son dossier médical est supprimé en cascade ON DELETE CASCADE)."""
        with self._db.transaction(immediate=True):
            enfant = self._enfant_repo.get_by_id(enfant_id)
            if enfant is None:
                return False
            if enfant.parent is not None:
                enfant.parent.retirer_enfant(enfant)
            enfant.detruire_dossier()
            return self._enfant_repo.delete(enfant_id)

    def get_enfant_by_id(self, enfant_id: int) -> Enfant:
        """Retourne un enfant par ID ou lève ValueError s'il est introuvable."""
        enfant = self._enfant_repo.get_by_id(enfant_id)
        if enfant is None:
            raise ValueError(f"Enfant introuvable (id={enfant_id}).")
        return enfant

    def get_enfants_parent(self, parent_id: int) -> list[Enfant]:
        """Retourne la liste des enfants rattachés à un parent."""
        return self._enfant_repo.get_by_parent(parent_id)

    def get_tous_enfants(self) -> list[Enfant]:
        """Retourne tous les enfants inscrits à la clinique."""
        return self._enfant_repo.get_all()

    def ajouter_antecedent(self, enfant_id: int, antecedent: str) -> DossierMedical:
        """Ajoute un antécédent au dossier médical de l'enfant."""
        with self._db.transaction(immediate=True):
            enfant = self.get_enfant_by_id(enfant_id)
            dossier = enfant.dossier_medical
            dossier.add_antecedent(antecedent)
            return self._dossier_repo.update(dossier)

    def supprimer_antecedent(self, enfant_id: int, antecedent: str) -> DossierMedical:
        """Supprime un antécédent du dossier médical de l'enfant."""
        with self._db.transaction(immediate=True):
            enfant = self.get_enfant_by_id(enfant_id)
            dossier = enfant.dossier_medical
            dossier.remove_antecedent(antecedent)
            return self._dossier_repo.update(dossier)

    def ajouter_vaccination(self, enfant_id: int, vaccination: str) -> DossierMedical:
        """Ajoute une vaccination au dossier médical de l'enfant."""
        with self._db.transaction(immediate=True):
            enfant = self.get_enfant_by_id(enfant_id)
            dossier = enfant.dossier_medical
            dossier.add_vaccination(vaccination)
            return self._dossier_repo.update(dossier)
