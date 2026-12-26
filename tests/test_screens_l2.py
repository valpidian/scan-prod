"""M4 — ecranele de nivel 2 pe telefon și tabletă (docs/project/Specificatie_design_mobil_tableta.md §6, §11.4).

Date sintetice, bază în memorie; fără rețea și fără browser. Aspectul se verifică pe dispozitive (NOT_RUN aici).
"""
import os
import re
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from bs4 import BeautifulSoup
from flask import g

from app import create_app
from app.extensions import db
from app.models.catalog import Brand, BrandAlias, BrandCategory, OwnCategory
from app.models.competitor import Competitor
from app.models.competitor_product import CompetitorProduct
from app.models.discovery import DiscoverySighting
from app.models.excluded_association import ExcludedAssociation
from app.models.product_match_score import ProductMatchScore
from app.models.user import User
from app.services import candidate_service as candidates
from app.services import source_audit_service as audits
from tests.test_screens import blocks_in
from tests.test_security_data import TestConfig
from tests.test_shell import split_blocks, strip_comments

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"
TEMPLATES = ROOT / "app" / "templates"
COMPONENTS_CSS = STATIC / "css" / "components.css"
SCREENS_CSS = STATIC / "css" / "screens.css"

# Câte tabele `table-cards` are fiecare șablon de nivel 2 (inclusiv cele construite în JavaScript).
CARD_TABLES = {
    "products/partials/_products_table.html": 1,
    "products/partials/_scripts.html": 2,  # panourile „asocieri” și „istoric AI” se construiesc în JS
    "search/advanced.html": 1,
    "competitors/index.html": 1,
    "match_scores/review.html": 1,
    "products/excluded.html": 1,
    "catalog/discovery.html": 2,
    "catalog/sources.html": 2,
}


def misaligned_rows(table):
    """Rândurile cu mai multe/mai puține celule decât antetul; fără ele etichetele din carduri se decalează."""
    expected = len(table.find("thead").find_all("th"))
    bad = []
    for row in table.find("tbody").find_all("tr"):
        cells = row.find_all("td", recursive=False)
        if any(cell.get("colspan") for cell in cells):
            continue
        if len(cells) != expected:
            bad.append((row.get("id"), len(cells), expected))
    return bad


