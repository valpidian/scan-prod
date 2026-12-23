"""Biblioteca de profiluri de site: recunoaștere, evaluare, profiluri, rute și unelte MCP.

Pagini sintetice; descărcarea e înlocuită (fără rețea), bază in-memory.
"""
import json
import os
import tempfile
import unittest
from unittest import mock

from flask import g

from app import create_app
from app.extensions import db
from app.models.competitor import Competitor
from app.models.scraping_config import ScrapingConfig
from app.models.scraping_url import ScrapingUrl
from app.models.site_profile import SiteProfile, SourcePlatform
from app.models.user import User
from app.services import settings_service
from app.services import site_profile_service as profiles
from app.services.mcp import access
from tests.test_security_data import TestConfig

SITE = "https://pompe-test.ro"


def woo_page(i, with_jsonld=True):
    jsonld = ""
    if with_jsonld:
        jsonld = ('<script type="application/ld+json">{"@context":"https://schema.org","@type":"Product",'
                  f'"name":"Pompa IBO 4SD {i}","sku":"SKU-{i}","brand":{{"@type":"Brand","name":"IBO"}},'
                  f'"description":"Descriere lungă pentru produsul {i}, cu detalii tehnice.",'
                  f'"offers":{{"@type":"Offer","price":"{100 + i}.00","priceCurrency":"RON"}}}}</script>')
    return (
        '<html><head><title>Magazin Pompe</title><meta name="generator" content="WooCommerce 8.2">'
        '<link rel="stylesheet" href="/wp-content/plugins/woocommerce/assets/css/woocommerce.css">'
        f'{jsonld}</head><body class="woocommerce single-product">'
        '<h1 class="site-title">Magazin Pompe</h1>'
        f'<div class="summary"><h1 class="product_title">Pompa IBO 4SD {i}</h1>'
        f'<p class="price"><span class="woocommerce-Price-amount">{100 + i},00 lei</span></p>'
        f'<div class="product_meta"><span class="sku">SKU-{i}</span></div></div></body></html>'
    )


SITEMAP = '<?xml version="1.0"?><urlset><url><loc>https://pompe-test.ro/produs/a</loc></url></urlset>'
INDEX = '<?xml version="1.0"?><sitemapindex><sitemap><loc>https://pompe-test.ro/product-sitemap.xml</loc></sitemap></sitemapindex>'


def fake_site(pages: dict):
    """Funcție fetch(url) → (html, antete, cookie-uri, eroare) peste un dicționar de pagini."""
    def fetch(url, session=None, timeout=15):
        if url in pages:
            return pages[url], {"Content-Type": "text/html"}, "woocommerce_items_in_cart=", None
        return None, {}, "", "HTTP 404"
    return fetch


class DetectionTests(unittest.TestCase):
    def test_platforms(self):
        woo = profiles.detect_platform(woo_page(1))
        self.assertEqual(woo.platform, "woocommerce")
        self.assertGreater(woo.confidence, 0.5)
        self.assertTrue(woo.structured["jsonld_product"])
        presta = profiles.detect_platform('<meta name="generator" content="PrestaShop"><script>var prestashop = {}</script>')
        self.assertEqual(presta.platform, "prestashop")
        shop = profiles.detect_platform("<html></html>", headers={"X-ShopId": "1", "X-Shopify-Stage": "production"})
        self.assertEqual(shop.platform, "shopify")
        magento = profiles.detect_platform('<div data-mage-init=\'{"x":1}\'></div><script src="/static/version123/mage/cookies.js">')
        self.assertEqual(magento.platform, "magento")
        self.assertIsNone(profiles.detect_platform("<html><body>simplu</body></html>").platform)
        # Doar WordPress, fără WooCommerce: nu e suficient.
        self.assertIsNone(profiles.detect_platform('<link href="/wp-content/themes/x/style.css">').platform)

    def test_merge(self):
        merged = profiles.merge_detections([profiles.detect_platform('<link href="/wp-content/x">'),
                                            profiles.detect_platform('<div class="woocommerce-product-gallery">'
                                                                     '<div class="woocommerce">')])
        self.assertEqual(merged.platform, "woocommerce")

    def test_find_sitemaps(self):
        pages = {SITE + "/robots.txt": "User-agent: *\nSitemap: https://pompe-test.ro/sitemap_index.xml\n",
                 SITE + "/sitemap_index.xml": INDEX, SITE + "/product-sitemap.xml": SITEMAP}
        found = profiles.find_sitemaps(SITE + "/", "woocommerce", fetch=lambda u: fake_site(pages)(u))
        self.assertEqual([f["url"] for f in found], [SITE + "/sitemap_index.xml", SITE + "/product-sitemap.xml"])
        self.assertEqual(found[0]["kind"], "index")
        self.assertEqual(found[0]["origin"], "robots.txt")


