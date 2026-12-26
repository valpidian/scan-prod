"""Câmpurile de produs pentru comparare: monedă, unitate de măsură, disponibilitate, specificații.

Funcții pure (fără rețea, fără bază de date), folosite de scaner. Regula: ce nu se recunoaște sigur rămâne gol,
nu se ghicește. Moneda lipsă înseamnă RON (decizia proprietarului: toate sursele sunt în RON).
"""
import json
import re

MAX_SPEC_ITEMS = 60
MAX_SPEC_NAME = 80
MAX_SPEC_VALUE = 200

AVAILABILITY_STATES = ("in_stock", "out_of_stock", "preorder", "backorder", "discontinued")

# Cod schema.org / text → stare. Se caută în ordinea listei: „out of stock” înainte de „in stock”.
_AVAILABILITY_PATTERNS = (
    ("out_of_stock", ("outofstock", "out of stock", "soldout", "sold out", "stoc epuizat", "epuizat", "indisponibil",
                      "nu este in stoc", "nu e in stoc", "fara stoc", "stoc 0", "unavailable")),
    ("discontinued", ("discontinued", "retras", "intrerupt", "scos din productie")),
    ("preorder", ("preorder", "presale", "pre-order", "precomanda", "pre-comanda")),
    ("backorder", ("backorder", "la comanda", "pe comanda", "stoc suplimentar", "in curand", "la cerere")),
    ("in_stock", ("instock", "in stock", "in stoc", "pe stoc", "disponibil", "stoc disponibil", "available",
                  "limitedavailability")),
)

# Coduri UN/CEFACT (schema.org `unitCode`) și forme din text → denumirea folosită în aplicație.
_UNIT_CODES = {
    "C62": "buc", "H87": "buc", "EA": "buc", "PCE": "buc", "NMB": "buc",
    "MTR": "m", "CMT": "cm", "MMT": "mm", "KMT": "km", "MTK": "m²", "MTQ": "m³", "CMK": "cm²",
    "KGM": "kg", "GRM": "g", "TNE": "t", "LTR": "l", "MLT": "ml",
    "SET": "set", "PR": "pereche", "BX": "cutie", "PK": "pachet", "RO": "rolă", "PA": "pachet",
}
_UNIT_WORDS = {
    "buc": "buc", "bucata": "buc", "bucati": "buc", "piece": "buc", "pcs": "buc", "pc": "buc", "unit": "buc",
    "m": "m", "ml": "ml", "metru": "m", "metri": "m", "cm": "cm", "mm": "mm",
    "mp": "m²", "m2": "m²", "m²": "m²", "mc": "m³", "m3": "m³", "m³": "m³",
    "kg": "kg", "g": "g", "gr": "g", "t": "t", "tona": "t", "l": "l", "litru": "l", "litri": "l", "lt": "l",
    "set": "set", "pereche": "pereche", "perechi": "pereche", "pair": "pereche", "cutie": "cutie", "bax": "cutie",
    "pachet": "pachet", "pack": "pachet", "rola": "rolă", "rolă": "rolă", "sac": "sac", "palet": "palet",
}
_UNIT_AFTER_PRICE = re.compile(r"(?:lei|ron|eur|euro|€)\s*(?:/|per|pe)\s*([a-zA-ZăâîșțĂÂÎȘȚ²³0-9.]{1,10})", re.I)

_CURRENCY_TEXT = (("RON", ("lei", "ron")), ("EUR", ("eur", "€", "euro")), ("USD", ("usd", "$")), ("HUF", ("huf", "ft")))


def _fold(text):
    """Minuscule și fără diacritice, pentru comparații."""
    table = str.maketrans("ăâîșşțţ", "aaisstt")
    return re.sub(r"\s+", " ", str(text).lower().translate(table)).strip()


def normalize_availability(value):
    """Stare de disponibilitate dintr-un URL schema.org sau dintr-un text; None dacă nu se recunoaște."""
    if value is None:
        return None
    if isinstance(value, (list, tuple)):
        value = value[0] if value else None
        if value is None:
            return None
    if str(value) in AVAILABILITY_STATES:
        return str(value)
    text = _fold(str(value).rsplit("/", 1)[-1] if str(value).startswith("http") else value)
    if not text:
        return None
    for state, needles in _AVAILABILITY_PATTERNS:
        if any(needle in text for needle in needles):
            return state
    return None


