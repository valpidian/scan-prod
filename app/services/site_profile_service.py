"""Biblioteca de profiluri de site: recunoașterea platformei, selectori gata făcuți, evaluarea și optimizarea lor.

Fluxul:

1. **Recunoaștere** (`detect_platform`): din HTML și antete se recunoaște platforma magazinului (WooCommerce,
   PrestaShop, Magento, Shopify, OpenCart, Gomag, MerchantPro) și ce date structurate are pagina.
2. **Seturi de selectori candidate**: configurarea actuală, datele structurate (JSON-LD), profilul platformei,
   profilurile salvate de pe alte site-uri cu aceeași platformă, opțional propunerea automată.
3. **Evaluare** (`evaluate_sets`, fără rețea): fiecare set se aplică pe aceleași pagini descărcate o singură dată.
   Pentru fiecare câmp contează câte pagini au o valoare validă, iar o valoare identică pe toate paginile
   (de exemplu titlul site-ului în loc de titlul produsului) e penalizată.
4. **Recomandare**: pentru fiecare câmp, selectorul cu cel mai bun scor; la egalitate rămâne cel actual.
5. **Salvare ca profil**: un set care merge se salvează și se aplică pe alte surse.

Selectorii platformelor sunt doar punct de plecare: se aplică după evaluare, pe paginile reale ale sursei.
"""
from __future__ import annotations

import json
import random
import re
from dataclasses import dataclass, field
from datetime import datetime
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from app.extensions import db
from app.models.competitor import Competitor
from app.models.scraping_config import ScrapingConfig
from app.models.scraping_url import ScrapingUrl
from app.models.site_profile import SiteProfile, SourcePlatform

FIELDS = ("title", "pret", "sku", "brand", "categorie", "descriere")
FIELD_LABELS = {"title": "Titlu", "pret": "Preț", "sku": "SKU", "brand": "Brand", "categorie": "Categorie",
                "descriere": "Descriere"}
# Câmpuri care trebuie să difere între produse; brandul și categoria pot coincide legitim.
DISTINCT_FIELDS = ("title", "pret", "sku", "descriere")
SAMPLE_MAX = 20
SET_CURRENT, SET_STRUCTURED, SET_AUTO = "Configurarea actuală", "Date structurate (JSON-LD)", "Propunere automată"


class ProfileError(ValueError):
    """Eroare afișabilă."""


# ── Platformele cunoscute ─────────────────────────────────────────────────────
# Indicii: (tip, model, greutate). Tipuri: html (subșir în pagină), generator (meta generator),
# header (nume:valoare în antete), cookie (nume de cookie).

