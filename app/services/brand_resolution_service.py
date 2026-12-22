"""Etapa B1: brandul corect al unui produs (funcții pure, fără bază de date).

Ordinea surselor la scanare (strategie §3.4):

1. ``brand`` din datele structurate (JSON-LD / microdata);
2. un brand din dicționar găsit în titlu;
3. selectorul de brand configurat.

O valoare care e de fapt numele site-ului se respinge. După o scanare, o valoare **fixă pe tot
site-ul** (aceeași la aproape toate produsele, absentă din majoritatea titlurilor, iar în multe titluri apare
alt brand din dicționar) se înlocuiește cu brandul din titlu sau se golește. Analiza datelor: docs/project/Analiza_date_existente_2026-12-22.md D2.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field


_LEGAL_SUFFIX = re.compile(r"(?:\s+(?:SRL|SA|SPA|S P A|GMBH|A/S|A S|LTD|INC))+$")
_NON_BRAND_CHARS = re.compile(r"[^A-Z0-9&+\-/ ]+")
_NON_TOKEN_CHARS = re.compile(r"[^A-Z0-9&+\-]+")
_SPACES = re.compile(r"\s+")
_DOMAIN_SUFFIX = re.compile(r"\.(?:ro|com|eu|net|org|shop|store|md|info|biz)$", re.IGNORECASE)
_IGNORED_BRANDS = {"NA", "N/A", "NONE", "NULL", "FARA BRAND", "GENERIC", "NO NAME", "NONAME", "-"}

SITE_NAME_MIN_LEN = 5
FIXED_MIN_PRODUCTS = 10  # sub acest număr de produse nu se decide „valoare fixă”
FIXED_MIN_SHARE = 0.9  # valoarea dominantă acoperă cel puțin 90% din produsele sursei
FIXED_MAX_TITLE_SHARE = 0.5  # ...dar apare în mai puțin de jumătate din titlurile lor
FIXED_MIN_CONFLICT = 0.2  # ...și cel puțin 20% dintre ele au în titlu alt brand din dicționar

SOURCE_STRUCTURED = "date-structurate"
SOURCE_TITLE = "titlu"
SOURCE_SELECTOR = "selector"


def _ascii_upper(text) -> str:
    norm = unicodedata.normalize("NFKD", str(text))
    return "".join(ch for ch in norm if not unicodedata.combining(ch)).upper()


def canonical_brand(text) -> str | None:
    """Forma canonică: majuscule, fără diacritice, fără sufixe juridice, spații comprimate."""
    if not text:
        return None
    norm = _ascii_upper(text).replace(".", " ")
    norm = _SPACES.sub(" ", _NON_BRAND_CHARS.sub(" ", norm)).strip(" -/")
    norm = _LEGAL_SUFFIX.sub("", norm).strip(" -/")
    if not norm or norm in _IGNORED_BRANDS:
        return None
    return norm[:120]


def _compact(text: str) -> str:
    return re.sub(r"[^A-Z0-9]+", "", text)


def title_tokens(title) -> list[str]:
    return [token.strip("-") for token in _NON_TOKEN_CHARS.sub(" ", _ascii_upper(title or "")).split()
            if token.strip("-")]


def _contains_tokens(tokens: list[str], needle: list[str]) -> bool:
    width = len(needle)
    return bool(width) and any(tokens[i:i + width] == needle for i in range(len(tokens) - width + 1))


def title_contains_brand(title, brand) -> bool:
    canon = canonical_brand(brand)
    return bool(canon) and _contains_tokens(title_tokens(title), title_tokens(canon))


# ── Numele site-ului ──────────────────────────────────────────────────────────

def site_name_keys(host: str | None, display_name: str | None = None) -> set[str]:
    """Formele compacte ale numelui site-ului: „magazinuldepompe.ro” → {"MAGAZINULDEPOMPE"}."""
    keys = set()
    labels = [label for label in (host or "").lower().split(".") if label and label != "www"]
    if labels:
        keys.add(_compact(_ascii_upper(labels[0])))
    if display_name:
        keys.add(_compact(_ascii_upper(_DOMAIN_SUFFIX.sub("", display_name.strip()))))
    return {key for key in keys if len(key) >= SITE_NAME_MIN_LEN}


def is_site_name(value, keys: set[str]) -> bool:
    """Valoarea este numele site-ului sau îl conține („MAGAZINUL DE POMPE”, „Magazinuldepompe.ro”)."""
    canon = canonical_brand(value)
    if not canon or not keys:
        return False
    compact = _compact(canon)
    return any(key in compact for key in keys)


# ── Dicționarul aplicat pe titlu ──────────────────────────────────────────────

class TitleBrandLookup:
    """Caută în titlu un alias confirmat; la mai multe potriviri câștigă cea mai lungă."""

    def __init__(self, alias_to_brand: dict[str, str] | None = None):
        self._by_first: dict[str, list[tuple[list[str], str]]] = {}
        for alias, brand in (alias_to_brand or {}).items():
            tokens = title_tokens(alias)
            if tokens and len(_compact("".join(tokens))) >= 2:
                self._by_first.setdefault(tokens[0], []).append((tokens, brand))
        for entries in self._by_first.values():
            entries.sort(key=lambda entry: -len(entry[0]))

    def __bool__(self):
        return bool(self._by_first)

    def is_known(self, value) -> bool:
        """Valoarea este exact un alias confirmat (un brand real, chiar dacă seamănă cu numele site-ului)."""
        tokens = title_tokens(canonical_brand(value) or "")
        return bool(tokens) and any(alias == tokens for alias, _ in self._by_first.get(tokens[0], ()))

    def find(self, title) -> str | None:
        tokens = title_tokens(title)
        best = None
        for start, token in enumerate(tokens):
            for alias_tokens, brand in self._by_first.get(token, ()):
                if tokens[start:start + len(alias_tokens)] == alias_tokens:
                    if best is None or len(alias_tokens) > best[0]:
                        best = (len(alias_tokens), brand)
                    break
        return best[1] if best else None


@dataclass
class BrandContext:
    """Ce știe scanarea despre sursă: numele site-ului și dicționarul de branduri."""

    site_keys: set[str] = field(default_factory=set)
    lookup: TitleBrandLookup = field(default_factory=TitleBrandLookup)


def _clean(value) -> str | None:
    text = _SPACES.sub(" ", str(value or "")).strip()
    return text[:120] or None


def _is_unknown_site_name(value, context: BrandContext) -> bool:
    return is_site_name(value, context.site_keys) and not context.lookup.is_known(value)


def resolve_brand(structured_brand, selector_brand, title, context: BrandContext | None = None):
    """Întoarce ``(brand, sursa)``; ``(None, None)`` dacă nicio sursă nu e de încredere."""
    context = context or BrandContext()

    def usable(value):
        return canonical_brand(value) is not None and not _is_unknown_site_name(value, context)

    if usable(structured_brand):
        return _clean(structured_brand), SOURCE_STRUCTURED
    from_title = context.lookup.find(title) if context.lookup else None
    if from_title:
        return from_title, SOURCE_TITLE
    if usable(selector_brand):
        return _clean(selector_brand), SOURCE_SELECTOR
    return None, None


# ── Corecția după scanare (pe produsele unei surse) ───────────────────────────

@dataclass
class BrandRepairPlan:
    total: int = 0
    dominant: str | None = None
    dominant_share: float = 0.0
    dominant_in_titles: float = 0.0
    dominant_conflicts: float = 0.0
    fixed_value: bool = False
    site_name_hits: int = 0
    changes: list = field(default_factory=list)  # (product_id, brand_vechi, brand_nou)

    @property
    def cleared(self) -> int:
        return sum(1 for _, _, new in self.changes if not new)


def plan_brand_repair(products, context: BrandContext) -> BrandRepairPlan:
    """``products``: (id, brand, title). Nu modifică nimic; întoarce schimbările propuse."""
    rows = [(pid, brand, title, canonical_brand(brand)) for pid, brand, title in products]
    plan = BrandRepairPlan(total=len(rows))
    counts = Counter(canon for *_, canon in rows if canon)
    if counts:
        plan.dominant, dominant_count = counts.most_common(1)[0]
        plan.dominant_share = dominant_count / len(rows)
        dominant_titles = [title for _, _, title, canon in rows if canon == plan.dominant]
        in_titles = sum(1 for title in dominant_titles if title_contains_brand(title, plan.dominant))
        conflicts = sum(1 for title in dominant_titles
                        if canonical_brand(context.lookup.find(title)) not in (None, plan.dominant))
        plan.dominant_in_titles = in_titles / dominant_count
        plan.dominant_conflicts = conflicts / dominant_count
        # Un site cu un singur brand și titluri fără brand nu e „valoare fixă”: e nevoie de dovada
        # că alte branduri din dicționar apar în titluri.
        plan.fixed_value = (
            len(rows) >= FIXED_MIN_PRODUCTS
            and plan.dominant_share >= FIXED_MIN_SHARE
            and plan.dominant_in_titles < FIXED_MAX_TITLE_SHARE
            and plan.dominant_conflicts >= FIXED_MIN_CONFLICT
        )

    for pid, brand, title, canon in rows:
        new = brand
        if canon and _is_unknown_site_name(brand, context):
            plan.site_name_hits += 1
            new = context.lookup.find(title)
        elif plan.fixed_value and canon == plan.dominant and not title_contains_brand(title, canon):
            new = context.lookup.find(title)
        elif not canon:
            new = context.lookup.find(title) or brand
        if canonical_brand(new) != canon:
            plan.changes.append((pid, brand, new))
    return plan
