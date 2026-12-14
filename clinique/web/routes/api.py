"""API JSON sécurisée (session + CSRF) utilisée par les pages web parent."""

import datetime
from typing import Any

from flask import Blueprint, current_app, g, jsonify, request

from exceptions import (
    BaseDeDonneesVerrouilleeError,
    ConflitDeMiseAJourError,
    CreneauIndisponibleError,
    EnfantNonAutoriseError,
    RendezVousError,
    RendezVousIntrouvableError,
    TransitionInvalideError,
)
from models.rendez_vous import RendezVous
from web.security import csrf_required, login_required

api_bp = Blueprint("api", __name__, url_prefix="/api")


def _json_error(error: str, message_fr: str, status: int) -> tuple[Any, int]:
    """Formate une réponse d'erreur JSON homogène."""
    return jsonify({"error": error, "message_fr": message_fr}), status


def _serialize_rdv(rdv: RendezVous) -> dict[str, Any]:
    """Sérialise un rendez-vous pour les réponses JSON."""
    return {
        "id": rdv.id,
        "date": rdv.date.isoformat(),
        "date_fr": rdv.date.strftime("%d/%m/%Y"),
        "heure": rdv.heure.strftime("%H:%M"),
        "duree_minutes": rdv.duree_minutes,
        "motif": rdv.motif,
        "statut": rdv.statut.value,
        "enfant_id": rdv.enfant.id,
        "enfant_nom": rdv.enfant.get_nom_complet(),
        "pediatre_id": rdv.pediatre.id,
        "pediatre_nom": f"Dr. {rdv.pediatre.get_nom_complet()}",
        "version": rdv.version,
        "est_passe": rdv.est_passe(),
    }


@api_bp.route("/creneaux", methods=["GET"])
@login_required
def get_creneaux() -> Any:
    """Retourne les créneaux libres d'un pédiatre à une date donnée."""
    ped_raw = request.args.get("pediatre_id", "").strip()
    date_raw = request.args.get("date", "").strip()

    try:
        pediatre_id = int(ped_raw)
    except ValueError:
        return _json_error("parametre_invalide", "Identifiant de pédiatre invalide.", 400)

    try:
        date_cible = datetime.date.fromisoformat(date_raw)
    except ValueError:
        return _json_error(
            "date_invalide",
            "Format de date invalide (attendu : AAAA-MM-JJ).",
            400,
        )

    if date_cible < datetime.date.today():
        return _json_error(
            "date_passee",
            "Impossible de consulter ou réserver une date passée.",
            400,
        )

    services = current_app.extensions["clinique_services"]
    pediatres = {p.id: p for p in services["auth"].get_pediatres()}
    if pediatre_id not in pediatres:
        return _json_error("pediatre_introuvable", "Pédiatre introuvable.", 404)

    slots = services["rdv"].get_creneaux_libres(pediatre_id, date_cible)
    maintenant = datetime.datetime.now()
    slots = [
        s for s in slots if datetime.datetime.combine(date_cible, s) >= maintenant
    ]
    return jsonify({"creneaux": [s.strftime("%H:%M") for s in slots]}), 200


@api_bp.route("/mes-rdv", methods=["GET"])
@login_required
def get_mes_rdv() -> Any:
    """Retourne les rendez-vous à venir et l'historique du parent connecté."""
    services = current_app.extensions["clinique_services"]
    rdvs = services["rdv"].get_rdv_parent(g.current_parent.id)
    a_venir: list[dict[str, Any]] = []
    historique: list[dict[str, Any]] = []
    for r in rdvs:
        item = _serialize_rdv(r)
        if r.statut.value in ("EN_ATTENTE", "CONFIRME") and not r.est_passe():
            a_venir.append(item)
        else:
            historique.append(item)
    return jsonify({"a_venir": a_venir, "historique": historique}), 200


