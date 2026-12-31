import logging
import time

from flask import current_app
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

logger = logging.getLogger(__name__)

db = SQLAlchemy()

DB_UNAVAILABLE_MESSAGE = (
    "This feature is temporarily unavailable because the database is currently offline."
)
_DB_COOLDOWN_SECONDS = 15
_db_unavailable_until = {}


def _resolve_app(app=None):
    return app or current_app._get_current_object()


def is_db_configured(app=None):
    target = _resolve_app(app)
    return bool(target.config.get("SQLALCHEMY_DATABASE_URI")) and "sqlalchemy" in target.extensions


def mark_db_unavailable(app=None, seconds=_DB_COOLDOWN_SECONDS):
    target = _resolve_app(app)
    uri = target.config.get("SQLALCHEMY_DATABASE_URI")
    if uri:
        _db_unavailable_until[uri] = time.monotonic() + seconds


def mark_db_available(app=None):
    target = _resolve_app(app)
    uri = target.config.get("SQLALCHEMY_DATABASE_URI")
    if uri:
        _db_unavailable_until.pop(uri, None)


def is_db_in_cooldown(app=None):
    target = _resolve_app(app)
    uri = target.config.get("SQLALCHEMY_DATABASE_URI")
    if not uri:
        return True
    until = _db_unavailable_until.get(uri, 0.0)
    return time.monotonic() < until


def is_db_available(app=None, check_connection=True):
    target = _resolve_app(app)
    if not is_db_configured(target):
        return False

    if is_db_in_cooldown(target):
        return False

    if not check_connection:
        return True

    try:
        with target.app_context():
            with db.engine.connect() as conn:
                conn.execute(text("SELECT 1"))
        mark_db_available(target)
        return True
    except (SQLAlchemyError, Exception) as exc:
        mark_db_unavailable(target)
        logger.warning("Database connection check failed: %s", exc)
        return False


def get_db_status(app=None):
    target = _resolve_app(app)
    if not is_db_configured(target):
        return "disabled"
    return "connected" if is_db_available(target, check_connection=True) else "unavailable"


def safe_rollback(app=None):
    try:
        target = _resolve_app(app)
        if not is_db_configured(target):
            return
        db.session.rollback()
    except Exception:
        pass
