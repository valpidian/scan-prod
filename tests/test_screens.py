"""M3 — ecranele de nivel 1 pe telefon și tabletă (docs/project/Specificatie_design_mobil_tableta.md §6, §11.3).

Date sintetice, bază în memorie; fără rețea și fără browser. Aspectul se verifică pe dispozitive (NOT_RUN aici).
"""
import os
import re
import shutil
import subprocess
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
from app.models.notification import Notification
from app.models.product_association import ProductAssociation
from app.models.user import User
from app.services import candidate_service as candidates
from app.services import source_audit_service as audits
from tests.test_security_data import TestConfig
from tests.test_shell import split_blocks, strip_comments

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"
TEMPLATES = ROOT / "app" / "templates"
SCREENS_CSS = STATIC / "css" / "screens.css"
SHELL_CSS = STATIC / "css" / "shell.css"

ALLOWED_TOP_LEVEL = {".min-w-0", ".url-link", ".review-form", ".review-actions", ".review-note", ".job-bar-progress", ".job-log"}
ALLOWED_MEDIA = {
    "@media (max-width: 1199.98px)",
    "@media (max-width: 991.98px)",
    "@media (max-width: 767.98px)",
    "@media (max-width: 640px)",
    "@media (max-width: 575.98px)",
}
# Șabloanele de nivel 1 în care tabelele devin carduri pe telefon.
CARD_TABLES = {
    "catalog/review.html": 1,
    "scraping/index.html": 1,
    "products/detail.html": 2,  # „Produse asociate” și istoricul AI (construit în JavaScript)
}


def blocks_in(css, prelude):
    found = {}
    for block_prelude, body in split_blocks(css):
        if block_prelude == prelude:
            for selector, inner in split_blocks(body):
                found.setdefault(re.sub(r"\s+", " ", selector), []).append(inner)
    return found


def sticky_bars_in_clipping_containers(html):
    """`.form-actions` lipită jos nu funcționează în interiorul unui element care taie conținutul."""
    soup = BeautifulSoup(html, "html.parser")
    offenders = 0
    for bar in soup.find_all(class_="form-actions"):
        for ancestor in bar.parents:
            classes = set(ancestor.get("class") or []) if getattr(ancestor, "get", None) else set()
            if classes & {"card", "table-responsive", "modal-content", "offcanvas"}:
                offenders += 1
                break
    return offenders


class ScreenStyles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.css = strip_comments(SCREENS_CSS.read_text(encoding="utf-8"))
        cls.blocks = split_blocks(cls.css)

    def test_desktop_only_gets_the_documented_neutral_rules(self):
        outside = []
        for prelude, _body in self.blocks:
            if prelude.startswith("@"):
                continue
            outside.extend(re.sub(r"\s+", " ", part.strip()) for part in prelude.split(","))
        self.assertTrue(outside)
        self.assertEqual(set(outside) - ALLOWED_TOP_LEVEL, set())

    def test_neutral_rules_do_not_touch_existing_components(self):
        for prelude, body in self.blocks:
            if prelude.startswith("@"):
                continue
            self.assertNotRegex(body, r"position\s*:\s*(fixed|sticky)", prelude)
            self.assertNotRegex(body, r"display\s*:\s*none", prelude)

    def test_only_the_documented_conditions_are_used(self):
        preludes = {prelude for prelude, _ in self.blocks if prelude.startswith("@")}
        self.assertTrue(preludes)
        self.assertEqual(preludes - ALLOWED_MEDIA, set())

    def test_nothing_sets_text_below_12px(self):
        self.assertNotRegex(self.css, r"font-size:\s*0\.(?:[0-6]\d*|7(?:[0-4]\d*)?)rem")
        self.assertNotRegex(self.css, r"font-size:\s*(?:[0-9]|1[01])px")

    def test_review_bar_goes_below_the_list_only_on_small_screens(self):
        small = blocks_in(self.css, "@media (max-width: 991.98px)")
        self.assertIn(".review-actions", small)
        self.assertRegex(small[".review-actions"][0], r"order\s*:\s*2")
        self.assertRegex(small[".review-list"][0], r"order\s*:\s*1")
        top = {re.sub(r"\s+", " ", p): b for p, b in self.blocks if not p.startswith("@")}
        self.assertNotIn("order", top[".review-actions"])
        self.assertNotIn("order", top[".review-form"])

    def test_job_bar_stays_visible_under_the_top_bar(self):
        small = blocks_in(self.css, "@media (max-width: 991.98px)")
        body = small[".job-bar"][0]
        self.assertRegex(body, r"position\s*:\s*sticky")
        self.assertIn("var(--topbar-h)", body)
        self.assertIn("var(--safe-top)", body)
        self.assertRegex(body, r"flex-wrap\s*:\s*wrap")

    def test_tabs_scroll_sideways_instead_of_wrapping(self):
        small = blocks_in(self.css, "@media (max-width: 991.98px)")
        self.assertRegex(small[".tabs-scroll"][0], r"flex-wrap\s*:\s*nowrap")
        self.assertRegex(small[".tabs-scroll"][0], r"overflow-x\s*:\s*auto")

    def test_dashboard_metrics_stay_in_two_columns_on_phones(self):
        phone = blocks_in(self.css, "@media (max-width: 640px)")
        self.assertRegex(phone[".hero-metrics"][0], r"repeat\(2,")

    def test_stylesheet_is_linked_after_components(self):
        html = (TEMPLATES / "base.html").read_text(encoding="utf-8")
        self.assertLess(html.index("css/components.css"), html.index("css/screens.css"))


