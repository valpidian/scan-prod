"""Biblioteca de profiluri de site: platforma recunoscută pe fiecare sursă și profilurile de selectori salvate."""
import json
from datetime import datetime

from app.extensions import db


def _loads(value, default):
    try:
        return json.loads(value) if value else default
    except (TypeError, ValueError):
        return default


class SourcePlatform(db.Model):
    """Ultima recunoaștere a platformei pentru o sursă (WooCommerce, PrestaShop, Shopify...)."""

    __tablename__ = "source_platforms"

    competitor_code = db.Column(db.String(32), primary_key=True)
    platform = db.Column(db.String(40), nullable=True, index=True)
    confidence = db.Column(db.Float, nullable=False, default=0.0)
    evidence = db.Column(db.Text, nullable=True)  # JSON: indiciile găsite
    structured = db.Column(db.Text, nullable=True)  # JSON: date structurate prezente pe pagini
    sitemaps = db.Column(db.Text, nullable=True)  # JSON: sitemap-urile găsite
    detected_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    @property
    def evidence_list(self):
        return _loads(self.evidence, [])

    @property
    def structured_flags(self):
        return _loads(self.structured, {})

    @property
    def sitemap_list(self):
        return _loads(self.sitemaps, [])


class SiteProfile(db.Model):
    """Un set de selectori care a funcționat pe o sursă, refolosibil pe alte site-uri cu aceeași platformă."""

    __tablename__ = "site_profiles"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False, unique=True)
    platform = db.Column(db.String(40), nullable=True, index=True)
    selectors = db.Column(db.Text, nullable=False)  # JSON {camp: selector}
    url_filter = db.Column(db.String(512), nullable=True)
    notes = db.Column(db.String(255), nullable=True)
    source_code = db.Column(db.String(32), nullable=True)
    quality = db.Column(db.Text, nullable=True)  # JSON {camp: scor 0–1} la salvare
    created_by = db.Column(db.String(80), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    @property
    def selector_map(self):
        return _loads(self.selectors, {})

    @property
    def quality_map(self):
        return _loads(self.quality, {})
