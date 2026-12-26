"""Environment-driven configuration. No secrets are stored in source control."""
import hashlib
import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _bool(name, default=False):
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def _database_uri():
    url = os.getenv("DATABASE_URL")
    if url:
        return url
    user, pwd = os.getenv("MYSQL_USER"), os.getenv("MYSQL_PASSWORD")
    if user and pwd is not None:
        from urllib.parse import quote_plus
        host = os.getenv("MYSQL_HOST", "127.0.0.1")
        port = os.getenv("MYSQL_PORT", "3306")
        db = os.getenv("MYSQL_DATABASE", "smarthire")
        return f"mysql+pymysql://{quote_plus(user)}:{quote_plus(pwd)}@{host}:{port}/{db}?charset=utf8mb4"
    # Development-only convenience when MySQL is not configured.
    return "sqlite:///" + str(BASE_DIR / "instance" / "smarthire_dev.db")


# SHA-256 of a key that was once committed in .env.example. It is public, so it must never be used again.
_LEAKED_KEY_HASHES = {"bc41e52601240a13eb41b05792aa638a205415208f670b98f0bf5c323c3af40e"}
_PLACEHOLDER_KEYS = {"change-me", "changeme", "secret", "your-secret-key"}


def secret_key_problem(key):
    """Why a configured SECRET_KEY is unsafe, or None if it is acceptable."""
    if hashlib.sha256(key.encode()).hexdigest() in _LEAKED_KEY_HASHES:
        return "it was published in the repository"
    if key.lower() in _PLACEHOLDER_KEYS or len(key) < 32:
        return "it is a placeholder or shorter than 32 characters"
    return None


class Config:
    BASE_DIR_INSTANCE = BASE_DIR / "instance"
    ENV_NAME = os.getenv("FLASK_ENV", "development")
    SECRET_KEY = os.getenv("SECRET_KEY") or secrets.token_hex(32)  # random per run if unset (dev only)
    SECRET_KEY_FROM_ENV = bool(os.getenv("SECRET_KEY"))
    SQLALCHEMY_DATABASE_URI = _database_uri()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}

    UPLOAD_FOLDER = str((BASE_DIR / os.getenv("UPLOAD_FOLDER", "uploads")).resolve())
    MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "5"))
    MAX_CONTENT_LENGTH = 60 * 1024 * 1024  # whole request cap (multi-file)
    ALLOWED_EXTENSIONS = {"pdf", "docx"}
    ALLOWED_MIME = {
        "pdf": {"application/pdf", "application/x-pdf", "application/octet-stream"},
        "docx": {
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "application/zip", "application/octet-stream",
        },
    }

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _bool("SESSION_COOKIE_SECURE", False)
    REMEMBER_COOKIE_HTTPONLY = True
    PERMANENT_SESSION_LIFETIME = 60 * 60 * 8
    WTF_CSRF_TIME_LIMIT = 60 * 60 * 8
    ALLOW_REGISTRATION = _bool("ALLOW_REGISTRATION", True)

    RATELIMIT_STORAGE_URI = "memory://"
    RATELIMIT_ENABLED = True

    EMBEDDING_BACKEND = os.getenv("EMBEDDING_BACKEND", "auto")
    SBERT_MODEL = os.getenv("SBERT_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
    SPACY_MODEL = os.getenv("SPACY_MODEL", "en_core_web_sm")
    SKILLS_FILE = str(BASE_DIR / "config" / "skills.json")
    EDUCATION_FILE = str(BASE_DIR / "config" / "education.json")

    LLM_PROVIDER = os.getenv("LLM_PROVIDER", "").strip().lower()
    LLM_API_KEY = os.getenv("LLM_API_KEY", "")
    LLM_MODEL = os.getenv("LLM_MODEL", "")
    LLM_BASE_URL = os.getenv("LLM_BASE_URL", "")
    LLM_SEND_PII = _bool("LLM_SEND_PII", False)
    AGENT_MAX_STEPS = 5
    AGENT_TIMEOUT_SECONDS = 25
    AGENT_QUERY_LIMIT = 50
    AGENT_MAX_MESSAGE_CHARS = 6000

    PAGE_SIZE = 10
    ALGORITHM_VERSION = "hybrid-v1.0"


class TestingConfig(Config):
    TESTING = True
    SECRET_KEY = "test-secret-key"
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    SQLALCHEMY_ENGINE_OPTIONS = {}
    WTF_CSRF_ENABLED = False
    RATELIMIT_ENABLED = False
    EMBEDDING_BACKEND = "hashing"
    LLM_PROVIDER = ""
    ALLOW_REGISTRATION = True
