"""
Authentication routes: register, login, admin login, logout, dashboard.
"""
import logging
from urllib.parse import urlparse

from flask import Blueprint, current_app, flash, g, redirect, render_template, request, url_for

logger = logging.getLogger(__name__)

from auth.decorators import admin_required, guest_only, login_required
from auth.utils import get_session_user_dict, login_user, logout_user
from auth.validators import validate_login, validate_registration
from database.db import db
from database.models import ROLE_ADMIN, ROLE_CANDIDATE, User
from security import sanitize_text
from markupsafe import escape

auth_bp = Blueprint("auth", __name__)


def _safe_redirect_target(target: str | None, default_endpoint: str = "auth.dashboard"):
    """
    Prevent open redirects — only allow same-host relative paths.
    """
    if not target:
        return url_for(default_endpoint)
    parsed = urlparse(target)
    if parsed.netloc or not target.startswith("/"):
        return url_for(default_endpoint)
    return target


@auth_bp.route("/register", methods=["GET", "POST"])
@guest_only
def register():
    """Candidate registration with duplicate email prevention."""
    errors = {}
    form_data = {}

    if request.method == "POST":
        form_data = {
            "full_name": sanitize_text(request.form.get("full_name", ""), max_length=120),
            "email": sanitize_text(request.form.get("email", ""), max_length=255).lower(),
            "password": request.form.get("password", ""),
            "confirm_password": request.form.get("confirm_password", ""),
            "terms": request.form.get("terms"),
        }

        is_valid, errors = validate_registration(form_data)
        if is_valid:
            existing = User.query.filter_by(email=form_data["email"]).first()
            if existing:
                errors["email"] = "An account with this email already exists."
            else:
                user = User(
                    full_name=form_data["full_name"],
                    email=form_data["email"],
                    role=ROLE_CANDIDATE,
                )
                user.set_password(form_data["password"])
                db.session.add(user)
                db.session.commit()

                # Trigger admin notification
                try:
                    from email_service.utils import send_admin_alert_email
                    send_admin_alert_email(
                        event_name="New Candidate Registration",
                        event_details=(
                            "A new candidate has registered in the system.<br>"
                            f"<strong>Name:</strong> {escape(user.full_name)}<br>"
                            f"<strong>Email:</strong> {escape(user.email)}"
                        ),
                        action_url=url_for("admin.users", _external=True)
                    )
                except Exception as email_err:
                    logger.error("Failed to trigger registration admin alert: %s", email_err)

                flash("Registration successful! Please log in with your credentials.", "success")
                return redirect(url_for("auth.login"))

    return render_template(
        "register.html",
        page_title="Register",
        errors=errors,
        form_data=form_data,
    )


@auth_bp.route("/login", methods=["GET", "POST"])
@guest_only
def login():
    """Candidate login with remember-me support."""
    errors = {}
    form_data = {}

    if request.method == "POST":
        form_data = {
            "email": sanitize_text(request.form.get("email", ""), max_length=255).lower(),
            "password": request.form.get("password", ""),
            "remember": request.form.get("remember"),
        }

        is_valid, errors = validate_login(form_data)
        if is_valid:
            user = User.query.filter_by(email=form_data["email"]).first()
            if user is None or not user.check_password(form_data["password"]):
                flash("Invalid email or password. Please try again.", "danger")
            elif user.role == ROLE_ADMIN:
                flash("Please use the admin login page for administrator accounts.", "warning")
                return redirect(url_for("auth.admin_login"))
            else:
                remember = bool(form_data.get("remember"))
                login_user(user, remember=remember)
                flash(f"Welcome back, {user.full_name}!", "success")
                next_url = _safe_redirect_target(request.args.get("next") or request.form.get("next"))
                return redirect(next_url)

    return render_template(
        "login.html",
        page_title="Login",
        errors=errors,
        form_data=form_data,
        next_url=request.args.get("next", ""),
    )


@auth_bp.route("/admin/login", methods=["GET", "POST"])
@guest_only
def admin_login():
    """Administrator login — validates admin role after credentials."""
    errors = {}
    form_data = {}

    if request.method == "POST":
        form_data = {
            "email": sanitize_text(request.form.get("email", ""), max_length=255).lower(),
            "password": request.form.get("password", ""),
            "remember": request.form.get("remember"),
        }

        is_valid, errors = validate_login(form_data)
        if is_valid:
            user = User.query.filter_by(email=form_data["email"]).first()
            if user is None or not user.check_password(form_data["password"]):
                flash("Invalid email or password. Please try again.", "danger")
            elif user.role != ROLE_ADMIN:
                flash("This account does not have administrator privileges.", "danger")
            else:
                remember = bool(form_data.get("remember"))
                login_user(user, remember=remember)
                flash(f"Admin login successful. Welcome, {user.full_name}!", "success")
                next_url = _safe_redirect_target(request.args.get("next") or request.form.get("next"))
                return redirect(next_url)

    return render_template(
        "admin_login.html",
        page_title="Admin Login",
        errors=errors,
        form_data=form_data,
        next_url=request.args.get("next", ""),
    )


@auth_bp.route("/logout", methods=["POST"])
def logout():
    """End session and redirect home."""
    logout_user()
    flash("You have been logged out successfully.", "info")
    return redirect(url_for("index"))


@auth_bp.route("/dashboard")
@login_required
def dashboard():
    """Protected dashboard — candidates and admins see role-specific content."""
    user = g.current_user  # set by @login_required
    return render_template(
        "dashboard.html",
        page_title="Dashboard",
        user=user,
    )
