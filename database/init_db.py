"""
Database CLI utilities: test connection, initialize schema, run seed.
Usage:
    python -m database.init_db test
    python -m database.init_db init
"""
import argparse
import sys

from app import create_app
from database.db import DatabaseConnectionError, test_connection


def cmd_test() -> int:
    """Test database connection without modifying schema."""
    app = create_app()
    with app.app_context():
        ok, message = test_connection(app)
        print(message)
        return 0 if ok else 1


def cmd_init() -> int:
    """Initialize database tables and seed default admin."""
    try:
        app = create_app()
        with app.app_context():
            ok, message = test_connection(app)
            print(message)
            if not ok:
                return 1
        print("Database initialized successfully.")
        return 0
    except DatabaseConnectionError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


def main():
    parser = argparse.ArgumentParser(description="IntelliHire AI database management")
    parser.add_argument(
        "command",
        choices=["test", "init"],
        help="test = connection check, init = create tables + seed (via app factory)",
    )
    args = parser.parse_args()

    if args.command == "test":
        sys.exit(cmd_test())
    if args.command == "init":
        sys.exit(cmd_init())


if __name__ == "__main__":
    main()
