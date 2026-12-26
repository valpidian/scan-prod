from flask import Flask

from app.features.activity import bp as activity_bp
from app.features.auth import bp as auth_bp
from app.features.ai_association import bp as ai_bp
from app.features.cleanup import bp as cleanup_bp
from app.features.competitors import bp as competitors_bp
from app.features.dashboard import bp as dashboard_bp
from app.features.import_export import bp as import_export_bp
from app.features.notifications import bp as notifications_bp
from app.features.products import bp as products_bp
from app.features.search import bp as search_bp
from app.features.search_config import bp as search_config_bp
from app.features.scraping import bp as scraping_bp
from app.features.match_scores import bp as match_scores_bp
from app.features.catalog import bp as catalog_bp
from app.features.health import bp as health_bp
from app.features.pwa import bp as pwa_bp
from app.features.mcp import bp as mcp_bp
from app.features.settings import bp as settings_bp
from app.features.site_profiles import bp as site_profiles_bp


def register_features(app: Flask) -> None:
    feature_blueprints = [
        (activity_bp, "/activity"),
        (auth_bp, "/auth"),
        (competitors_bp, "/competitors"),
        (cleanup_bp, "/cleanup"),
        (dashboard_bp, None),
        (import_export_bp, "/io"),
        (products_bp, "/products"),
        (search_bp, "/search"),
        (search_config_bp, "/search-config"),
        (ai_bp, "/ai"),
        (notifications_bp, "/notifications"),
        (scraping_bp, "/scraping"),
        (match_scores_bp, "/match-scores"),
        (catalog_bp, "/catalog"),
        (settings_bp, "/settings"),
        (site_profiles_bp, "/site-profiles"),
        (mcp_bp, "/mcp"),
        (health_bp, None),
        (pwa_bp, None),
    ]

    for blueprint, url_prefix in feature_blueprints:
        if url_prefix:
            app.register_blueprint(blueprint, url_prefix=url_prefix)
        else:
            app.register_blueprint(blueprint)
