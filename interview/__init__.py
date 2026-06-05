"""
AI Interview Blueprint Package initialization.
"""
from flask import Blueprint

interview_bp = Blueprint("interview", __name__, url_prefix="/interview")

from interview import routes  # noqa: F401
