"""M8 — conformitate WCAG 2.2 A/AA și criteriile mobile din SMO Manager (docs/project/Specificatie_design_mobil_tableta.md §11.7).

Fără rețea și fără browser. Contrastul se calculează din valorile scrise în `a11y.css`; câmpurile fără nume,
identificatorii duplicați, limba paginii, legătura „Sari la conținut” și dimensiunea minimă a textului se verifică
pe paginile randate și pe sursele CSS/șabloane. Verificarea în browser (suprafețe, ținte, focus) este
`tools/ui_audit.py`; NOT_RUN în suita automată.
"""
import os
import re
import tempfile
import unittest
from pathlib import Path

from bs4 import BeautifulSoup
from flask import g

from app import create_app
from app.extensions import db
from app.models.competitor import Competitor
from app.models.competitor_product import CompetitorProduct
from app.models.matching_rule import MatchingRule
from app.models.user import User
from tests.test_security_data import TestConfig

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"
TEMPLATES = ROOT / "app" / "templates"
A11Y = STATIC / "css" / "a11y.css"


def luminance(hex_color):
    value = hex_color.lstrip("#")
    r, g_, b = (int(value[i:i + 2], 16) / 255 for i in (0, 2, 4))
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g_) + 0.0722 * f(b)


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


# Fundalurile pe care apare textul în aplicație (alb, cardurile ușor gri, fundalul paginii, alerte, cod).
BACKGROUNDS = {"alb": "#ffffff", "card": "#fafbfd", "pagina": "#edf2f7", "alerta-succes": "#d1e7dd",
               "avertisment": "#fff3cd", "cod": "#f8f9fa"}


def declared(name):
    match = re.search(rf"{re.escape(name)}\s*:\s*(#[0-9a-fA-F]{{6}})", A11Y.read_text(encoding="utf-8"))
    assert match, name
    return match.group(1)


class ContrastTokens(unittest.TestCase):
    def test_text_colours_reach_4_5_on_every_background(self):
        for token in ("--accent-text", "--text-muted", "--bs-link-color", "--bs-code-color"):
            for label, background in BACKGROUNDS.items():
                if token == "--bs-code-color" and label in ("pagina",):
                    continue
                ratio = contrast(declared(token), background)
                self.assertGreaterEqual(ratio, 4.5, f"{token} pe {label}: {ratio:.2f}")

    def test_warning_and_info_text_utilities_reach_4_5_on_white(self):
        css = A11Y.read_text(encoding="utf-8")
        for selector in (".text-warning", ".text-info"):
            colour = re.search(rf"{re.escape(selector)}\s*\{{\s*color:\s*(#[0-9a-f]{{6}})", css).group(1)
            self.assertGreaterEqual(contrast(colour, "#ffffff"), 4.5, selector)

    def test_primary_button_and_offline_button_reach_4_5_with_white_text(self):
        css = A11Y.read_text(encoding="utf-8")
        bg = re.search(r"\.btn-primary\s*\{\s*--bs-btn-bg:\s*(#[0-9a-f]{6})", css).group(1)
        self.assertGreaterEqual(contrast("#ffffff", bg), 4.5)
        offline = (STATIC / "css" / "offline.css").read_text(encoding="utf-8")
        bg2 = re.search(r"\.offline-retry\s*\{[^}]*background:\s*(#[0-9a-f]{6})", offline, re.S).group(1)
        self.assertGreaterEqual(contrast("#ffffff", bg2), 4.5)

    def test_focus_ring_reaches_3_to_1_against_white_and_dark_surfaces(self):
        self.assertGreaterEqual(contrast(declared("--focus-ring"), "#ffffff"), 3)
        self.assertGreaterEqual(contrast(declared("--focus-ring-on-dark"), "#0f172a"), 3)

    def test_badges_with_light_backgrounds_use_dark_text(self):
        css = A11Y.read_text(encoding="utf-8")
        self.assertRegex(css, r"\.badge\.bg-warning,\s*\.badge\.bg-info\s*\{\s*color:\s*#212529")
        self.assertGreaterEqual(contrast("#212529", "#ffc107"), 7)