PLATFORMS = {
    "woocommerce": {
        "label": "WooCommerce (WordPress)",
        "fingerprints": [
            ("html", "wp-content/plugins/woocommerce", 2.0), ("generator", "woocommerce", 2.0),
            ("html", "woocommerce-product-gallery", 1.0), ("html", "class=\"woocommerce", 1.0),
            ("cookie", "woocommerce_", 1.0), ("html", "wp-content/", 0.5),
        ],
        "url_filter": r"/(produs|product|products|shop)/[^/?#]+/?$",
        "sitemaps": ["/product-sitemap.xml", "/wp-sitemap-posts-product-1.xml", "/sitemap_index.xml"],
        "selectors": {
            "title": "h1.product_title",
            "pret": "p.price ins .woocommerce-Price-amount, p.price > .woocommerce-Price-amount, .summary .price .amount",
            "sku": ".product_meta .sku",
            "brand": "",
            "categorie": "",
            "descriere": ".woocommerce-product-details__short-description, #tab-description",
        },
    },
    "prestashop": {
        "label": "PrestaShop",
        "fingerprints": [
            ("generator", "prestashop", 2.0), ("html", "var prestashop", 2.0), ("cookie", "prestashop-", 1.5),
            ("html", "/modules/ps_", 1.0), ("html", "/themes/classic/", 0.5), ("header", "powered-by:prestashop", 2.0),
        ],
        "url_filter": r"/\d+-[^/]+\.html$",
        "sitemaps": ["/1_index_sitemap.xml", "/1_ro_0_sitemap.xml", "/sitemap.xml"],
        "selectors": {
            "title": "h1[itemprop='name'], h1.product-title, h1.h1",
            "pret": ".current-price [itemprop='price'], .current-price-value, [itemprop='price']",
            "sku": "[itemprop='sku'], .product-reference span",
            "brand": ".product-manufacturer a, [itemprop='brand'] [itemprop='name']",
            "categorie": "",
            "descriere": "#description .product-description, [itemprop='description']",
        },
    },
    "magento": {
        "label": "Magento / OpenMage",
        "fingerprints": [
            ("html", "data-mage-init", 2.0), ("html", "mage/cookies", 1.5), ("html", "/static/version", 1.0),
            ("html", "magento_", 0.5), ("cookie", "frontend=", 0.5), ("header", "x-magento", 2.0),
            ("html", "skin/frontend/", 1.5),
        ],
        "url_filter": r"\.html$",
        "sitemaps": ["/sitemap.xml", "/media/sitemap.xml", "/pub/sitemap.xml"],
        "selectors": {
            "title": "h1.page-title span, h1.page-title, .product-name h1",
            "pret": "[data-price-type='finalPrice'] [data-price-amount], [data-price-type='finalPrice'], .price-box .price",
            "sku": ".product.attribute.sku .value, [itemprop='sku']",
            "brand": "",
            "categorie": "",
            "descriere": ".product.attribute.description .value, .product.attribute.overview .value",
        },
    },
    "shopify": {
        "label": "Shopify",
        "fingerprints": [
            ("html", "cdn.shopify.com", 2.0), ("html", "shopify.theme", 1.5), ("header", "x-shopify", 2.0),
            ("header", "powered-by:shopify", 2.0), ("cookie", "_shopify_", 1.0),
        ],
        "url_filter": r"/products/[^/?#]+$",
        "sitemaps": ["/sitemap.xml", "/sitemap_products_1.xml"],
        "selectors": {
            "title": "h1.product__title, h1.product-single__title, h1.product_name, .product__title h1",
            "pret": ".price-item--sale, .price-item--regular, [data-product-price], .product__price",
            "sku": "[data-sku], .product-single__sku, .product__sku",
            "brand": ".product__vendor, .product-single__vendor",
            "categorie": "",
            "descriere": ".product__description, .product-single__description",
        },
    },
    "opencart": {
        "label": "OpenCart",
        "fingerprints": [
            ("html", "catalog/view/theme", 2.0), ("html", "route=product/product", 1.5),
            ("html", "index.php?route=", 1.0), ("cookie", "ocsessid", 1.5), ("generator", "opencart", 2.0),
        ],
        "url_filter": None,
        "sitemaps": ["/index.php?route=extension/feed/google_sitemap", "/index.php?route=feed/google_sitemap",
                     "/sitemap.xml"],
        "selectors": {
            "title": "#content h1, .product-title h1, h1",
            "pret": ".price-new, #product .price, ul.list-unstyled h2, .product-price",
            "sku": "",
            "brand": "a[href*='manufacturer_id'], .manufacturer a",
            "categorie": "",
            "descriere": "#tab-description",
        },
    },
    "gomag": {
        "label": "Gomag",
        "fingerprints": [("html", "gomag.ro", 1.5), ("html", "cdn.gomag", 2.0), ("html", "gomagcdn", 2.0),
                         ("generator", "gomag", 2.0)],
        "url_filter": r"\.html$",
        "sitemaps": ["/sitemap.xml"],
        "selectors": {
            "title": "h1.title-page, h1",
            "pret": ".price .real_price, .product-price .price, [itemprop='price']",
            "sku": ".__cod .value, [itemprop='sku']",
            "brand": ".__brand a, [itemprop='brand']",
            "categorie": "",
            "descriere": "#description, .product-description",
        },
    },
    "merchantpro": {
        "label": "MerchantPro",
        "fingerprints": [("html", "merchantpro", 2.0), ("generator", "merchantpro", 2.0),
                         ("html", "mpcdn", 1.0)],
        "url_filter": None,
        "sitemaps": ["/sitemap.xml"],
        "selectors": {
            "title": "h1",
            "pret": "[itemprop='price'], .product-price",
            "sku": "[itemprop='sku']",
            "brand": "[itemprop='brand']",
            "categorie": "",
            "descriere": "[itemprop='description']",
        },
    },
}

STRUCTURED_SELECTORS = {"title": "jsonld:title", "pret": "jsonld:pret", "sku": "jsonld:sku", "brand": "",
                        "categorie": "", "descriere": "jsonld:descriere"}

