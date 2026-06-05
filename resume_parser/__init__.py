"""
Resume parser package — PDF/DOCX extraction, text cleaning, and DB integration.
"""
from resume_parser.parser import (
    STATUS_COMPLETED,
    STATUS_FAILED,
    STATUS_PENDING,
    STATUS_PROCESSING,
    clean_text,
    parse_resume_file,
)

__all__ = [
    "parse_resume_file",
    "clean_text",
    "STATUS_PENDING",
    "STATUS_PROCESSING",
    "STATUS_COMPLETED",
    "STATUS_FAILED",
]
