"""
Initialize the configured database schema (`sqlite` or `mysql`).

Reads `DB_ENGINE` from `config.py` (which loads `.env`):
  - `sqlite`: initializes `database/app.db` from `database/schema_sqlite.sql`
  - `mysql` : initializes `emotion_selfie_analyzer` from `database/schema.sql`

Usage:
    python -m database.init_db
"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import mysql.connector

from config import Config


def initialize_sqlite() -> None:
    schema_path = Path(Config.DATABASE_DIR) / "schema_sqlite.sql"
    if not schema_path.exists():
        raise FileNotFoundError(f"SQLite schema file not found: {schema_path}")

    db_path = Path(Config.SQLITE_PATH)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    sql_script = schema_path.read_text(encoding="utf-8")

    conn = sqlite3.connect(str(db_path))
    try:
        conn.executescript(sql_script)
        conn.commit()
    finally:
        conn.close()

    print(f"SQLite database initialized successfully at: {db_path}")


def initialize_mysql() -> None:
    schema_path = Path(Config.DATABASE_DIR) / "schema.sql"
    if not schema_path.exists():
        raise FileNotFoundError(f"Schema file not found: {schema_path}")

    sql_script = schema_path.read_text(encoding="utf-8")
    conn_params = Config.mysql_connection_params()
    conn_params.pop("database", None)

    conn = mysql.connector.connect(**conn_params)
    try:
        cursor = conn.cursor()
        try:
            for statement in sql_script.split(";"):
                lines = [
                    ln for ln in statement.splitlines()
                    if ln.strip() and not ln.strip().startswith("--")
                ]
                cleaned = "\n".join(lines).strip()
                if cleaned:
                    cursor.execute(cleaned)
            conn.commit()
        finally:
            cursor.close()
    finally:
        conn.close()

    print(f"MySQL database `{Config.DB_NAME}` initialized successfully from {schema_path}.")


def initialize_postgres() -> None:
    schema_path = Path(Config.DATABASE_DIR) / "schema_postgres.sql"
    if not schema_path.exists():
        raise FileNotFoundError(f"PostgreSQL schema file not found: {schema_path}")

    from backend.services.db import connect_postgres_raw

    sql_script = schema_path.read_text(encoding="utf-8")
    conn = connect_postgres_raw()
    try:
        cursor = conn.cursor()
        try:
            cursor.execute(sql_script)
            conn.commit()
        finally:
            cursor.close()
    finally:
        conn.close()

    print("Neon PostgreSQL database initialized successfully from schema_postgres.sql.")


def initialize_database() -> None:
    if Config.DB_ENGINE == "postgres":
        initialize_postgres()
    elif Config.DB_ENGINE == "sqlite":
        initialize_sqlite()
    else:
        initialize_mysql()


if __name__ == "__main__":
    try:
        initialize_database()
    except Exception as exc:
        print(f"ERROR initializing database: {exc}", file=sys.stderr)
        sys.exit(1)
