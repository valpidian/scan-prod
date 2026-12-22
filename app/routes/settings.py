"""Zona Setări: contul meu, utilizatori, agenți AI (MCP), parametri, integrări, jurnal MCP, sistem.

- Contul meu: orice utilizator autentificat (își schimbă parola).
- Utilizatori, Agenți AI, Jurnal MCP: doar admin, și pentru citire.
- Parametri, Integrări, Sistem: citire pentru toți; modificările doar admin.

Rutele de modificare rezervate adminului sunt și în ``ADMIN_PATH_PREFIXES``. Prin MCP, zona Setări se poate doar
citi (``app/services/mcp/internal.py``): un agent nu își poate schimba singur accesul.
Tokenul unui agent apare o singură dată, în răspunsul la creare sau regenerare, fără redirect și fără flash.
"""
from __future__ import annotations

import platform
from importlib.metadata import version as package_version
from pathlib import Path

from flask import Blueprint, current_app, flash, g, redirect, render_template, request, url_for
from sqlalchemy import text

from app.extensions import db
from app.models.app_setting import McpAgent
from app.services import settings_service
from app.services import user_admin_service as users
from app.services.mcp import access
from app.services.mcp.tools import TOOLS
from app.utils.auth import role_required

bp = Blueprint("settings", __name__)

_OWN_SECTION_GROUPS = ("mcp", "web")  # au secțiune proprie, nu apar la Parametri
_MIGRATION_HINT = ("Tabelele setărilor lipsesc. Aplică migrările (flask db upgrade); până atunci se folosesc "
                   "valorile implicite.")

SECTIONS = [
    {"id": "cont", "endpoint": "settings.account", "icon": "fa-user", "title": "Contul meu",
     "text": "Datele contului și schimbarea parolei.", "admin": False},
    {"id": "utilizatori", "endpoint": "settings.users", "icon": "fa-users", "title": "Utilizatori",
     "text": "Conturi, roluri (admin / operator), activare, resetare parolă.", "admin": True},
    {"id": "agenti", "endpoint": "settings.agents", "icon": "fa-robot", "title": "Agenți AI (MCP)",
     "text": "Serverul MCP, agenții conectați, tokenuri, drepturi și instrucțiuni de conectare.", "admin": True},
    {"id": "web", "endpoint": "settings.web", "icon": "fa-globe", "title": "Domeniu și server web",
     "text": "Adresa publică (domeniul), HTTPS, proxy și verificarea publicării pe internet.", "admin": True},
    {"id": "parametri", "endpoint": "settings.parameters", "icon": "fa-sliders-h", "title": "Parametri aplicație",
     "text": "Pragurile descoperirii, ale catalogului de branduri și ale candidaților.", "admin": False},
    {"id": "integrari", "endpoint": "settings.integrations", "icon": "fa-plug", "title": "AI și potrivire",
     "text": "Furnizorul AI, prompturile, sensibilitatea căutării, regulile de potrivire, scanarea.", "admin": False},
    {"id": "jurnal", "endpoint": "settings.mcp_log", "icon": "fa-list", "title": "Jurnal MCP",
     "text": "Ultimele apeluri ale agenților: unealtă, rezultat, durată, IP.", "admin": True},
    {"id": "sistem", "endpoint": "settings.system", "icon": "fa-server", "title": "Sistem",
     "text": "Serverul, baza de date, versiunea schemei, numărători.", "admin": False},
]


def _user():
    return g.get("current_user")


def _username():
    user = _user()
    return user.username if user else None


def _is_admin():
    user = _user()
    return bool(user and user.role == "admin")


def _ready() -> bool:
    return db.inspect(db.engine).has_table("app_settings")


def _page(template, section, **context):
    visible = [s for s in SECTIONS if not s["admin"] or _is_admin()]
    return render_template(template, sections=visible, section=section, is_admin=_is_admin(),
                           migration_hint=_MIGRATION_HINT, **context)


def _mcp_status() -> dict:
    agents = access.list_agents() if access.agents_ready() else []
    return {"enabled": settings_service.get("mcp.enabled"), "agents": len(agents),
            "active": sum(1 for a in agents if a.is_active)}


# ── Prezentare generală ───────────────────────────────────────────────────────

@bp.route("/", methods=["GET"])
def index():
    return _page("settings/index.html", "index", mcp=_mcp_status(),
                 users_count=len(users.list_users()) if _is_admin() else None)


