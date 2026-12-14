"""Service métier gérant la prise et le cycle de vie des rendez-vous."""

import datetime
from typing import Any

from database.db import DatabaseManager, get_db
from exceptions import (
    ConflitDeMiseAJourError,
    CreneauIndisponibleError,
    RendezVousError,
    RendezVousIntrouvableError,
    TransitionInvalideError,
)
from models.enfant import Enfant
from models.parent import Parent
from models.pediatre import Pediatre
from models.rendez_vous import RendezVous
from models.statut_rdv import StatutRDV
from repositories.rendez_vous_repository import RendezVousRepository
from services.notification_service import NotificationService


class RendezVousService:
    """Orchestre les RDV avec transactions BEGIN IMMEDIATE, verrouillage optimiste et notifications."""

    def __init__(
        self,
        rdv_repository: RendezVousRepository | None = None,
        notification_service: NotificationService | None = None,
        db: DatabaseManager | None = None,
    ) -> None:
        """Initialise le service avec son repository et le service de notifications."""
        manager = db if db is not None else get_db()
        self._db = manager
        self._rdv_repo: RendezVousRepository = (
            rdv_repository if rdv_repository is not None else RendezVousRepository(manager)
        )
        self._notif_service: NotificationService = (
            notification_service
            if notification_service is not None
            else NotificationService(db=manager)
        )

    def _get_rdv_or_raise(self, rdv_id: int) -> RendezVous:
        """Récupère un rendez-vous par son ID ou lève RendezVousIntrouvableError."""
        rdv = self._rdv_repo.get_by_id(rdv_id)
        if rdv is None:
            raise RendezVousIntrouvableError(
                f"Aucun rendez-vous trouvé avec l'identifiant {rdv_id}."
            )
        return rdv

    def get_rdv_by_id(self, rdv_id: int) -> RendezVous:
        """Retourne un rendez-vous par son identifiant ou lève RendezVousIntrouvableError."""
        return self._get_rdv_or_raise(rdv_id)

    def _get_rdvs_pediatre_pour_date(
        self,
        pediatre: Pediatre,
        date: datetime.date,
    ) -> list[RendezVous]:
        """Retourne les rendez-vous d'un pédiatre à une date donnée, triés par heure."""
        if pediatre.id is None:
            raise ValueError("Le pédiatre doit être enregistré en base.")
        return self._rdv_repo.get_by_pediatre(pediatre.id, date)

    def _verifier_disponibilite(
        self,
        pediatre: Pediatre,
        candidat: RendezVous,
        exclure_rdv_id: int | None = None,
    ) -> None:
        """Vérifie qu'aucun RDV actif du pédiatre ne chevauche le créneau candidat."""
        existants = self._get_rdvs_pediatre_pour_date(pediatre, candidat.date)
        for rdv in existants:
            if exclure_rdv_id is not None and rdv.id == exclure_rdv_id:
                continue
            if rdv.statut == StatutRDV.ANNULE:
                continue
            if candidat.chevauche(rdv):
                raise CreneauIndisponibleError(
                    f"Le pédiatre {pediatre.get_nom_complet()} a déjà un rendez-vous "
                    f"sur le créneau {rdv.heure.strftime('%H:%M')} le {rdv.date.isoformat()}."
                )

    def prendre_rdv(
        self,
        parent: Parent,
        enfant: Enfant,
        pediatre: Pediatre,
        date: datetime.date,
        heure: datetime.time,
        motif: str,
        duree_minutes: int = 30,
        emit_event: bool = True,
        acteur_role: str | None = None,
        acteur_id: int | None = None,
    ) -> RendezVous:
        """Crée, valide, vérifie les conflits sous BEGIN IMMEDIATE et notifie."""
        nouveau_rdv = RendezVous(
            date=date,
            heure=heure,
            motif=motif,
            parent=parent,
            pediatre=pediatre,
            enfant=enfant,
            duree_minutes=duree_minutes,
        )
        with self._db.transaction(immediate=True) as conn:
            self._verifier_disponibilite(pediatre, nouveau_rdv)
            self._rdv_repo.add(nouveau_rdv)
            if emit_event and acteur_role is not None:
                self._notif_service.notify(
                    conn=conn,
                    notif_type="RDV_CREE",
                    rdv=nouveau_rdv,
                    actor_role=acteur_role,
                    actor_id=acteur_id,
                )
        parent.ajouter_rendez_vous(nouveau_rdv)
        pediatre.ajouter_rendez_vous(nouveau_rdv)
        return nouveau_rdv

    def confirmer_rdv(
        self,
        rdv_id: int,
        expected_version: int | None = None,
        emit_event: bool = True,
        acteur_role: str | None = None,
        acteur_id: int | None = None,
    ) -> RendezVous:
        """Confirme un rendez-vous en attente avec verrouillage optimiste et notification."""
        with self._db.transaction(immediate=True) as conn:
            rdv = self._get_rdv_or_raise(rdv_id)
            if expected_version is not None and rdv.version != expected_version:
                raise ConflitDeMiseAJourError(
                    "Ce rendez-vous a été modifié par un autre utilisateur, la liste va être actualisée"
                )
            rdv.confirmer()
            self._rdv_repo.update(rdv)
            if emit_event and acteur_role is not None:
                self._notif_service.notify(
                    conn=conn,
                    notif_type="RDV_CONFIRME",
                    rdv=rdv,
                    actor_role=acteur_role,
                    actor_id=acteur_id,
                )
        return rdv

    def annuler_rdv(
        self,
        rdv_id: int,
        expected_version: int | None = None,
        emit_event: bool = True,
        acteur_role: str | None = None,
        acteur_id: int | None = None,
    ) -> RendezVous:
        """Annule un rendez-vous en attente ou confirmé avec verrouillage optimiste."""
        with self._db.transaction(immediate=True) as conn:
            rdv = self._get_rdv_or_raise(rdv_id)
            if expected_version is not None and rdv.version != expected_version:
                raise ConflitDeMiseAJourError(
                    "Ce rendez-vous a été modifié par un autre utilisateur, la liste va être actualisée"
                )
            rdv.annuler()
            self._rdv_repo.update(rdv)
            if emit_event and acteur_role is not None:
                self._notif_service.notify(
                    conn=conn,
                    notif_type="RDV_ANNULE",
                    rdv=rdv,
                    actor_role=acteur_role,
                    actor_id=acteur_id,
                )
        return rdv

    def terminer_rdv(
        self,
        rdv_id: int,
        expected_version: int | None = None,
        emit_event: bool = True,
        acteur_role: str | None = None,
        acteur_id: int | None = None,
    ) -> RendezVous:
        """Marque un rendez-vous confirmé comme terminé avec verrouillage optimiste."""
        with self._db.transaction(immediate=True) as conn:
            rdv = self._get_rdv_or_raise(rdv_id)
            if expected_version is not None and rdv.version != expected_version:
                raise ConflitDeMiseAJourError(
                    "Ce rendez-vous a été modifié par un autre utilisateur, la liste va être actualisée"
                )
            rdv.terminer()
            self._rdv_repo.update(rdv)
            if emit_event and acteur_role is not None:
                self._notif_service.notify(
                    conn=conn,
                    notif_type="RDV_TERMINE",
                    rdv=rdv,
                    actor_role=acteur_role,
                    actor_id=acteur_id,
                )
        return rdv

    def reprogrammer(
        self,
        rdv_id: int,
        nouvelle_date: datetime.date,
        nouvelle_heure: datetime.time,
        expected_version: int | None = None,
        emit_event: bool = True,
        acteur_role: str | None = None,
        acteur_id: int | None = None,
    ) -> RendezVous:
        """Reprogramme un rendez-vous actif sous BEGIN IMMEDIATE sans conflit."""
        with self._db.transaction(immediate=True) as conn:
            rdv = self._get_rdv_or_raise(rdv_id)
            if expected_version is not None and rdv.version != expected_version:
                raise ConflitDeMiseAJourError(
                    "Ce rendez-vous a été modifié par un autre utilisateur, la liste va être actualisée"
                )
            if rdv.statut in (StatutRDV.ANNULE, StatutRDV.TERMINE):
                raise TransitionInvalideError(
                    f"Impossible de reprogrammer un rendez-vous au statut {rdv.statut.value}."
                )
            if datetime.datetime.combine(nouvelle_date, nouvelle_heure) < datetime.datetime.now():
                raise RendezVousError(
                    "La nouvelle date et heure ne peuvent pas être dans le passé."
                )

            candidat = RendezVous(
                date=nouvelle_date,
                heure=nouvelle_heure,
                motif=rdv.motif,
                parent=rdv.parent,
                pediatre=rdv.pediatre,
                enfant=rdv.enfant,
                duree_minutes=rdv.duree_minutes,
            )
            self._verifier_disponibilite(rdv.pediatre, candidat, exclure_rdv_id=rdv.id)
            rdv.reprogrammer(nouvelle_date, nouvelle_heure)
            self._rdv_repo.update(rdv)
            if emit_event and acteur_role is not None:
                self._notif_service.notify(
                    conn=conn,
                    notif_type="RDV_REPROGRAMME",
                    rdv=rdv,
                    actor_role=acteur_role,
                    actor_id=acteur_id,
                )
        return rdv

    def planning_du_jour(
        self,
        pediatre: Pediatre,
        date: datetime.date,
    ) -> list[RendezVous]:
        """Retourne les rendez-vous actifs d'un pédiatre pour une date, triés par heure."""
        return [
            rdv
            for rdv in self._get_rdvs_pediatre_pour_date(pediatre, date)
            if rdv.statut != StatutRDV.ANNULE
        ]

    def rdv_confirmes_du_jour(
        self,
        pediatre: Pediatre,
        date: datetime.date | None = None,
    ) -> list[RendezVous]:
        """Retourne les rendez-vous confirmés d'un pédiatre pour la date cible."""
        cible = date if date is not None else datetime.date.today()
        return [
            rdv
            for rdv in self._get_rdvs_pediatre_pour_date(pediatre, cible)
            if rdv.statut == StatutRDV.CONFIRME
        ]

    def rdv_a_venir(self, parent: Parent) -> list[RendezVous]:
        """Retourne les rendez-vous à venir (non annulés, non terminés) d'un parent."""
        if parent.id is None:
            return []
        rdvs = self._rdv_repo.get_by_parent(parent.id)
        return [
            r
            for r in rdvs
            if r.statut in (StatutRDV.EN_ATTENTE, StatutRDV.CONFIRME) and not r.est_passe()
        ]

    def get_rdv_parent(self, parent_id: int) -> list[RendezVous]:
        """Retourne tous les rendez-vous d'un parent."""
        return self._rdv_repo.get_by_parent(parent_id)

    def get_tous_rdv(self) -> list[RendezVous]:
        """Retourne tous les rendez-vous triés par date et heure."""
        return self._rdv_repo.get_all()

    def get_creneaux_libres(
        self,
        pediatre_id: int,
        date: datetime.date,
        debut: datetime.time = datetime.time(9, 0),
        fin: datetime.time = datetime.time(17, 0),
        duree: int = 30,
    ) -> list[datetime.time]:
        """Retourne les créneaux disponibles d'un pédiatre à une date donnée."""
        return self._rdv_repo.get_creneaux_libres(
            pediatre_id=pediatre_id,
            date=date,
            debut=debut,
            fin=fin,
            duree=duree,
        )

    def rechercher_rdv(
        self,
        statut: StatutRDV | None = None,
        pediatre_id: int | None = None,
        date_debut: datetime.date | None = None,
        date_fin: datetime.date | None = None,
        recherche: str = "",
    ) -> list[RendezVous]:
        """Filtre les rendez-vous par statut, pédiatre, plage de dates et mot-clé."""
        terme = recherche.strip().lower()
        resultats: list[RendezVous] = []
        for rdv in self.get_tous_rdv():
            if statut is not None and rdv.statut != statut:
                continue
            if pediatre_id is not None and rdv.pediatre.id != pediatre_id:
                continue
            if date_debut is not None and rdv.date < date_debut:
                continue
            if date_fin is not None and rdv.date > date_fin:
                continue
            if terme:
                cible = " ".join(
                    [
                        rdv.enfant.get_nom_complet(),
                        rdv.parent.get_nom_complet(),
                        rdv.pediatre.get_nom_complet(),
                        rdv.motif,
                    ]
                ).lower()
                if terme not in cible:
                    continue
            resultats.append(rdv)
        return resultats

    def statistiques(self) -> dict[str, Any]:
        """Calcule les compteurs de rendez-vous par statut, par pédiatre et du jour."""
        tous = self._rdv_repo.get_all()
        aujourd_hui = datetime.date.today()
        par_statut: dict[str, int] = {statut.value: 0 for statut in StatutRDV}
        par_pediatre: dict[str, int] = {}
        rdv_aujourd_hui = 0

        for rdv in tous:
            par_statut[rdv.statut.value] += 1
            nom_ped = rdv.pediatre.get_nom_complet()
            par_pediatre[nom_ped] = par_pediatre.get(nom_ped, 0) + 1
            if rdv.date == aujourd_hui and rdv.statut != StatutRDV.ANNULE:
                rdv_aujourd_hui += 1

        return {
            "total": len(tous),
            "aujourd_hui": rdv_aujourd_hui,
            "par_statut": par_statut,
            "par_pediatre": par_pediatre,
        }
