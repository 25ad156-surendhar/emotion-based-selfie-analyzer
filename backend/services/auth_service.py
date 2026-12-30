"""
Authentication & user account service backed by MySQL.

Uses parameterized queries everywhere and salted password hashing via Werkzeug's
`generate_password_hash` / `check_password_hash`.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
import sqlite3

from mysql.connector import IntegrityError as MySQLIntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

try:
    from psycopg2 import IntegrityError as PostgresIntegrityError
except ImportError:  # pragma: no cover
    PostgresIntegrityError = ()

from backend.services.db import get_db_connection, get_db_cursor
from config import Config

INTEGRITY_ERRORS = (
    (MySQLIntegrityError, sqlite3.IntegrityError, PostgresIntegrityError)
    if PostgresIntegrityError
    else (MySQLIntegrityError, sqlite3.IntegrityError)
)


class DuplicateAccountError(ValueError):
    """Raised when a username or email address is already registered."""

    def __init__(self, field: str, message: str):
        super().__init__(message)
        self.field = field


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def get_user_by_id(user_id: int) -> dict | None:
    with get_db_cursor(dictionary=True) as cursor:
        cursor.execute(
            """
            SELECT id, full_name, username, email, is_active, created_at, updated_at, last_login_at
            FROM users
            WHERE id = %s AND is_active = 1
            LIMIT 1
            """,
            (user_id,),
        )
        return cursor.fetchone()


def get_user_by_identifier(identifier: str) -> dict | None:
    """Fetch user (including password hash) by username OR email."""
    normalized = identifier.strip().lower()
    with get_db_cursor(dictionary=True) as cursor:
        cursor.execute(
            """
            SELECT id, full_name, username, email, password_hash, is_active, created_at, last_login_at
            FROM users
            WHERE LOWER(username) = %s OR LOWER(email) = %s
            LIMIT 1
            """,
            (normalized, normalized),
        )
        return cursor.fetchone()


def create_user(full_name: str, username: str, email: str, password: str) -> dict:
    """Create a new user row after checking for duplicate username/email."""
    clean_name = full_name.strip()
    clean_username = username.strip()
    clean_email = email.strip().lower()
    password_hash = generate_password_hash(password, method="scrypt")

    with get_db_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute(
                """
                SELECT username, email
                FROM users
                WHERE LOWER(username) = %s OR LOWER(email) = %s
                LIMIT 1
                """,
                (clean_username.lower(), clean_email),
            )
            existing = cursor.fetchone()
            if existing:
                if existing["username"].lower() == clean_username.lower():
                    raise DuplicateAccountError("username", "That username is already taken.")
                raise DuplicateAccountError("email", "An account with that email already exists.")

            try:
                cursor.execute(
                    """
                    INSERT INTO users (full_name, username, email, password_hash)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (clean_name, clean_username, clean_email, password_hash),
                )
                conn.commit()
            except INTEGRITY_ERRORS as exc:
                conn.rollback()
                msg = str(exc).lower()
                if "username" in msg:
                    raise DuplicateAccountError("username", "That username is already taken.") from exc
                raise DuplicateAccountError("email", "An account with that email already exists.") from exc

            new_id = cursor.lastrowid
            return {
                "id": new_id,
                "full_name": clean_name,
                "username": clean_username,
                "email": clean_email,
            }
        finally:
            cursor.close()


def authenticate_user(identifier: str, password: str) -> dict | None:
    """Verify credentials and update `last_login_at` on success."""
    user = get_user_by_identifier(identifier)
    if not user or not user.get("is_active"):
        return None
    if not check_password_hash(user["password_hash"], password):
        return None

    with get_db_cursor(dictionary=False, commit=True) as cursor:
        cursor.execute(
            "UPDATE users SET last_login_at = CURRENT_TIMESTAMP WHERE id = %s",
            (user["id"],),
        )

    user.pop("password_hash", None)
    return user


