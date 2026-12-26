"""Activitatea aplicației: ce rulează acum, ce s-a terminat de curând și ce cere atenția operatorului.

Doar citire, din tabelele existente (scraping_jobs, scraping_logs, scraping_urls, discovery_runs).
Nu se logează și nu se întorc conținuturi de produs: numai numărători, coduri de sursă și mesaje scurte de stare.
"""
import re
from datetime import datetime

from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db
from app.models.competitor import Competitor
from app.models.scraping_job import ScrapingJob
from app.models.scraping_log import ScrapingLog
from app.models.scraping_url import ScrapingUrl

STUCK_SECONDS = 300      # fără nicio intrare în jurnal de 5 minute → „posibil blocat”
MAX_MESSAGE = 160
_TOTAL_RE = re.compile(r"Job pornit:\s*(\d+)\s*URL")
_PER_URL_STATUSES = ("ok", "error", "skip")


def _seconds(since, now):
    return max(0, int((now - since).total_seconds())) if since else None


def _short(text, limit=MAX_MESSAGE):
    text = (text or "").strip().replace("\n", " ")
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _names(codes):
    if not codes:
        return {}
    rows = Competitor.query.filter(Competitor.internal_code.in_(list(codes))).all()
    return {row.internal_code: row.display_name for row in rows}


def _eta(processed, total, elapsed):
    """(URL/minut, secunde rămase) sau (None, None) cât timp nu există destule date."""
    if not processed or not total or not elapsed or elapsed < 20:
        return None, None
    rate = processed / (elapsed / 60.0)
    remaining = max(0, total - processed)
    return round(rate, 1), (int(remaining / rate * 60) if rate > 0 else None)


def _scraping_active(now):
    jobs = ScrapingJob.query.filter_by(status="running").order_by(ScrapingJob.started_at).all()
    if not jobs:
        return []
    job_ids = [job.job_id for job in jobs]
    names = _names({job.competitor_code for job in jobs})

    counts = {}
    for job_id, status, count in (db.session.query(ScrapingLog.job_id, ScrapingLog.status, func.count(ScrapingLog.id))
                                  .filter(ScrapingLog.job_id.in_(job_ids)).group_by(ScrapingLog.job_id, ScrapingLog.status)):
        counts.setdefault(job_id, {})[status] = count

    pending = dict(db.session.query(ScrapingUrl.competitor_code, func.count(ScrapingUrl.id))
                   .filter(ScrapingUrl.status == "pending",
                           ScrapingUrl.competitor_code.in_([job.competitor_code for job in jobs]))
                   .group_by(ScrapingUrl.competitor_code))

    items = []
    for job in jobs:
        per_status = counts.get(job.job_id, {})
        errors = per_status.get("error", 0)
        processed = sum(per_status.get(name, 0) for name in _PER_URL_STATUSES)
        first = (ScrapingLog.query.filter_by(job_id=job.job_id, status="start").order_by(ScrapingLog.id).first())
        match = _TOTAL_RE.search(first.message or "") if first else None
        total = int(match.group(1)) if match else processed + pending.get(job.competitor_code, 0)
        last = ScrapingLog.query.filter_by(job_id=job.job_id).order_by(ScrapingLog.id.desc()).first()
        last_at = last.created_at if last else job.started_at
        elapsed = _seconds(job.started_at, now)
        idle = _seconds(last_at, now)
        rate, eta = _eta(processed, total, elapsed)
        items.append({
            "kind": "scraping", "mode": job.mode or "full", "key": f"scraping:{job.job_id}", "code": job.competitor_code,
            "label": names.get(job.competitor_code) or job.competitor_code,
            "job_id": job.job_id, "elapsed": elapsed, "idle": idle,
            "stuck": bool(idle is not None and idle > STUCK_SECONDS),
            "processed": processed, "total": total, "ok": per_status.get("ok", 0), "errors": errors,
            "percent": min(100, round(processed * 100 / total)) if total else 0,
            "rate_per_min": rate, "eta": eta,
            "stop_requested": bool(job.stop_requested),
            "last_message": _short(last.message) if last else None,
            "endpoint": "scraping.config_view", "params": {"code": job.competitor_code},
        })
    return items


