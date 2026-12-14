"""Routes HTML de l'espace Parent (dashboard, enfants, RDV, factures, notifications)."""

import datetime

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    url_for,
)

from exceptions import PaiementError
from models.consultation import Consultation
from models.enfant import Enfant
from models.facture import Facture
from web.security import csrf_required, login_required

parent_bp = Blueprint("parent", __name__)


def _require_owned_enfant(enfant_id: int) -> Enfant:
    """Charge un enfant et vérifie qu'il appartient au parent connecté."""
    services = current_app.extensions["clinique_services"]
    try:
        enfant = services["enfant"].get_enfant_by_id(enfant_id)
    except ValueError:
        abort(404)
    if enfant.parent is None or enfant.parent.id != g.current_parent.id:
        abort(403)
    return enfant


def _require_owned_consultation(consultation_id: int) -> Consultation:
    """Charge une consultation et vérifie que l'enfant appartient au parent connecté."""
    services = current_app.extensions["clinique_services"]
    try:
        consultation = services["consultation"].get_consultation_by_id(consultation_id)
    except ValueError:
        abort(404)
    if (
        consultation.enfant.parent is None
        or consultation.enfant.parent.id != g.current_parent.id
    ):
        abort(403)
    return consultation


def _require_owned_facture(facture_id: int) -> Facture:
    """Charge une facture et vérifie qu'elle concerne un enfant du parent connecté."""
    services = current_app.extensions["clinique_services"]
    try:
        facture = services["facturation"].get_facture_by_id(facture_id)
    except PaiementError:
        abort(404)
    cons = facture.consultation
    if (
        cons is None
        or cons.enfant.parent is None
        or cons.enfant.parent.id != g.current_parent.id
    ):
        abort(403)
    return facture


@parent_bp.route("/")
@login_required
def dashboard() -> object:
    """Tableau de bord parent : prochain RDV, actions rapides et notifications."""
    services = current_app.extensions["clinique_services"]
    rdv_service = services["rdv"]
    enfant_service = services["enfant"]
    notif_service = services["notification"]

    parent = g.current_parent
    a_venir = rdv_service.rdv_a_venir(parent)
    prochain_rdv = a_venir[0] if a_venir else None
    enfants = enfant_service.get_enfants_parent(parent.id)
    notifs = notif_service.get_for("PARENT", parent.id, limit=5)
    unread_count = notif_service.count_unread("PARENT", parent.id)

    return render_template(
        "parent/dashboard.html",
        prochain_rdv=prochain_rdv,
        nb_rdv_a_venir=len(a_venir),
        nb_enfants=len(enfants),
        notifs=notifs,
        unread_count=unread_count,
    )


@parent_bp.route("/enfants", methods=["GET", "POST"])
@login_required
def mes_enfants() -> object:
    """Liste les enfants du parent et gère l'ajout d'un nouvel enfant."""
    if request.method == "POST":
        return _handle_add_enfant()

    services = current_app.extensions["clinique_services"]
    enfants = services["enfant"].get_enfants_parent(g.current_parent.id)
    return render_template(
        "parent/mes_enfants.html",
        enfants=enfants,
        today_iso=datetime.date.today().isoformat(),
    )


@csrf_required
def _handle_add_enfant() -> object:
    """Valide et ajoute un enfant pour le parent connecté."""
    services = current_app.extensions["clinique_services"]
    nom = request.form.get("nom", "")
    prenom = request.form.get("prenom", "")
    dob_str = request.form.get("date_naissance", "")
    sexe = request.form.get("sexe", "M")
    allergies = [
        a.strip() for a in request.form.get("allergies", "").split(",") if a.strip()
    ]

    try:
        dob = datetime.date.fromisoformat(dob_str)
        services["enfant"].ajouter_enfant(
            parent=g.current_parent,
            nom=nom,
            prenom=prenom,
            date_naissance=dob,
            sexe=sexe,
            allergies=allergies,
        )
        flash(f"{prenom.strip()} {nom.strip()} a été inscrit(e).", "success")
    except ValueError as exc:
        flash(str(exc), "error")
    return redirect(url_for("parent.mes_enfants"))


