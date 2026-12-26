"""Imaginea produsului la scanare și selectorii unei surse văzuți la fel în „Competitori” și „Scanare site-uri”.

Date sintetice, SQLite temporar, fără rețea (paginile sunt șiruri HTML).
"""
import unittest
from datetime import datetime

from app.extensions import db
from app.models.competitor_product import CompetitorProduct
from app.models.scraping_config import ScrapingConfig
from app.models.scraping_url import ScrapingUrl
from app.services.scrape_store_service import store_scrape_result
from app.services.selector_service import effective_price_selector
from app.services.web_scraping_service import auto_discover_selectors, parse_product_html
from tests.test_scrape_store import ScrapeTestBase, page

URL = "https://one.example/p/1"
TITLE = "<h1>Produs</h1>"


def html(head="", body=""):
    return f"<html><head>{head}</head><body>{TITLE}{body}</body></html>"


def image_of(markup, selector=None):
    selectors = {"title": "h1"}
    if selector:
        selectors["imagine"] = selector
    return parse_product_html(markup, URL, selectors)["imagine"]


class ImageExtractionTests(unittest.TestCase):
    def test_json_ld_string_list_and_image_object(self):
        def ld(value):
            return html('<script type="application/ld+json">{"@type":"Product","name":"P","image":%s}</script>' % value)

        self.assertEqual(image_of(ld('"https://cdn.example/a.jpg"')), "https://cdn.example/a.jpg")
        self.assertEqual(image_of(ld('["https://cdn.example/b.jpg","https://cdn.example/c.jpg"]')),
                         "https://cdn.example/b.jpg")
        self.assertEqual(image_of(ld('{"@type":"ImageObject","url":"https://cdn.example/d.jpg"}')),
                         "https://cdn.example/d.jpg")

    def test_open_graph_is_the_fallback_and_relative_urls_become_absolute(self):
        self.assertEqual(image_of(html('<meta property="og:image" content="https://cdn.example/og.jpg">')),
                         "https://cdn.example/og.jpg")
        self.assertEqual(image_of(html('<meta property="og:image" content="/media/x.jpg">')),
                         "https://one.example/media/x.jpg")

    def test_configured_selector_wins_over_metadata(self):
        markup = html('<meta property="og:image" content="https://cdn.example/og.jpg">',
                      '<div class="gal"><img data-src="/media/zoom.jpg" src="/media/small.jpg"></div>')
        self.assertEqual(image_of(markup, ".gal img"), "https://one.example/media/zoom.jpg")
        self.assertEqual(image_of(markup, ".gal"), "https://one.example/media/zoom.jpg")

    def test_selector_without_result_falls_back_to_metadata(self):
        markup = html('<meta property="og:image" content="https://cdn.example/og.jpg">')
        self.assertEqual(image_of(markup, ".nu-exista img"), "https://cdn.example/og.jpg")

    def test_unusable_values_are_rejected(self):
        self.assertIsNone(image_of(html('<meta property="og:image" content="data:image/png;base64,AAAA">')))
        self.assertIsNone(image_of(html('<meta property="og:image" content="javascript:alert(1)">')))
        self.assertIsNone(image_of(html()))

    def test_discovery_proposes_an_image_selector(self):
        class Resp:
            text = html('<meta property="og:image" content="https://cdn.example/og.jpg">',
                        '<div class="product-image"><img src="/m/p.jpg"></div>')
            status_code = 200
            headers = {}
            url = URL
            history = []

        from unittest import mock
        with mock.patch("app.services.web_scraping_service._get_with_retry", return_value=(Resp(), 5, None)), \
                mock.patch("app.services.web_scraping_service._response_debug", return_value={}):
            result = auto_discover_selectors(URL, session=object())
        image = result["imagine"]
        self.assertEqual(image["source"], "metadata")
        self.assertIn("og:image", image["selector"])
        self.assertTrue(any(c["source"] == "css" for c in image["candidates"]))


