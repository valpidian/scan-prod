from flask import Blueprint, jsonify, redirect, render_template, request, url_for, flash

from app.extensions import csrf, db
from app.models.competitor import Competitor
from app.models.competitor_product import CompetitorProduct
from app.models.matching_rule import MatchingRule
from app.models.product_match_score import ProductMatchScore
from app.services.product_search_service import build_query

bp = Blueprint("match_scores", __name__)


def _parse_source_ids(raw_ids: str) -> list[int]:
    if not raw_ids:
        return []
    chunks = [x.strip() for x in raw_ids.replace(";", ",").split(",")]
    ids = []
    for chunk in chunks:
        if chunk.isdigit():
            val = int(chunk)
            if val not in ids:
                ids.append(val)
    return ids


def _build_score_map(product_ids):
    if not product_ids:
        return {}
    rows = (
        db.session.query(
            ProductMatchScore.product_id,
            db.func.max(ProductMatchScore.score).label("best_score"),
            db.func.count(ProductMatchScore.id).label("cnt"),
        )
        .filter(
            ProductMatchScore.product_id.in_(product_ids),
            ProductMatchScore.status == "pending",
        )
        .group_by(ProductMatchScore.product_id)
        .all()
    )
    return {r.product_id: {"score": r.best_score, "count": r.cnt} for r in rows}


# ── Pagina de reguli ──────────────────────────────────────────────────────────

@bp.route("/rules")
def rules():
    all_rules = MatchingRule.query.order_by(MatchingRule.id.asc()).all()
    return render_template("match_scores/rules.html", rules=all_rules)


@bp.route("/rules/save", methods=["POST"])
def rules_save():
    data = request.get_json(silent=True) or {}
    rule_id = data.get("id")
    name    = (data.get("name") or "").strip()
    weight  = data.get("weight")
    params  = data.get("params")
    is_active = data.get("is_active")

    if rule_id:
        rule = MatchingRule.query.get_or_404(int(rule_id))
        if name:
            rule.name = name
        if weight is not None:
            rule.weight = float(weight)
        if params is not None:
            import json
            rule.params = json.dumps(params) if isinstance(params, dict) else (params or None)
        if is_active is not None:
            rule.is_active = bool(is_active)
    else:
        rule_type = (data.get("rule_type") or "").strip()
        if not name or not rule_type:
            return jsonify({"error": "name si rule_type obligatorii"}), 400
        import json
        rule = MatchingRule(
            name=name,
            rule_type=rule_type,
            description=(data.get("description") or "").strip() or None,
            weight=float(weight or 0.5),
            is_active=bool(is_active if is_active is not None else True),
            params=json.dumps(params) if isinstance(params, dict) else (params or None),
            is_system=False,
        )
        db.session.add(rule)

    db.session.commit()
    return jsonify(rule.as_dict())


@bp.route("/rules/<int:rule_id>/toggle", methods=["POST"])
def rules_toggle(rule_id):
    rule = MatchingRule.query.get_or_404(rule_id)
    rule.is_active = not rule.is_active
    db.session.commit()
    return jsonify({"is_active": rule.is_active})


@bp.route("/rules/<int:rule_id>/delete", methods=["POST"])
def rules_delete(rule_id):
    rule = MatchingRule.query.get_or_404(rule_id)
    if rule.is_system:
        return jsonify({"error": "Regulile sistem nu pot fi sterse"}), 403
    db.session.delete(rule)
    db.session.commit()
    return jsonify({"deleted": True})


# ── Rulare scoring ────────────────────────────────────────────────────────────

