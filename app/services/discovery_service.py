"""Etapa E3: descoperirea pe paginile-țintă (strategie §3.4).

Pentru fiecare pagină-țintă activă a unui site aprobat (R5):

1. se citesc paginile de listare (pagina-țintă și paginarea ei, ``rel=next``) și se iau **doar**
   linkurile din grila de produse sau din ``ItemList`` (JSON-LD). Nu se parcurge restul site-ului,
   ca produsul să primească sigur categoria proprie a paginii-țintă;
2. fiecare pagină de produs se citește cu selectorii sursei; brandul vine din date structurate,
   din dicționar în titlu sau din selector (B1);
3. se păstrează doar aparițiile cu brand din dicționar și pereche brand–categorie activă (R2);
4. produsul se salvează în ``competitor_products`` (ca la scanare), iar apariția în
   ``discovery_sightings`` cu categoria proprie, codul de model, MPN și GTIN.

Politica de acces: robots.txt respectat, pauza și volumul maxim din auditul sursei.
"""
from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

from bs4 import BeautifulSoup

from app.extensions import db
from app.models.catalog import PAIR_ACTIVE, BrandCategory
from app.models.competitor_product import CompetitorProduct
from app.models.discovery import (
    RUN_DONE,
    RUN_ERROR,
    RUN_RUNNING,
    RUN_STOPPED,
    CategoryTargetPage,
    DiscoveryRun,
    DiscoverySighting,
)
from app.models.price_history import PriceHistory
from app.models.scraping_config import ScrapingConfig
from app.services import settings_service
from app.services import web_scraping_service as scraping
from app.services.brand_catalog_service import (
    CatalogError,
    brand_context_for,
    canonical_brand,
    confirmed_alias_map,
    title_lookup,
)
from app.services.matching_service import normalize_sku
from app.services.source_audit_service import active_target_pages, latest_audits

# Pauza, volumul și paginarea implicite sunt setări (discovery.*), editabile în pagina Setări.
DISCOVERY_SELECTORS = {"title": "jsonld:title", "pret": "jsonld:pret", "sku": "jsonld:sku", "brand": None,
                       "descriere": None, "categorie": None}

# Grila de produse pe platformele uzuale: WooCommerce, PrestaShop, Magento, Shopify, OpenCart, generic.
_LISTING_PRODUCT_LINKS = (
    "ul.products li.product a.woocommerce-LoopProduct-link",
    "ul.products li.product a[href]",
    ".products .product a[href]",
    ".product-miniature a.product-thumbnail", ".product-miniature .product-title a",
    "a.product-item-link", ".product-item a.product-item-photo",
    ".grid-product a[href]", ".product-card a[href]",
    ".product-thumb a[href]",
    "[itemtype*='schema.org/Product'] a[href]",
)
_NEXT_PAGE = ("link[rel='next']", "a[rel='next']", "a.next.page-numbers", ".pagination a.next",
              "li.pagination-next a", "li.next a")
_SKU_IN_TITLE = re.compile(r"\bSKU\s*[:#]?\s*([A-Z0-9][A-Z0-9\-./]{2,40})", re.IGNORECASE)

_stop_requests: set[int] = set()


# ── Funcții pure ──────────────────────────────────────────────────────────────

def _norm_url(url: str) -> str:
    parsed = urlparse(url)
    return f"{parsed.scheme}://{parsed.netloc}{parsed.path}"


def _same_site(url: str, host: str) -> bool:
    netloc = urlparse(url).netloc.lower()
    host = host.lower()
    netloc, host = (value[4:] if value.startswith("www.") else value for value in (netloc, host))
    return netloc == host or netloc.endswith("." + host)


def _itemlist_element_urls(elements) -> list[str]:
    urls = []
    for element in elements if isinstance(elements, list) else [elements]:
        if not isinstance(element, dict):
            continue
        target, inner = element.get("url"), element.get("item")
        if not target and isinstance(inner, dict):
            target = inner.get("url") or inner.get("@id")
        elif not target and isinstance(inner, str):
            target = inner
        if isinstance(target, str):
            urls.append(target)
    return urls


