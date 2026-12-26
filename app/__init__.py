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
    OPEN_EXACT_PATHS,
    OPEN_PREFIXES,
    current_user,
    is_authenticated,
    is_admin,
)


def create_app(config_object=Config):
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config.from_object(config_object)
    _validate_security_config(app.config)

    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)
    Path(app.config["EXPORT_FOLDER"]).mkdir(parents=True, exist_ok=True)
    Path(app.config["LOG_FOLDER"]).mkdir(parents=True, exist_ok=True)
    Path("instance").mkdir(parents=True, exist_ok=True)

    _apply_proxy_fix(app)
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


def _validate_security_config(config):
    secret_key = config.get("SECRET_KEY")
    if not isinstance(secret_key, str) or not secret_key.strip():
        raise RuntimeError("SECRET_KEY must be configured before starting the application.")
    if secret_key.strip().lower().startswith("change-me") or secret_key == "dev-secret-key-change-me":
        raise RuntimeError("SECRET_KEY is a placeholder. Configure a unique, stable secret.")


def _apply_proxy_fix(app):
    """În spatele unui proxy (nginx), IP-ul clientului și schema https vin din antetele X-Forwarded-*.

    Se aplică doar cu TRUSTED_PROXY_HOPS > 0: fără proxy, antetele ar putea fi falsificate de client.
    """
    hops = int(app.config.get("TRUSTED_PROXY_HOPS") or 0)
    if hops > 0:
        from werkzeug.middleware.proxy_fix import ProxyFix

        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=hops, x_proto=hops, x_host=hops, x_port=hops, x_prefix=hops)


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
        from sqlalchemy import inspect as _inspect
        if _inspect(db.engine).has_table("discovery_runs"):
            from app.services.discovery_service import mark_stale_runs
            mark_stale_runs()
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
        if path in OPEN_EXACT_PATHS or any(path.startswith(prefix) for prefix in OPEN_PREFIXES):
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

        if engine.dialect.name == "sqlite":
            @event.listens_for(engine, "connect")
            def enable_sqlite_foreign_keys(dbapi_connection, connection_record):
                cursor = dbapi_connection.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.close()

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


def _planned_step(phase, number, title, subtitle, stage):
    """Pas din ordinea de lucru încă neimplementat (etapa din docs/project/Plan_etape_implementare.md)."""
    return {"phase": phase, "number": number, "title": title, "subtitle": subtitle, "url": None,
            "endpoints": set(), "planned": True, "stage": stage}