@parent_bp.route("/enfants/<int:enfant_id>/modifier", methods=["POST"])
@login_required
@csrf_required
def modifier_enfant(enfant_id: int) -> object:
    """Met à jour un enfant appartenant au parent connecté."""
    _require_owned_enfant(enfant_id)
    services = current_app.extensions["clinique_services"]

    nom = request.form.get("nom", "")
    prenom = request.form.get("prenom", "")
    dob_str = request.form.get("date_naissance", "")
    sexe = request.form.get("sexe", "M")
    allergies = [
        a.strip() for a in request.form.get("allergies", "").split(",") if a.strip()
    ]

    try:
        dob = datetime.date.fromisoformat(dob_str)
        services["enfant"].modifier_enfant(
            enfant_id=enfant_id,
            nom=nom,
            prenom=prenom,
            date_naissance=dob,
            sexe=sexe,
            allergies=allergies,
        )
        flash("Informations de l'enfant mises à jour.", "success")
    except ValueError as exc:
        flash(str(exc), "error")
    return redirect(url_for("parent.mes_enfants"))


@parent_bp.route("/enfants/<int:enfant_id>/dossier")
@login_required
def dossier_medical(enfant_id: int) -> object:
    """Affiche en lecture seule le dossier médical et les consultations d'un enfant."""
    enfant = _require_owned_enfant(enfant_id)
    services = current_app.extensions["clinique_services"]
    consultations = services["consultation"].get_consultations_enfant(enfant.id)
    return render_template(
        "parent/dossier_medical.html",
        enfant=enfant,
        dossier=enfant.dossier_medical,
        consultations=consultations,
    )


@parent_bp.route("/consultations/<int:consultation_id>/compte-rendu")
@login_required
def compte_rendu(consultation_id: int) -> object:
    """Affiche le compte-rendu détaillé d'une consultation de l'enfant."""
    consultation = _require_owned_consultation(consultation_id)
    return render_template(
        "parent/compte_rendu.html",
        consultation=consultation,
        texte=consultation.generer_compte_rendu(),
    )


@parent_bp.route("/consultations/<int:consultation_id>/ordonnance")
@login_required
def ordonnance_imprimer(consultation_id: int) -> object:
    """Affiche l'ordonnance imprimable (@media print) d'une consultation."""
    consultation = _require_owned_consultation(consultation_id)
    if consultation.ordonnance is None:
        abort(404)
    return render_template(
        "parent/ordonnance_print.html",
        consultation=consultation,
        ordonnance=consultation.ordonnance,
    )


@parent_bp.route("/rdv/nouveau")
@login_required
def prendre_rdv() -> object:
    """Page de prise de rendez-vous en 5 étapes."""
    services = current_app.extensions["clinique_services"]
    enfants = services["enfant"].get_enfants_parent(g.current_parent.id)
    pediatres = services["auth"].get_pediatres()
    demain = (datetime.date.today() + datetime.timedelta(days=1)).isoformat()
    today_iso = datetime.date.today().isoformat()
    return render_template(
        "parent/prendre_rdv.html",
        enfants=enfants,
        pediatres=pediatres,
        default_date=demain,
        today_iso=today_iso,
    )


@parent_bp.route("/mes-rdv")
@login_required
def mes_rdv() -> object:
    """Affiche les rendez-vous à venir et l'historique avec annulation/reprogrammation."""
    services = current_app.extensions["clinique_services"]
    rdvs = services["rdv"].get_rdv_parent(g.current_parent.id)
    a_venir = [
        r
        for r in rdvs
        if r.statut.value in ("EN_ATTENTE", "CONFIRME") and not r.est_passe()
    ]
    historique = [r for r in rdvs if r not in a_venir]
    today_iso = datetime.date.today().isoformat()
    return render_template(
        "parent/mes_rdv.html",
        a_venir=a_venir,
        historique=historique,
        today_iso=today_iso,
    )


@parent_bp.route("/factures")
@login_required
def mes_factures() -> object:
    """Liste les factures des enfants du parent connecté (paiement en clinique)."""
    services = current_app.extensions["clinique_services"]
    factures = services["facturation"].get_factures_parent(g.current_parent.id)
    return render_template("parent/factures.html", factures=factures)


@parent_bp.route("/factures/<int:facture_id>/recu")
@login_required
def voir_recu(facture_id: int) -> object:
    """Affiche le reçu d'une facture réglée appartenant au parent."""
    facture = _require_owned_facture(facture_id)
    try:
        recu = facture.generer_recu()
    except PaiementError as exc:
        flash(str(exc), "warning")
        return redirect(url_for("parent.mes_factures"))
    return render_template("parent/recu.html", facture=facture, recu=recu)


@parent_bp.route("/notifications")
@login_required
def notifications() -> object:
    """Affiche toutes les notifications ciblées du parent."""
    services = current_app.extensions["clinique_services"]
    notif_service = services["notification"]
    notifs = notif_service.get_for("PARENT", g.current_parent.id, limit=50)
    unread_count = notif_service.count_unread("PARENT", g.current_parent.id)
    return render_template(
        "parent/notifications.html",
        notifications=notifs,
        unread_count=unread_count,
    )