# ── Contul meu ────────────────────────────────────────────────────────────────

@bp.route("/cont", methods=["GET"])
def account():
    return _page("settings/account.html", "cont", password_min=users.PASSWORD_MIN)


@bp.route("/cont/parola", methods=["POST"])
def account_password():
    try:
        users.change_own_password(_user(), request.form.get("current", ""), request.form.get("new", ""),
                                  request.form.get("confirm", ""))
    except users.UserAdminError as exc:
        flash(str(exc), "danger")
    else:
        flash("Parola a fost schimbată.", "success")
    return redirect(url_for("settings.account"))


# ── Utilizatori ───────────────────────────────────────────────────────────────

@bp.route("/utilizatori", methods=["GET"], endpoint="users")
@role_required("admin")
def users_page():
    return _page("settings/users.html", "utilizatori", users=users.list_users(), roles=users.ROLES,
                 password_min=users.PASSWORD_MIN)


def _users_action(fn):
    try:
        message = fn()
    except users.UserAdminError as exc:
        db.session.rollback()
        flash(str(exc), "danger")
    else:
        flash(message, "success")
    return redirect(url_for("settings.users"))


@bp.route("/utilizatori/adauga", methods=["POST"])
@role_required("admin")
def users_add():
    form = request.form
    return _users_action(lambda: f"Utilizatorul „{users.create_user(form.get('username'), form.get('role'), form.get('password', '')).username}” a fost creat.")


@bp.route("/utilizatori/<int:user_id>/actualizeaza", methods=["POST"])
@role_required("admin")
def users_update(user_id):
    role = request.form.get("role") or None
    active = {"1": True, "0": False}.get(request.form.get("active", ""))
    return _users_action(lambda: f"Utilizatorul „{users.update_user(user_id, _user(), role=role, active=active).username}” a fost actualizat.")


@bp.route("/utilizatori/<int:user_id>/parola", methods=["POST"])
@role_required("admin")
def users_password(user_id):
    password = request.form.get("password", "")
    return _users_action(lambda: f"Parola pentru „{users.reset_password(user_id, password).username}” a fost schimbată.")


# ── Agenți AI (MCP) ───────────────────────────────────────────────────────────

def _tool_groups():
    groups = {"citire": [], "operare": [], "complet": []}
    for tool in TOOLS.values():
        groups[tool.scope].append(tool)
    return groups


def _agents_page(new_token=None, new_token_agent=None):
    ready = _ready() and access.agents_ready()
    response = _page(
        "settings/agents.html", "agenti", schema_missing=not ready,
        server_rows=[r for r in settings_service.public_values() if r["group"] == "mcp"],
        mcp=_mcp_status(), agents=access.list_agents() if ready else [], scopes=settings_service.MCP_SCOPES,
        new_token=new_token, new_token_agent=new_token_agent, mcp_url=settings_service.public_base_url() + "/mcp",
        tool_groups=_tool_groups(),
    )
    if new_token:
        return response, 200, {"Cache-Control": "no-store"}
    return response


@bp.route("/agenti", methods=["GET"])
@role_required("admin")
def agents():
    return _agents_page()


@bp.route("/agenti/server", methods=["POST"])
@role_required("admin")
def agents_server():
    if not _ready():
        flash(_MIGRATION_HINT, "danger")
        return redirect(url_for("settings.agents"))
    values = {"mcp.enabled": request.form.get("mcp.enabled") == "1",
              "mcp.allowed_ips": request.form.get("mcp.allowed_ips", ""),
              "mcp.allowed_origins": request.form.get("mcp.allowed_origins", "")}
    try:
        settings_service.set_many(values, user=_username())
    except settings_service.SettingsError as exc:
        db.session.rollback()
        flash(str(exc), "danger")
    else:
        flash("Serverul MCP: setări salvate.", "success")
    return redirect(url_for("settings.agents"))


@bp.route("/agenti/adauga", methods=["POST"])
@role_required("admin")
def agents_add():
    if not access.agents_ready():
        flash(_MIGRATION_HINT, "danger")
        return redirect(url_for("settings.agents"))
    try:
        agent, token = access.create_agent(request.form.get("name", ""), request.form.get("scope", "citire"),
                                           request.form.get("description", ""), user=_username())
    except access.AgentError as exc:
        db.session.rollback()
        flash(str(exc), "danger")
        return redirect(url_for("settings.agents"))
    return _agents_page(new_token=token, new_token_agent=agent)


