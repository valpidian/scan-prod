"""Etapele E4 și E5: consolidarea aparițiilor în candidați, filtrele R1–R4 și revizuirea.

Consolidare (Specificație relații §6), pe fiecare (categorie proprie, brand):

- K1 GTIN valid identic; K2 MPN normalizat identic; K3 cod de model identic și titluri asemănătoare
  (≥ 0,72). Două apariții de pe același site nu se grupează. GTIN-uri diferite în același grup → ``conflict``.

Filtre:

- R3 „e deja la noi?”: cod identic (MPN, cod de model, SKU) cu un produs propriu al aceluiași brand sau o
  asociere confirmată → ``existent``. Un scor de potrivire ≥ 0,60 fără cod identic → ``posibil existent``,
  arătat lângă produsul propriu. Abatere conștientă de la §5: scorul singur nu ascunde un candidat, pentru
  că regulile de scor potrivesc ușor modele diferite ale aceleiași serii.
- R4 uzanța: ``usage ≥ N`` (2) → ``propus``, altfel ``sub prag``.

Deciziile operatorului (``aprobat``, ``respins``, ``amanat``) se păstrează la recalculare; ``amanat``
reapare la recalcularea următoare, ``respins`` nu mai reapare.
"""
from __future__ import annotations

import statistics
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime
from difflib import SequenceMatcher

from app.extensions import db
from app.models.catalog import PAIR_ACTIVE, Brand, BrandCategory, OwnCategory
from app.models.competitor import Competitor
from app.models.competitor_product import CompetitorProduct
from app.models.discovery import (
    CANDIDATE_BELOW_THRESHOLD,
    CANDIDATE_CONFLICT,
    CANDIDATE_EXISTING,
    CANDIDATE_MAYBE_EXISTING,
    CANDIDATE_PROPOSED,
    DECISION_APPROVED,
    DECISION_EXPORTED,
    DECISION_POSTPONED,
    DECISION_REJECTED,
    DECISIONS,
    CandidateSighting,
    CategoryTargetPage,
    DiscoveredCandidate,
    DiscoverySighting,
)
from app.models.product_association import ProductAssociation
from app.services.brand_catalog_service import CatalogError, canonical_brand, confirmed_alias_map
from app.services.discovery_service import model_code_for
from app.services.matching_service import normalize_sku, score_pair
from app.services import settings_service
from app.services.source_audit_service import approved_competitor_ids

TITLE_SIMILARITY_MIN = 0.72  # K3
MATCH_REVIEW = 0.60
STALE_DAYS = 90
REVIEWABLE = (CANDIDATE_PROPOSED, CANDIDATE_MAYBE_EXISTING)


# ── Gruparea (funcții pure) ───────────────────────────────────────────────────

@dataclass
class SightingView:
    """Ce trebuie consolidării dintr-o apariție."""

    id: int
    site: int
    title: str
    gtin: str | None = None
    mpn: str | None = None
    model_code: str | None = None
    price: float | None = None
    seen_at: datetime | None = None
    product_id: int | None = None


def _title_key(title: str) -> str:
    return " ".join((title or "").upper().split())


def group_sightings(sightings: list[SightingView], title_min: float = TITLE_SIMILARITY_MIN) -> list[list[SightingView]]:
    """Grupează aparițiile aceluiași (categorie, brand) în candidați, cu K1, K2, K3."""
    parent = {s.id: s.id for s in sightings}
    sites = {s.id: {s.site} for s in sightings}
    by_id = {s.id: s for s in sightings}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra == rb or sites[ra] & sites[rb]:
            return  # același grup sau ar uni două produse ale aceluiași site
        parent[rb] = ra
        sites[ra] |= sites.pop(rb)

    def union_by(key_fn, accept=lambda a, b: True):
        buckets = defaultdict(list)
        for s in sightings:
            key = key_fn(s)
            if key:
                buckets[key].append(s)
        for members in buckets.values():
            for i, a in enumerate(members):
                for b in members[i + 1:]:
                    if accept(a, b):
                        union(a.id, b.id)

    union_by(lambda s: s.gtin)
    union_by(lambda s: normalize_sku(s.mpn or "") or None)
    union_by(lambda s: s.model_code,
             accept=lambda a, b: SequenceMatcher(None, _title_key(a.title), _title_key(b.title)).ratio()
             >= title_min)

    groups = defaultdict(list)
    for s in sightings:
        groups[find(s.id)].append(by_id[s.id])
    return sorted(groups.values(), key=lambda g: min(s.id for s in g))


