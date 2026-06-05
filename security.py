"""
Application-wide security helpers.

Provides CSRF protection, input normalization, safe string helpers,
and hardened response headers for the Flask app.
"""
from __future__ import annotations

import hmac
import logging
import re
import secrets
from typing import Iterable

from flask import abort, current_app, flash, jsonify, redirect, request, session, url_for

logger = logging.getLogger(__name__)

CSRF_SESSION_KEY = "_csrf_token"
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
CONTROL_CHAR_PATTERN = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
MULTISPACE_PATTERN = re.compile(r"\s+")
SECRET_TOKEN_PATTERN = re.compile(r"\bsk-[A-Za-z0-9]{16,}\b", re.IGNORECASE)


def generate_csrf_token() -> str:
    """Create or reuse the session CSRF token for the current user agent."""
    token = session.get(CSRF_SESSION_KEY)
    if not token:
        token = secrets.token_urlsafe(32)
        session[CSRF_SESSION_KEY] = token
    return token


def csrf_input() -> str:
    """Return a hidden input element for forms."""
    token = generate_csrf_token()
    return f'<input type="hidden" name="csrf_token" value="{token}">'


def _get_csrf_candidate() -> str:
    """Read a token from common form, header, or JSON locations."""
    return (
        request.form.get("csrf_token")
        or request.headers.get("X-CSRFToken")
        or request.headers.get("X-CSRF-Token")
        or (request.get_json(silent=True) or {}).get("csrf_token")
        or ""
    )


def validate_csrf_request() -> bool:
    """Validate unsafe requests against the session CSRF token."""
    if request.method not in UNSAFE_METHODS:
        return True

    endpoint = request.endpoint or ""
    if endpoint == "static":
        return True

    session_token = session.get(CSRF_SESSION_KEY)
    if not session_token:
        logger.warning("CSRF session token missing for %s %s", request.method, request.path)
        return False

    request_token = _get_csrf_candidate()
    if not request_token:
        logger.warning("CSRF token missing for %s %s", request.method, request.path)
        return False

    if not hmac.compare_digest(session_token, request_token):
        logger.warning("CSRF token mismatch for %s %s", request.method, request.path)
        return False

    return True


def sanitize_text(
    value,
    *,
    max_length: int = 255,
    allow_newlines: bool = False,
    collapse_whitespace: bool = True,
) -> str:
    """
    Normalize user-provided text for safe storage and search use.
    """
    text = "" if value is None else str(value)
    text = CONTROL_CHAR_PATTERN.sub("", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if not allow_newlines:
        text = text.replace("\n", " ").replace("\t", " ")
    text = text.strip()
    if collapse_whitespace:
        text = MULTISPACE_PATTERN.sub(" ", text)
    return text[:max_length]


def normalize_multiline_text(value, *, max_length: int = 6000) -> str:
    """Preserve line breaks while trimming obviously dangerous control bytes."""
    return sanitize_text(
        value,
        max_length=max_length,
        allow_newlines=True,
        collapse_whitespace=False,
    )


def limit_list_values(values: Iterable[str], *, max_items: int = 20, max_length: int = 120) -> list[str]:
    """Normalize and trim list-like input from users or AI responses."""
    cleaned: list[str] = []
    for raw in values:
        item = sanitize_text(raw, max_length=max_length)
        if item:
            cleaned.append(item)
        if len(cleaned) >= max_items:
            break
    return cleaned


def escape_like(value: str) -> str:
    """Escape wildcard characters for SQL LIKE / ILIKE patterns."""
    text = sanitize_text(value, max_length=200)
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def valid_choice(value: str, allowed: set[str], default: str) -> str:
    """Return a constrained choice from an allowlist."""
    candidate = sanitize_text(value, max_length=50)
    return candidate if candidate in allowed else default


def parse_int(value, *, default: int = 0, minimum: int | None = None, maximum: int | None = None) -> int:
    """Parse and clamp numeric user input."""
    try:
        parsed = int(str(value).strip())
    except Exception:
        return default

    if minimum is not None:
        parsed = max(minimum, parsed)
    if maximum is not None:
        parsed = min(maximum, parsed)
    return parsed


def parse_float(value, *, default: float = 0.0, minimum: float | None = None, maximum: float | None = None) -> float:
    """Parse and clamp floating-point user input."""
    try:
        parsed = float(str(value).strip())
    except Exception:
        return default

    if minimum is not None:
        parsed = max(minimum, parsed)
    if maximum is not None:
        parsed = min(maximum, parsed)
    return parsed


def redact_secrets(text: str) -> str:
    """Remove obvious API secret patterns before logging or storing prompts."""
    if not text:
        return ""
    return SECRET_TOKEN_PATTERN.sub("[REDACTED]", text)


def wants_json_response() -> bool:
    """Best-effort detection of JSON/AJAX callers for CSRF error handling."""
    return (
        request.headers.get("X-Requested-With") == "XMLHttpRequest"
        or request.accept_mimetypes.best_match(["application/json", "text/html"]) == "application/json"
    )


def build_csrf_error():
    """Return a response appropriate for the current request mode."""
    message = "Your session security token is missing or invalid. Please refresh and try again."
    if wants_json_response():
        return jsonify({"success": False, "message": message}), 403

    flash(message, "danger")
    return redirect(request.referrer or url_for("index"))


def register_security(app) -> None:
    """Register CSRF, hardened headers, and Jinja helpers."""
    app.jinja_env.globals["csrf_token"] = generate_csrf_token
    app.jinja_env.globals["csrf_input"] = csrf_input

    @app.before_request
    def _csrf_guard():
        if not validate_csrf_request():
            return build_csrf_error()

    @app.after_request
    def _security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        response.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
        response.headers.setdefault("X-Permitted-Cross-Domain-Policies", "none")
        if response.mimetype in {"text/html", "application/json"}:
            response.headers.setdefault("Cache-Control", "no-store")

        csp = (
            "default-src 'self'; "
            "base-uri 'self'; "
            "frame-ancestors 'none'; "
            "form-action 'self'; "
            "object-src 'none'; "
            "img-src 'self' data: blob:; "
            "font-src 'self' https://fonts.gstatic.com https://cdnjs.cloudflare.com data:; "
            "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://cdnjs.cloudflare.com https://fonts.googleapis.com; "
            "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://cdnjs.cloudflare.com; "
            "connect-src 'self';"
        )
        response.headers.setdefault("Content-Security-Policy", csp)
        return response
