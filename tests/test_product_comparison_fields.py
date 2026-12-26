"""Câmpurile de produs pentru comparare (DP1/DP2): extragere din pagină, salvare, migrare.

Date sintetice, nicio cerere de rețea; baza de date e temporară.
"""
import json
import time
import unittest
from datetime import datetime
from unittest import mock

from app.extensions import db
from app.models.competitor_product import CompetitorProduct
from app.models.scraping_config import ScrapingConfig
from app.models.scraping_job import ScrapingJob
from app.models.scraping_url import ScrapingUrl
from app.services.product_fields_service import (
    clean_specs, currency_from_text, normalize_availability, normalize_currency, normalize_unit,
    specs_from_html, unit_from_price_text,
)
from app.services.scrape_store_service import store_scrape_result
from app.services.web_scraping_service import parse_product_html
from tests.test_scrape_store import ScrapeTestBase

JSONLD_PAGE = """<html><head><title>Pompa X</title>
<script type="application/ld+json">{"@context":"https://schema.org","@type":"Product","name":"Pompa X 750 W",
"sku":"PX-750","mpn":"MPX750","gtin13":"5941234567890","brand":{"@type":"Brand","name":"Speroni"},
"description":"Pompa submersibila pentru apa curata, cu plutitor.",
"additionalProperty":[{"@type":"PropertyValue","name":"Putere","value":"750","unitText":"W"},
{"@type":"PropertyValue","name":"Debit maxim","value":"13 m3/h"}],
"offers":{"@type":"Offer","price":"899.90","priceCurrency":"RON","availability":"https://schema.org/InStock",
"priceSpecification":[{"@type":"UnitPriceSpecification","priceType":"https://schema.org/ListPrice","price":"1099.00"},
{"@type":"UnitPriceSpecification","unitCode":"H87","price":"899.90"}]}}</script></head>
<body><h1>Pompa X 750 W</h1></body></html>"""

SELECTOR_PAGE = """<html><body><h1>Cablu 3x1.5</h1>
<span class="price">12,50 lei/m</span><span class="old">15,00 lei</span><span class="stock">Stoc epuizat</span>
<table class="specs"><tr><th>Sectiune</th><td>3 x 1,5 mmp</td></tr><tr><th>Tensiune</th><td>450/750 V</td></tr></table>
</body></html>"""


class FieldHelpersTests(unittest.TestCase):
    def test_availability_from_schema_url_and_romanian_text(self):
        cases = {"https://schema.org/InStock": "in_stock", "https://schema.org/OutOfStock": "out_of_stock",
                 "https://schema.org/PreOrder": "preorder", "In stoc": "in_stock", "Stoc epuizat": "out_of_stock",
                 "Indisponibil": "out_of_stock", "La comandă": "backorder", "Precomandă": "preorder",
                 "https://schema.org/LimitedAvailability": "in_stock"}
        for raw, expected in cases.items():
            self.assertEqual(normalize_availability(raw), expected, raw)
        self.assertIsNone(normalize_availability("ceva neclar"))
        self.assertIsNone(normalize_availability(None))

    def test_units_codes_text_and_price_suffix(self):
        self.assertEqual((normalize_unit("H87"), normalize_unit("MTR"), normalize_unit("KGM")), ("buc", "m", "kg"))
        self.assertEqual((normalize_unit("Bucată"), normalize_unit("mp"), normalize_unit("perechi")),
                         ("buc", "m²", "pereche"))
        self.assertIsNone(normalize_unit("culoare rosie"))
        self.assertEqual(unit_from_price_text("12,50 lei/m"), "m")
        self.assertEqual(unit_from_price_text("45 lei / buc"), "buc")
        self.assertEqual(unit_from_price_text("RON/kg 8"), "kg")
        self.assertIsNone(unit_from_price_text("899,90 lei"))

    def test_currency(self):
        self.assertEqual((currency_from_text("249,99 lei"), currency_from_text("12 EUR"), currency_from_text("€ 5")),
                         ("RON", "EUR", "EUR"))
        self.assertEqual((normalize_currency("ron"), normalize_currency("lei")), ("RON", "RON"))
        self.assertIsNone(currency_from_text("249,99"))

    def test_specs_are_cleaned_and_limited(self):
        specs = clean_specs({" Putere : ": " 750   W ", "": "x", "gol": "", "Lung" * 40: "v"})
        self.assertEqual(specs, {"Putere": "750 W"})
        many = clean_specs({f"p{i}": str(i) for i in range(200)})
        self.assertEqual(len(many), 60)

    def test_specs_from_table_definition_list_and_bullets(self):
        from bs4 import BeautifulSoup
        table = BeautifulSoup("<table><tr><th>A</th><td>1</td></tr><tr><td>B</td><td>2</td></tr></table>", "html.parser")
        self.assertEqual(specs_from_html(table), {"A": "1", "B": "2"})
        dl = BeautifulSoup("<dl><dt>Putere</dt><dd>5 kW</dd></dl>", "html.parser")
        self.assertEqual(specs_from_html(dl), {"Putere": "5 kW"})
        ul = BeautifulSoup("<ul><li>Culoare: rosu</li><li>fara separator</li></ul>", "html.parser")
        self.assertEqual(specs_from_html(ul), {"Culoare": "rosu"})
        self.assertEqual(specs_from_html(None), {})


