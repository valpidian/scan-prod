"""GET /healthz: verificare de disponibilitate pentru monitorizare (nginx, uptime). Fără autentificare, fără date."""
from flask import Blueprint, jsonify
from sqlalchemy import text

from app.extensions import db

bp = Blueprint("health", __name__)


@bp.route("/healthz", methods=["GET"])
def healthz():
    try:
        db.session.execute(text("SELECT 1"))
        return jsonify({"status": "ok"})
    except Exception:  # noqa: BLE001 - doar starea, fără detalii
        db.session.rollback()
        return jsonify({"status": "db_error"}), 503