_GENERATOR = re.compile(r"<meta[^>]+name=[\"']generator[\"'][^>]*content=[\"']([^\"']+)", re.IGNORECASE)
_GENERATOR_REV = re.compile(r"<meta[^>]+content=[\"']([^\"']+)[\"'][^>]*name=[\"']generator", re.IGNORECASE)


def profile_tables_ready() -> bool:
    return db.inspect(db.engine).has_table("site_profiles")


# ── Recunoaștere ──────────────────────────────────────────────────────────────

@dataclass
class Detection:
    platform: str | None = None
    confidence: float = 0.0
    evidence: list = field(default_factory=list)
    scores: dict = field(default_factory=dict)
    structured: dict = field(default_factory=dict)

    @property
    def label(self):
        return PLATFORMS[self.platform]["label"] if self.platform else "necunoscută"

    def as_dict(self):
        return {"platform": self.platform, "label": self.label, "confidence": round(self.confidence, 2),
                "evidence": self.evidence, "scores": {k: round(v, 2) for k, v in self.scores.items()},
                "structured": self.structured}


def structured_flags(html: str) -> dict:
    """Ce date structurate are pagina: JSON-LD Product, microdata Product, OpenGraph product, breadcrumb."""
    lower = html.lower()
    jsonld_blocks = re.findall(r"<script[^>]+application/ld\+json[^>]*>(.*?)</script>", html, re.IGNORECASE | re.DOTALL)
    jsonld_text = " ".join(jsonld_blocks).lower()
    return {
        "jsonld_product": '"product"' in jsonld_text or "'product'" in jsonld_text,
        "jsonld_breadcrumb": "breadcrumblist" in jsonld_text,
        "microdata_product": "schema.org/product" in lower and "itemtype" in lower,
        "og_product": 'og:type" content="product' in lower or "product:price:amount" in lower,
    }


def detect_platform(html: str, headers: dict | None = None, cookies: str = "") -> Detection:
    """Platforma magazinului din HTML, antete și cookie-uri. Pur: nu face cereri."""
    lower = (html or "").lower()
    generator = " ".join(m.lower() for m in _GENERATOR.findall(html or "") + _GENERATOR_REV.findall(html or ""))
    header_text = " ".join(f"{k.lower()}:{str(v).lower().replace(' ', '')}" for k, v in (headers or {}).items())
    cookie_text = (cookies or "").lower()
    detection = Detection(structured=structured_flags(html or ""))
    for key, platform in PLATFORMS.items():
        score = 0.0
        for kind, pattern, weight in platform["fingerprints"]:
            haystack = {"html": lower, "generator": generator, "header": header_text, "cookie": cookie_text}[kind]
            if pattern in haystack:
                score += weight
                detection.evidence.append(f"{platform['label']}: {kind} „{pattern}”")
        if score:
            detection.scores[key] = score
    if detection.scores:
        best = max(detection.scores, key=detection.scores.get)
        # WordPress fără WooCommerce dă doar „wp-content/” (0,5): nu e suficient.
        if detection.scores[best] >= 1.5:
            detection.platform = best
            detection.confidence = min(1.0, detection.scores[best] / 4.0)
    return detection


def merge_detections(detections: list[Detection]) -> Detection:
    merged = Detection()
    for d in detections:
        for key, score in d.scores.items():
            merged.scores[key] = merged.scores.get(key, 0.0) + score
        merged.evidence.extend(e for e in d.evidence if e not in merged.evidence)
        for flag, value in d.structured.items():
            merged.structured[flag] = merged.structured.get(flag, False) or value
    if merged.scores:
        best = max(merged.scores, key=merged.scores.get)
        if merged.scores[best] >= 1.5:
            merged.platform, merged.confidence = best, min(1.0, merged.scores[best] / 4.0)
    return merged


# ── Acces la rețea (izolat, ca testele să-l poată înlocui) ────────────────────

def _competitor(code: str) -> Competitor:
    competitor = Competitor.query.filter_by(internal_code=(code or "").strip().upper()).first()
    if competitor is None:
        raise ProfileError(f"Sursă inexistentă: {code}.")
    return competitor


def _config(code: str) -> ScrapingConfig | None:
    return ScrapingConfig.query.filter_by(competitor_code=code).first()