@bp.route("/run", methods=["POST"])
def run():
    """Ruleaza motorul de scoring pentru produsele selectate si salveaza in DB."""
    data = request.get_json(silent=True) or {}
    product_ids = [int(x) for x in (data.get("product_ids") or []) if str(x).isdigit()]
    target_competitors = data.get("target_competitors") or None
    min_score = float(data.get("min_score") or 0.40)

    if not product_ids:
        return jsonify({"error": "Niciun produs selectat"}), 400

    from app.services.scoring_engine import run_scoring_for_product
    rules = MatchingRule.get_active()

    saved_total = 0
    results_summary = []

    for pid in product_ids:
        source = CompetitorProduct.query.get(pid)
        if not source:
            continue

        scored = run_scoring_for_product(
            source, target_competitors=target_competitors, rules=rules, min_score=min_score
        )

        count = 0
        for cand, score, breakdown in scored:
            ProductMatchScore.upsert(pid, cand.id, score, breakdown)
            count += 1

        saved_total += count
        results_summary.append({"product_id": pid, "matches_found": count})

    db.session.commit()

    # Cel mai bun scor pending per produs (pentru actualizare celula in UI)
    best_scores = {}
    for pid in product_ids:
        best = (
            ProductMatchScore.query
            .filter_by(product_id=pid, status="pending")
            .order_by(ProductMatchScore.score.desc())
            .first()
        )
        if best:
            best_scores[str(pid)] = round(best.score * 100)

    return jsonify({"ok": True, "saved": saved_total, "results": results_summary, "best_scores": best_scores})


# ── Pagina de confirmare ──────────────────────────────────────────────────────

@bp.route("/review")
def review():
    status_filter = request.args.get("status", "pending")
    min_score_filter = request.args.get("min_score", 0.0, type=float)
    competitor_filter = request.args.get("competitor", "")
    page = request.args.get("page", 1, type=int)

    q = ProductMatchScore.query
    if status_filter:
        q = q.filter_by(status=status_filter)
    if min_score_filter > 0:
        q = q.filter(ProductMatchScore.score >= min_score_filter)
    q = q.order_by(ProductMatchScore.score.desc(), ProductMatchScore.created_at.desc())

    pagination = q.paginate(page=page, per_page=50, error_out=False)
    records = pagination.items

    # Preia produsele sursa + candidate
    all_ids = set()
    for r in records:
        all_ids.add(r.product_id)
        all_ids.add(r.matched_product_id)

    products_map = {}
    if all_ids:
        products_map = {p.id: p for p in CompetitorProduct.query.filter(CompetitorProduct.id.in_(all_ids)).all()}

    comp_codes = {p.cod_competitor for p in products_map.values()}
    comp_map = {
        c.internal_code: c.display_name
        for c in Competitor.query.filter(Competitor.internal_code.in_(comp_codes)).all()
    } if comp_codes else {}

    competitors = Competitor.query.order_by(Competitor.internal_code.asc()).all()

    # Statistici
    stats = {
        "pending":   ProductMatchScore.query.filter_by(status="pending").count(),
        "confirmed": ProductMatchScore.query.filter_by(status="confirmed").count(),
        "rejected":  ProductMatchScore.query.filter_by(status="rejected").count(),
    }

    return render_template(
        "match_scores/review.html",
        records=records,
        pagination=pagination,
        products_map=products_map,
        comp_map=comp_map,
        competitors=competitors,
        status_filter=status_filter,
        min_score_filter=min_score_filter,
        competitor_filter=competitor_filter,
        stats=stats,
    )