class EvaluationTests(unittest.TestCase):
    def test_structured_beats_generic_selector(self):
        pages = [(f"{SITE}/produs/{i}", woo_page(i)) for i in range(1, 5)]
        sets = [{"name": profiles.SET_CURRENT, "origin": "actual",
                 "selectors": {"title": "h1", "pret": "", "sku": "", "brand": "", "categorie": "", "descriere": ""}},
                {"name": profiles.SET_STRUCTURED, "origin": "structurat", "selectors": dict(profiles.STRUCTURED_SELECTORS)},
                {"name": "Woo", "origin": "platformă:woocommerce",
                 "selectors": dict(profiles.PLATFORMS["woocommerce"]["selectors"])}]
        result = profiles.evaluate_sets(pages, sets)
        self.assertEqual(result["pages"], 4)
        title_rows = {r["set"]: r for r in result["fields"]["title"]}
        self.assertLess(title_rows[profiles.SET_CURRENT]["score"], 0.5)  # „Magazin Pompe” pe toate paginile
        self.assertIn("aceeași valoare", title_rows[profiles.SET_CURRENT]["warning"])
        self.assertEqual(title_rows["Woo"]["score"], 1.0)
        rec = result["recommended"]
        self.assertEqual(rec["title"]["score"], 1.0)
        self.assertTrue(rec["title"]["improves"])
        self.assertEqual(rec["pret"]["score"], 1.0)
        self.assertTrue(rec["pret"]["improves"])
        self.assertFalse(rec["brand"]["improves"])  # brandul vine oricum din JSON-LD: rămâne actualul
        self.assertEqual(rec["brand"]["set"], profiles.SET_CURRENT)
        self.assertGreater(result["combined"], result["overall"][profiles.SET_CURRENT])

    def test_invalid_selector_does_not_break(self):
        pages = [(f"{SITE}/produs/1", woo_page(1))]
        sets = [{"name": "Stricat", "origin": "extra", "selectors": {"title": "h1[[[", "pret": "", "sku": "",
                                                                        "brand": "", "categorie": "", "descriere": ""}}]
        result = profiles.evaluate_sets(pages, sets)
        self.assertIn("selector invalid", result["fields"]["title"][0]["warning"])