def _session_for(code: str, base_url: str):
    from app.services.web_scraping_service import make_session

    config = _config(code)
    user_agent = config.user_agent if config else None
    block = config.block_resources if config and config.block_resources is not None else True
    return make_session(user_agent=user_agent, base_url=base_url, block_resources=block), config


def fetch_page(url: str, session=None, timeout: int = 15):
    """(html, antete, cookie-uri, eroare). Un singur reîncercat; fără excepții."""
    from app.services.web_scraping_service import _get_with_retry

    resp, _, error = _get_with_retry(url, timeout=timeout, max_retries=1, retry_delay=2.0, session=session)
    if error or resp is None:
        return None, {}, "", error or "fără răspuns"
    cookies = " ".join(f"{c.name}=" for c in getattr(resp, "cookies", []) or [])
    return resp.text, dict(resp.headers or {}), cookies, None


def _pause(config):
    from app.services.web_scraping_service import _sleep_delay

    if config:
        _sleep_delay(config.delay or 0, config.randomize_delay)


def sample_urls(code: str, n: int = 5) -> list[str]:
    """URL-uri de produs ale sursei pentru eșantion: întâi cele scanate cu succes, apoi cele în așteptare."""
    n = max(1, min(int(n or 5), SAMPLE_MAX))

    def urls_with(status):
        return [u for (u,) in db.session.query(ScrapingUrl.url).filter_by(competitor_code=code, status=status)
                .order_by(ScrapingUrl.id).limit(500)]

    scraped = urls_with("scraped")
    rows = scraped if len(scraped) >= n else scraped + urls_with("pending")
    if len(rows) <= n:
        return rows
    return random.Random(code).sample(rows, n)  # stabil pentru aceeași sursă: evaluări comparabile


def find_sitemaps(base_url: str, platform: str | None, session=None, fetch=None) -> list[dict]:
    """Sitemap-urile din robots.txt plus căile tipice platformei; se păstrează doar cele care răspund cu XML."""
    fetch = fetch or (lambda url: fetch_page(url, session=session, timeout=10))
    root = f"{urlparse(base_url).scheme}://{urlparse(base_url).netloc}"
    candidates = []
    robots, _, _, _ = fetch(root + "/robots.txt")
    for line in (robots or "").splitlines():
        if line.lower().startswith("sitemap:"):
            candidates.append((line.split(":", 1)[1].strip(), "robots.txt"))
    for path in (PLATFORMS.get(platform, {}).get("sitemaps") or ["/sitemap.xml", "/sitemap_index.xml"]):
        candidates.append((urljoin(root, path), "platformă"))
    found, seen = [], set()
    for url, origin in candidates[:10]:
        if url in seen:
            continue
        seen.add(url)
        body, _, _, error = fetch(url)
        head = (body or "")[:3000].lower()
        if error or not ("<urlset" in head or "<sitemapindex" in head):
            continue
        found.append({"url": url, "kind": "index" if "<sitemapindex" in head else "urlset", "origin": origin,
                      "entries": head.count("<loc>") if "<sitemapindex" in head else None})
    return found


def detect_source(code: str, check_sitemaps: bool = True, fetch=None) -> SourcePlatform:
    """Recunoaște platforma unei surse (prima pagină + o pagină de produs) și o salvează."""
    competitor = _competitor(code)
    session, config = _session_for(competitor.internal_code, competitor.source_url)
    fetch = fetch or (lambda url: fetch_page(url, session=session))
    detections, errors = [], []
    urls = [competitor.source_url] + sample_urls(competitor.internal_code, 1)
    for index, url in enumerate(dict.fromkeys(urls)):
        if index:
            _pause(config)
        html, headers, cookies, error = fetch(url)
        if error:
            errors.append(f"{url}: {error}")
            continue
        detections.append(detect_platform(html, headers, cookies))
    if not detections:
        raise ProfileError("Nicio pagină nu s-a putut descărca: " + "; ".join(errors)[:300])
    merged = merge_detections(detections)
    sitemaps = find_sitemaps(competitor.source_url, merged.platform, fetch=fetch) if check_sitemaps else []
    row = db.session.get(SourcePlatform, competitor.internal_code) or SourcePlatform(
        competitor_code=competitor.internal_code)
    row.platform, row.confidence = merged.platform, merged.confidence
    row.evidence = json.dumps(merged.evidence[:20], ensure_ascii=False)
    row.structured = json.dumps(merged.structured)
    row.sitemaps = json.dumps(sitemaps, ensure_ascii=False)
    row.detected_at = datetime.utcnow()
    db.session.add(row)
    db.session.commit()
    return row


