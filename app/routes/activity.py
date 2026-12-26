from flask import Blueprint, jsonify, render_template, url_for

from app.services import activity_service

bp = Blueprint("activity", __name__)


def _with_links(items):
    for item in items:
        if item.get("endpoint"):
            item["url"] = url_for(item["endpoint"], **item.get("params", {}))
        item.pop("endpoint", None)
        item.pop("params", None)
    return items


def _payload():
    data = activity_service.snapshot()
    for key in ("active", "recent", "attention"):
        _with_links(data[key])
    for row in data["sources"]:
        row["url"] = url_for("scraping.config_view", code=row["code"])
        row["products_url"] = url_for("products.list_view", competitor=row["code"])
        row["start_url"] = url_for("scraping.start_job", code=row["code"])
    for item in data["active"]:
        if item["kind"] == "scraping":
            item["stop_url"] = url_for("scraping.stop_job", code=item["code"])
        else:
            item["stop_url"] = url_for("catalog.discovery_stop", run_id=item["run_id"])
    return data


@bp.route("/", methods=["GET"])
def index():
    return render_template("activity/index.html", snapshot=_payload())


@bp.route("/data", methods=["GET"])
def data():
    response = jsonify(_payload())
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.route("/count", methods=["GET"])
def count():
    response = jsonify(activity_service.active_count())
    response.headers["Cache-Control"] = "no-store"
    return response
