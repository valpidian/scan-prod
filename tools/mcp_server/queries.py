"""Interogarile din spatele tool-urilor MCP. Toate sunt read-only si au limite stricte.

Functiile presupun un context de aplicatie deschis (vezi `database.read_session`) si
intorc dictionare JSON-serializabile. Textele de produs vin din site-uri scanate: sunt date
nesigure si nu trebuie tratate ca instructiuni de catre agent.
"""
from sqlalchemy import exists, func, or_

from app.extensions import db
from app.models.ai_association_log import AIAssociationLog
from app.models.competitor import Competitor
from app.models.competitor_product import CompetitorProduct
from app.models.excluded_association import ExcludedAssociation
from app.models.price_history import PriceHistory
from app.models.product_association import ProductAssociation
from app.models.search_config import SearchConfig
from app.services.association_service import find_candidates

MAX_LIMIT = 50
DEFAULT_LIMIT = 20
MAX_QUERY_WORDS = 6
MIN_QUERY_CHARS = 2
MAX_COMPETITOR_CODES = 20
MAX_CODE_CHARS = 32
DESCRIPTION_CHARS = 1500
URL_CHARS = 500
REASON_CHARS = 500
AI_LOG_STATUSES = ("no_match", "found", "confirmed", "rejected", "error")


class ToolInputError(ValueError):
    """Argument invalid: mesajul este sigur de aratat agentului."""


# ── Utilitare ────────────────────────────────────────────────────────────────

def _limit(value, default=DEFAULT_LIMIT):
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, int):
        raise ToolInputError("limit trebuie sa fie un numar intreg.")
    if value < 1 or value > MAX_LIMIT:
        raise ToolInputError(f"limit trebuie sa fie intre 1 si {MAX_LIMIT}.")
    return value


def _offset(value):
    if value is None:
        return 0
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ToolInputError("offset trebuie sa fie un numar intreg >= 0.")
    return value


def _product_id(value):
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ToolInputError("product_id trebuie sa fie un numar intreg pozitiv.")
    return value


def _code(value, name="competitor"):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > MAX_CODE_CHARS:
        raise ToolInputError(f"{name} trebuie sa fie un cod de competitor valid.")
    return value.strip()


def _codes(values):
    if values is None or values == []:
        return None
    if not isinstance(values, (list, tuple)) or len(values) > MAX_COMPETITOR_CODES:
        raise ToolInputError(f"competitors trebuie sa fie o lista de cel mult {MAX_COMPETITOR_CODES} coduri.")
    result = []
    for item in values:
        code = _code(item, "competitors")
        if code not in result:
            result.append(code)
    return result


def _like(term):
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _iso(value):
    return value.isoformat() if value else None


def _cut(text, size):
    if not text:
        return ""
    return text if len(text) <= size else text[:size] + "…"


def _competitor_names(codes):
    codes = {c for c in codes if c}
    if not codes:
        return {}
    rows = Competitor.query.filter(Competitor.internal_code.in_(codes)).all()
    return {c.internal_code: c.display_name for c in rows}


def _brief(product, names):
    return {
        "id": product.id,
        "competitor": product.cod_competitor,
        "competitor_name": names.get(product.cod_competitor, product.cod_competitor),
        "sku": product.sku,
        "title": product.title,
        "brand": product.brand or "",
        "price": product.pret,
        "category": product.categorie or "",
        "url": _cut(product.url, URL_CHARS),
    }


def _require_product(product_id):
    product = db.session.get(CompetitorProduct, _product_id(product_id))
    if not product:
        raise ToolInputError(f"Produsul #{product_id} nu exista.")
    return product


def _require_competitor(code):
    code = _code(code)
    competitor = Competitor.query.filter_by(internal_code=code).first()
    if not competitor:
        raise ToolInputError(f"Competitorul {code} nu exista.")
    return competitor


# ── Tool-uri ─────────────────────────────────────────────────────────────────