# ── Seturi de selectori ───────────────────────────────────────────────────────

def _normalize_set(selectors: dict) -> dict:
    return {f: (str(selectors.get(f) or "").strip()) for f in FIELDS}


def current_selectors(code: str) -> dict:
    config = _config(code)
    return _normalize_set(config.selectors() if config else {})


def candidate_sets(code: str, platform: str | None = None, extra: list[dict] | None = None) -> list[dict]:
    """Seturile de evaluat: actuală, JSON-LD, platforma, profilurile salvate (aceeași platformă întâi), extra."""
    sets = [{"name": SET_CURRENT, "selectors": current_selectors(code), "origin": "actual"},
            {"name": SET_STRUCTURED, "selectors": dict(STRUCTURED_SELECTORS), "origin": "structurat"}]
    if platform in PLATFORMS:
        sets.append({"name": f"Profil {PLATFORMS[platform]['label']}", "selectors": dict(PLATFORMS[platform]["selectors"]),
                     "origin": f"platformă:{platform}"})
    if profile_tables_ready():
        saved = SiteProfile.query.order_by(SiteProfile.name).all()
        saved.sort(key=lambda p: (p.platform != platform, p.name))
        for profile in saved[:5]:
            sets.append({"name": f"Salvat: {profile.name}", "selectors": _normalize_set(profile.selector_map),
                         "origin": f"salvat:{profile.id}"})
    for index, item in enumerate(extra or []):
        sets.append({"name": item.get("name") or f"Set {index + 1}", "selectors": _normalize_set(item.get("selectors") or {}),
                     "origin": "extra"})
    # Seturile identice se evaluează o singură dată.
    unique, seen = [], set()
    for item in sets:
        key = tuple(item["selectors"][f] for f in FIELDS)
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return unique


def auto_set(url: str, session=None) -> dict | None:
    from app.services.web_scraping_service import auto_discover_selectors

    result = auto_discover_selectors(url, session=session)
    if not isinstance(result, dict) or result.get("error"):
        return None
    selectors = {f: (result.get(f) or {}).get("selector") or "" for f in FIELDS}
    selectors["categorie"] = ""  # categoria: automat din breadcrumb
    return {"name": SET_AUTO, "selectors": selectors, "origin": "auto"}


# ── Evaluare (fără rețea) ─────────────────────────────────────────────────────

def _valid(field_name: str, value) -> bool:
    if value in (None, ""):
        return False
    if field_name == "pret":
        try:
            return float(value) > 0
        except (TypeError, ValueError):
            return False
    text = str(value).strip()
    if field_name == "title":
        return 3 <= len(text) <= 300
    if field_name == "descriere":
        return len(text) >= 20
    if field_name == "sku":
        return 1 <= len(text) <= 120
    return bool(text)


def evaluate_sets(pages: list[tuple[str, str]], sets: list[dict], brand_context=None) -> dict:
    """Aplică fiecare set pe aceleași pagini (url, html) și dă scoruri pe câmp. Nu face cereri."""
    from app.services.web_scraping_service import _extract_structured, parse_product_html

    parsed_pages = []
    for url, html in pages:
        try:
            parsed_pages.append((url, html, BeautifulSoup(html, "html.parser"), _extract_structured(html, url)))
        except Exception:  # noqa: BLE001 - o pagină stricată nu oprește evaluarea
            continue
    n = len(parsed_pages)
    rows = {f: [] for f in FIELDS}
    for item in sets:
        values = {f: [] for f in FIELDS}
        failures = 0
        for url, html, soup, structured in parsed_pages:
            try:
                result = parse_product_html(html, url, item["selectors"], brand_context=brand_context, soup=soup,
                                            structured=structured)
            except Exception:  # noqa: BLE001 - selector CSS invalid în set
                failures += 1
                result = {}
            for f in FIELDS:
                values[f].append(result.get(f))
        for f in FIELDS:
            valid = [v for v in values[f] if _valid(f, v)]
            distinct = len({str(v) for v in valid})
            score = len(valid) / n if n else 0.0
            warning = None
            if f in DISTINCT_FIELDS and len(valid) >= 3 and distinct == 1:
                score *= 0.2
                warning = "aceeași valoare pe toate paginile (probabil nu e câmpul produsului)"
            if failures:
                warning = (warning + "; " if warning else "") + f"selector invalid pe {failures} pagini"
            rows[f].append({"set": item["name"], "origin": item.get("origin"), "selector": item["selectors"][f],
                            "score": round(score, 3), "valid": len(valid), "distinct": distinct,
                            "examples": [str(v)[:90] for v in valid[:3]], "warning": warning})
    recommended = {}
    for f in FIELDS:
        current = next((r for r in rows[f] if r["origin"] == "actual"), None)
        best = max(rows[f], key=lambda r: (r["score"], r["origin"] == "actual", r["origin"] == "structurat"),
                   default=None)
        if best is None:
            continue
        recommended[f] = {"selector": best["selector"], "set": best["set"], "score": best["score"],
                          "current_score": current["score"] if current else 0.0,
                          "improves": bool(current) and best["score"] > current["score"]}
    overall = {}
    for item in sets:
        scores = [next(r["score"] for r in rows[f] if r["set"] == item["name"]) for f in FIELDS]
        overall[item["name"]] = round(sum(scores) / len(scores), 3) if scores else 0.0
    combined = round(sum(r["score"] for r in recommended.values()) / len(FIELDS), 3) if recommended else 0.0
    return {"pages": n, "fields": rows, "recommended": recommended, "overall": overall, "combined": combined}


