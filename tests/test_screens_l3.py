"""M5 — ecranele de nivel 3 pe telefon și tabletă (docs/project/Specificatie_design_mobil_tableta.md §6, §11.5).

Date sintetice, bază în memorie; fără rețea și fără browser. Aspectul se verifică pe dispozitive (NOT_RUN aici).
"""
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from bs4 import BeautifulSoup
from flask import g

from app import create_app
from app.extensions import db
from app.models.competitor import Competitor
from app.models.user import User
from tests.test_screens import blocks_in
from tests.test_security_data import TestConfig
from tests.test_shell import strip_comments

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"
TEMPLATES = ROOT / "app" / "templates"
COMPONENTS_CSS = STATIC / "css" / "components.css"
SCREENS_CSS = STATIC / "css" / "screens.css"

# Șabloane de nivel 3 și numărul de tabele `table-cards` din fiecare.
CARD_TABLES = {
    "cleanup/index.html": 2,
    "catalog/brands.html": 6,
    "match_scores/rules.html": 1,
    "match_scores/scenario_lab.html": 2,
    "settings/agents.html": 1,
    "settings/users.html": 1,
    "settings/mcp_log.html": 1,
    "site_profiles/source.html": 1,
    "site_profiles/library.html": 2,
    "import_export/mapping.html": 1,
    "ai/workbench.html": 1,
    "scraping/config.html": 3,  # URL-uri, selectori, istoricul joburilor (construit în JS)
}
# Tabele lăsate cu derulare orizontală, cu motivul (nu sunt liste de înregistrări):
SCROLL_ONLY = {
    "ai/workbench.html": "tabel cheie-valoare cu două coloane (datele produsului)",
    "import_export/mapping.html": "previzualizarea CSV: coloanele sunt cele din fișier, nu cele ale aplicației",
    "scraping/config.html": "tabele de diagnostic generate de JavaScript (semnale, redirecționări, meta, selectori testați)",
    "products/partials/ai_batch/_results_panel.html": "rezultate construite și sortate de JavaScript",
    "products/partials/ai_batch/_configuration_panel.html": "tabel de configurare fără antet",
}
# Tabele al căror antet e produs de o buclă Jinja: numărul de coloane nu se poate număra static.
HEADER_FROM_LOOP = {"products/partials/_products_table.html"}


def card_tables(html):
    soup = BeautifulSoup(html, "html.parser")
    return [t for t in soup.find_all("table") if "table-cards" in (t.get("class") or [])]


def static_misalignments(html):
    """Rânduri cu alt număr de celule decât antetul (în șablon, înainte de randare)."""
    bad = []
    for table in card_tables(html):
        head = table.find("thead")
        if head is None:
            bad.append(("fără thead", 0, 0))
            continue
        expected = len(head.find_all("th"))
        body = table.find("tbody")
        for row in body.find_all("tr") if body else []:
            cells = row.find_all("td", recursive=False)
            if any(c.get("colspan") for c in cells):
                continue
            if len(cells) != expected:
                bad.append((row.get("id"), len(cells), expected))
    return bad


