"""
Triple-engine database connection helper (`postgres`/Neon, `mysql`, or local `sqlite`).

Reads `DATABASE_URL` and `DB_ENGINE` from `config.py` (loaded from `.env` or
cloud Environment variables):
  - `postgres` -> connects to Neon / PostgreSQL using `psycopg2` (auto-selected
                  whenever `DATABASE_URL` starts with `postgres://` or `postgresql://`)
  - `mysql`    -> connects to MySQL using `mysql-connector-python`
  - `sqlite`   -> connects to local `database/app.db` using stdlib `sqlite3`

All queries MUST use parameterized placeholders (`%s`) so every engine stays
safe against SQL injection.
"""

from __future__ import annotations

import logging
import re
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator

import mysql.connector
from mysql.connector import Error as MySQLError

try:
    import psycopg2
    import psycopg2.extras
    from psycopg2 import Error as PostgresError
    from psycopg2 import InterfaceError as PostgresInterfaceError
    from psycopg2 import OperationalError as PostgresOperationalError
    from psycopg2.pool import ThreadedConnectionPool
except ImportError:  # pragma: no cover - optional when only SQLite/MySQL is installed locally
    psycopg2 = None
    PostgresError = Exception
    PostgresInterfaceError = Exception
    PostgresOperationalError = Exception
    ThreadedConnectionPool = None

_logger = logging.getLogger(__name__)

from config import Config

TIMESTAMP_COLUMNS = {
    "created_at",
    "updated_at",
    "last_login_at",
    "analyzed_at",
    "generated_at",
    "expires_at",
    "used_at",
    "trained_at",
}

_RETURNING_ID_TABLES = re.compile(
    r"^\s*INSERT\s+INTO\s+(?:public\.)?(users|selfie_analyses|generated_reports|assistant_messages|chatbot_conversations|user_activity)\b",
    re.IGNORECASE,
)


class DatabaseUnavailableError(RuntimeError):
    """Raised when the configured database cannot be reached or opened."""


def is_sqlite() -> bool:
    return Config.DB_ENGINE == "sqlite"


def is_postgres() -> bool:
    return Config.DB_ENGINE == "postgres"


def _parse_iso_datetime(value):
    if not isinstance(value, str):
        return value
    cleaned = value.strip()
    if not cleaned:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(cleaned, fmt)
        except ValueError:
            continue
    return value


def _normalize_row(row, dictionary: bool):
    if row is None:
        return None
    if dictionary:
        out = dict(row)
        for col in TIMESTAMP_COLUMNS:
            if col in out and isinstance(out[col], str):
                out[col] = _parse_iso_datetime(out[col])
        return out
    return tuple(row)


def _adapt_sql_for_sqlite(sql: str) -> str:
    return sql.replace("%s", "?")


def _adapt_params_for_sqlite(params):
    if params is None:
        return ()
    out = []
    for p in params:
        if isinstance(p, datetime):
            out.append(p.strftime("%Y-%m-%d %H:%M:%S"))
        elif hasattr(p, "isoformat") and not isinstance(p, (str, bytes)):
            out.append(p.isoformat())
        else:
            out.append(p)
    return tuple(out)


class _SQLiteCursorAdapter:
    """Thin adapter exposing the mysql-connector cursor interface over sqlite3."""

    def __init__(self, raw_cursor: sqlite3.Cursor, dictionary: bool = True) -> None:
        self._cursor = raw_cursor
        self._dictionary = dictionary

    @property
    def lastrowid(self) -> int:
        return int(self._cursor.lastrowid or 0)

    @property
    def rowcount(self) -> int:
        return int(self._cursor.rowcount)

    def execute(self, sql: str, params=None):
        adapted_sql = _adapt_sql_for_sqlite(sql)
        adapted_params = _adapt_params_for_sqlite(params)
        return self._cursor.execute(adapted_sql, adapted_params)

    def executemany(self, sql: str, seq_of_params):
        adapted_sql = _adapt_sql_for_sqlite(sql)
        adapted_seq = [_adapt_params_for_sqlite(p) for p in seq_of_params]
        return self._cursor.executemany(adapted_sql, adapted_seq)

    def fetchone(self):
        return _normalize_row(self._cursor.fetchone(), self._dictionary)

    def fetchall(self):
        return [_normalize_row(r, self._dictionary) for r in self._cursor.fetchall()]

    def close(self) -> None:
        self._cursor.close()