@bp.route("/agenti/<int:agent_id>/token", methods=["POST"])
@role_required("admin")
def agents_token(agent_id):
    try:
        agent, token = access.regenerate_token(agent_id)
    except access.AgentError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("settings.agents"))
    return _agents_page(new_token=token, new_token_agent=agent)


@bp.route("/agenti/<int:agent_id>/actualizeaza", methods=["POST"])
@role_required("admin")
def agents_update(agent_id):
    active = {"1": True, "0": False}.get(request.form.get("active", ""))
    try:
        agent = access.update_agent(agent_id, scope=request.form.get("scope") or None, active=active,
                                    description=request.form.get("description"))
    except access.AgentError as exc:
        db.session.rollback()
        flash(str(exc), "danger")
    else:
        flash(f"Agentul „{agent.name}” a fost actualizat.", "success")
    return redirect(url_for("settings.agents"))


@bp.route("/agenti/<int:agent_id>/sterge", methods=["POST"])
@role_required("admin")
def agents_delete(agent_id):
    try:
        name = access.delete_agent(agent_id)
    except access.AgentError as exc:
        flash(str(exc), "danger")
    else:
        flash(f"Agentul „{name}” a fost șters; tokenul lui nu mai funcționează.", "success")
    return redirect(url_for("settings.agents"))


# ── Parametri ─────────────────────────────────────────────────────────────────

@bp.route("/parametri", methods=["GET"])
def parameters():
    by_group = {}
    for row in settings_service.public_values():
        if row["group"] not in _OWN_SECTION_GROUPS:
            by_group.setdefault(row["group"], []).append(row)
    return _page("settings/parameters.html", "parametri", schema_missing=not _ready(), by_group=by_group,
                 groups={k: v for k, v in settings_service.GROUPS.items() if k not in _OWN_SECTION_GROUPS})


@bp.route("/parametri/salveaza", methods=["POST"])
@role_required("admin")
def parameters_save():
    if not _ready():
        flash(_MIGRATION_HINT, "danger")
        return redirect(url_for("settings.parameters"))
    group = request.form.get("group", "")
    values = {d.key: request.form.get(d.key) for d in settings_service.DEFINITIONS
              if d.group == group and d.group not in _OWN_SECTION_GROUPS and d.key in request.form}
    if not values:
        flash("Nimic de salvat.", "warning")
        return redirect(url_for("settings.parameters"))
    try:
        changed = settings_service.set_many(values, user=_username())
    except settings_service.SettingsError as exc:
        db.session.rollback()
        flash(str(exc), "danger")
    else:
        flash(f"Parametri salvați ({len(changed)}).", "success")
    return redirect(url_for("settings.parameters", _anchor=f"grup-{group}"))


# ── AI și potrivire ───────────────────────────────────────────────────────────

@bp.route("/integrari", methods=["GET"])
def integrations():
    links = [
        ("fa-cog", "Configurare AI", "Furnizorul, modelul, cheia API (păstrată criptat).", "ai_association.config"),
        ("fa-comment-dots", "Prompturi AI", "Șabloanele folosite la asocierea AI.", "ai_association.prompts_list"),
        ("fa-search", "Sensibilitate căutare", "Limite, praguri și bonusuri la căutare și potrivire.",
         "search_config.index"),
        ("fa-balance-scale", "Reguli de potrivire", "Regulile motorului de scor (pașii 6–9).", "match_scores.rules"),
        ("fa-spider", "Configurarea scanării", "Selectori, filtre și anti-blocare pe fiecare sursă.", "scraping.index"),
        ("fa-book", "Biblioteca de profiluri de site", "Platforme recunoscute, profiluri de selectori salvate, "
         "evaluare și optimizare pe pagini reale.", "site_profiles.library"),
    ]
    return _page("settings/integrations.html", "integrari",
                 links=[{"icon": i, "title": t, "text": x, "url": url_for(e)} for i, t, x, e in links])


# ── Jurnal MCP ────────────────────────────────────────────────────────────────

