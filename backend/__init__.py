"""
Backend Flask application factory.

Wires together:
- Landing page, authentication (MySQL + Werkzeug hashing + Flask sessions + CSRF),
  protected user dashboard, profile management, and quick-analysis status page.
- `/api/health` returning real filesystem status (no fake predictions or accuracies).
"""

from __future__ import annotations

import os
from datetime import timedelta
from pathlib import Path
import socket
import sqlite3
import threading

from flask import Flask, g, jsonify, render_template, request, send_from_directory, session

from backend.routes.activity import activity_bp
from backend.routes.analyzer import analyzer_bp
from backend.routes.assistant import assistant_bp
from backend.routes.auth import auth_bp
from backend.routes.dashboard import dashboard_bp
from backend.routes.main import main_bp
from backend.routes.wellness import wellness_bp
from backend.services.activity_service import ensure_activity_schema_and_views
from backend.services.auth_service import get_user_by_id
from backend.services.db import DatabaseUnavailableError
from backend.utils.security import USER_SESSION_KEY, generate_csrf_token, is_admin_user
from config import Config, get_config


def _detect_lan_ip() -> str | None:
    """Best-effort local Wi-Fi/LAN IPv4 detection with zero network traffic."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("10.255.255.255", 1))
        ip = sock.getsockname()[0]
        if ip and not ip.startswith("127.") and not ip.startswith("169.254."):
            return ip
    except OSError:
        return None
    finally:
        sock.close()
    return None


def _ensure_sqlite_initialized(cfg: type[Config]) -> None:
    """Create SQLite tables automatically on first boot (essential for fresh cloud deploys)."""
    if cfg.DB_ENGINE != "sqlite":
        return
    db_path = Path(cfg.SQLITE_PATH)
    schema_path = Path(cfg.DATABASE_DIR) / "schema_sqlite.sql"
    if not schema_path.is_file():
        return
    needs_init = not db_path.is_file()
    if not needs_init:
        try:
            conn = sqlite3.connect(str(db_path))
            try:
                cur = conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='users'"
                )
                needs_init = cur.fetchone() is None
            finally:
                conn.close()
        except sqlite3.Error:
            needs_init = True
    if needs_init:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        sql_script = schema_path.read_text(encoding="utf-8")
        conn = sqlite3.connect(str(db_path))
        try:
            conn.executescript(sql_script)
            conn.commit()
        finally:
            conn.close()


def _ensure_mysql_initialized(cfg: type[Config]) -> None:
    """Create MySQL tables automatically on first boot against a fresh cloud DB."""
    if cfg.DB_ENGINE != "mysql":
        return
    schema_path = Path(cfg.DATABASE_DIR) / "schema.sql"
    if not schema_path.is_file():
        return
    try:
        import mysql.connector

        conn = mysql.connector.connect(**cfg.mysql_connection_params())
        try:
            cursor = conn.cursor()
            try:
                cursor.execute("SHOW TABLES LIKE 'users'")
                if cursor.fetchone() is not None:
                    return
                sql_script = schema_path.read_text(encoding="utf-8")
                for statement in sql_script.split(";"):
                    lines = [
                        ln for ln in statement.splitlines()
                        if ln.strip() and not ln.strip().startswith("--")
                    ]
                    cleaned = "\n".join(lines).strip()
                    if not cleaned:
                        continue
                    upper = cleaned.upper()
                    if upper.startswith("CREATE DATABASE") or upper.startswith("USE "):
                        continue
                    cursor.execute(cleaned)
                conn.commit()
            finally:
                cursor.close()
        finally:
            conn.close()
    except Exception:
        # Don't crash app startup on transient DB outages; routes return 503 cleanly.
        return


def _ensure_postgres_initialized(cfg: type[Config]) -> None:
    """Create Neon/PostgreSQL tables automatically on first boot against a fresh DB."""
    if cfg.DB_ENGINE != "postgres" or not cfg.DATABASE_URL:
        return
    schema_path = Path(cfg.DATABASE_DIR) / "schema_postgres.sql"
    if not schema_path.is_file():
        return
    try:
        from backend.services.db import connect_postgres_raw

        conn = connect_postgres_raw()
        try:
            cursor = conn.cursor()
            try:
                cursor.execute(
                    "SELECT 1 FROM information_schema.tables "
                    "WHERE table_schema = 'public' AND table_name = 'users'"
                )
                if cursor.fetchone() is not None:
                    return
                sql_script = schema_path.read_text(encoding="utf-8")
                cursor.execute(sql_script)
                conn.commit()
            finally:
                cursor.close()
        finally:
            conn.close()
    except Exception:
        # Don't crash app startup on transient DB outages; routes return 503 cleanly.
        return


def create_app(config_class: type[Config] | None = None) -> Flask:
    """Create and configure the Flask application instance."""
    cfg = config_class or get_config()
    cfg.ensure_runtime_dirs()
    _ensure_sqlite_initialized(cfg)
    _ensure_mysql_initialized(cfg)
    _ensure_postgres_initialized(cfg)

    app = Flask(
        __name__,
        template_folder=str(cfg.TEMPLATE_FOLDER),
        static_folder=str(cfg.STATIC_FOLDER),
    )
    app.config.from_object(cfg)
    app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 86400 * 7  # 7-day browser caching for static UI assets
    app.permanent_session_lifetime = timedelta(hours=cfg.PERMANENT_SESSION_LIFETIME_HOURS)

    # Safely add `user_activity` table & compatibility views without touching existing rows
    try:
        ensure_activity_schema_and_views()
    except Exception:
        pass

    # Background model warm-up so first selfie analysis is fast (skipped under unittest / reloader parent)
    should_warmup = (
        not app.config.get("TESTING")
        and not getattr(cfg, "TESTING", False)
        and os.getenv("PREWARM_MODEL", "true").strip().lower() in {"1", "true", "yes", "on"}
        and (not cfg.DEBUG or os.getenv("WERKZEUG_RUN_MAIN") == "true")
    )
    if should_warmup:
        def _bg_warmup():
            from backend.services.analysis_service import warmup_models

            warmup_models()

        threading.Thread(target=_bg_warmup, name="model-warmup", daemon=True).start()

    # Register blueprints
    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(analyzer_bp)
    app.register_blueprint(assistant_bp)
    app.register_blueprint(activity_bp)
    app.register_blueprint(wellness_bp)

    @app.before_request
    def load_logged_in_user():
        g.current_user = None
        g.db_unavailable = False
        # Skip DB lookup on static assets, manifest, service worker & favicon
        if request.endpoint in {"static", "favicon", "pwa_manifest", "pwa_service_worker"} or request.path.startswith("/static/"):
            return
        user_id = session.get(USER_SESSION_KEY)
        if user_id is None:
            return
        try:
            user = get_user_by_id(int(user_id))
        except DatabaseUnavailableError:
            # Do NOT destroy the user's session during a transient MySQL outage.
            g.db_unavailable = True
            return
        except (ValueError, TypeError):
            session.pop(USER_SESSION_KEY, None)
            return
        if user is None:
            session.pop(USER_SESSION_KEY, None)
        else:
            g.current_user = user

    lan_ip = _detect_lan_ip()
    share_lan_url = f"http://{lan_ip}:{cfg.PORT}" if lan_ip else None

    @app.context_processor
    def inject_globals():
        user = g.get("current_user")
        return {
            "app_name": cfg.APP_NAME,
            "current_user": user,
            "is_admin": is_admin_user(user),
            "csrf_token": generate_csrf_token,
            "share_lan_url": share_lan_url,
        }

    @app.after_request
    def apply_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        # Prevent browser back-button from revealing cached private pages after logout
        if session.get(USER_SESSION_KEY) and not response.headers.get("Cache-Control"):
            response.headers["Cache-Control"] = "private, no-store, max-age=0"
        return response

    @app.get("/manifest.json")
    def pwa_manifest():
        return send_from_directory(
            str(cfg.STATIC_FOLDER),
            "manifest.json",
            mimetype="application/manifest+json",
        )

    @app.get("/sw.js")
    def pwa_service_worker():
        response = send_from_directory(
            str(cfg.STATIC_FOLDER),
            "sw.js",
            mimetype="application/javascript",
        )
        response.headers["Service-Worker-Allowed"] = "/"
        response.headers["Cache-Control"] = "no-cache"
        return response

    @app.get("/favicon.ico")
    def favicon():
        return send_from_directory(
            str(cfg.STATIC_FOLDER / "images"),
            "icon-192.png",
            mimetype="image/png",
        )

    @app.get("/api/health")
    def health_check():
        dataset_dir = Path(cfg.DATASET_DIR)
        raw_dir = Path(cfg.DATASET_RAW_DIR)
        extracted_ready = (dataset_dir / "train").is_dir() and (dataset_dir / "test").is_dir()
        raw_entries = (
            [p.name for p in raw_dir.iterdir() if p.name != ".gitkeep"]
            if raw_dir.exists()
            else []
        )
        inspection_report = Path(cfg.DATASET_INSPECTION_DIR) / "inspection_report.json"
        split_manifest = Path(cfg.DATASET_SPLITS_DIR) / "split_summary.json"
        model_path = Path(cfg.MODEL_PATH)

        return jsonify(
            {
                "status": "ok",
                "app_name": cfg.APP_NAME,
                "environment": cfg.FLASK_ENV,
                "dataset": {
                    "extracted_train_test_present": extracted_ready,
                    "raw_dir_has_files": len(raw_entries) > 0,
                    "raw_entries_count": len(raw_entries),
                    "inspection_report_exists": inspection_report.exists(),
                    "validation_split_exists": split_manifest.exists(),
                },
                "model": {
                    "trained_model_exists": model_path.exists(),
                    "expected_model_path": str(model_path.relative_to(cfg.BASE_DIR)),
                },
                "database": {
                    "engine": cfg.DB_ENGINE,
                    "configured": (
                        bool(cfg.DATABASE_URL)
                        if cfg.DB_ENGINE == "postgres"
                        else True
                    ),
                    "sqlite_path": str(cfg.SQLITE_PATH) if cfg.DB_ENGINE == "sqlite" else None,
                    "configured_host": cfg.DB_HOST if cfg.DB_ENGINE == "mysql" else None,
                    "configured_port": cfg.DB_PORT if cfg.DB_ENGINE == "mysql" else None,
                    "configured_database": cfg.DB_NAME if cfg.DB_ENGINE == "mysql" else None,
                },
            }
        )

    @app.errorhandler(400)
    def handle_bad_request(error):
        return (
            render_template(
                "error.html",
                code=400,
                title="Invalid Request",
                message=getattr(error, "description", "The request could not be processed."),
            ),
            400,
        )

    @app.errorhandler(404)
    def handle_not_found(_error):
        return (
            render_template(
                "error.html",
                code=404,
                title="Page Not Found",
                message="The page you requested does not exist or has moved.",
            ),
            404,
        )

    @app.errorhandler(413)
    def handle_too_large(_error):
        limit_mb = cfg.MAX_CONTENT_LENGTH_MB
        return (
            render_template(
                "error.html",
                code=413,
                title="File Too Large",
                message=f"The uploaded image exceeds the maximum allowed size of {limit_mb} MB.",
            ),
            413,
        )

    @app.errorhandler(503)
    def handle_service_unavailable(error):
        return (
            render_template(
                "error.html",
                code=503,
                title="Service Temporarily Unavailable",
                message=getattr(
                    error,
                    "description",
                    "A required service (MySQL database or trained ML model) is currently unavailable.",
                ),
            ),
            503,
        )

    @app.errorhandler(500)
    def handle_server_error(_error):
        return (
            render_template(
                "error.html",
                code=500,
                title="Something Went Wrong",
                message="An unexpected server error occurred. Please try again later.",
            ),
            500,
        )

    return app