class StaticRules(unittest.TestCase):
    def test_base_layout_declares_language_skip_link_main_and_loads_a11y_last(self):
        base = (TEMPLATES / "base.html").read_text(encoding="utf-8")
        self.assertIn('<html lang="ro">', base)
        self.assertRegex(base, r'<a class="skip-link" href="#main-content">')
        self.assertRegex(base, r'<main class="app-main" id="main-content" tabindex="-1">')
        head = base[: base.index("</head>")]
        self.assertGreater(head.index("css/a11y.css"), head.index("block extra_head"))
        self.assertGreater(head.index("css/a11y.css"), head.index("css/screens.css"))

    def test_every_standalone_page_declares_language_and_viewport(self):
        for name in ("auth/login.html", "pwa/offline.html"):
            text = (TEMPLATES / name).read_text(encoding="utf-8")
            self.assertIn('<html lang="ro">', text, name)
            self.assertIn("width=device-width, initial-scale=1", text, name)
        for path in TEMPLATES.rglob("*.html"):
            self.assertNotRegex(path.read_text(encoding="utf-8", errors="ignore"),
                                r"user-scalable\s*=\s*(no|0)|maximum-scale\s*=\s*1(\.0)?\b", str(path))

    def test_no_text_smaller_than_12px_is_declared(self):
        offenders = []
        pattern = re.compile(r"font-size\s*:\s*(\d*\.?\d+)(rem|px)")
        for path in list(TEMPLATES.rglob("*.html")) + [p for p in (STATIC / "css").glob("*.css")] + list((STATIC / "js").glob("*.js")):
            for match in pattern.finditer(path.read_text(encoding="utf-8", errors="ignore")):
                value, unit = float(match.group(1)), match.group(2)
                if (unit == "rem" and value < 0.75) or (unit == "px" and value < 12):
                    offenders.append(f"{path.relative_to(ROOT)}: {match.group(0)}")
        self.assertEqual(offenders, [])

    def test_a11y_layer_has_the_required_rules(self):
        css = A11Y.read_text(encoding="utf-8")
        self.assertRegex(css, r":focus-visible\s*\{\s*outline:\s*3px solid")
        self.assertIn("scroll-padding-top", css)
        self.assertIn("prefers-reduced-motion: reduce", css)
        self.assertRegex(css, r"\.form-check-input\s*\{\s*width:\s*1\.5rem;\s*height:\s*1\.5rem")
        self.assertIn(".skip-link", css)

    def test_important_in_the_layer_is_limited_to_documented_cases(self):
        css = A11Y.read_text(encoding="utf-8")
        lines = [line for line in css.splitlines() if "!important" in line and not line.strip().startswith(("/*", "*"))]
        allowed = (".text-warning", ".text-info", ".badge", "*, *::before", "animation-iteration-count", "scroll-behavior")
        for line in lines:
            self.assertTrue(any(token in line for token in allowed), line)


def accessible_name(element, soup):
    if element.get("aria-label", "").strip() or element.get("title", "").strip():
        return True
    labelled = element.get("aria-labelledby")
    if labelled and all(soup.find(id=i) for i in labelled.split()):
        return True
    element_id = element.get("id")
    if element_id and soup.find("label", attrs={"for": element_id}):
        return True
    return element.find_parent("label") is not None