class StickyBarsCanWork(unittest.TestCase):
    """M2 a introdus `form-actions` lipită jos; ea nu funcționează dacă un strămoș taie conținutul (`overflow`)."""

    def test_page_surface_does_not_clip_on_small_screens(self):
        css = strip_comments(SHELL_CSS.read_text(encoding="utf-8"))
        surface = blocks_in(css, "@media (max-width: 991.98px)")[".app-main-surface"][0]
        self.assertRegex(surface, r"overflow\s*:\s*clip")
        self.assertNotRegex(surface, r"overflow\s*:\s*hidden")

    def test_no_template_puts_form_actions_in_a_clipping_container(self):
        offenders = {}
        for path in sorted(TEMPLATES.rglob("*.html")):
            count = sticky_bars_in_clipping_containers(path.read_text(encoding="utf-8"))
            if count:
                offenders[path.relative_to(TEMPLATES).as_posix()] = count
        self.assertEqual(offenders, {})

    def test_the_check_detects_a_bar_inside_a_card(self):
        self.assertEqual(sticky_bars_in_clipping_containers('<div class="card"><form><div class="form-actions"></div></form></div>'), 1)
        self.assertEqual(sticky_bars_in_clipping_containers('<form><div class="form-actions"></div></form>'), 0)


class Level1Templates(unittest.TestCase):
    def test_tables_of_level_one_screens_become_cards(self):
        for name, expected in CARD_TABLES.items():
            html = (TEMPLATES / name).read_text(encoding="utf-8")
            self.assertEqual(len(re.findall(r'<table class="[^"]*\btable-cards\b', html)), expected, name)

    def test_ai_history_does_not_interpolate_raw_values(self):
        html = (TEMPLATES / "products" / "detail.html").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"\$\{log\.\w+\}", html), [])
        self.assertIn("function esc(", html)

    def test_escape_helper_neutralises_markup(self):
        node = shutil.which("node") or "/home/valpidian/.local/share/capina-dev/node/bin/node"
        if not os.path.exists(node):
            self.skipTest("node nu este disponibil")
        html = (TEMPLATES / "products" / "detail.html").read_text(encoding="utf-8")
        match = re.search(r"function esc\(value\) \{.*?\n\}\n", html, flags=re.S)
        self.assertIsNotNone(match)
        script = match.group(0) + (
            "const out = esc('<img src=x onerror=\"alert(1)\">&\\'');"
            "if (/[<>\"']/.test(out)) { console.error('neescapat: ' + out); process.exit(1); }"
            "if (esc(null) !== '' || esc(0) !== '0') { process.exit(2); }"
        )
        result = subprocess.run([node, "-e", script], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_running_job_bar_and_tabs_have_their_hooks(self):
        html = (TEMPLATES / "scraping" / "config.html").read_text(encoding="utf-8")
        self.assertRegex(html, r'id="emergency-stop-bar" class="[^"]*\bjob-bar\b')
        self.assertRegex(html, r'class="[^"]*\btabs-scroll\b[^"]*" id="scrapeTabs"')
        self.assertNotIn("height:420px", html)

    def test_dashboard_puts_the_next_step_first_on_phones(self):
        html = (TEMPLATES / "dashboard" / "index.html").read_text(encoding="utf-8")
        self.assertRegex(html, r'class="col-lg-4 order-1 order-lg-2"')
        self.assertRegex(html, r'class="col-lg-8 order-2 order-lg-1"')


class Level1Pages(unittest.TestCase):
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
        user = User(username="screens-admin", role="admin", is_active=True)
        user.set_password("synthetic-Pass-1")
        db.session.add(user)
        self.own = Competitor(internal_code="OWN1", source_url="https://propriu.test", source_host="propriu.test",
                              display_name="Propriu", source_type="own")
        self.sites = [Competitor(internal_code=f"CMP{i}", source_url=f"https://site{i}.ro", source_host=f"site{i}.ro",
                                 display_name=f"site{i}.ro", source_type="competitor") for i in (1, 2)]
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
        self.product_ids = []
        for index, site in enumerate(self.sites):
            product = CompetitorProduct(cod_competitor=site.internal_code, sku=f"S{index}",
                                        title='Pompa IBO "SWQ" <2200>', brand="IBO", pret=1000 + index,
                                        url=f"https://{site.source_host}/p/{index}")
            db.session.add(product)
            db.session.flush()
            self.product_ids.append(product.id)
            db.session.add(DiscoverySighting(product_id=product.id, competitor_id=site.id, category_id=self.category.id,
                                             brand_id=self.brand.id, model_code="SWQ2200",
                                             last_seen_at=datetime(2026, 12, 20)))
        db.session.add(ProductAssociation(product_id=min(self.product_ids), associated_id=max(self.product_ids)))
        db.session.add(Notification(title="Titlu lung " * 5, message="Mesaj " * 40, level="warning"))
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

    def test_review_has_one_decision_bar_outside_the_card(self):
        page = self.soup("/catalog/review")
        form = page.find("form", id="candidati")
        bars = form.find_all(class_="form-actions", recursive=False)
        self.assertEqual(len(bars), 1)
        self.assertEqual(len(form.find_all("input", attrs={"name": "note"})), 1)
        self.assertEqual(sorted(b.get("value") for b in form.find_all("button", attrs={"name": "decision"})),
                         ["amanat", "aprobat", "respins"], "fiecare decizie are un singur buton în toată formularea")
        self.assertEqual(form.find_all("div", class_="card", recursive=False)[0].get("class"), ["card", "review-list"])
        self.assertEqual(sticky_bars_in_clipping_containers(str(page)), 0)

    def test_review_rows_are_labelled_for_cards_and_escaped(self):
        page = self.soup("/catalog/review")
        table = page.find("table", class_="table-cards")
        headers = table.find("thead").find_all("th")
        self.assertEqual(len(headers), 7)
        self.assertEqual(headers[0].get("data-label"), "Selectează")
        rows = table.find("tbody").find_all("tr")
        self.assertEqual(len(rows), 1)
        self.assertEqual(len(rows[0].find_all("td")), 7)
        check = rows[0].find("input", class_="candidate-check")
        self.assertIn('"SWQ"', check["aria-label"])  # atributul e escapat de Jinja, valoarea rămâne întreagă
        self.assertNotIn("<script", str(page.find("form", id="candidati")).lower())

    def test_review_select_all_exists_for_phones(self):
        page = self.soup("/catalog/review")
        label = page.find("label", class_="d-md-none")
        self.assertIsNotNone(label)
        self.assertIn("Bifează toți", label.get_text())
        self.assertIn("candidate-check", label.find("input")["onclick"])

    def test_review_empty_state_keeps_a_full_width_row(self):
        with self.app.app_context():
            from app.models.discovery import DiscoveredCandidate
            DiscoveredCandidate.query.delete()
            db.session.commit()
        page = self.soup("/catalog/review")
        cell = page.find("table", class_="table-cards").find("tbody").find("td")
        self.assertEqual(cell.get("colspan"), "7")

    def test_scraping_status_is_a_card_list_with_a_full_width_action(self):
        page = self.soup("/scraping/")
        table = page.find("table", class_="table-cards")
        self.assertIsNotNone(table)
        self.assertEqual([th.get_text(strip=True) for th in table.find("thead").find_all("th")][:2],
                         ["Cod intern", "Competitor"])
        action = table.find("tbody").find("tr").find_all("td")[-1]
        self.assertIn("cell-actions", action["class"])
        self.assertIsNotNone(action.find("a", class_="btn"))

    def test_notifications_copy_can_shrink(self):
        page = self.soup("/notifications/")
        self.assertIsNotNone(page.find(class_="notification-copy"))
        self.assertIn("flex-wrap", page.find(class_="notification-list-full").find(class_="notification-item").find("div")["class"])

    def test_dashboard_and_product_pages_render_with_the_new_structure(self):
        dashboard = self.soup("/")
        self.assertIn("d-none", dashboard.find(class_="hero-description")["class"])
        detail = self.soup(f"/products/{self.product_ids[0]}")
        header = detail.find("h4")
        self.assertIn("text-break", header["class"])
        self.assertEqual(len(detail.find_all("table", class_="table-cards")), 1)  # asociații; istoricul AI vine din JS

    def test_pages_without_phone_changes_still_link_the_stylesheet(self):
        for path in ("/", "/catalog/review", "/scraping/", "/notifications/"):
            self.assertIn("css/screens.css", self.client.get(path).get_data(as_text=True), path)


if __name__ == "__main__":
    unittest.main()
