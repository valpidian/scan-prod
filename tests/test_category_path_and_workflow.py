"""Categoria din breadcrumb la scanare și ordinea de lucru din meniul din stânga.

Date sintetice; nicio cerere de rețea și nicio atingere a bazei reale.
"""

import json
import os
import tempfile
import unittest
from unittest import mock

from bs4 import BeautifulSoup

from app import create_app
from app.extensions import db
from app.models.user import User
from app.services import web_scraping_service
from app.services.category_path_service import (
    CATEGORY_PATH_MAX_LEN,
    breadcrumb_from_html,
    breadcrumb_from_items,
    clean_breadcrumb,
    format_category_path,
    resolve_category,
)
from tests.test_security_data import TestConfig

PRODUCT_TITLE = "Pompa submersibila IBO 4SD 8-25 cu 20 m cablu"

WOO_HTML = f"""<html><head><title>{PRODUCT_TITLE}</title></head><body>
<nav class="woocommerce-breadcrumb"><a href="/">Acasă</a>&nbsp;/&nbsp;<a href="/c/pompe">Pompe</a>
&nbsp;/&nbsp;<a href="/c/pompe/submersibile">Pompe submersibile 4"</a>&nbsp;/&nbsp;{PRODUCT_TITLE}</nav>
<h1 class="product_title">{PRODUCT_TITLE}</h1></body></html>"""

YOAST_GRAPH_HTML = f"""<html><head>
<script type="application/ld+json">{json.dumps({
    "@context": "https://schema.org",
    "@graph": [
        {"@type": "WebPage", "name": PRODUCT_TITLE},
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 2, "name": "Pompe"},
            {"@type": "ListItem", "position": 1, "name": "Acasa", "item": "https://x.example/"},
            {"@type": "ListItem", "position": 3, "name": "Pompe de puț"},
            {"@type": "ListItem", "position": 4, "name": PRODUCT_TITLE},
        ]},
    ],
})}</script></head><body><h1>{PRODUCT_TITLE}</h1></body></html>"""


class _FakeResponse:
    def __init__(self, text):
        self.text = text
        self.status_code = 200
        self.url = "https://x.example/p/1"


class CategoryPathTests(unittest.TestCase):
    def test_breadcrumb_from_items_orders_by_position_and_reads_graph(self):
        items = json.loads(YOAST_GRAPH_HTML.split('json">', 1)[1].split("</script>", 1)[0])
        self.assertEqual(
            breadcrumb_from_items([items]),
            ["Acasa", "Pompe", "Pompe de puț", PRODUCT_TITLE],
        )

    def test_breadcrumb_from_items_reads_name_from_nested_item(self):
        items = [{"@type": "BreadcrumbList", "itemListElement": [
            {"position": 1, "item": {"@id": "https://x/", "name": "Home"}},
            {"position": 2, "item": {"@id": "https://x/c", "name": "Hidrofoare"}},
        ]}]
        self.assertEqual(breadcrumb_from_items(items), ["Home", "Hidrofoare"])

    def test_breadcrumb_from_html_woocommerce_uses_links_only(self):
        soup = BeautifulSoup(WOO_HTML, "html.parser")
        self.assertEqual(breadcrumb_from_html(soup), ["Acasă", "Pompe", 'Pompe submersibile 4"'])

    def test_breadcrumb_from_html_list_and_plain_text(self):
        soup = BeautifulSoup(
            '<ol class="breadcrumb"><li>Home</li><li>Automatizari</li><li>Relee</li></ol>', "html.parser"
        )
        self.assertEqual(breadcrumb_from_html(soup), ["Home", "Automatizari", "Relee"])
        soup = BeautifulSoup('<div class="breadcrumbs">Acasa » Tablouri » Tablouri metalice</div>', "html.parser")
        self.assertEqual(breadcrumb_from_html(soup), ["Acasa", "Tablouri", "Tablouri metalice"])

    def test_clean_breadcrumb_drops_root_product_and_repeats(self):
        self.assertEqual(
            clean_breadcrumb(["Acasă", "Magazin", "Pompe", "Pompe", "Pompe de puț", PRODUCT_TITLE], PRODUCT_TITLE),
            ["Pompe", "Pompe de puț"],
        )

    def test_clean_breadcrumb_drops_product_when_title_has_site_suffix(self):
        self.assertEqual(
            clean_breadcrumb(["Pompe", PRODUCT_TITLE], f"{PRODUCT_TITLE} - Magazin Exemplu"),
            ["Pompe"],
        )

    def test_clean_breadcrumb_keeps_category_that_prefixes_title(self):
        title = "Pompe de suprafata IBO MH 1300 Inox autoamorsanta cu hidrofor 24 l"
        self.assertEqual(clean_breadcrumb(["Pompe de suprafata"], title), ["Pompe de suprafata"])

    def test_format_category_path_respects_column_limit(self):
        self.assertEqual(format_category_path(["A", "B", "C"]), "A > B > C")
        self.assertIsNone(format_category_path([]))
        long_names = ["Categorie de nivel unu foarte lunga", "Categorie de nivel doi foarte lunga",
                      "Categorie de nivel trei foarte lunga", "Frunza finala"]
        path = format_category_path(long_names)
        self.assertLessEqual(len(path), CATEGORY_PATH_MAX_LEN)
        self.assertTrue(path.startswith("… > "))
        self.assertTrue(path.endswith("Frunza finala"))

    def test_resolve_category_order_of_sources(self):
        soup = BeautifulSoup(WOO_HTML, "html.parser")
        self.assertEqual(
            resolve_category({"breadcrumb": ["Home", "Din date structurate"]}, soup, PRODUCT_TITLE),
            ("Din date structurate", "breadcrumb-structurat"),
        )
        self.assertEqual(
            resolve_category({}, soup, PRODUCT_TITLE),
            ('Pompe > Pompe submersibile 4"', "breadcrumb-html"),
        )
        self.assertEqual(
            resolve_category({"categorie": "Pompe > Hidrofoare"}, BeautifulSoup("<p></p>", "html.parser")),
            ("Pompe > Hidrofoare", "categorie-produs"),
        )
        self.assertEqual(resolve_category({}, BeautifulSoup("<p></p>", "html.parser")), (None, None))