def candidate_key(group: list[SightingView]) -> tuple[str, str]:
    gtins = {s.gtin for s in group if s.gtin}
    if len(gtins) == 1:
        return "gtin", gtins.pop()
    mpns = Counter(normalize_sku(s.mpn) for s in group if s.mpn and normalize_sku(s.mpn))
    if mpns:
        return "mpn", sorted(mpns.items(), key=lambda kv: (-kv[1], kv[0]))[0][0][:80]
    models = Counter(s.model_code for s in group if s.model_code)
    if models:
        return "model", sorted(models.items(), key=lambda kv: (-kv[1], kv[0]))[0][0][:80]
    return "produs", str(min(s.product_id or s.id for s in group))


def representative_title(group: list[SightingView]) -> str:
    titles = Counter(_title_key(s.title) for s in group)
    best = sorted(titles.items(), key=lambda kv: (-kv[1], len(kv[0])))[0][0]
    return next(s.title for s in group if _title_key(s.title) == best)[:255]


# ── Recalcularea ──────────────────────────────────────────────────────────────

@dataclass
class ConsolidationStats:
    sightings: int = 0
    candidates: int = 0
    created: int = 0
    removed: int = 0
    proposed: int = 0
    maybe_existing: int = 0
    existing: int = 0
    below_threshold: int = 0
    conflicts: int = 0

    def as_dict(self):
        return asdict(self)


class _OwnIndex:
    """Produsele proprii pe brand: coduri normalizate și obiectele pentru scorul de potrivire."""

    def __init__(self, alias_map: dict[str, int], match_review: float = MATCH_REVIEW):
        self.match_review = match_review
        own_codes = [c for (c,) in db.session.query(Competitor.internal_code).filter_by(source_type="own")]
        self.codes: dict[int, dict[str, CompetitorProduct]] = defaultdict(dict)
        self.products: dict[int, list[CompetitorProduct]] = defaultdict(list)
        for product in CompetitorProduct.query.filter(CompetitorProduct.cod_competitor.in_(own_codes)):
            brand_id = alias_map.get(canonical_brand(product.brand))
            if brand_id is None:
                continue
            self.products[brand_id].append(product)
            for code in (normalize_sku(product.sku or ""), model_code_for(None, None, product.title, product.brand)):
                if code:
                    self.codes[brand_id].setdefault(code, product)
        own_ids = {p.id for products in self.products.values() for p in products}
        # produsele externe asociate confirmat cu un produs propriu
        self.associated = set()
        for left, right in db.session.query(ProductAssociation.product_id, ProductAssociation.associated_id):
            if left in own_ids:
                self.associated.add(right)
            if right in own_ids:
                self.associated.add(left)

    def check(self, brand_id: int, group: list[SightingView]):
        """Întoarce (stare, produs propriu, scor, motiv) sau None dacă produsul lipsește la noi."""
        codes = self.codes.get(brand_id, {})
        for s in group:
            for code in (normalize_sku(s.mpn or ""), s.model_code):
                if code and code in codes:
                    return CANDIDATE_EXISTING, codes[code], 1.0, f"cod identic {code}"[:120]
        if any(s.product_id in self.associated for s in group):
            return CANDIDATE_EXISTING, None, 1.0, "asociere confirmată"
        best = (0.0, None, "")
        representatives = [db.session.get(CompetitorProduct, s.product_id) for s in group[:3] if s.product_id]
        for source in filter(None, representatives):
            for own in self.products.get(brand_id, []):
                match = score_pair(source, own)
                if match.score > best[0]:
                    best = (match.score, own, "; ".join(match.reasons)[:120])
        if best[0] >= self.match_review:
            return CANDIDATE_MAYBE_EXISTING, best[1], best[0], best[2]
        return None


def _sighting_views(category_id: int, brand_id: int, approved: set[int]) -> list[SightingView]:
    rows = (
        db.session.query(DiscoverySighting, CompetitorProduct.title, CompetitorProduct.pret)
        .join(CompetitorProduct, CompetitorProduct.id == DiscoverySighting.product_id)
        .filter(DiscoverySighting.category_id == category_id, DiscoverySighting.brand_id == brand_id)
    )
    return [
        SightingView(id=s.id, site=s.competitor_id, title=title or "", gtin=s.gtin, mpn=s.mpn,
                     model_code=s.model_code, price=price, seen_at=s.last_seen_at, product_id=s.product_id)
        for s, title, price in rows if s.competitor_id in approved
    ]


def _sites_per_category(approved: set[int]) -> dict[int, int]:
    counts = defaultdict(set)
    for page in CategoryTargetPage.query.filter_by(is_active=True):
        if page.competitor_id in approved:
            counts[page.category_id].add(page.competitor_id)
    return {category_id: len(sites) for category_id, sites in counts.items()}


def _match_existing(group, key, category_id, brand_id, by_sighting, by_key):
    previous = Counter(by_sighting[s.id] for s in group if s.id in by_sighting)
    if previous:
        return previous.most_common(1)[0][0]
    return by_key.get((category_id, brand_id) + key)


