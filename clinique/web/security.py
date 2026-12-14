"""Utilitaires de sécurité web : SECRET_KEY, CSRF, sessions et en-têtes HTTP."""

import hmac
import os
import secrets
from functools import wraps
from pathlib import Path
from typing import Any, Callable

from flask import (
    Response,
    abort,
    current_app,
    g,
    jsonify,
    redirect,
    request,
    session,
    url_for,
)


def load_or_create_secret_key(data_dir: Path) -> str:
    """Lit SECRET_KEY depuis l'environnement ou génère/stocke data/.secret."""
    env_key = os.environ.get("SECRET_KEY", "").strip()
    if env_key:
        return env_key

    data_dir.mkdir(parents=True, exist_ok=True)
    secret_file = data_dir / ".secret"
    if secret_file.exists():
        content = secret_file.read_text(encoding="utf-8").strip()
        if content:
            return content

    generated = secrets.token_hex(32)
    secret_file.write_text(generated, encoding="utf-8")
    return generated


def get_csrf_token() -> str:
    """Retourne le jeton CSRF de la session courante (en le créant si absent)."""
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return str(token)


def csrf_required(view: Callable[..., Any]) -> Callable[..., Any]:
    """Décorateur validant le jeton CSRF sur les requêtes POST/fetch."""

    @wraps(view)
    def wrapped(*args: Any, **kwargs: Any) -> Any:
        expected = session.get("_csrf_token")
        provided = (
            request.headers.get("X-CSRF-Token")
            or request.form.get("csrf_token")
            or ""
        )
        if not expected or not provided or not hmac.compare_digest(
            str(expected), str(provided)
        ):
            if request.path.startswith("/api/"):
                return (
                    jsonify(
                        {
                            "error": "csrf_invalide",
                            "message_fr": "Jeton de sécurité CSRF manquant ou invalide.",
                        }
                    ),
                    403,
                )
            abort(403, description="Jeton CSRF manquant ou invalide.")
        return view(*args, **kwargs)

    return wrapped


def login_required(view: Callable[..., Any]) -> Callable[..., Any]:
    """Décorateur garantissant qu'un parent authentifié est en session."""

    @wraps(view)
    def wrapped(*args: Any, **kwargs: Any) -> Any:
        parent_id = session.get("parent_id")
        services = current_app.extensions["clinique_services"]
        auth_service = services["auth"]

        parent = (
            auth_service.get_parent_by_id(int(parent_id))
            if parent_id is not None
            else None
        )
        if parent is None:
            session.pop("parent_id", None)
            session.pop("parent_name", None)
            if request.path.startswith("/api/"):
                return (
                    jsonify(
                        {
                            "error": "non_authentifie",
                            "message_fr": "Authentification requise.",
                        }
                    ),
                    401,
                )
            return redirect(url_for("auth.login"))

        g.current_parent = parent
        return view(*args, **kwargs)

    return wrapped


def apply_security_headers(response: Response) -> Response:
    """Ajoute les en-têtes HTTP de sécurité exigés sur chaque réponse."""
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Content-Security-Policy", "default-src 'self'")
    return response
