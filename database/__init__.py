"""
IntelliHire AI database package — models, ORM, migrations, and CRUD helpers.
"""
from database.config import DatabaseConfig
from database.db import DatabaseConnectionError, db, init_database, migrate, test_connection
from database.models import (
    CandidateScore,
    Job,
    Recommendation,
    Resume,
    ROLE_ADMIN,
    ROLE_CANDIDATE,
    Skill,
    User,
)

__all__ = [
    "DatabaseConfig",
    "DatabaseConnectionError",
    "db",
    "migrate",
    "init_database",
    "test_connection",
    "User",
    "Resume",
    "Skill",
    "Job",
    "CandidateScore",
    "Recommendation",
    "ROLE_ADMIN",
    "ROLE_CANDIDATE",
]
