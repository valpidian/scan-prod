"""Protocolul MCP peste JSON-RPC 2.0 (transport Streamable HTTP, răspunsuri JSON simple, fără SSE).

Metode: initialize, notifications/*, ping, tools/list, tools/call. Fără dependențe externe.
"""
from __future__ import annotations

import json
import time

from flask import current_app

from app.extensions import db
from app.services.mcp import tools as tool_lib
from app.services.mcp.internal import InternalRequestError

SERVER_NAME = "scan-prod"
SERVER_VERSION = "1.0.0"
PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
MAX_RESULT_CHARS = 200_000

INSTRUCTIONS = (
    "SCAN-PROD: scanare de prețuri și produse pe site-uri de furnizori și competitori. Începe cu app_overview. "
    "Flux: add_source → import_sitemap_urls sau discover_category_urls → auto_discover_selectors / "
    "diagnose_product_url → detect_site_platform → evaluate_selectors / optimize_selectors (compară pe pagini reale "
    "actualul, JSON-LD, profilul platformei, profilurile salvate și seturile tale) → save_scraping_config → "
    "test_scrape_url (repetă până extrage corect titlul, prețul, brandul și categoria) → start_scraping_job → scraping_job_status → source_quality / search_products → "
    "ajustează selectorii și reset_scraping_urls → catalog_rebuild, catalog_overview, apply_source_brands → "
    "record_audit, add_target_page → start_discovery → consolidate_candidates → list_candidates → "
    "decide_candidates. Orice altă funcție a aplicației: list_routes + app_request. Uneltele open-world fac "
    "cereri spre site-uri externe: respectă pauzele și volumele din audit."
)

PARSE_ERROR, INVALID_REQUEST, METHOD_NOT_FOUND, INVALID_PARAMS, INTERNAL_ERROR = -32700, -32600, -32601, -32602, -32603


class RpcError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code, self.message = code, message


def _error(msg_id, code, message):
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}


def _negotiate(requested) -> str:
    return requested if requested in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0]


def _content(result) -> dict:
    text = json.dumps(result, ensure_ascii=False, default=str)
    truncated = len(text) > MAX_RESULT_CHARS
    if truncated:
        text = text[:MAX_RESULT_CHARS] + "\n…[trunchiat: restrânge cererea cu limit/offset]"
    payload = {"content": [{"type": "text", "text": text}], "isError": False}
    if isinstance(result, dict) and not truncated:
        payload["structuredContent"] = result
    return payload


def _tool_error(message: str) -> dict:
    return {"content": [{"type": "text", "text": message}], "isError": True}


class Session:
    """Starea unui apel HTTP: drepturile, utilizatorul de serviciu, IP-ul, jurnalul."""

    def __init__(self, scope: str, user_id: int, client_ip: str | None, actor: str | None = None):
        self.ctx = tool_lib.ToolContext(scope=scope, user_id=user_id, client_ip=client_ip,
                                        actor=actor or tool_lib.AGENT_USERNAME)
        self.calls: list[dict] = []

    def handle(self, message):
        """Un mesaj JSON-RPC → răspuns (sau None pentru notificări)."""
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
            return _error(message.get("id") if isinstance(message, dict) else None, INVALID_REQUEST,
                          "Cerere JSON-RPC invalidă.")
        msg_id, method = message.get("id"), message["method"]
        is_notification = "id" not in message
        params = message.get("params") or {}
        started = time.monotonic()
        log = {"method": method[:40], "tool": None, "ok": True, "error_code": None}
        try:
            if not isinstance(params, dict):
                raise RpcError(INVALID_PARAMS, "params trebuie să fie un obiect.")
            result = self._dispatch(method, params, log)
        except RpcError as exc:
            log.update(ok=False, error_code=str(exc.code))
            result = None if is_notification else _error(msg_id, exc.code, exc.message)
            self._log(log, started)
            return result
        except Exception:  # noqa: BLE001 - protocolul nu trebuie să cadă
            db.session.rollback()
            current_app.logger.exception("MCP: eroare internă la %s", method)
            log.update(ok=False, error_code="internal")
            self._log(log, started)
            return None if is_notification else _error(msg_id, INTERNAL_ERROR, "Eroare internă.")
        if method.startswith("notifications/"):
            return None
        self._log(log, started)
        if is_notification:
            return None
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}

    def _log(self, log, started):
        log["duration_ms"] = int((time.monotonic() - started) * 1000)
        self.calls.append(log)

    def _dispatch(self, method, params, log):
        if method == "initialize":
            return {
                "protocolVersion": _negotiate(params.get("protocolVersion")),
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": SERVER_NAME, "title": "SCAN-PROD", "version": SERVER_VERSION},
                "instructions": INSTRUCTIONS,
            }
        if method.startswith("notifications/"):
            return {}
        if method == "ping":
            return {}
        if method == "tools/list":
            return {"tools": tool_lib.list_tools(self.ctx.scope)}
        if method == "tools/call":
            name = params.get("name")
            if not isinstance(name, str):
                raise RpcError(INVALID_PARAMS, "Lipsește numele uneltei.")
            log["tool"] = name[:80]
            if name not in tool_lib.TOOLS:
                raise RpcError(INVALID_PARAMS, f"Unealtă necunoscută: {name}.")
            try:
                result = tool_lib.call_tool(name, params.get("arguments"), self.ctx)
            except (tool_lib.ToolError, InternalRequestError) as exc:
                db.session.rollback()
                log.update(ok=False, error_code="tool")
                return _tool_error(str(exc))
            except Exception as exc:  # noqa: BLE001 - agentul primește eroarea și poate continua
                db.session.rollback()
                current_app.logger.exception("MCP: unealta %s a eșuat", name)
                log.update(ok=False, error_code="exception")
                return _tool_error(f"Eroare internă în {name}: {type(exc).__name__}.")
            return _content(result)
        raise RpcError(METHOD_NOT_FOUND, f"Metodă necunoscută: {method}.")