def _apply_group(candidate: DiscoveredCandidate, group, key, sites_in_category, own_check, usage_min):
    prices = sorted(s.price for s in group if s.price)
    seen = [s.seen_at for s in group if s.seen_at]
    candidate.key_type, candidate.key_value = key
    candidate.title = representative_title(group)
    candidate.model_code = Counter(s.model_code for s in group if s.model_code).most_common(1)[0][0] \
        if any(s.model_code for s in group) else None
    candidate.mpn = next((s.mpn for s in group if s.mpn), None)
    gtins = {s.gtin for s in group if s.gtin}
    candidate.gtin = next(iter(gtins)) if len(gtins) == 1 else None
    candidate.usage = len({s.site for s in group})
    candidate.sites_in_category = sites_in_category
    candidate.price_min = prices[0] if prices else None
    candidate.price_median = statistics.median(prices) if prices else None
    candidate.price_max = prices[-1] if prices else None
    candidate.first_seen_at = min(seen) if seen else None
    candidate.last_seen_at = max(seen) if seen else None
    candidate.own_product_id = candidate.own_match_score = candidate.own_match_reason = None
    if len(gtins) > 1:
        candidate.auto_status = CANDIDATE_CONFLICT
    elif own_check:
        candidate.auto_status, own, candidate.own_match_score, candidate.own_match_reason = own_check
        candidate.own_product_id = own.id if own else None
    else:
        candidate.auto_status = CANDIDATE_PROPOSED if candidate.usage >= usage_min else CANDIDATE_BELOW_THRESHOLD
    if candidate.decision == DECISION_POSTPONED:
        candidate.decision = None  # amânat: reapare la recalculare


def consolidate(usage_min: int | None = None) -> ConsolidationStats:
    """Recalculează toți candidații din aparițiile existente. Nu face cereri de rețea."""
    stats = ConsolidationStats()
    usage_min = usage_min if usage_min is not None else settings_service.get("discovery.usage_min")
    title_min = settings_service.get("candidates.title_similarity_min")
    approved = approved_competitor_ids()
    sites_per_category = _sites_per_category(approved)
    own = _OwnIndex(confirmed_alias_map(), settings_service.get("candidates.match_review"))
    by_sighting = {link.sighting_id: link.candidate_id for link in CandidateSighting.query.all()}
    candidates = {c.id: c for c in DiscoveredCandidate.query.all()}
    by_key = {(c.category_id, c.brand_id, c.key_type, c.key_value): c.id for c in candidates.values()}
    pairs = BrandCategory.query.filter_by(status=PAIR_ACTIVE).all()
    kept, links, used_keys = set(), [], set()
    try:
        for pair in pairs:
            views = _sighting_views(pair.category_id, pair.brand_id, approved)
            stats.sightings += len(views)
            for group in group_sightings(views, title_min):
                key = candidate_key(group)
                if (pair.category_id, pair.brand_id) + key in used_keys:
                    # același cod pe două produse diferite (alt titlu sau același site): cheie pe produs
                    key = ("produs", str(min(sv.product_id or sv.id for sv in group)))
                used_keys.add((pair.category_id, pair.brand_id) + key)
                candidate_id = _match_existing(group, key, pair.category_id, pair.brand_id, by_sighting, by_key)
                candidate = candidates.get(candidate_id) if candidate_id else None
                if candidate is None or candidate.id in kept:
                    candidate = DiscoveredCandidate(category_id=pair.category_id, brand_id=pair.brand_id,
                                                    key_type=key[0], key_value=key[1], title="")
                    db.session.add(candidate)
                    stats.created += 1
                clash = by_key.get((pair.category_id, pair.brand_id) + key)
                if clash and clash != candidate.id and clash not in kept and clash in candidates:
                    # cheia e ocupată de un candidat vechi care nu mai are apariții: cel vechi dispare
                    db.session.delete(candidates.pop(clash))
                    db.session.flush()
                _apply_group(candidate, group, key, sites_per_category.get(pair.category_id, 0),
                             own.check(pair.brand_id, group), usage_min)
                db.session.flush()
                by_key[(pair.category_id, pair.brand_id) + key] = candidate.id
                kept.add(candidate.id)
                links.extend((candidate.id, s.id) for s in group)
                stats.candidates += 1
        CandidateSighting.query.delete()
        for candidate_id, sighting_id in links:
            db.session.add(CandidateSighting(candidate_id=candidate_id, sighting_id=sighting_id))
        for candidate in list(candidates.values()):
            if candidate.id not in kept and candidate.decision not in (DECISION_REJECTED, DECISION_APPROVED,
                                                                       DECISION_EXPORTED):
                db.session.delete(candidate)
                stats.removed += 1
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    counts = Counter(c.auto_status for c in DiscoveredCandidate.query.filter(DiscoveredCandidate.id.in_(kept)))
    stats.proposed, stats.maybe_existing = counts[CANDIDATE_PROPOSED], counts[CANDIDATE_MAYBE_EXISTING]
    stats.existing, stats.below_threshold = counts[CANDIDATE_EXISTING], counts[CANDIDATE_BELOW_THRESHOLD]
    stats.conflicts = counts[CANDIDATE_CONFLICT]
    return stats


