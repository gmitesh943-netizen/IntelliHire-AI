"""
WSGI entry point for IntelliHire AI.
Used by Gunicorn and other WSGI servers in production.

Usage:
    gunicorn wsgi:app -c gunicorn.conf.py
"""
from app import app  # noqa: F401 — expose application instance

__all__ = ["app"]
