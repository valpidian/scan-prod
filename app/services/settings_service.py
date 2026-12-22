"""Setările aplicației: valori implicite, tipuri, validare, citire cu revenire la implicit.

Fiecare setare are o cheie „grup.nume”. Valorile lipsă din bază întorc implicitul, deci aplicația
funcționează și înainte de prima salvare. Cheile ``secret`` nu se afișează și nu se trimit prin MCP.
"""
from __future__ import annotations

import ipaddress
from dataclasses import dataclass

from app.extensions import db
from app.models.app_setting import AppSetting

MCP_SCOPES = ("citire", "operare", "complet")


@dataclass(frozen=True)
class SettingDef:
    key: str
    kind: str  # bool | int | float | str | choice | text | secret
    default: object
    label: str
    help: str = ""
    group: str = ""
    choices: tuple = ()
    minimum: float | None = None
    maximum: float | None = None
    mcp_editable: bool = True  # setările MCP nu se pot schimba prin MCP


DEFINITIONS = [
    SettingDef("mcp.enabled", "bool", False, "Server MCP activ",
               "Oprit = /mcp refuză orice cerere, oricare ar fi agentul.", "mcp", mcp_editable=False),
    SettingDef("mcp.allowed_ips", "text", "", "IP-uri permise",
               "Separate prin virgulă; acceptă rețele (192.168.1.0/24). Gol = orice IP cu token valid.", "mcp",
               mcp_editable=False),
    SettingDef("mcp.allowed_origins", "text", "", "Origini web permise",
               "Pentru clienți din browser (antetul Origin). Gol = sunt refuzate cererile cu Origin.", "mcp",
               mcp_editable=False),
    SettingDef("web.public_url", "text", "", "Adresa publică (domeniul)",
               "De ex. https://scan.domeniu.ro. Apare în instrucțiunile de conectare MCP și în legăturile "
               "trimise în afară. Gol = PUBLIC_URL din mediu sau adresa cu care e deschisă pagina.", "web",
               mcp_editable=False),
    SettingDef("discovery.usage_min", "int", 2, "Uzanță minimă (N)",
               "Pe câte site-uri aprobate trebuie să apară un produs ca să fie propus.", "discovery",
               minimum=1, maximum=20),
    SettingDef("discovery.default_delay", "float", 1.0, "Pauză implicită între cereri (s)",
               "Când auditul sursei nu stabilește alta.", "discovery", minimum=0, maximum=60),
    SettingDef("discovery.default_max_requests", "int", 300, "Volum maxim implicit pe site și rulare",
               "Când auditul sursei nu stabilește altul.", "discovery", minimum=10, maximum=20000),
    SettingDef("discovery.max_listing_pages", "int", 20, "Pagini de listare pe pagină-țintă",
               "Câte pagini de paginare se urmează.", "discovery", minimum=1, maximum=200),
    SettingDef("catalog.alias_propose_min", "float", 0.92, "Similaritate minimă pentru alias propus", "",
               "catalog", minimum=0.5, maximum=1.0),
    SettingDef("catalog.title_proposal_min", "int", 3, "Titluri proprii minime pentru brand propus", "",
               "catalog", minimum=1, maximum=1000),
    SettingDef("candidates.title_similarity_min", "float", 0.72, "Similaritate titlu la același cod de model",
               "Gruparea K3.", "candidates", minimum=0.3, maximum=1.0),
    SettingDef("candidates.match_review", "float", 0.60, "Scor minim pentru „posibil existent”", "",
               "candidates", minimum=0.1, maximum=1.0),
]
BY_KEY = {d.key: d for d in DEFINITIONS}
GROUPS = {"mcp": "Server MCP", "web": "Domeniu și server web", "discovery": "Descoperire", "catalog": "Branduri și categorii",
          "candidates": "Candidați"}

_table_ready = False


class SettingsError(ValueError):
    """Valoare invalidă; mesajul e afișabil."""


def _ready() -> bool:
    # Se reține doar rezultatul pozitiv: o inspecție a schemei pe fiecare citire ar fi costisitoare.
    global _table_ready
    if not _table_ready:
        _table_ready = db.inspect(db.engine).has_table("app_settings")
    return _table_ready


