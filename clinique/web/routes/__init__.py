"""Blueprints de l'application web Flask."""

from web.routes.api import api_bp
from web.routes.auth import auth_bp
from web.routes.parent import parent_bp

__all__ = ["api_bp", "auth_bp", "parent_bp"]