class StaticChecks(unittest.TestCase):
    def test_every_card_table_in_templates_is_aligned(self):
        offenders = {}
        for path in sorted(TEMPLATES.rglob("*.html")):
            name = path.relative_to(TEMPLATES).as_posix()
            if name in HEADER_FROM_LOOP:
                continue
            bad = static_misalignments(path.read_text(encoding="utf-8"))
            if bad:
                offenders[name] = bad[:3]
        self.assertEqual(offenders, {})

    def test_the_alignment_check_detects_a_missing_cell(self):
        html = ('<table class="table table-cards"><thead><tr><th>a</th><th>b</th></tr></thead>'
                "<tbody><tr><td>1</td></tr></tbody></table>")
        self.assertEqual(len(static_misalignments(html)), 1)
        self.assertEqual(len(static_misalignments('<table class="table-cards"><tbody></tbody></table>')), 1)

    def test_level_three_tables_are_cards_except_the_documented_ones(self):
        for name, expected in CARD_TABLES.items():
            html = (TEMPLATES / name).read_text(encoding="utf-8")
            found = len(re.findall(r'<table class="[^"]*\btable-cards\b', html))
            self.assertEqual(found, expected, name)

    def test_scraping_config_cards_are_urls_selectors_and_job_history(self):
        html = (TEMPLATES / "scraping/config.html").read_text(encoding="utf-8")
        self.assertEqual(len(re.findall(r'<table class="[^"]*\btable-cards\b', html)), 3)
        self.assertRegex(html, r'<table class="table table-sm table-hover table-cards mb-0">\s*<thead class="table-light">\s*<tr>\s*<th style="width:36px;" data-label="Selecteaza">')
        self.assertRegex(html, r'<table class="table table-sm table-cards mb-3">')
        self.assertRegex(html, r"<th>Job ID</th>")

    def test_scroll_only_tables_stay_inside_a_scroll_wrapper(self):
        from tests.test_design_baseline import count_tables_without_wrapper
        for name in SCROLL_ONLY:
            html = (TEMPLATES / name).read_text(encoding="utf-8")
            self.assertEqual(count_tables_without_wrapper(html), 0, name)

    def test_url_rows_do_not_insert_raw_values(self):
        html = (TEMPLATES / "scraping/config.html").read_text(encoding="utf-8")
        for field in ("u.url", "u.error_msg", "u.product_title", "u.product_sku"):
            raw = re.findall(r"\$\{" + re.escape(field) + r"(?:\.substring\([^)]*\))?\}", html)
            self.assertEqual(raw, [], field)
        self.assertEqual(html.count("escHtml(u.url)"), 8)  # href, title, text și data-url, în cele două constructoare de rânduri

    def test_escape_helper_covers_quotes_and_non_strings(self):
        node = shutil.which("node") or "/home/valpidian/.local/share/capina-dev/node/bin/node"
        if not os.path.exists(node):
            self.skipTest("node nu este disponibil")
        html = (TEMPLATES / "scraping/config.html").read_text(encoding="utf-8")
        match = re.search(r"function escHtml\(s\) \{.*?\n\}\n", html, flags=re.S)
        self.assertIsNotNone(match)
        script = match.group(0) + (
            "const out = escHtml('<a href=\"x\" onclick=\\'y\\'>&');"
            "if (/[<>\"']/.test(out)) { console.error(out); process.exit(1); }"
            "if (escHtml(null) !== '' || escHtml(7) !== '7' || escHtml('&') !== '&amp;') process.exit(2);"
        )
        result = subprocess.run([node, "-e", script], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_select_all_exists_for_phones_where_the_header_is_hidden(self):
        html = (TEMPLATES / "match_scores/scenario_lab.html").read_text(encoding="utf-8")
        self.assertRegex(html, r'<label class="form-check d-md-none[^"]*">')
        self.assertIn("dispatchEvent(new Event('change'))", html)
        self.assertIn('data-label="Selecteaza"', html)

    def test_lists_that_gain_cards_keep_their_action_cells(self):
        for name in ("catalog/brands.html", "cleanup/index.html", "settings/users.html", "settings/agents.html"):
            html = (TEMPLATES / name).read_text(encoding="utf-8")
            self.assertTrue(re.search(r"\bcell-(actions|stack)\b", html), name)
        brands = (TEMPLATES / "catalog/brands.html").read_text(encoding="utf-8")
        self.assertNotIn('<td class="d-flex', brands)  # o celulă flex strică grila cardului


class StylesForLevel3(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.components = strip_comments(COMPONENTS_CSS.read_text(encoding="utf-8"))
        cls.screens = strip_comments(SCREENS_CSS.read_text(encoding="utf-8"))

    def test_headers_with_buttons_wrap_on_phones_only(self):
        phone = blocks_in(self.components, "@media (max-width: 767.98px)")
        selector = [s for s in phone if s.startswith(".d-flex.justify-content-between")]
        self.assertEqual(len(selector), 1)
        body = phone[selector[0]][0]
        self.assertRegex(body, r"flex-wrap\s*:\s*wrap")
        for exempt in (".modal-header", ".modal-footer", ".m-topbar", ".pagination"):
            self.assertIn(f":not({exempt})", selector[0])

    def test_settings_rules_beat_settings_css(self):
        small = blocks_in(self.screens, "@media (max-width: 1199.98px)")  # meniul Setărilor: bandă până la 1199,98 px
        self.assertRegex(small[".settings-shell .settings-nav a"][0], r"min-height\s*:\s*var\(--touch-min\)")
        phone = blocks_in(self.screens, "@media (max-width: 575.98px)")
        self.assertRegex(phone[".settings-shell .settings-kv"][0], r"grid-template-columns\s*:\s*minmax\(0,\s*1fr\)")

    def test_url_links_shrink_on_phones(self):
        phone = blocks_in(self.screens, "@media (max-width: 575.98px)")
        self.assertIn("calc(100vw", phone[".url-link"][0])


class Level3Pages(unittest.TestCase):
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
        admin = User(username="screens3-admin", role="admin", is_active=True)
        admin.set_password("synthetic-Pass-1")
        other = User(username="screens3-op", role="operator", is_active=True)
        other.set_password("synthetic-Pass-2")
        site = Competitor(internal_code="CMP1", source_url="https://site1.ro", source_host="site1.ro",
                          display_name="site1.ro", source_type="competitor")
        db.session.add_all([admin, other, site])
        db.session.commit()
        self.user_id = admin.id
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

    def test_level_three_pages_render_and_keep_their_cards_aligned(self):
        from tests.test_screens_l2 import misaligned_rows
        pages = ["/settings/utilizatori", "/settings/agenti", "/settings/jurnal", "/match-scores/rules", "/match-scores/scenario-lab",
                 "/catalog/brands", "/site-profiles/", "/cleanup/", "/scraping/CMP1"]
        seen = 0
        for path in pages:
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200, path)
            for table in BeautifulSoup(response.get_data(as_text=True), "html.parser").find_all("table", class_="table-cards"):
                seen += 1
                if table.find("thead") and table.find("tbody"):
                    self.assertEqual(misaligned_rows(table), [], path)
        self.assertGreater(seen, 0)

    def test_users_table_has_stacked_forms_and_one_current_user_badge(self):
        page = self.soup("/settings/utilizatori")
        table = page.find("table", class_="table-cards")
        rows = table.find("tbody").find_all("tr")
        self.assertEqual(len(rows), 2)
        for row in rows:
            cells = row.find_all("td")
            self.assertIn("cell-stack", cells[-1]["class"])
            self.assertIn("cell-secondary", cells[3]["class"])
        self.assertEqual([b for b in table.find_all("span", class_="badge") if b.get_text(strip=True) == "tu"].__len__(), 1)

    def test_settings_nav_is_still_present(self):
        page = self.soup("/settings/utilizatori")
        self.assertIsNotNone(page.find("nav", class_="settings-nav"))


if __name__ == "__main__":
    unittest.main()
