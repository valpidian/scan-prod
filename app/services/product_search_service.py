from sqlalchemy import exists, func, or_
from time import time
from collections import OrderedDict

from app.models.competitor import Competitor
from app.models.competitor_product import CompetitorProduct

_SEARCH_CACHE = OrderedDict()
_SEARCH_CACHE_TTL_SECONDS = 60
_SEARCH_CACHE_MAX_ITEMS = 512


def _search_cache_get(cache_key):
    cached = _SEARCH_CACHE.get(cache_key)
    if not cached:
        return None
    if time() - cached["ts"] > _SEARCH_CACHE_TTL_SECONDS:
        _SEARCH_CACHE.pop(cache_key, None)
        return None
    _SEARCH_CACHE.move_to_end(cache_key)
    return cached["rows"]


def _search_cache_set(cache_key, rows):
    _SEARCH_CACHE[cache_key] = {"ts": time(), "rows": rows}
    _SEARCH_CACHE.move_to_end(cache_key)
    while len(_SEARCH_CACHE) > _SEARCH_CACHE_MAX_ITEMS:
        _SEARCH_CACHE.popitem(last=False)


# Câmpuri după care se poate cere „produsele fără …” (cheia din formular → coloana).
MISSING_FIELDS = {
    "pret": "pret", "imagine": "image_url", "descriere": "descriere", "categorie": "categorie", "brand": "brand",
    "gtin": "gtin", "unitate": "unitate", "stoc": "disponibilitate", "specificatii": "specificatii",
}


def _number(value):
    try:
        return float(str(value).replace(",", ".").strip())
    except (TypeError, ValueError):
        return None


def _apply_comparison_filters(query, filters):
    """Filtre pentru comparare și completitudine: brand, categorie, interval de preț, câmp lipsă, scanat înainte de.

    Valorile invalide se ignoră (un număr sau o dată greșită nu strică lista)."""
    from datetime import datetime

    brand = (filters.get("brand") or "").strip()
    if brand:
        query = query.filter(CompetitorProduct.brand == brand)
    category = (filters.get("categorie") or "").strip()
    if category:
        query = query.filter(CompetitorProduct.categorie.ilike(f"%{category}%"))
    price_min, price_max = _number(filters.get("pret_min")), _number(filters.get("pret_max"))
    if price_min is not None:
        query = query.filter(CompetitorProduct.pret >= price_min)
    if price_max is not None:
        query = query.filter(CompetitorProduct.pret <= price_max)
    missing = MISSING_FIELDS.get((filters.get("lipsa") or "").strip())
    if missing:
        column = getattr(CompetitorProduct, missing)
        query = query.filter(or_(column.is_(None), column == ""))
    before = (filters.get("scanat_inainte") or "").strip()
    if before:
        try:
            limit = datetime.strptime(before, "%Y-%m-%d")
        except ValueError:
            limit = None
        if limit is not None:
            query = query.filter(or_(CompetitorProduct.imported_at.is_(None), CompetitorProduct.imported_at < limit))
    return query


def build_query(filters):
    from app.models.product_association import ProductAssociation
    from app.models.product_match_score import ProductMatchScore

    query = CompetitorProduct.query

    competitor = filters.get("competitor")
    search = filters.get("q")
    sort = filters.get("sort", "title")
    direction = filters.get("direction", "asc")
    ai_status = filters.get("ai_status", "").strip()

    if competitor:
        query = query.filter_by(cod_competitor=competitor)

    query = _apply_comparison_filters(query, filters)

    if ai_status:
        from app.models.ai_association_log import AIAssociationLog
        if ai_status == "neprocesate":
            query = query.filter(
                ~exists().where(AIAssociationLog.product_id == CompetitorProduct.id)
            )
        elif ai_status == "procesate":
            query = query.filter(
                exists().where(AIAssociationLog.product_id == CompetitorProduct.id)
            )
        elif ai_status == "confirmate":
            query = query.filter(
                exists().where(
                    (AIAssociationLog.product_id == CompetitorProduct.id)
                    & (AIAssociationLog.status == "confirmed")
                )
            )

    if search:
        pattern = f"%{search}%"
        query = query.filter(
            or_(
                CompetitorProduct.cod_competitor.ilike(pattern),
                CompetitorProduct.sku.ilike(pattern),
                CompetitorProduct.title.ilike(pattern),
                CompetitorProduct.brand.ilike(pattern),
                CompetitorProduct.descriere.ilike(pattern),
            )
        )

    sort_map = {
        "id": CompetitorProduct.id,
        "cod_competitor": CompetitorProduct.cod_competitor,
        "sku": CompetitorProduct.sku,
        "title": CompetitorProduct.title,
        "pret": CompetitorProduct.pret,
        "pret_preluat": CompetitorProduct.pret_preluat,
        "brand": CompetitorProduct.brand,
        "url": CompetitorProduct.url,
        "pret_preluat_sursa": CompetitorProduct.pret_preluat_sursa,
    }

    if sort == "asociere_count":
        sort_column = func.count(ProductAssociation.id)
        query = query.outerjoin(
            ProductAssociation,
            or_(
                ProductAssociation.product_id == CompetitorProduct.id,
                ProductAssociation.associated_id == CompetitorProduct.id,
            ),
        ).group_by(CompetitorProduct.id)
    elif sort == "score":
        sort_column = func.max(ProductMatchScore.score)
        query = query.outerjoin(
            ProductMatchScore,
            (ProductMatchScore.product_id == CompetitorProduct.id)
            & (ProductMatchScore.status == "pending"),
        ).group_by(CompetitorProduct.id)
    else:
        sort_column = sort_map.get(sort, CompetitorProduct.title)

    sort_column = sort_column.desc() if direction == "desc" else sort_column.asc()
    return query.order_by(sort_column, CompetitorProduct.id.asc())


def complex_search(query_text, limit=None):
    from app.models.search_config import SearchConfig
    cfg = SearchConfig.get()

    if len(query_text) < cfg.min_query_length:
        return []

    actual_limit = limit or cfg.search_limit
    normalized_query = query_text.strip().lower()
    cache_key = (normalized_query, actual_limit)
    cached = _search_cache_get(cache_key)
    if cached is not None:
        product_ids = cached[:actual_limit]
        if not product_ids:
            return []
        products = CompetitorProduct.query.filter(CompetitorProduct.id.in_(product_ids)).all()
        product_map = {p.id: p for p in products}
        ordered_products = [product_map[pid] for pid in product_ids if pid in product_map]
        codes = list({p.cod_competitor for p in ordered_products})
        competitors_map = {
            c.internal_code: c
            for c in Competitor.query.filter(Competitor.internal_code.in_(codes)).all()
        }
        return [{"product": p, "competitor": competitors_map.get(p.cod_competitor)} for p in ordered_products]

    pattern = f"%{query_text}%"
    products = (
        CompetitorProduct.query.filter(
            or_(
                CompetitorProduct.sku.ilike(pattern),
                CompetitorProduct.title.ilike(pattern),
                CompetitorProduct.descriere.ilike(pattern),
                CompetitorProduct.brand.ilike(pattern),
                CompetitorProduct.cod_competitor.ilike(pattern),
            )
        )
        .order_by(CompetitorProduct.title.asc())
        .limit(actual_limit)
        .all()
    )

    codes = list({p.cod_competitor for p in products})
    competitors_map = {
        c.internal_code: c
        for c in Competitor.query.filter(Competitor.internal_code.in_(codes)).all()
    }
    rows = [{"product": p, "competitor": competitors_map.get(p.cod_competitor)} for p in products]
    _search_cache_set(cache_key, [p.id for p in products])
    return rows
