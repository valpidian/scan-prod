"""Etapa E3: descoperirea pe paginile-țintă (site sintetic simulat, fără rețea, bază in-memory)."""
import json
import os
import tempfile
import unittest
from unittest import mock

from flask import g

from app import create_app
from app.extensions import db
from app.models.catalog import Brand, BrandAlias, BrandCategory, OwnCategory
from app.models.competitor import Competitor
from app.models.competitor_product import CompetitorProduct
from app.models.discovery import CategoryTargetPage, DiscoveryRun, DiscoverySighting
from app.models.price_history import PriceHistory
from app.models.user import User
from app.services import discovery_service as discovery
from app.services import source_audit_service as audits
from app.services import web_scraping_service
from app.services.brand_catalog_service import CatalogError, merge_brands
from tests.test_security_data import TestConfig

SITE = "https://pompe-bune.ro"


def _product_page(name, brand=None, price="100", mpn=None, gtin=None):
    data = {"@context": "https://schema.org", "@type": "Product", "name": name, "sku": name.split()[-1],
            "offers": {"@type": "Offer", "price": price}}
    if brand:
        data["brand"] = {"@type": "Brand", "name": brand}
    if mpn:
        data["mpn"] = mpn
    if gtin:
        data["gtin13"] = gtin
    return f'<html><head><script type="application/ld+json">{json.dumps(data)}</script></head><body><h1>{name}</h1></body></html>'


def _listing(links, next_url=None):
    items = "".join(f'<li class="product"><a class="woocommerce-LoopProduct-link" href="{href}">x</a></li>'
                    for href in links)
    nav = f'<a class="next page-numbers" href="{next_url}">›</a>' if next_url else ""
    return (f'<html><body><nav><a href="/despre">Despre</a><a href="/produs/din-meniu">Recomandat</a></nav>'
            f'<ul class="products">{items}</ul>{nav}</body></html>')


class _Resp:
    def __init__(self, text, status=200, url=""):
        self.text, self.status_code, self.url, self.headers, self.history = text, status, url, {}, []


class FakeSite:
    def __init__(self):
        self.pages = {
            f"{SITE}/robots.txt": "User-agent: *\nDisallow: /produs/secret\n",
            f"{SITE}/categorie/sub/": _listing(["/produs/p1", "/produs/p2", "/produs/secret", "https://alt.ro/produs/x"],
                                               next_url="/categorie/sub/page/2/"),
            f"{SITE}/categorie/sub/page/2/": _listing(["/produs/p3", "/produs/p4", "/produs/p1"]),
            f"{SITE}/produs/p1": _product_page("Pompa IBO 4SD 8-25", "IBO", mpn="4SD8-25", gtin="5901234123457"),
            f"{SITE}/produs/p2": _product_page("Pompa WILO Star RS25", "Wilo"),
            f"{SITE}/produs/p3": _product_page("Pompa submersibila IBO SWQ 2200 - SKU: SWQ2200", gtin="123"),
            f"{SITE}/produs/p4": _product_page("Pompa Necunoscuta X1", "Noname Pumps"),
        }
        self.requested = []

    def get(self, url, *args, **kwargs):
        self.requested.append(url)
        if url in self.pages:
            return _Resp(self.pages[url], url=url), 3, None
        return _Resp("", status=404, url=url), 3, "HTTP 404"


