import logging
from collections import OrderedDict
from time import time

from sqlalchemy import or_

from app.models.competitor import Competitor
from app.models.competitor_product import CompetitorProduct
from app.services.matching_service import rank_candidates


logger = logging.getLogger(__name__)
_FTS_WARNED = False

_CANDIDATE_CACHE = OrderedDict()
_CANDIDATE_CACHE_TTL_SECONDS = 90
_CANDIDATE_CACHE_MAX_ITEMS = 512


def _escape_like(term):
    """Escapeaza %, _ si \\ ca termenul sa fie cautat literal in ILIKE."""
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _warn_fts_once(exc):
    """Cautarea FTS cade pe ILIKE; spune asta o singura data, fara textul interogarii."""
    global _FTS_WARNED
    if not _FTS_WARNED:
        _FTS_WARNED = True
        logger.warning("FTS candidate search failed; using ILIKE fallback. error=%s", type(exc).__name__)


def sync_pret_preluat(product):
    """Preia pretul minim din produsele asociate si il scrie in pret_preluat."""
    from app.models.product_association import ProductAssociation

    ids = ProductAssociation.get_associated_ids(product.id)
    if not ids:
        return

    associated = CompetitorProduct.query.filter(
        CompetitorProduct.id.in_(ids),
        CompetitorProduct.pret.isnot(None),
    ).all()
    if associated:
        min_product = min(associated, key=lambda p: p.pret)
        product.pret_preluat = min_product.pret
        product.pret_preluat_sursa = min_product.cod_competitor
        product.pret_preluat_asociat_id = min_product.id


def _fts_candidates(source_product, fetch_limit, target_competitors):
    """Cauta candidati folosind FTS5. Returneaza lista sau None daca FTS5 nu e disponibil."""
    from app.extensions import db
    from sqlalchemy import text

    terms = []
    if source_product.title:
        from app.models.search_config import SearchConfig

        cfg = SearchConfig.get()
        words = [w for w in source_product.title.split() if len(w) > cfg.title_word_min_length]
        terms.extend(words[: cfg.title_word_count])
    if source_product.brand:
        terms.append(source_product.brand)
    if source_product.sku:
        terms.append(source_product.sku)

    if not terms:
        return None

    # In FTS5 ghilimelele delimiteaza fraza: un ghilimel din titlu strica interogarea.
    safe_terms = [t.replace('"', " ").strip() for t in terms]
    safe_terms = [t for t in safe_terms if t]
    if not safe_terms:
        return None
    fts_query = " OR ".join(f'"{t}"*' for t in safe_terms)

    competitor_filter = ""
    params = {"fts_q": fts_query, "src_code": source_product.cod_competitor, "lim": fetch_limit}

    if target_competitors:
        placeholders = ", ".join(f":tc{i}" for i in range(len(target_competitors)))
        for i, code in enumerate(target_competitors):
            params[f"tc{i}"] = code
        competitor_filter = f"AND cp.cod_competitor IN ({placeholders})"

    sql = text(
        f"""
        SELECT cp.id
        FROM competitor_products_fts fts
        JOIN competitor_products cp ON cp.id = fts.rowid
        WHERE fts.competitor_products_fts MATCH :fts_q
          AND cp.cod_competitor != :src_code
          {competitor_filter}
        LIMIT :lim
    """
    )

    try:
        rows = db.session.execute(sql, params).fetchall()
        ids = [r[0] for r in rows]
        if not ids:
            return []
        return CompetitorProduct.query.filter(CompetitorProduct.id.in_(ids)).all()
    except Exception as exc:
        _warn_fts_once(exc)
        return None


def _exact_sku_candidates(source_product, fetch_limit, target_competitors):
    """Fast stage: exact SKU candidates before broader fuzzy generation."""
    sku = (source_product.sku or "").strip()
    if not sku:
        return []

    query = CompetitorProduct.query.filter(
        CompetitorProduct.cod_competitor != source_product.cod_competitor,
        CompetitorProduct.sku == sku,
    )
    if target_competitors:
        query = query.filter(CompetitorProduct.cod_competitor.in_(target_competitors))
    return query.limit(fetch_limit).all()


def _cached_candidates_get(cache_key):
    cached = _CANDIDATE_CACHE.get(cache_key)
    if not cached:
        return None
    if time() - cached["ts"] > _CANDIDATE_CACHE_TTL_SECONDS:
        _CANDIDATE_CACHE.pop(cache_key, None)
        return None
    _CANDIDATE_CACHE.move_to_end(cache_key)
    return cached["rows"]


def _cached_candidates_set(cache_key, rows):
    _CANDIDATE_CACHE[cache_key] = {"ts": time(), "rows": rows}
    _CANDIDATE_CACHE.move_to_end(cache_key)
    while len(_CANDIDATE_CACHE) > _CANDIDATE_CACHE_MAX_ITEMS:
        _CANDIDATE_CACHE.popitem(last=False)