class RenderedPages(unittest.TestCase):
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
        admin = User(username="conf-admin", role="admin", is_active=True)
        admin.set_password("synthetic-Pass-1")
        db.session.add(admin)
        db.session.add_all([
            Competitor(internal_code="CMP1", source_url="https://site1.ro", source_host="site1.ro",
                       display_name="site1.ro", source_type="competitor"),
            Competitor(internal_code="CMP2", source_url="https://site2.ro", source_host="site2.ro",
                       display_name="site2.ro", source_type="own"),
        ])
        for index in range(1, 4):
            db.session.add(CompetitorProduct(cod_competitor="CMP1", sku=f"SKU-{index}", title=f"Produs sintetic {index}",
                                             pret=100.0 + index, brand="Marca"))
        db.session.commit()
        MatchingRule.seed_defaults()
        self.user_id = admin.id
        g.pop("current_user", None)
        self.client = self.app.test_client()
        with self.client.session_transaction() as session:
            session["user_id"] = self.user_id

    def tearDown(self):
        db.session.remove()
        self.ctx.pop()

    PAGES = ["/", "/ai/config", "/catalog/brands", "/catalog/discovery", "/catalog/review", "/catalog/sources",
             "/cleanup/", "/competitors/", "/competitors/CMP1", "/io/export", "/io/import", "/match-scores/review",
             "/match-scores/rules", "/match-scores/scenario-lab", "/notifications/", "/products/", "/products/1",
             "/products/excluded", "/search-config/", "/search/", "/settings/", "/settings/agenti", "/settings/cont",
             "/settings/integrari", "/settings/jurnal", "/settings/parametri", "/settings/sistem",
             "/settings/utilizatori", "/settings/web", "/site-profiles/", "/site-profiles/sursa/CMP1",
             "/scraping/", "/scraping/CMP1", "/ai/associate/1"]

    def soups(self):
        for path in self.PAGES:
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200, path)
            yield path, BeautifulSoup(response.get_data(as_text=True), "html.parser")

    def test_pages_declare_language_title_one_main_and_skip_target(self):
        for path, soup in self.soups():
            self.assertEqual(soup.html.get("lang"), "ro", path)
            self.assertTrue(soup.title and soup.title.get_text(strip=True), path)
            self.assertEqual(len(soup.find_all("main")), 1, path)
            self.assertEqual(soup.find("main").get("id"), "main-content", path)
            self.assertTrue(soup.find("a", class_="skip-link"), path)

    def test_every_form_control_has_an_accessible_name(self):
        offenders = []
        for path, soup in self.soups():
            for control in soup.find_all(["input", "select", "textarea"]):
                if control.name == "input" and control.get("type") in {"hidden", "submit", "button", "reset", "image"}:
                    continue
                if control.find_parent(attrs={"hidden": True}) or control.find_parent(style=re.compile(r"display:\s*none")):
                    pass
                if not accessible_name(control, soup):
                    offenders.append(f"{path}: {str(control)[:110]}")
        self.assertEqual(offenders, [])

    def test_icon_only_links_and_buttons_have_a_name(self):
        offenders = []
        for path, soup in self.soups():
            for element in soup.find_all(["a", "button"]):
                if element.name == "a" and not element.get("href"):
                    continue
                if element.get_text(strip=True) or element.get("aria-label") or element.get("title") \
                        or element.get("aria-labelledby") or element.find("img", alt=re.compile(".")):
                    continue
                offenders.append(f"{path}: {str(element)[:110]}")
        self.assertEqual(offenders, [])

    def test_no_duplicate_ids_on_a_page(self):
        offenders = []
        for path, soup in self.soups():
            seen, duplicates = set(), set()
            for element in soup.find_all(id=True):
                (duplicates if element["id"] in seen else seen).add(element["id"])
            if duplicates:
                offenders.append(f"{path}: {sorted(duplicates)[:5]}")
        self.assertEqual(offenders, [])

    def test_tables_with_data_have_header_cells(self):
        offenders = []
        for path, soup in self.soups():
            for table in soup.find_all("table"):
                body = table.find("tbody")
                if not (body and body.find("tr")):
                    continue
                if not table.find("th"):
                    offenders.append(f"{path}: {str(table)[:90]}")
                elif not table.find("thead"):
                    # tabel cheie–valoare: fiecare rând își are celula de antet
                    for row in body.find_all("tr", recursive=False):
                        if not row.find("th"):
                            offenders.append(f"{path}: rând fără antet: {str(row)[:90]}")
        self.assertEqual(offenders, [])


if __name__ == "__main__":
    unittest.main()
