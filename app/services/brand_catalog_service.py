"""Etapa E1a: dicționarul de branduri, categoriile proprii și matricea brand–categorie.

Referința este catalogul propriu (sursele cu ``source_type = "own"``):

- fiecare brand al catalogului propriu devine un ``Brand``, cu un alias confirmat (forma lui canonică);
- variantele de scriere apropiate (proprii sau de pe site-urile externe) devin alias-uri **propuse**,
  confirmate sau respinse de operator; nimic extern nu devine brand automat;
- categoria fiecărui produs propriu („Pompe > Submersibile”) devine un lanț de ``OwnCategory``;
- matricea numără produsele proprii pe (brand, categorie). Perechile ``auto`` se recalculează,
  cele ``manual`` și ``exclus`` se păstrează.

Specificația: docs/project/Specificatie_relatii_brand_categorie.md §2–§3.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from dataclasses import asdict, dataclass
from difflib import SequenceMatcher

from sqlalchemy import func

from app.extensions import db
from app.models.catalog import (
    ALIAS_CONFIRMED,
    ALIAS_PROPOSED,
    ALIAS_REJECTED,
    ALIAS_STATUSES,
    ORIGIN_AUTO,
    ORIGIN_MANUAL,
    PAIR_ACTIVE,
    PAIR_STATUSES,
    Brand,
    BrandAlias,
    BrandCategory,
    OwnCategory,
    OwnProductCategory,
)
from app.models.competitor import Competitor
from app.models.competitor_product import CompetitorProduct
from app.services.category_path_service import CATEGORY_PATH_SEPARATOR


MIN_OWN = 1  # produse proprii minime pentru o pereche auto în matrice
ALIAS_PROPOSE_MIN = 0.92  # similaritate minimă pentru un alias propus
CATALOG_TABLES = ("brands", "brand_aliases", "own_categories", "own_product_categories", "brand_categories")

_LEGAL_SUFFIX = re.compile(r"(?:\s+(?:SRL|SA|SPA|S P A|GMBH|A/S|A S|LTD|INC))+$")
_NON_BRAND_CHARS = re.compile(r"[^A-Z0-9&+\-/ ]+")
_SPACES = re.compile(r"\s+")
_IGNORED_BRANDS = {"NA", "N/A", "NONE", "NULL", "FARA BRAND", "GENERIC", "NO NAME", "NONAME", "-"}


# ── Normalizare ───────────────────────────────────────────────────────────────

def canonical_brand(text: str | None) -> str | None:
    """Forma canonică: majuscule, fără diacritice, fără sufixe juridice, spații comprimate."""
    if not text:
        return None
    norm = unicodedata.normalize("NFKD", str(text))
    norm = "".join(ch for ch in norm if not unicodedata.combining(ch)).upper().replace(".", " ")
    norm = _SPACES.sub(" ", _NON_BRAND_CHARS.sub(" ", norm)).strip(" -/")
    norm = _LEGAL_SUFFIX.sub("", norm).strip(" -/")
    if not norm or norm in _IGNORED_BRANDS:
        return None
    return norm[:120]


def _compact(text: str) -> str:
    return re.sub(r"[\s\-/]+", "", text)


def brand_match_score(variant: str, brand_name: str) -> float:
    """Cât de probabil e ca ``variant`` să fie o scriere a brandului ``brand_name`` (ambele canonice)."""
    if variant == brand_name:
        return 1.0
    if _compact(variant) == _compact(brand_name):
        return 0.97  # „AL-KO” / „ALKO”
    brand_tokens = brand_name.split()
    variant_tokens = variant.split()
    if len(_compact(brand_name)) >= 3:
        width = len(brand_tokens)
        for start in range(len(variant_tokens) - width + 1):
            if variant_tokens[start:start + width] == brand_tokens:
                return 0.95  # „IBO POLONIA” conține „IBO”
    return SequenceMatcher(None, variant, brand_name).ratio()


def best_brand_match(variant: str, brand_names) -> tuple[str | None, float]:
    best_name, best_score = None, 0.0
    for name in brand_names:
        score = brand_match_score(variant, name)
        if score > best_score or (score == best_score and best_name and len(name) > len(best_name)):
            best_name, best_score = name, score
    return best_name, best_score


def split_category_path(path: str | None) -> list[str]:
    if not path:
        return []
    return [part.strip() for part in str(path).split(">") if part.strip()]


# ── Reconstruire ──────────────────────────────────────────────────────────────

@dataclass
class RebuildStats:
    own_sources: int = 0
    own_products: int = 0
    brands_created: int = 0
    aliases_proposed: int = 0
    external_unresolved: int = 0
    categories_created: int = 0
    product_links: int = 0
    pairs_created: int = 0
    pairs_removed: int = 0
    pairs_active: int = 0

    def as_dict(self):
        return asdict(self)


def catalog_tables_ready() -> bool:
    inspector = db.inspect(db.engine)
    return all(inspector.has_table(name) for name in CATALOG_TABLES)


def _own_codes() -> list[str]:
    return [code for (code,) in db.session.query(Competitor.internal_code).filter_by(source_type="own")]


def _new_brand(name: str, brands: dict, stats: RebuildStats) -> Brand:
    brand = brands.get(name)
    if brand is None:
        brand = Brand(name=name)
        db.session.add(brand)
        brands[name] = brand
        stats.brands_created += 1
    return brand


def _register_own_variant(variant: str, brands: dict, aliases: dict, stats: RebuildStats) -> None:
    alias = aliases.get(variant)
    if alias is not None:
        if alias.status == ALIAS_REJECTED:
            # Operatorul a respins legătura cu alt brand: varianta proprie e un brand separat.
            alias.brand = _new_brand(variant, brands, stats)
            alias.status, alias.origin, alias.score = ALIAS_CONFIRMED, ORIGIN_AUTO, 1.0
        return
    if variant not in brands:
        name, score = best_brand_match(variant, brands)
        if name and score >= ALIAS_PROPOSE_MIN:
            _add_alias(variant, brands[name], ALIAS_PROPOSED, score, aliases)
            stats.aliases_proposed += 1
            return
    _add_alias(variant, _new_brand(variant, brands, stats), ALIAS_CONFIRMED, 1.0, aliases)


def _add_alias(variant: str, brand: Brand, status: str, score: float, aliases: dict) -> BrandAlias:
    alias = BrandAlias(alias=variant, brand=brand, status=status, origin=ORIGIN_AUTO, score=round(score, 3))
    db.session.add(alias)
    aliases[variant] = alias
    return alias


def _sync_brands(own_codes: list[str], stats: RebuildStats) -> None:
    brands = {brand.name: brand for brand in Brand.query.all()}
    aliases = {alias.alias: alias for alias in BrandAlias.query.all()}

    own_variants = {
        canonical_brand(value)
        for (value,) in db.session.query(CompetitorProduct.brand)
        .filter(CompetitorProduct.cod_competitor.in_(own_codes)).distinct()
    } - {None}
    for variant in sorted(own_variants, key=lambda item: (len(item), item)):
        _register_own_variant(variant, brands, aliases, stats)

    external_variants = {
        canonical_brand(value)
        for (value,) in db.session.query(CompetitorProduct.brand)
        .filter(CompetitorProduct.cod_competitor.notin_(own_codes)).distinct()
    } - {None}
    for variant in sorted(external_variants - set(aliases)):
        name, score = best_brand_match(variant, brands)
        if name and score >= ALIAS_PROPOSE_MIN:
            _add_alias(variant, brands[name], ALIAS_PROPOSED, score, aliases)
            stats.aliases_proposed += 1
        else:
            stats.external_unresolved += 1
    db.session.flush()


def _ensure_category_chain(parts: list[str], categories: dict, stats: RebuildStats) -> OwnCategory:
    parent = None
    for depth in range(1, len(parts) + 1):
        path = CATEGORY_PATH_SEPARATOR.join(parts[:depth])
        category = categories.get(path)
        if category is None:
            category = OwnCategory(path=path, name=parts[depth - 1][:200], parent_id=parent.id if parent else None,
                                   depth=depth)
            db.session.add(category)
            db.session.flush()
            categories[path] = category
            stats.categories_created += 1
        parent = category
    return parent


def _sync_categories(own_codes: list[str], stats: RebuildStats) -> None:
    categories = {category.path: category for category in OwnCategory.query.all()}
    wanted = set()
    rows = (
        db.session.query(CompetitorProduct.id, CompetitorProduct.categorie)
        .filter(CompetitorProduct.cod_competitor.in_(own_codes))
        .filter(CompetitorProduct.categorie.isnot(None), CompetitorProduct.categorie != "")
    )
    for product_id, path in rows:
        parts = split_category_path(path)
        if parts:
            wanted.add((product_id, _ensure_category_chain(parts, categories, stats).id))

    existing = (
        OwnProductCategory.query.join(CompetitorProduct, CompetitorProduct.id == OwnProductCategory.product_id)
        .filter(CompetitorProduct.cod_competitor.in_(own_codes), OwnProductCategory.origin == "scan")
        .all()
    )
    for link in existing:
        key = (link.product_id, link.category_id)
        if key in wanted:
            wanted.discard(key)
        else:
            db.session.delete(link)
    for product_id, category_id in wanted:
        db.session.add(OwnProductCategory(product_id=product_id, category_id=category_id, origin="scan"))
    db.session.flush()
    stats.product_links = (
        OwnProductCategory.query.join(CompetitorProduct, CompetitorProduct.id == OwnProductCategory.product_id)
        .filter(CompetitorProduct.cod_competitor.in_(own_codes)).count()
    )


def confirmed_alias_map() -> dict[str, int]:
    rows = db.session.query(BrandAlias.alias, BrandAlias.brand_id).filter(BrandAlias.status == ALIAS_CONFIRMED)
    return dict(rows)


def _own_pair_counts(own_codes: list[str]) -> Counter:
    alias_map = confirmed_alias_map()
    counts = Counter()
    rows = (
        db.session.query(OwnProductCategory.category_id, CompetitorProduct.brand)
        .join(CompetitorProduct, CompetitorProduct.id == OwnProductCategory.product_id)
        .filter(CompetitorProduct.cod_competitor.in_(own_codes))
    )
    for category_id, brand_text in rows:
        brand_id = alias_map.get(canonical_brand(brand_text))
        if brand_id:
            counts[(brand_id, category_id)] += 1
    return counts


def _sync_matrix(own_codes: list[str], min_own: int, stats: RebuildStats) -> None:
    counts = _own_pair_counts(own_codes)
    pairs = {(pair.brand_id, pair.category_id): pair for pair in BrandCategory.query.all()}
    for key, pair in pairs.items():
        pair.n_own = counts.get(key, 0)
        if pair.origin == ORIGIN_AUTO and pair.status == PAIR_ACTIVE and pair.n_own < min_own:
            db.session.delete(pair)
            stats.pairs_removed += 1
    for (brand_id, category_id), count in counts.items():
        if (brand_id, category_id) not in pairs and count >= min_own:
            db.session.add(BrandCategory(brand_id=brand_id, category_id=category_id, n_own=count,
                                         status=PAIR_ACTIVE, origin=ORIGIN_AUTO))
            stats.pairs_created += 1
    db.session.flush()
    stats.pairs_active = BrandCategory.query.filter_by(status=PAIR_ACTIVE).count()


def rebuild_catalog(min_own: int = MIN_OWN) -> RebuildStats:
    """Recalculează dicționarul, categoriile și matricea din sursele proprii. Nu șterge decizii manuale."""
    stats = RebuildStats()
    own_codes = _own_codes()
    stats.own_sources = len(own_codes)
    stats.own_products = CompetitorProduct.query.filter(CompetitorProduct.cod_competitor.in_(own_codes)).count()
    try:
        _sync_brands(own_codes, stats)
        _sync_categories(own_codes, stats)
        _sync_matrix(own_codes, min_own, stats)
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    return stats


# ── Prezentare ────────────────────────────────────────────────────────────────

def _variant_counts(codes: list[str], own: bool) -> Counter:
    column = CompetitorProduct.cod_competitor
    query = db.session.query(CompetitorProduct.brand, func.count(CompetitorProduct.id))
    query = query.filter(column.in_(codes) if own else column.notin_(codes)).group_by(CompetitorProduct.brand)
    counts = Counter()
    for value, count in query:
        variant = canonical_brand(value)
        if variant:
            counts[variant] += count
    return counts


def catalog_overview() -> dict:
    own_codes = _own_codes()
    own_query = CompetitorProduct.query.filter(CompetitorProduct.cod_competitor.in_(own_codes))
    own_counts = _variant_counts(own_codes, own=True)
    external_counts = _variant_counts(own_codes, own=False)
    aliases = BrandAlias.query.all()
    known = {alias.alias for alias in aliases}

    brand_rows = []
    for brand in Brand.query.order_by(Brand.name).all():
        confirmed = [a for a in brand.aliases if a.status == ALIAS_CONFIRMED]
        brand_rows.append({
            "brand": brand,
            "aliases": sorted(a.alias for a in confirmed if a.alias != brand.name),
            "own_products": sum(own_counts.get(a.alias, 0) for a in confirmed),
            "external_products": sum(external_counts.get(a.alias, 0) for a in confirmed),
            "pairs": BrandCategory.query.filter_by(brand_id=brand.id, status=PAIR_ACTIVE).count(),
        })

    proposals = [
        {"alias": a, "own": own_counts.get(a.alias, 0), "external": external_counts.get(a.alias, 0)}
        for a in sorted((a for a in aliases if a.status == ALIAS_PROPOSED), key=lambda a: a.alias)
    ]
    unresolved = [
        {"variant": variant, "count": count}
        for variant, count in external_counts.most_common() if variant not in known
    ]
    pairs = (
        BrandCategory.query.join(Brand, Brand.id == BrandCategory.brand_id)
        .join(OwnCategory, OwnCategory.id == BrandCategory.category_id)
        .order_by(Brand.name, OwnCategory.path).all()
    )
    return {
        "own_sources": Competitor.query.filter_by(source_type="own").order_by(Competitor.internal_code).all(),
        "own_total": own_query.count(),
        "own_with_brand": own_query.filter(CompetitorProduct.brand.isnot(None), CompetitorProduct.brand != "").count(),
        "own_with_category": own_query.filter(
            CompetitorProduct.categorie.isnot(None), CompetitorProduct.categorie != "").count(),
        "brands": brand_rows,
        "proposals": proposals,
        "rejected": sum(1 for a in aliases if a.status == ALIAS_REJECTED),
        "unresolved": unresolved[:100],
        "unresolved_total": len(unresolved),
        "pairs": pairs,
        "categories": OwnCategory.query.order_by(OwnCategory.path).all(),
    }


# ── Decizii ale operatorului ──────────────────────────────────────────────────

class CatalogError(ValueError):
    """Decizie invalidă; mesajul e afișabil operatorului."""


def set_alias_status(alias_id: int, status: str) -> BrandAlias:
    if status not in ALIAS_STATUSES:
        raise CatalogError("Stare de alias necunoscută.")
    alias = db.session.get(BrandAlias, alias_id)
    if alias is None:
        raise CatalogError("Alias inexistent.")
    if alias.alias == alias.brand.name and status != ALIAS_CONFIRMED:
        raise CatalogError("Numele brandului nu poate fi respins; folosește unirea brandurilor.")
    alias.status = status
    db.session.commit()
    return alias


def link_alias(variant_text: str, brand_id: int) -> BrandAlias:
    variant = canonical_brand(variant_text)
    brand = db.session.get(Brand, brand_id)
    if not variant or brand is None:
        raise CatalogError("Alege o variantă de brand și un brand existent.")
    alias = BrandAlias.query.filter_by(alias=variant).first()
    if alias is not None and alias.alias == alias.brand.name and alias.brand_id != brand.id:
        raise CatalogError(f"{variant} este un brand propriu; folosește unirea brandurilor.")
    if alias is None:
        alias = BrandAlias(alias=variant)
        db.session.add(alias)
    alias.brand, alias.status, alias.origin, alias.score = brand, ALIAS_CONFIRMED, ORIGIN_MANUAL, None
    db.session.commit()
    return alias


def merge_brands(source_id: int, target_id: int) -> Brand:
    """Unește brandul ``source`` în ``target``: alias-urile și perechile trec la ``target``."""
    if source_id == target_id:
        raise CatalogError("Alege două branduri diferite.")
    source, target = db.session.get(Brand, source_id), db.session.get(Brand, target_id)
    if source is None or target is None:
        raise CatalogError("Brand inexistent.")
    for alias in list(source.aliases):
        alias.brand, alias.status = target, ALIAS_CONFIRMED
    target_pairs = {pair.category_id: pair for pair in BrandCategory.query.filter_by(brand_id=target.id)}
    for pair in BrandCategory.query.filter_by(brand_id=source.id).all():
        existing = target_pairs.get(pair.category_id)
        if existing is not None:
            existing.n_own += pair.n_own
            db.session.delete(pair)
        else:
            pair.brand_id = target.id
    db.session.flush()
    db.session.delete(source)
    db.session.commit()
    return target


def set_pair_status(pair_id: int, status: str) -> BrandCategory:
    if status not in PAIR_STATUSES:
        raise CatalogError("Stare de pereche necunoscută.")
    pair = db.session.get(BrandCategory, pair_id)
    if pair is None:
        raise CatalogError("Pereche inexistentă.")
    pair.status = status
    db.session.commit()
    return pair


def add_manual_pair(brand_id: int, category_id: int) -> BrandCategory:
    if db.session.get(Brand, brand_id) is None or db.session.get(OwnCategory, category_id) is None:
        raise CatalogError("Alege un brand și o categorie existente.")
    pair = BrandCategory.query.filter_by(brand_id=brand_id, category_id=category_id).first()
    if pair is None:
        pair = BrandCategory(brand_id=brand_id, category_id=category_id, n_own=0)
        db.session.add(pair)
    pair.status, pair.origin = PAIR_ACTIVE, ORIGIN_MANUAL
    db.session.commit()
    return pair