def register_context_processors(app):
    from app.models.competitor import Competitor
    from app.services.notification_service import recent_notifications, unread_notifications

    @app.context_processor
    def inject_activity():
        # Numărul de procese active, pentru indicatorul din antet (se reîmprospătează apoi din JS).
        from flask import g

        if not g.get("current_user"):
            return {"activity_summary": None}
        from app.services.activity_service import active_count

        return {"activity_summary": active_count()}

    @app.context_processor
    def inject_navigation():
        # Ordinea de lucru (meniul din stânga), pe faze. Descrierea fiecărui pas:
        # docs/project/Ghid_functional_SCAN-PROD.md; etapele: docs/project/Plan_etape_implementare.md.
        workflow_steps = [
            {
                "phase": "1 · Obținerea produselor",
                "number": 1,
                "title": "Surse: furnizori și competitori",
                "subtitle": "Site-uri, cod intern, propriu / extern",
                "url": url_for("competitors.index"),
                "endpoints": {"competitors.index", "competitors.detail"},
            },
            {
                "phase": "1 · Obținerea produselor",
                "number": 2,
                "title": "Scanare site-uri",
                "subtitle": "URL-uri, selectori, produse și categorii",
                "url": url_for("scraping.index"),
                "endpoints": {"scraping.index", "scraping.config_view", "site_profiles.library", "site_profiles.source"},
            },
            {
                "phase": "1 · Obținerea produselor",
                "number": 3,
                "title": "Import CSV",
                "subtitle": "Alternativă la scanare, cu mapare de coloane",
                "url": url_for("import_export.import_view"),
                "endpoints": {"import_export.import_view"},
            },
            {
                "phase": "1 · Obținerea produselor",
                "number": 4,
                "title": "Curățare date",
                "subtitle": "HTML, URL-uri, prefixe SKU",
                "url": url_for("cleanup.index"),
                "endpoints": {"cleanup.index"},
            },
            {
                "phase": "1 · Obținerea produselor",
                "number": 5,
                "title": "Produse obținute",
                "subtitle": "Verificare brand, categorie, preț",
                "url": url_for("products.list_view"),
                "endpoints": {"products.list_view", "products.detail", "products.edit", "products.excluded_list"},
            },
            {
                "phase": "2 · Compararea produselor",
                "number": 6,
                "title": "Căutare produs",
                "subtitle": "SKU, titlu, descriere, brand",
                "url": url_for("search.advanced"),
                "endpoints": {"search.advanced"},
            },
            {
                "phase": "2 · Compararea produselor",
                "number": 7,
                "title": "Potrivire după reguli",
                "subtitle": "Scoruri, revizuire, confirmare",
                "url": url_for("match_scores.review"),
                "endpoints": {"match_scores.review", "match_scores.rules"},
            },
            {
                "phase": "2 · Compararea produselor",
                "number": 8,
                "title": "Asociere cu AI",
                "subtitle": "Din Produse: bifezi produse → AI",
                "url": url_for("products.list_view"),
                "endpoints": {"products.ai_batch", "ai_association.associate"},
            },
            {
                "phase": "2 · Compararea produselor",
                "number": 9,
                "title": "Laborator SKU",
                "subtitle": "Testarea scenariilor de potrivire",
                "url": url_for("match_scores.scenario_lab"),
                "endpoints": {"match_scores.scenario_lab"},
            },
            {
                "phase": "3 · Descoperire produse noi",
                "number": 10,
                "title": "Branduri și categorii",
                "subtitle": "Dicționar de branduri, matrice brand–categorie",
                "url": url_for("catalog.brands"),
                "endpoints": {"catalog.brands"},
            },
            {
                "phase": "3 · Descoperire produse noi",
                "number": 11,
                "title": "Surse auditate și pagini-țintă",
                "subtitle": "Site-uri aprobate, URL-uri de categorie",
                "url": url_for("catalog.sources"),
                "endpoints": {"catalog.sources"},
            },
            {
                "phase": "3 · Descoperire produse noi",
                "number": 12,
                "title": "Produse propuse",
                "subtitle": "Apariții, candidați uzuali (≥ 2 site-uri)",
                "url": url_for("catalog.discovery"),
                "endpoints": {"catalog.discovery"},
            },
            {
                "phase": "3 · Descoperire produse noi",
                "number": 13,
                "title": "Revizuire și aprobare",
                "subtitle": "Aprobă, respinge, amână, în lot",
                "url": url_for("catalog.review"),
                "endpoints": {"catalog.review"},
            },
            {
                "phase": "4 · Rezultate",
                "number": 14,
                "title": "Export CSV",
                "subtitle": "Descărcare pe sursă",
                "url": url_for("import_export.export_view"),
                "endpoints": {"import_export.export_view"},
            },
            _planned_step("5 · Integrare în platforme", 15, "Export CSV WooCommerce",
                          "Produse aprobate, ca ciorne", "E6"),
            _planned_step("5 · Integrare în platforme", 16, "Încărcare automată",
                          "În panoucomanda.ro, cu jurnal", "E7"),
        ]

        from app.services.guide_service import guide_for_request

        sidebar_competitors = Competitor.query.order_by(Competitor.internal_code.asc()).all()

        return {
            "recent_notifications": recent_notifications(),
            "unread_notifications": unread_notifications(),
            "workflow_steps": workflow_steps,
            "guide": guide_for_request(workflow_steps),
            "sidebar_competitors": sidebar_competitors,
            "current_user": g.get("current_user"),
        }
