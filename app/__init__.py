from pathlib import Path
import sys
import time

from flask import Flask, abort, g, redirect, request, url_for

from config import Config
from app.extensions import db
from app.logging_setup import configure_logging
from app.utils.auth import (
    ADMIN_PATH_PREFIXES,
    MUTATING_METHODS,
    OPEN_PREFIXES,
    current_user,
    is_authenticated,
    is_admin,
)


def create_app(config_object=Config):
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config.from_object(config_object)

    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)
    Path(app.config["EXPORT_FOLDER"]).mkdir(parents=True, exist_ok=True)
    Path(app.config["LOG_FOLDER"]).mkdir(parents=True, exist_ok=True)
    Path("instance").mkdir(parents=True, exist_ok=True)

    db.init_app(app)

    from app.extensions import csrf, limiter, migrate
    csrf.init_app(app)
    limiter.init_app(app)
    migrate.init_app(app, db)

    register_blueprints(app)
    configure_logging(app)
    register_context_processors(app)
    register_error_handlers(app)
    register_template_filters(app)
    register_security_guards(app)
    register_sql_observability(app)

    with app.app_context():
        from app import models  # noqa: F401
        if _is_migration_command():
            return app
        from app.models.prompt_template import PromptTemplate
        from app.models.matching_rule import MatchingRule
        from app.models.user import User
        _ensure_schema_mode()
        User.seed_admin_from_env()
        PromptTemplate.seed_defaults()
        MatchingRule.seed_defaults()
        _cleanup_stale_jobs()

    return app


def _is_migration_command():
    migration_args = {"db", "upgrade", "downgrade", "migrate", "revision", "stamp"}
    return bool(migration_args.intersection(sys.argv[1:]))


def _ensure_schema_mode():
    """Enforce migration-first schema management."""
    from sqlalchemy import inspect
    if Config.ALLOW_RUNTIME_SCHEMA_CHANGES:
        db.create_all()
        return
    inspector = inspect(db.engine)
    tables = set(inspector.get_table_names())
    required = {
        "competitors",
        "competitor_products",
        "search_config",
        "prompt_templates",
        "matching_rules",
        "users",
        "scraping_jobs",
    }
    missing = sorted(required - tables)
    if missing:
        raise RuntimeError(
            "Schema DB lipsa/incompleta. Ruleaza migrarile Alembic. Missing: "
            + ", ".join(missing)
        )


def _cleanup_stale_jobs():
    """La pornirea serverului, marcheaza joburile 'running' ramase din sesiunea anterioara."""
    try:
        from app.models.scraping_job import ScrapingJob
        from datetime import datetime
        stale = ScrapingJob.query.filter_by(status="running").all()
        if stale:
            for j in stale:
                j.status = "error"
                j.finished_at = datetime.utcnow()
            db.session.commit()
    except Exception as exc:
        from app.utils.logging_helpers import get_named_logger
        get_named_logger("error").warning("cleanup_stale_jobs failed: %s", exc)


def register_template_filters(app):
    import re, json
    from markupsafe import Markup, escape

    @app.template_filter('from_json')
    def from_json_filter(value):
        try:
            return json.loads(value or '[]')
        except Exception:
            return []

    @app.template_filter('highlight')
    def highlight_filter(text, query):
        if not text or not query:
            return escape(text or '')
        escaped_text = str(escape(text))
        pattern = re.compile(re.escape(query), re.IGNORECASE)
        result = pattern.sub(
            lambda m: f'<mark class="bg-warning px-0">{m.group()}</mark>',
            escaped_text
        )
        return Markup(result)


def register_blueprints(app):
    from app.features import register_features

    register_features(app)


def register_error_handlers(app):
    from app.utils.logging_helpers import get_named_logger

    @app.errorhandler(404)
    def not_found(error):
        return (
            "<h1>404</h1><p>Pagina nu a fost gasita.</p>",
            404,
        )

    @app.errorhandler(500)
    def internal_error(error):
        get_named_logger("error").exception("Internal server error: %s", error)
        return (
            "<h1>500</h1><p>A aparut o eroare interna.</p>",
            500,
        )


def register_security_guards(app):
    @app.before_request
    def load_current_user():
        g.current_user = current_user()

    @app.before_request
    def enforce_authz():
        path = request.path or "/"
        if any(path.startswith(prefix) for prefix in OPEN_PREFIXES):
            return None
        if not is_authenticated():
            return redirect(url_for("auth.login", next=path))
        if request.method in MUTATING_METHODS and any(path.startswith(prefix) for prefix in ADMIN_PATH_PREFIXES):
            if not is_admin():
                abort(403)
        return None


def register_sql_observability(app):
    from sqlalchemy import event
    from app.utils.logging_helpers import get_named_logger
    logger = get_named_logger("app")
    with app.app_context():
        engine = db.engine

        @event.listens_for(engine, "before_cursor_execute")
        def before_cursor_execute(conn, cursor, statement, parameters, context, executemany):
            conn.info.setdefault("query_start_time", []).append(time.time())

        @event.listens_for(engine, "after_cursor_execute")
        def after_cursor_execute(conn, cursor, statement, parameters, context, executemany):
            started = conn.info.get("query_start_time", [])
            if not started:
                return
            total_ms = (time.time() - started.pop(-1)) * 1000
            if total_ms >= app.config.get("SLOW_QUERY_MS", 250):
                logger.warning("Slow SQL %.1fms | %s", total_ms, statement[:300])


def register_context_processors(app):
    from app.models.competitor import Competitor
    from app.services.notification_service import recent_notifications, unread_notifications

    @app.context_processor
    def inject_navigation():
        workflow_steps = [
            {
                "number": 1,
                "title": "Competitori",
                "subtitle": "Adauga URL → cod intern",
                "url": url_for("competitors.index"),
                "endpoints": {"competitors.index"},
            },
            {
                "number": 2,
                "title": "Import / Scraping",
                "subtitle": "CSV sau scraping web",
                "url": url_for("import_export.import_view"),
                "endpoints": {"import_export.import_view", "scraping.index", "scraping.config_view"},
            },
            {
                "number": 3,
                "title": "Curatare date",
                "subtitle": "Elimina HTML, URL-uri, fisiere",
                "url": url_for("cleanup.index"),
                "endpoints": {"cleanup.index"},
            },
            {
                "number": 4,
                "title": "Vizualizare produse",
                "subtitle": "Filtrare, sortare, editare",
                "url": url_for("products.list_view"),
                "endpoints": {"products.list_view"},
            },
            {
                "number": 5,
                "title": "Cautare produs",
                "subtitle": "SKU, titlu, descriere, brand",
                "url": url_for("search.advanced"),
                "endpoints": {"search.advanced"},
            },
            {
                "number": 6,
                "title": "Laborator SKU",
                "subtitle": "Teste scenarii de matching",
                "url": url_for("match_scores.scenario_lab"),
                "endpoints": {"match_scores.scenario_lab", "ai_association.associate", "ai_association.config"},
            },
            {
                "number": 7,
                "title": "Export CSV",
                "subtitle": "Download per competitor",
                "url": url_for("import_export.export_view"),
                "endpoints": {"import_export.export_view"},
            },
        ]

        sidebar_competitors = Competitor.query.order_by(Competitor.internal_code.asc()).all()

        return {
            "recent_notifications": recent_notifications(),
            "unread_notifications": unread_notifications(),
            "workflow_steps": workflow_steps,
            "sidebar_competitors": sidebar_competitors,
            "current_user": g.get("current_user"),
        }
