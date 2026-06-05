"""
PDF resume text extraction using pdfplumber (primary) and PyPDF2 (fallback).
"""
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


class PDFParseError(Exception):
    """Raised when PDF text extraction fails."""


def extract_text_from_pdf(file_path: str | Path) -> str:
    """
    Extract plain text from a PDF resume file.

    Tries pdfplumber first for better layout preservation, then PyPDF2.

    Args:
        file_path: Absolute path to the PDF file

    Returns:
        Raw extracted text (not yet cleaned)

    Raises:
        PDFParseError: If both extractors fail or file is unreadable
    """
    path = Path(file_path)
    if not path.is_file():
        raise PDFParseError(f"PDF file not found: {path}")

    text = _extract_with_pdfplumber(path)
    if text and text.strip():
        return text

    logger.info("pdfplumber returned empty text for %s — trying PyPDF2", path.name)
    text = _extract_with_pypdf2(path)
    if text and text.strip():
        return text

    raise PDFParseError("Could not extract text from PDF. The file may be scanned or empty.")


def _extract_with_pdfplumber(path: Path) -> str:
    """Extract text page-by-page with pdfplumber."""
    try:
        import pdfplumber
    except ImportError as exc:
        logger.warning("pdfplumber not installed: %s", exc)
        return ""

    chunks: list[str] = []
    try:
        with pdfplumber.open(path) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    chunks.append(page_text)
    except Exception as exc:
        logger.warning("pdfplumber failed for %s: %s", path.name, exc)
        return ""

    return "\n".join(chunks)


def _extract_with_pypdf2(path: Path) -> str:
    """Fallback extraction using PyPDF2."""
    try:
        from PyPDF2 import PdfReader
    except ImportError as exc:
        logger.warning("PyPDF2 not installed: %s", exc)
        return ""

    chunks: list[str] = []
    try:
        reader = PdfReader(str(path))
        for page in reader.pages:
            page_text = page.extract_text()
            if page_text:
                chunks.append(page_text)
    except Exception as exc:
        logger.warning("PyPDF2 failed for %s: %s", path.name, exc)
        return ""

    return "\n".join(chunks)
