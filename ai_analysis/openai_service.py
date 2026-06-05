"""
OpenAI API Service wrapper for resume quality analysis.
Handles client initialization, JSON completions, and comprehensive API error trapping.
"""
import json
import logging
from flask import current_app, has_app_context
from openai import OpenAI, APIError, AuthenticationError, RateLimitError, APIConnectionError
from ai_analysis.prompts import SYSTEM_PROMPT, USER_PROMPT_TEMPLATE
from security import normalize_multiline_text, sanitize_text, redact_secrets

logger = logging.getLogger(__name__)

class OpenAIService:
    """Service class for interfacing with OpenAI Chat Completions API."""

    def __init__(self):
        self._client = None
        self._api_key = None
        self._model = None

    def _init_client(self) -> None:
        """Lazily initialize OpenAI client using current Flask app configuration."""
        if has_app_context():
            self._api_key = current_app.config.get("OPENAI_API_KEY", "")
            self._model = current_app.config.get("OPENAI_API_MODEL", "gpt-4o-mini")
        else:
            import os
            self._api_key = os.environ.get("OPENAI_API_KEY", "")
            self._model = os.environ.get("OPENAI_API_MODEL", "gpt-4o-mini")

        if not self._api_key:
            logger.warning("OPENAI_API_KEY is not configured in the environment or config.py.")
            raise ValueError("OpenAI API key is missing. Please set OPENAI_API_KEY in your environment.")

        # Instantiate OpenAI client (v1.0.0+ syntax)
        self._client = OpenAI(api_key=self._api_key)

    def _prepare_resume_text(self, resume_text: str) -> str:
        """Normalize and cap the prompt payload before sending it to OpenAI."""
        cleaned = normalize_multiline_text(resume_text, max_length=12000)
        return redact_secrets(cleaned)

    def analyze_resume_text(self, resume_text: str) -> dict:
        """
        Sends the parsed resume text to OpenAI and requests a structured JSON analysis.
        
        Args:
            resume_text: Raw string text extracted from the candidate's resume.
            
        Returns:
            A parsed dictionary containing:
            - success: bool
            - message: str
            - data: dict (or None)
        """
        try:
            self._init_client()
        except ValueError as val_err:
            return {
                "success": False,
                "message": str(val_err),
                "data": None
            }

        user_prompt = USER_PROMPT_TEMPLATE.format(resume_text=self._prepare_resume_text(resume_text))

        try:
            logger.info("Sending resume text to OpenAI API using model: %s", self._model)
            response = self._client.chat.completions.create(
                model=self._model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt}
                ],
                response_format={"type": "json_object"},
                temperature=0.3
            )
            
            raw_content = response.choices[0].message.content
            parsed_data = json.loads(raw_content)
            return {
                "success": True,
                "message": "AI resume analysis generated successfully.",
                "data": parsed_data
            }

        except json.JSONDecodeError as json_err:
            logger.exception("Failed to parse JSON response from OpenAI API.")
            return {
                "success": False,
                "message": f"Failed to parse AI response: {json_err}",
                "data": None
            }
        except AuthenticationError:
            logger.error("OpenAI Authentication failed. Check your API key.")
            return {
                "success": False,
                "message": "Authentication failed. The provided OpenAI API key is invalid or inactive.",
                "data": None
            }
        except RateLimitError:
            logger.warning("OpenAI API rate limit exceeded.")
            return {
                "success": False,
                "message": "OpenAI API rate limit exceeded. Please try again later.",
                "data": None
            }
        except APIConnectionError:
            logger.exception("Connection to OpenAI API failed.")
            return {
                "success": False,
                "message": "Failed to connect to OpenAI servers. Please check your network connection.",
                "data": None
            }
        except APIError as api_err:
            logger.exception("OpenAI API returned an error.")
            return {
                "success": False,
                "message": f"OpenAI API Error: {sanitize_text(getattr(api_err, 'message', str(api_err)), max_length=300)}",
                "data": None
            }
        except Exception as exc:
            logger.exception("Unexpected error during OpenAI resume analysis.")
            return {
                "success": False,
                "message": f"An unexpected error occurred: {sanitize_text(str(exc), max_length=300)}",
                "data": None
            }
