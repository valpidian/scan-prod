"""Selectorii CSS ai unei surse, dintr-un singur loc.

Selectorii sunt configurați în „Scanare site-uri” (`ScrapingConfig`: titlu, SKU, preț, brand, descriere, categorie,
imagine). Câmpul `Competitor.price_selector` este cel mai vechi (doar prețul) și rămâne ca rezervă.
Pagina competitorilor, testul de selector și scanarea manuală a prețului folosesc aceeași regulă:
selectorul din „Scanare site-uri” are prioritate, iar cel vechi se folosește doar dacă acela lipsește.
"""
from app.models.competitor import Competitor
from app.models.scraping_config import ScrapingConfig

FIELD_LABELS = (("title", "titlu"), ("sku", "SKU"), ("pret", "preț"), ("brand", "brand"),
                ("descriere", "descriere"), ("categorie", "categorie"), ("imagine", "imagine"),
                ("unitate", "unitate"), ("stoc", "disponibilitate"), ("pret_vechi", "preț vechi"),
                ("specificatii", "specificații"))
SOURCE_SCAN = "scan"
SOURCE_LEGACY = "competitor"


def _summary(competitor_code, legacy_price_selector, config):
    scan = {k: (v or "").strip() for k, v in (config.selectors() if config else {}).items()}
    configured = [label for key, label in FIELD_LABELS if scan.get(key)]
    if scan.get("pret"):
        price, source = scan["pret"], SOURCE_SCAN
    elif (legacy_price_selector or "").strip():
        price, source = legacy_price_selector.strip(), SOURCE_LEGACY
    else:
        price, source = None, None
    return {"code": competitor_code, "price": price, "price_source": source, "fields": configured,
            "count": len(configured), "configured": bool(price or configured),
            "differs": bool(scan.get("pret") and (legacy_price_selector or "").strip()
                            and scan["pret"] != legacy_price_selector.strip())}


def selector_summary(competitor):
    config = ScrapingConfig.query.filter_by(competitor_code=competitor.internal_code).first()
    return _summary(competitor.internal_code, competitor.price_selector, config)


def selector_summaries(competitors):
    configs = {c.competitor_code: c for c in ScrapingConfig.query.all()}
    return {c.internal_code: _summary(c.internal_code, c.price_selector, configs.get(c.internal_code))
            for c in competitors}


def effective_price_selector(competitor_or_code):
    competitor = (competitor_or_code if isinstance(competitor_or_code, Competitor)
                  else Competitor.query.filter_by(internal_code=competitor_or_code).first())
    if competitor is None:
        return None
    return selector_summary(competitor)["price"]
