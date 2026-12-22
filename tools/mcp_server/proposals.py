"""Singura scriere permisa serverului MCP: o propunere de asociere in `ai_association_log`.

Propunerea este un rand cu `status="found"` si `prompt_name="mcp-agent"`. Nu creeaza nicio asociere:
asocierea se face doar cand un om o confirma in aplicatie, iar acea confirmare valideaza din nou ID-ul.

Protectii, independente una de alta:
1. Scrierea foloseste o conexiune sqlite3 separata, deschisa doar la nevoie, cu un *authorizer* care
   accepta citiri si un singur INSERT in `ai_association_log`; orice altceva (UPDATE, DELETE, DDL,
   PRAGMA, ATTACH) este refuzat de SQLite insusi.
2. Conexiunea de citire a restului serverului ramane `mode=ro`.
3. Propunerea este validata ca in aplicatie: produsul propus trebuie sa fie un candidat real,
   nedeja asociat si neexclus, iar increderea trebuie sa atinga pragul configurat.
"""
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

from app.extensions import db
from app.models.ai_association_log import AIAssociationLog
from app.models.excluded_association import ExcludedAssociation
from app.models.product_association import ProductAssociation
from app.models.search_config import SearchConfig
from app.services.ai_association_service import MAX_REASON_CHARS, clean_confidence, min_confidence
from app.services.association_service import find_candidates
from tools.mcp_server.queries import ToolInputError, _require_product

PROPOSAL_PROMPT_NAME = "mcp-agent"
PROPOSAL_STATUS = "found"
MIN_REASON_CHARS = 10
MAX_OPEN_PROPOSALS_PER_PRODUCT = 5
MAX_PROPOSALS_PER_SESSION = 100

_lock = threading.Lock()
_session_count = 0


def _authorizer(action, arg1, arg2, db_name, source):
    allowed_reads = (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_TRANSACTION)
    if action in allowed_reads:
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_INSERT and arg1 == "ai_association_log":
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def open_proposal_connection(db_path):
    """Conexiune de scriere care poate doar sa inserteze in `ai_association_log`."""
    path = Path(db_path).expanduser().resolve()
    connection = sqlite3.connect(f"file:{path.as_posix()}?mode=rw", uri=True, timeout=5.0)
    connection.set_authorizer(_authorizer)
    return connection


def _clean_reason(reason):
    if not isinstance(reason, str):
        raise ToolInputError("reason trebuie sa fie text.")
    text = " ".join("".join(ch if ch.isprintable() else " " for ch in reason).split())
    if len(text) < MIN_REASON_CHARS:
        raise ToolInputError(f"reason trebuie sa explice alegerea (minim {MIN_REASON_CHARS} caractere).")
    return text[:MAX_REASON_CHARS]


def _pair_ids(product_id, other_id):
    return ExcludedAssociation.query.filter(
        ((ExcludedAssociation.product_id == product_id) & (ExcludedAssociation.excluded_product_id == other_id))
        | ((ExcludedAssociation.product_id == other_id) & (ExcludedAssociation.excluded_product_id == product_id))
    ).first()


def _open_proposals(product_id):
    return AIAssociationLog.query.filter_by(
        product_id=product_id, status=PROPOSAL_STATUS, prompt_name=PROPOSAL_PROMPT_NAME
    )


def propose_association(db_path, product_id, matched_product_id, confidence, reason):
    """Valideaza si scrie o propunere. Context de aplicatie read-only deschis. Idempotent."""
    global _session_count
    source = _require_product(product_id)
    matched = _require_product(matched_product_id)
    if source.id == matched.id:
        raise ToolInputError("Un produs nu poate fi asociat cu el insusi.")
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
        raise ToolInputError("confidence trebuie sa fie un numar intre 0 si 1.")
    if not 0.0 <= float(confidence) <= 1.0:
        raise ToolInputError("confidence trebuie sa fie un numar intre 0 si 1.")
    confidence = clean_confidence(confidence)
    reason = _clean_reason(reason)

    if db.session.query(SearchConfig.id).first() is None:
        raise ToolInputError("Configurarea de cautare lipseste din baza; deschide aplicatia o data.")
    threshold = min_confidence()
    if confidence < threshold:
        raise ToolInputError(
            f"Increderea {confidence:.2f} este sub pragul configurat ({threshold:.2f}); propunerea nu se salveaza."
        )

    if matched.id in ProductAssociation.get_associated_ids(source.id):
        raise ToolInputError(f"Produsele #{source.id} si #{matched.id} sunt deja asociate.")
    if _pair_ids(source.id, matched.id):
        raise ToolInputError(f"Perechea #{source.id} / #{matched.id} a fost exclusa explicit.")
    allowed = {row["product"].id for row in find_candidates(source)}
    if matched.id not in allowed:
        raise ToolInputError(
            f"Produsul #{matched.id} nu este printre candidatii calculati pentru #{source.id}; vezi get_candidates."
        )

    existing = _open_proposals(source.id).filter_by(matched_product_id=matched.id).first()
    if existing:
        return _result(existing.id, source.id, matched.id, existing.confidence, created=False)
    if _open_proposals(source.id).count() >= MAX_OPEN_PROPOSALS_PER_PRODUCT:
        raise ToolInputError("Produsul are deja prea multe propuneri nerezolvate; asteapta decizia unui om.")

    with _lock:
        if _session_count >= MAX_PROPOSALS_PER_SESSION:
            raise ToolInputError("S-a atins limita de propuneri pentru aceasta sesiune; reporneste serverul.")
        connection = open_proposal_connection(db_path)
        try:
            cursor = connection.execute(
                "INSERT INTO ai_association_log (product_id, competitor_target, matched_product_id, status,"
                " confidence, reason, prompt_name, processed_at, confirmed_at)"
                " VALUES (?, NULL, ?, ?, ?, ?, ?, ?, NULL)",
                (source.id, matched.id, PROPOSAL_STATUS, confidence, reason, PROPOSAL_PROMPT_NAME,
                 datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S.%f")),
            )
            connection.commit()
            log_id = cursor.lastrowid
        finally:
            connection.close()
        _session_count += 1
    return _result(log_id, source.id, matched.id, confidence, created=True)


def _result(log_id, product_id, matched_id, confidence, *, created):
    return {
        "log_id": log_id,
        "product_id": product_id,
        "matched_product_id": matched_id,
        "confidence": confidence,
        "created": created,
        "status": PROPOSAL_STATUS,
        "note": "Propunere salvata in jurnal. Nu s-a creat nicio asociere; un om o confirma in aplicatie.",
    }


def reset_session_counter():
    """Doar pentru teste."""
    global _session_count
    _session_count = 0