def _restore_cached_rows(cached_rows, actual_limit):
    selected_rows = cached_rows[:actual_limit]
    ids = [item["product_id"] for item in selected_rows]
    if not ids:
        return []

    products = CompetitorProduct.query.filter(CompetitorProduct.id.in_(ids)).all()
    product_map = {p.id: p for p in products}
    competitor_codes = {p.cod_competitor for p in products}
    competitors_map = {
        c.internal_code: c
        for c in Competitor.query.filter(Competitor.internal_code.in_(competitor_codes)).all()
    }

    restored = []
    for item in selected_rows:
        product = product_map.get(item["product_id"])
        if not product:
            continue
        restored.append(
            {
                "product": product,
                "competitor": competitors_map.get(product.cod_competitor),
                "match_score": item.get("match_score", 0),
                "match_reasons": item.get("match_reasons", []),
            }
        )
    return restored


def find_candidates(source_product, limit=None, target_competitors=None):
    from app.models.search_config import SearchConfig

    cfg = SearchConfig.get()

    actual_limit = limit or cfg.candidate_limit
    fetch_limit = actual_limit * cfg.candidate_fetch_multiplier
    fetch_limit = max(actual_limit, min(fetch_limit, 500))

    cache_key = (
        source_product.id,
        source_product.cod_competitor,
        (source_product.sku or "").strip().lower(),
        (source_product.title or "").strip().lower(),
        (source_product.brand or "").strip().lower(),
        tuple(sorted(target_competitors or [])),
        actual_limit,
        cfg.min_score_filter,
    )
    cached_rows = _cached_candidates_get(cache_key)
    if cached_rows is not None:
        return _restore_cached_rows(cached_rows, actual_limit)

    terms = []
    if source_product.title:
        words = [w for w in source_product.title.split() if len(w) > cfg.title_word_min_length]
        terms.extend(words[: cfg.title_word_count])
    if source_product.brand:
        terms.append(source_product.brand)
    if source_product.sku:
        terms.append(source_product.sku)

    if not terms:
        return []

    # Stage 1: very fast exact SKU lookup.
    exact_candidates = _exact_sku_candidates(source_product, fetch_limit, target_competitors)
    exact_ids = {c.id for c in exact_candidates}

    # Stage 2: broader FTS/ILIKE candidate generation.
    db_candidates = _fts_candidates(source_product, fetch_limit, target_competitors)

    if db_candidates is None:
        query = CompetitorProduct.query.filter(
            CompetitorProduct.cod_competitor != source_product.cod_competitor
        )
        if target_competitors:
            query = query.filter(CompetitorProduct.cod_competitor.in_(target_competitors))
        db_candidates = (
            query.filter(
                or_(
                    *[CompetitorProduct.title.ilike(f"%{_escape_like(t)}%", escape="\\") for t in terms],
                    *[CompetitorProduct.sku.ilike(f"%{_escape_like(t)}%", escape="\\") for t in terms],
                    *(
                        [CompetitorProduct.brand.ilike(f"%{_escape_like(source_product.brand)}%", escape="\\")]
                        if source_product.brand
                        else []
                    ),
                )
            )
            .limit(fetch_limit)
            .all()
        )

    merged_candidates = list(exact_candidates)
    for candidate in db_candidates:
        if candidate.id not in exact_ids:
            merged_candidates.append(candidate)
    db_candidates = merged_candidates[:fetch_limit]

    codes = list({c.cod_competitor for c in db_candidates})
    comp_map = {
        c.internal_code: c
        for c in Competitor.query.filter(Competitor.internal_code.in_(codes)).all()
    }

    rows = [{"product": c, "competitor": comp_map.get(c.cod_competitor)} for c in db_candidates]
    scored = rank_candidates(source_product, rows, min_score=cfg.min_score_filter)
    scored_by_id = {ms.product_id: ms for ms in scored}
    # Pragul min_score_filter elimina candidatii sub prag (inainte ramaneau in lista, cu scor 0).
    rows_sorted = sorted(
        (r for r in rows if r["product"].id in scored_by_id),
        key=lambda r: scored_by_id[r["product"].id].score,
        reverse=True,
    )
    for row in rows_sorted:
        match = scored_by_id[row["product"].id]
        row["match_score"] = match.score
        row["match_reasons"] = list(match.reasons)

    cache_payload = [
        {
            "product_id": row["product"].id,
            "match_score": row["match_score"],
            "match_reasons": row["match_reasons"],
        }
        for row in rows_sorted
    ]
    _cached_candidates_set(cache_key, cache_payload)
    return rows_sorted[:actual_limit]
