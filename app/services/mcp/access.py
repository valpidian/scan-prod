"""Accesul la MCP: agenții AI (fiecare cu token și drepturi proprii), utilizatorul de serviciu, limitele de rețea.

Tokenul în clar se întoarce o singură dată, la creare sau regenerare; în bază rămâne doar hash-ul SHA-256.
"""
from __future__ import annotations

import hashlib
import re
import secrets
from datetime import datetime

from app.extensions import db
from app.models.app_setting import McpAgent
from app.models.user import User
from app.services import settings_service
from app.services.settings_service import MCP_SCOPES

AGENT_USERNAME = "mcp-agent"
SCOPE_RANK = {"citire": 0, "operare": 1, "complet": 2}
TOKEN_PREFIX = "scanprod_"
_NAME = re.compile(r"^[\w .\-]{2,80}$", re.UNICODE)


class AgentError(ValueError):
    """Eroare afișabilă la administrarea agenților."""


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _new_token() -> str:
    return TOKEN_PREFIX + secrets.token_urlsafe(32)


def _hint(token: str) -> str:
    return token[:len(TOKEN_PREFIX) + 4] + "…"


_agents_ready = False


def agents_ready() -> bool:
    # Se reține doar rezultatul pozitiv, ca să nu se inspecteze schema la fiecare cerere.
    global _agents_ready
    if not _agents_ready:
        _agents_ready = db.inspect(db.engine).has_table("mcp_agents")
    return _agents_ready


def list_agents() -> list[McpAgent]:
    return McpAgent.query.order_by(McpAgent.name).all()


def _clean_scope(scope: str) -> str:
    if scope not in MCP_SCOPES:
        raise AgentError(f"Drepturi necunoscute: {scope}. Alege: {', '.join(MCP_SCOPES)}.")
    return scope


def create_agent(name: str, scope: str, description: str = "", user: str | None = None) -> tuple[McpAgent, str]:
    name = (name or "").strip()
    if not _NAME.match(name):
        raise AgentError("Numele agentului: 2–80 de caractere (litere, cifre, spațiu, punct, liniuță).")
    if McpAgent.query.filter(db.func.lower(McpAgent.name) == name.lower()).first():
        raise AgentError(f"Există deja un agent numit „{name}”.")
    token = _new_token()
    agent = McpAgent(name=name, scope=_clean_scope(scope), description=(description or "").strip()[:255] or None,
                     token_hash=_hash(token), token_hint=_hint(token), created_by=user)
    db.session.add(agent)
    db.session.commit()
    ensure_agent_user()
    return agent, token


def _agent(agent_id: int) -> McpAgent:
    agent = db.session.get(McpAgent, agent_id)
    if agent is None:
        raise AgentError("Agent inexistent.")
    return agent


def regenerate_token(agent_id: int) -> tuple[McpAgent, str]:
    agent = _agent(agent_id)
    token = _new_token()
    agent.token_hash, agent.token_hint, agent.token_created_at = _hash(token), _hint(token), datetime.utcnow()
    db.session.commit()
    return agent, token


def update_agent(agent_id: int, scope: str | None = None, active: bool | None = None,
                 description: str | None = None) -> McpAgent:
    agent = _agent(agent_id)
    if scope is not None:
        agent.scope = _clean_scope(scope)
    if active is not None:
        agent.is_active = bool(active)
    if description is not None:
        agent.description = description.strip()[:255] or None
    db.session.commit()
    return agent


def delete_agent(agent_id: int) -> str:
    agent = _agent(agent_id)
    name = agent.name
    db.session.delete(agent)
    db.session.commit()
    return name


def find_agent(token: str | None) -> McpAgent | None:
    """Agentul activ cu acest token. Căutarea după hash nu dezvăluie nimic util despre token."""
    if not token or not token.startswith(TOKEN_PREFIX) or len(token) > 200 or not agents_ready():
        return None
    return McpAgent.query.filter_by(token_hash=_hash(token), is_active=True).first()


def mark_used(agent: McpAgent, client_ip: str | None) -> None:
    agent.last_used_at, agent.last_ip = datetime.utcnow(), (client_ip or "")[:64] or None
    db.session.commit()


def bearer_token(header: str | None) -> str | None:
    if not header or not header.lower().startswith("bearer "):
        return None
    return header[7:].strip() or None


def ensure_agent_user() -> User:
    """Utilizatorul în numele căruia rulează cererile interne. Are o parolă aleatoare, pe care n-o știe nimeni."""
    user = User.query.filter_by(username=AGENT_USERNAME).first()
    if user is None:
        user = User(username=AGENT_USERNAME, role="admin", is_active=True)
        user.set_password(secrets.token_urlsafe(48))
        db.session.add(user)
    user.role, user.is_active = "admin", True
    db.session.commit()
    return user


def scope_allows(scope: str, required: str) -> bool:
    return SCOPE_RANK.get(scope, -1) >= SCOPE_RANK[required]


def origin_allowed(origin: str | None) -> bool:
    """Protecție DNS rebinding: o cerere cu antet Origin trece doar dacă originea e în listă."""
    if not origin:
        return True
    allowed = [o.strip().rstrip("/") for o in settings_service.get("mcp.allowed_origins").split(",") if o.strip()]
    return origin.rstrip("/") in allowed
