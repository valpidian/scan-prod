"""Aplicație instalabilă (PWA): manifest, service worker, pagină „fără conexiune”.

Toate cele trei rute sunt publice (browserul le cere înainte de autentificare) și nu conțin date din aplicație.
Service worker-ul nu păstrează pagini HTML și nu atinge cererile care nu sunt GET: vezi `static/pwa/sw.js`.
"""
from pathlib import Path

from flask import Blueprint, current_app, jsonify, make_response, render_template, send_from_directory

bp = Blueprint("pwa", __name__)

APP_NAME = "Scan Prod"
THEME_COLOR = "#0f172a"
BACKGROUND_COLOR = "#0f172a"


def _icon(name, sizes, purpose="any"):
    from flask import url_for
    return {"src": url_for("static", filename=f"pwa/{name}"), "sizes": sizes, "type": "image/png", "purpose": purpose}


@bp.route("/manifest.webmanifest", methods=["GET"])
def manifest():
    data = {
        "id": "/",
        "name": APP_NAME,
        "short_name": APP_NAME,
        "description": "Scanare de prețuri și descoperire de produse.",
        "lang": "ro",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "orientation": "any",
        "theme_color": THEME_COLOR,
        "background_color": BACKGROUND_COLOR,
        "icons": [
            _icon("icon-192.png", "192x192"),
            _icon("icon-512.png", "512x512"),
            _icon("icon-maskable-512.png", "512x512", "maskable"),
        ],
    }
    response = make_response(jsonify(data))
    response.headers["Content-Type"] = "application/manifest+json"
    response.headers["Cache-Control"] = "no-cache"
    return response


@bp.route("/favicon.ico", methods=["GET"])
def favicon():
    """Unele unelte cer /favicon.ico fără să citească <link rel="icon">: primesc aceeași pictogramă (PNG)."""
    folder = Path(current_app.static_folder) / "pwa"
    response = send_from_directory(folder, "icon-192.png", mimetype="image/png")
    response.headers["Cache-Control"] = "public, max-age=86400"
    return response


@bp.route("/sw.js", methods=["GET"])
def service_worker():
    """Se servește de la rădăcină ca să poată controla tot site-ul; fără cache, ca să se actualizeze la deploy."""
    folder = Path(current_app.static_folder) / "pwa"
    response = send_from_directory(folder, "sw.js", mimetype="text/javascript")
    response.headers["Cache-Control"] = "no-cache"
    response.headers["Service-Worker-Allowed"] = "/"
    return response


@bp.route("/offline", methods=["GET"])
def offline():
    response = make_response(render_template("pwa/offline.html"))
    response.headers["Cache-Control"] = "no-cache"
    return response
