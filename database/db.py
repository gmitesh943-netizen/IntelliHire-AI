"""
SQLAlchemy and Flask-Migrate setup for IntelliHire AI.
Provides db instance, migration support, connection testing, and initialization.
"""
import logging

from flask import Flask
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import text
from sqlalchemy.exc import OperationalError, SQLAlchemyError

from database.config import DatabaseConfig

logger = logging.getLogger(__name__)

# ORM and migration extensions — initialized via init_database(app)
db = SQLAlchemy()
migrate = Migrate()


class DatabaseConnectionError(Exception):
    """Raised when the application cannot connect to the database."""


def test_connection(app: Flask | None = None) -> tuple[bool, str]:
    """
    Verify database connectivity by executing SELECT 1.
    Returns (success, message).
    """
    try:
        if app is not None:
            with app.app_context():
                db.session.execute(text("SELECT 1"))
                db.session.commit()
        else:
            db.session.execute(text("SELECT 1"))
            db.session.commit()
        backend = "MySQL" if DatabaseConfig.is_mysql() else "SQLite"
        return True, f"Database connection successful ({backend})."
    except OperationalError as exc:
        logger.error("Database connection failed: %s", exc)
        return False, f"Connection failed: {exc.orig if hasattr(exc, 'orig') else exc}"
    except SQLAlchemyError as exc:
        logger.error("Database error during connection test: %s", exc)
        return False, f"Database error: {exc}"


def init_database(app: Flask, *, create_tables: bool = True, seed: bool = True) -> None:
    """
    Bind SQLAlchemy and Migrate to the Flask app, test connection, create schema, seed data.

    Args:
        app: Flask application instance
        create_tables: Run db.create_all() when True (use migrations in production)
        seed: Run default admin seed after tables exist
    """
    # Import models so SQLAlchemy registers metadata before create_all / migrate
    import database.models  # noqa: F401

    db.init_app(app)
    migrate.init_app(app, db)

    with app.app_context():
        ok, message = test_connection(app)
        if not ok:
            raise DatabaseConnectionError(message)
        logger.info(message)

        if create_tables:
            try:
                db.create_all()
                from database.upgrade_schema import upgrade_resume_parsing_columns

                upgrade_resume_parsing_columns(app)
                logger.info("Database tables verified/created.")
            except SQLAlchemyError as exc:
                logger.error("Failed to create tables: %s", exc)
                raise DatabaseConnectionError(f"Schema initialization failed: {exc}") from exc

        if seed:
            from database.seed import seed_default_admin, seed_sample_jobs

            seed_default_admin()
            seed_sample_jobs()