def _itemlist_urls(soup) -> list[str]:
    urls = []
    for script in soup.select("script[type='application/ld+json']"):
        try:
            data = json.loads(script.string or "")
        except (TypeError, ValueError):
            continue
        stack = data if isinstance(data, list) else [data]
        while stack:
            item = stack.pop(0)
            if isinstance(item, dict):
                if "@graph" in item:
                    stack.extend(item["@graph"] if isinstance(item["@graph"], list) else [item["@graph"]])
                types = item.get("@type")
                types = types if isinstance(types, list) else [types]
                if "ItemList" in types:
                    urls.extend(_itemlist_element_urls(item.get("itemListElement") or []))
    return urls


def listing_product_links(html: str, page_url: str, host: str) -> tuple[list[str], str | None]:
    """Linkurile de produs ale unei pagini de listare și URL-ul paginii următoare."""
    soup = BeautifulSoup(html, "html.parser")
    links = []
    for selector in _LISTING_PRODUCT_LINKS:
        found = [a.get("href") for a in soup.select(selector) if a.get("href")]
        if found:
            links = found
            break
    if not links:
        links = _itemlist_urls(soup)
    seen, product_urls = set(), []
    for href in links:
        url = _norm_url(urljoin(page_url, href.strip()))
        if url.startswith("http") and _same_site(url, host) and url != _norm_url(page_url) and url not in seen:
            seen.add(url)
            product_urls.append(url)
    next_url = None
    for selector in _NEXT_PAGE:
        element = soup.select_one(selector)
        if element is not None and element.get("href"):
            candidate = urljoin(page_url, element.get("href"))
            if _same_site(candidate, host):
                next_url = candidate
                break
    return product_urls, next_url


_UNIT_TOKEN = re.compile(r"^\d+(?:[.,]\d+)?(?:KW|W|M|MM|CM|L|KG|BAR|V|HP|A|H|MIN|M3|MP|BUC)?$")
_NUMERIC_TAIL = re.compile(r"^\d+(?:[-/.]\d+)*$")
_TITLE_SPLIT = re.compile(r"[\s()\[\]|,;–—]+")


def title_model_code(title, brand=None) -> str | None:
    """Codul de model din titlu: „IBO 4SD 8-25” → 4SD8-25; „SWQ 2200” → SWQ2200; „RS25” → RS25.

    Se sar brandul și valorile cu unitate de măsură (2.2kW, 18m). O serie scrisă cu majuscule
    (SWQ) urmată de un număr formează codul împreună cu numărul.
    """
    brand_tokens = set((brand or "").upper().split())
    tokens = [t.strip(".:-") for t in _TITLE_SPLIT.split(title or "") if t.strip(".:-")]
    for i, token in enumerate(tokens):
        upper = token.upper()
        if upper in brand_tokens or _UNIT_TOKEN.match(upper):
            continue
        following = tokens[i + 1].upper() if i + 1 < len(tokens) else ""
        numeric_tail = bool(_NUMERIC_TAIL.match(following)) and (not following.isdigit() or len(following) >= 2)
        has_digit = any(ch.isdigit() for ch in upper)
        has_alpha = any(ch.isalpha() for ch in upper)
        if has_digit and has_alpha and len(upper) >= 3:
            return upper + (following if numeric_tail else "")
        if token.isalpha() and token.isupper() and 2 <= len(token) <= 6 and numeric_tail:
            return upper + following
    return None


def model_code_for(mpn, sku, title, brand=None) -> str | None:
    """Codul de model: MPN, „SKU: …” din titlu, modelul din titlu, apoi SKU-ul paginii."""
    sku_in_title = _SKU_IN_TITLE.search(title or "")
    # extract_model din matching_service nu se folosește aici: prinde și puteri („2200 W”).
    candidates = (mpn, sku_in_title.group(1) if sku_in_title else None, title_model_code(title, brand), sku)
    for value in candidates:
        if value and normalize_sku(str(value)):
            return normalize_sku(str(value))[:80]
    return None


def valid_gtin(value) -> str | None:
    digits = re.sub(r"\D", "", str(value or ""))
    if len(digits) not in (8, 12, 13, 14):
        return None
    body, check = digits[:-1], int(digits[-1])
    total = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(body)))
    return digits if (10 - total % 10) % 10 == check else None


