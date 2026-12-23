"""M0 — baza designului pentru telefon și tabletă (docs/project/Specificatie_design_mobil_tableta.md §10).

Verificări statice, fără browser și fără bază de date. Pragurile de mai jos sunt starea măsurată la 2026-12-22
(vezi docs/project/Inventar_design_mobil_tableta.md): pot doar să scadă. Când o pagină se repară, se coboară
pragul în același increment; niciun increment nu are voie să le ridice.
"""
import re
import unittest
from pathlib import Path

from bs4 import BeautifulSoup

APP = Path(__file__).resolve().parents[1] / "app"
TEMPLATES = APP / "templates"
STATIC_CSS = APP / "static" / "css"

# Praguri (starea de la 2026-12-22).
MAX_TABLES_WITHOUT_SCROLL_WRAPPER = 0
MAX_STYLE_BLOCKS = 7
MAX_INLINE_WIDTH_OR_GRID_STYLES = 92
MAX_SMALL_FONT_DECLARATIONS = 17

# Șabloane întregi care nu extind `base.html` (pagini separate sau fragmente incluse).
STANDALONE_PAGES = {"base.html", "auth/login.html", "pwa/offline.html"}
FRAGMENT_DIRS = {"partials", "layout"}

REQUIRED_TOKENS = {
    "--touch-min": "44px",
    "--fs-min": "0.75rem",
    "--fs-input": "1rem",
}


def _templates():
    return sorted(TEMPLATES.rglob("*.html"))


def _relative(path):
    return path.relative_to(TEMPLATES).as_posix()


def count_tables_without_wrapper(html):
    """Tabelele care nu au un părinte cu `.table-responsive` sau cu `overflow-x`/`overflow:auto`."""
    soup = BeautifulSoup(html, "html.parser")
    missing = 0
    for table in soup.find_all("table"):
        wrapped = False
        for ancestor in table.parents:
            if not getattr(ancestor, "name", None):
                continue
            style = (ancestor.get("style") or "").replace(" ", "")
            if "table-responsive" in (ancestor.get("class") or []) or "overflow-x" in style or "overflow:auto" in style:
                wrapped = True
                break
        if not wrapped:
            missing += 1
    return missing


def count_style_blocks(html):
    return len(BeautifulSoup(html, "html.parser").find_all("style"))


def count_inline_width_styles(html):
    return len(re.findall(r'style="[^"]*(?:width|grid-template)[^"]*"', html))


def count_small_fonts(text):
    """Declarații `font-size` sub 0,75 rem (12 px)."""
    return len(re.findall(r"font-size:\s*0\.(?:[0-6]\d*|7(?:[0-4]\d*)?)rem", text))


class CounterSelfTests(unittest.TestCase):
    """Numărătoarele trebuie să prindă ce spun că prind; altfel pragurile nu valorează nimic."""

    def test_table_without_wrapper_is_counted(self):
        self.assertEqual(count_tables_without_wrapper("<table><tr><td>x</td></tr></table>"), 1)

    def test_table_inside_responsive_wrapper_is_not_counted(self):
        html = '<div class="table-responsive"><table><tr><td>x</td></tr></table></div>'
        self.assertEqual(count_tables_without_wrapper(html), 0)

    def test_table_inside_scroll_style_is_not_counted(self):
        html = '<div style="overflow-x: auto"><table><tr><td>x</td></tr></table></div>'
        self.assertEqual(count_tables_without_wrapper(html), 0)

    def test_nested_wrapper_further_up_counts(self):
        html = '<div class="table-responsive"><section><table></table></section></div>'
        self.assertEqual(count_tables_without_wrapper(html), 0)

    def test_style_blocks_and_inline_widths(self):
        html = '<style>a{}</style><div style="width: 300px"></div><div style="color:red"></div>'
        self.assertEqual(count_style_blocks(html), 1)
        self.assertEqual(count_inline_width_styles(html), 1)

    def test_small_fonts(self):
        self.assertEqual(count_small_fonts("a{font-size: 0.65rem} b{font-size:0.7rem} c{font-size: 0.8rem}"), 2)


