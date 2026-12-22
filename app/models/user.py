from datetime import datetime
import hashlib
import hmac
import os
import secrets

from app.extensions import db


def _hash_password(password, salt=None):
    raw_salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), raw_salt.encode("utf-8"), 200000)
    return f"{raw_salt}${digest.hex()}"


def _verify_password(password, encoded):
    if not encoded or "$" not in encoded:
        return False
    salt, expected = encoded.split("$", 1)
    probe = _hash_password(password, salt=salt).split("$", 1)[1]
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
        self.password_hash = _hash_password(password)

    def check_password(self, password):
        return _verify_password(password, self.password_hash)

    @classmethod
    def seed_admin_from_env(cls):
        username = (os.getenv("ADMIN_USERNAME") or "").strip()
        password = (os.getenv("ADMIN_PASSWORD") or "").strip()
        if not username or not password:
            return
        existing = cls.query.filter_by(username=username).first()
        if existing:
            return
        admin = cls(username=username, role="admin", is_active=True)
        admin.set_password(password)
        db.session.add(admin)
        db.session.commit()