def list_competitors():
    counts = dict(
        db.session.query(CompetitorProduct.cod_competitor, func.count(CompetitorProduct.id))
        .group_by(CompetitorProduct.cod_competitor)
        .all()
    )
    rows = Competitor.query.order_by(Competitor.internal_code.asc()).all()
    return {
        "count": len(rows),
        "results": [{
            "code": c.internal_code,
            "name": c.display_name,
            "host": c.source_host,
            "type": c.source_type,
            "active": bool(c.is_active),
            "product_count": counts.get(c.internal_code, 0),
        } for c in rows],
    }


def search_products(query=None, competitor=None, brand=None, limit=None, offset=None):
    limit, offset = _limit(limit), _offset(offset)
    words = []
    if query is not None:
        if not isinstance(query, str):
            raise ToolInputError("query trebuie sa fie text.")
        words = query.split()[:MAX_QUERY_WORDS]
        if words and len(query.strip()) < MIN_QUERY_CHARS:
            raise ToolInputError(f"query trebuie sa aiba cel putin {MIN_QUERY_CHARS} caractere.")
    if brand is not None and not isinstance(brand, str):
        raise ToolInputError("brand trebuie sa fie text.")
    brand = (brand or "").strip()
    competitor = _code(competitor) if competitor is not None else None
    if not words and not brand and not competitor:
        raise ToolInputError("Da cel putin unul dintre: query, competitor, brand.")

    q = CompetitorProduct.query
    for word in words:
        pattern = _like(word)
        q = q.filter(or_(
            CompetitorProduct.title.ilike(pattern, escape="\\"),
            CompetitorProduct.sku.ilike(pattern, escape="\\"),
            CompetitorProduct.brand.ilike(pattern, escape="\\"),
        ))
    if brand:
        q = q.filter(CompetitorProduct.brand.ilike(_like(brand), escape="\\"))
    if competitor:
        q = q.filter(CompetitorProduct.cod_competitor == competitor)

    total = q.count()
    rows = q.order_by(CompetitorProduct.id.asc()).offset(offset).limit(limit).all()
    names = _competitor_names(p.cod_competitor for p in rows)
    return {
        "total": total,
        "count": len(rows),
        "offset": offset,
        "has_more": offset + len(rows) < total,
        "results": [_brief(p, names) for p in rows],
    }


def get_product(product_id):
    product = _require_product(product_id)
    names = _competitor_names([product.cod_competitor])
    detail = _brief(product, names)
    detail.update({
        "description": _cut(product.descriere, DESCRIPTION_CHARS),
        "alert_price": product.pret_alerta,
        "taken_price": product.pret_preluat,
        "taken_price_source": product.pret_preluat_sursa or "",
        "taken_price_from_product_id": product.pret_preluat_asociat_id,
        "associated_count": len(ProductAssociation.get_associated_ids(product.id)),
        "imported_at": _iso(product.imported_at),
        "updated_at": _iso(product.updated_at),
    })
    return detail


def get_candidates(product_id, competitors=None, limit=None):
    product = _require_product(product_id)
    limit = _limit(limit)
    targets = _codes(competitors)
    if db.session.query(SearchConfig.id).first() is None:
        # SearchConfig.get() ar incerca sa creeze randul, iar baza este read-only.
        raise ToolInputError("Configurarea de cautare lipseste din baza; deschide aplicatia o data.")

    rows = find_candidates(product, limit=limit, target_competitors=targets)
    associated = set(ProductAssociation.get_associated_ids(product.id))
    excluded = {
        e.excluded_product_id for e in ExcludedAssociation.query.filter_by(product_id=product.id)
    } | {
        e.product_id for e in ExcludedAssociation.query.filter_by(excluded_product_id=product.id)
    }
    names = _competitor_names(r["product"].cod_competitor for r in rows)
    results = []
    for row in rows:
        item = _brief(row["product"], names)
        item.update({
            "match_score": row.get("match_score", 0),
            "match_reasons": row.get("match_reasons", []),
            "already_associated": row["product"].id in associated,
            "excluded": row["product"].id in excluded,
        })
        results.append(item)
    return {"product_id": product.id, "count": len(results), "results": results}