def _parse(definition: SettingDef, raw):
    if raw is None:
        return definition.default
    kind = definition.kind
    if kind == "bool":
        return str(raw).strip().lower() in {"1", "true", "da", "on", "yes"}
    if kind in ("int", "float"):
        number = (int if kind == "int" else float)(raw)
        return number
    return str(raw)


def get(key: str):
    definition = BY_KEY[key]
    if not _ready():
        return definition.default
    row = db.session.get(AppSetting, key)
    try:
        return _parse(definition, row.value if row else None)
    except (TypeError, ValueError):
        return definition.default


def validate(key: str, value):
    definition = BY_KEY.get(key)
    if definition is None:
        raise SettingsError(f"Setare necunoscută: {key}.")
    if definition.kind == "bool":
        return "1" if _parse(definition, value) else "0"
    if definition.kind in ("int", "float"):
        try:
            number = (int if definition.kind == "int" else float)(str(value).strip().replace(",", "."))
        except (TypeError, ValueError):
            raise SettingsError(f"{definition.label}: trebuie să fie un număr.") from None
        if definition.minimum is not None and number < definition.minimum or \
                definition.maximum is not None and number > definition.maximum:
            raise SettingsError(f"{definition.label}: între {definition.minimum} și {definition.maximum}.")
        return str(number)
    if definition.kind == "choice" and value not in definition.choices:
        raise SettingsError(f"{definition.label}: una dintre {', '.join(definition.choices)}.")
    text = str(value or "").strip()
    if key == "mcp.allowed_ips":
        parse_networks(text)
    if key == "web.public_url":
        text = normalize_public_url(text)
    return text


def set_many(values: dict, user: str | None = None, via_mcp: bool = False) -> list[str]:
    """Validează tot înainte de a salva ceva. Întoarce cheile schimbate."""
    clean = {}
    for key, value in values.items():
        definition = BY_KEY.get(key)
        if definition is None:
            raise SettingsError(f"Setare necunoscută: {key}.")
        if via_mcp and not definition.mcp_editable:
            raise SettingsError(f"{key} nu se poate schimba prin MCP.")
        clean[key] = validate(key, value) if definition.kind != "secret" else str(value or "")
    for key, value in clean.items():
        row = db.session.get(AppSetting, key) or AppSetting(key=key)
        row.value, row.updated_by = value, user
        db.session.add(row)
    db.session.commit()
    return sorted(clean)


def public_values() -> list[dict]:
    """Setările afișabile, pe grupuri; secretele nu apar."""
    return [
        {"key": d.key, "label": d.label, "help": d.help, "kind": d.kind, "group": d.group,
         "choices": list(d.choices), "value": get(d.key), "default": d.default, "mcp_editable": d.mcp_editable}
        for d in DEFINITIONS if d.kind != "secret"
    ]


def parse_networks(text: str):
    networks = []
    for part in (text or "").split(","):
        part = part.strip()
        if not part:
            continue
        try:
            networks.append(ipaddress.ip_network(part, strict=False))
        except ValueError:
            raise SettingsError(f"IP sau rețea invalidă: {part}.") from None
    return networks


def ip_allowed(ip: str | None) -> bool:
    networks = parse_networks(get("mcp.allowed_ips"))
    if not networks:
        return True
    try:
        address = ipaddress.ip_address((ip or "").strip())
    except ValueError:
        return False
    return any(address in network for network in networks)


def normalize_public_url(text: str) -> str:
    """`https://domeniu.ro` sau `https://domeniu.ro/cale`; fără parametri, fără slash final. Gol rămâne gol."""
    from urllib.parse import urlsplit

    text = (text or "").strip().rstrip("/")
    if not text:
        return ""
    parts = urlsplit(text)
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.query or parts.fragment \
            or parts.username or parts.password:
        raise SettingsError("Adresa publică: de forma https://scan.domeniu.ro (fără parametri).")
    return text


def public_base_url(request=None) -> str:
    """Adresa publică a aplicației: setarea din pagină → PUBLIC_URL din mediu → adresa cererii curente."""
    from flask import current_app, has_request_context
    from flask import request as current_request

    value = get("web.public_url") or (current_app.config.get("PUBLIC_URL") or "")
    if value:
        return value.rstrip("/")
    request = request or (current_request if has_request_context() else None)
    return request.host_url.rstrip("/") if request is not None else ""