class ScrapeProductPageCategoryTests(unittest.TestCase):
    def _scrape(self, html, selectors):
        with mock.patch.object(web_scraping_service, "_get_with_retry", return_value=(_FakeResponse(html), 5, None)):
            return web_scraping_service.scrape_product_page("https://x.example/p/1", selectors)

    def test_category_from_jsonld_breadcrumb_without_selector(self):
        result = self._scrape(YOAST_GRAPH_HTML, {"title": "h1", "categorie": None})
        self.assertIsNone(result["error"])
        self.assertEqual(result["categorie"], "Pompe > Pompe de puț")
        self.assertEqual(result["categorie_sursa"], "breadcrumb-structurat")

    def test_category_from_html_breadcrumb_without_selector(self):
        result = self._scrape(WOO_HTML, {"title": "h1.product_title"})
        self.assertEqual(result["categorie"], 'Pompe > Pompe submersibile 4"')
        self.assertEqual(result["categorie_sursa"], "breadcrumb-html")

    def test_configured_selector_keeps_priority(self):
        html = WOO_HTML.replace("</body>", '<span class="cat">Selector ales</span></body>')
        result = self._scrape(html, {"title": "h1.product_title", "categorie": "span.cat"})
        self.assertEqual(result["categorie"], "Selector ales")
        self.assertEqual(result["categorie_sursa"], "selector")


class WorkflowSidebarTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.TemporaryDirectory()
        root = cls.temp_dir.name
        TestConfig.UPLOAD_FOLDER = os.path.join(root, "uploads")
        TestConfig.EXPORT_FOLDER = os.path.join(root, "exports")
        TestConfig.LOG_FOLDER = os.path.join(root, "logs")
        TestConfig.APP_LOG_FILE = os.path.join(root, "logs", "app.log")
        TestConfig.ACCESS_LOG_FILE = os.path.join(root, "logs", "access.log")
        TestConfig.ERROR_LOG_FILE = os.path.join(root, "logs", "error.log")
        TestConfig.AUDIT_LOG_FILE = os.path.join(root, "logs", "audit.log")
        cls.app = create_app(TestConfig)
        with cls.app.app_context():
            db.drop_all()
            db.create_all()
            user = User(username="tester", role="admin", is_active=True)
            user.set_password("synthetic-password")
            db.session.add(user)
            db.session.commit()
            cls.user_id = user.id

    @classmethod
    def tearDownClass(cls):
        with cls.app.app_context():
            db.session.remove()
            db.drop_all()
            db.engine.dispose()
        cls.temp_dir.cleanup()

    def _client(self):
        client = self.app.test_client()
        with client.session_transaction() as sess:
            sess["user_id"] = self.user_id
        return client

    def test_sidebar_lists_phases_and_steps_in_order(self):
        response = self._client().get("/")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        expected_order = [
            "1 · Obținerea produselor", "Surse: furnizori și competitori", "Scanare site-uri", "Import CSV",
            "Curățare date", "Produse obținute", "2 · Compararea produselor", "Căutare produs",
            "Potrivire după reguli", "Asociere cu AI", "Laborator SKU", "3 · Descoperire produse noi",
            "Branduri și categorii", "Surse auditate și pagini-țintă", "Produse propuse", "Revizuire și aprobare",
            "4 · Rezultate", "Export CSV", "5 · Integrare în platforme", "Export CSV WooCommerce",
            "Încărcare automată",
        ]
        positions = [html.find(label) for label in expected_order]
        self.assertNotIn(-1, positions, dict(zip(expected_order, positions)))
        self.assertEqual(positions, sorted(positions))

    def test_every_workflow_step_page_opens(self):
        client = self._client()
        for path in ("/competitors/", "/scraping/", "/io/import", "/cleanup/", "/products/", "/search/",
                     "/match-scores/review", "/match-scores/scenario-lab", "/catalog/brands", "/catalog/sources", "/catalog/discovery", "/catalog/review",
                     "/io/export"):
            with self.subTest(path=path):
                self.assertEqual(client.get(path).status_code, 200)

    def test_ai_step_is_active_and_leads_to_the_product_list(self):
        html = self._client().get("/").get_data(as_text=True)
        self.assertNotIn('href="/products/ai-batch"', html)  # pagina cere produse deja bifate
        self.assertIn("Din Produse: bifezi produse", html)
        self.assertRegex(html, r'<a class="workflow-step-card[^"]*" href="/products/" title="Asociere cu AI')

    def test_planned_steps_are_marked_without_link(self):
        html = self._client().get("/").get_data(as_text=True)
        self.assertEqual(html.count("workflow-step-planned-badge"), 2)
        for stage in ("E6", "E7"):
            # Meniul e compact: etapa apare ca etichetă, iar „în lucru” în descrierea la trecerea cu mouse-ul.
            self.assertIn(f"în lucru, etapa {stage}", html)
            self.assertIn(f'<span class="workflow-step-planned-badge">{stage}</span>', html)

    def test_active_step_is_marked(self):
        html = self._client().get("/scraping/").get_data(as_text=True)
        active = html.split("workflow-step-card is-active", 1)
        self.assertEqual(len(active), 2)
        self.assertIn("Scanare site-uri", active[1].split("</a>", 1)[0])


if __name__ == "__main__":
    unittest.main()