class ParseTests(unittest.TestCase):
    def test_structured_page_gives_all_fields(self):
        result = parse_product_html(JSONLD_PAGE, "https://one.example/p/pompa-x", {"title": "h1", "pret": "jsonld:pret"})
        self.assertEqual((result["moneda"], result["pret"], result["pret_vechi"]), ("RON", 899.9, 1099.0))
        self.assertEqual((result["disponibilitate"], result["unitate"]), ("in_stock", "buc"))
        self.assertEqual((result["gtin"], result["mpn"]), ("5941234567890", "MPX750"))
        self.assertEqual(result["specificatii"], {"Putere": "750 W", "Debit maxim": "13 m3/h"})
        self.assertIn("plutitor", result["descriere"])

    def test_selectors_override_and_price_text_gives_unit_and_currency(self):
        selectors = {"title": "h1", "pret": ".price", "pret_vechi": ".old", "stoc": ".stock",
                     "specificatii": "table.specs"}
        result = parse_product_html(SELECTOR_PAGE, "https://one.example/p/cablu", selectors)
        self.assertEqual((result["pret"], result["pret_vechi"], result["unitate"], result["moneda"]),
                         (12.5, 15.0, "m", "RON"))
        self.assertEqual(result["disponibilitate"], "out_of_stock")
        self.assertEqual(result["specificatii"], {"Sectiune": "3 x 1,5 mmp", "Tensiune": "450/750 V"})

    def test_page_without_extras_leaves_them_empty(self):
        result = parse_product_html("<html><body><h1>Simplu</h1></body></html>", "https://one.example/p/x",
                                    {"title": "h1"})
        for field in ("moneda", "pret_vechi", "unitate", "disponibilitate", "specificatii", "gtin", "mpn"):
            self.assertIsNone(result[field], field)

    def test_invalid_specs_selector_does_not_break_the_scan(self):
        result = parse_product_html(SELECTOR_PAGE, "https://one.example/p/c", {"title": "h1", "specificatii": "[["})
        self.assertEqual(result["title"], "Cablu 3x1.5")