@api_bp.route("/rdv", methods=["POST"])
@login_required
@csrf_required
def create_rdv() -> Any:
    """Réserve un nouveau rendez-vous pour un enfant du parent connecté."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _json_error("requete_invalide", "Corps JSON requis.", 400)

    try:
        enfant_id = int(payload.get("enfant_id", 0))
        pediatre_id = int(payload.get("pediatre_id", 0))
    except (TypeError, ValueError):
        return _json_error("parametre_invalide", "Enfant ou pédiatre invalide.", 400)

    date_str = str(payload.get("date", "")).strip()
    heure_str = str(payload.get("heure", "")).strip()
    motif = str(payload.get("motif", "")).strip()

    try:
        date_rdv = datetime.date.fromisoformat(date_str)
        heure_rdv = datetime.time.fromisoformat(heure_str)
    except ValueError:
        return _json_error(
            "date_heure_invalide",
            "Date ou heure invalide (format AAAA-MM-JJ et HH:MM).",
            400,
        )

    services = current_app.extensions["clinique_services"]
    try:
        enfant = services["enfant"].get_enfant_by_id(enfant_id)
    except ValueError:
        return _json_error("enfant_introuvable", "Enfant introuvable.", 404)

    # Contrôle d'appartenance côté serveur
    if enfant.parent is None or enfant.parent.id != g.current_parent.id:
        return _json_error(
            "enfant_non_autorise",
            "Vous ne pouvez prendre rendez-vous que pour vos propres enfants.",
            403,
        )

    pediatres = {p.id: p for p in services["auth"].get_pediatres()}
    pediatre = pediatres.get(pediatre_id)
    if pediatre is None:
        return _json_error("pediatre_introuvable", "Pédiatre introuvable.", 404)

    try:
        rdv = services["rdv"].prendre_rdv(
            parent=g.current_parent,
            enfant=enfant,
            pediatre=pediatre,
            date=date_rdv,
            heure=heure_rdv,
            motif=motif,
            acteur_role="PARENT",
            acteur_id=g.current_parent.id,
        )
    except CreneauIndisponibleError as exc:
        return _json_error("creneau_indisponible", str(exc), 409)
    except EnfantNonAutoriseError as exc:
        return _json_error("enfant_non_autorise", str(exc), 403)
    except RendezVousError as exc:
        return _json_error("rdv_invalide", str(exc), 400)
    except BaseDeDonneesVerrouilleeError as exc:
        return _json_error("base_verrouillee", str(exc), 503)

    return jsonify({"rdv": _serialize_rdv(rdv)}), 201


@api_bp.route("/rdv/<int:rdv_id>/annuler", methods=["POST"])
@login_required
@csrf_required
def annuler_rdv(rdv_id: int) -> Any:
    """Annule un rendez-vous appartenant au parent connecté."""
    services = current_app.extensions["clinique_services"]
    try:
        rdv_existant = services["rdv"].get_rdv_by_id(rdv_id)
    except RendezVousIntrouvableError as exc:
        return _json_error("rdv_introuvable", str(exc), 404)

    if rdv_existant.parent.id != g.current_parent.id:
        return _json_error(
            "acces_refuse",
            "Vous n'êtes pas autorisé(e) à modifier ce rendez-vous.",
            403,
        )

    payload = request.get_json(silent=True) or {}
    expected_version = payload.get("version")
    if expected_version is not None:
        try:
            expected_version = int(expected_version)
        except (TypeError, ValueError):
            expected_version = None

    try:
        rdv = services["rdv"].annuler_rdv(
            rdv_id,
            expected_version=expected_version,
            acteur_role="PARENT",
            acteur_id=g.current_parent.id,
        )
    except (ConflitDeMiseAJourError, TransitionInvalideError) as exc:
        return _json_error("conflit_mise_a_jour", str(exc), 409)
    except RendezVousIntrouvableError as exc:
        return _json_error("rdv_introuvable", str(exc), 404)
    except RendezVousError as exc:
        return _json_error("rdv_invalide", str(exc), 400)
    except BaseDeDonneesVerrouilleeError as exc:
        return _json_error("base_verrouillee", str(exc), 503)

    return jsonify({"rdv": _serialize_rdv(rdv)}), 200


@api_bp.route("/rdv/<int:rdv_id>/reprogrammer", methods=["POST"])
@login_required
@csrf_required
def reprogrammer_rdv(rdv_id: int) -> Any:
    """Reprogramme un rendez-vous appartenant au parent connecté."""
    services = current_app.extensions["clinique_services"]
    try:
        rdv_existant = services["rdv"].get_rdv_by_id(rdv_id)
    except RendezVousIntrouvableError as exc:
        return _json_error("rdv_introuvable", str(exc), 404)

    if rdv_existant.parent.id != g.current_parent.id:
        return _json_error(
            "acces_refuse",
            "Vous n'êtes pas autorisé(e) à modifier ce rendez-vous.",
            403,
        )

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _json_error("requete_invalide", "Corps JSON requis.", 400)

    try:
        nouvelle_date = datetime.date.fromisoformat(str(payload.get("date", "")).strip())
        nouvelle_heure = datetime.time.fromisoformat(str(payload.get("heure", "")).strip())
    except ValueError:
        return _json_error(
            "date_heure_invalide",
            "Date ou heure invalide (format AAAA-MM-JJ et HH:MM).",
            400,
        )

    expected_version = payload.get("version")
    if expected_version is not None:
        try:
            expected_version = int(expected_version)
        except (TypeError, ValueError):
            expected_version = None

    try:
        rdv = services["rdv"].reprogrammer(
            rdv_id=rdv_id,
            nouvelle_date=nouvelle_date,
            nouvelle_heure=nouvelle_heure,
            expected_version=expected_version,
            acteur_role="PARENT",
            acteur_id=g.current_parent.id,
        )
    except (CreneauIndisponibleError, ConflitDeMiseAJourError, TransitionInvalideError) as exc:
        return _json_error("conflit_mise_a_jour", str(exc), 409)
    except RendezVousIntrouvableError as exc:
        return _json_error("rdv_introuvable", str(exc), 404)
    except RendezVousError as exc:
        return _json_error("rdv_invalide", str(exc), 400)
    except BaseDeDonneesVerrouilleeError as exc:
        return _json_error("base_verrouillee", str(exc), 503)

    return jsonify({"rdv": _serialize_rdv(rdv)}), 200


@api_bp.route("/notifications", methods=["GET"])
@login_required
def get_notifications() -> Any:
    """Retourne uniquement les notifications du parent connecté (session serveur)."""
    services = current_app.extensions["clinique_services"]
    notif_service = services["notification"]
    try:
        after_id = max(0, int(request.args.get("after_id", "0")))
    except ValueError:
        after_id = 0

    records = notif_service.get_for(
        role="PARENT",
        user_id=g.current_parent.id,
        after_id=after_id,
        limit=50,
    )
    unread_count = notif_service.count_unread("PARENT", g.current_parent.id)
    last_id = max((n.id for n in records), default=after_id)
    items = [
        {
            "id": n.id,
            "type": n.type,
            "message": n.message,
            "rdv_id": n.rdv_id,
            "created_at": n.created_at,
            "is_read": n.is_read,
        }
        for n in records
    ]
    return jsonify({"items": items, "unread_count": unread_count, "last_id": last_id}), 200


@api_bp.route("/notifications/<int:notif_id>/lu", methods=["POST"])
@login_required
@csrf_required
def mark_notification_lu(notif_id: int) -> Any:
    """Marque une notification comme lue si elle appartient au parent connecté."""
    services = current_app.extensions["clinique_services"]
    notif_service = services["notification"]
    ok = notif_service.mark_read(
        role="PARENT",
        user_id=g.current_parent.id,
        notification_id=notif_id,
    )
    if not ok:
        return _json_error("notification_introuvable", "Notification introuvable.", 404)
    unread_count = notif_service.count_unread("PARENT", g.current_parent.id)
    return jsonify({"ok": True, "id": notif_id, "unread_count": unread_count}), 200


@api_bp.route("/notifications/lu-tout", methods=["POST"])
@login_required
@csrf_required
def mark_all_notifications_lu() -> Any:
    """Marque toutes les notifications du parent connecté comme lues."""
    services = current_app.extensions["clinique_services"]
    notif_service = services["notification"]
    updated = notif_service.mark_all_read("PARENT", g.current_parent.id)
    return jsonify({"ok": True, "updated": updated, "unread_count": 0}), 200


@api_bp.route("/changes", methods=["GET"])
@login_required
def get_changes() -> Any:
    """Retourne un jeton léger de changement pour les données du parent connecté."""
    services = current_app.extensions["clinique_services"]
    notif_service = services["notification"]
    parent_id = g.current_parent.id
    token = notif_service.get_parent_change_token(parent_id)
    unread_count = notif_service.count_unread("PARENT", parent_id)
    return jsonify({"token": token, "unread_count": unread_count}), 200
