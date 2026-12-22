"""Salvarea rezultatului unei scanări de pagină de produs, într-un singur loc.

Reguli:
- o pagină fără preț (de exemplu stoc epuizat) NU șterge prețul cunoscut: produsul își păstrează
  ultimul preț, iar rezultatul spune că prețul a lipsit;
- o schimbare de preț intră în istoric, iar dacă noul preț atinge pragul `pret_alerta` se creează
  notificarea „Alerta pret” (ca la rescanarea manuală și la importul CSV);
- SKU-ul de rezervă este stabil (codul sursei și ID-ul URL-ului), nu depinde de ordinea scanării.
"""
from datetime import datetime

from app.extensions import db
from app.models.competitor_product import CompetitorProduct
from app.models.price_history import PriceHistory
from app.services.notification_service import create_notification

SOURCE_LABEL = "scraping"


def fallback_sku(competitor_code, scraping_url_id):
    return f"sc-{competitor_code.lower()}-{scraping_url_id}"


def store_scrape_result(competitor_code, scraping_url, result, import_ts):
    """Salvează un rezultat valid (cu titlu) și marchează URL-ul ca scanat. Face commit.

    Întoarce un dicționar: `action` (inserat/actualizat), `product`, `price_changed`, `price_missing`,
    `kept_price` (prețul păstrat când pagina nu mai are preț) și `alerted`.
    """
    sku = result.get("sku") or fallback_sku(competitor_code, scraping_url.id)
    new_price = result.get("pret")
    existing = CompetitorProduct.query.filter_by(cod_competitor=competitor_code, sku=sku).first()
    info = {"price_changed": False, "price_missing": new_price is None, "kept_price": None, "alerted": False}

    if existing:
        if new_price is not None and existing.pret != new_price:
            db.session.add(PriceHistory(product_id=existing.id, pret=new_price, sursa=SOURCE_LABEL))
            info["price_changed"] = True
        if new_price is None:
            info["kept_price"] = existing.pret
        else:
            existing.pret = new_price
        existing.title = result["title"]
        existing.url = scraping_url.url
        if result.get("brand"):
            existing.brand = result["brand"]
        if result.get("descriere"):
            existing.descriere = result["descriere"]
        if result.get("categorie"):
            existing.categorie = result["categorie"]
        existing.imported_at = import_ts
        product, info["action"] = existing, "actualizat"
    else:
        product = CompetitorProduct(
            cod_competitor=competitor_code, sku=sku, title=result["title"], pret=new_price,
            brand=result.get("brand"), descriere=result.get("descriere"), categorie=result.get("categorie"),
            url=scraping_url.url, imported_at=import_ts,
        )
        db.session.add(product)
        db.session.flush()
        info["action"] = "inserat"

    scraping_url.product_id = product.id
    scraping_url.status = "scraped"
    scraping_url.error_msg = None
    scraping_url.scraped_at = datetime.utcnow()
    db.session.commit()

    if info["price_changed"] and product.pret_alerta and new_price <= product.pret_alerta:
        create_notification(
            "Alerta pret",
            f"#{product.id} {product.title[:50]} → {new_price:.2f} lei (prag: {product.pret_alerta:.2f} lei)",
            "warning",
        )
        info["alerted"] = True
    info["product"] = product
    return info
