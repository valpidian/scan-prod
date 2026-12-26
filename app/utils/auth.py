from functools import wraps
from urllib.parse import urlsplit

from flask import abort, g, redirect, request, session, url_for

from app.models.user import User


MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
ADMIN_PATH_PREFIXES = (
    "/products/bulk-delete",
    "/products/",
    "/cleanup/",
    "/scraping/",
    "/match-scores/",
    "/competitors/",
    "/catalog/",
    "/site-profiles/",
    # Setări: contul propriu (/settings/cont) rămâne deschis oricărui utilizator autentificat.
    "/settings/utilizatori",
    "/settings/agenti",
    "/settings/parametri",
    "/settings/jurnal",
    "/settings/web",
)
# /mcp nu folosește sesiunea: are autentificare proprie (token Bearer), vezi app/routes/mcp.py.
# /healthz: verificare de disponibilitate pentru monitorizare; nu expune date.
OPEN_PREFIXES = ("/auth/", "/static/", "/favicon.ico", "/mcp", "/healthz")
# Resurse de instalare a aplicației (PWA), potrivire exactă: nu conțin date, vezi app/routes/pwa.py.
OPEN_EXACT_PATHS = ("/manifest.webmanifest", "/sw.js", "/offline", "/favicon.ico")


def current_user():
    if hasattr(g, "current_user"):
        return g.current_user
    uid = session.get("user_id")
    if not uid:
        g.current_user = None
        return None
    g.current_user = User.query.filter_by(id=uid, is_active=True).first()
    return g.current_user


def is_authenticated():
    return current_user() is not None


def is_admin():
    user = current_user()
    return bool(user and user.role == "admin")


def login_user(user):
    session["user_id"] = user.id


def logout_user():
    session.pop("user_id", None)


def safe_redirect_target(target, fallback_endpoint="dashboard.index"):
    if not target:
        return url_for(fallback_endpoint)

    target = target.strip()
    if not target:
        return url_for(fallback_endpoint)

    if (
        not target.startswith("/")
        or target.startswith("//")
        or "\\" in target
        or any(ord(char) < 32 for char in target)
    ):
        return url_for(fallback_endpoint)
    requested = urlsplit(target)
    if requested.scheme or requested.netloc:
        return url_for(fallback_endpoint)
    return target


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not is_authenticated():
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)

    return wrapper


def role_required(role):
    def deco(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            if not is_authenticated():
                return redirect(url_for("auth.login", next=request.path))
            if role == "admin" and not is_admin():
                abort(403)
            return view(*args, **kwargs)

        return wrapper

    return deco
