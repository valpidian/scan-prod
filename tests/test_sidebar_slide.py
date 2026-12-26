"""Meniul din stânga glisabil: mâner accesibil, reguli doar pentru desktop, stare memorată, gesturi pentru sertar.

Fără rețea și fără browser (verificare statică a șabloanelor, CSS și JS; sintaxa JS cu `node --check` dacă există).
Comportamentul în browser a fost verificat separat cu Chrome (vezi `docs/project/Plan_etape_implementare.md`).
"""
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from tests.test_shell import split_blocks, strip_comments

ROOT = Path(__file__).resolve().parents[1]
BASE = (ROOT / "app/templates/base.html").read_text(encoding="utf-8")
CSS = (ROOT / "app/static/css/sidebar-slide.css").read_text(encoding="utf-8")
JS_PATH = ROOT / "app/static/js/sidebar-slide.js"
JS = JS_PATH.read_text(encoding="utf-8")


class HandleMarkupTests(unittest.TestCase):
    def handle(self):
        match = re.search(r"<button[^>]*id=\"sidebar-handle\"[^>]*>", BASE, re.S)
        self.assertIsNotNone(match, "mânerul lipsește din base.html")
        return match.group(0)

    def test_handle_is_a_named_button_bound_to_the_menu(self):
        tag = self.handle()
        self.assertIn('type="button"', tag)
        self.assertIn('aria-controls="app-drawer"', tag)
        self.assertIn("aria-expanded=", tag)
        self.assertRegex(tag, r'aria-label="[^"]{8,}"')
        self.assertIn('id="app-drawer"', BASE)

    def test_assets_are_linked_in_order(self):
        self.assertLess(BASE.index("css/screens.css"), BASE.index("css/sidebar-slide.css"))
        self.assertLess(BASE.index("css/sidebar-slide.css"), BASE.index("block extra_head"))
        self.assertLess(BASE.index("js/shell.js"), BASE.index("js/sidebar-slide.js"))

    def test_saved_state_is_applied_before_first_paint(self):
        head = BASE[:BASE.index("</head>")]
        self.assertIn("scanprod.sidebar", head)
        self.assertIn("sidebar-collapsed", head)
        self.assertLess(head.index("scanprod.sidebar"), head.index("css/tokens.css"))
        self.assertIn('"scanprod.sidebar"', JS)


class CssTests(unittest.TestCase):
    def test_handle_is_hidden_below_desktop_and_rules_are_desktop_only(self):
        blocks = split_blocks(strip_comments(CSS))
        top_level = [prelude.strip() for prelude, _ in blocks if not prelude.strip().startswith("@")]
        self.assertEqual(top_level, [".sidebar-handle"])
        body = dict((p.strip(), b) for p, b in blocks)[".sidebar-handle"]
        self.assertIn("display: none", body)
        for prelude, _ in blocks:
            if prelude.strip().startswith("@media"):
                self.assertIn("min-width: 992px", prelude)

    def test_collapsed_menu_is_not_focusable(self):
        css = strip_comments(CSS)
        self.assertRegex(css, r"html\.sidebar-collapsed \.app-sidebar\s*\{[^}]*visibility:\s*hidden")

    def test_grid_column_follows_the_variable(self):
        self.assertRegex(strip_comments(CSS), r"grid-template-columns:\s*var\(--sidebar-col")


class ScriptTests(unittest.TestCase):
    def test_script_covers_drag_keyboard_snap_and_swipe(self):
        for needle in ("pointerdown", "pointermove", "pointerup", "ArrowLeft", "ArrowRight", "Home", "dblclick",
                       "touchstart", "touchend", "data-shell-close", 'data-shell-toggle="drawer"',
                       "setPointerCapture", "localStorage", "SNAP"):
            self.assertIn(needle, JS, needle)

    def test_width_is_bounded(self):
        self.assertRegex(JS, r"MIN\s*=\s*\d+,\s*MAX\s*=\s*\d+")
        match = re.search(r"MIN\s*=\s*(\d+),\s*MAX\s*=\s*(\d+),\s*SNAP\s*=\s*(\d+)", JS)
        low, high, snap = map(int, match.groups())
        self.assertTrue(snap < low < high <= 600)

    @unittest.skipUnless(shutil.which("node"), "node nu este instalat")
    def test_syntax(self):
        result = subprocess.run(["node", "--check", str(JS_PATH)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