class ProfileDbTestBase(unittest.TestCase):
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
        self.admin = User(username="admin", role="admin")
        self.admin.set_password("parola-admin")
        self.operator = User(username="operator", role="operator")
        self.operator.set_password("parola-operator")
        self.site = Competitor(internal_code="CMP1", source_url=SITE + "/", source_host="pompe-test.ro",
                               display_name="pompe-test.ro", source_type="competitor")
        self.other = Competitor(internal_code="CMP2", source_url="https://alt-magazin.ro/", source_host="alt-magazin.ro",
                                display_name="alt-magazin.ro", source_type="competitor")
        db.session.add_all([self.admin, self.operator, self.site, self.other,
                            ScrapingConfig(competitor_code="CMP1", sel_title="h1", delay=0, randomize_delay=False)])
        for i in range(1, 7):
            db.session.add(ScrapingUrl(competitor_code="CMP1", url=f"{SITE}/produs/{i}",
                                       status="scraped" if i <= 4 else "pending"))
        db.session.commit()
        self.pages = {SITE + "/": woo_page(0, with_jsonld=False), SITE + "/robots.txt": "Sitemap: " + SITE + "/product-sitemap.xml",
                      SITE + "/product-sitemap.xml": SITEMAP}
        self.pages.update({f"{SITE}/produs/{i}": woo_page(i) for i in range(1, 7)})
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        self.ctx.pop()

    def _open(self, method, path, **kwargs):
        g.pop("current_user", None)
        try:
            return self.client.open(path, method=method, **kwargs)
        finally:
            g.pop("current_user", None)

    def _login(self, user):
        with self.client.session_transaction() as sess:
            sess["user_id"] = user.id


class ProfileServiceTests(ProfileDbTestBase):
    def test_detect_source(self):
        row = profiles.detect_source("CMP1", fetch=fake_site(self.pages))
        self.assertEqual(row.platform, "woocommerce")
        self.assertTrue(row.structured_flags["jsonld_product"])
        self.assertEqual(row.sitemap_list[0]["url"], SITE + "/product-sitemap.xml")
        self.assertEqual(db.session.get(SourcePlatform, "CMP1").platform, "woocommerce")
        with self.assertRaises(profiles.ProfileError):
            profiles.detect_source("CMP2", fetch=fake_site({}))

    def test_sample_prefers_scraped(self):
        sample = profiles.sample_urls("CMP1", 3)
        self.assertEqual(len(sample), 3)
        self.assertTrue(all(int(u.rsplit("/", 1)[1]) <= 4 for u in sample))
        self.assertEqual(len(profiles.sample_urls("CMP1", 20)), 6)

    def test_evaluate_and_apply(self):
        evaluation = profiles.evaluate_source("CMP1", sample_size=4, fetch=fake_site(self.pages))
        self.assertEqual(evaluation["pages"], 4)
        self.assertEqual(evaluation["platform"], "woocommerce")
        self.assertIn("Profil WooCommerce (WordPress)", [s["name"] for s in evaluation["sets"]])
        changes = profiles.apply_recommended("CMP1", evaluation)
        self.assertIn("title", changes)
        self.assertIn("pret", changes)
        config = ScrapingConfig.query.filter_by(competitor_code="CMP1").one()
        self.assertNotEqual(config.sel_title, "h1")
        again = profiles.evaluate_source("CMP1", sample_size=4, fetch=fake_site(self.pages))
        self.assertFalse(any(r["improves"] for r in again["recommended"].values()))
        with self.assertRaises(profiles.ProfileError):
            profiles.evaluate_source("CMP2", fetch=fake_site(self.pages))  # fără URL-uri

    def test_extra_sets_and_urls(self):
        evaluation = profiles.evaluate_source(
            "CMP1", urls=[f"{SITE}/produs/5", f"{SITE}/produs/6", "ftp://x"], fetch=fake_site(self.pages),
            extra_sets=[{"name": "Al meu", "selectors": {"title": ".summary h1"}}])
        self.assertEqual(evaluation["pages"], 2)
        mine = next(r for r in evaluation["fields"]["title"] if r["set"] == "Al meu")
        self.assertEqual(mine["score"], 1.0)

    def test_profiles_roundtrip(self):
        result = profiles.apply_profile("CMP2", "platforma:woocommerce")
        config = ScrapingConfig.query.filter_by(competitor_code="CMP2").one()
        self.assertEqual(config.sel_title, "h1.product_title")
        self.assertEqual(config.url_filter, profiles.PLATFORMS["woocommerce"]["url_filter"])
        self.assertTrue(result["url_filter_set"])
        profiles.detect_source("CMP1", fetch=fake_site(self.pages))
        profiles.apply_selectors("CMP1", {"title": ".summary h1", "pret": "jsonld:pret"})
        saved = profiles.save_profile("CMP1", "Woo pompe", quality={"title": 1.0}, user="admin")
        self.assertEqual(saved.platform, "woocommerce")
        self.assertEqual(saved.selector_map["title"], ".summary h1")
        with self.assertRaises(profiles.ProfileError):
            profiles.save_profile("CMP1", "woo POMPE")  # nume existent
        profiles.save_profile("CMP1", "woo POMPE", overwrite=True)
        sets = profiles.candidate_sets("CMP2", "woocommerce")
        self.assertIn("Salvat: Woo pompe", [s["name"] for s in sets])
        profiles.apply_profile("CMP2", f"salvat:{saved.id}")
        self.assertEqual(ScrapingConfig.query.filter_by(competitor_code="CMP2").one().sel_title, ".summary h1")
        # Un set identic cu configurarea actuală nu se mai evaluează a doua oară.
        self.assertNotIn("Salvat: Woo pompe", [s["name"] for s in profiles.candidate_sets("CMP2", "woocommerce")])
        self.assertEqual(profiles.delete_profile(saved.id), "Woo pompe")
        with self.assertRaises(profiles.ProfileError):
            profiles.resolve_profile("salvat:9999")
        with self.assertRaises(profiles.ProfileError):
            profiles.apply_selectors("CMP1", {"pretul": "x"})
        with self.assertRaises(profiles.ProfileError):
            profiles.apply_selectors("CMP1", {"title": "h1"}, url_filter="([")


