"""
Resume parsing service — integrates parser with database and file storage.
"""
import logging

from database.db import db
from database.models import Resume
from resume_parser.parser import (
    STATUS_COMPLETED,
    STATUS_FAILED,
    STATUS_PROCESSING,
    extract_structured_fields,
    parse_resume_file,
)
logger = logging.getLogger(__name__)


def parse_and_store(resume_id: int, user_id: int | None = None) -> tuple[bool, str]:
    """
    Parse resume file on disk and persist results to the database.

    Args:
        resume_id: Resume primary key
        user_id: Optional owner check for authorization

    Returns:
        (success, message) tuple for flash/UI feedback
    """
    query = Resume.query.filter_by(id=resume_id)
    if user_id is not None:
        query = query.filter_by(user_id=user_id)
    resume = query.first()

    if not resume:
        return False, "Resume not found."

    resume.parsing_status = STATUS_PROCESSING
    db.session.commit()

    try:
        from uploads.storage import get_absolute_path

        absolute_path = get_absolute_path(resume.file_path)
        result = parse_resume_file(absolute_path)

        if result.success:
            resume.parsed_text = result.text
            resume.parsing_status = STATUS_COMPLETED
            db.session.commit()
            logger.info("Parsed resume id=%s (%s chars)", resume_id, len(result.text))
            return True, "Resume parsed successfully."
        else:
            resume.parsing_status = STATUS_FAILED
            resume.parsed_text = None
            db.session.commit()
            logger.warning("Parse failed for resume id=%s: %s", resume_id, result.error)
            return False, result.error or "Parsing failed."

    except Exception as exc:
        logger.exception("Parse and store failed for resume id=%s", resume_id)
        resume.parsing_status = STATUS_FAILED
        db.session.commit()
        return False, f"Parsing error: {exc}"


def get_parsed_summary(resume: Resume) -> dict:
    """Build structured preview fields from stored parsed text."""
    if not resume.parsed_text:
        return {}
    return extract_structured_fields(resume.parsed_text)