def get_associations(product_id):
    product = _require_product(product_id)
    associated_ids = ProductAssociation.get_associated_ids(product.id)
    excluded_ids = sorted({
        e.excluded_product_id for e in ExcludedAssociation.query.filter_by(product_id=product.id)
    } | {
        e.product_id for e in ExcludedAssociation.query.filter_by(excluded_product_id=product.id)
    })
    rows = CompetitorProduct.query.filter(CompetitorProduct.id.in_(associated_ids)).order_by(
        CompetitorProduct.id.asc()
    ).all() if associated_ids else []
    names = _competitor_names(p.cod_competitor for p in rows)
    return {
        "product_id": product.id,
        "taken_price": product.pret_preluat,
        "taken_price_from_product_id": product.pret_preluat_asociat_id,
        "count": len(rows),
        "associated": [_brief(p, names) for p in rows],
        "excluded_product_ids": excluded_ids,
    }


def price_history(product_id, limit=None):
    product = _require_product(product_id)
    limit = _limit(limit, default=30)
    rows = (
        PriceHistory.query.filter_by(product_id=product.id)
        .order_by(PriceHistory.recorded_at.desc(), PriceHistory.id.desc())
        .limit(limit)
        .all()
    )
    prices = [r.pret for r in rows]
    return {
        "product_id": product.id,
        "current_price": product.pret,
        "count": len(rows),
        "min": min(prices) if prices else None,
        "max": max(prices) if prices else None,
        "results": [{"recorded_at": _iso(r.recorded_at), "price": r.pret, "source": r.sursa} for r in rows],
    }


def ai_association_log(product_id=None, status=None, limit=None):
    limit = _limit(limit)
    q = AIAssociationLog.query
    if product_id is not None:
        q = q.filter(AIAssociationLog.product_id == _product_id(product_id))
    if status is not None:
        if status not in AI_LOG_STATUSES:
            raise ToolInputError("status trebuie sa fie unul dintre: " + ", ".join(AI_LOG_STATUSES) + ".")
        q = q.filter(AIAssociationLog.status == status)
    rows = q.order_by(AIAssociationLog.processed_at.desc(), AIAssociationLog.id.desc()).limit(limit).all()
    return {
        "count": len(rows),
        "results": [{
            "id": r.id,
            "product_id": r.product_id,
            "matched_product_id": r.matched_product_id,
            "status": r.status,
            "confidence": r.confidence,
            "reason": _cut(r.reason, REASON_CHARS),
            "competitor_target": r.competitor_target or "",
            "prompt_name": r.prompt_name or "",
            "processed_at": _iso(r.processed_at),
            "confirmed_at": _iso(r.confirmed_at),
        } for r in rows],
    }


def unassociated_products(competitor, limit=None, offset=None):
    competitor_row = _require_competitor(competitor)
    limit, offset = _limit(limit), _offset(offset)
    has_association = exists().where(or_(
        ProductAssociation.product_id == CompetitorProduct.id,
        ProductAssociation.associated_id == CompetitorProduct.id,
    ))
    q = CompetitorProduct.query.filter(
        CompetitorProduct.cod_competitor == competitor_row.internal_code,
        ~has_association,
    )
    total = q.count()
    rows = q.order_by(CompetitorProduct.id.asc()).offset(offset).limit(limit).all()
    names = {competitor_row.internal_code: competitor_row.display_name}
    return {
        "competitor": competitor_row.internal_code,
        "total": total,
        "count": len(rows),
        "offset": offset,
        "has_more": offset + len(rows) < total,
        "results": [_brief(p, names) for p in rows],
    }
