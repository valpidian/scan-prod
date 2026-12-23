"""Cereri interne către rutele aplicației, ca utilizatorul de serviciu ``mcp-agent``.

Așa, orice funcție din interfață (inclusiv joburile de scanare pornite de rute) e disponibilă agentului
exact cu aceeași logică și aceleași validări ca pentru un om.
"""
from __future__ import annotations

import re

from bs4 import BeautifulSoup
from flask import g

MAX_TEXT = 6000
_MISSING = object()
_CSRF_META = re.compile(r'<meta name="csrf-token" content="([^"]+)"')
BLOCKED_PREFIXES = ("/mcp", "/auth/", "/static/")
BLOCKED_MUTATING_PREFIXES = ("/settings",)  # agentul nu-și schimbă singur accesul


class InternalRequestError(ValueError):
    pass


def _summarize_html(html: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    messages = [" ".join(el.get_text(" ").split()) for el in soup.select(".alert")]
    title = soup.title.get_text(strip=True) if soup.title else None
    main = soup.select_one("main") or soup.select_one(".content") or soup.body or soup
    for tag in main.select("script, style, nav, .sidebar-panel"):
        tag.decompose()
    text = " ".join(main.get_text(" ").split())
    return {"title": title, "messages": messages, "text": text[:MAX_TEXT], "truncated": len(text) > MAX_TEXT}


class InternalClient:
    def __init__(self, app, user_id: int):
        self.app = app
        self.user_id = user_id
        self.client = app.test_client()
        with self.client.session_transaction() as sess:
            sess["user_id"] = user_id
        self._csrf = None

    def _csrf_token(self) -> str | None:
        if not self.app.config.get("WTF_CSRF_ENABLED", True):
            return None
        if self._csrf is None:
            html = self._raw("GET", "/").get_data(as_text=True)
            match = _CSRF_META.search(html)
            self._csrf = match.group(1) if match else ""
        return self._csrf or None

    def _origin(self) -> str:
        scheme = self.app.config.get("PREFERRED_URL_SCHEME") or "http"
        return f"{scheme}://{self.app.config.get('SERVER_NAME') or 'localhost'}/"

    def _raw(self, method, path, **kwargs):
        # `g` e comun cu cererea MCP exterioară: utilizatorul memorat se golește și se reface după.
        saved = g.pop("current_user", _MISSING)
        try:
            return self.client.open(path, method=method, **kwargs)
        finally:
            g.pop("current_user", None)
            if saved is not _MISSING:
                g.current_user = saved

    def request(self, method: str, path: str, json=None, form=None, query=None, follow_redirects=True) -> dict:
        method = (method or "GET").upper()
        if method not in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
            raise InternalRequestError("Metodă HTTP nepermisă.")
        if not path or not path.startswith("/") or path.startswith("//") or "\\" in path:
            raise InternalRequestError("Calea trebuie să fie o rută internă, de forma /scraping/CMP001.")
        if path.startswith(BLOCKED_PREFIXES):
            raise InternalRequestError("Rută indisponibilă prin MCP.")
        if method != "GET" and path.startswith(BLOCKED_MUTATING_PREFIXES):
            raise InternalRequestError("Setările nu se modifică prin cereri directe; folosește update_settings.")
        headers = {}
        if method != "GET":
            token = self._csrf_token()
            if token:
                headers["X-CSRFToken"] = token
            # Pe HTTPS (PREFERRED_URL_SCHEME), protecția CSRF cere și un Referer de pe aceeași gazdă.
            headers["Referer"] = self._origin()
        response = self._raw(method, path, json=json, data=form, query_string=query, headers=headers,
                             follow_redirects=follow_redirects)
        result = {"status": response.status_code, "path": response.request.path,
                  "content_type": response.content_type}
        if response.is_json:
            result["json"] = response.get_json(silent=True)
        elif "html" in (response.content_type or ""):
            result["page"] = _summarize_html(response.get_data(as_text=True))
        elif "csv" in (response.content_type or "") or "octet" in (response.content_type or ""):
            data = response.get_data(as_text=True)
            result["text"], result["truncated"] = data[:MAX_TEXT], len(data) > MAX_TEXT
        else:
            data = response.get_data(as_text=True)
            result["text"] = data[:MAX_TEXT]
        return result
