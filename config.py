"""
Flask configuration for IntelliHire AI.
Centralizes environment-specific settings and upload paths.
"""
import os
from datetime import timedelta
from dotenv import load_dotenv

from database.config import DatabaseConfig

# Load environment variables from .env if present
load_dotenv()

# Base directory of the application
BASE_DIR = os.path.abspath(os.path.dirname(__file__))


class Config:
    """Default application configuration."""

    DEBUG = os.environ.get("FLASK_DEBUG", "0") == "1"

    SECRET_KEY = os.environ.get("SECRET_KEY")
    if not SECRET_KEY:
        if not DEBUG:
            raise ValueError(
                "SECRET_KEY environment variable MUST be explicitly set in production mode "
                "to prevent session validation issues across server restarts/workers!"
            )
        SECRET_KEY = "dev_secret_key_fallback_please_change"

    # Upload settings for resume files
    UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16 MB max upload size
    # Resume uploads: PDF and DOCX only (validated in uploads/validators.py)
    ALLOWED_RESUME_EXTENSIONS = {"pdf", "docx"}

    # SQLAlchemy — MySQL (USE_MYSQL=1) or SQLite fallback
    SQLALCHEMY_DATABASE_URI = DatabaseConfig.get_uri()
    SQLALCHEMY_ENGINE_OPTIONS = DatabaseConfig.get_engine_options()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ECHO = os.environ.get("SQLALCHEMY_ECHO", "0") == "1"

    # Fail fast on DB connection errors when True (production)
    REQUIRE_DATABASE = os.environ.get("REQUIRE_DATABASE", "0") == "1"

    # Session security
    SESSION_COOKIE_SECURE = True if not DEBUG else (os.environ.get("SESSION_COOKIE_SECURE", "0") == "1")
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_REFRESH_EACH_REQUEST = True
    REMEMBER_COOKIE_DURATION = timedelta(days=int(os.environ.get("REMEMBER_DAYS", "14")))
    OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")
    # Flask-Mail configuration (Mailtrap default for dev)
    MAIL_SERVER = os.getenv('MAIL_SERVER', 'smtp.mailtrap.io')
    MAIL_PORT = int(os.getenv('MAIL_PORT', 2525))
    MAIL_USERNAME = os.getenv('MAIL_USERNAME', 'YOUR_MAILTRAP_USERNAME')
    MAIL_PASSWORD = os.getenv('MAIL_PASSWORD', 'YOUR_MAILTRAP_PASSWORD')
    MAIL_USE_TLS = os.getenv('MAIL_USE_TLS', 'true').lower() == 'true'
    MAIL_DEFAULT_SENDER = os.getenv('MAIL_DEFAULT_SENDER', 'no-reply@intellihire.ai')

