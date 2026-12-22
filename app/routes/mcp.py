"""Endpointul MCP: POST /mcp (JSON-RPC 2.0). Acces: setarea mcp.enabled, tokenul unui agent activ, IP-uri și
origini permise. Drepturile sunt cele ale agentului.

Ruta e în OPEN_PREFIXES (nu folosește sesiunea de browser) și e scutită de CSRF: autentificarea e tokenul.
"""
from __future__ import annotations

from flask import Blueprint, current_app, g, jsonify, make_response, request

from app.extensions import csrf, db, limiter
from app.services import settings_service
from app.services.mcp import access
from app.services.mcp.protocol import INVALID_REQUEST, PARSE_ERROR, Session

bp = Blueprint("mcp", __name__)
csrf.exempt(bp)

MAX_BODY = 1_000_000
MAX_BATCH = 50
LOG_KEEP = 5000
_log_ready = False


def _rpc_error(status, code, message, headers=None):
    response = make_response(jsonify({"jsonrpc": "2.0", "id": None, "error": {"code": code, "message": message}}),
                             status)
    for key, value in (headers or {}).items():
        response.headers[key] = value
    return response


def _client_ip() -> str | None:
    return request.remote_addr


def _save_log(calls, client_ip, agent_name):
    from app.models.app_setting import McpCall

    global _log_ready
    try:
        if not _log_ready:
            _log_ready = db.inspect(db.engine).has_table("mcp_calls")
        if not _log_ready:
            return
        for call in calls:
            db.session.add(McpCall(agent_name=agent_name, method=call["method"], tool=call["tool"], ok=call["ok"],
                                   error_code=call["error_code"], duration_ms=call.get("duration_ms"),
                                   client_ip=(client_ip or "")[:64] or None))
        db.session.commit()
        total = McpCall.query.count()
        if total > LOG_KEEP + 500:
            cutoff = McpCall.query.order_by(McpCall.id.desc()).offset(LOG_KEEP).first()
            McpCall.query.filter(McpCall.id <= cutoff.id).delete(synchronize_session=False)
            db.session.commit()
    except Exception:  # noqa: BLE001 - jurnalul nu blochează răspunsul
        db.session.rollback()
        current_app.logger.warning("MCP: jurnalul apelurilor nu s-a putut salva.")


@bp.route("", methods=["GET", "POST", "DELETE"], strict_slashes=False)
@limiter.limit("600 per minute")  # pe IP-ul real al clientului, cu TRUSTED_PROXY_HOPS setat corect
def endpoint():
    if not settings_service.get("mcp.enabled"):
        return _rpc_error(404, INVALID_REQUEST, "Serverul MCP e oprit (Setări → Server MCP).")
    client_ip = _client_ip()
    if not settings_service.ip_allowed(client_ip):
        return _rpc_error(403, INVALID_REQUEST, "IP nepermis.")
    if not access.origin_allowed(request.headers.get("Origin")):
        return _rpc_error(403, INVALID_REQUEST, "Origine nepermisă.")
    agent = access.find_agent(access.bearer_token(request.headers.get("Authorization")))
    if agent is None:
        return _rpc_error(401, INVALID_REQUEST, "Token lipsă sau invalid.",
                          {"WWW-Authenticate": 'Bearer realm="scan-prod-mcp"'})
    if request.method != "POST":
        # Fără flux SSE și fără sesiuni: clientul folosește doar POST.
        return _rpc_error(405, INVALID_REQUEST, "Folosește POST.", {"Allow": "POST"})
    if (request.content_length or 0) > MAX_BODY:
        return _rpc_error(413, INVALID_REQUEST, "Cerere prea mare.")

    payload = request.get_json(silent=True)
    if payload is None:
        return _rpc_error(400, PARSE_ERROR, "JSON invalid.")
    batch = isinstance(payload, list)
    messages = payload if batch else [payload]
    if not messages or len(messages) > MAX_BATCH:
        return _rpc_error(400, INVALID_REQUEST, "Lot gol sau prea mare.")

    access.mark_used(agent, client_ip)
    service_user = access.ensure_agent_user()
    g.current_user = service_user
    session = Session(agent.scope, service_user.id, client_ip, actor=agent.actor)
    agent_name = agent.name
    responses = [r for r in (session.handle(m) for m in messages) if r is not None]
    _save_log(session.calls, client_ip, agent_name)
    if not responses:
        return "", 202
    return jsonify(responses if batch else responses[0])
