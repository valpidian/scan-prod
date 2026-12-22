import hashlib
import os
import tempfile
import unittest
from io import BytesIO

from cryptography.fernet import Fernet
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from werkzeug.datastructures import FileStorage

from app import create_app, _validate_security_config
from app.extensions import db
from app.models.ai_config import AIConfig, AISecretStorageError
from app.models.competitor import Competitor
from app.models.competitor_product import CompetitorProduct
from app.models.price_history import PriceHistory
from app.models.user import LEGACY_PASSWORD_ITERATIONS, User
from app.services.csv_import_service import import_csv
from app.utils.auth import safe_redirect_target


class TestConfig:
    TESTING = True
    SECRET_KEY = "test-key-not-for-production"
    DEBUG = False
    HOST = "127.0.0.1"
    PORT = 5055
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"connect_args": {"timeout": 30}, "pool_pre_ping": True}
    WTF_CSRF_ENABLED = False
    WTF_CSRF_TIME_LIMIT = 3600
    MAX_CONTENT_LENGTH = 25 * 1024 * 1024
    ALLOW_RUNTIME_SCHEMA_CHANGES = True
    BOOTSTRAP_ADMIN_ENABLED = False
    ADMIN_USERNAME = ""
    ADMIN_PASSWORD = ""
    FERNET_KEY = None
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = False
    SLOW_QUERY_MS = 250
    PRODUCTS_PER_PAGE = 50
    LOG_LEVEL = "INFO"
    LOG_MAX_BYTES = 100000
    LOG_BACKUP_COUNT = 1


class SecurityAndDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.TemporaryDirectory()
        root = cls.temp_dir.name
        TestConfig.UPLOAD_FOLDER = os.path.join(root, "uploads")
        TestConfig.EXPORT_FOLDER = os.path.join(root, "exports")
        TestConfig.LOG_FOLDER = os.path.join(root, "logs")
        TestConfig.APP_LOG_FILE = os.path.join(root, "logs", "app.log")
        TestConfig.ACCESS_LOG_FILE = os.path.join(root, "logs", "access.log")
        TestConfig.ERROR_LOG_FILE = os.path.join(root, "logs", "error.log")
        TestConfig.AUDIT_LOG_FILE = os.path.join(root, "logs", "audit.log")
        cls.app = create_app(TestConfig)

    @classmethod
    def tearDownClass(cls):
        with cls.app.app_context():
            db.session.remove()
            db.drop_all()
            db.engine.dispose()
        cls.temp_dir.cleanup()

    def setUp(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()
            db.create_all()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()

    def _add_competitor(self):
        competitor = Competitor(
            internal_code="CMP001",
            source_url="https://shop.example/",
            source_host="shop.example",
            display_name="Example Shop",
        )
        db.session.add(competitor)
        db.session.commit()

    def test_secret_key_rejects_missing_and_placeholder_values(self):
        with self.assertRaises(RuntimeError):
            _validate_security_config({"SECRET_KEY": None})
        with self.assertRaises(RuntimeError):
            _validate_security_config({"SECRET_KEY": "change-me-generate-a-long-random-secret"})
        _validate_security_config({"SECRET_KEY": "stable-random-test-secret"})

    def test_legacy_password_is_rehashed_to_werkzeug_scrypt(self):
        password = "test password"
        salt = "a" * 32
        legacy_hash = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt.encode("utf-8"),
            LEGACY_PASSWORD_ITERATIONS,
        ).hex()
        user = User(username="legacy", password_hash=f"{salt}${legacy_hash}")

        self.assertTrue(user.check_password(password))
        self.assertTrue(user.needs_password_rehash)
        user.set_password(password)
        self.assertTrue(user.password_hash.startswith("scrypt:"))
        self.assertFalse(user.needs_password_rehash)
        self.assertTrue(user.check_password(password))
        self.assertFalse(user.check_password("incorrect"))

    def test_ai_keys_are_never_stored_or_returned_as_plaintext(self):
        config = AIConfig()
        config._api_key = "legacy-cleartext"
        self.app.config["FERNET_KEY"] = None

        with self.app.app_context():
            self.assertEqual(config.api_key_status, "encryption_unconfigured")
            with self.assertRaises(AISecretStorageError):
                _ = config.api_key
            with self.assertRaises(AISecretStorageError):
                config.api_key = "new-secret"

            key = Fernet.generate_key()
            self.app.config["FERNET_KEY"] = key
            config.api_key = "replacement-secret"
            self.assertNotEqual(config._api_key, "replacement-secret")
            self.assertEqual(config.api_key_status, "encrypted")
            self.assertEqual(config.api_key, "replacement-secret")

            config._api_key = "legacy-cleartext"
            self.assertEqual(config.api_key_status, "unreadable")
            with self.assertRaises(AISecretStorageError):
                _ = config.api_key

    def test_redirect_target_only_accepts_internal_paths(self):
        with self.app.test_request_context("/auth/login"):
            self.assertEqual(safe_redirect_target("/products/?page=2"), "/products/?page=2")
            self.assertEqual(safe_redirect_target("//evil.example"), "/")
            self.assertEqual(safe_redirect_target("https://evil.example"), "/")
            self.assertEqual(safe_redirect_target("/\\\\evil.example"), "/")

    def test_sqlite_foreign_keys_are_enabled_for_price_history(self):
        with self.app.app_context():
            enabled = db.session.execute(text("PRAGMA foreign_keys")).scalar_one()
            self.assertEqual(enabled, 1)
            db.session.add(PriceHistory(product_id=999999, pret=1.0))
            with self.assertRaises(IntegrityError):
                db.session.flush()
            db.session.rollback()

    def test_csv_import_accepts_case_insensitive_headers(self):
        with self.app.app_context():
            self._add_competitor()
            upload = FileStorage(
                stream=BytesIO(b"SKU,TITLE,PRET\nA-1,Widget,12.50\n"),
                filename="../../products.csv",
            )

            imported = import_csv(upload, "CMP001")

            self.assertEqual(imported, 1)
            product = CompetitorProduct.query.filter_by(sku="A-1").one()
            self.assertEqual(product.title, "Widget")
            self.assertEqual(product.pret, 12.5)

    def test_csv_import_rejects_invalid_rows_without_partial_writes(self):
        with self.app.app_context():
            self._add_competitor()
            upload = FileStorage(
                stream=BytesIO(b"sku,title,pret\nGOOD,Valid,10\n,Bad,20\n"),
                filename="products.csv",
            )

            with self.assertRaisesRegex(ValueError, "Import anulat"):
                import_csv(upload, "CMP001")

            self.assertEqual(CompetitorProduct.query.count(), 0)
            self.assertEqual(PriceHistory.query.count(), 0)


if __name__ == "__main__":
    unittest.main()
