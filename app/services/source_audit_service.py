"""Etapa E2: auditul de sursă și paginile-țintă.

- **Auditul** (regula R5): un site intră în descoperire doar dacă auditul lui cel mai recent este
  ``aprobat``. Aprobarea cere brand corect și pagini de produs (analiza datelor D2, D3). Indicatorii
  automați se calculează din produsele deja scanate, fără cereri de rețea; decizia e a operatorului.
- **Paginile-țintă**: URL-uri de categorie sau de brand de pe un site, legate de o categorie proprie.
  Produsele descoperite de acolo primesc categoria proprie (strategie §3.3, varianta principală).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlparse

from sqlalchemy import func

from app.extensions import db
from app.models.catalog import OwnCategory
from app.models.competitor import Competitor
from app.models.competitor_product import CompetitorProduct
from app.models.discovery import (
    AUDIT_APPROVED,
    AUDIT_STATUSES,
    TARGET_KINDS,
    CategoryTargetPage,
    SourceAudit,
)
from app.services.brand_catalog_service import CATALOG_TABLES, CatalogError, plan_source_brands, title_lookup


DISCOVERY_TABLES = CATALOG_TABLES + ("source_audits", "category_target_pages")
USAGE_MIN_SITES = 2  # N(C) implicit; valoarea în vigoare: setarea discovery.usage_min


def usage_min() -> int:
    from app.services import settings_service

    return settings_service.get("discovery.usage_min")

_CATEGORY_URL = re.compile(
    r"/(?:product-category|categorie|categorii|category|categories|colectie|colectii|collections|c)/",
    re.IGNORECASE,
)
AUTO_MIN_SHARE = 0.5  # câmpuri completate la cel puțin jumătate din produse
AUTO_MAX_CATEGORY_URLS = 0.1  # cel mult 10% URL-uri care arată a pagini de categorie


def discovery_tables_ready() -> bool:
    inspector = db.inspect(db.engine)
    return all(inspector.has_table(name) for name in DISCOVERY_TABLES)


# ── Indicatori automați ───────────────────────────────────────────────────────

@dataclass
class SourceIndicators:
    total: int = 0
    with_price: float = 0.0
    with_brand: float = 0.0
    with_category: float = 0.0
    category_like_urls: float = 0.0
    brand_fixed_value: bool = False
    brand_site_name_hits: int = 0
    brand_changes: int = 0

    @property
    def brand_ok(self) -> bool:
        return (self.total > 0 and self.with_brand >= AUTO_MIN_SHARE and not self.brand_fixed_value
                and self.brand_site_name_hits == 0)

    @property
    def product_pages_ok(self) -> bool:
        return self.total > 0 and self.with_price >= AUTO_MIN_SHARE and self.category_like_urls <= AUTO_MAX_CATEGORY_URLS


def is_category_like_url(url: str | None) -> bool:
    path = urlparse(url or "").path
    if not path.endswith("/"):
        path += "/"
    return bool(_CATEGORY_URL.search(path))


def source_indicators(competitor: Competitor, lookup=None) -> SourceIndicators:
    rows = db.session.query(
        CompetitorProduct.pret, CompetitorProduct.brand, CompetitorProduct.categorie, CompetitorProduct.url,
    ).filter(CompetitorProduct.cod_competitor == competitor.internal_code).all()
    total = len(rows)
    indicators = SourceIndicators(total=total)
    if not total:
        return indicators
    indicators.with_price = sum(1 for r in rows if r.pret) / total
    indicators.with_brand = sum(1 for r in rows if (r.brand or "").strip()) / total
    indicators.with_category = sum(1 for r in rows if (r.categorie or "").strip()) / total
    indicators.category_like_urls = sum(1 for r in rows if is_category_like_url(r.url)) / total
    plan = plan_source_brands(competitor.internal_code, lookup=lookup)
    indicators.brand_fixed_value = plan.fixed_value
    indicators.brand_site_name_hits = plan.site_name_hits
    indicators.brand_changes = len(plan.changes)
    return indicators


# ── Audituri ──────────────────────────────────────────────────────────────────

def latest_audits() -> dict[int, SourceAudit]:
    latest_ids = db.session.query(func.max(SourceAudit.id)).group_by(SourceAudit.competitor_id)
    return {audit.competitor_id: audit for audit in SourceAudit.query.filter(SourceAudit.id.in_(latest_ids))}


def approved_competitor_ids() -> set[int]:
    """R5: site-urile externe active al căror audit în vigoare este aprobat."""
    active = {c.id for c in Competitor.query.filter_by(source_type="competitor", is_active=True)}
    return {cid for cid, audit in latest_audits().items() if audit.status == AUDIT_APPROVED and cid in active}


def _optional_float(value):
    try:
        return float(value) if str(value).strip() else None
    except (TypeError, ValueError):
        raise CatalogError("Pauza dintre cereri trebuie să fie un număr.") from None


def _optional_int(value):
    try:
        return int(value) if str(value).strip() else None
    except (TypeError, ValueError):
        raise CatalogError("Volumul maxim trebuie să fie un număr întreg.") from None


def record_audit(competitor_id: int, status: str, brand_ok: bool, product_pages_ok: bool,
                 structured_data: str = "", robots_respected: bool = True, delay_seconds="",
                 max_requests_per_run="", notes: str = "", audited_by: str | None = None) -> SourceAudit:
    competitor = db.session.get(Competitor, competitor_id)
    if competitor is None:
        raise CatalogError("Sursă inexistentă.")
    if competitor.source_type != "competitor":
        raise CatalogError("Sursa proprie e referința, nu se auditează pentru descoperire.")
    if status not in AUDIT_STATUSES:
        raise CatalogError("Rezultat de audit necunoscut.")
    if status == AUDIT_APPROVED and not (brand_ok and product_pages_ok and robots_respected):
        raise CatalogError("Un site se aprobă doar cu brand corect, pagini de produs și robots.txt respectat.")
    audit = SourceAudit(
        competitor_id=competitor.id, status=status, brand_ok=bool(brand_ok), product_pages_ok=bool(product_pages_ok),
        structured_data=(structured_data or "").strip()[:255] or None, robots_respected=bool(robots_respected),
        delay_seconds=_optional_float(delay_seconds), max_requests_per_run=_optional_int(max_requests_per_run),
        notes=(notes or "").strip() or None, audited_by=audited_by,
    )
    db.session.add(audit)
    db.session.commit()
    return audit


# ── Pagini-țintă ──────────────────────────────────────────────────────────────

def _bare_host(host: str) -> str:
    host = (host or "").lower().split(":")[0]
    return host[4:] if host.startswith("www.") else host


def validate_target_url(url: str, competitor: Competitor) -> str:
    text = (url or "").strip()
    parsed = urlparse(text)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise CatalogError("URL-ul paginii-țintă trebuie să înceapă cu http:// sau https://.")
    host, expected = _bare_host(parsed.netloc), _bare_host(competitor.source_host)
    if host != expected and not host.endswith("." + expected):
        raise CatalogError(f"URL-ul nu e pe site-ul {competitor.source_host}.")
    return text[:1000]


def add_target_page(category_id: int, competitor_id: int, url: str, kind: str = "categorie",
                    notes: str = "") -> CategoryTargetPage:
    category = db.session.get(OwnCategory, category_id) if category_id else None
    competitor = db.session.get(Competitor, competitor_id) if competitor_id else None
    if category is None or competitor is None:
        raise CatalogError("Alege o categorie proprie și un site.")
    if competitor.source_type != "competitor":
        raise CatalogError("Paginile-țintă se adaugă doar pe site-urile externe.")
    if kind not in TARGET_KINDS:
        raise CatalogError("Tip de pagină necunoscut.")
    clean_url = validate_target_url(url, competitor)
    if CategoryTargetPage.query.filter_by(category_id=category.id, competitor_id=competitor.id, url=clean_url).first():
        raise CatalogError("Pagina-țintă există deja pentru această categorie.")
    page = CategoryTargetPage(category_id=category.id, competitor_id=competitor.id, url=clean_url, kind=kind,
                              notes=(notes or "").strip()[:255] or None)
    db.session.add(page)
    db.session.commit()
    return page


def set_target_active(page_id: int, active: bool) -> CategoryTargetPage:
    page = db.session.get(CategoryTargetPage, page_id)
    if page is None:
        raise CatalogError("Pagină-țintă inexistentă.")
    page.is_active = bool(active)
    db.session.commit()
    return page


def delete_target_page(page_id: int) -> None:
    page = db.session.get(CategoryTargetPage, page_id)
    if page is None:
        raise CatalogError("Pagină-țintă inexistentă.")
    db.session.delete(page)
    db.session.commit()


def active_target_pages(category_id: int | None = None) -> list[CategoryTargetPage]:
    """Paginile-țintă care pot fi parcurse acum: active și pe site-uri aprobate (R5)."""
    approved = approved_competitor_ids()
    query = CategoryTargetPage.query.filter_by(is_active=True)
    if category_id is not None:
        query = query.filter_by(category_id=category_id)
    return [page for page in query.order_by(CategoryTargetPage.id) if page.competitor_id in approved]


# ── Prezentare ────────────────────────────────────────────────────────────────

def category_coverage(pages: list[CategoryTargetPage], approved: set[int]) -> list[dict]:
    minimum = usage_min()
    by_category: dict[int, dict] = {}
    for page in pages:
        row = by_category.setdefault(page.category_id, {"category": page.category, "pages": [], "sites": set(),
                                                         "approved_sites": set()})
        row["pages"].append(page)
        if page.is_active:
            row["sites"].add(page.competitor_id)
            if page.competitor_id in approved:
                row["approved_sites"].add(page.competitor_id)
    rows = sorted(by_category.values(), key=lambda row: row["category"].path)
    for row in rows:
        row["ready"] = len(row["approved_sites"]) >= minimum
    return rows


def sources_overview() -> dict:
    lookup = title_lookup()
    audits = latest_audits()
    competitors = Competitor.query.filter_by(source_type="competitor").order_by(Competitor.internal_code).all()
    approved = approved_competitor_ids()
    pages = CategoryTargetPage.query.order_by(CategoryTargetPage.category_id, CategoryTargetPage.competitor_id).all()
    return {
        "sources": [
            {"competitor": c, "indicators": source_indicators(c, lookup), "audit": audits.get(c.id),
             "history": SourceAudit.query.filter_by(competitor_id=c.id).count()}
            for c in competitors
        ],
        "approved_count": len(approved),
        "coverage": category_coverage(pages, approved),
        "categories": OwnCategory.query.order_by(OwnCategory.path).all(),
        "usage_min": usage_min(),
        "target_kinds": TARGET_KINDS,
    }
