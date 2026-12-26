"""Biblioteca de unelte MCP. Fiecare unealtă are un nivel de drepturi:

- ``citire``: doar interogări (stare, produse, configurări, rezultate);
- ``operare``: modificări și acțiuni (surse, selectori, scanări, dicționar, audit, descoperire, decizii);
- ``complet``: și ștergeri, plus ``app_request`` cu orice metodă pe orice rută a aplicației.

Unealta ``app_request`` asigură acoperirea completă: tot ce face interfața se poate face și de aici.
Celelalte unelte sunt scurtături structurate pentru fluxul principal, ușor de folosit de un agent.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Callable

from flask import current_app
from sqlalchemy import func, or_

from app.extensions import db
from app.models.competitor import Competitor
from app.models.competitor_product import CompetitorProduct
from app.models.price_history import PriceHistory
from app.models.scraping_config import ScrapingConfig
from app.models.scraping_log import ScrapingLog
from app.models.scraping_url import ScrapingUrl
from app.services import brand_catalog_service as catalog
from app.services import settings_service
from app.services.mcp.access import AGENT_USERNAME, scope_allows
from app.services.mcp.internal import InternalClient

SELECTOR_FIELDS = ("sku", "title", "pret", "brand", "descriere", "categorie", "imagine",
                   "unitate", "stoc", "pret_vechi", "specificatii")


class ToolError(ValueError):
    """Eroare afișabilă agentului (argumente greșite, stare nepermisă)."""


@dataclass
class ToolContext:
    scope: str
    user_id: int
    client_ip: str | None = None
    actor: str = AGENT_USERNAME  # „mcp:<nume agent>”, în câmpurile „făcut de”
    _client: InternalClient | None = None

    @property
    def client(self) -> InternalClient:
        if self._client is None:
            self._client = InternalClient(current_app._get_current_object(), self.user_id)
        return self._client


@dataclass
class Tool:
    name: str
    description: str
    properties: dict
    required: list
    scope: str
    handler: Callable
    destructive: bool = False
    open_world: bool = False  # face cereri spre site-uri externe

    def schema(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": {"type": "object", "properties": self.properties, "required": self.required,
                            "additionalProperties": False},
            "annotations": {"readOnlyHint": self.scope == "citire", "destructiveHint": self.destructive,
                            "openWorldHint": self.open_world},
        }


TOOLS: dict[str, Tool] = {}


def tool(name, description, properties=None, required=None, scope="citire", destructive=False, open_world=False):
    def register(fn):
        TOOLS[name] = Tool(name, description, properties or {}, required or [], scope, fn, destructive, open_world)
        return fn
    return register


def S(kind="string", description="", **extra):  # noqa: N802 - prescurtare pentru scheme
    return {"type": kind, "description": description, **extra}


_TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "array": list, "object": dict}


def validate_arguments(definition: Tool, arguments) -> dict:
    if arguments is None:
        arguments = {}
    if not isinstance(arguments, dict):
        raise ToolError("Argumentele trebuie să fie un obiect JSON.")
    unknown = set(arguments) - set(definition.properties)
    if unknown:
        raise ToolError(f"Argumente necunoscute: {', '.join(sorted(unknown))}.")
    missing = [key for key in definition.required if arguments.get(key) in (None, "")]
    if missing:
        raise ToolError(f"Lipsesc argumentele: {', '.join(missing)}.")
    clean = {}
    for key, value in arguments.items():
        kind = definition.properties[key].get("type")
        if value is None:
            continue
        if kind == "integer" and isinstance(value, str) and value.strip().lstrip("-").isdigit():
            value = int(value)
        if kind == "number" and isinstance(value, str):
            try:
                value = float(value)
            except ValueError:
                pass
        expected = _TYPES.get(kind)
        if expected and (not isinstance(value, expected) or (kind in ("integer", "number") and isinstance(value, bool))):
            raise ToolError(f"Argumentul {key} trebuie să fie de tip {kind}.")
        enum = definition.properties[key].get("enum")
        if enum and value not in enum:
            raise ToolError(f"Argumentul {key}: una dintre {', '.join(map(str, enum))}.")
        clean[key] = value
    return clean


def list_tools(scope: str) -> list[dict]:
    return [t.schema() for t in TOOLS.values() if scope_allows(scope, t.scope)]


def call_tool(name: str, arguments, ctx: ToolContext):
    definition = TOOLS.get(name)
    if definition is None:
        raise ToolError(f"Unealtă necunoscută: {name}.")
    if not scope_allows(ctx.scope, definition.scope):
        raise ToolError(f"Unealta {name} cere drepturi „{definition.scope}”; serverul e setat pe „{ctx.scope}”.")
    try:
        return definition.handler(validate_arguments(definition, arguments), ctx)
    except catalog.CatalogError as exc:
        db.session.rollback()
        raise ToolError(str(exc)) from None
    except settings_service.SettingsError as exc:
        db.session.rollback()
        raise ToolError(str(exc)) from None


# ── Ajutoare ──────────────────────────────────────────────────────────────────

def _competitor(code: str) -> Competitor:
    competitor = Competitor.query.filter_by(internal_code=(code or "").strip().upper()).first()
    if competitor is None:
        raise ToolError(f"Sursă inexistentă: {code}. Vezi list_sources.")
    return competitor


def _product_dict(p: CompetitorProduct, full=False) -> dict:
    data = {"id": p.id, "source": p.cod_competitor, "sku": p.sku, "title": p.title, "price": p.pret,
            "brand": p.brand, "category": p.categorie, "url": p.url, "image_url": p.image_url,
            "currency": p.moneda, "old_price": p.pret_vechi, "unit": p.unitate, "availability": p.disponibilitate,
            "gtin": p.gtin, "mpn": p.mpn,
            "imported_at": p.imported_at.isoformat() if p.imported_at else None}
    if full:
        data["description"] = p.descriere
        data["specifications"] = p.specificatii_dict()
        data["price_alert"] = p.pret_alerta
    return data


def _internal(ctx, method, path, **kwargs) -> dict:
    result = ctx.client.request(method, path, **kwargs)
    if result["status"] >= 400:
        body = result.get("json") if isinstance(result.get("json"), dict) else {}
        detail = body.get("error") or body.get("message") or (str(body)[:300] if body else None)
        detail = detail or "; ".join((result.get("page") or {}).get("messages") or []) or result.get("text", "")[:300]
        raise ToolError(f"HTTP {result['status']} la {path}: {detail or 'eroare'}")
    # Rutele API întorc JSON; pentru o pagină HTML se întoarce rezumatul ei.
    return result["json"] if isinstance(result.get("json"), dict) else result


def _config_dict(config: ScrapingConfig | None) -> dict | None:
    if config is None:
        return None
    return {
        "sources": config.sources, "url_filter": config.url_filter, "selectors": config.selectors(),
        "delay": config.delay, "randomize_delay": config.randomize_delay, "timeout": config.timeout,
        "max_retries": config.max_retries, "retry_delay": config.retry_delay, "user_agent": config.user_agent,
        "respect_robots": config.respect_robots, "block_resources": config.block_resources,
    }


def _url_counts(code: str) -> dict:
    rows = db.session.query(ScrapingUrl.status, func.count(ScrapingUrl.id)).filter_by(competitor_code=code) \
        .group_by(ScrapingUrl.status)
    return dict(rows)


# ── Citire: aplicația ─────────────────────────────────────────────────────────

@tool("app_overview", "Starea generală: surse, produse pe sursă, URL-uri de scanat, catalog, descoperire, "
      "candidați și ordinea de lucru. Punctul de plecare recomandat.")
def app_overview(args, ctx):
    from app.services.candidate_service import status_counts

    products = dict(db.session.query(CompetitorProduct.cod_competitor, func.count(CompetitorProduct.id))
                    .group_by(CompetitorProduct.cod_competitor))
    overview = {
        "sources": [{"code": c.internal_code, "name": c.display_name, "type": c.source_type, "active": c.is_active,
                     "products": products.get(c.internal_code, 0), "urls": _url_counts(c.internal_code)}
                    for c in Competitor.query.order_by(Competitor.internal_code)],
        "workflow": [
            "1 surse (add_source) → 2 scanare (import_sitemap_urls / discover_category_urls, "
            "auto_discover_selectors, save_scraping_config, test_scrape_url, start_scraping_job) → "
            "5 verificare produse (source_quality, search_products)",
            "6–9 comparare: app_request pe /match-scores/… și /search/…",
            "10 catalog (catalog_rebuild, catalog_overview, catalog_add_brand, apply_source_brands) → "
            "11 audit și pagini-țintă (record_audit, add_target_page) → 12 descoperire (start_discovery, "
            "consolidate_candidates) → 13 revizuire (list_candidates, decide_candidates)",
        ],
        "scope": ctx.scope,
    }
    if catalog.catalog_tables_ready():
        from app.models.catalog import Brand, BrandCategory, OwnCategory

        overview["catalog"] = {"brands": Brand.query.count(), "categories": OwnCategory.query.count(),
                               "pairs_active": BrandCategory.query.filter_by(status="activ").count()}
    try:
        overview["candidates"] = status_counts()
    except Exception:  # tabelele descoperirii pot lipsi înaintea migrării
        db.session.rollback()
    return overview


@tool("list_routes", "Toate rutele aplicației (metodă, cale, endpoint), pentru app_request.",
      {"contains": S(description="Filtru opțional pe cale, de ex. /scraping")})
def list_routes(args, ctx):
    needle = args.get("contains") or ""
    routes = []
    for rule in current_app.url_map.iter_rules():
        if rule.rule.startswith(("/static", "/mcp")) or needle not in rule.rule:
            continue
        routes.append({"path": rule.rule, "methods": sorted(rule.methods - {"HEAD", "OPTIONS"}),
                       "endpoint": rule.endpoint})
    return {"routes": sorted(routes, key=lambda r: r["path"])}


@tool("app_request", "Cerere către orice rută a aplicației, ca utilizatorul mcp-agent (aceleași validări ca în "
      "interfață). GET cere „citire”; alte metode cer „complet”. Răspunsul: JSON-ul rutei sau un rezumat al "
      "paginii (titlu, mesaje, text).",
      {"method": S(description="GET, POST, PUT, PATCH, DELETE", enum=["GET", "POST", "PUT", "PATCH", "DELETE"]),
       "path": S(description="Calea internă, de ex. /scraping/CMP001/status"),
       "json": S("object", "Corp JSON (pentru rutele API)"),
       "form": S("object", "Câmpuri de formular (pentru rutele cu formular)"),
       "query": S("object", "Parametri de interogare")},
      required=["path"])
def app_request(args, ctx):
    method = (args.get("method") or "GET").upper()
    if method != "GET" and not scope_allows(ctx.scope, "complet"):
        raise ToolError("app_request cu metode care modifică cere drepturi „complet”.")
    return ctx.client.request(method, args["path"], json=args.get("json"), form=args.get("form"),
                              query=args.get("query"))


@tool("get_settings", "Setările aplicației (fără secrete): descoperire, catalog, candidați, MCP.")
def get_settings(args, ctx):
    return {"settings": settings_service.public_values()}


# ── Citire: surse și scanare ──────────────────────────────────────────────────

@tool("list_sources", "Sursele (site propriu și site-uri externe): cod, tip, stare, produse, URL-uri pe stare.")
def list_sources(args, ctx):
    return app_overview(args, ctx)["sources"]


@tool("get_source", "Detaliile unei surse: configurarea scanării (selectori, filtre, anti-blocare), URL-uri pe "
      "stare, ultimul audit și indicatorii de calitate.", {"code": S(description="Codul intern, de ex. CMP001")},
      required=["code"])
def get_source(args, ctx):
    competitor = _competitor(args["code"])
    data = {"source": competitor.as_dict(),
            "scraping_config": _config_dict(ScrapingConfig.query.filter_by(
                competitor_code=competitor.internal_code).first()),
            "urls": _url_counts(competitor.internal_code)}
    data["quality"] = source_quality({"code": competitor.internal_code}, ctx)
    return data


@tool("source_quality", "Calitatea produselor scanate ale unei surse: procent cu preț, brand, categorie, URL-uri de "
      "categorie, diagnosticul brandului (nume de site, valoare fixă) și exemple de corecții.",
      {"code": S(description="Codul sursei")}, required=["code"])
def source_quality(args, ctx):
    from app.services.source_audit_service import source_indicators

    competitor = _competitor(args["code"])
    indicators = source_indicators(competitor)
    data = {k: getattr(indicators, k) for k in ("total", "with_price", "with_brand", "with_category",
                                                 "category_like_urls", "brand_fixed_value", "brand_site_name_hits",
                                                 "brand_changes")}
    data.update(brand_ok=indicators.brand_ok, product_pages_ok=indicators.product_pages_ok)
    if catalog.catalog_tables_ready():
        plan = catalog.plan_source_brands(competitor.internal_code)
        data["brand_dominant"] = plan.dominant
        data["brand_dominant_share"] = round(plan.dominant_share, 3)
        data["brand_examples"] = [{"product_id": pid, "from": old, "to": new} for pid, old, new in plan.changes[:10]]
    return data


@tool("list_scraping_urls", "URL-urile de scanat ale unei surse, filtrate pe stare.",
      {"code": S(), "status": S(description="pending, scraped, error", enum=["pending", "scraped", "error"]),
       "limit": S("integer", "implicit 50, maxim 500"), "offset": S("integer")}, required=["code"])
def list_scraping_urls(args, ctx):
    competitor = _competitor(args["code"])
    query = ScrapingUrl.query.filter_by(competitor_code=competitor.internal_code)
    if args.get("status"):
        query = query.filter_by(status=args["status"])
    limit = max(1, min(args.get("limit", 50), 500))
    rows = query.order_by(ScrapingUrl.id).offset(max(0, args.get("offset", 0))).limit(limit).all()
    return {"total": query.count(), "urls": [
        {"id": u.id, "url": u.url, "status": u.status, "error": u.error_msg, "product_id": u.product_id}
        for u in rows]}


@tool("scraping_job_status", "Starea jobului de scanare al unei surse și ultimele mesaje din jurnal.",
      {"code": S(), "log_limit": S("integer", "implicit 30")}, required=["code"])
def scraping_job_status(args, ctx):
    competitor = _competitor(args["code"])
    status = _internal(ctx, "GET", f"/scraping/{competitor.internal_code}/status",
                       query={"offset": 10 ** 9})
    status.pop("progress", None)
    status.pop("offset", None)
    logs = ScrapingLog.query.filter_by(competitor_code=competitor.internal_code) \
        .order_by(ScrapingLog.id.desc()).limit(max(1, min(args.get("log_limit", 30), 200))).all()
    status["log"] = [{"at": l.created_at.isoformat(timespec="seconds"), "status": l.status, "message": l.message}
                     for l in logs]
    return status


# ── Citire: produse ───────────────────────────────────────────────────────────

@tool("search_products", "Caută produse (toate sursele sau una) după text în titlu/SKU, brand, categorie.",
      {"query": S(description="Text în titlu sau SKU"), "code": S(description="Codul sursei"),
       "brand": S(), "category": S(description="Text în calea categoriei"),
       "missing": S(description="Doar produsele fără: price, brand, category", enum=["price", "brand", "category"]),
       "limit": S("integer", "implicit 50, maxim 500"), "offset": S("integer")})
def search_products(args, ctx):
    query = CompetitorProduct.query
    if args.get("code"):
        query = query.filter_by(cod_competitor=_competitor(args["code"]).internal_code)
    if args.get("query"):
        like = f"%{args['query']}%"
        query = query.filter(or_(CompetitorProduct.title.ilike(like), CompetitorProduct.sku.ilike(like)))
    if args.get("brand"):
        query = query.filter(CompetitorProduct.brand.ilike(f"%{args['brand']}%"))
    if args.get("category"):
        query = query.filter(CompetitorProduct.categorie.ilike(f"%{args['category']}%"))
    missing = {"price": CompetitorProduct.pret, "brand": CompetitorProduct.brand,
               "category": CompetitorProduct.categorie}.get(args.get("missing"))
    if missing is not None:
        query = query.filter(or_(missing.is_(None), missing == "") if args["missing"] != "price" else missing.is_(None))
    limit = max(1, min(args.get("limit", 50), 500))
    rows = query.order_by(CompetitorProduct.id).offset(max(0, args.get("offset", 0))).limit(limit).all()
    return {"total": query.count(), "products": [_product_dict(p) for p in rows]}


@tool("get_product", "Un produs: toate câmpurile și istoricul de preț.", {"product_id": S("integer")},
      required=["product_id"])
def get_product(args, ctx):
    product = db.session.get(CompetitorProduct, args["product_id"])
    if product is None:
        raise ToolError("Produs inexistent.")
    data = _product_dict(product, full=True)
    data["price_history"] = [{"price": h.pret, "at": h.recorded_at.isoformat(timespec="seconds"), "source": h.sursa}
                             for h in PriceHistory.query.filter_by(product_id=product.id)
                             .order_by(PriceHistory.recorded_at.desc()).limit(50)]
    return data


@tool("brand_statistics", "Distribuția brandurilor și a categoriilor pe o sursă (primele valori).",
      {"code": S(), "limit": S("integer", "implicit 30")}, required=["code"])
def brand_statistics(args, ctx):
    code = _competitor(args["code"]).internal_code
    limit = max(1, min(args.get("limit", 30), 200))
    rows = db.session.query(CompetitorProduct.brand, CompetitorProduct.categorie).filter_by(cod_competitor=code).all()
    return {"brands": Counter(b or "—" for b, _ in rows).most_common(limit),
            "categories": Counter(c or "—" for _, c in rows).most_common(limit), "total": len(rows)}


# ── Operare: surse și scanare ─────────────────────────────────────────────────

@tool("add_source", "Adaugă un site (sau îl găsește dacă există). Întoarce codul intern.",
      {"url": S(description="https://site.ro"), "source_type": S(enum=["competitor", "own"],
                                                                 description="competitor = site extern; own = al nostru")},
      required=["url"], scope="operare")
def add_source(args, ctx):
    from app.services.competitor_service import create_or_get_competitor

    try:
        competitor, created = create_or_get_competitor(args["url"], source_type=args.get("source_type", "competitor"))
    except ValueError as exc:
        raise ToolError(str(exc)) from None
    return {"created": created, "source": competitor.as_dict()}


@tool("update_source", "Modifică o sursă: nume, tip, activă.",
      {"code": S(), "display_name": S(), "source_type": S(enum=["competitor", "own"]), "is_active": S("boolean")},
      required=["code"], scope="operare")
def update_source(args, ctx):
    competitor = _competitor(args["code"])
    if args.get("display_name"):
        competitor.display_name = args["display_name"].strip()[:255]
    if args.get("source_type"):
        competitor.source_type = args["source_type"]
    if "is_active" in args:
        competitor.is_active = bool(args["is_active"])
    db.session.commit()
    return competitor.as_dict()


@tool("save_scraping_config", "Salvează configurarea scanării unei surse. Doar câmpurile trimise se schimbă. "
      "Selectorii: CSS sau „jsonld:camp”; categoria goală = automat din breadcrumb.",
      {"code": S(), "selectors": S("object", "Chei: sku, title, pret, brand, descriere, categorie, imagine, unitate, stoc, pret_vechi, specificatii "
        "(ultimele cinci opționale; gol = date structurate)"),
       "url_filter": S(description="Regex pe URL-urile de produs"), "delay": S("number"),
       "randomize_delay": S("boolean"), "timeout": S("integer"), "max_retries": S("integer"),
       "retry_delay": S("number"), "user_agent": S(), "respect_robots": S("boolean"),
       "block_resources": S("boolean")},
      required=["code"], scope="operare")
def save_scraping_config(args, ctx):
    code = _competitor(args["code"]).internal_code
    config = ScrapingConfig.query.filter_by(competitor_code=code).first()
    if config is None:
        config = ScrapingConfig(competitor_code=code)
        db.session.add(config)
    for key, value in (args.get("selectors") or {}).items():
        if key not in SELECTOR_FIELDS:
            raise ToolError(f"Selector necunoscut: {key}. Permise: {', '.join(SELECTOR_FIELDS)}.")
        setattr(config, f"sel_{key}", (str(value).strip() or None) if value is not None else None)
    for key in ("url_filter", "user_agent"):
        if key in args:
            setattr(config, key, str(args[key]).strip() or None)
    for key in ("delay", "timeout", "max_retries", "retry_delay", "randomize_delay", "respect_robots",
                "block_resources"):
        if key in args:
            setattr(config, key, args[key])
    db.session.commit()
    return _config_dict(config)


@tool("add_scraping_urls", "Adaugă URL-uri de produs de scanat (deduplicat).",
      {"code": S(), "urls": S("array", "Listă de URL-uri", items={"type": "string"})},
      required=["code", "urls"], scope="operare")
def add_scraping_urls(args, ctx):
    code = _competitor(args["code"]).internal_code
    existing = {u for (u,) in db.session.query(ScrapingUrl.url).filter_by(competitor_code=code)}
    added = 0
    for url in args["urls"]:
        url = str(url).strip()
        if url.startswith(("http://", "https://")) and url not in existing:
            db.session.add(ScrapingUrl(competitor_code=code, url=url, status="pending"))
            existing.add(url)
            added += 1
    db.session.commit()
    return {"added": added, "urls": _url_counts(code)}


@tool("import_sitemap_urls", "Citește sitemap-ul unui site și adaugă URL-urile (opțional filtrate) de scanat.",
      {"code": S(), "sitemap_url": S(), "url_filter": S(description="Regex"), "replace": S("boolean")},
      required=["code", "sitemap_url"], scope="operare", open_world=True)
def import_sitemap_urls(args, ctx):
    code = _competitor(args["code"]).internal_code
    return _internal(ctx, "POST", f"/scraping/{code}/analyze-sitemap", json={
        "sitemap_url": args["sitemap_url"], "url_filter": args.get("url_filter"), "replace": args.get("replace", False),
    })


@tool("discover_category_urls", "Parcurge o categorie a site-ului și adaugă URL-urile de produs găsite (poate dura).",
      {"code": S(), "category_url": S(), "url_filter": S(), "max_pages": S("integer", "10–1000, implicit 120"),
       "max_links": S("integer", "200–50000, implicit 5000"), "replace": S("boolean")},
      required=["code", "category_url"], scope="operare", open_world=True)
def discover_category_urls(args, ctx):
    code = _competitor(args["code"]).internal_code
    return _internal(ctx, "POST", f"/scraping/{code}/discover-category", json={k: v for k, v in args.items() if k != "code"})


@tool("diagnose_product_url", "Verifică o pagină: e pagină de produs? ce metadate are (og:type, product:*, JSON-LD)?",
      {"code": S(), "url": S()}, required=["code", "url"], open_world=True)
def diagnose_product_url(args, ctx):
    code = _competitor(args["code"]).internal_code
    return _internal(ctx, "POST", f"/scraping/{code}/diagnose-product-url", json={"url": args["url"]})


@tool("auto_discover_selectors", "Propune automat selectorii pentru o pagină de produs (metadate, JSON-LD, CSS).",
      {"code": S(), "url": S()}, required=["code", "url"], open_world=True)
def auto_discover_selectors(args, ctx):
    code = _competitor(args["code"]).internal_code
    return _internal(ctx, "POST", f"/scraping/{code}/discover", json={"url": args["url"]})


@tool("test_scrape_url", "Scanează de probă o pagină cu selectorii salvați sau cu cei trimiși; nu salvează nimic. "
      "Arată și sursa brandului și a categoriei.",
      {"code": S(), "url": S(), "selectors": S("object", "Suprascrie selectorii salvați")},
      required=["code", "url"], open_world=True)
def test_scrape_url(args, ctx):
    code = _competitor(args["code"]).internal_code
    config = ScrapingConfig.query.filter_by(competitor_code=code).first()
    selectors = dict(config.selectors()) if config else {}
    selectors.update(args.get("selectors") or {})
    body = {"url": args["url"], **{f"sel_{k}": selectors.get(k) for k in SELECTOR_FIELDS}}
    return _internal(ctx, "POST", f"/scraping/{code}/test", json=body)


@tool("start_scraping_job", "Pornește scanarea URL-urilor în așteptare ale unei sursei (în fundal). Urmărește cu "
      "scraping_job_status. Cu mode=images scanează doar imaginea produselor deja scanate care nu au una "
      "(nu schimbă prețul, titlul sau starea URL-urilor). Cu mode=fields completează doar câmpurile goale "
      "(imagine, descriere, categorie, unitate, stoc, GTIN, specificații) ale produselor deja scanate.",
      {"code": S(), "include_errors": S("boolean"), "random_order": S("boolean"),
       "mode": S(description="full (implicit), images sau fields", enum=["full", "images", "fields"])},
      required=["code"], scope="operare", open_world=True)
def start_scraping_job(args, ctx):
    code = _competitor(args["code"]).internal_code
    body = {"include_errors": args.get("include_errors", False), "random_order": args.get("random_order", False)}
    if args.get("mode") in ("images", "fields"):
        body["mode"] = args["mode"]
    return _internal(ctx, "POST", f"/scraping/{code}/start", json=body)


@tool("stop_scraping_job", "Oprește scanarea în curs a unei surse.", {"code": S()}, required=["code"],
      scope="operare")
def stop_scraping_job(args, ctx):
    return _internal(ctx, "POST", f"/scraping/{_competitor(args['code']).internal_code}/stop", json={})


@tool("reset_scraping_urls", "Repune URL-urile în așteptare: errors, scraped, all sau suspicious (fără preț/titlu "
      "generic).", {"code": S(), "which": S(enum=["errors", "scraped", "all", "suspicious"])},
      required=["code", "which"], scope="operare")
def reset_scraping_urls(args, ctx):
    code = _competitor(args["code"]).internal_code
    return _internal(ctx, "POST", f"/scraping/{code}/urls/reset", json={"which": args["which"]})


@tool("update_product", "Corectează câmpurile unui produs.",
      {"product_id": S("integer"), "title": S(), "sku": S(), "brand": S(), "category": S(), "price": S("number"),
       "description": S()}, required=["product_id"], scope="operare")
def update_product(args, ctx):
    product = db.session.get(CompetitorProduct, args["product_id"])
    if product is None:
        raise ToolError("Produs inexistent.")
    for key, column in (("title", "title"), ("sku", "sku"), ("brand", "brand"), ("category", "categorie"),
                        ("description", "descriere")):
        if key in args:
            setattr(product, column, str(args[key]).strip() or (None if column != "title" else product.title))
    if "price" in args:
        if product.pret != args["price"]:
            db.session.add(PriceHistory(product_id=product.id, pret=args["price"], sursa="manual"))
        product.pret = args["price"]
    db.session.commit()
    return _product_dict(product, full=True)


@tool("update_settings", "Schimbă setări ale aplicației (nu și pe cele ale MCP-ului).",
      {"values": S("object", "Cheie → valoare, de ex. {\"discovery.usage_min\": 3}")}, required=["values"],
      scope="operare")
def update_settings(args, ctx):
    changed = settings_service.set_many(args["values"], user=ctx.actor, via_mcp=True)
    return {"changed": changed}


# ── Profiluri de site și optimizarea selectorilor ────────────────────────────

def _profiles():
    from app.services import site_profile_service

    return site_profile_service


def _profile_call(fn, *args, **kwargs):
    service = _profiles()
    try:
        return fn(*args, **kwargs)
    except service.ProfileError as exc:
        db.session.rollback()
        raise ToolError(str(exc)) from None


_SELECTOR_SET = S("array", "Seturi proprii de încercat: [{name, selectors: {title, pret, sku, brand, categorie, "
                  "descriere}}]", items={"type": "object"})


@tool("detect_site_platform", "Recunoaște platforma site-ului (WooCommerce, PrestaShop, Magento, Shopify, OpenCart, "
      "Gomag, MerchantPro), datele structurate și sitemap-urile; salvează rezultatul pe sursă.",
      {"code": S(), "check_sitemaps": S("boolean", "implicit true")}, required=["code"], scope="operare",
      open_world=True)
def detect_site_platform(args, ctx):
    service = _profiles()
    if not service.profile_tables_ready():
        raise ToolError("Tabelele bibliotecii de profiluri lipsesc: aplică migrările.")
    row = _profile_call(service.detect_source, args["code"], check_sitemaps=args.get("check_sitemaps", True))
    return {"platform": row.platform, "label": service.PLATFORMS[row.platform]["label"] if row.platform else None,
            "confidence": round(row.confidence, 2), "evidence": row.evidence_list,
            "structured": row.structured_flags, "sitemaps": row.sitemap_list}


@tool("list_site_profiles", "Biblioteca de profiluri: platformele cunoscute (selectori, filtru URL, sitemap-uri "
      "tipice), profilurile salvate și platforma recunoscută pe fiecare sursă.")
def list_site_profiles(args, ctx):
    data = _profiles().library_overview()
    return {
        "platforms": [{k: v for k, v in p.items()} for p in data["platforms"]],
        "saved": [{"key": f"salvat:{p.id}", "name": p.name, "platform": p.platform, "selectors": p.selector_map,
                   "url_filter": p.url_filter, "quality": p.quality_map, "source": p.source_code, "notes": p.notes}
                  for p in data["saved"]],
        "sources": [{"code": r["competitor"].internal_code,
                     "platform": r["detection"].platform if r["detection"] else None,
                     "confidence": round(r["detection"].confidence, 2) if r["detection"] else None}
                    for r in data["sources"]],
        "profile_keys": "platforma:<cheie> sau salvat:<id>",
    }


@tool("evaluate_selectors", "Descarcă un eșantion de pagini de produs ale sursei (o dată) și compară pe ele seturi "
      "de selectori: configurarea actuală, JSON-LD, profilul platformei, profilurile salvate, opțional propunerea "
      "automată și seturile tale. Întoarce scorul pe câmp (pagini cu valoare validă; valoare identică pe toate "
      "paginile = penalizată), exemple și recomandarea. Nu salvează nimic.",
      {"code": S(), "sample_size": S("integer", "1–20, implicit 5"), "urls": S("array", items={"type": "string"}),
       "include_auto": S("boolean"), "extra_sets": _SELECTOR_SET}, required=["code"], open_world=True)
def evaluate_selectors(args, ctx):
    service = _profiles()
    return _profile_call(service.evaluate_source, args["code"], sample_size=args.get("sample_size", 5),
                         urls=args.get("urls"), include_auto=args.get("include_auto", False),
                         extra_sets=args.get("extra_sets"))


@tool("optimize_selectors", "Evaluează (ca evaluate_selectors) și aplică pe sursă selectorul recomandat doar pe "
      "câmpurile unde e mai bun decât cel actual.",
      {"code": S(), "sample_size": S("integer"), "include_auto": S("boolean"), "extra_sets": _SELECTOR_SET},
      required=["code"], scope="operare", open_world=True)
def optimize_selectors(args, ctx):
    service = _profiles()
    evaluation = _profile_call(service.evaluate_source, args["code"], sample_size=args.get("sample_size", 5),
                               include_auto=args.get("include_auto", True), extra_sets=args.get("extra_sets"))
    applied = _profile_call(service.apply_recommended, args["code"], evaluation)
    return {"applied": applied, "recommended": evaluation["recommended"], "combined_score": evaluation["combined"],
            "current_score": evaluation["overall"].get(service.SET_CURRENT), "pages": evaluation["pages"],
            "errors": evaluation["errors"]}


@tool("apply_site_profile", "Aplică pe sursă selectorii unui profil (platforma:<cheie> sau salvat:<id>), opțional "
      "și filtrul de URL. Verifică apoi cu evaluate_selectors.",
      {"code": S(), "profile": S(description="ex. platforma:woocommerce, salvat:3"), "with_url_filter": S("boolean")},
      required=["code", "profile"], scope="operare")
def apply_site_profile(args, ctx):
    service = _profiles()
    return _profile_call(service.apply_profile, args["code"], args["profile"],
                         with_url_filter=args.get("with_url_filter", True))


@tool("save_site_profile", "Salvează configurarea actuală a sursei ca profil în bibliotecă, pentru alte site-uri cu "
      "aceeași platformă.",
      {"code": S(), "name": S(), "notes": S(), "quality": S("object", "Scorurile pe câmp din evaluare (opțional)"),
       "overwrite": S("boolean")}, required=["code", "name"], scope="operare")
def save_site_profile(args, ctx):
    service = _profiles()
    profile = _profile_call(service.save_profile, args["code"], args["name"], args.get("notes", ""),
                            quality=args.get("quality"), user=ctx.actor, overwrite=args.get("overwrite", False))
    return {"key": f"salvat:{profile.id}", "name": profile.name, "platform": profile.platform,
            "selectors": profile.selector_map}


@tool("delete_site_profile", "Șterge un profil salvat.", {"profile_id": S("integer")}, required=["profile_id"],
      scope="complet", destructive=True)
def delete_site_profile(args, ctx):
    return {"deleted": _profile_call(_profiles().delete_profile, args["profile_id"])}


# ── Comparare: asocieri și scoruri ────────────────────────────────────────────

@tool("association_candidates", "Pașii 6–8: produsele altor surse care pot fi același produs cu cel dat, cu scorul "
      "și motivele potrivirii.",
      {"product_id": S("integer"), "competitors": S("array", "Coduri de surse țintă (opțional)",
                                                    items={"type": "string"})}, required=["product_id"])
def association_candidates(args, ctx):
    data = _internal(ctx, "GET", f"/ai/associate/{args['product_id']}/candidates",
                     query={"competitors": args.get("competitors") or []})
    data.pop("prompt", None)
    return data


@tool("get_associations", "Produsele asociate (același produs pe alte surse) și scorurile calculate în așteptare.",
      {"product_id": S("integer")}, required=["product_id"])
def get_associations(args, ctx):
    from app.models.product_association import ProductAssociation
    from app.models.product_match_score import ProductMatchScore

    product = db.session.get(CompetitorProduct, args["product_id"])
    if product is None:
        raise ToolError("Produs inexistent.")
    ids = ProductAssociation.get_associated_ids(product.id)
    associated = CompetitorProduct.query.filter(CompetitorProduct.id.in_(ids)).all() if ids else []
    scores = ProductMatchScore.query.filter_by(product_id=product.id).order_by(ProductMatchScore.score.desc()) \
        .limit(50).all()
    return {"product": _product_dict(product), "taken_price": product.pret_preluat,
            "associated": [_product_dict(p) for p in associated],
            "match_scores": [{"score_id": s.id, "matched_product_id": s.matched_product_id,
                              "score": round(s.score, 3), "status": s.status, "breakdown": s.get_breakdown()}
                             for s in scores]}


@tool("run_match_scores", "Calculează scorurile de potrivire (regulile active) pentru produsele date și le salvează "
      "în așteptare.",
      {"product_ids": S("array", items={"type": "integer"}), "target_competitors": S("array", items={"type": "string"}),
       "min_score": S("number", "implicit 0.40")}, required=["product_ids"], scope="operare")
def run_match_scores(args, ctx):
    return _internal(ctx, "POST", "/match-scores/run", json=args)


@tool("decide_match_scores", "Confirmă (creează asocierea) sau respinge scoruri de potrivire.",
      {"score_ids": S("array", items={"type": "integer"}), "decision": S(enum=["confirm", "reject"])},
      required=["score_ids", "decision"], scope="operare")
def decide_match_scores(args, ctx):
    return _internal(ctx, "POST", f"/match-scores/{args['decision']}", json={"ids": args["score_ids"]})


@tool("confirm_association", "Asociază un produs cu unul sau mai multe produse de pe alte surse.",
      {"product_id": S("integer"), "matched_ids": S("array", items={"type": "integer"})},
      required=["product_id", "matched_ids"], scope="operare")
def confirm_association(args, ctx):
    return _internal(ctx, "POST", f"/ai/associate/{args['product_id']}/confirm",
                     json={"matched_ids": args["matched_ids"]})


@tool("take_associated_price", "Preia prețul unui produs asociat ca „preț preluat”.",
      {"product_id": S("integer"), "associated_id": S("integer")}, required=["product_id", "associated_id"],
      scope="operare")
def take_associated_price(args, ctx):
    return _internal(ctx, "POST", f"/ai/associate/{args['product_id']}/pret/{args['associated_id']}", json={})


@tool("run_ai_association", "Rulează asocierea AI configurată în aplicație pe un produs (cost la furnizorul AI). "
      "Nu salvează: confirmă apoi cu confirm_association.",
      {"product_id": S("integer"), "target_competitors": S("array", items={"type": "string"}),
       "prompt_id": S("integer")}, required=["product_id"], scope="operare", open_world=True)
def run_ai_association(args, ctx):
    body = {k: v for k, v in args.items() if k != "product_id"}
    return _internal(ctx, "POST", f"/ai/associate/{args['product_id']}/run", json=body)


# ── Catalog: branduri și categorii ────────────────────────────────────────────

def _require_catalog():
    if not catalog.catalog_tables_ready():
        raise ToolError("Tabelele catalogului lipsesc: aplică migrările.")


@tool("catalog_overview", "Pasul 10: dicționarul de branduri, alias-urile propuse, brandurile găsite în titlurile "
      "proprii, matricea brand–categorie, brandurile externe nerezolvate și verificarea brandului pe surse.")
def catalog_overview(args, ctx):
    _require_catalog()
    d = catalog.catalog_overview()
    return {
        "own_sources": [s.internal_code for s in d["own_sources"]], "own_total": d["own_total"],
        "own_with_brand": d["own_with_brand"], "own_with_category": d["own_with_category"],
        "brands": [{"id": r["brand"].id, "name": r["brand"].name, "aliases": r["aliases"],
                    "own_products": r["own_products"], "own_in_titles": r["own_in_titles"],
                    "external_products": r["external_products"], "categories": r["pairs"]} for r in d["brands"]],
        "alias_proposals": [{"alias_id": r["alias"].id, "variant": r["alias"].alias, "brand": r["alias"].brand.name,
                             "score": r["alias"].score, "own": r["own"], "external": r["external"]}
                            for r in d["proposals"]],
        "title_proposals": d["title_proposals"],
        "matrix": [{"pair_id": p.id, "brand": p.brand.name, "brand_id": p.brand_id, "category": p.category.path,
                    "category_id": p.category_id, "n_own": p.n_own, "status": p.status, "origin": p.origin}
                   for p in d["pairs"]],
        "unresolved_external_brands": d["unresolved"][:50], "unresolved_total": d["unresolved_total"],
        "source_checks": [{"code": c["competitor"].internal_code, "total": c["plan"].total,
                           "dominant": c["plan"].dominant, "fixed_value": c["plan"].fixed_value,
                           "site_name_hits": c["plan"].site_name_hits, "changes": len(c["plan"].changes)}
                          for c in d["source_checks"]],
        "categories": [{"id": c.id, "path": c.path} for c in d["categories"]],
    }


@tool("catalog_rebuild", "Recalculează dicționarul, categoriile proprii și matricea din sursele proprii.",
      scope="operare")
def catalog_rebuild(args, ctx):
    _require_catalog()
    return catalog.rebuild_catalog().as_dict()


@tool("catalog_add_brand", "Adaugă un brand pe care îl vindem în dicționar.", {"name": S()}, required=["name"],
      scope="operare")
def catalog_add_brand(args, ctx):
    _require_catalog()
    brand = catalog.add_brand(args["name"])
    return {"id": brand.id, "name": brand.name}


@tool("catalog_set_alias", "Confirmă sau respinge un alias propus.",
      {"alias_id": S("integer"), "status": S(enum=["confirmat", "respins", "propus"])},
      required=["alias_id", "status"], scope="operare")
def catalog_set_alias(args, ctx):
    _require_catalog()
    alias = catalog.set_alias_status(args["alias_id"], args["status"])
    return {"alias": alias.alias, "brand": alias.brand.name, "status": alias.status}


@tool("catalog_link_alias", "Leagă o variantă de scriere (de pe alt site) de un brand din dicționar.",
      {"variant": S(), "brand_id": S("integer")}, required=["variant", "brand_id"], scope="operare")
def catalog_link_alias(args, ctx):
    _require_catalog()
    alias = catalog.link_alias(args["variant"], args["brand_id"])
    return {"alias": alias.alias, "brand": alias.brand.name}


@tool("catalog_merge_brands", "Unește brandul sursă în brandul țintă (alias-uri, perechi, apariții).",
      {"source_id": S("integer"), "target_id": S("integer")}, required=["source_id", "target_id"], scope="operare")
def catalog_merge_brands(args, ctx):
    _require_catalog()
    return {"target": catalog.merge_brands(args["source_id"], args["target_id"]).name}


@tool("catalog_set_pair", "Activează sau exclude o pereche brand–categorie din matrice.",
      {"pair_id": S("integer"), "status": S(enum=["activ", "exclus"])}, required=["pair_id", "status"],
      scope="operare")
def catalog_set_pair(args, ctx):
    _require_catalog()
    pair = catalog.set_pair_status(args["pair_id"], args["status"])
    return {"pair_id": pair.id, "status": pair.status}


@tool("catalog_add_pair", "Adaugă o pereche manuală brand–categorie (extindere intenționată).",
      {"brand_id": S("integer"), "category_id": S("integer")}, required=["brand_id", "category_id"], scope="operare")
def catalog_add_pair(args, ctx):
    _require_catalog()
    pair = catalog.add_manual_pair(args["brand_id"], args["category_id"])
    return {"pair_id": pair.id, "status": pair.status, "origin": pair.origin}


@tool("apply_source_brands", "Aplică corecția de brand pe o sursă (numele site-ului, valoare fixă pe site → brandul "
      "din titlu). Vezi întâi source_quality.", {"code": S()}, required=["code"], scope="operare")
def apply_source_brands(args, ctx):
    _require_catalog()
    plan = catalog.apply_source_brands(_competitor(args["code"]).internal_code)
    return {"changed": len(plan.changes), "cleared": plan.cleared, "fixed_value": plan.fixed_value,
            "site_name_hits": plan.site_name_hits}


# ── Audit, pagini-țintă, descoperire, candidați ───────────────────────────────

def _require_discovery():
    from app.services.source_audit_service import discovery_tables_ready

    if not discovery_tables_ready():
        raise ToolError("Tabelele descoperirii lipsesc: aplică migrările.")


@tool("sources_audit_overview", "Pasul 11: indicatorii și auditul în vigoare pe fiecare site extern și acoperirea "
      "categoriilor cu pagini-țintă.")
def sources_audit_overview(args, ctx):
    from app.services.source_audit_service import sources_overview

    _require_discovery()
    d = sources_overview()
    return {
        "usage_min": d["usage_min"],
        "sources": [{"code": r["competitor"].internal_code, "competitor_id": r["competitor"].id,
                     "products": r["indicators"].total, "brand_ok": r["indicators"].brand_ok,
                     "product_pages_ok": r["indicators"].product_pages_ok,
                     "audit": ({"status": r["audit"].status, "at": r["audit"].created_at.isoformat(timespec="seconds"),
                                "delay_seconds": r["audit"].delay_seconds,
                                "max_requests_per_run": r["audit"].max_requests_per_run, "notes": r["audit"].notes}
                               if r["audit"] else None)} for r in d["sources"]],
        "coverage": [{"category_id": row["category"].id, "category": row["category"].path, "ready": row["ready"],
                      "approved_sites": len(row["approved_sites"]),
                      "pages": [{"id": p.id, "site": p.competitor.internal_code, "url": p.url, "kind": p.kind,
                                 "active": p.is_active} for p in row["pages"]]} for row in d["coverage"]],
    }


@tool("record_audit", "Înregistrează auditul unui site extern. „aprobat” cere brand corect, pagini de produs, "
      "robots.txt respectat.",
      {"code": S(), "status": S(enum=["aprobat", "de corectat"]), "brand_ok": S("boolean"),
       "product_pages_ok": S("boolean"), "robots_respected": S("boolean"), "structured_data": S(),
       "delay_seconds": S("number"), "max_requests_per_run": S("integer"), "notes": S()},
      required=["code", "status", "brand_ok", "product_pages_ok"], scope="operare")
def record_audit(args, ctx):
    from app.services.source_audit_service import record_audit as record

    _require_discovery()
    audit = record(_competitor(args["code"]).id, args["status"], args["brand_ok"], args["product_pages_ok"],
                   structured_data=args.get("structured_data", ""),
                   robots_respected=args.get("robots_respected", True),
                   delay_seconds=str(args.get("delay_seconds", "")), notes=args.get("notes", ""),
                   max_requests_per_run=str(args.get("max_requests_per_run", "")), audited_by=ctx.actor)
    return {"audit_id": audit.id, "status": audit.status}


@tool("add_target_page", "Leagă un URL de categorie (sau de brand) al unui site de o categorie proprie.",
      {"category_id": S("integer"), "code": S(), "url": S(), "kind": S(enum=["categorie", "brand"]), "notes": S()},
      required=["category_id", "code", "url"], scope="operare")
def add_target_page(args, ctx):
    from app.services.source_audit_service import add_target_page as add

    _require_discovery()
    page = add(args["category_id"], _competitor(args["code"]).id, args["url"], args.get("kind", "categorie"),
               args.get("notes", ""))
    return {"page_id": page.id, "url": page.url}


@tool("set_target_page_active", "Activează sau dezactivează o pagină-țintă.",
      {"page_id": S("integer"), "active": S("boolean")}, required=["page_id", "active"], scope="operare")
def set_target_page_active(args, ctx):
    from app.services.source_audit_service import set_target_active

    _require_discovery()
    page = set_target_active(args["page_id"], args["active"])
    return {"page_id": page.id, "active": page.is_active}


@tool("delete_target_page", "Șterge o pagină-țintă.", {"page_id": S("integer")}, required=["page_id"],
      scope="complet", destructive=True)
def delete_target_page(args, ctx):
    from app.services.source_audit_service import delete_target_page as delete

    _require_discovery()
    delete(args["page_id"])
    return {"deleted": args["page_id"]}


@tool("discovery_overview", "Pasul 12: rulările de descoperire, aparițiile pe categorie și brand, candidații pe "
      "stare.")
def discovery_overview(args, ctx):
    from app.services.discovery_service import discovery_overview as overview

    _require_discovery()
    d = overview()
    return {
        "running": d["running"].id if d["running"] else None,
        "ready_categories": [{"id": c.id, "path": c.path} for c in d["ready_categories"]],
        "runs": [{"id": r.id, "status": r.status, "category": r.category.path if r.category else None,
                  "started_at": r.started_at.isoformat(timespec="seconds"), "pages": f"{r.pages_done}/{r.pages_total}",
                  "urls_found": r.urls_found, "products_scraped": r.products_scraped, "kept": r.sightings_kept,
                  "skipped_brand": r.skipped_brand, "skipped_matrix": r.skipped_matrix,
                  "skipped_robots": r.skipped_robots, "errors": r.errors, "error_summary": r.error_summary}
                 for r in d["runs"]],
        "sightings": [{"category": r["category"].path if r["category"] else None,
                       "brand": r["brand"].name if r["brand"] else None, "sightings": r["sightings"],
                       "sites": r["sites"], "models": r["models"]} for r in d["summary"]],
        "candidates": d["candidate_counts"],
    }


@tool("start_discovery", "Pornește descoperirea pe paginile-țintă ale site-urilor aprobate (în fundal).",
      {"category_id": S("integer", "Opțional; fără = toate categoriile gata")}, scope="operare", open_world=True)
def start_discovery(args, ctx):
    from app.services import discovery_service

    _require_discovery()
    run = discovery_service.start_run(args.get("category_id"), started_by=ctx.actor)
    if not run.pages_total:
        run.status, run.finished_at = "done", run.started_at
        db.session.commit()
        raise ToolError("Nicio pagină-țintă activă pe un site aprobat pentru alegerea făcută.")
    discovery_service.run_in_background(current_app._get_current_object(), run.id)
    return {"run_id": run.id, "pages_total": run.pages_total}


@tool("stop_discovery", "Cere oprirea unei rulări de descoperire.", {"run_id": S("integer")}, required=["run_id"],
      scope="operare")
def stop_discovery(args, ctx):
    from app.services import discovery_service

    discovery_service.request_stop(args["run_id"])
    return {"stop_requested": args["run_id"]}


@tool("consolidate_candidates", "Grupează aparițiile în candidați și aplică filtrele (existent, uzanță ≥ N).",
      scope="operare")
def consolidate_candidates(args, ctx):
    from app.services.candidate_service import consolidate

    _require_discovery()
    return consolidate().as_dict()


@tool("list_candidates", "Candidații, ordonați după uzanță: stare, categorie, brand, prețuri, site-uri, produsul "
      "propriu asemănător.",
      {"status": S(description="de revizuit (implicit), propus, posibil existent, sub prag, existent, conflict, "
                               "aprobat, amanat, respins, exportat, toate"),
       "category_id": S("integer"), "brand_id": S("integer"), "limit": S("integer", "implicit 100")})
def list_candidates(args, ctx):
    from app.services.candidate_service import candidate_sightings, review_list

    _require_discovery()
    rows = review_list(args.get("status") or "de revizuit", args.get("category_id"), args.get("brand_id"),
                       limit=max(1, min(args.get("limit", 100), 500)))
    sightings = candidate_sightings([c.id for c in rows])
    return {"candidates": [{
        "id": c.id, "title": c.title, "status": c.status, "brand": c.brand.name, "category": c.category.path,
        "key": f"{c.key_type}:{c.key_value}", "usage": c.usage, "sites_in_category": c.sites_in_category,
        "price_min": c.price_min, "price_median": c.price_median, "price_max": c.price_max,
        "own_product": ({"id": c.own_product.id, "title": c.own_product.title} if c.own_product else None),
        "own_match_score": c.own_match_score, "own_match_reason": c.own_match_reason,
        "sightings": [{"site": s.competitor.internal_code, "url": s.product.url, "price": s.product.pret}
                      for s in sightings.get(c.id, [])],
    } for c in rows]}


@tool("decide_candidates", "Aprobă, respinge sau amână candidați (în lot). Se aprobă doar cei propuși sau posibil "
      "existenți.",
      {"candidate_ids": S("array", items={"type": "integer"}), "decision": S(enum=["aprobat", "respins", "amanat"]),
       "note": S()}, required=["candidate_ids", "decision"], scope="operare")
def decide_candidates(args, ctx):
    from app.services.candidate_service import decide

    _require_discovery()
    return {"changed": decide(args["candidate_ids"], args["decision"], args.get("note", ""), ctx.actor)}


# ── Complet: ștergeri ─────────────────────────────────────────────────────────

@tool("delete_products", "Șterge produse după id (cu istoricul lor). Ireversibil.",
      {"product_ids": S("array", items={"type": "integer"})}, required=["product_ids"], scope="complet",
      destructive=True)
def delete_products(args, ctx):
    ids = [int(i) for i in args["product_ids"]][:1000]
    ScrapingUrl.query.filter(ScrapingUrl.product_id.in_(ids)).update({"product_id": None}, synchronize_session=False)
    deleted = 0
    for product in CompetitorProduct.query.filter(CompetitorProduct.id.in_(ids)):
        db.session.delete(product)
        deleted += 1
    db.session.commit()
    return {"deleted": deleted}