@bp.route("/scenario-lab", methods=["GET"])
def scenario_lab():
    """
    Laborator pentru testarea scenariilor SKU/titlu/descriere pe unul sau mai multe produse.
    Nu persista rezultate in DB, doar simuleaza scorurile curente.
    """
    from app.services.scoring_engine import run_scoring_for_product

    raw_ids = (request.args.get("source_ids") or request.args.get("product_ids") or "").strip()
    source_ids = _parse_source_ids(raw_ids)
    min_score = request.args.get("min_score", 0.40, type=float)
    per_source_limit = request.args.get("per_source_limit", 10, type=int)
    experiment_competitors = request.args.getlist("experiment_competitors")
    experiment_competitors = [c.strip() for c in experiment_competitors if c and c.strip()]
    selected_competitors = experiment_competitors[:]

    selector_filters = {
        "competitor": request.args.get("competitor", "").strip(),
        "q": request.args.get("q", "").strip(),
        "sort": request.args.get("sort", "title").strip(),
        "direction": request.args.get("direction", "asc").strip(),
        "ai_status": request.args.get("ai_status", "").strip(),
    }
    selector_page = request.args.get("page", 1, type=int)
    selector_per_page = request.args.get("per_page", 50, type=int)
    if selector_per_page not in {50, 100, 200, 400}:
        selector_per_page = 50
    selector_pagination = build_query(selector_filters).paginate(
        page=selector_page,
        per_page=selector_per_page,
        error_out=False,
    )
    selector_products = selector_pagination.items
    selector_score_map = _build_score_map([p.id for p in selector_products])

    rules = MatchingRule.get_active()
    competitors = Competitor.query.order_by(Competitor.internal_code.asc()).all()
    rows = []
    stats = {
        "sources": 0,
        "pairs": 0,
        "avg_score": 0.0,
    }

    if source_ids:
        sources = CompetitorProduct.query.filter(CompetitorProduct.id.in_(source_ids)).all()
        source_map = {p.id: p for p in sources}
        ordered_sources = [source_map[sid] for sid in source_ids if sid in source_map]
        stats["sources"] = len(ordered_sources)

        score_sum = 0.0
        for source in ordered_sources:
            scored = run_scoring_for_product(
                source,
                target_competitors=selected_competitors or None,
                rules=rules,
                min_score=min_score,
            )
            for cand, score, breakdown in scored[:max(per_source_limit, 1)]:
                rows.append({
                    "source": source,
                    "candidate": cand,
                    "score": score,
                    "breakdown": breakdown,
                })
                score_sum += score

        rows.sort(key=lambda item: item["score"], reverse=True)
        stats["pairs"] = len(rows)
        if rows:
            stats["avg_score"] = round(score_sum / len(rows), 3)

    comp_map = {c.internal_code: c.display_name for c in competitors}

    return render_template(
        "match_scores/scenario_lab.html",
        rows=rows,
        selector_products=selector_products,
        selector_pagination=selector_pagination,
        selector_filters=selector_filters,
        selector_per_page=selector_per_page,
        selector_score_map=selector_score_map,
        competitors=competitors,
        comp_map=comp_map,
        source_ids=source_ids,
        min_score=min_score,
        per_source_limit=per_source_limit,
        selected_competitors=selected_competitors,
        experiment_competitors=experiment_competitors,
        stats=stats,
    )


@bp.route("/confirm", methods=["POST"])
def confirm():
    data = request.get_json(silent=True) or {}
    ids = [int(x) for x in (data.get("ids") or []) if str(x).isdigit()]
    if not ids:
        return jsonify({"error": "Niciun ID"}), 400

    from app.models.product_association import ProductAssociation
    from datetime import datetime

    confirmed = 0
    for rid in ids:
        rec = ProductMatchScore.query.get(rid)
        if not rec or rec.status == "confirmed":
            continue
        ProductAssociation.add(rec.product_id, rec.matched_product_id)
        rec.status = "confirmed"
        rec.confirmed_at = datetime.utcnow()
        confirmed += 1

    db.session.commit()
    return jsonify({"ok": True, "confirmed": confirmed})


@bp.route("/reject", methods=["POST"])
def reject():
    data = request.get_json(silent=True) or {}
    ids = [int(x) for x in (data.get("ids") or []) if str(x).isdigit()]
    if not ids:
        return jsonify({"error": "Niciun ID"}), 400

    rejected = 0
    for rid in ids:
        rec = ProductMatchScore.query.get(rid)
        if not rec or rec.status == "rejected":
            continue
        rec.status = "rejected"
        rejected += 1

    db.session.commit()
    return jsonify({"ok": True, "rejected": rejected})


@bp.route("/delete", methods=["POST"])
def delete():
    data = request.get_json(silent=True) or {}
    ids = [int(x) for x in (data.get("ids") or []) if str(x).isdigit()]
    if not ids:
        return jsonify({"error": "Niciun ID"}), 400
    ProductMatchScore.query.filter(ProductMatchScore.id.in_(ids)).delete(synchronize_session=False)
    db.session.commit()
    return jsonify({"ok": True})
