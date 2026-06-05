"""
AI Chatbot Blueprint Package initialization.
"""
from flask import Blueprint

chatbot_bp = Blueprint("chatbot", __name__, url_prefix="/chatbot")

from chatbot import routes  # noqa: F401
