"""
Server-side form validation for authentication endpoints.
Returns (is_valid, errors_dict) tuples.
"""
import re

EMAIL_PATTERN = re.compile(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$")
MIN_PASSWORD_LENGTH = 8


def validate_email(email: str) -> str | None:
    """Return error message if email is invalid, else None."""
    email = (email or "").strip().lower()
    if not email:
        return "Email is required."
    if len(email) > 255:
        return "Email must be 255 characters or fewer."
    if not EMAIL_PATTERN.match(email):
        return "Please enter a valid email address."
    return None


def validate_full_name(full_name: str) -> str | None:
    """Return error message if full name is invalid, else None."""
    full_name = (full_name or "").strip()
    if not full_name:
        return "Full name is required."
    if len(full_name) < 2:
        return "Full name must be at least 2 characters."
    if len(full_name) > 120:
        return "Full name must be 120 characters or fewer."
    return None


def validate_password(password: str, field_label: str = "Password") -> str | None:
    """Return error message if password fails policy, else None."""
    if not password:
        return f"{field_label} is required."
    if len(password) > 256:
        return f"{field_label} must be 256 characters or fewer."
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"{field_label} must be at least {MIN_PASSWORD_LENGTH} characters."
    return None


def validate_registration(form_data: dict) -> tuple[bool, dict[str, str]]:
    """Validate registration form fields."""
    errors = {}

    name_err = validate_full_name(form_data.get("full_name", ""))
    if name_err:
        errors["full_name"] = name_err

    email_err = validate_email(form_data.get("email", ""))
    if email_err:
        errors["email"] = email_err

    pw_err = validate_password(form_data.get("password", ""))
    if pw_err:
        errors["password"] = pw_err

    confirm = form_data.get("confirm_password", "")
    if form_data.get("password") != confirm:
        errors["confirm_password"] = "Passwords do not match."

    if not form_data.get("terms"):
        errors["terms"] = "You must accept the terms to register."

    return len(errors) == 0, errors


def validate_login(form_data: dict) -> tuple[bool, dict[str, str]]:
    """Validate login form fields."""
    errors = {}

    email_err = validate_email(form_data.get("email", ""))
    if email_err:
        errors["email"] = email_err

    if not form_data.get("password"):
        errors["password"] = "Password is required."

    return len(errors) == 0, errors
