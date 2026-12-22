"""Verificarea publicării pe un server web: domeniu, HTTPS, proxy, cookie-uri, server, schemă.

Fiecare verificare are o stare: ``ok``, ``atentie`` sau ``problema``, plus un mesaj și ce e de făcut.
Nu modifică nimic; citește configurarea și cererea curentă.
"""
from __future__ import annotations

import ipaddress
from dataclasses import dataclass
from urllib.parse import urlsplit

from flask import current_app

from app.services import settings_service

OK, WARN, BAD = "ok", "atentie", "problema"


@dataclass
class Check:
    state: str
    title: str
    detail: str
    fix: str = ""


def _is_local_host(host: str | None) -> bool:
    if not host:
        return True
    if host in ("localhost",) or host.endswith(".local"):
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return address.is_private or address.is_loopback


def environment(request) -> dict:
    environ = request.environ
    original = environ.get("werkzeug.proxy_fix.orig") or {}
    forwarded = environ.get("HTTP_X_FORWARDED_FOR") or original.get("HTTP_X_FORWARDED_FOR")
    return {
        "public_url": settings_service.public_base_url(request),
        "public_url_setting": settings_service.get("web.public_url"),
        "public_url_env": current_app.config.get("PUBLIC_URL") or "",
        "request_url": request.host_url.rstrip("/"),
        "scheme": request.scheme,
        "client_ip": request.remote_addr,
        "proxy_hops": int(current_app.config.get("TRUSTED_PROXY_HOPS") or 0),
        "forwarded_header": bool(forwarded),
        "server_software": environ.get("SERVER_SOFTWARE", ""),
        "cookie_secure": bool(current_app.config.get("SESSION_COOKIE_SECURE")),
        "debug": bool(current_app.config.get("DEBUG")),
        "runtime_schema": bool(current_app.config.get("ALLOW_RUNTIME_SCHEMA_CHANGES")),
    }


def checks(request, schema: dict | None = None) -> list[Check]:
    env = environment(request)
    result = []
    public = env["public_url"] if (env["public_url_setting"] or env["public_url_env"]) else ""
    host = urlsplit(public).hostname if public else None

    if not public:
        result.append(Check(WARN, "Adresa publică nu e setată",
                            f"Se folosește adresa cu care e deschisă pagina: {env['request_url']}.",
                            "Completează domeniul mai sus, de ex. https://scan.domeniu.ro."))
    elif public.startswith("https://"):
        result.append(Check(OK, "Adresa publică", public))
    elif _is_local_host(host):
        result.append(Check(OK, "Adresa publică (rețea locală)", public,
                            "Pe un server public folosește https://."))
    else:
        result.append(Check(BAD, "Adresa publică fără HTTPS", f"{public}: parolele și tokenurile MCP ar circula necriptat.",
                            "Pune un certificat (certbot) și schimbă adresa în https://."))

    if public and env["request_url"] != public.rstrip("/") and not public.startswith(env["request_url"]):
        result.append(Check(WARN, "Pagina e deschisă pe altă adresă",
                            f"Acum: {env['request_url']} · adresa publică: {public}.",
                            "Normal dacă intri local; pe server, verifică server_name din nginx și TRUSTED_PROXY_HOPS."))

    if env["forwarded_header"] and env["proxy_hops"] == 0:
        result.append(Check(BAD, "Proxy nedeclarat",
                            "Cererea vine printr-un proxy (X-Forwarded-For), dar TRUSTED_PROXY_HOPS=0: IP-ul văzut "
                            f"({env['client_ip']}) e al proxy-ului, iar lista de IP-uri MCP nu funcționează corect.",
                            "Setează TRUSTED_PROXY_HOPS=1 în .env (nginx pe același server) și repornește."))
    elif env["proxy_hops"]:
        result.append(Check(OK, "Proxy declarat", f"TRUSTED_PROXY_HOPS={env['proxy_hops']}; IP client: {env['client_ip']}."))
    else:
        result.append(Check(OK, "Acces direct", f"Fără proxy; IP client: {env['client_ip']}.",
                            "Pe server, aplicația stă în spatele nginx: atunci TRUSTED_PROXY_HOPS=1."))

    https_used = env["scheme"] == "https" or public.startswith("https://")
    if https_used and not env["cookie_secure"]:
        result.append(Check(WARN, "Cookie de sesiune fără Secure",
                            "Pe HTTPS, cookie-ul de autentificare trebuie trimis doar criptat.",
                            "SESSION_COOKIE_SECURE=true în .env, apoi repornește."))
    elif env["cookie_secure"]:
        result.append(Check(OK, "Cookie de sesiune Secure", "Se trimite doar pe HTTPS."))

    if env["debug"]:
        result.append(Check(BAD, "Mod depanare activ", "DEBUG=true afișează detalii interne la erori.",
                            "DEBUG=false în .env."))
    if "werkzeug" in env["server_software"].lower():
        result.append(Check(WARN, "Server de dezvoltare",
                            "Aplicația rulează cu serverul Flask (run.py). E bun local, nu pentru internet.",
                            "Pe server: gunicorn cu un singur worker (vezi deploy/scan-prod.service.example)."))
    elif env["server_software"]:
        result.append(Check(OK, "Server WSGI", env["server_software"]))

    if env["runtime_schema"]:
        result.append(Check(WARN, "Tabelele se creează automat la pornire",
                            "ALLOW_RUNTIME_SCHEMA_CHANGES=true ocolește migrările.",
                            "Pe server: ALLOW_RUNTIME_SCHEMA_CHANGES=false și `flask db upgrade` la fiecare versiune."))
    if schema is not None:
        if schema.get("up_to_date"):
            result.append(Check(OK, "Schema bazei de date", "La zi."))
        else:
            result.append(Check(WARN, "Schema bazei de date nu e la zi",
                                f"Baza: {schema.get('current') or '—'} · cod: {', '.join(schema.get('heads') or []) or '—'}.",
                                "Copie de siguranță a bazei, apoi `flask db upgrade`."))

    if settings_service.get("mcp.enabled"):
        if public.startswith("http://") and not _is_local_host(host):
            result.append(Check(BAD, "MCP pe HTTP public", "Tokenurile agenților ar circula necriptat.",
                                "Activează HTTPS înainte de a conecta agenți din afara rețelei."))
        elif not settings_service.get("mcp.allowed_ips"):
            result.append(Check(WARN, "MCP deschis oricărui IP cu token",
                                "Tokenul e lung și secret, dar poți restrânge și IP-urile.",
                                "Setări → Agenți AI → IP-uri permise."))
        else:
            result.append(Check(OK, "MCP restrâns pe IP-uri", settings_service.get("mcp.allowed_ips")))
    return result
