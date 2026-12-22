"""Faza 3 · Descoperire produse noi — pașii 10 (E1a, B1), 11 (E2), 12 (E3, E4) și 13 (E5)."""
from flask import Blueprint, current_app, flash, g, redirect, render_template, request, url_for

from app.extensions import db
from app.services import brand_catalog_service as catalog
from app.services import source_audit_service as audits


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


@bp.route("/brands/add", methods=["POST"])
def brand_add():
    name = request.form.get("name", "")
    return _apply(lambda: catalog.add_brand(name), "Brandul a fost adăugat în dicționar.")


@bp.route("/sources/<code>/brands", methods=["POST"])
def source_brands(code):
    if not catalog.catalog_tables_ready():
        flash(_MIGRATION_HINT, "danger")
        return redirect(url_for("catalog.brands"))
    plan = catalog.apply_source_brands(code)
    flash(f"{code}: {len(plan.changes)} branduri corectate ({plan.cleared} golite, fără brand recunoscut în titlu).",
          "success" if plan.changes else "info")
    return redirect(url_for("catalog.brands") + "#verificare-brand")


# ── Pasul 11: surse auditate și pagini-țintă (etapa E2) ──────────────────────

_DISCOVERY_HINT = "Tabelele descoperirii lipsesc. Aplică migrările Alembic (E1a și E2)."


def _sources_redirect(anchor=""):
    return redirect(url_for("catalog.sources") + anchor)


def _apply_sources(action, success_message, anchor=""):
    if not audits.discovery_tables_ready():
        flash(_DISCOVERY_HINT, "danger")
        return _sources_redirect()
    try:
        action()
        flash(success_message, "success")
    except catalog.CatalogError as exc:
        flash(str(exc), "warning")
    return _sources_redirect(anchor)


@bp.route("/sources", methods=["GET"])
def sources():
    if not audits.discovery_tables_ready():
        return render_template("catalog/sources.html", schema_missing=True, migration_hint=_DISCOVERY_HINT)
    return render_template("catalog/sources.html", schema_missing=False, data=audits.sources_overview())


@bp.route("/sources/<int:competitor_id>/audit", methods=["POST"])
def source_audit(competitor_id):
    form = request.form
    user = g.get("current_user")
    return _apply_sources(
        lambda: audits.record_audit(
            competitor_id, form.get("status", ""), form.get("brand_ok") == "1", form.get("product_pages_ok") == "1",
            structured_data=form.get("structured_data", ""), robots_respected=form.get("robots_respected") == "1",
            delay_seconds=form.get("delay_seconds", ""), max_requests_per_run=form.get("max_requests_per_run", ""),
            notes=form.get("notes", ""), audited_by=user.username if user else None,
        ),
        "Auditul a fost înregistrat.", f"#sursa-{competitor_id}",
    )


@bp.route("/targets/add", methods=["POST"])
def target_add():
    form = request.form
    return _apply_sources(
        lambda: audits.add_target_page(_form_int("category_id"), _form_int("competitor_id"), form.get("url", ""),
                                       form.get("kind", "categorie"), form.get("notes", "")),
        "Pagina-țintă a fost adăugată.", "#pagini-tinta",
    )


@bp.route("/targets/<int:page_id>/active", methods=["POST"])
def target_active(page_id):
    active = request.form.get("active") == "1"
    return _apply_sources(lambda: audits.set_target_active(page_id, active), "Pagina-țintă a fost actualizată.",
                          "#pagini-tinta")


@bp.route("/targets/<int:page_id>/delete", methods=["POST"])
def target_delete(page_id):
    return _apply_sources(lambda: audits.delete_target_page(page_id), "Pagina-țintă a fost ștearsă.", "#pagini-tinta")


# ── Pasul 12: descoperirea pe paginile-țintă (etapa E3) ──────────────────────

def _discovery_ready():
    return audits.discovery_tables_ready() and db.inspect(db.engine).has_table("discovery_sightings")


@bp.route("/discovery", methods=["GET"])
def discovery():
    from app.services import discovery_service

    if not _discovery_ready():
        return render_template("catalog/discovery.html", schema_missing=True, migration_hint=_DISCOVERY_HINT)
    return render_template("catalog/discovery.html", schema_missing=False, data=discovery_service.discovery_overview())


