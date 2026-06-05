"""
Backward-compatible User model re-export.
Canonical definitions live in database.models.
"""
from database.models import ROLE_ADMIN, ROLE_CANDIDATE, User, VALID_ROLES

__all__ = ["User", "ROLE_ADMIN", "ROLE_CANDIDATE", "VALID_ROLES"]