def _discovery_active(now):
    from app.models.discovery import DiscoveryRun, RUN_RUNNING

    runs = DiscoveryRun.query.filter_by(status=RUN_RUNNING).order_by(DiscoveryRun.started_at).all()
    items = []
    for run in runs:
        total = run.pages_total or 0
        elapsed = _seconds(run.started_at, now)
        _, eta = _eta(run.pages_done, total, elapsed)
        items.append({
            "kind": "discovery", "key": f"discovery:{run.id}", "run_id": run.id,
            "label": f"Descoperire #{run.id}" + (f" · {run.category.name}" if run.category else ""),
            "elapsed": elapsed, "idle": None, "stuck": False,
            "processed": run.pages_done or 0, "total": total, "errors": run.errors or 0,
            "percent": min(100, round((run.pages_done or 0) * 100 / total)) if total else 0,
            "detail": f"{run.products_scraped or 0} produse citite · {run.urls_found or 0} URL-uri găsite",
            "rate_per_min": None, "eta": eta, "started_by": run.started_by,
            "endpoint": "catalog.discovery", "params": {},
        })
    return items


def _safe(fn, *args):
    try:
        return fn(*args)
    except SQLAlchemyError:
        db.session.rollback()
        return []


def active_processes(now=None):
    now = now or datetime.utcnow()
    return _safe(_scraping_active, now) + _safe(_discovery_active, now)


def live_by_code(now=None):
    """{cod sursă: {mode, percent, stuck}} pentru scanările în curs; folosit de listele de surse."""
    live = {}
    for item in _safe(_scraping_active, now or datetime.utcnow()):
        live[item["code"]] = {"mode": item["mode"], "percent": item["percent"], "stuck": item["stuck"]}
    return live


def active_count(now=None):
    """Numărul de procese active și al celor posibil blocate; fără interogări pe jurnal (pentru bara de sus)."""
    now = now or datetime.utcnow()
    try:
        running = ScrapingJob.query.filter_by(status="running").count()
        from app.models.discovery import DiscoveryRun, RUN_RUNNING

        running += DiscoveryRun.query.filter_by(status=RUN_RUNNING).count()
    except SQLAlchemyError:
        db.session.rollback()
        return {"active": 0, "stuck": 0}
    stuck = 0
    if running:
        for job in ScrapingJob.query.filter_by(status="running"):
            last_at = (db.session.query(func.max(ScrapingLog.created_at)).filter(ScrapingLog.job_id == job.job_id).scalar()
                       or job.started_at)
            if (_seconds(last_at, now) or 0) > STUCK_SECONDS:
                stuck += 1
    return {"active": running, "stuck": stuck}


def recent_processes(limit=12, now=None):
    now = now or datetime.utcnow()
    rows = []
    try:
        jobs = (ScrapingJob.query.filter(ScrapingJob.status != "running")
                .order_by(ScrapingJob.started_at.desc()).limit(limit).all())
        names = _names({job.competitor_code for job in jobs})
        for job in jobs:
            rows.append({
                "kind": "scraping", "mode": job.mode or "full",
                "label": (names.get(job.competitor_code) or job.competitor_code)
                         + {"images": " · imagini", "fields": " · completare câmpuri"}.get(job.mode, ""),
                "status": job.status, "started": job.started_at, "finished": job.finished_at,
                "duration": _seconds(job.started_at, job.finished_at) if job.finished_at else None,
                "ago": _seconds(job.finished_at or job.started_at, now),
                "summary": (f"{job.total or 0} URL-uri · {job.updated or 0} imagini găsite" if job.mode == "images"
                            else f"{job.total or 0} URL-uri · {job.updated or 0} produse completate" if job.mode == "fields"
                            else f"{job.total or 0} URL-uri · {job.inserted or 0} noi · {job.updated or 0} actualizate"),
                "errors": job.errors or 0,
                "endpoint": "scraping.config_view", "params": {"code": job.competitor_code},
            })
    except SQLAlchemyError:
        db.session.rollback()
    try:
        from app.models.discovery import DiscoveryRun, RUN_RUNNING

        runs = (DiscoveryRun.query.filter(DiscoveryRun.status != RUN_RUNNING)
                .order_by(DiscoveryRun.started_at.desc()).limit(limit).all())
        for run in runs:
            rows.append({
                "kind": "discovery", "label": f"Descoperire #{run.id}", "status": run.status,
                "started": run.started_at, "finished": run.finished_at,
                "duration": _seconds(run.started_at, run.finished_at) if run.finished_at else None,
                "ago": _seconds(run.finished_at or run.started_at, now),
                "summary": f"{run.pages_done or 0}/{run.pages_total or 0} pagini · {run.products_scraped or 0} produse",
                "errors": run.errors or 0, "endpoint": "catalog.discovery", "params": {},
            })
    except SQLAlchemyError:
        db.session.rollback()
    rows.sort(key=lambda row: row["finished"] or row["started"], reverse=True)
    for row in rows:
        row.pop("started", None)
        row.pop("finished", None)
    return rows[:limit]