# ── Politica de acces ─────────────────────────────────────────────────────────

class RobotsPolicy:
    """robots.txt al unui site, citit o singură dată pe rulare."""

    def __init__(self, base_url: str, fetch, user_agent: str = "*"):
        self.user_agent = user_agent
        self.allow_all = self.deny_all = False
        self.parser = RobotFileParser()
        parsed = urlparse(base_url)
        resp, _, error = fetch(f"{parsed.scheme}://{parsed.netloc}/robots.txt")
        status = getattr(resp, "status_code", None)
        if error or resp is None or status is None or status >= 500:
            self.deny_all = True  # robots.txt inaccesibil: site-ul se sare în această rulare
        elif status in (401, 403):
            self.deny_all = True
        elif status >= 400:
            self.allow_all = True
        else:
            self.parser.parse((resp.text or "").splitlines())

    def allowed(self, url: str) -> bool:
        if self.deny_all:
            return False
        return self.allow_all or self.parser.can_fetch(self.user_agent, url)


@dataclass
class SitePolicy:
    delay: float = 1.0
    max_requests: int = 300
    requests: int = 0
    robots: RobotsPolicy | None = None

    budget_noted: bool = False

    def budget_left(self) -> bool:
        return self.requests < self.max_requests


# ── Rularea ───────────────────────────────────────────────────────────────────

@dataclass
class _RunState:
    run: DiscoveryRun
    alias_map: dict
    active_pairs: set
    lookup: object = None
    policies: dict = field(default_factory=dict)
    contexts: dict = field(default_factory=dict)
    error_lines: list = field(default_factory=list)

    def error(self, code: str, url: str = ""):
        self.run.errors += 1
        if len(self.error_lines) < 50:
            self.error_lines.append(f"{code} {url[:150]}".strip())


def _fetch(url: str, session=None, timeout: int = 15):
    return scraping._get_with_retry(url, timeout=timeout, max_retries=1, retry_delay=2.0, session=session)


def _policy_for(page: CategoryTargetPage, state: _RunState, audits: dict) -> SitePolicy:
    policy = state.policies.get(page.competitor_id)
    if policy is None:
        audit = audits.get(page.competitor_id)
        policy = SitePolicy(
            delay=audit.delay_seconds if audit and audit.delay_seconds is not None
            else settings_service.get("discovery.default_delay"),
            max_requests=audit.max_requests_per_run if audit and audit.max_requests_per_run
            else settings_service.get("discovery.default_max_requests"),
            robots=RobotsPolicy(page.url, _fetch),
        )
        state.policies[page.competitor_id] = policy
    return policy


def _within_policy(url: str, policy: SitePolicy, state: _RunState) -> bool:
    """robots.txt și volumul maxim; la nevoie, pauza dintre cereri. Numără cererea."""
    if not policy.robots.allowed(url):
        state.run.skipped_robots += 1
        return False
    if not policy.budget_left():
        if not policy.budget_noted:
            policy.budget_noted = True
            state.error("volum-maxim-atins", urlparse(url).netloc)
        return False
    if policy.requests and policy.delay > 0:
        time.sleep(policy.delay)
    policy.requests += 1
    return True


def _request(url: str, policy: SitePolicy, state: _RunState):
    """O cerere de listare în limitele politicii. Întoarce răspunsul sau None."""
    if not _within_policy(url, policy, state):
        return None
    resp, _, error = _fetch(url)
    if error or resp is None or getattr(resp, "status_code", 200) >= 400:
        state.error("listare-inaccesibila", url)
        return None
    return resp


def _collect_product_urls(page: CategoryTargetPage, policy: SitePolicy, state: _RunState) -> list[str]:
    urls, seen_pages, next_url = [], set(), page.url
    max_pages = settings_service.get("discovery.max_listing_pages")
    while next_url and len(seen_pages) < max_pages and next_url not in seen_pages:
        seen_pages.add(next_url)
        resp = _request(next_url, policy, state)
        if resp is None:
            break
        found, next_url = listing_product_links(resp.text, next_url, page.competitor.source_host)
        urls.extend(url for url in found if url not in urls)
    if not urls and seen_pages:
        state.error("listare-fara-produse", page.url)
    return urls


