"""Biblioteca de profiluri de site și optimizarea selectorilor pe o sursă (pasul 2 · Scanare).

Modificările cer admin (prefix în ADMIN_PATH_PREFIXES). Evaluarea descarcă un eșantion mic de pagini ale sursei,
cu pauza din configurarea ei; rezultatul se afișează direct, fără să fie salvat.
"""
from __future__ import annotations

import json

from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from app.extensions import db
from app.models.site_profile import SourcePlatform
from app.services import site_profile_service as profiles

bp = Blueprint("site_profiles", __name__)

_HINT = "Tabelele bibliotecii de profiluri lipsesc. Aplică migrările (flask db upgrade)."


def _username():
    user = g.get("current_user")
    return user.username if user else None


def _source_context(code, evaluation=None):
    competitor = profiles._competitor(code)
    ready = profiles.profile_tables_ready()
    detection = db.session.get(SourcePlatform, competitor.internal_code) if ready else None
    return render_template(
        "site_profiles/source.html", competitor=competitor, ready=ready, migration_hint=_HINT,
        detection=detection, platforms=profiles.PLATFORMS, current=profiles.current_selectors(competitor.internal_code),
        config=profiles._config(competitor.internal_code), choices=profiles.profile_choices(),
        fields=profiles.FIELDS, labels=profiles.FIELD_LABELS, evaluation=evaluation,
        evaluation_json=json.dumps({f: r["score"] for f, r in (evaluation or {}).get("recommended", {}).items()}),
        url_count=profiles.ScrapingUrl.query.filter_by(competitor_code=competitor.internal_code).count(),
    )


@bp.route("/", methods=["GET"])
def library():
    return render_template("site_profiles/library.html", data=profiles.library_overview(), migration_hint=_HINT,
                           labels=profiles.FIELD_LABELS, fields=profiles.FIELDS)


@bp.route("/sursa/<code>", methods=["GET"])
def source(code):
    try:
        return _source_context(code)
    except profiles.ProfileError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("site_profiles.library"))


@bp.route("/sursa/<code>/recunoaste", methods=["POST"])
def detect(code):
    if not profiles.profile_tables_ready():
        flash(_HINT, "danger")
        return redirect(url_for("site_profiles.source", code=code))
    try:
        row = profiles.detect_source(code)
    except profiles.ProfileError as exc:
        flash(str(exc), "danger")
    else:
        label = profiles.PLATFORMS[row.platform]["label"] if row.platform else "necunoscută"
        flash(f"Platformă: {label} · sitemap-uri găsite: {len(row.sitemap_list)}.", "success")
    return redirect(url_for("site_profiles.source", code=code))


@bp.route("/sursa/<code>/evalueaza", methods=["POST"])
def evaluate(code):
    urls = [u.strip() for u in (request.form.get("urls") or "").splitlines() if u.strip()]
    try:
        size = int(request.form.get("sample_size") or 5)
    except ValueError:
        size = 5
    try:
        evaluation = profiles.evaluate_source(code, sample_size=size, urls=urls,
                                              include_auto=request.form.get("include_auto") == "1")
    except profiles.ProfileError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("site_profiles.source", code=code))
    return _source_context(code, evaluation=evaluation)


@bp.route("/sursa/<code>/aplica-selectori", methods=["POST"])
def apply_selectors(code):
    selected = {f: request.form.get(f"sel_{f}", "") for f in profiles.FIELDS if request.form.get(f"use_{f}") == "1"}
    if not selected:
        flash("Niciun câmp ales.", "warning")
        return redirect(url_for("site_profiles.source", code=code))
    try:
        profiles.apply_selectors(code, selected)
    except profiles.ProfileError as exc:
        flash(str(exc), "danger")
    else:
        flash(f"Selectori aplicați: {', '.join(profiles.FIELD_LABELS[f] for f in selected)}. "
              "Testează o pagină sau repornește scanarea.", "success")
    return redirect(url_for("site_profiles.source", code=code))


@bp.route("/sursa/<code>/aplica-profil", methods=["POST"])
def apply_profile(code):
    try:
        result = profiles.apply_profile(code, request.form.get("profile", ""),
                                        with_url_filter=request.form.get("with_url_filter") == "1")
    except profiles.ProfileError as exc:
        flash(str(exc), "danger")
    else:
        extra = f" Filtru URL: {result['url_filter_set']}." if result["url_filter_set"] else ""
        flash(f"Profilul „{result['profile']}” a fost aplicat.{extra} Evaluează-l pe paginile sursei.", "success")
    return redirect(url_for("site_profiles.source", code=code))


@bp.route("/sursa/<code>/salveaza-profil", methods=["POST"])
def save_profile(code):
    try:
        quality = json.loads(request.form.get("quality") or "{}") or None
    except ValueError:
        quality = None
    try:
        profile = profiles.save_profile(code, request.form.get("name", ""), request.form.get("notes", ""),
                                        quality=quality, user=_username(),
                                        overwrite=request.form.get("overwrite") == "1")
    except profiles.ProfileError as exc:
        db.session.rollback()
        flash(str(exc), "danger")
    else:
        flash(f"Profilul „{profile.name}” a fost salvat în bibliotecă.", "success")
    return redirect(url_for("site_profiles.source", code=code))


@bp.route("/profil/<int:profile_id>/sterge", methods=["POST"])
def delete_profile(profile_id):
    try:
        name = profiles.delete_profile(profile_id)
    except profiles.ProfileError as exc:
        flash(str(exc), "danger")
    else:
        flash(f"Profilul „{name}” a fost șters.", "success")
    return redirect(url_for("site_profiles.library"))