class ProfileRouteTests(ProfileDbTestBase):
    def test_pages_and_actions(self):
        self._login(self.admin)
        self.assertEqual(self._open("GET", "/site-profiles/").status_code, 200)
        page = self._open("GET", "/site-profiles/sursa/CMP1")
        self.assertEqual(page.status_code, 200)
        self.assertIn("Evaluează selectorii", page.get_data(as_text=True))
        with mock.patch.object(profiles, "fetch_page", side_effect=fake_site(self.pages)):
            self.assertEqual(self._open("POST", "/site-profiles/sursa/CMP1/recunoaste").status_code, 302)
            self._login(self.admin)
            evaluated = self._open("POST", "/site-profiles/sursa/CMP1/evalueaza", data={"sample_size": "3"})
        html = evaluated.get_data(as_text=True)
        self.assertEqual(evaluated.status_code, 200)
        self.assertIn("Rezultatul evaluării", html)
        self.assertIn("mai bun decât actualul", html)
        self._login(self.admin)
        self._open("POST", "/site-profiles/sursa/CMP1/aplica-selectori",
                   data={"use_title": "1", "sel_title": "h1.product_title", "sel_pret": "nu-se-aplica"})
        config = ScrapingConfig.query.filter_by(competitor_code="CMP1").one()
        self.assertEqual((config.sel_title, config.sel_pret), ("h1.product_title", None))
        self._login(self.admin)
        self._open("POST", "/site-profiles/sursa/CMP1/salveaza-profil", data={"name": "Profil test", "quality": '{"title": 1.0}'})
        profile = SiteProfile.query.one()
        self.assertEqual(profile.quality_map, {"title": 1.0})
        self._login(self.admin)
        self._open("POST", "/site-profiles/sursa/CMP2/aplica-profil", data={"profile": f"salvat:{profile.id}"})
        self.assertEqual(ScrapingConfig.query.filter_by(competitor_code="CMP2").one().sel_title, "h1.product_title")
        self._login(self.admin)
        self.assertIn("Profil test", self._open("GET", "/site-profiles/").get_data(as_text=True))
        self._login(self.admin)
        self._open("POST", f"/site-profiles/profil/{profile.id}/sterge")
        self.assertEqual(SiteProfile.query.count(), 0)
        self._login(self.admin)
        scan_page = self._open("GET", "/scraping/CMP1").get_data(as_text=True)
        self.assertIn("/site-profiles/sursa/CMP1", scan_page)

    def test_operator_cannot_modify(self):
        self._login(self.operator)
        self.assertEqual(self._open("GET", "/site-profiles/sursa/CMP1").status_code, 200)
        for path in ("/site-profiles/sursa/CMP1/recunoaste", "/site-profiles/sursa/CMP1/evalueaza",
                     "/site-profiles/sursa/CMP1/aplica-selectori", "/site-profiles/sursa/CMP1/aplica-profil"):
            self.assertEqual(self._open("POST", path).status_code, 403, path)


