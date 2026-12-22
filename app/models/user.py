from datetime import datetime
import hashlib
import hmac

from flask import current_app
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db


LEGACY_PASSWORD_ITERATIONS = 200000


def _verify_password(password, encoded):
    if not isinstance(password, str) or not encoded:
        return False

    if encoded.startswith(("scrypt:", "pbkdf2:")):
        try:
            return check_password_hash(encoded, password)
        except ValueError:
            return False

    if "$" not in encoded:
        return False

    salt, expected = encoded.split("$", 1)
    if len(expected) != 64:
        return False
    try:
        int(expected, 16)
    except ValueError:
        return False
    probe = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        LEGACY_PASSWORD_ITERATIONS,
    ).hex()
    return hmac.compare_digest(probe, expected)


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="operator", index=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    def set_password(self, password):
        if not isinstance(password, str) or not password:
            raise ValueError("Password must not be empty.")
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return _verify_password(password, self.password_hash)

    @property
    def needs_password_rehash(self):
        return not self.password_hash.startswith("scrypt:")

    @classmethod
    def seed_admin_from_env(cls):
        if not current_app.config.get("BOOTSTRAP_ADMIN_ENABLED", False):
            return False

        username = (current_app.config.get("ADMIN_USERNAME") or "").strip()
        password = current_app.config.get("ADMIN_PASSWORD") or ""
        if not username or not password:
            raise RuntimeError(
                "Admin bootstrap is enabled, but ADMIN_USERNAME or ADMIN_PASSWORD is missing."
            )
        existing = cls.query.filter_by(username=username).first()
        if existing:
            return False
        admin = cls(username=username, role="admin", is_active=True)
        admin.set_password(password)
        db.session.add(admin)
        db.session.commit()
        return True