@bp.route("/jurnal", methods=["GET"])
@role_required("admin")
def mcp_log():
    from app.models.app_setting import McpCall

    calls = []
    if db.inspect(db.engine).has_table("mcp_calls"):
        query = McpCall.query
        if request.args.get("agent"):
            query = query.filter_by(agent_name=request.args["agent"])
        if request.args.get("errors") == "1":
            query = query.filter_by(ok=False)
        calls = query.order_by(McpCall.id.desc()).limit(200).all()
    agent_names = [a.name for a in access.list_agents()] if access.agents_ready() else []
    return _page("settings/mcp_log.html", "jurnal", calls=calls, agent_names=agent_names,
                 selected_agent=request.args.get("agent", ""), only_errors=request.args.get("errors") == "1")


@bp.route("/jurnal/goleste", methods=["POST"])
@role_required("admin")
def mcp_log_clear():
    from app.models.app_setting import McpCall

    if db.inspect(db.engine).has_table("mcp_calls"):
        McpCall.query.delete()
        db.session.commit()
        flash("Jurnalul MCP a fost golit.", "success")
    return redirect(url_for("settings.mcp_log"))


# ── Domeniu și server web ─────────────────────────────────────────────────────

@bp.route("/web", methods=["GET"])
@role_required("admin")
def web():
    from app.services import deploy_check_service as deploy

    current, heads = _schema_versions()
    schema = {"current": current, "heads": heads, "up_to_date": bool(current and current in heads)}
    return _page("settings/web.html", "web", schema_missing=not _ready(), env=deploy.environment(request),
                 checks=deploy.checks(request, schema), row=next(r for r in settings_service.public_values()
                                                                if r["key"] == "web.public_url"))


@bp.route("/web/salveaza", methods=["POST"])
@role_required("admin")
def web_save():
    if not _ready():
        flash(_MIGRATION_HINT, "danger")
        return redirect(url_for("settings.web"))
    try:
        settings_service.set_many({"web.public_url": request.form.get("web.public_url", "")}, user=_username())
    except settings_service.SettingsError as exc:
        db.session.rollback()
        flash(str(exc), "danger")
    else:
        flash("Adresa publică a fost salvată.", "success")
    return redirect(url_for("settings.web"))


# ── Sistem ────────────────────────────────────────────────────────────────────

def _schema_versions():
    current = None
    try:
        current = db.session.execute(text("SELECT version_num FROM alembic_version")).scalar()
    except Exception:  # noqa: BLE001 - baza poate să nu aibă tabelul de versiuni
        db.session.rollback()
    heads = []
    try:
        from alembic.config import Config as AlembicConfig
        from alembic.script import ScriptDirectory

        cfg = AlembicConfig()
        cfg.set_main_option("script_location", str(Path(current_app.root_path).parent / "migrations"))
        heads = list(ScriptDirectory.from_config(cfg).get_heads())
    except Exception:  # noqa: BLE001
        current_app.logger.warning("Setări → Sistem: versiunea migrărilor din cod nu s-a putut citi.")
    return current, heads


@bp.route("/sistem", methods=["GET"])
def system():
    from app.models.competitor import Competitor
    from app.models.competitor_product import CompetitorProduct
    from app.models.scraping_url import ScrapingUrl
    from app.models.user import User

    current, heads = _schema_versions()
    engine = db.engine
    database = Path(engine.url.database).name if engine.url.database else "(memorie)"
    config = current_app.config
    return _page(
        "settings/system.html", "sistem",
        info=[
            ("Adresă publică", settings_service.public_base_url()),
            ("Adresă de ascultare", f"{config.get('HOST')}:{config.get('PORT')}"),
            ("Server", request.environ.get("SERVER_SOFTWARE", "—")),
            ("Mod depanare (DEBUG)", "da" if config.get("DEBUG") else "nu"),
            ("Creare automată de tabele la pornire", "da" if config.get("ALLOW_RUNTIME_SCHEMA_CHANGES") else "nu"),
            ("Baza de date", f"{engine.dialect.name} · {database}"),
            ("Python / Flask", f"{platform.python_version()} / {package_version('flask')}"),
        ],
        schema={"current": current, "heads": heads, "up_to_date": bool(current and current in heads)},
        counts=[
            ("Utilizatori", User.query.filter(User.username != access.AGENT_USERNAME).count()),
            ("Surse", Competitor.query.count()),
            ("Produse", CompetitorProduct.query.count()),
            ("URL-uri de scanat în așteptare", ScrapingUrl.query.filter_by(status="pending").count()),
            ("Agenți AI", McpAgent.query.count() if access.agents_ready() else 0),
        ],
        mcp=_mcp_status(),
    )