class ProfileMcpTests(ProfileDbTestBase):
    def _call(self, token, name, arguments):
        response = self._open("POST", "/mcp", headers={"Authorization": f"Bearer {token}"}, json={
            "jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}})
        return response.get_json()["result"]

    def test_agent_optimizes_selectors(self):
        settings_service.set_many({"mcp.enabled": True})
        _, token = access.create_agent("Optimizator", "operare")
        with mock.patch.object(profiles, "fetch_page", side_effect=fake_site(self.pages)):
            detected = self._call(token, "detect_site_platform", {"code": "CMP1"})["structuredContent"]
            self.assertEqual(detected["platform"], "woocommerce")
            evaluated = self._call(token, "evaluate_selectors", {
                "code": "CMP1", "sample_size": 3,
                "extra_sets": [{"name": "Agent", "selectors": {"title": ".summary h1", "pret": "p.price"}}]})
            self.assertFalse(evaluated["isError"], evaluated)
            self.assertIn("Agent", [s["name"] for s in evaluated["structuredContent"]["sets"]])
            optimized = self._call(token, "optimize_selectors", {"code": "CMP1", "include_auto": False})
        applied = optimized["structuredContent"]["applied"]
        self.assertIn("title", applied)
        self.assertEqual(ScrapingConfig.query.filter_by(competitor_code="CMP1").one().sel_title, applied["title"])
        saved = self._call(token, "save_site_profile", {"code": "CMP1", "name": "Din agent"})["structuredContent"]
        self.assertEqual(saved["platform"], "woocommerce")
        listed = self._call(token, "list_site_profiles", {})["structuredContent"]
        self.assertEqual(listed["saved"][0]["name"], "Din agent")
        applied = self._call(token, "apply_site_profile", {"code": "CMP2", "profile": saved["key"]})
        self.assertFalse(applied["isError"])
        self.assertTrue(self._call(token, "delete_site_profile", {"profile_id": 1})["isError"])  # cere „complet”
        self.assertTrue(self._call(token, "apply_site_profile", {"code": "CMP2", "profile": "salvat:999"})["isError"])
        stored = SiteProfile.query.one()
        self.assertEqual(json.loads(stored.selectors)["title"], stored.selector_map["title"])
        self.assertEqual(stored.created_by, "mcp:Optimizator")


class JsonLdGraphTests(unittest.TestCase):
    def test_product_inside_graph_is_read(self):
        from app.services.web_scraping_service import parse_product_html
        html = ('<html><head><script type="application/ld+json">{"@context":"https://schema.org","@graph":['
                '{"@type":"Product","name":"Separator 250A","sku":"112802","gtin13":"8592765128027",'
                '"brand":{"@type":"Brand","name":"Noark"},"offers":{"@type":"Offer","price":"962.72"}}]}'
                '</script></head><body></body></html>')
        fields = ("title", "pret", "sku", "brand")
        result = parse_product_html(html, "https://site.ro/p", {f: f"jsonld:{f}" for f in fields})
        self.assertEqual([result[f] for f in fields], ["Separator 250A", 962.72, "112802", "Noark"])
        self.assertEqual(result["gtin"], "8592765128027")


if __name__ == "__main__":
    unittest.main()
