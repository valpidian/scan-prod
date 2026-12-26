"""Sănătatea scanării pe sursă: câte produse nu au preț, câte URL-uri au dat eroare, cât de vechi sunt datele.

Doar numărători, în interogări grupate (nu una pe sursă). Pragurile sunt orientative; decizia e a operatorului.
"""
from datetime import datetime, timedelta

from sqlalchemy import case, func

from app.extensions import db
from app.models.competitor_product import CompetitorProduct
from app.models.scraping_job import ScrapingJob
from app.models.scraping_url import ScrapingUrl

STALE_DAYS = 14          # un produs nevăzut de atâtea zile e „învechit”
WARN_NO_PRICE = 0.30     # peste 30% fără preț
WARN_URL_ERRORS = 0.20   # peste 20% dintre URL-uri cu eroare
WARN_STALE = 0.50        # peste 50% învechite


def _share(part, total):
    return (part / total) if total else 0.0


def source_health(codes, now=None):
    """{cod: metrici} pentru fiecare cod cerut; sursele fără date primesc zerouri."""
    now = now or datetime.utcnow()
    cutoff = now - timedelta(days=STALE_DAYS)
    health = {code: {"products": 0, "no_price": 0, "stale": 0, "urls": 0, "url_errors": 0, "url_pending": 0,
                     "last_job_status": None, "last_job_at": None} for code in codes}
    if not health:
        return health

    stale = case((CompetitorProduct.imported_at.is_(None), 1), (CompetitorProduct.imported_at < cutoff, 1), else_=0)
    no_price = case((CompetitorProduct.pret.is_(None), 1), else_=0)
    rows = (db.session.query(CompetitorProduct.cod_competitor, func.count(CompetitorProduct.id),
                             func.sum(no_price), func.sum(stale))
            .filter(CompetitorProduct.cod_competitor.in_(list(health))).group_by(CompetitorProduct.cod_competitor))
    for code, total, missing, old in rows:
        health[code].update(products=total, no_price=int(missing or 0), stale=int(old or 0))

    rows = (db.session.query(ScrapingUrl.competitor_code, ScrapingUrl.status, func.count(ScrapingUrl.id))
            .filter(ScrapingUrl.competitor_code.in_(list(health))).group_by(ScrapingUrl.competitor_code, ScrapingUrl.status))
    for code, status, count in rows:
        health[code]["urls"] += count
        if status == "error":
            health[code]["url_errors"] = count
        elif status == "pending":
            health[code]["url_pending"] = count

    latest = db.session.query(func.max(ScrapingJob.id)).filter(ScrapingJob.competitor_code.in_(list(health)), ScrapingJob.mode.notin_(("images", "fields"))) \
        .group_by(ScrapingJob.competitor_code)
    for job in ScrapingJob.query.filter(ScrapingJob.id.in_(latest)):
        health[job.competitor_code].update(last_job_status=job.status, last_job_at=job.finished_at or job.started_at)

    for item in health.values():
        warnings = []
        if _share(item["no_price"], item["products"]) > WARN_NO_PRICE:
            warnings.append("mulți fără preț")
        if _share(item["url_errors"], item["urls"]) > WARN_URL_ERRORS:
            warnings.append("multe URL-uri cu eroare")
        if _share(item["stale"], item["products"]) > WARN_STALE:
            warnings.append(f"date mai vechi de {STALE_DAYS} zile")
        item["warnings"] = warnings
    return health
