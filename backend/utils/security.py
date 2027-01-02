"""
Session authentication, CSRF protection, and safe redirect helpers.
"""

from __future__ import annotations

import hmac
import secrets
from functools import wraps
from urllib.parse import urljoin, urlparse

from flask import abort, flash, g, redirect, request, session, url_for

from config import Config

CSRF_SESSION_KEY = "_csrf_token"
USER_SESSION_KEY = "user_id"


def is_admin_user(user: dict | None) -> bool:
    """Return True if `user` matches configured admin usernames/emails."""
    if not user:
        return False
    if bool(user.get("is_admin")):
        return True
    username = str(user.get("username") or "").strip().lower()
    email = str(user.get("email") or "").strip().lower()
    return (username and username in Config.ADMIN_USERNAMES) or (
        email and email in Config.ADMIN_EMAILS
    )


def generate_csrf_token() -> str:
    """Return a stable per-session cryptographically random CSRF token."""
    token = session.get(CSRF_SESSION_KEY)
    if not token:
        token = secrets.token_hex(32)
        session[CSRF_SESSION_KEY] = token
    return token


def verify_csrf_token() -> None:
    """Validate CSRF token on state-changing requests using constant-time compare."""
    expected = session.get(CSRF_SESSION_KEY, "")
    submitted = (
        request.form.get("csrf_token")
        or request.headers.get("X-CSRF-Token")
        or ""
    )
    if not expected or not submitted or not hmac.compare_digest(expected, submitted):
        abort(400, description="Invalid or missing CSRF token. Please refresh and try again.")


def is_safe_redirect_url(target: str | None) -> bool:
    """Ensure redirect targets stay on the same host (prevents open redirects)."""
    if not target:
        return False
    ref_url = urlparse(request.host_url)
    test_url = urlparse(urljoin(request.host_url, target))
    return test_url.scheme in ("http", "https") and ref_url.netloc == test_url.netloc


def login_required(view):
    """Protect routes from unauthenticated access (preserves session on DB outage)."""

    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if g.get("db_unavailable"):
            abort(
                503,
                description=(
                    "Unable to verify your session because the MySQL database is currently "
                    "unreachable. Please start MySQL and refresh this page."
                ),
            )
        if not session.get(USER_SESSION_KEY) or g.get("current_user") is None:
            flash("Please sign in to access that page.", "warning")
            next_path = request.full_path.rstrip("?")
            return redirect(url_for("auth.login", next=next_path))
        return view(*args, **kwargs)

    return wrapped_view
