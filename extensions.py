"""
Backward-compatible re-exports of database extensions and Flask-Mail.
Prefer: from database.db import db, migrate
"""
from database.db import db, migrate
from flask_mail import Mail

# Initialize Flask-Mail instance
mail = Mail()

__all__ = ["db", "migrate", "mail"]
