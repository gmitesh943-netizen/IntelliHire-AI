"""
MySQL and SQLAlchemy database configuration for IntelliHire AI.
Builds connection URIs from environment variables with SQLite fallback for local dev.
"""
import os
from urllib.parse import quote_plus

# Project root (parent of database package)
BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


class DatabaseConfig:
    """Centralized database connection settings."""

    # MySQL connection (set USE_MYSQL=1 and configure below, or pass DATABASE_URL)
    MYSQL_HOST = os.environ.get("MYSQL_HOST", "localhost")
    MYSQL_PORT = int(os.environ.get("MYSQL_PORT", "3306"))
    MYSQL_USER = os.environ.get("MYSQL_USER", "root")
    MYSQL_PASSWORD = os.environ.get("MYSQL_PASSWORD", "")
    MYSQL_DATABASE = os.environ.get("MYSQL_DATABASE", "intellihire_db")

    # Driver: pymysql (pure Python) — install via requirements.txt
    MYSQL_DRIVER = os.environ.get("MYSQL_DRIVER", "pymysql")

    USE_MYSQL = os.environ.get("USE_MYSQL", "0") == "1"

    # SQLite fallback path when MySQL is not enabled
    SQLITE_PATH = os.path.join(BASE_DIR, "database", "intellihire.db")

    # SQLAlchemy engine tuning for production MySQL
    POOL_SIZE = int(os.environ.get("DB_POOL_SIZE", "5"))
    MAX_OVERFLOW = int(os.environ.get("DB_MAX_OVERFLOW", "10"))
    POOL_RECYCLE = int(os.environ.get("DB_POOL_RECYCLE", "280"))

    @classmethod
    def build_mysql_uri(cls) -> str:
        """
        Construct MySQL connection URI for SQLAlchemy.
        Password is URL-encoded to support special characters.
        """
        password = quote_plus(cls.MYSQL_PASSWORD) if cls.MYSQL_PASSWORD else ""
        auth = f"{cls.MYSQL_USER}:{password}" if password else cls.MYSQL_USER
        return (
            f"mysql+{cls.MYSQL_DRIVER}://{auth}@{cls.MYSQL_HOST}:"
            f"{cls.MYSQL_PORT}/{cls.MYSQL_DATABASE}?charset=utf8mb4"
        )

    @classmethod
    def build_sqlite_uri(cls) -> str:
        """SQLite URI for development and automated tests."""
        os.makedirs(os.path.dirname(cls.SQLITE_PATH), exist_ok=True)
        return f"sqlite:///{cls.SQLITE_PATH}"

    @classmethod
    def get_uri(cls) -> str:
        """
        Resolve database URI in priority order:
        1. DATABASE_URL (full override)
        2. MySQL when USE_MYSQL=1
        3. SQLite fallback
        """
        explicit_url = os.environ.get("DATABASE_URL")
        if explicit_url:
            # Handle postgres:// vs postgresql:// compatibility for SQLAlchemy 2.0+
            if explicit_url.startswith("postgres://"):
                explicit_url = explicit_url.replace("postgres://", "postgresql://", 1)
            return explicit_url
        if cls.USE_MYSQL:
            return cls.build_mysql_uri()
        return cls.build_sqlite_uri()

    @classmethod
    def get_engine_options(cls) -> dict:
        """Connection pool options — applied for MySQL; minimal for SQLite."""
        uri = cls.get_uri()
        if uri.startswith("sqlite"):
            return {"connect_args": {"check_same_thread": False}}
        return {
            "pool_pre_ping": True,
            "pool_recycle": cls.POOL_RECYCLE,
            "pool_size": cls.POOL_SIZE,
            "max_overflow": cls.MAX_OVERFLOW,
        }

    @classmethod
    def is_mysql(cls) -> bool:
        """Return True if the active URI targets MySQL."""
        return cls.get_uri().startswith("mysql")