# ── Revizuirea (E5) ───────────────────────────────────────────────────────────

def decide(candidate_ids, decision: str, note: str = "", user: str | None = None) -> int:
    """Aprobă, respinge sau amână în lot. Se aprobă doar candidații propuși sau posibil existenți."""
    if decision not in DECISIONS:
        raise CatalogError("Decizie necunoscută.")
    ids = [int(i) for i in candidate_ids if str(i).isdigit()]
    if not ids:
        raise CatalogError("Bifează cel puțin un candidat.")
    changed = 0
    for candidate in DiscoveredCandidate.query.filter(DiscoveredCandidate.id.in_(ids)):
        if candidate.decision == DECISION_EXPORTED:
            continue
        if decision == DECISION_APPROVED and candidate.auto_status not in REVIEWABLE:
            continue
        candidate.decision = decision
        candidate.decision_note = (note or "").strip()[:255] or None
        candidate.decided_by, candidate.decided_at = user, datetime.utcnow()
        changed += 1
    db.session.commit()
    return changed


def reopen(candidate_id: int) -> DiscoveredCandidate:
    candidate = db.session.get(DiscoveredCandidate, candidate_id)
    if candidate is None:
        raise CatalogError("Candidat inexistent.")
    if candidate.decision == DECISION_EXPORTED:
        raise CatalogError("Un candidat exportat nu se mai redeschide.")
    candidate.decision = candidate.decision_note = candidate.decided_by = candidate.decided_at = None
    db.session.commit()
    return candidate


def _sort_key(candidate: DiscoveredCandidate, n_own: dict, now: datetime):
    stale = bool(candidate.last_seen_at and (now - candidate.last_seen_at).days > STALE_DAYS)
    return (-candidate.usage, -candidate.coverage, stale, -(candidate.last_seen_at or datetime.min).timestamp(),
            -n_own.get((candidate.brand_id, candidate.category_id), 0), candidate.title)


def review_list(status: str = "de revizuit", category_id: int | None = None, brand_id: int | None = None,
                limit: int = 300) -> list[DiscoveredCandidate]:
    query = DiscoveredCandidate.query
    if category_id:
        query = query.filter_by(category_id=category_id)
    if brand_id:
        query = query.filter_by(brand_id=brand_id)
    if status == "de revizuit":
        query = query.filter(DiscoveredCandidate.decision.is_(None), DiscoveredCandidate.auto_status.in_(REVIEWABLE))
    elif status in DECISIONS or status == DECISION_EXPORTED:
        query = query.filter_by(decision=status)
    elif status != "toate":
        query = query.filter(DiscoveredCandidate.decision.is_(None), DiscoveredCandidate.auto_status == status)
    n_own = {(p.brand_id, p.category_id): p.n_own for p in BrandCategory.query.all()}
    now = datetime.utcnow()
    return sorted(query.all(), key=lambda c: _sort_key(c, n_own, now))[:limit]


def candidate_sightings(candidate_ids) -> dict[int, list[DiscoverySighting]]:
    result = defaultdict(list)
    if not candidate_ids:
        return result
    rows = (
        db.session.query(CandidateSighting.candidate_id, DiscoverySighting)
        .join(DiscoverySighting, DiscoverySighting.id == CandidateSighting.sighting_id)
        .filter(CandidateSighting.candidate_id.in_(list(candidate_ids)))
    )
    for candidate_id, sighting in rows:
        result[candidate_id].append(sighting)
    return result


def status_counts() -> dict[str, int]:
    counts = Counter()
    for candidate in DiscoveredCandidate.query.all():
        counts[candidate.status] += 1
    counts["de revizuit"] = sum(1 for c in DiscoveredCandidate.query.filter(DiscoveredCandidate.decision.is_(None))
                                if c.auto_status in REVIEWABLE)
    return dict(counts)


def review_filters() -> dict:
    return {
        "categories": OwnCategory.query.order_by(OwnCategory.path).all(),
        "brands": Brand.query.order_by(Brand.name).all(),
        "statuses": ["de revizuit", CANDIDATE_PROPOSED, CANDIDATE_MAYBE_EXISTING, CANDIDATE_BELOW_THRESHOLD,
                     CANDIDATE_EXISTING, CANDIDATE_CONFLICT, DECISION_APPROVED, DECISION_POSTPONED, DECISION_REJECTED,
                     DECISION_EXPORTED, "toate"],
    }
