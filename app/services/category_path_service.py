"""Calea de categorie a unui produs scanat, din breadcrumb.

Site-urile din domeniu își arată categoria produsului în breadcrumb: în datele
structurate (JSON-LD / microdata `BreadcrumbList`, generate de WooCommerce, Yoast,
Rank Math etc.) sau în HTML (`nav.woocommerce-breadcrumb`, `.breadcrumb` ...).
Modulul transformă breadcrumb-ul într-o cale de forma „Părinte > Copil”, fără
nivelul de start („Acasă”, „Magazin”) și fără numele produsului.

Funcțiile sunt pure (fără rețea și fără bază de date), ca să poată fi testate
cu HTML sintetic.
"""

import re
import unicodedata

from soupsieve import SelectorSyntaxError

CATEGORY_PATH_SEPARATOR = " > "
# Limita coloanei `competitor_products.categorie` (String(120)).
CATEGORY_PATH_MAX_LEN = 120
_TRUNCATION_PREFIX = "… > "

# Primul nivel al breadcrumb-ului care nu este o categorie (comparat fără diacritice).
_ROOT_CRUMBS = {
    "acasa", "home", "prima pagina", "pagina principala", "start",
    "magazin", "shop", "produse", "products", "toate produsele", "catalog",
}

_HTML_BREADCRUMB_SELECTORS = (
    "nav.woocommerce-breadcrumb",
    ".rank-math-breadcrumb",
    "#breadcrumbs",
    ".yoast-breadcrumbs",
    "[itemtype*='BreadcrumbList']",
    "nav[aria-label*='breadcrumb' i]",
    "ol.breadcrumb",
    ".breadcrumb",
    ".breadcrumbs",
)

_TEXT_SEPARATORS = re.compile(r"\s*[/»›>|→]\s*")


def _fold(text):
    """Text pentru comparare: fără diacritice, litere mici, spații comprimate."""
    norm = unicodedata.normalize("NFKD", str(text or ""))
    norm = "".join(ch for ch in norm if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", norm).strip().lower()


def _clean_name(text):
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _is_breadcrumb_list(item):
    typ = item.get("@type", "")
    if isinstance(typ, list):
        typ = " ".join(typ)
    return "breadcrumblist" in str(typ).lower()


def _crumb(element, index):
    """`(poziție, nume)` pentru un `ListItem`, sau None dacă nu are nume."""
    if not isinstance(element, dict):
        return None
    name = element.get("name")
    inner = element.get("item")
    if not name and isinstance(inner, dict):
        name = inner.get("name")
    if not name:
        return None
    try:
        order = float(element.get("position", index))
    except (TypeError, ValueError):
        order = float(index)
    return order, _clean_name(name)


def _flatten_graph(items):
    """Obiectele de pe primul nivel, plus cele din `@graph` (Yoast, Rank Math)."""
    flat = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        flat.append(item)
        graph = item.get("@graph")
        if isinstance(graph, list):
            flat.extend(node for node in graph if isinstance(node, dict))
    return flat


def breadcrumb_from_items(items):
    """Numele din elementele `BreadcrumbList` extrase de extruct (uniform=True).

    Primește lista de obiecte JSON-LD / microdata ale paginii și întoarce numele
    nivelurilor primului `BreadcrumbList` care are nume, în ordinea `position`.
    """
    for item in _flatten_graph(items):
        if not _is_breadcrumb_list(item):
            continue
        elements = item.get("itemListElement") or []
        if isinstance(elements, dict):
            elements = [elements]
        crumbs = [c for c in (_crumb(el, i) for i, el in enumerate(elements)) if c]
        crumbs.sort(key=lambda pair: pair[0])
        names = [name for _, name in crumbs if name]
        if names:
            return names
    return []


def _names_from_node(node):
    items = node.select("li")
    if items:
        return [_clean_name(li.get_text(" ", strip=True)) for li in items]
    links = node.select("a")
    if links:
        # WooCommerce: nivelurile sunt link-uri, produsul curent e text simplu.
        return [_clean_name(a.get_text(" ", strip=True)) for a in links]
    text = node.get_text(" ", strip=True)
    return [_clean_name(part) for part in _TEXT_SEPARATORS.split(text)]


def breadcrumb_from_html(soup):
    """Numele nivelurilor din primul breadcrumb HTML recunoscut în pagină."""
    if soup is None:
        return []
    for selector in _HTML_BREADCRUMB_SELECTORS:
        try:
            node = soup.select_one(selector)
        except SelectorSyntaxError:
            continue
        if node is None:
            continue
        names = [n for n in _names_from_node(node) if n and not _TEXT_SEPARATORS.fullmatch(n)]
        if names:
            return names
    return []


def _is_product_crumb(last, title):
    """Ultimul nivel este produsul curent (eventual titlul cu sufixul site-ului)?

    Prefixul trebuie să acopere cel puțin 60% din textul mai lung, ca o categorie
    al cărei nume apare la începutul titlului („Pompe de suprafață” față de
    „Pompe de suprafață IBO MH 1300 Inox ...”) să nu fie luată drept produs.
    """
    if last == title:
        return True
    shorter, longer = sorted((last, title), key=len)
    return longer.startswith(shorter) and len(shorter) >= 0.6 * len(longer)


def clean_breadcrumb(names, product_title=None):
    """Scoate nivelul de start, produsul curent și repetițiile consecutive."""
    cleaned = [_clean_name(n) for n in (names or []) if _clean_name(n)]
    while cleaned and _fold(cleaned[0]) in _ROOT_CRUMBS:
        cleaned.pop(0)
    title = _fold(product_title)
    if cleaned and title and _is_product_crumb(_fold(cleaned[-1]), title):
        cleaned.pop()
    result = []
    for name in cleaned:
        if not result or _fold(result[-1]) != _fold(name):
            result.append(name)
    return result


def format_category_path(names, max_len=CATEGORY_PATH_MAX_LEN):
    """„A > B > C”; dacă depășește limita, păstrează nivelurile de la coadă."""
    names = [n for n in (names or []) if n]
    if not names:
        return None
    path = CATEGORY_PATH_SEPARATOR.join(names)
    if len(path) <= max_len:
        return path
    kept = []
    for name in reversed(names):
        candidate = _TRUNCATION_PREFIX + CATEGORY_PATH_SEPARATOR.join([name] + kept)
        if len(candidate) > max_len:
            break
        kept.insert(0, name)
    if not kept:
        return names[-1][:max_len]
    return _TRUNCATION_PREFIX + CATEGORY_PATH_SEPARATOR.join(kept)


def resolve_category(structured=None, soup=None, product_title=None):
    """Categoria produsului, fără selector configurat.

    Ordinea: breadcrumb din date structurate → breadcrumb HTML → câmpul
    `category` al produsului din date structurate.
    Întoarce `(cale_sau_None, sursa)`; sursa este `breadcrumb-structurat`,
    `breadcrumb-html`, `categorie-produs` sau `None`.
    """
    structured = structured or {}
    names = clean_breadcrumb(structured.get("breadcrumb") or [], product_title)
    if names:
        return format_category_path(names), "breadcrumb-structurat"
    names = clean_breadcrumb(breadcrumb_from_html(soup), product_title)
    if names:
        return format_category_path(names), "breadcrumb-html"
    raw = structured.get("categorie")
    if raw:
        parts = [p for p in _TEXT_SEPARATORS.split(str(raw)) if p.strip()]
        names = clean_breadcrumb(parts, product_title)
        if names:
            return format_category_path(names), "categorie-produs"
    return None, None
