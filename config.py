import os
from pathlib import Path

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "").strip() or None
    DEBUG = os.getenv("DEBUG", "false").lower() in {"1", "true", "yes", "on"}
    HOST = os.getenv("HOST", "127.0.0.1")
    PORT = int(os.getenv("PORT", "5055"))
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL",
        f"sqlite:///{BASE_DIR / 'instance' / 'scan_pret.db'}",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ECHO = os.getenv("SQLALCHEMY_ECHO", "false").lower() in {"1", "true", "yes", "on"}
    # SQLite: timeout la lock contention (scraping thread + web thread)
    SQLALCHEMY_ENGINE_OPTIONS = {
        "connect_args": {"timeout": 30},
        "pool_pre_ping": True,
    }
    ALLOW_RUNTIME_SCHEMA_CHANGES = os.getenv("ALLOW_RUNTIME_SCHEMA_CHANGES", "false").lower() in {"1", "true", "yes", "on"}
    BOOTSTRAP_ADMIN_ENABLED = os.getenv("BOOTSTRAP_ADMIN_ENABLED", "false").lower() in {"1", "true", "yes", "on"}
    ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "")
    ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")
    SLOW_QUERY_MS = int(os.getenv("SLOW_QUERY_MS", "250"))
    _fernet_key = os.getenv("FERNET_KEY", "")
    FERNET_KEY = _fernet_key.encode() if _fernet_key else None
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "false").lower() in {"1", "true", "yes", "on"}
    # Publicare pe server web (vezi docs/project/Publicare_server_web.md).
    # PUBLIC_URL: adresa publică, de ex. https://scan.domeniu.ro. Se poate schimba și din Setări → Domeniu.
    PUBLIC_URL = os.getenv("PUBLIC_URL", "").strip().rstrip("/")
    # Câte proxy-uri (nginx, Cloudflare...) stau în fața aplicației. 0 = acces direct.
    # Cu valoare > 0 se citesc X-Forwarded-For/Proto/Host: IP-ul real al clientului și https.
    TRUSTED_PROXY_HOPS = int(os.getenv("TRUSTED_PROXY_HOPS", "0") or 0)
    PREFERRED_URL_SCHEME = "https" if PUBLIC_URL.startswith("https://") else "http"
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = 3600
    MAX_CONTENT_LENGTH = 25 * 1024 * 1024
    UPLOAD_FOLDER = BASE_DIR / "uploads" / "imports"
    EXPORT_FOLDER = BASE_DIR / "uploads" / "exports"
    LOG_FOLDER = BASE_DIR / "logs"
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
    LOG_MAX_BYTES = int(os.getenv("LOG_MAX_BYTES", "1048576"))
    LOG_BACKUP_COUNT = int(os.getenv("LOG_BACKUP_COUNT", "10"))
    APP_LOG_FILE = os.getenv("APP_LOG_FILE", str(BASE_DIR / "logs" / "app.log"))
    ACCESS_LOG_FILE = os.getenv("ACCESS_LOG_FILE", str(BASE_DIR / "logs" / "access.log"))
    ERROR_LOG_FILE = os.getenv("ERROR_LOG_FILE", str(BASE_DIR / "logs" / "error.log"))
    AUDIT_LOG_FILE = os.getenv("AUDIT_LOG_FILE", str(BASE_DIR / "logs" / "audit.log"))
    # Paginare
    PRODUCTS_PER_PAGE = int(os.getenv("PRODUCTS_PER_PAGE", "50"))