def evaluate_source(code: str, sample_size: int = 5, urls: list[str] | None = None, include_auto: bool = False,
                    extra_sets: list[dict] | None = None, fetch=None) -> dict:
    """Descarcă eșantionul o singură dată și evaluează toate seturile candidate."""
    from app.services.brand_catalog_service import catalog_tables_ready
    from app.services.web_scraping_service import _brand_context

    competitor = _competitor(code)
    code = competitor.internal_code
    urls = [u for u in (urls or []) if str(u).startswith(("http://", "https://"))][:SAMPLE_MAX] or \
        sample_urls(code, sample_size)
    if not urls:
        raise ProfileError("Sursa nu are URL-uri de produs. Populează întâi URL-urile (sitemap sau categorie).")
    session, config = _session_for(code, competitor.source_url)
    fetch = fetch or (lambda url: fetch_page(url, session=session, timeout=(config.timeout if config else 15)))
    pages, errors = [], []
    for index, url in enumerate(urls):
        if index:
            _pause(config)
        html, _, _, error = fetch(url)
        if error:
            errors.append({"url": url, "error": str(error)[:200]})
        else:
            pages.append((url, html))
    if not pages:
        raise ProfileError("Nicio pagină din eșantion nu s-a putut descărca.")
    detection = db.session.get(SourcePlatform, code) if db.inspect(db.engine).has_table("source_platforms") else None
    platform = detection.platform if detection else merge_detections([detect_platform(h) for _, h in pages]).platform
    extra = list(extra_sets or [])
    if include_auto:
        proposal = auto_set(pages[0][0], session=session)
        if proposal:
            extra.append(proposal)
    sets = candidate_sets(code, platform, extra)
    brand_context = _brand_context(code) if catalog_tables_ready() else None
    result = evaluate_sets(pages, sets, brand_context=brand_context)
    result.update(code=code, platform=platform, urls=[u for u, _ in pages], errors=errors,
                  sets=[{"name": s["name"], "origin": s["origin"]} for s in sets])
    return result


# ── Aplicare și profiluri salvate ─────────────────────────────────────────────

def apply_selectors(code: str, selectors: dict, url_filter: str | None = None) -> ScrapingConfig:
    """Scrie selectorii primiți (doar câmpurile date) în configurarea scanării sursei."""
    code = _competitor(code).internal_code
    unknown = set(selectors) - set(FIELDS)
    if unknown:
        raise ProfileError(f"Câmpuri necunoscute: {', '.join(sorted(unknown))}.")
    config = _config(code)
    if config is None:
        config = ScrapingConfig(competitor_code=code)
        db.session.add(config)
    for f, value in selectors.items():
        setattr(config, f"sel_{f}", (str(value).strip() or None) if value is not None else None)
    if url_filter is not None:
        if url_filter:
            try:
                re.compile(url_filter)
            except re.error:
                raise ProfileError("Filtrul de URL nu e o expresie regulată validă.") from None
        config.url_filter = url_filter or None
    db.session.commit()
    return config


