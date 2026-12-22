"""Logica comuna a asocierii produselor cu ajutorul AI.

Folosita de pagina `/ai/associate/<id>` si de procesarea in masa (`/products/ai-batch`),
ca regulile sa fie aceleasi in ambele fluxuri:

- raspunsul AI este acceptat numai daca ID-urile propuse apartin candidatilor reali;
- pragul de incredere din configurarea de cautare este aplicat;
- erorile interne ale furnizorului AI nu ajung la utilizator;
- confirmarea valideaza din nou ID-urile, nu are incredere in browser.
"""
import logging
import math
from datetime import datetime

from app.extensions import db
from app.models.ai_association_log import AIAssociationLog
from app.models.ai_config import AIConfig, AISecretStorageError
from app.services.ai_service import UnknownProviderError, build_prompt, call_ai, parse_ai_response
from app.services.association_service import find_candidates

logger = logging.getLogger(__name__)

MAX_PROMPT_CHARS = 20000
MAX_TARGET_COMPETITORS = 50
MAX_COMPETITOR_CODE_CHARS = 32
MAX_MATCHED_IDS = 20
MAX_REASON_CHARS = 2000
COMPETITOR_TARGET_COLUMN_CHARS = 200
DEFAULT_MIN_CONFIDENCE = 0.6


class AIAssociationError(Exception):
    """Eroare previzibila, cu cod stabil si mesaj sigur de aratat utilizatorului."""

    def __init__(self, code, message, status=400, **extra):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.extra = extra

    def as_payload(self):
        payload = {"error": self.message, "code": self.code}
        payload.update(self.extra)
        return payload


# ── Normalizarea intrarilor ──────────────────────────────────────────────────

def normalize_target_competitors(value):
    """Lista de coduri de competitori sau None (toti). Respinge orice alt tip."""
    if value is None or value == "" or value == []:
        return None
    if not isinstance(value, (list, tuple)):
        raise AIAssociationError("target_competitors_invalid", "target_competitors trebuie sa fie o lista.")
    if len(value) > MAX_TARGET_COMPETITORS:
        raise AIAssociationError("target_competitors_invalid", "Prea multi competitori selectati.")
    codes = []
    for item in value:
        if not isinstance(item, str):
            raise AIAssociationError("target_competitors_invalid", "Cod de competitor invalid.")
        code = item.strip()
        if not code or len(code) > MAX_COMPETITOR_CODE_CHARS:
            raise AIAssociationError("target_competitors_invalid", "Cod de competitor invalid.")
        if code not in codes:
            codes.append(code)
    return codes or None


def normalize_matched_ids(values):
    """ID-uri intregi pozitive, unice, in ordinea primita."""
    if values is None:
        return []
    if not isinstance(values, (list, tuple)):
        raise AIAssociationError("matched_ids_invalid", "matched_ids trebuie sa fie o lista.")
    ids = []
    for item in values:
        if isinstance(item, bool):
            continue
        text = str(item).strip()
        if not text.isdigit():
            continue
        number = int(text)
        if number > 0 and number not in ids:
            ids.append(number)
    if len(ids) > MAX_MATCHED_IDS:
        raise AIAssociationError("matched_ids_invalid", "Prea multe ID-uri de salvat.")
    return ids


