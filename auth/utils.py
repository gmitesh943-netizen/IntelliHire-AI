"""
Session management utilities for authenticated users.
Centralizes login/logout and current-user resolution.
"""
from datetime import timedelta

from flask import current_app, session

from database.db import db
from database.models import User

# Session keys
SESSION_USER_ID = "user_id"
SESSION_USER_EMAIL = "user_email"
SESSION_USER_NAME = "user_name"
SESSION_USER_ROLE = "user_role"


def login_user(user: User, remember: bool = False) -> None:
    """
    Store user identity in Flask session.
    remember=True enables permanent session with configured lifetime.
    """
    session.clear()
    session[SESSION_USER_ID] = user.id
    session[SESSION_USER_EMAIL] = user.email
    session[SESSION_USER_NAME] = user.full_name
    session[SESSION_USER_ROLE] = user.role
    session.permanent = remember
    session.modified = True


def logout_user() -> None:
    """Clear all authentication data from the session."""
    session.clear()


def is_logged_in() -> bool:
    """Return True if session contains a valid user id."""
    from flask import has_request_context
    if not has_request_context():
        return False
    return SESSION_USER_ID in session and session[SESSION_USER_ID] is not None


def get_current_user() -> User | None:
    """Load User from database using session user_id, or None if not logged in."""
    if not is_logged_in():
        return None
    return db.session.get(User, session[SESSION_USER_ID])


def get_session_user_dict() -> dict | None:
    """Return lightweight user info from session (no DB hit) for templates."""
    if not is_logged_in():
        return None
    return {
        "id": session.get(SESSION_USER_ID),
        "email": session.get(SESSION_USER_EMAIL),
        "full_name": session.get(SESSION_USER_NAME),
        "role": session.get(SESSION_USER_ROLE),
    }


def configure_remember_me(app) -> None:
    """Set permanent session lifetime from app config."""
    lifetime = app.config.get("REMEMBER_COOKIE_DURATION", timedelta(days=14))
    app.permanent_session_lifetime = lifetime