class ComponentStylesForLevel2(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.css = strip_comments(COMPONENTS_CSS.read_text(encoding="utf-8"))
        cls.phone = blocks_in(cls.css, "@media (max-width: 767.98px)")

    def test_secondary_cells_are_hidden_only_in_cards(self):
        self.assertRegex(self.phone[".table-cards td.cell-secondary"][0], r"display\s*:\s*none")
        top = [p for p, _ in split_blocks(self.css) if not p.startswith("@")]
        self.assertFalse([p for p in top if "cell-secondary" in p])

    def test_long_cells_stack_the_label_above(self):
        self.assertRegex(self.phone[".table-cards td.cell-stack"][0], r"grid-template-columns\s*:\s*minmax\(0,\s*1fr\)")

    def test_action_buttons_fill_the_card(self):
        self.assertRegex(self.phone[".table-cards td.cell-actions .btn"][0], r"width\s*:\s*100%")
        self.assertRegex(self.phone[".table-cards td.cell-actions .d-inline-flex"][0], r"flex-wrap\s*:\s*wrap\s*!important")

    def test_panel_rows_shown_by_javascript_stay_blocks(self):
        body = self.phone['.table-cards tr[style*="table-row"]'][0]
        self.assertRegex(body, r"display\s*:\s*block\s*!important")
        self.assertIn(".table-cards tr.panel-row", self.phone)


class ScreenStylesForLevel2(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.css = strip_comments(SCREENS_CSS.read_text(encoding="utf-8"))

    def test_extra_filters_collapse_only_on_phones(self):
        phone = blocks_in(self.css, "@media (max-width: 767.98px)")
        self.assertRegex(phone[".filter-extra"][0], r"display\s*:\s*none")
        self.assertRegex(phone[".filters-open .filter-extra"][0], r"display\s*:\s*block")

    def test_bulk_bar_floats_above_the_bottom_bar(self):
        body = blocks_in(self.css, "@media (max-width: 991.98px)")[".bulk-bar"][0]
        self.assertRegex(body, r"position\s*:\s*fixed")
        self.assertIn("var(--bottombar-h)", body)
        self.assertIn("var(--safe-bottom)", body)
        self.assertRegex(body, r"max-height\s*:\s*45vh")
        self.assertRegex(body, r"overflow-y\s*:\s*auto")

    def test_link_badges_are_touch_targets(self):
        body = blocks_in(self.css, "@media (max-width: 991.98px)")[".badge-link"][0]
        self.assertIn("min-height: var(--touch-min)", body)


class Level2Templates(unittest.TestCase):
    def test_tables_of_level_two_screens_become_cards(self):
        for name, expected in CARD_TABLES.items():
            html = (TEMPLATES / name).read_text(encoding="utf-8")
            found = len(re.findall(r'<table class="[^"]*\btable-cards\b', html))
            self.assertEqual(found, expected, name)

    def test_javascript_rows_match_server_rows(self):
        """Rândurile aduse la derulare (JS) trebuie să aibă aceleași clase ca cele din server."""
        server = (TEMPLATES / "products/partials/_products_table.html").read_text(encoding="utf-8")
        script = (TEMPLATES / "products/partials/_scripts.html").read_text(encoding="utf-8")
        server_row = server.split('<tr id="row-{{ product.id }}"')[1].split("</tr>")[0]
        js_row = script.split('<tr id="row-${p.id}"')[1].split("</tr>")[0]
        classes = lambda html: re.findall(r"<td(?: [^>]*?class=\"([^\"]*)\")?", html)
        self.assertEqual([c.replace("form-check-input", "").strip() for c in classes(server_row)],
                         [c.replace("form-check-input", "").strip() for c in classes(js_row)])
        self.assertEqual(len(re.findall(r'class="[^"]*\bpanel-row\b', server)), 4)
        self.assertEqual(len(re.findall(r'class="[^"]*\bpanel-row\b', script)), 4)

    def test_bulk_bars_are_marked(self):
        for name, ident in (("products/partials/_bulk_bar.html", "bulk-bar"), ("match_scores/review.html", "action-bar")):
            html = (TEMPLATES / name).read_text(encoding="utf-8")
            self.assertRegex(html, rf'id="{ident}" class="[^"]*\bbulk-bar\b', name)

    def test_secondary_filters_have_a_toggle(self):
        html = (TEMPLATES / "products/partials/_filter_bar.html").read_text(encoding="utf-8")
        # 4 filtre secundare vechi + 4 noi (brand, categorie, fără…, scanat înainte de); prețul de la/până la are alt format de coloană
        self.assertEqual(len(re.findall(r'class="col-md-\d filter-extra"', html)), 8)
        self.assertRegex(html, r'd-md-none" type="button" aria-expanded=')
        self.assertIn("filters-open", html)


class Level2Pages(unittest.TestCase):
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
        user = User(username="screens2-admin", role="admin", is_active=True)
        user.set_password("synthetic-Pass-1")
        db.session.add(user)
        self.own = Competitor(internal_code="OWN1", source_url="https://propriu.test", source_host="propriu.test",
                              display_name="Propriu", source_type="own")
        self.sites = [Competitor(internal_code=f"CMP{i}", source_url=f"https://site{i}.ro", source_host=f"site{i}.ro",
                                 display_name=f"site{i}.ro", source_type="competitor", price_selector=".pret")
                      for i in (1, 2)]
        self.category = OwnCategory(path="Pompe > Submersibile", name="Submersibile", depth=2)
        self.brand = Brand(name="IBO")
        db.session.add_all([self.own, *self.sites, self.category, self.brand])
        db.session.flush()
        db.session.add_all([
            BrandAlias(alias="IBO", brand_id=self.brand.id, status="confirmat", origin="auto"),
            BrandCategory(brand_id=self.brand.id, category_id=self.category.id, n_own=1, status="activ", origin="auto"),
        ])
        db.session.commit()
        for site in self.sites:
            audits.record_audit(site.id, "aprobat", True, True)
            audits.add_target_page(self.category.id, site.id, f"https://{site.source_host}/categorie/sub/")
        self.ids = []
        for index, site in enumerate(self.sites):
            product = CompetitorProduct(cod_competitor=site.internal_code, sku=f"S{index}", title=f"Pompa IBO SWQ {index}",
                                        brand="IBO", pret=1000 + index, url=f"https://{site.source_host}/p/{index}",
                                        descriere="Pompa submersibila")
            db.session.add(product)
            db.session.flush()
            self.ids.append(product.id)
            db.session.add(DiscoverySighting(product_id=product.id, competitor_id=site.id, category_id=self.category.id,
                                             brand_id=self.brand.id, model_code="SWQ2200",
                                             last_seen_at=datetime(2026, 12, 20)))
        db.session.add(ProductMatchScore(product_id=self.ids[0], matched_product_id=self.ids[1], score=0.9,
                                         rule_breakdown='{"brand": 1.0}', status="pending"))
        db.session.add(ExcludedAssociation(product_id=self.ids[0], excluded_product_id=self.ids[1]))
        db.session.commit()
        candidates.consolidate()
        self.user_id = user.id
        g.pop("current_user", None)
        self.client = self.app.test_client()
        with self.client.session_transaction() as session:
            session["user_id"] = self.user_id

    def tearDown(self):
        db.session.remove()
        self.ctx.pop()

    def soup(self, path):
        response = self.client.get(path)
        self.assertEqual(response.status_code, 200, path)
        return BeautifulSoup(response.get_data(as_text=True), "html.parser")

    def card_tables(self, path):
        tables = self.soup(path).find_all("table", class_="table-cards")
        self.assertTrue(tables, path)
        return tables

    def test_every_card_table_has_aligned_rows(self):
        pages = ["/products/", "/search/?q=Pompa", "/competitors/", "/match-scores/review", "/products/excluded",
                 "/catalog/discovery", "/catalog/sources", "/catalog/review", "/scraping/"]
        for path in pages:
            for table in self.card_tables(path):
                self.assertEqual(misaligned_rows(table), [], path)

    def test_products_list_marks_secondary_cells_and_panels(self):
        table = self.soup("/products/").find("table", id="products-table")
        row = table.find("tbody").find("tr", id=f"row-{self.ids[0]}")
        cells = row.find_all("td", recursive=False)
        marked = [index for index, cell in enumerate(cells) if "cell-secondary" in (cell.get("class") or [])]
        self.assertEqual(marked, [6, 7, 10, 11])  # preț preluat, brand, URL, sursa prețului
        self.assertIn("cell-actions", cells[-1]["class"])
        panels = table.find("tbody").find_all("tr", class_="panel-row")
        self.assertEqual(len(panels), 4 * 2)
        self.assertTrue(all(p.find("td").get("colspan") == "13" for p in panels))
        self.assertTrue(all("display:none" in p["style"].replace(" ", "") for p in panels))

    def test_products_filters_and_bulk_bar(self):
        page = self.soup("/products/")
        form = page.find("form", id="filter-form")
        # sortare, direcție, pe pagină, status AI + brand, categorie, preț de la/până la, fără…, scanat înainte de
        self.assertEqual(len(form.select(".filter-extra")), 10)
        self.assertNotIn("filters-open", form["class"])
        toggle = form.find("button", class_="d-md-none")
        self.assertEqual(toggle["aria-expanded"], "false")
        self.assertIn("bulk-bar", page.find(id="bulk-bar")["class"])
        opened = self.soup("/products/?ai_status=procesate").find("form", id="filter-form")
        self.assertIn("filters-open", opened["class"])
        self.assertEqual(opened.find("button", class_="d-md-none")["aria-expanded"], "true")

    def test_search_hides_the_long_description_on_phones(self):
        table = self.card_tables("/search/?q=Pompa")[0]
        row = table.find("tbody").find("tr")
        self.assertEqual(sum("cell-secondary" in (c.get("class") or []) for c in row.find_all("td")), 1)

    def test_competitors_list_keeps_the_settings_button_in_an_action_cell(self):
        table = self.card_tables("/competitors/")[0]
        row = table.find("tbody").find("tr")
        self.assertIn("cell-actions", row.find_all("td")[-1]["class"])
        self.assertEqual(sum("cell-secondary" in (c.get("class") or []) for c in row.find_all("td")), 2)

    def test_match_review_has_selectable_cards_and_a_floating_bar(self):
        page = self.soup("/match-scores/review")
        table = page.find("table", class_="table-cards")
        self.assertEqual(table.find("thead").find("th").get("data-label"), "Selecteaza")
        self.assertTrue(table.find("input", class_="rec-check").get("aria-label"))
        self.assertIn("bulk-bar", page.find(id="action-bar")["class"])
        self.assertIn("cell-actions", table.find("tbody").find("tr").find_all("td")[-1]["class"])
        self.assertEqual(len(page.select(".row > .col-4")), 3)

    def test_excluded_cards_hide_the_icon_and_stretch_the_undo_button(self):
        table = self.card_tables("/products/excluded")[0]
        cells = table.find("tbody").find("tr").find_all("td")
        self.assertIn("cell-secondary", cells[1]["class"])
        self.assertIn("cell-actions", cells[-1]["class"])

    def test_discovery_counters_are_touch_targets_and_runs_are_compact(self):
        page = self.soup("/catalog/discovery")
        self.assertTrue(page.select("a.badge.badge-link"))
        runs = page.find(id="rulari").find("table")
        self.assertIn("table-cards", runs["class"])
        self.assertEqual(len(page.find(id="aparitii").find_all("table", class_="table-cards")), 1)

    def test_sources_forms_stack_inside_cards(self):
        page = self.soup("/catalog/sources")
        audit = page.find(id="audit").find("table")
        row = audit.find("tbody").find("tr")
        stacked = [c for c in row.find_all("td") if "cell-stack" in (c.get("class") or [])]
        self.assertEqual(len(stacked), 3)
        form = row.find("form")
        self.assertTrue(all(i.get("aria-label") for i in form.find_all("input", attrs={"type": None}) if i.get("name") in
                            ("structured_data", "delay_seconds", "max_requests_per_run", "notes")))
        self.assertEqual(form.find("input", attrs={"name": "delay_seconds"}).get("inputmode"), "decimal")
        self.assertEqual(form.find("input", attrs={"name": "max_requests_per_run"}).get("inputmode"), "numeric")
        pages = page.find(id="pagini-tinta").find("table")
        self.assertIn("table-cards", pages["class"])

    def test_competitor_detail_has_wrapping_header_and_exact_selector_inputs(self):
        page = self.soup("/competitors/CMP1")
        header = page.find("h4").parent.parent
        self.assertIn("flex-wrap", header["class"])
        for name in ("price_selector",):
            field = page.find("input", attrs={"name": name})
            self.assertEqual((field.get("autocapitalize"), field.get("spellcheck")), ("off", "false"))
        self.assertEqual(page.find(id="test-selector").get("autocapitalize"), "off")


class CellAlignmentSelfTest(unittest.TestCase):
    def test_detects_a_row_with_a_missing_cell(self):
        html = "<table><thead><tr><th>a</th><th>b</th></tr></thead><tbody><tr><td>1</td></tr></tbody></table>"
        self.assertEqual(len(misaligned_rows(BeautifulSoup(html, "html.parser").find("table"))), 1)

    def test_colspan_rows_are_ignored(self):
        html = "<table><thead><tr><th>a</th><th>b</th></tr></thead><tbody><tr><td colspan='2'>1</td></tr></tbody></table>"
        self.assertEqual(misaligned_rows(BeautifulSoup(html, "html.parser").find("table")), [])


if __name__ == "__main__":
    unittest.main()
