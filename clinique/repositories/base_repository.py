"""Classe de base abstraite pour les repositories SQLite."""

from abc import ABC, abstractmethod
from typing import Generic, Protocol, TypeVar

from database.db import DatabaseManager, get_db


class HasId(Protocol):
    """Protocole pour les entités possédant un attribut id."""

    @property
    def id(self) -> int | None:
        """Retourne l'identifiant de l'entité."""
        ...

    @id.setter
    def id(self, value: int) -> None:
        """Définit l'identifiant de l'entité."""
        ...


T = TypeVar("T", bound=HasId)


class BaseRepository(ABC, Generic[T]):
    """Repository générique abstrait s'appuyant sur DatabaseManager (SQLite)."""

    def __init__(self, db: DatabaseManager | None = None) -> None:
        """Initialise le repository avec le gestionnaire de base de données."""
        self._db: DatabaseManager = db if db is not None else get_db()

    @abstractmethod
    def add(self, entity: T) -> T:
        """Insère une nouvelle entité en base et retourne l'entité avec son ID."""

    @abstractmethod
    def get_by_id(self, entity_id: int) -> T | None:
        """Recherche une entité par son identifiant."""

    @abstractmethod
    def get_all(self) -> list[T]:
        """Retourne toutes les entités enregistrées."""

    @abstractmethod
    def update(self, entity: T) -> T:
        """Met à jour une entité existante en base."""

    @abstractmethod
    def delete(self, entity_id: int) -> bool:
        """Supprime une entité par son identifiant."""

    def save(self, entity: T) -> T:
        """Enregistre une entité (add si nouvel ID, sinon update)."""
        if entity.id is None:
            return self.add(entity)
        return self.update(entity)