class StoreTests(ScrapeTestBase):
    def _url(self, n=1):
        url = ScrapingUrl(competitor_code="CMP001", url=f"https://one.example/p/{n}", status="pending")
        db.session.add(url)
        db.session.commit()
        return url

    def test_fields_are_saved_and_not_erased_by_a_later_poorer_scan(self):
        with self.app.app_context():
            url = self._url()
            full = parse_product_html(JSONLD_PAGE, url.url, {"title": "h1", "pret": "jsonld:pret"})
            full["sku"] = "PX-750"
            store_scrape_result("CMP001", url, full, datetime.utcnow())
            product = CompetitorProduct.query.filter_by(cod_competitor="CMP001").first()
            self.assertEqual((product.moneda, product.pret_vechi, product.unitate, product.disponibilitate),
                             ("RON", 1099.0, "buc", "in_stock"))
            self.assertEqual((product.gtin, product.mpn), ("5941234567890", "MPX750"))
            self.assertEqual(product.specificatii_dict()["Putere"], "750 W")
            self.assertEqual(product.as_dict()["specificatii"]["Putere"], "750 W")

            poor = {"title": "Pompa X 750 W", "sku": "PX-750", "pret": None}
            store_scrape_result("CMP001", url, poor, datetime.utcnow())
            db.session.refresh(product)
            self.assertEqual((product.moneda, product.unitate, product.gtin), ("RON", "buc", "5941234567890"))
            self.assertEqual(product.pret_vechi, 1099.0)  # pagină fără preț: rămâne ce se știa

            cheaper = {"title": "Pompa X 750 W", "sku": "PX-750", "pret": 899.9}
            store_scrape_result("CMP001", url, cheaper, datetime.utcnow())
            db.session.refresh(product)
            self.assertIsNone(product.pret_vechi)  # reducerea s-a încheiat

    def test_broken_specs_json_does_not_break_display(self):
        with self.app.app_context():
            product = CompetitorProduct(cod_competitor="CMP001", sku="B1", title="B", specificatii="{nu e json")
            self.assertEqual(product.specificatii_dict(), {})
            product.specificatii = json.dumps(["lista"])
            self.assertEqual(product.specificatii_dict(), {})


    def test_activity_overview_reports_field_coverage(self):
        from app.services import activity_service

        with self.app.app_context():
            for index, page in enumerate((JSONLD_PAGE, "<html><body><h1>Simplu</h1></body></html>"), 1):
                url = self._url(index)
                result = parse_product_html(page, url.url, {"title": "h1", "pret": "jsonld:pret"})
                result["sku"] = f"S{index}"
                result["title"] = result["title"] or "Simplu"
                store_scrape_result("CMP001", url, result, datetime.utcnow())
            row = [s for s in activity_service.sources_overview() if s["code"] == "CMP001"][0]
            self.assertEqual(row["coverage"]["unitate"], 50)
            self.assertEqual(row["coverage"]["gtin"], 50)
            self.assertEqual(row["coverage"]["specificatii"], 50)
            self.assertEqual(row["coverage"]["pret"], 50)
            self.assertEqual(row["coverage"]["categorie"], 0)


    def test_fields_job_fills_only_empty_fields_and_never_touches_price_or_title(self):
        class Page:
            text = JSONLD_PAGE

        with self.app.app_context():
            db.session.add(ScrapingConfig(competitor_code="CMP001", sel_title="h1", sel_pret="jsonld:pret", delay=0.0,
                                          randomize_delay=False))
            keep = CompetitorProduct(cod_competitor="CMP001", sku="K1", title="Titlu vechi", pret=50.0,
                                     descriere="Descriere existenta", unitate="set", url="https://one.example/p/1")
            empty = CompetitorProduct(cod_competitor="CMP001", sku="K2", title="Fara date", pret=60.0,
                                      url="https://one.example/p/2")
            full = CompetitorProduct(cod_competitor="CMP001", sku="K3", title="Complet", pret=70.0, descriere="d",
                                     categorie="c", image_url="https://cdn.example/i.jpg", unitate="buc",
                                     disponibilitate="in_stock", gtin="1", specificatii='{"a": "b"}',
                                     url="https://one.example/p/3")
            db.session.add_all([keep, empty, full])
            db.session.flush()
            for number, product in enumerate((keep, empty, full), 1):
                db.session.add(ScrapingUrl(competitor_code="CMP001", url=f"https://one.example/p/{number}",
                                           status="scraped", product_id=product.id))
            db.session.commit()
            from app.routes.scraping import _incomplete_query

            self.assertEqual(_incomplete_query("CMP001").count(), 2)  # produsul complet nu e selectat

        with mock.patch("app.services.web_scraping_service._get_with_retry", return_value=(Page(), 5, None)), \
                mock.patch("app.services.web_scraping_service.make_session", return_value=object()):
            response = self.client.post("/scraping/CMP001/start", json={"mode": "fields"})
            self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
            for _ in range(100):
                with self.app.app_context():
                    job = ScrapingJob.query.filter_by(competitor_code="CMP001").first()
                    finished = job.status != "running"
                if finished:
                    break
                time.sleep(0.1)
        with self.app.app_context():
            job = ScrapingJob.query.filter_by(competitor_code="CMP001").first()
            self.assertEqual((job.mode, job.status, job.total, job.updated, job.errors), ("fields", "done", 2, 2, 0))
            keep, empty, full = (CompetitorProduct.query.filter_by(sku=sku).first() for sku in ("K1", "K2", "K3"))
            self.assertEqual((keep.title, keep.pret, keep.descriere, keep.unitate), ("Titlu vechi", 50.0, "Descriere existenta", "set"))
            self.assertEqual((keep.gtin, keep.disponibilitate), ("5941234567890", "in_stock"))
            self.assertEqual((empty.title, empty.pret, empty.unitate, empty.moneda), ("Fara date", 60.0, "buc", "RON"))
            self.assertEqual(empty.specificatii_dict()["Putere"], "750 W")
            self.assertEqual((full.gtin, full.specificatii), ("1", '{"a": "b"}'))
            self.assertEqual({u.status for u in ScrapingUrl.query}, {"scraped"})
            from app.models.price_history import PriceHistory

            self.assertEqual(PriceHistory.query.count(), 0)


    def test_product_list_filters_for_brand_category_price_missing_and_scan_date(self):
        from datetime import timedelta

        now = datetime.utcnow()
        with self.app.app_context():
            rows = [
                ("A1", "Pompa A", 100.0, "Speroni", "Pompe/Submersibile", "https://c.example/a.jpg", now),
                ("A2", "Pompa B", 300.0, "Dab", "Pompe/Suprafata", None, now - timedelta(days=30)),
                ("A3", "Cablu", None, "Dab", None, "", None),
            ]
            for sku, title, price, brand, category, image, scanned in rows:
                db.session.add(CompetitorProduct(cod_competitor="CMP001", sku=sku, title=title, pret=price, brand=brand,
                                                 categorie=category, image_url=image, imported_at=scanned))
            db.session.commit()

        def skus(**params):
            from app.services.product_search_service import build_query

            base = {"sort": "sku", "direction": "asc"}
            with self.app.app_context():
                return [p.sku for p in build_query({**base, **params})]

        self.assertEqual(skus(brand="Dab"), ["A2", "A3"])
        self.assertEqual(skus(categorie="submers"), ["A1"])
        self.assertEqual(skus(pret_min="150"), ["A2"])
        self.assertEqual(skus(pret_min="50", pret_max="150"), ["A1"])
        self.assertEqual(skus(pret_min="abc"), ["A1", "A2", "A3"])  # valoare invalida: ignorata
        self.assertEqual(skus(lipsa="imagine"), ["A2", "A3"])
        self.assertEqual(skus(lipsa="pret"), ["A3"])
        self.assertEqual(skus(lipsa="categorie"), ["A3"])
        self.assertEqual(skus(lipsa="inexistent"), ["A1", "A2", "A3"])
        self.assertEqual(skus(scanat_inainte=(now - timedelta(days=7)).strftime("%Y-%m-%d")), ["A2", "A3"])
        self.assertEqual(skus(scanat_inainte="31-13-2026"), ["A1", "A2", "A3"])
        self.assertEqual(skus(brand="Dab", lipsa="imagine", pret_min="200"), ["A2"])


if __name__ == "__main__":
    unittest.main()