def clean_confidence(value):
    """Increderea ca numar finit in [0, 1]; orice altceva devine 0."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    if not math.isfinite(number):
        return 0.0
    return max(0.0, min(1.0, number))


def _resolve_prompt(prompt_id, custom_prompt):
    """Intoarce (nume_sablon, corp_sablon, prompt_trimis_de_client)."""
    if custom_prompt is not None and not isinstance(custom_prompt, str):
        raise AIAssociationError("prompt_invalid", "Promptul trebuie sa fie text.")
    custom_prompt = (custom_prompt or "").strip() or None
    if custom_prompt and len(custom_prompt) > MAX_PROMPT_CHARS:
        raise AIAssociationError("prompt_too_long", "Promptul este prea lung.", 413)

    prompt_name = None
    template_body = None
    if prompt_id not in (None, "", 0):
        text = str(prompt_id).strip()
        if not text.isdigit():
            raise AIAssociationError("prompt_id_invalid", "Sablon de prompt invalid.")
        from app.models.prompt_template import PromptTemplate

        template = db.session.get(PromptTemplate, int(text))
        if template:
            prompt_name = template.name
            template_body = template.body
    return prompt_name, template_body, custom_prompt


def min_confidence():
    from app.models.search_config import SearchConfig

    value = SearchConfig.get().ai_min_confidence
    return DEFAULT_MIN_CONFIDENCE if value is None else clean_confidence(value)


# ── Jurnal ───────────────────────────────────────────────────────────────────

def _target_column(targets):
    if not targets:
        return None
    return ",".join(targets)[:COMPETITOR_TARGET_COLUMN_CHARS]


def _log_attempt(source, targets, status, *, matched_id=None, confidence=None, reason=None, prompt_name=None):
    db.session.add(AIAssociationLog(
        product_id=source.id,
        competitor_target=_target_column(targets),
        matched_product_id=matched_id,
        status=status,
        confidence=confidence,
        reason=(reason or "")[:MAX_REASON_CHARS] or None,
        prompt_name=prompt_name,
    ))
    db.session.commit()


def latest_log(product_id, status=None):
    query = AIAssociationLog.query.filter_by(product_id=product_id)
    if status:
        query = query.filter_by(status=status)
    return query.order_by(AIAssociationLog.processed_at.desc(), AIAssociationLog.id.desc()).first()


def _targets_from_log(log):
    if not log or not log.competitor_target:
        return None
    codes = [code.strip() for code in log.competitor_target.split(",") if code.strip()]
    return codes or None


# ── Rularea AI ───────────────────────────────────────────────────────────────

def _active_config_and_key():
    config = AIConfig.get_active()
    if not config:
        raise AIAssociationError("ai_not_configured", "AI neconfigurat — adauga API key in Configurare AI")
    try:
        api_key = config.api_key
    except AISecretStorageError:
        logger.error("AI key storage is unavailable or the stored key cannot be decrypted.")
        raise AIAssociationError(
            "ai_key_unavailable",
            "Cheia AI nu poate fi folosita; verifica FERNET_KEY si reintrodu cheia daca este necesar.",
            503,
        )
    if not api_key:
        raise AIAssociationError("ai_not_configured", "AI neconfigurat — adauga API key in Configurare AI")
    return config


def _call_provider(prompt, config):
    try:
        return call_ai(prompt, config)
    except UnknownProviderError:
        raise AIAssociationError("ai_provider_unknown", "Furnizorul AI din configurare nu este suportat.")
    except ImportError:
        logger.error("AI provider library is not installed. provider=%s", config.provider)
        raise AIAssociationError(
            "ai_provider_unavailable", "Biblioteca furnizorului AI nu este instalata pe server.", 503
        )
    except Exception as exc:
        # Se logheaza doar tipul erorii: mesajul SDK poate contine date din prompt sau cerere.
        logger.warning("AI call failed. provider=%s error=%s", config.provider, type(exc).__name__)
        raise AIAssociationError(
            "ai_call_failed",
            "Apelul catre furnizorul AI a esuat. Incearca din nou sau verifica configurarea.",
            502,
        )


def run_matching(source, *, target_competitors=None, custom_prompt=None, prompt_id=None):
    """Ruleaza AI pentru un produs si intoarce rezultatul validat.

    Ridica AIAssociationError pentru erori previzibile. Rezultatul contine doar ID-uri
    care apartin candidatilor si au increderea cel putin egala cu pragul configurat.
    """
    config = _active_config_and_key()
    targets = normalize_target_competitors(target_competitors)
    prompt_name, template_body, client_prompt = _resolve_prompt(prompt_id, custom_prompt)

    candidates = find_candidates(source, target_competitors=targets)
    threshold = min_confidence()
    base = {"candidate_count": len(candidates), "threshold": threshold, "rejected_ids": [], "below_threshold": False}

    if not candidates:
        reason = "Nu exista candidati pentru acest produs."
        _log_attempt(source, targets, "no_match", confidence=0.0, reason=reason, prompt_name=prompt_name)
        return {**base, "raw": "", "matched_ids": [], "confidence": 0.0, "reason": reason}

    if client_prompt:
        prompt = client_prompt
    else:
        prompt = build_prompt(source, candidates, template_body or config.prompt_template)

    raw = _call_provider(prompt, config)
    parsed = parse_ai_response(raw)
    if not parsed.get("parsed"):
        _log_attempt(source, targets, "error", reason="ai_response_unreadable", prompt_name=prompt_name)
        raise AIAssociationError(
            "ai_response_unreadable",
            "Raspunsul AI nu a putut fi citit (posibil incomplet). Incearca din nou.",
            502,
        )

    allowed = {row["product"].id for row in candidates}
    proposed = normalize_matched_ids(parsed.get("matched_ids"))
    kept = [item for item in proposed if item in allowed]
    rejected = [item for item in proposed if item not in allowed]

    confidence = clean_confidence(parsed.get("confidence"))
    below = bool(kept) and confidence < threshold
    if below:
        kept = []

    _log_attempt(
        source,
        targets,
        "found" if kept else "no_match",
        matched_id=kept[0] if kept else None,
        confidence=confidence,
        reason=parsed.get("reason"),
        prompt_name=prompt_name,
    )
    return {
        **base,
        "raw": parsed.get("raw", ""),
        "matched_ids": [str(item) for item in kept],
        "confidence": confidence,
        "reason": parsed.get("reason", ""),
        "rejected_ids": rejected,
        "below_threshold": below,
    }


# ── Confirmare ───────────────────────────────────────────────────────────────

def invalid_match_ids(source, matched_ids, log=None):
    """ID-urile din `matched_ids` care nu sunt candidati reali pentru `source`."""
    candidates = find_candidates(source, target_competitors=_targets_from_log(log))
    allowed = {row["product"].id for row in candidates}
    return [item for item in matched_ids if item not in allowed]


def confirm_matches(source, matched_ids):
    """Salveaza asocierile confirmate, dupa ce valideaza fiecare ID. Intoarce lista salvata."""
    from app.models.product_association import ProductAssociation

    ids = normalize_matched_ids(matched_ids)
    if not ids:
        raise AIAssociationError("no_ids", "Niciun ID de salvat")

    log = latest_log(source.id)
    invalid = invalid_match_ids(source, ids, log)
    if invalid:
        raise AIAssociationError("invalid_matched_ids", "matched_ids invalide", 400, invalid_ids=invalid)

    for item in ids:
        ProductAssociation.add(source.id, item)

    found = latest_log(source.id, status="found")
    if found:
        found.status = "confirmed"
        found.confirmed_at = datetime.utcnow()
    db.session.commit()
    return ids