def apply_recommended(code: str, evaluation: dict, only_improvements: bool = True) -> dict:
    changes = {f: r["selector"] for f, r in (evaluation.get("recommended") or {}).items()
               if not only_improvements or r.get("improves")}
    if changes:
        apply_selectors(code, changes)
    return changes


def profile_choices() -> list[dict]:
    choices = [{"key": f"platforma:{key}", "name": p["label"], "kind": "platformă", "platform": key}
               for key, p in PLATFORMS.items()]
    if profile_tables_ready():
        choices += [{"key": f"salvat:{p.id}", "name": p.name, "kind": "salvat", "platform": p.platform}
                    for p in SiteProfile.query.order_by(SiteProfile.name)]
    return choices


def resolve_profile(key: str) -> dict:
    kind, _, ident = (key or "").partition(":")
    if kind == "platforma" and ident in PLATFORMS:
        p = PLATFORMS[ident]
        return {"name": p["label"], "selectors": dict(p["selectors"]), "url_filter": p["url_filter"], "platform": ident}
    if kind == "salvat" and ident.isdigit() and profile_tables_ready():
        profile = db.session.get(SiteProfile, int(ident))
        if profile:
            return {"name": profile.name, "selectors": _normalize_set(profile.selector_map),
                    "url_filter": profile.url_filter, "platform": profile.platform}
    raise ProfileError("Profil inexistent.")


def apply_profile(code: str, key: str, with_url_filter: bool = True) -> dict:
    profile = resolve_profile(key)
    config = _config(_competitor(code).internal_code)
    url_filter = None
    if with_url_filter and profile["url_filter"] and not (config and config.url_filter):
        url_filter = profile["url_filter"]
    apply_selectors(code, profile["selectors"], url_filter=url_filter)
    return {"profile": profile["name"], "selectors": profile["selectors"], "url_filter_set": url_filter}


def save_profile(code: str, name: str, notes: str = "", quality: dict | None = None, user: str | None = None,
                 overwrite: bool = False) -> SiteProfile:
    if not profile_tables_ready():
        raise ProfileError("Tabelele profilurilor lipsesc: aplică migrările.")
    competitor = _competitor(code)
    name = (name or "").strip()[:80]
    if len(name) < 2:
        raise ProfileError("Dă profilului un nume (cel puțin 2 caractere).")
    selectors = current_selectors(competitor.internal_code)
    if not any(selectors.values()):
        raise ProfileError("Sursa nu are selectori configurați: nu e nimic de salvat.")
    profile = SiteProfile.query.filter(db.func.lower(SiteProfile.name) == name.lower()).first()
    if profile and not overwrite:
        raise ProfileError(f"Există deja profilul „{profile.name}”. Bifează suprascrierea sau alege alt nume.")
    profile = profile or SiteProfile(name=name)
    detection = db.session.get(SourcePlatform, competitor.internal_code) \
        if db.inspect(db.engine).has_table("source_platforms") else None
    config = _config(competitor.internal_code)
    profile.platform = detection.platform if detection else None
    profile.selectors = json.dumps(selectors, ensure_ascii=False)
    profile.url_filter = config.url_filter if config else None
    profile.notes = (notes or "").strip()[:255] or None
    profile.source_code = competitor.internal_code
    profile.quality = json.dumps(quality) if quality else profile.quality
    profile.created_by = profile.created_by or user
    db.session.add(profile)
    db.session.commit()
    return profile


def delete_profile(profile_id: int) -> str:
    profile = db.session.get(SiteProfile, profile_id) if profile_tables_ready() else None
    if profile is None:
        raise ProfileError("Profil inexistent.")
    name = profile.name
    db.session.delete(profile)
    db.session.commit()
    return name


def library_overview() -> dict:
    ready = profile_tables_ready()
    detections = {d.competitor_code: d for d in SourcePlatform.query.all()} if ready else {}
    return {
        "ready": ready,
        "platforms": [{"key": k, **{kk: v for kk, v in p.items() if kk != "fingerprints"},
                       "signals": len(p["fingerprints"])} for k, p in PLATFORMS.items()],
        "saved": SiteProfile.query.order_by(SiteProfile.name).all() if ready else [],
        "sources": [{"competitor": c, "detection": detections.get(c.internal_code)}
                    for c in Competitor.query.order_by(Competitor.internal_code)],
    }
