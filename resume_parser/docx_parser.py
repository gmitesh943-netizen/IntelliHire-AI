"""
DOCX resume text extraction using python-docx.
"""
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


class DOCXParseError(Exception):
    """Raised when DOCX text extraction fails."""


def extract_text_from_docx(file_path: str | Path) -> str:
    """
    Extract plain text from a DOCX resume file.

    Reads paragraphs and table cells in document order.

    Args:
        file_path: Absolute path to the DOCX file

    Returns:
        Raw extracted text (not yet cleaned)

    Raises:
        DOCXParseError: If the file cannot be read or is empty
    """
    path = Path(file_path)
    if not path.is_file():
        raise DOCXParseError(f"DOCX file not found: {path}")

    try:
        from docx import Document
    except ImportError as exc:
        raise DOCXParseError("python-docx is not installed.") from exc

    chunks: list[str] = []

    try:
        document = Document(str(path))

        # Paragraphs (headings, body text)
        for paragraph in document.paragraphs:
            line = paragraph.text.strip()
            if line:
                chunks.append(line)

        # Tables (common in resume templates)
        for table in document.tables:
            for row in table.rows:
                row_cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if row_cells:
                    chunks.append(" | ".join(row_cells))

    except Exception as exc:
        logger.exception("DOCX parse error for %s", path.name)
        raise DOCXParseError(f"Failed to read DOCX file: {exc}") from exc

    if not chunks:
        raise DOCXParseError("No text content found in DOCX file.")

    return "\n".join(chunks)