class ImageStoreTests(ScrapeTestBase):
    def store(self, url_id, result):
        with self.app.app_context():
            url = db.session.get(ScrapingUrl, url_id)
            return store_scrape_result("CMP001", url, result, datetime(2026, 12, 25))["product"].id

    def image(self, product_id):
        with self.app.app_context():
            return db.session.get(CompetitorProduct, product_id).image_url

    def test_image_is_stored_updated_and_kept_when_a_scan_has_none(self):
        url_id = self.add_url()
        product_id = self.store(url_id, page(imagine="https://cdn.example/a.jpg"))
        self.assertEqual(self.image(product_id), "https://cdn.example/a.jpg")
        self.store(url_id, page(imagine=None))
        self.assertEqual(self.image(product_id), "https://cdn.example/a.jpg")
        self.store(url_id, page(imagine="https://cdn.example/b.jpg"))
        self.assertEqual(self.image(product_id), "https://cdn.example/b.jpg")

    def test_product_pages_show_the_image(self):
        url_id = self.add_url()
        product_id = self.store(url_id, page(imagine="https://cdn.example/a.jpg"))
        listing = self.client.get("/products/").get_data(as_text=True)
        self.assertIn('class="prod-thumb" src="https://cdn.example/a.jpg"', listing)
        self.assertIn('referrerpolicy="no-referrer"', listing)
        detail = self.client.get(f"/products/{product_id}").get_data(as_text=True)
        self.assertIn('src="https://cdn.example/a.jpg"', detail)

    def test_product_without_image_has_no_broken_image_tag(self):
        product_id = self.store(self.add_url(), page())
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(self.client.get("/products/").get_data(as_text=True), "html.parser")
        self.assertEqual(soup.select("tbody img.prod-thumb"), [])
        self.assertNotIn('class="prod-image"', self.client.get(f"/products/{product_id}").get_data(as_text=True))


class SelectorConfigTests(ScrapeTestBase):
    def set_config(self, **fields):
        with self.app.app_context():
            config = ScrapingConfig.query.filter_by(competitor_code="CMP001").first() \
                or ScrapingConfig(competitor_code="CMP001")
            for key, value in fields.items():
                setattr(config, key, value)
            db.session.add(config)
            db.session.commit()

    def test_competitors_list_shows_selectors_configured_in_scanning(self):
        page_html = self.client.get("/competitors/").get_data(as_text=True)
        self.assertIn("Neconfigurat", page_html)
        self.assertNotIn("neconfgurat", page_html)
        self.set_config(sel_pret=".price", sel_title="h1", sel_imagine=".gal img")
        page_html = self.client.get("/competitors/").get_data(as_text=True)
        self.assertNotIn("Neconfigurat", page_html)
        self.assertIn(".price", page_html)
        self.assertIn("3 selectori in Scanare site-uri", page_html)

    def test_legacy_price_selector_is_shown_with_a_hint_to_finish_in_scanning(self):
        with self.app.app_context():
            from app.models.competitor import Competitor
            Competitor.query.filter_by(internal_code="CMP001").first().price_selector = ".old"
            db.session.commit()
        page_html = self.client.get("/competitors/").get_data(as_text=True)
        self.assertIn(".old", page_html)
        self.assertIn("Completeaza in Scanare site-uri", page_html)
        self.assertNotIn("0 selectori", page_html)

    def test_detail_uses_scanning_price_selector_and_enables_the_scraper(self):
        self.set_config(sel_pret=".price")
        detail = self.client.get("/competitors/CMP001").get_data(as_text=True)
        self.assertIn('value=".price"', detail)
        self.assertNotIn("Selectorul CSS nu este configurat", detail)

    def test_scanning_selector_has_priority_over_the_legacy_one(self):
        with self.app.app_context():
            from app.models.competitor import Competitor
            competitor = Competitor.query.filter_by(internal_code="CMP001").first()
            self.assertIsNone(effective_price_selector(competitor))
            competitor.price_selector = ".old"
            db.session.commit()
            self.assertEqual(effective_price_selector("CMP001"), ".old")
        self.set_config(sel_pret=".new")
        with self.app.app_context():
            self.assertEqual(effective_price_selector("CMP001"), ".new")

    def test_saving_in_competitors_updates_the_scanning_config(self):
        response = self.client.post("/competitors/CMP001/save", data={
            "display_name": "One", "source_type": "competitor", "price_selector": ".p", "is_active": "1"})
        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            self.assertEqual(ScrapingConfig.query.filter_by(competitor_code="CMP001").first().sel_pret, ".p")

    def test_saving_scanning_config_without_image_field_keeps_the_image_selector(self):
        self.set_config(sel_imagine=".gal img")
        self.client.post("/scraping/CMP001/save", data={"sel_title": "h1"})
        with self.app.app_context():
            config = ScrapingConfig.query.filter_by(competitor_code="CMP001").first()
            self.assertEqual((config.sel_title, config.sel_imagine), ("h1", ".gal img"))
        self.client.post("/scraping/CMP001/save", data={"sel_title": "h1", "sel_imagine": ""})
        with self.app.app_context():
            self.assertIsNone(ScrapingConfig.query.filter_by(competitor_code="CMP001").first().sel_imagine)

    def test_scanning_page_offers_the_image_selector(self):
        config_page = self.client.get("/scraping/CMP001").get_data(as_text=True)
        self.assertIn('name="sel_imagine"', config_page)
        self.assertIn("ab-sel_imagine", config_page)


if __name__ == "__main__":
    unittest.main()