def attention_items():
    """Ce așteaptă o decizie sau o acțiune, în ordinea utilității. Fiecare element are un link spre locul unde se rezolvă."""
    from app.services import guide_service
    from app.services.scrape_health_service import source_health

    try:
        facts = guide_service.collect_facts()
    except SQLAlchemyError:
        db.session.rollback()
        return []

    def n(key):
        return facts.get(key) or 0

    items = []
    if n("error_urls"):
        items.append({"level": "warning", "text": f"{n('error_urls')} URL-uri au dat eroare la scanare",
                      "label": "Vezi sursele", "endpoint": "scraping.index", "params": {}})
    if n("pending_urls"):
        where = facts.get("pending_code")
        items.append({"level": "info", "text": f"{n('pending_urls')} URL-uri așteaptă scanarea",
                      "label": "Pornește scanarea" if where else "Scanare site-uri",
                      "endpoint": "scraping.config_view" if where else "scraping.index",
                      "params": {"code": where} if where else {}})
    if n("products_with_gaps"):
        items.append({"level": "info", "text": f"{n('products_with_gaps')} produse fără brand sau categorie",
                      "label": "Completează", "endpoint": "products.list_view", "params": {}})
    if n("aliases_proposed"):
        items.append({"level": "info", "text": f"{n('aliases_proposed')} alias-uri de brand propuse, de confirmat",
                      "label": "Confirmă", "endpoint": "catalog.brands", "params": {}})
    if n("candidates_to_review"):
        items.append({"level": "info", "text": f"{n('candidates_to_review')} candidați noi de revizuit",
                      "label": "Revizuiește", "endpoint": "catalog.review", "params": {}})
    if n("unassociated_external"):
        items.append({"level": "muted", "text": f"{n('unassociated_external')} produse externe fără asociere",
                      "label": "Asociază", "endpoint": "products.list_view", "params": {}})

    try:
        codes = [c.internal_code for c in Competitor.query.all()]
        for code, data in sorted(source_health(codes).items()):
            if data["warnings"] and data["products"]:
                items.append({"level": "warning", "text": f"Sursa {code}: " + ", ".join(data["warnings"]),
                              "label": "Deschide", "endpoint": "scraping.config_view", "params": {"code": code}})
    except SQLAlchemyError:
        db.session.rollback()
    return items[:12]


COVERAGE_FIELDS = (("pret", "Preț"), ("descriere", "Descriere"), ("categorie", "Categorie"), ("image_url", "Imagine"),
                   ("unitate", "Unitate"), ("disponibilitate", "Stoc"), ("gtin", "GTIN"), ("specificatii", "Specificații"))