def normalize_unit(value):
    """Unitate de măsură în forma aplicației (buc, m, kg…); None dacă nu se recunoaște."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if text.upper() in _UNIT_CODES:
        return _UNIT_CODES[text.upper()]
    word = _fold(text).strip(". ")
    return _UNIT_WORDS.get(word)


def unit_from_price_text(text):
    """Unitatea scrisă lângă preț: „12,50 lei/m”, „45 lei / buc”; None dacă lipsește."""
    if not text:
        return None
    match = _UNIT_AFTER_PRICE.search(str(text))
    return normalize_unit(match.group(1)) if match else None


def currency_from_text(text):
    """Moneda dintr-un text de preț („249,99 lei” → RON); None dacă nu se vede."""
    if not text:
        return None
    folded = _fold(text)
    for code, needles in _CURRENCY_TEXT:
        for needle in needles:
            if needle in ("$", "€"):
                if needle in folded:
                    return code
            elif re.search(rf"(?<![a-z]){re.escape(needle)}(?![a-z])", folded):
                return code
    return None


def normalize_currency(value):
    """Cod de monedă de 3 litere (RON, EUR…); „lei” → RON; None dacă nu se recunoaște."""
    if not value:
        return None
    text = str(value).strip()
    named = currency_from_text(text)
    if named:
        return named
    return text.upper() if re.fullmatch(r"[A-Za-z]{3}", text) else None


def clean_specs(items):
    """Dicționar de specificații curățat: nume și valori scurte, fără goluri, cel mult MAX_SPEC_ITEMS."""
    cleaned = {}
    for name, value in (items or {}).items():
        name = re.sub(r"\s+", " ", str(name or "")).strip(" : ")
        value = re.sub(r"\s+", " ", str(value if value is not None else "")).strip()
        if not name or not value or len(name) > MAX_SPEC_NAME:
            continue
        if name not in cleaned:
            cleaned[name] = value[:MAX_SPEC_VALUE]
        if len(cleaned) >= MAX_SPEC_ITEMS:
            break
    return cleaned


def specs_from_structured(properties):
    """`additionalProperty` din JSON-LD/microdata (listă de {name, value, unitText}) → dicționar."""
    if isinstance(properties, dict):
        properties = [properties]
    found = {}
    for prop in properties or []:
        if not isinstance(prop, dict):
            continue
        name = prop.get("name") or prop.get("propertyID")
        value = prop.get("value")
        if isinstance(value, dict):
            value = value.get("value") or value.get("name")
        if value is None or name is None:
            continue
        unit = prop.get("unitText") or prop.get("unitCode")
        text = f"{value} {unit}".strip() if unit and str(unit) not in str(value) else str(value)
        found[str(name)] = text
    return clean_specs(found)


def specs_from_html(element):
    """Rânduri „parametru – valoare” dintr-un container: tabel (th/td sau td/td), listă de definiții sau
    elemente de listă „Parametru: valoare”."""
    if element is None:
        return {}
    found = {}
    for row in element.select("tr"):
        cells = row.find_all(["th", "td"], recursive=False) or row.find_all(["th", "td"])
        if len(cells) >= 2:
            found.setdefault(cells[0].get_text(" ", strip=True), cells[1].get_text(" ", strip=True))
    for term in element.select("dt"):
        definition = term.find_next_sibling("dd")
        if definition is not None:
            found.setdefault(term.get_text(" ", strip=True), definition.get_text(" ", strip=True))
    if not found:
        for item in element.select("li"):
            text = item.get_text(" ", strip=True)
            if ":" in text:
                name, _, value = text.partition(":")
                found.setdefault(name, value)
    return clean_specs(found)


def specs_to_json(specs):
    """JSON de salvat pe produs, sau None dacă nu sunt specificații."""
    specs = clean_specs(specs)
    return json.dumps(specs, ensure_ascii=False) if specs else None
