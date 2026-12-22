from flask import current_app
from app.extensions import db


class AISecretStorageError(RuntimeError):
    pass


def _fernet():
    from cryptography.fernet import Fernet

    key = current_app.config.get("FERNET_KEY")
    if not key:
        return None
    try:
        return Fernet(key)
    except (TypeError, ValueError) as exc:
        raise AISecretStorageError("FERNET_KEY is invalid.") from exc


class AIConfig(db.Model):
    __tablename__ = "ai_config"

    id = db.Column(db.Integer, primary_key=True)
    provider = db.Column(db.String(50), nullable=False, default="openai")
    _api_key = db.Column("api_key", db.Text, nullable=True)
    model = db.Column(db.String(100), nullable=False, default="gpt-4o-mini")
    prompt_template = db.Column(db.Text, nullable=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    @property
    def api_key(self):
        raw = self._api_key
        if not raw:
            return None
        f = _fernet()
        if f is None:
            raise AISecretStorageError(
                "FERNET_KEY is required to use the stored AI key."
            )
        from cryptography.fernet import InvalidToken
        try:
            return f.decrypt(raw.encode()).decode()
        except (InvalidToken, UnicodeDecodeError) as exc:
            raise AISecretStorageError(
                "The stored AI key cannot be decrypted. Configure the original "
                "FERNET_KEY or enter the key again."
            ) from exc

    @property
    def api_key_status(self):
        if not self._api_key:
            return "missing"
        f = _fernet()
        if f is None:
            return "encryption_unconfigured"
        from cryptography.fernet import InvalidToken
        try:
            f.decrypt(self._api_key.encode())
        except InvalidToken:
            return "unreadable"
        return "encrypted"

    @api_key.setter
    def api_key(self, value):
        if not value:
            self._api_key = None
            return
        f = _fernet()
        if f is None:
            raise AISecretStorageError(
                "Configure FERNET_KEY before saving an AI API key."
            )
        self._api_key = f.encrypt(value.encode()).decode()

    @staticmethod
    def get_active():
        return AIConfig.query.filter_by(is_active=True).first()