def sources_overview(active=None, now=None):
    """Un rând pe sursă: ce se întâmplă acum, cât din produse au preț și imagine, ce așteaptă scanarea.

    Interogări grupate (nu una pe sursă), ca pagina să rămână rapidă și cu zeci de surse.
    """
    from sqlalchemy import case

    from app.models.competitor_product import CompetitorProduct

    now = now or datetime.utcnow()
    competitors = Competitor.query.order_by(Competitor.internal_code).all()
    if not competitors:
        return []
    codes = [c.internal_code for c in competitors]
    cp = CompetitorProduct
    rows = {code: {"products": 0, "with_price": 0, "with_image": 0, "urls_pending": 0, "urls_error": 0,
                   "urls_scraped": 0, "images_missing": 0, "fields_missing": 0, "coverage": {}} for code in codes}
    try:
        has_image = case(((cp.image_url.isnot(None)) & (cp.image_url != ""), 1), else_=0)
        has_price = case((cp.pret.isnot(None), 1), else_=0)
        for code, total, priced, imaged in (db.session.query(cp.cod_competitor, func.count(cp.id), func.sum(has_price),
                                                              func.sum(has_image)).group_by(cp.cod_competitor)):
            if code in rows:
                rows[code].update(products=total, with_price=int(priced or 0), with_image=int(imaged or 0))
        filled = [func.sum(case((getattr(cp, name).isnot(None) & (getattr(cp, name) != ""), 1), else_=0))
                  for name, _ in COVERAGE_FIELDS if name != "pret"]
        names = [name for name, _ in COVERAGE_FIELDS if name != "pret"]
        for code, total, *counts in db.session.query(cp.cod_competitor, func.count(cp.id), *filled) \
                .group_by(cp.cod_competitor):
            if code in rows and total:
                rows[code]["coverage"] = {name: round(int(count or 0) * 100 / total) for name, count in zip(names, counts)}
        for code, status, count in (db.session.query(ScrapingUrl.competitor_code, ScrapingUrl.status, func.count(ScrapingUrl.id))
                                    .group_by(ScrapingUrl.competitor_code, ScrapingUrl.status)):
            if code in rows and status in ("pending", "error", "scraped"):
                rows[code]["urls_" + status] = count
        for code, count in (db.session.query(ScrapingUrl.competitor_code, func.count(ScrapingUrl.id))
                            .join(cp, cp.id == ScrapingUrl.product_id)
                            .filter(ScrapingUrl.status == "scraped", (cp.image_url.is_(None)) | (cp.image_url == ""))
                            .group_by(ScrapingUrl.competitor_code)):
            if code in rows:
                rows[code]["images_missing"] = count
        incomplete = [(getattr(cp, name).is_(None)) | (getattr(cp, name) == "")
                      for name in ("image_url", "descriere", "categorie", "unitate", "disponibilitate", "gtin",
                                   "specificatii")]
        any_empty = incomplete[0]
        for condition in incomplete[1:]:
            any_empty = any_empty | condition
        for code, count in (db.session.query(ScrapingUrl.competitor_code, func.count(ScrapingUrl.id))
                            .join(cp, cp.id == ScrapingUrl.product_id)
                            .filter(ScrapingUrl.status == "scraped", any_empty)
                            .group_by(ScrapingUrl.competitor_code)):
            if code in rows:
                rows[code]["fields_missing"] = count
        latest = (db.session.query(func.max(ScrapingJob.id)).group_by(ScrapingJob.competitor_code))
        last_jobs = {job.competitor_code: job for job in ScrapingJob.query.filter(ScrapingJob.id.in_(latest))}
    except SQLAlchemyError:
        db.session.rollback()
        last_jobs = {}

    running = {item["code"]: item for item in (active if active is not None else active_processes(now))
               if item["kind"] == "scraping"}
    result = []
    for comp in competitors:
        code, data = comp.internal_code, rows[comp.internal_code]
        job, live = last_jobs.get(code), running.get(code)
        data.update(
            code=code, name=comp.display_name, host=comp.source_host, is_active=bool(comp.is_active),
            source_type=comp.source_type,
            image_percent=round(data["with_image"] * 100 / data["products"]) if data["products"] else 0,
            price_percent=round(data["with_price"] * 100 / data["products"]) if data["products"] else 0,
            coverage=({"pret": round(data["with_price"] * 100 / data["products"]), **data["coverage"]}
                      if data["products"] and data["coverage"] else {}),
            live=({"mode": live["mode"], "percent": live["percent"], "processed": live["processed"], "total": live["total"],
                   "stuck": live["stuck"]} if live else None),
            last_status=(job.status if job and job.status != "running" else None),
            last_mode=(job.mode if job else None),
            last_ago=_seconds(job.finished_at or job.started_at, now) if job and job.status != "running" else None,
            can_scan_images=data["images_missing"] > 0,
            can_complete_fields=data["fields_missing"] > 0,
        )
        result.append(data)
    return result


def snapshot(now=None):
    now = now or datetime.utcnow()
    active = active_processes(now)
    return {"active": active, "sources": _safe(sources_overview, active, now), "recent": recent_processes(now=now),
            "attention": attention_items()}
