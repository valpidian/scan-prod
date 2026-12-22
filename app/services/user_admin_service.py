"""Administrarea utilizatorilor: contul propriu (parola) și, pentru admin, conturile celorlalți.

Rolurile rămân cele existente: ``admin`` (poate modifica) și ``operator`` (doar citește zonele rezervate).
Reguli de siguranță: nimeni nu își scoate singur rolul de admin sau accesul; rămâne mereu cel puțin un admin
activ; utilizatorul de serviciu ``mcp-agent`` nu se administrează de aici.
"""
from __future__ import annotations

import re

from app.extensions import db
from app.models.user import User
from app.services.mcp.access import AGENT_USERNAME

ROLES = ("admin", "operator")
PASSWORD_MIN = 8
_USERNAME = re.compile(r"^[A-Za-z0-9._-]{3,80}$")


class UserAdminError(ValueError):
    """Eroare afișabilă."""


def _check_password(password: str) -> str:
    if not isinstance(password, str) or len(password) < PASSWORD_MIN:
        raise UserAdminError(f"Parola trebuie să aibă cel puțin {PASSWORD_MIN} caractere.")
    return password


def change_own_password(user: User, current: str, new: str, confirm: str) -> None:
    if not user.check_password(current or ""):
        raise UserAdminError("Parola actuală nu este corectă.")
    if new != confirm:
        raise UserAdminError("Parola nouă și confirmarea nu coincid.")
    user.set_password(_check_password(new))
    db.session.commit()


def list_users() -> list[User]:
    return User.query.filter(User.username != AGENT_USERNAME).order_by(User.username).all()


def _managed(user_id: int) -> User:
    user = db.session.get(User, user_id)
    if user is None or user.username == AGENT_USERNAME:
        raise UserAdminError("Utilizator inexistent.")
    return user


def _active_admins() -> int:
    return User.query.filter(User.role == "admin", User.is_active.is_(True), User.username != AGENT_USERNAME).count()


def create_user(username: str, role: str, password: str) -> User:
    username = (username or "").strip()
    if not _USERNAME.match(username) or username == AGENT_USERNAME:
        raise UserAdminError("Nume de utilizator: 3–80 de caractere (litere, cifre, punct, liniuță, underscore).")
    if role not in ROLES:
        raise UserAdminError("Rol necunoscut.")
    if User.query.filter(db.func.lower(User.username) == username.lower()).first():
        raise UserAdminError(f"Există deja utilizatorul „{username}”.")
    user = User(username=username, role=role, is_active=True)
    user.set_password(_check_password(password))
    db.session.add(user)
    db.session.commit()
    return user


def update_user(user_id: int, acting: User, role: str | None = None, active: bool | None = None) -> User:
    user = _managed(user_id)
    if user.id == acting.id and ((role is not None and role != user.role) or active is False):
        raise UserAdminError("Nu îți poți schimba singur rolul sau dezactiva contul.")
    if role is not None and role not in ROLES:
        raise UserAdminError("Rol necunoscut.")
    loses_admin = user.role == "admin" and user.is_active and ((role is not None and role != "admin") or active is False)
    if loses_admin and _active_admins() <= 1:
        raise UserAdminError("Trebuie să rămână cel puțin un administrator activ.")
    if role is not None:
        user.role = role
    if active is not None:
        user.is_active = bool(active)
    db.session.commit()
    return user


def reset_password(user_id: int, password: str) -> User:
    user = _managed(user_id)
    user.set_password(_check_password(password))
    db.session.commit()
    return user
