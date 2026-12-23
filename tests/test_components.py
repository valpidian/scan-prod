"""M2 — componentele pentru telefon și tabletă (docs/project/Specificatie_design_mobil_tableta.md §7).

Verificări statice și pe un DOM simulat; fără browser, fără rețea, fără baza reală. Aspectul se verifică pe
dispozitive (NOT_RUN aici).
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from bs4 import BeautifulSoup

from app import create_app
from tests.test_security_data import TestConfig
from tests.test_shell import split_blocks, strip_comments

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"
TEMPLATES = ROOT / "app" / "templates"
COMPONENTS_CSS = STATIC / "css" / "components.css"
TABLES_JS = STATIC / "js" / "responsive-tables.js"
HARNESS = ROOT / "tests" / "tables_harness.js"

ALLOWED_TOP_LEVEL = {".table-sticky-first thead th:first-child", ".table-sticky-first tbody td:first-child",
                     ".form-actions"}
ALLOWED_MEDIA = {
    "@media (max-width: 991.98px), (pointer: coarse)",
    "@media (max-width: 991.98px)",
    "@media (max-width: 767.98px)",
    "@media (max-width: 575.98px)",
}


def rules_of(css, prelude):
    found = {}
    for block_prelude, body in split_blocks(css):
        if block_prelude == prelude:
            for selector, inner in split_blocks(body):
                found.setdefault(re.sub(r"\s+", " ", selector), []).append(inner)
    return found


class ComponentStyles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.css = strip_comments(COMPONENTS_CSS.read_text(encoding="utf-8"))
        cls.blocks = split_blocks(cls.css)

    def test_desktop_with_a_mouse_is_untouched(self):
        outside = []
        for prelude, _body in self.blocks:
            if prelude.startswith("@"):
                continue
            outside.extend(re.sub(r"\s+", " ", part.strip()) for part in prelude.split(","))
        self.assertTrue(outside)
        self.assertEqual(set(outside) - ALLOWED_TOP_LEVEL, set())

    def test_only_the_documented_conditions_are_used(self):
        used = {re.sub(r"\s+", " ", prelude) for prelude, _ in self.blocks if prelude.startswith("@")}
        self.assertEqual(used - ALLOWED_MEDIA, set())
        self.assertGreaterEqual(len(used), 4)

    def test_nothing_sets_text_below_12px(self):
        for match in re.finditer(r"font-size:\s*([^;]+);", self.css):
            value = match.group(1).strip()
            if value.startswith("var("):
                self.assertRegex(value, r"var\(--fs-(min|sm|base|input|lg|xl|2xl)\)", value)
            elif value.endswith("rem"):
                self.assertGreaterEqual(float(value[:-3]), 0.75, value)

    def test_touch_targets_and_inputs_use_the_tokens(self):
        rules = rules_of(self.css, "@media (max-width: 991.98px), (pointer: coarse)")
        self.assertIn("min-height: var(--touch-min)", rules[".btn"][0])
        form = rules[".form-control, .form-select"][0]
        self.assertIn("min-height: var(--touch-min)", form)
        self.assertIn("font-size: var(--fs-input)", form)
        self.assertIn("min-width: var(--touch-min)", rules[".page-link"][0])
        self.assertIn("min-height: var(--touch-min)", rules[".dropdown-item, .list-group-item-action, .nav-link"][0])
        self.assertIn("width: var(--touch-min)", rules[".action-btn"][0])

    def test_table_cards_keep_the_header_for_screen_readers(self):
        rules = rules_of(self.css, "@media (max-width: 767.98px)")
        head = rules[".table-cards thead"][0]
        self.assertNotRegex(head, r"display:\s*none")
        self.assertRegex(head, r"clip:\s*rect\(0 0 0 0\)")
        self.assertIn("content: attr(data-label)", rules[".table-cards td::before"][0])

    def test_table_cards_handle_unlabelled_colspan_and_empty_cells(self):
        rules = rules_of(self.css, "@media (max-width: 767.98px)")
        self.assertIn(".table-cards td:not([data-label]), .table-cards td[colspan]", rules)
        self.assertRegex(rules[".table-cards td[data-empty]"][0], r"display:\s*none")
        self.assertIn("content: none", rules[".table-cards td:not([data-label])::before, .table-cards td[colspan]::before"][0])

    def test_table_cards_only_below_the_tablet_breakpoint(self):
        for prelude, body in self.blocks:
            if ".table-cards" in body:
                self.assertEqual(prelude, "@media (max-width: 767.98px)")

    def test_modals_go_full_screen_only_on_phones(self):
        rules = rules_of(self.css, "@media (max-width: 575.98px)")
        content = rules[".modal-content"][0]
        self.assertRegex(content, r"min-height:\s*100dvh")
        self.assertIn("var(--safe-top)", content)
        self.assertRegex(rules[".modal-footer"][0], r"position:\s*sticky")

    def test_form_actions_sit_above_the_bottom_bar(self):
        rules = rules_of(self.css, "@media (max-width: 991.98px)")
        self.assertIn("var(--bottombar-h)", rules[".form-actions"][0])

    def test_scroll_wrappers_really_scroll(self):
        tables_css = strip_comments((STATIC / "css" / "tables.css").read_text(encoding="utf-8"))
        wrapper = re.search(r"\.table-responsive\s*\{([^}]*)\}", tables_css).group(1)
        self.assertRegex(wrapper, r"overflow-x:\s*auto")
        self.assertNotRegex(wrapper, r"overflow:\s*hidden")

    def test_stylesheet_and_script_are_linked_in_order(self):
        html = (TEMPLATES / "base.html").read_text(encoding="utf-8")
        self.assertLess(html.index("css/shell.css"), html.index("css/components.css"))
        self.assertIn("js/responsive-tables.js", html)


class TableMacro(unittest.TestCase):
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

    @classmethod
    def tearDownClass(cls):
        with cls.app.app_context():
            from app.extensions import db
            db.session.remove()
            db.engine.dispose()
        cls.temp_dir.cleanup()

    def render(self, call_args, body="<thead><tr><th>A</th></tr></thead><tbody><tr><td>1</td></tr></tbody>"):
        source = ('{% from "partials/_macros.html" import responsive_table %}'
                  f"{{% call responsive_table({call_args}) %}}{body}{{% endcall %}}")
        with self.app.app_context():
            return self.app.jinja_env.from_string(source).render()

    def table(self, html):
        return BeautifulSoup(html, "html.parser").find("table")

    def test_default_is_a_scroll_wrapper(self):
        soup = BeautifulSoup(self.render(""), "html.parser")
        wrapper = soup.find("div", class_="table-responsive")
        self.assertIsNotNone(wrapper)
        table = wrapper.find("table")
        self.assertEqual(table["class"], ["table"])
        self.assertEqual(table.find("td").text, "1")

    def test_cards_mode_and_sticky_first(self):
        self.assertIn("table-cards", self.table(self.render('mode="cards"'))["class"])
        sticky = self.table(self.render("sticky_first=true"))["class"]
        self.assertIn("table-sticky-first", sticky)
        self.assertNotIn("table-cards", sticky)

    def test_cards_mode_wins_over_sticky_first(self):
        classes = self.table(self.render('mode="cards", sticky_first=true'))["class"]
        self.assertIn("table-cards", classes)
        self.assertNotIn("table-sticky-first", classes)

    def test_unknown_mode_falls_back_to_scroll(self):
        self.assertEqual(self.table(self.render('mode="bogus"'))["class"], ["table"])

    def test_extra_classes_and_id(self):
        table = self.table(self.render('classes="table-sm table-hover", table_id="t1"'))
        self.assertEqual(table["class"], ["table", "table-sm", "table-hover"])
        self.assertEqual(table["id"], "t1")

    def test_arguments_are_escaped(self):
        html = self.render('classes=\'x"><script>alert(1)</script>\', table_id=\'a"b\'')
        self.assertNotIn("<script>alert", html)
        self.assertEqual(self.table(html)["id"], 'a"b')
        self.assertEqual(len(BeautifulSoup(html, "html.parser").find_all("script")), 0)
        self.assertEqual(self.table(self.render('classes="a", table_id=\'x" onclick="y\'')).get("onclick"), None)

    def test_macro_output_passes_the_wrapper_rule(self):
        from tests.test_design_baseline import count_tables_without_wrapper
        self.assertEqual(count_tables_without_wrapper(self.render('mode="cards"')), 0)


class TemplatesUsingCards(unittest.TestCase):
    def test_every_cards_table_has_a_header_with_labels(self):
        """Un tabel-card fără `<thead><th>` ar produce carduri fără etichete."""
        offenders = []
        for path in sorted(TEMPLATES.rglob("*.html")):
            html = path.read_text(encoding="utf-8")
            if "partials/_macros.html" == path.relative_to(TEMPLATES).as_posix():
                continue
            for table in BeautifulSoup(html, "html.parser").find_all("table"):
                if "table-cards" in (table.get("class") or []) and not table.select("thead th"):
                    offenders.append(path.relative_to(TEMPLATES).as_posix())
        self.assertEqual(offenders, [])


@unittest.skipUnless(shutil.which("node"), "node nu este instalat")
class TablesScript(unittest.TestCase):
    def test_script_is_valid_javascript(self):
        result = subprocess.run(["node", "--check", str(TABLES_JS)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_behaviour_on_a_minimal_dom(self):
        result = subprocess.run(["node", str(HARNESS), str(TABLES_JS)], capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(result.returncode, 0, result.stderr)
        outcome = json.loads(result.stdout)
        self.assertGreaterEqual(len(outcome), 16)
        self.assertEqual([name for name, value in outcome.items() if value is not True], [], outcome)


if __name__ == "__main__":
    unittest.main()