def update_user_profile(user_id: int, full_name: str, username: str, email: str) -> dict:
    """Update user profile while preventing duplicate username/email across other users."""
    clean_name = full_name.strip()
    clean_username = username.strip()
    clean_email = email.strip().lower()

    with get_db_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute(
                """
                SELECT username, email
                FROM users
                WHERE id <> %s AND (LOWER(username) = %s OR LOWER(email) = %s)
                LIMIT 1
                """,
                (user_id, clean_username.lower(), clean_email),
            )
            existing = cursor.fetchone()
            if existing:
                if existing["username"].lower() == clean_username.lower():
                    raise DuplicateAccountError("username", "That username is already used by another account.")
                raise DuplicateAccountError("email", "That email address is already used by another account.")

            try:
                cursor.execute(
                    """
                    UPDATE users
                    SET full_name = %s, username = %s, email = %s
                    WHERE id = %s
                    """,
                    (clean_name, clean_username, clean_email, user_id),
                )
                conn.commit()
            except INTEGRITY_ERRORS as exc:
                conn.rollback()
                msg = str(exc).lower()
                if "username" in msg:
                    raise DuplicateAccountError("username", "That username is already used by another account.") from exc
                raise DuplicateAccountError("email", "That email address is already used by another account.") from exc
        finally:
            cursor.close()

    updated = get_user_by_id(user_id)
    assert updated is not None
    return updated


def change_user_password(user_id: int, current_password: str, new_password: str) -> bool:
    """Verify current password and update to a newly hashed password."""
    with get_db_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute(
                "SELECT password_hash FROM users WHERE id = %s AND is_active = 1 LIMIT 1",
                (user_id,),
            )
            row = cursor.fetchone()
            if not row or not check_password_hash(row["password_hash"], current_password):
                return False

            new_hash = generate_password_hash(new_password, method="scrypt")
            cursor.execute(
                "UPDATE users SET password_hash = %s WHERE id = %s",
                (new_hash, user_id),
            )
            conn.commit()
            return True
        finally:
            cursor.close()


def create_password_reset_token(email: str) -> str | None:
    """
    Create a single-use, time-limited, SHA-256-hashed reset token for an existing
    active email. Returns the raw token ONLY if the user exists; callers should
    always display a generic confirmation message to avoid email enumeration.
    """
    clean_email = email.strip().lower()
    raw_token = secrets.token_urlsafe(32)
    token_hash = _hash_token(raw_token)
    expires_at = (
        datetime.now(timezone.utc) + timedelta(minutes=Config.PASSWORD_RESET_EXPIRY_MINUTES)
    ).replace(tzinfo=None)

    with get_db_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute(
                "SELECT id FROM users WHERE LOWER(email) = %s AND is_active = 1 LIMIT 1",
                (clean_email,),
            )
            user = cursor.fetchone()
            if not user:
                return None

            # Invalidate previous unused tokens for this user
            cursor.execute(
                """
                UPDATE password_reset_tokens
                SET used_at = CURRENT_TIMESTAMP
                WHERE user_id = %s AND used_at IS NULL
                """,
                (user["id"],),
            )
            cursor.execute(
                """
                INSERT INTO password_reset_tokens (user_id, token_hash, expires_at)
                VALUES (%s, %s, %s)
                """,
                (user["id"], token_hash, expires_at),
            )
            conn.commit()
            return raw_token
        finally:
            cursor.close()


def verify_reset_token(raw_token: str) -> dict | None:
    """Return valid (unused & unexpired) token metadata or None."""
    if not raw_token:
        return None
    token_hash = _hash_token(raw_token)
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    with get_db_cursor(dictionary=True) as cursor:
        cursor.execute(
            """
            SELECT prt.id AS token_id, prt.user_id, prt.expires_at, u.username, u.email
            FROM password_reset_tokens prt
            INNER JOIN users u ON u.id = prt.user_id
            WHERE prt.token_hash = %s
              AND prt.used_at IS NULL
              AND prt.expires_at > %s
              AND u.is_active = 1
            LIMIT 1
            """,
            (token_hash, now_utc),
        )
        return cursor.fetchone()


def consume_reset_token_and_set_password(raw_token: str, new_password: str) -> bool:
    """Atomically mark the reset token used and update the user's password."""
    token_hash = _hash_token(raw_token)
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)

    with get_db_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute(
                """
                SELECT id, user_id
                FROM password_reset_tokens
                WHERE token_hash = %s AND used_at IS NULL AND expires_at > %s
                LIMIT 1
                """,
                (token_hash, now_utc),
            )
            row = cursor.fetchone()
            if not row:
                return False

            new_hash = generate_password_hash(new_password, method="scrypt")
            cursor.execute(
                "UPDATE users SET password_hash = %s WHERE id = %s",
                (new_hash, row["user_id"]),
            )
            cursor.execute(
                "UPDATE password_reset_tokens SET used_at = CURRENT_TIMESTAMP WHERE id = %s",
                (row["id"],),
            )
            conn.commit()
            return True
        finally:
            cursor.close()