class ViewportAndTokens(unittest.TestCase):
    def test_pages_declare_viewport(self):
        for name in ("base.html", "auth/login.html"):
            html = (TEMPLATES / name).read_text(encoding="utf-8")
            self.assertIn('name="viewport"', html, name)
            self.assertIn("width=device-width", html, name)

    def test_base_declares_theme_color(self):
        self.assertIn('name="theme-color"', (TEMPLATES / "base.html").read_text(encoding="utf-8"))

    def test_tokens_file_defines_the_required_values(self):
        css = (STATIC_CSS / "tokens.css").read_text(encoding="utf-8")
        for name, value in REQUIRED_TOKENS.items():
            self.assertRegex(css, rf"{re.escape(name)}:\s*{re.escape(value)}\s*;", name)

    def test_tokens_file_documents_the_breakpoints(self):
        css = (STATIC_CSS / "tokens.css").read_text(encoding="utf-8")
        for breakpoint in ("576px", "768px", "992px", "1200px"):
            self.assertIn(breakpoint, css)

    def test_tokens_only_define_variables(self):
        """M0 nu schimbă aspectul: în afară de `:root`, fișierul nu conține reguli."""
        css = (STATIC_CSS / "tokens.css").read_text(encoding="utf-8")
        css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
        selectors = [part.split("{")[0].strip() for part in css.split("}") if "{" in part]
        self.assertEqual(selectors, [":root"])

    def test_base_links_tokens_before_main_css(self):
        html = (TEMPLATES / "base.html").read_text(encoding="utf-8")
        tokens = html.index("css/tokens.css")
        main = html.index("css/main.css")
        self.assertLess(tokens, main)


class TemplateRules(unittest.TestCase):
    def test_every_page_extends_the_base(self):
        offenders = []
        for path in _templates():
            name = _relative(path)
            if name in STANDALONE_PAGES or path.name.startswith("_") or name.split("/")[0] in FRAGMENT_DIRS:
                continue
            html = path.read_text(encoding="utf-8")
            if not re.search(r'{%\s*extends\s+"', html):
                offenders.append(name)
        self.assertEqual(offenders, [], "Pagini care nu extind base.html (sau un șablon care îl extinde)")

    def test_tables_without_scroll_wrapper_do_not_grow(self):
        total = sum(count_tables_without_wrapper(p.read_text(encoding="utf-8")) for p in _templates())
        self.assertLessEqual(total, MAX_TABLES_WITHOUT_SCROLL_WRAPPER,
                             "Un tabel nou trebuie să fie într-un `.table-responsive` (sau macro-ul M2)")

    def test_style_blocks_do_not_grow(self):
        total = sum(count_style_blocks(p.read_text(encoding="utf-8")) for p in _templates())
        self.assertLessEqual(total, MAX_STYLE_BLOCKS, "Stilurile noi merg în fișiere CSS, cu jetoane")

    def test_inline_widths_do_not_grow(self):
        total = sum(count_inline_width_styles(p.read_text(encoding="utf-8")) for p in _templates())
        self.assertLessEqual(total, MAX_INLINE_WIDTH_OR_GRID_STYLES,
                             "Lățimile și grilele fixe în `style=` blochează adaptarea la ecran")

    def test_small_fonts_do_not_grow(self):
        total = sum(count_small_fonts(p.read_text(encoding="utf-8")) for p in _templates())
        total += sum(count_small_fonts(p.read_text(encoding="utf-8")) for p in STATIC_CSS.rglob("*.css"))
        self.assertLessEqual(total, MAX_SMALL_FONT_DECLARATIONS, "Textul sub 12 px nu se citește pe telefon")


if __name__ == "__main__":
    unittest.main()