class PureFunctionTests(unittest.TestCase):
    def test_listing_links_only_from_product_grid(self):
        site = FakeSite()
        links, next_url = discovery.listing_product_links(site.pages[f"{SITE}/categorie/sub/"], f"{SITE}/categorie/sub/",
                                                          "pompe-bune.ro")
        self.assertEqual(links, [f"{SITE}/produs/p1", f"{SITE}/produs/p2", f"{SITE}/produs/secret"])
        self.assertEqual(next_url, f"{SITE}/categorie/sub/page/2/")

    def test_itemlist_fallback(self):
        html = ('<html><head><script type="application/ld+json">' + json.dumps({"@graph": [{
            "@type": "ItemList", "itemListElement": [
                {"@type": "ListItem", "url": f"{SITE}/produs/a"},
                {"@type": "ListItem", "item": {"@id": f"{SITE}/produs/b"}},
                {"@type": "ListItem", "item": "https://alt.ro/produs/c"},
            ]}]}) + '</script></head><body></body></html>')
        links, next_url = discovery.listing_product_links(html, f"{SITE}/c/x", "www.pompe-bune.ro")
        self.assertEqual(links, [f"{SITE}/produs/a", f"{SITE}/produs/b"])
        self.assertIsNone(next_url)

    def test_model_code_and_gtin(self):
        self.assertEqual(discovery.model_code_for("4SD 8-25", None, "x"), "4SD825")
        self.assertEqual(discovery.model_code_for(None, None, "Pompa IBO SWQ - SKU: SWQ2200"), "SWQ2200")
        self.assertEqual(discovery.model_code_for(None, None, "Pompa IBO 4SD 8-25 cu 20 m cablu", "IBO"), "4SD825")
        self.assertEqual(discovery.model_code_for(None, None, "Pompa IBO SWQ 2200 2.2(kW) | 18(m)", "IBO"), "SWQ2200")
        self.assertEqual(discovery.model_code_for(None, None, "Pompa WILO Star RS25/6"), "RS256")
        self.assertEqual(discovery.model_code_for(None, "AB-12", "pompa"), "AB12")
        self.assertIsNone(discovery.model_code_for(None, None, "Pompa de apa 2200 W"))
        self.assertEqual(discovery.valid_gtin("5901234123457"), "5901234123457")
        self.assertIsNone(discovery.valid_gtin("5901234123458"))
        self.assertIsNone(discovery.valid_gtin("123"))

    def test_robots_policy(self):
        site = FakeSite()
        policy = discovery.RobotsPolicy(f"{SITE}/categorie/sub/", site.get)
        self.assertTrue(policy.allowed(f"{SITE}/produs/p1"))
        self.assertFalse(policy.allowed(f"{SITE}/produs/secret"))
        missing = discovery.RobotsPolicy("https://fara-robots.ro/x", lambda url: (_Resp("", 404), 1, None))
        self.assertTrue(missing.allowed("https://fara-robots.ro/orice"))
        down = discovery.RobotsPolicy("https://cazut.ro/x", lambda url: (None, 1, "timeout"))
        self.assertFalse(down.allowed("https://cazut.ro/orice"))


class DiscoveryRunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.TemporaryDirectory()
        root = cls.temp_dir.name
        for key, sub in (("UPLOAD_FOLDER", "uploads"), ("EXPORT_FOLDER", "exports"), ("LOG_FOLDER", "logs")):
            setattr(TestConfig, key, os.path.join(root, sub))
        for key, name in (("APP_LOG_FILE", "app.log"), ("ACCESS_LOG_FILE", "access.log"),
                          ("ERROR_LOG_FILE", "error.log"), ("AUDIT_LOG_FILE", "audit.log")):
            setattr(TestConfig, key, os.path.join(root, "logs", name))
        cls.app = create_app(TestConfig)

    @classmethod
    def tearDownClass(cls):
        with cls.app.app_context():
            db.session.remove()
            db.drop_all()
            db.engine.dispose()
        cls.temp_dir.cleanup()

    def setUp(self):
        self.ctx = self.app.app_context()
        self.ctx.push()
        db.drop_all()
        db.create_all()
        self.site = Competitor(internal_code="CMP1", source_url=SITE, source_host="pompe-bune.ro",
                               display_name="pompe-bune.ro", source_type="competitor")
        self.unapproved = Competitor(internal_code="CMP2", source_url="https://neaprobat.ro",
                                     source_host="neaprobat.ro", display_name="neaprobat.ro", source_type="competitor")
        self.category = OwnCategory(path="Pompe > Submersibile", name="Submersibile", depth=2)
        self.ibo, self.wilo = Brand(name="IBO"), Brand(name="WILO")
        db.session.add_all([self.site, self.unapproved, self.category, self.ibo, self.wilo])
        db.session.flush()
        db.session.add_all([
            BrandAlias(alias="IBO", brand_id=self.ibo.id, status="confirmat", origin="auto"),
            BrandAlias(alias="WILO", brand_id=self.wilo.id, status="confirmat", origin="auto"),
            BrandCategory(brand_id=self.ibo.id, category_id=self.category.id, n_own=3, status="activ", origin="auto"),
        ])
        db.session.commit()
        audits.record_audit(self.site.id, "aprobat", True, True, delay_seconds="0")
        audits.add_target_page(self.category.id, self.site.id, f"{SITE}/categorie/sub/")
        audits.add_target_page(self.category.id, self.unapproved.id, "https://neaprobat.ro/categorie/sub/")

    def tearDown(self):
        db.session.remove()
        self.ctx.pop()

    def _run(self, site=None):
        site = site or FakeSite()
        with mock.patch.object(web_scraping_service, "_get_with_retry", side_effect=site.get):
            run = discovery.start_run(self.category.id, started_by="tester")
            run = discovery.execute_run(run.id)
        return run, site

    def test_run_keeps_only_dictionary_brands_in_matrix(self):
        run, site = self._run()
        self.assertEqual(run.status, "done")
        self.assertEqual((run.pages_total, run.pages_done), (1, 1))  # sursa neaprobată nu se parcurge
        self.assertEqual(run.urls_found, 5)  # p1, p2, secret (pagina 1) + p3, p4 (pagina 2; p1 dublat)
        self.assertEqual(run.skipped_robots, 1)
        self.assertEqual(run.products_scraped, 4)
        self.assertEqual((run.skipped_brand, run.skipped_matrix, run.sightings_kept), (1, 1, 2))
        self.assertNotIn("https://neaprobat.ro/categorie/sub/", site.requested)
        self.assertNotIn(f"{SITE}/produs/din-meniu", site.requested)

    def test_sightings_and_products(self):
        site = FakeSite()
        site.pages[f"{SITE}/produs/p3"] = _product_page("Pompa submersibila IBO SWQ 2200 - SKU: SWQ2200", gtin="123")
        run, _ = self._run(site)
        sightings = {s.product.url: s for s in DiscoverySighting.query.all()}
        self.assertEqual(sorted(sightings), [f"{SITE}/produs/p1", f"{SITE}/produs/p3"])
        p1, p3 = sightings[f"{SITE}/produs/p1"], sightings[f"{SITE}/produs/p3"]
        self.assertEqual((p1.brand_id, p1.category_id, p1.model_code, p1.gtin), (self.ibo.id, self.category.id,
                                                                                 "4SD825", "5901234123457"))
        self.assertEqual((p3.model_code, p3.gtin, p3.product.brand), ("SWQ2200", None, "IBO"))
        self.assertEqual(CompetitorProduct.query.filter_by(cod_competitor="CMP1").count(), 2)
        self.assertIsNotNone(CategoryTargetPage.query.filter_by(competitor_id=self.site.id).one().last_discovered_at)

    def test_rerun_updates_without_duplicates(self):
        self._run()
        site = FakeSite()
        site.pages[f"{SITE}/produs/p1"] = _product_page("Pompa IBO 4SD 8-25", "IBO", price="90", mpn="4SD8-25")
        self._run(site)
        self.assertEqual(DiscoverySighting.query.count(), 2)
        self.assertEqual(CompetitorProduct.query.filter_by(cod_competitor="CMP1").count(), 2)
        self.assertEqual(PriceHistory.query.count(), 1)
        self.assertEqual(DiscoveryRun.query.count(), 2)

    def test_budget_and_single_running(self):
        audits.record_audit(self.site.id, "aprobat", True, True, delay_seconds="0", max_requests_per_run="3")
        run, site = self._run()
        self.assertIn("volum-maxim-atins", run.error_summary)
        self.assertEqual(run.products_scraped, 1)  # două pagini de listare + un produs
        running = discovery.start_run(None)
        with self.assertRaises(CatalogError):
            discovery.start_run(None)
        self.assertEqual(discovery.mark_stale_runs(), 1)
        self.assertEqual(db.session.get(DiscoveryRun, running.id).status, "error")

    def test_stop_request(self):
        site = FakeSite()
        with mock.patch.object(web_scraping_service, "_get_with_retry", side_effect=site.get):
            run = discovery.start_run(self.category.id)
            discovery.request_stop(run.id)
            run = discovery.execute_run(run.id)
        self.assertEqual(run.status, "stopped")
        self.assertEqual(DiscoverySighting.query.count(), 0)

    def test_merge_keeps_sightings(self):
        self._run()
        merge_brands(self.ibo.id, self.wilo.id)
        self.assertEqual({s.brand_id for s in DiscoverySighting.query.all()}, {self.wilo.id})

    def test_routes(self):
        user = User(username="admin1", role="admin", is_active=True)
        user.set_password("synthetic-password")
        db.session.add(user)
        db.session.commit()
        g.pop("current_user", None)
        client = self.app.test_client()
        with client.session_transaction() as sess:
            sess["user_id"] = user.id
        html = client.get("/catalog/discovery").get_data(as_text=True)
        self.assertIn("Pornește descoperirea", html)
        with mock.patch.object(discovery, "run_in_background") as background:
            response = client.post("/catalog/discovery/start", data={"category_id": self.category.id})
        self.assertEqual(response.status_code, 302)
        background.assert_called_once()
        run = DiscoveryRun.query.one()
        self.assertEqual((run.status, run.started_by, run.pages_total), ("running", "admin1", 1))
        self.assertIn("Rulează", client.get("/catalog/discovery").get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