def _upsert_product(code: str, url: str, result: dict, now: datetime) -> CompetitorProduct:
    sku = result.get("sku") or result.get("mpn") or "dsc-" + hashlib.sha1(url.encode()).hexdigest()[:12]
    product = (CompetitorProduct.query.filter_by(cod_competitor=code, url=url).first()
               or CompetitorProduct.query.filter_by(cod_competitor=code, sku=sku).first())
    if product is None:
        product = CompetitorProduct(cod_competitor=code, sku=sku[:120], title=result["title"][:255])
        db.session.add(product)
    elif result.get("pret") is not None and product.pret != result["pret"] and product.id:
        db.session.add(PriceHistory(product_id=product.id, pret=result["pret"], sursa="descoperire"))
    product.title = result["title"][:255]
    product.url = url
    product.pret = result.get("pret") if result.get("pret") is not None else product.pret
    product.brand = result.get("brand") or product.brand
    product.descriere = result.get("descriere") or product.descriere
    product.categorie = result.get("categorie") or product.categorie
    product.image_url = result.get("imagine") or product.image_url
    product.imported_at = now
    db.session.flush()
    return product


def _record_sighting(page, product, brand_id, result, state: _RunState, now: datetime):
    sighting = DiscoverySighting.query.filter_by(product_id=product.id, category_id=page.category_id).first()
    if sighting is None:
        sighting = DiscoverySighting(product_id=product.id, category_id=page.category_id, first_seen_at=now)
        db.session.add(sighting)
    sighting.run_id = state.run.id
    sighting.target_page_id = page.id
    sighting.competitor_id = page.competitor_id
    sighting.brand_id = brand_id
    sighting.mpn = (result.get("mpn") or None) and str(result["mpn"])[:80]
    sighting.gtin = valid_gtin(result.get("gtin"))
    sighting.model_code = model_code_for(result.get("mpn"), result.get("sku"), result.get("title"),
                                         brand=result.get("brand"))
    sighting.last_seen_at = now
    state.run.sightings_kept += 1


def _site_setup(code: str, state: _RunState):
    """Selectorii și contextul de brand ai unui site, calculați o singură dată pe rulare."""
    if code not in state.contexts:
        config = ScrapingConfig.query.filter_by(competitor_code=code).first()
        configured = {k: v for k, v in (config.selectors() if config else {}).items() if v}
        state.contexts[code] = ({**DISCOVERY_SELECTORS, **configured}, brand_context_for(code, state.lookup))
    return state.contexts[code]


def _process_product(url: str, page: CategoryTargetPage, policy: SitePolicy, state: _RunState):
    if not _within_policy(url, policy, state):
        return
    code = page.competitor.internal_code
    selectors, context = _site_setup(code, state)
    result = scraping.scrape_product_page(url, selectors, max_retries=1, retry_delay=2.0, brand_context=context)
    if result.get("error") or not result.get("title"):
        state.error("produs-inaccesibil", url)
        return
    state.run.products_scraped += 1
    brand_id = state.alias_map.get(canonical_brand(result.get("brand")))
    if brand_id is None:
        state.run.skipped_brand += 1
        return
    if (brand_id, page.category_id) not in state.active_pairs:
        state.run.skipped_matrix += 1
        return
    now = datetime.utcnow()
    product = _upsert_product(code, url, result, now)
    _record_sighting(page, product, brand_id, result, state, now)
    db.session.commit()


def start_run(category_id: int | None = None, started_by: str | None = None) -> DiscoveryRun:
    if DiscoveryRun.query.filter_by(status=RUN_RUNNING).first():
        raise CatalogError("O descoperire rulează deja. Așteaptă să se termine sau oprește-o.")
    pages = active_target_pages(category_id)
    run = DiscoveryRun(status=RUN_RUNNING, category_id=category_id, started_by=started_by, pages_total=len(pages))
    db.session.add(run)
    db.session.commit()
    return run


