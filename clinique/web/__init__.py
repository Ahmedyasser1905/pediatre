"""Application factory Flask pour le portail web Parent."""

from pathlib import Path
from typing import Any

from flask import Flask, jsonify, render_template

from database.db import DatabaseManager, get_db
from database.migrations import apply_migrations
from main import create_services
from seed import seed_demo_data
from web.routes import api_bp, auth_bp, parent_bp
from web.security import apply_security_headers, get_csrf_token, load_or_create_secret_key


def create_app(
    db: DatabaseManager | None = None,
    test_config: dict[str, Any] | None = None,
) -> Flask:
    """Crée et configure l'application Flask partageant la base SQLite clinique."""
    app = Flask(
        __name__,
        template_folder="templates",
        static_folder="static",
    )

    manager = db if db is not None else get_db()
    apply_migrations(manager)
    if not (test_config and test_config.get("SKIP_SEED")):
        seed_demo_data(db=manager, force=False)

    data_dir = Path(manager.db_path).parent
    app.config["SECRET_KEY"] = load_or_create_secret_key(data_dir)
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["TEMPLATES_AUTO_RELOAD"] = True
    if test_config:
        app.config.update(test_config)

    (
        auth_service,
        rdv_service,
        enfant_service,
        consultation_service,
        facturation_service,
        notification_service,
    ) = create_services(manager)

    app.extensions["clinique_db"] = manager
    app.extensions["clinique_services"] = {
        "auth": auth_service,
        "rdv": rdv_service,
        "enfant": enfant_service,
        "consultation": consultation_service,
        "facturation": facturation_service,
        "notification": notification_service,
    }

    @app.context_processor
    def inject_globals() -> dict[str, Any]:
        """Injecte le jeton CSRF et les informations de session dans Jinja2."""
        from flask import g, session

        parent = getattr(g, "current_parent", None)
        unread = 0
        if parent is not None and parent.id is not None:
            unread = notification_service.count_unread("PARENT", parent.id)
        return {
            "csrf_token": get_csrf_token,
            "current_parent": parent,
            "session_parent_name": session.get("parent_name", ""),
            "unread_notifications_count": unread,
        }

    @app.after_request
    def set_headers(response: Any) -> Any:
        return apply_security_headers(response)

    @app.teardown_appcontext
    def close_thread_db(_exc: BaseException | None) -> None:
        manager.close_thread_connection()

    @app.errorhandler(403)
    def forbidden(err: Any) -> Any:
        from flask import request

        if request.path.startswith("/api/"):
            return (
                jsonify(
                    {
                        "error": "acces_refuse",
                        "message_fr": "Accès refusé.",
                    }
                ),
                403,
            )
        return render_template("auth/error.html", code=403, message="Accès refusé."), 403

    @app.errorhandler(404)
    def not_found(err: Any) -> Any:
        from flask import request

        if request.path.startswith("/api/"):
            return (
                jsonify(
                    {
                        "error": "introuvable",
                        "message_fr": "Ressource introuvable.",
                    }
                ),
                404,
            )
        return (
            render_template("auth/error.html", code=404, message="Page ou ressource introuvable."),
            404,
        )

    app.register_blueprint(auth_bp)
    app.register_blueprint(parent_bp)
    app.register_blueprint(api_bp)
    return app
