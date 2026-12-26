"""Meniurile din conținut (Setări, file) pe telefon: bandă care derulează lateral și fără conținut tăiat.

Constatare din verificarea în browser (M8): pagina Setări → Domeniu avea cardurile tăiate la dreapta, fiindcă
o coloană de grilă `1fr` se lărgea după un text lung (`minmax(auto, 1fr)`), iar suprafața taie conținutul (`overflow: clip`)
în loc să deruleze, deci depășirea nu se vedea ca derulare orizontală. Testele fixează cauza și noul meniu; măsurătoarea
efectivă este `tools/ui_audit.py` (NOT_RUN în suită).
"""
import re
import unittest
from pathlib import Path

from tests.test_screens import blocks_in
from tests.test_shell import strip_comments

ROOT = Path(__file__).resolve().parents[1]
CSS = ROOT / "app" / "static" / "css"
TEMPLATES = ROOT / "app" / "templates"


class SettingsGridCannotGrowWithItsContent(unittest.TestCase):
    def setUp(self):
        self.settings = (CSS / "settings.css").read_text(encoding="utf-8")

    def test_grid_columns_use_minmax_zero(self):
        self.assertIn(".settings-shell { display: grid; grid-template-columns: 250px minmax(0, 1fr);", self.settings)
        self.assertRegex(self.settings, r"\.settings-kv \{[^}]*grid-template-columns: minmax\(180px, 34%\) minmax\(0, 1fr\)")
        phone = re.search(r"@media \(max-width: 1199\.98px\) \{(.*?)\n\}", self.settings, re.S).group(1)
        self.assertIn("grid-template-columns: minmax(0, 1fr)", phone)
        self.assertNotRegex(phone, r"grid-template-columns:\s*1fr")

    def test_main_column_and_values_may_shrink_and_wrap(self):
        self.assertRegex(self.settings, r"\.settings-main \{ min-width: 0; \}")
        self.assertRegex(self.settings, r"\.settings-kv dd \{[^}]*overflow-wrap: anywhere")

    def test_flex_text_containers_may_shrink_on_phones(self):
        a11y = strip_comments((CSS / "a11y.css").read_text(encoding="utf-8"))
        phone = blocks_in(a11y, "@media (max-width: 767.98px)")
        self.assertTrue(any(".d-flex > div" in selector for selector in phone))
        self.assertRegex(a11y, r"select, \.form-select \{ max-width: 100%; \}")


class SettingsMenuIsAScrollableStrip(unittest.TestCase):
    def setUp(self):
        self.screens = strip_comments((CSS / "screens.css").read_text(encoding="utf-8"))
        self.wide = blocks_in(self.screens, "@media (max-width: 1199.98px)")
        self.tablet = blocks_in(self.screens, "@media (max-width: 991.98px)")
        self.phone = blocks_in(self.screens, "@media (max-width: 575.98px)")

    def test_nav_is_a_sticky_one_line_strip_that_scrolls_sideways(self):
        nav = self.wide[".settings-shell .settings-nav"][0]
        for needle in ("position: sticky", "flex-wrap: nowrap", "overflow-x: auto", "scroll-snap-type: x proximity"):
            self.assertIn(needle, nav)
        # sub 992 px bara de sus e lipită: meniul se oprește sub ea
        self.assertIn("top: calc(var(--topbar-h) + var(--safe-top) + var(--sp-2))", self.tablet[".settings-shell .settings-nav"][0])

    def test_items_are_touch_sized_pills_that_do_not_shrink(self):
        item = self.wide[".settings-shell .settings-nav a"][0]
        for needle in ("flex: 0 0 auto", "min-height: var(--touch-min)", "white-space: nowrap", "border-radius: var(--radius-pill)"):
            self.assertIn(needle, item)

    def test_title_and_admin_badge_do_not_take_space_on_phones(self):
        self.assertIn("display: none", self.wide[".settings-shell .settings-nav-title"][0])
        self.assertIn("display: none", self.phone[".settings-shell .settings-nav-badge"][0])

    def test_active_section_is_centred_by_the_layout(self):
        layout = (TEMPLATES / "settings" / "_layout.html").read_text(encoding="utf-8")
        self.assertIn("nav.scrollLeft = active.offsetLeft", layout)
        self.assertIn("a.is-active", layout)
        self.assertIn('aria-label="Secțiunile setărilor"', layout)


class OtherContentTabsScroll(unittest.TestCase):
    def test_import_and_scan_tabs_scroll_instead_of_wrapping(self):
        for name in ("import_export/import.html", "scraping/index.html", "scraping/config.html"):
            text = (TEMPLATES / name).read_text(encoding="utf-8")
            self.assertRegex(text, r'<ul class="nav nav-tabs [^"]*tabs-scroll', name)

    def test_scan_header_badges_wrap(self):
        text = (TEMPLATES / "scraping" / "config.html").read_text(encoding="utf-8")
        self.assertIn('<div class="ms-auto d-flex flex-wrap gap-2">', text)


class AuditCountsClippedOverflow(unittest.TestCase):
    def test_audit_trusts_only_containers_that_scroll(self):
        tool = (ROOT / "tools" / "ui_audit.py").read_text(encoding="utf-8")
        self.assertIn("if (/(auto|scroll)/.test(o.overflowX)) return true;", tool)
        self.assertNotIn("auto|scroll|hidden|clip", tool)


if __name__ == "__main__":
    unittest.main()
