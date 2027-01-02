"""
Centralized configuration for the Emotion-Based Selfie Analyzer.

Loads settings from environment variables (and `.env` if present) with safe
defaults for local development. No secrets are hardcoded here.
"""

from __future__ import annotations

import os
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:
    def load_dotenv(dotenv_path: Path | str | None = None, override: bool = False) -> bool:
        """Minimal built-in `.env` loader so the project runs even without python-dotenv."""
        if dotenv_path is None:
            return False
        path = Path(dotenv_path)
        if not path.is_file():
            return False
        for raw_line in path.read_text(encoding="utf-8-sig").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and (override or key not in os.environ):
                os.environ[key] = val
        return True

# Project root directory (parent of this file)
BASE_DIR = Path(__file__).resolve().parent

# Load environment variables from `.env` at the project root, if it exists
load_dotenv(BASE_DIR / ".env")


def _get_bool(env_var: str, default: bool = False) -> bool:
    raw = os.getenv(env_var)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _get_int(env_var: str, default: int) -> int:
    raw = os.getenv(env_var)
    if raw is None:
        return default
    return int(raw.strip())


def _get_float(env_var: str, default: float) -> float:
    raw = os.getenv(env_var)
    if raw is None:
        return default
    return float(raw.strip())


class Config:
    """Base application, database, ML, and filesystem configuration."""

    # --- Project Metadata ---
    APP_NAME = "Emotion-Based Selfie Analyzer"
    BASE_DIR = BASE_DIR

    # --- Flask Settings ---
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-in-production")
    FLASK_ENV = os.getenv("FLASK_ENV", "development")
    DEBUG = _get_bool("FLASK_DEBUG", default=False)
    HOST = os.getenv("FLASK_HOST", "127.0.0.1")
    PORT = _get_int("FLASK_PORT", 5000)

    # --- Session & Security Settings ---
    SESSION_COOKIE_NAME = os.getenv("SESSION_COOKIE_NAME", "esa_session")
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _get_bool("SESSION_COOKIE_SECURE", default=False)
    PERMANENT_SESSION_LIFETIME_HOURS = _get_int("SESSION_LIFETIME_HOURS", 168)
    PASSWORD_RESET_EXPIRY_MINUTES = _get_int("PASSWORD_RESET_EXPIRY_MINUTES", 30)

    # --- Frontend Paths ---
    FRONTEND_DIR = BASE_DIR / "frontend"
    TEMPLATE_FOLDER = FRONTEND_DIR / "templates"
    STATIC_FOLDER = FRONTEND_DIR / "static"

    # --- Storage Paths ---
    DATASET_DIR = BASE_DIR / "dataset"
    DATASET_RAW_DIR = Path(os.getenv("DATASET_RAW_DIR", str(DATASET_DIR / "raw")))
    DATASET_SPLITS_DIR = Path(os.getenv("DATASET_SPLITS_DIR", str(DATASET_DIR / "splits")))
    DATASET_INSPECTION_DIR = Path(
        os.getenv("DATASET_INSPECTION_DIR", str(DATASET_DIR / "inspection"))
    )

    MODEL_DIR = Path(os.getenv("MODEL_DIR", str(BASE_DIR / "models")))
    MODEL_FILENAME = os.getenv("MODEL_FILENAME", "emotion_cnn_best.keras")
    MODEL_PATH = MODEL_DIR / MODEL_FILENAME
    CLASS_MAPPING_PATH = MODEL_DIR / "class_indices.json"
    CLASS_WEIGHTS_PATH = DATASET_SPLITS_DIR / "class_weights.json"

    UPLOAD_FOLDER = BASE_DIR / "uploads"
    REPORTS_FOLDER = BASE_DIR / "reports"
    ML_EVALUATION_DIR = BASE_DIR / "ml" / "evaluation"
    DATABASE_DIR = BASE_DIR / "database"

    # --- Upload Validation ---
    MAX_CONTENT_LENGTH_MB = _get_int("MAX_CONTENT_LENGTH_MB", 10)
    MAX_CONTENT_LENGTH = MAX_CONTENT_LENGTH_MB * 1024 * 1024
    ALLOWED_IMAGE_EXTENSIONS = {
        ext.strip().lower().lstrip(".")
        for ext in os.getenv("ALLOWED_IMAGE_EXTENSIONS", "jpg,jpeg,png").split(",")
        if ext.strip()
    }

    # --- ML / FER-2013 Dataset Constants ---
    EXPECTED_IMAGE_SIZE = (48, 48)
    EXPECTED_COLOR_MODE = "grayscale"
    EXPECTED_NUM_CLASSES = 7
    EXPECTED_CLASSES = (
        "angry",
        "disgust",
        "fear",
        "happy",
        "neutral",
        "sad",
        "surprise",
    )
    VALIDATION_SPLIT_RATIO = _get_float("VALIDATION_SPLIT_RATIO", 0.15)
    RANDOM_SEED = _get_int("RANDOM_SEED", 42)

    # --- Database Settings (supports 'postgres'/Neon, 'mysql', or local 'sqlite') ---
    DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
    if DATABASE_URL.startswith("postgres://"):
        DATABASE_URL = "postgresql://" + DATABASE_URL[len("postgres://"):]
    _raw_engine = os.getenv("DB_ENGINE", "").strip().lower()
    if _raw_engine in {"postgres", "postgresql"}:
        DB_ENGINE = "postgres"
    elif _raw_engine in {"mysql", "sqlite"} and not (
        _raw_engine == "sqlite" and DATABASE_URL.startswith("postgresql://")
    ):
        DB_ENGINE = _raw_engine
    elif DATABASE_URL.startswith("postgresql://"):
        DB_ENGINE = "postgres"
    else:
        DB_ENGINE = _raw_engine or "mysql"
    SQLITE_PATH = Path(os.getenv("SQLITE_PATH", str(DATABASE_DIR / "app.db")))
    DB_HOST = os.getenv("DB_HOST", "127.0.0.1")

    # --- Optional Admin Audit Settings (comma-separated usernames/emails) ---
    ADMIN_USERNAMES = {
        u.strip().lower()
        for u in os.getenv("ADMIN_USERNAMES", "").split(",")
        if u.strip()
    }
    ADMIN_EMAILS = {
        e.strip().lower()
        for e in os.getenv("ADMIN_EMAILS", "").split(",")
        if e.strip()
    }

    # --- Optional Gemini AI Settings (unlocks general Q&A for ANY doubt) ---
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
    DB_PORT = _get_int("DB_PORT", 3306)
    DB_USER = os.getenv("DB_USER", "root")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")
    DB_NAME = os.getenv("DB_NAME", "emotion_selfie_analyzer")
    DB_CHARSET = os.getenv("DB_CHARSET", "utf8mb4")
    DB_SSL_REQUIRED = _get_bool("DB_SSL_REQUIRED", default=False)
    DB_SSL_CA = os.getenv("DB_SSL_CA", "").strip()

    @classmethod
    def mysql_connection_params(cls) -> dict:
        """Return keyword arguments suitable for `mysql.connector.connect()`."""
        params: dict = {
            "host": cls.DB_HOST,
            "port": cls.DB_PORT,
            "user": cls.DB_USER,
            "password": cls.DB_PASSWORD,
            "database": cls.DB_NAME,
            "charset": cls.DB_CHARSET,
        }
        if cls.DB_SSL_CA:
            params["ssl_ca"] = cls.DB_SSL_CA
            params["ssl_verify_cert"] = True
        elif cls.DB_SSL_REQUIRED:
            params["ssl_disabled"] = False
            params["ssl_verify_cert"] = False
        return params

    @classmethod
    def ensure_runtime_dirs(cls) -> None:
        """Ensure required runtime directories exist without touching raw data."""
        for directory in (
            cls.DATASET_RAW_DIR,
            cls.DATASET_SPLITS_DIR,
            cls.DATASET_INSPECTION_DIR,
            cls.MODEL_DIR,
            cls.UPLOAD_FOLDER,
            cls.REPORTS_FOLDER,
            cls.ML_EVALUATION_DIR,
        ):
            directory.mkdir(parents=True, exist_ok=True)


class DevelopmentConfig(Config):
    """Local development configuration."""

    DEBUG = True


class ProductionConfig(Config):
    """Production configuration."""

    DEBUG = False


CONFIG_MAP = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
}


def get_config(env_name: str | None = None) -> type[Config]:
    """Resolve configuration class by environment name."""
    selected = (env_name or os.getenv("FLASK_ENV", "development")).strip().lower()
    return CONFIG_MAP.get(selected, Config)
