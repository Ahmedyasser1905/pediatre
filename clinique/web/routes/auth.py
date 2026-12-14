"""Routes d'authentification web pour les parents (login, register, logout, mot de passe)."""

import secrets

from flask import (
    Blueprint,
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from exceptions import AuthentificationError
from web.security import csrf_required, login_required

auth_bp = Blueprint("auth", __name__)


def _client_ip() -> str:
    """Retourne l'adresse IP du client pour le rate limiting."""
    return request.remote_addr or "127.0.0.1"


@auth_bp.route("/login", methods=["GET", "POST"])
def login() -> object:
    """Page de connexion parent par email et mot de passe."""
    if session.get("parent_id"):
        return redirect(url_for("parent.dashboard"))

    if request.method == "POST":
        return _handle_login_post()
    return render_template("auth/login.html")


@csrf_required
def _handle_login_post() -> object:
    """Valide le formulaire de connexion avec CSRF et rate limiting."""
    services = current_app.extensions["clinique_services"]
    auth_service = services["auth"]
    email = request.form.get("email", "")
    password = request.form.get("password", "")

    try:
        parent = auth_service.authenticate_parent(
            email=email,
            password=password,
            ip_address=_client_ip(),
        )
    except AuthentificationError as exc:
        flash(str(exc), "error")
        return render_template("auth/login.html", email=email), 401

    # Régénérer le jeton CSRF à la connexion
    session["parent_id"] = parent.id
    session["parent_name"] = parent.get_nom_complet()
    session["_csrf_token"] = secrets.token_urlsafe(32)

    if parent.must_change_password:
        flash("Veuillez modifier votre mot de passe temporaire.", "warning")
        return redirect(url_for("auth.change_password"))
    return redirect(url_for("parent.dashboard"))


@auth_bp.route("/register", methods=["GET", "POST"])
def register() -> object:
    """Page d'inscription d'un nouveau compte parent."""
    if session.get("parent_id"):
        return redirect(url_for("parent.dashboard"))

    if request.method == "POST":
        return _handle_register_post()
    return render_template("auth/register.html")


@csrf_required
def _handle_register_post() -> object:
    """Crée un compte parent haché et ouvre la session."""
    services = current_app.extensions["clinique_services"]
    auth_service = services["auth"]
    form_data = {
        "nom": request.form.get("nom", ""),
        "prenom": request.form.get("prenom", ""),
        "telephone": request.form.get("telephone", ""),
        "email": request.form.get("email", ""),
        "adresse": request.form.get("adresse", ""),
    }
    password = request.form.get("password", "")
    password_confirm = request.form.get("password_confirm", "")

    if password != password_confirm:
        flash("Les deux mots de passe ne correspondent pas.", "error")
        return render_template("auth/register.html", **form_data), 400

    try:
        parent = auth_service.register_parent(
            nom=form_data["nom"],
            prenom=form_data["prenom"],
            telephone=form_data["telephone"],
            email=form_data["email"],
            adresse=form_data["adresse"],
            password=password,
        )
    except AuthentificationError as exc:
        flash(str(exc), "error")
        return render_template("auth/register.html", **form_data), 400

    session["parent_id"] = parent.id
    session["parent_name"] = parent.get_nom_complet()
    session["_csrf_token"] = secrets.token_urlsafe(32)
    flash("Compte créé avec succès ! Bienvenue sur le portail parent.", "success")
    return redirect(url_for("parent.dashboard"))


@auth_bp.route("/logout", methods=["POST"])
@login_required
@csrf_required
def logout() -> object:
    """Déconnecte le parent et détruit sa session."""
    session.clear()
    flash("Vous avez été déconnecté(e).", "info")
    return redirect(url_for("auth.login"))


@auth_bp.route("/mot-de-passe", methods=["GET", "POST"])
@login_required
def change_password() -> object:
    """Page de modification du mot de passe parent."""
    if request.method == "POST":
        return _handle_change_password_post()
    return render_template("auth/change_password.html")


@csrf_required
def _handle_change_password_post() -> object:
    """Vérifie l'ancien mot de passe et enregistre le nouveau."""
    services = current_app.extensions["clinique_services"]
    auth_service = services["auth"]
    old_pwd = request.form.get("old_password", "")
    new_pwd = request.form.get("new_password", "")
    confirm_pwd = request.form.get("confirm_password", "")

    if new_pwd != confirm_pwd:
        flash("La confirmation du nouveau mot de passe ne correspond pas.", "error")
        return render_template("auth/change_password.html"), 400

    try:
        auth_service.change_parent_password(
            parent_id=g.current_parent.id,
            old_password=old_pwd,
            new_password=new_pwd,
        )
    except AuthentificationError as exc:
        flash(str(exc), "error")
        return render_template("auth/change_password.html"), 400

    flash("Mot de passe mis à jour avec succès.", "success")
    return redirect(url_for("parent.dashboard"))
