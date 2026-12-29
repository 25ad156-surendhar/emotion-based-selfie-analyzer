"""
Input validation utilities (authoritative server-side checks).

Matches the client-side Vanilla JS validation rules so UX is instant while
security never relies solely on the browser.
"""

from __future__ import annotations

import re

EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,63}$")
USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._\-]{2,39}$")


def validate_full_name(value: str) -> str | None:
    cleaned = (value or "").strip()
    if len(cleaned) < 2:
        return "Full name must be at least 2 characters long."
    if len(cleaned) > 120:
        return "Full name must not exceed 120 characters."
    return None


def validate_email(value: str) -> str | None:
    cleaned = (value or "").strip().lower()
    if not cleaned:
        return "Email address is required."
    if len(cleaned) > 254 or not EMAIL_PATTERN.match(cleaned):
        return "Please enter a valid email address."
    return None


def validate_username(value: str) -> str | None:
    cleaned = (value or "").strip()
    if not cleaned:
        return "Username is required."
    if len(cleaned) < 3 or len(cleaned) > 40:
        return "Username must be between 3 and 40 characters."
    if not USERNAME_PATTERN.match(cleaned):
        return (
            "Username must start with a letter or number and contain only "
            "letters, numbers, dots, underscores, or hyphens."
        )
    return None


def password_policy_errors(password: str) -> list[str]:
    """Return a list of unmet password strength rules."""
    errors: list[str] = []
    if len(password) < 8:
        errors.append("at least 8 characters")
    if len(password) > 128:
        errors.append("no more than 128 characters")
    if not re.search(r"[A-Z]", password):
        errors.append("one uppercase letter")
    if not re.search(r"[a-z]", password):
        errors.append("one lowercase letter")
    if not re.search(r"\d", password):
        errors.append("one number")
    if not re.search(r"[^A-Za-z0-9\s]", password):
        errors.append("one special character")
    return errors


def validate_password(password: str, confirm_password: str | None = None) -> list[str]:
    issues = password_policy_errors(password or "")
    errors: list[str] = []
    if issues:
        errors.append("Password must include " + ", ".join(issues) + ".")
    if confirm_password is not None and password != confirm_password:
        errors.append("Password and confirm password do not match.")
    return errors


def validate_registration_form(
    full_name: str,
    email: str,
    username: str,
    password: str,
    confirm_password: str,
) -> dict[str, str]:
    """Validate all registration fields and return a mapping of field -> error."""
    errors: dict[str, str] = {}
    if msg := validate_full_name(full_name):
        errors["full_name"] = msg
    if msg := validate_email(email):
        errors["email"] = msg
    if msg := validate_username(username):
        errors["username"] = msg
    pw_errors = validate_password(password, confirm_password)
    if pw_errors:
        errors["password"] = pw_errors[0]
        if confirm_password != password:
            errors["confirm_password"] = "Password and confirm password do not match."
    return errors


def validate_profile_form(full_name: str, email: str, username: str) -> dict[str, str]:
    """Validate editable profile fields."""
    errors: dict[str, str] = {}
    if msg := validate_full_name(full_name):
        errors["full_name"] = msg
    if msg := validate_email(email):
        errors["email"] = msg
    if msg := validate_username(username):
        errors["username"] = msg
    return errors