class _SQLiteConnectionAdapter:
    """Thin adapter exposing the mysql-connector connection interface over sqlite3."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def cursor(self, dictionary: bool = True) -> _SQLiteCursorAdapter:
        return _SQLiteCursorAdapter(self._conn.cursor(), dictionary=dictionary)

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        self._conn.close()


class _PostgresCursorAdapter:
    """Thin adapter exposing the mysql-connector cursor interface over psycopg2."""

    def __init__(self, raw_cursor, dictionary: bool = True) -> None:
        self._cursor = raw_cursor
        self._dictionary = dictionary
        self._lastrowid = 0

    @property
    def lastrowid(self) -> int:
        return self._lastrowid

    @property
    def rowcount(self) -> int:
        return int(self._cursor.rowcount)

    def execute(self, sql: str, params=None):
        self._lastrowid = 0
        stripped = sql.strip().rstrip(";")
        wants_id = bool(_RETURNING_ID_TABLES.match(stripped)) and "RETURNING" not in stripped.upper()
        exec_sql = f"{stripped} RETURNING id" if wants_id else sql
        res = self._cursor.execute(exec_sql, params if params is not None else None)
        if wants_id:
            row = self._cursor.fetchone()
            if row is not None:
                self._lastrowid = int(row["id"] if isinstance(row, dict) else row[0])
        return res

    def executemany(self, sql: str, seq_of_params):
        self._lastrowid = 0
        return self._cursor.executemany(sql, seq_of_params)

    def fetchone(self):
        return _normalize_row(self._cursor.fetchone(), self._dictionary)

    def fetchall(self):
        return [_normalize_row(r, self._dictionary) for r in self._cursor.fetchall()]

    def close(self) -> None:
        self._cursor.close()


class _PostgresConnectionAdapter:
    """Thin adapter exposing the mysql-connector connection interface over psycopg2."""

    def __init__(self, conn) -> None:
        self._conn = conn

    def cursor(self, dictionary: bool = True) -> _PostgresCursorAdapter:
        factory = psycopg2.extras.RealDictCursor if dictionary else None
        return _PostgresCursorAdapter(self._conn.cursor(cursor_factory=factory), dictionary=dictionary)

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        self._conn.close()


_pg_pool_lock = threading.Lock()
_pg_pool = None
_pg_pool_dsn: str | None = None


def _postgres_connect_kwargs() -> dict:
    dsn = Config.DATABASE_URL
    kwargs: dict = {
        "connect_timeout": 10,
        "keepalives": 1,
        "keepalives_idle": 30,
        "keepalives_interval": 10,
        "keepalives_count": 3,
    }
    if dsn and "sslmode=" not in dsn.lower():
        kwargs["sslmode"] = "require"
    return kwargs


def _get_postgres_pool():
    global _pg_pool, _pg_pool_dsn
    if ThreadedConnectionPool is None:
        return None
    dsn = Config.DATABASE_URL
    if not dsn:
        raise DatabaseUnavailableError("DATABASE_URL is not configured for PostgreSQL.")
    with _pg_pool_lock:
        if _pg_pool is not None and _pg_pool_dsn == dsn and not _pg_pool.closed:
            return _pg_pool
        _pg_pool = ThreadedConnectionPool(minconn=1, maxconn=6, dsn=dsn, **_postgres_connect_kwargs())
        _pg_pool_dsn = dsn
        return _pg_pool


def connect_postgres_raw():
    """Open a raw psycopg2 connection to Neon / PostgreSQL using `Config.DATABASE_URL`."""
    if psycopg2 is None:
        raise DatabaseUnavailableError(
            "PostgreSQL driver (`psycopg2-binary`) is not installed. Run `pip install psycopg2-binary`."
        )
    dsn = Config.DATABASE_URL
    if not dsn:
        raise DatabaseUnavailableError("DATABASE_URL is not configured for PostgreSQL.")
    return psycopg2.connect(dsn, **_postgres_connect_kwargs())


def _is_pg_conn_alive(raw_conn) -> bool:
    """Fast liveness probe so Neon idle-closed SSL sockets are replaced transparently."""
    if raw_conn is None or raw_conn.closed:
        return False
    cur = None
    try:
        cur = raw_conn.cursor()
        cur.execute("SELECT 1")
        cur.fetchone()
        raw_conn.rollback()
        return True
    except PostgresError:
        return False
    finally:
        if cur is not None:
            try:
                cur.close()
            except Exception:
                pass


@contextmanager
def get_db_connection() -> Iterator:
    """Open (or borrow healthy connection from pool) with safe rollback & return/close."""
    if is_postgres():
        pool = None
        raw_conn = None
        from_pool = False
        try:
            try:
                pool = _get_postgres_pool()
            except (PostgresOperationalError, PostgresInterfaceError, PostgresError) as pool_exc:
                _logger.warning("PostgreSQL pool init failed (%s); falling back to direct connect", pool_exc)
                pool = None

            if pool is not None:
                raw_conn = pool.getconn()
                from_pool = True
                if not _is_pg_conn_alive(raw_conn):
                    try:
                        pool.putconn(raw_conn, close=True)
                    except Exception:
                        pass
                    raw_conn = connect_postgres_raw()
                    from_pool = False
            else:
                raw_conn = connect_postgres_raw()

            yield _PostgresConnectionAdapter(raw_conn)
        except (PostgresOperationalError, PostgresInterfaceError) as exc:
            _logger.warning("PostgreSQL connection error: %s", exc)
            if raw_conn is not None and not raw_conn.closed:
                try:
                    raw_conn.rollback()
                except Exception:
                    pass
            if pool is not None and raw_conn is not None and from_pool:
                try:
                    pool.putconn(raw_conn, close=True)
                except Exception:
                    pass
                raw_conn = None
                from_pool = False
            raise DatabaseUnavailableError(
                "Unable to connect to the PostgreSQL (Neon) database. "
                "Please wait a moment and try again."
            ) from exc
        finally:
            if raw_conn is not None:
                if pool is not None and from_pool:
                    try:
                        if not raw_conn.closed:
                            raw_conn.rollback()
                        pool.putconn(raw_conn, close=bool(raw_conn.closed))
                    except Exception:
                        pass
                elif not raw_conn.closed:
                    raw_conn.close()
        return

    if is_sqlite():
        db_path = Path(Config.SQLITE_PATH)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        raw_conn = None
        try:
            raw_conn = sqlite3.connect(str(db_path), timeout=15)
            raw_conn.row_factory = sqlite3.Row
            raw_conn.execute("PRAGMA foreign_keys = ON;")
            yield _SQLiteConnectionAdapter(raw_conn)
        except sqlite3.Error as exc:
            if raw_conn is not None:
                raw_conn.rollback()
            raise DatabaseUnavailableError(
                "Unable to access the local SQLite database file."
            ) from exc
        finally:
            if raw_conn is not None:
                raw_conn.close()
        return

    conn = None
    try:
        conn = mysql.connector.connect(**Config.mysql_connection_params())
        yield conn
    except MySQLError as exc:
        if conn is not None and conn.is_connected():
            conn.rollback()
        raise DatabaseUnavailableError(
            "Unable to connect to the MySQL database. Ensure MySQL is running and "
            "your `.env` credentials are configured."
        ) from exc
    finally:
        if conn is not None and conn.is_connected():
            conn.close()


@contextmanager
def get_db_cursor(dictionary: bool = True, commit: bool = False):
    """Yield a database cursor; optionally commit on normal exit."""
    with get_db_connection() as conn:
        cursor = conn.cursor(dictionary=dictionary)
        try:
            yield cursor
            if commit:
                conn.commit()
        except Exception:
            if commit:
                conn.rollback()
            raise
        finally:
            cursor.close()