@bp.route("/discovery/start", methods=["POST"])
def discovery_start():
    from app.services import discovery_service

    if not _discovery_ready():
        flash(_DISCOVERY_HINT, "danger")
        return redirect(url_for("catalog.discovery"))
    user = g.get("current_user")
    try:
        run = discovery_service.start_run(_form_int("category_id"), started_by=user.username if user else None)
    except catalog.CatalogError as exc:
        flash(str(exc), "warning")
        return redirect(url_for("catalog.discovery"))
    if not run.pages_total:
        run.status, run.finished_at = "done", run.started_at
        db.session.commit()
        flash("Nicio pagină-țintă activă pe un site aprobat pentru alegerea făcută.", "warning")
        return redirect(url_for("catalog.discovery"))
    discovery_service.run_in_background(current_app._get_current_object(), run.id)
    flash(f"Descoperirea #{run.id} a pornit pe {run.pages_total} pagini-țintă.", "success")
    return redirect(url_for("catalog.discovery"))


@bp.route("/discovery/<int:run_id>/stop", methods=["POST"])
def discovery_stop(run_id):
    from app.services import discovery_service

    discovery_service.request_stop(run_id)
    flash(f"Oprirea descoperirii #{run_id} a fost cerută.", "info")
    return redirect(url_for("catalog.discovery"))


# ── Pașii 12–13: candidați (E4) și revizuire (E5) ────────────────────────────

def _candidates_ready():
    return _discovery_ready() and db.inspect(db.engine).has_table("candidate_sightings")


@bp.route("/candidates/rebuild", methods=["POST"])
def candidates_rebuild():
    from app.services import candidate_service

    if not _candidates_ready():
        flash(_DISCOVERY_HINT, "danger")
        return redirect(url_for("catalog.discovery"))
    try:
        stats = candidate_service.consolidate()
    except Exception:
        current_app.logger.exception("candidate consolidation failed")
        flash("Gruparea a eșuat. Detaliile sunt în jurnalul de erori.", "danger")
        return redirect(url_for("catalog.discovery"))
    flash("Grupate {sightings} apariții în {candidates} candidați: {proposed} propuși, {maybe_existing} posibil "
          "existenți, {existing} existenți, {below_threshold} sub prag, {conflicts} în conflict.".format(
              **stats.as_dict()), "success")
    return redirect(url_for("catalog.discovery") + "#candidati")


@bp.route("/review", methods=["GET"])
def review():
    from app.services import candidate_service

    if not _candidates_ready():
        return render_template("catalog/review.html", schema_missing=True, migration_hint=_DISCOVERY_HINT)
    status = request.args.get("status") or "de revizuit"
    category_id = request.args.get("category_id", type=int)
    brand_id = request.args.get("brand_id", type=int)
    candidates = candidate_service.review_list(status, category_id, brand_id)
    return render_template(
        "catalog/review.html", schema_missing=False, candidates=candidates,
        sightings=candidate_service.candidate_sightings([c.id for c in candidates]),
        counts=candidate_service.status_counts(), filters=candidate_service.review_filters(),
        selected={"status": status, "category_id": category_id, "brand_id": brand_id},
    )


@bp.route("/review/decide", methods=["POST"])
def review_decide():
    from app.services import candidate_service

    back = request.form.get("back") or url_for("catalog.review")
    if not back.startswith("/catalog/review"):
        back = url_for("catalog.review")
    if not _candidates_ready():
        flash(_DISCOVERY_HINT, "danger")
        return redirect(back)
    user = g.get("current_user")
    try:
        changed = candidate_service.decide(request.form.getlist("candidate_ids"), request.form.get("decision", ""),
                                           request.form.get("note", ""), user.username if user else None)
        flash(f"{changed} candidați actualizați.", "success" if changed else "info")
    except catalog.CatalogError as exc:
        flash(str(exc), "warning")
    return redirect(back)


@bp.route("/review/<int:candidate_id>/reopen", methods=["POST"])
def review_reopen(candidate_id):
    from app.services import candidate_service

    try:
        candidate_service.reopen(candidate_id)
        flash("Decizia a fost anulată; candidatul revine la revizuire.", "success")
    except catalog.CatalogError as exc:
        flash(str(exc), "warning")
    return redirect(url_for("catalog.review"))
