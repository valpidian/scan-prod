"""Setările aplicației (cheie–valoare), agenții AI conectați prin MCP și jurnalul apelurilor lor."""
from datetime import datetime

from app.extensions import db


class AppSetting(db.Model):
    __tablename__ = "app_settings"

    key = db.Column(db.String(80), primary_key=True)
    value = db.Column(db.Text, nullable=True)
    updated_by = db.Column(db.String(80), nullable=True)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class McpAgent(db.Model):
    """Un agent AI cu token propriu și nivel propriu de drepturi. Tokenul se păstrează doar ca hash SHA-256."""

    __tablename__ = "mcp_agents"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False, unique=True)
    description = db.Column(db.String(255), nullable=True)
    scope = db.Column(db.String(20), nullable=False, default="citire")
    token_hash = db.Column(db.String(64), nullable=False, unique=True, index=True)
    token_hint = db.Column(db.String(24), nullable=False)  # începutul tokenului, pentru recunoaștere
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_by = db.Column(db.String(80), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    token_created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    last_used_at = db.Column(db.DateTime, nullable=True)
    last_ip = db.Column(db.String(64), nullable=True)

    @property
    def actor(self) -> str:
        """Numele sub care apar acțiunile agentului în câmpurile „făcut de”."""
        return f"mcp:{self.name}"[:80]


class McpCall(db.Model):
    """Un apel MCP: agentul, unealta, rezultatul și durata. Argumentele nu se salvează."""

    __tablename__ = "mcp_calls"

    id = db.Column(db.Integer, primary_key=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)
    agent_name = db.Column(db.String(80), nullable=True, index=True)  # rămâne și după ștergerea agentului
    method = db.Column(db.String(40), nullable=False)
    tool = db.Column(db.String(80), nullable=True, index=True)
    ok = db.Column(db.Boolean, nullable=False, default=True)
    error_code = db.Column(db.String(60), nullable=True)
    duration_ms = db.Column(db.Integer, nullable=True)
    client_ip = db.Column(db.String(64), nullable=True)