def execute_run(run_id: int) -> DiscoveryRun:
    """Rulează descoperirea (sincron). În aplicație se apelează dintr-un fir separat."""
    run = db.session.get(DiscoveryRun, run_id)
    state = _RunState(
        run=run,
        alias_map=confirmed_alias_map(),
        active_pairs={(p.brand_id, p.category_id) for p in BrandCategory.query.filter_by(status=PAIR_ACTIVE)},
        lookup=title_lookup(),
    )
    try:
        audits = latest_audits()
        for page in active_target_pages(run.category_id):
            if run.id in _stop_requests:
                run.status = RUN_STOPPED
                break
            policy = _policy_for(page, state, audits)
            if policy.robots.deny_all:
                state.error("robots-inaccesibil-sau-interzis", page.url)
            else:
                urls = _collect_product_urls(page, policy, state)
                run.urls_found += len(urls)
                for url in urls:
                    if run.id in _stop_requests:
                        break
                    _process_product(url, page, policy, state)
                page.last_discovered_at = datetime.utcnow()
            run.pages_done += 1
            run.error_summary = "\n".join(state.error_lines) or None
            db.session.commit()
        if run.status == RUN_RUNNING:
            run.status = RUN_DONE
    except Exception as exc:  # jurnal minimal: tipul erorii, fără conținut
        db.session.rollback()
        run = db.session.get(DiscoveryRun, run_id)
        run.status = RUN_ERROR
        state.error_lines.append(f"exceptie {type(exc).__name__}")
    finally:
        _stop_requests.discard(run_id)
    run.finished_at = datetime.utcnow()
    run.error_summary = "\n".join(state.error_lines) or None
    db.session.commit()
    return run


def run_in_background(app, run_id: int) -> threading.Thread:
    def target():
        with app.app_context():
            try:
                execute_run(run_id)
            finally:
                db.session.remove()

    thread = threading.Thread(target=target, daemon=True, name=f"discovery-{run_id}")
    thread.start()
    return thread


def request_stop(run_id: int) -> None:
    _stop_requests.add(run_id)


def mark_stale_runs() -> int:
    """La pornire: rulările rămase „running” dintr-o sesiune anterioară devin „error”."""
    stale = DiscoveryRun.query.filter_by(status=RUN_RUNNING).all()
    for run in stale:
        run.status, run.finished_at = RUN_ERROR, datetime.utcnow()
        run.error_summary = ((run.error_summary or "") + "\nintrerupta-la-repornire").strip()
    if stale:
        db.session.commit()
    return len(stale)


# ── Prezentare ────────────────────────────────────────────────────────────────

def discovery_overview() -> dict:
    from sqlalchemy import func

    from app.models.catalog import Brand, OwnCategory
    from app.services.source_audit_service import approved_competitor_ids, category_coverage

    approved = approved_competitor_ids()
    coverage = category_coverage(CategoryTargetPage.query.all(), approved)
    summary = (
        db.session.query(
            DiscoverySighting.category_id, DiscoverySighting.brand_id,
            func.count(DiscoverySighting.id), func.count(func.distinct(DiscoverySighting.competitor_id)),
            func.count(func.distinct(DiscoverySighting.model_code)), func.max(DiscoverySighting.last_seen_at),
        )
        .group_by(DiscoverySighting.category_id, DiscoverySighting.brand_id).all()
    )
    categories = {c.id: c for c in OwnCategory.query.all()}
    brands = {b.id: b for b in Brand.query.all()}
    rows = sorted(
        ({"category": categories.get(cat), "brand": brands.get(brand), "sightings": n, "sites": sites,
          "models": models, "last_seen": last}
         for cat, brand, n, sites, models, last in summary),
        key=lambda row: ((row["category"].path if row["category"] else ""), (row["brand"].name if row["brand"] else "")),
    )
    return {
        "coverage": coverage,
        "ready_categories": [row["category"] for row in coverage if row["approved_sites"]],
        "runs": DiscoveryRun.query.order_by(DiscoveryRun.id.desc()).limit(20).all(),
        "running": DiscoveryRun.query.filter_by(status=RUN_RUNNING).first(),
        "summary": rows,
        "total_sightings": DiscoverySighting.query.count(),
        "candidate_counts": _candidate_counts(),
    }


def _candidate_counts() -> dict:
    from app.services.candidate_service import status_counts

    return status_counts()
