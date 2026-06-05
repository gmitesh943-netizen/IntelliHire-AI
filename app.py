"""
IntelliHire AI - Main Flask application entry point.
AI-powered recruitment platform with modular route registration.
"""
import logging
import os
import sys

from flask import Flask, g, render_template, request

from auth import auth_bp
from auth.utils import configure_remember_me, get_current_user, get_session_user_dict
from config import Config
from database.db import DatabaseConnectionError, init_database
from extensions import mail
from security import register_security
from resume_parser.routes import parser_bp
from uploads import uploads_bp
from recommendation.routes import recommendation_bp
from candidate_ranking.routes import candidate_ranking_bp
from admin import admin_bp
from interview import interview_bp
from chatbot import chatbot_bp
from skill_gap import skill_gap_bp

logger = logging.getLogger(__name__)


def create_app(config_class=Config):
    """
    Application factory pattern for modular Flask setup.
    Allows testing and extension without global state issues.
    """
    app = Flask(__name__)
    app.config.from_object(config_class)

    # ── Structured Logging ───────────────────────────────────────────────────
    log_level = logging.DEBUG if app.config.get("DEBUG") else logging.INFO
    logging.basicConfig(
        stream=sys.stdout,
        level=log_level,
        format="[%(asctime)s] %(levelname)s in %(module)s: %(message)s",
        force=True,
    )
    # Suppress noisy third-party loggers in production
    if not app.config.get("DEBUG"):
        logging.getLogger("werkzeug").setLevel(logging.WARNING)
        logging.getLogger("urllib3").setLevel(logging.WARNING)
        logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)

    # ── Directory Setup ──────────────────────────────────────────────────────
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    os.makedirs(os.path.join(os.path.dirname(__file__), "database"), exist_ok=True)

    configure_remember_me(app)
    register_security(app)

    # Initialize Mail extension
    mail.init_app(app)

    # Initialize MySQL/SQLite, SQLAlchemy, Flask-Migrate, and seed data
    try:
        init_database(app, create_tables=True, seed=True)
    except DatabaseConnectionError as exc:
        if app.config.get("REQUIRE_DATABASE"):
            raise
        logger.warning("Database unavailable (app running degraded): %s", exc)

    # Register blueprints and hooks
    app.register_blueprint(auth_bp)
    app.register_blueprint(uploads_bp)
    app.register_blueprint(parser_bp)
    app.register_blueprint(recommendation_bp)
    app.register_blueprint(candidate_ranking_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(interview_bp)
    app.register_blueprint(chatbot_bp)
    app.register_blueprint(skill_gap_bp)
    register_routes(app)
    register_auth_middleware(app)
    register_error_handlers(app)
    register_context_processors(app)

    return app


def register_routes(app):
    """Register public (non-auth blueprint) URL routes."""

    @app.route("/")
    def index():
        """Homepage with hero, features, about, and statistics."""
        return render_template("index.html", page_title="Home")

def register_auth_middleware(app):
    """
    Authentication middleware — loads current user on every request.
    Makes user available via flask.g and templates without extra queries when possible.
    """

    @app.before_request
    def load_logged_in_user():
        g.current_user = get_current_user()
        g.session_user = get_session_user_dict()


def register_error_handlers(app):
    """Custom HTTP error pages."""

    @app.errorhandler(404)
    def not_found(error):
        return render_template("index.html", page_title="Not Found"), 404

    @app.errorhandler(403)
    def forbidden(error):
        from flask import flash, redirect, url_for

        flash("You do not have permission to perform that action.", "danger")
        return redirect(url_for("auth.login")), 403

    @app.errorhandler(DatabaseConnectionError)
    def database_unavailable(error):
        from flask import flash, redirect, url_for

        flash("Database connection error. Please try again later.", "danger")
        logger.error("DatabaseConnectionError: %s", error)
        return redirect(url_for("index")), 503

    @app.errorhandler(413)
    def request_entity_too_large(error):
        from flask import flash, redirect, url_for

        flash("File is too large. Maximum allowed size is 16 MB.", "danger")
        return redirect(url_for("uploads.upload")), 413


def register_context_processors(app):
    """Inject global template variables."""

    @app.context_processor
    def inject_globals():
        return {
            "app_name": "IntelliHire AI",
            "current_year": 2026,
            "current_user": get_session_user_dict(),
        }


# Application instance for `flask run` and direct execution
app = create_app()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=app.config["DEBUG"])
