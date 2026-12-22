"""Faza 3 · Descoperire produse noi — pasul „Branduri și categorii” (etapa E1a)."""
from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for

from app.services import brand_catalog_service as catalog


bp = Blueprint("catalog", __name__)

_MIGRATION_HINT = "Tabelele catalogului lipsesc. Aplică migrarea Alembic „add brand dictionary and matrix”."


def _form_int(name):
    try:
        return int(request.form.get(name, ""))
    except (TypeError, ValueError):
        return None


def _apply(action, success_message):
    if not catalog.catalog_tables_ready():
        flash(_MIGRATION_HINT, "danger")
        return redirect(url_for("catalog.brands"))
    try:
        action()
        flash(success_message, "success")
    except catalog.CatalogError as exc:
        flash(str(exc), "warning")
    return redirect(url_for("catalog.brands") + (request.form.get("anchor") or ""))


@bp.route("/brands", methods=["GET"])
def brands():
    if not catalog.catalog_tables_ready():
        return render_template("catalog/brands.html", schema_missing=True, migration_hint=_MIGRATION_HINT)
    return render_template("catalog/brands.html", schema_missing=False, data=catalog.catalog_overview())


@bp.route("/rebuild", methods=["POST"])
def rebuild():
    if not catalog.catalog_tables_ready():
        flash(_MIGRATION_HINT, "danger")
        return redirect(url_for("catalog.brands"))
    try:
        stats = catalog.rebuild_catalog()
    except Exception:
        current_app.logger.exception("catalog rebuild failed")
        flash("Recalcularea a eșuat. Detaliile sunt în jurnalul de erori.", "danger")
        return redirect(url_for("catalog.brands"))
    flash(
        "Recalculat: {brands_created} branduri noi, {aliases_proposed} alias-uri propuse, "
        "{categories_created} categorii noi, {pairs_created} perechi noi, {pairs_removed} perechi scoase; "
        "{pairs_active} perechi active.".format(**stats.as_dict()),
        "success",
    )
    return redirect(url_for("catalog.brands"))


@bp.route("/aliases/<int:alias_id>/status", methods=["POST"])
def alias_status(alias_id):
    status = request.form.get("status", "")
    return _apply(lambda: catalog.set_alias_status(alias_id, status), "Alias actualizat.")


@bp.route("/aliases/link", methods=["POST"])
def alias_link():
    variant, brand_id = request.form.get("variant", ""), _form_int("brand_id")
    return _apply(lambda: catalog.link_alias(variant, brand_id), "Varianta a fost legată de brand.")


@bp.route("/brands/merge", methods=["POST"])
def brands_merge():
    source_id, target_id = _form_int("source_id"), _form_int("target_id")
    return _apply(lambda: catalog.merge_brands(source_id, target_id), "Brandurile au fost unite.")


@bp.route("/pairs/<int:pair_id>/status", methods=["POST"])
def pair_status(pair_id):
    status = request.form.get("status", "")
    return _apply(lambda: catalog.set_pair_status(pair_id, status), "Perechea a fost actualizată.")


@bp.route("/pairs/add", methods=["POST"])
def pair_add():
    brand_id, category_id = _form_int("brand_id"), _form_int("category_id")
    return _apply(lambda: catalog.add_manual_pair(brand_id, category_id), "Perechea manuală a fost adăugată.")
