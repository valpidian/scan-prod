"""M1 — shell-ul pentru telefon și tabletă (docs/project/Specificatie_design_mobil_tableta.md §5).

Date sintetice, bază în memorie; fără rețea și fără browser. Aspectul se verifică pe dispozitive (NOT_RUN aici);
testele de mai jos apără structura, accesibilitatea de bază și regula că desktopul rămâne neschimbat.
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from app import create_app
from app.extensions import db
from app.models.competitor import Competitor
from app.models.user import User
from tests.test_security_data import TestConfig

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"
SHELL_CSS = STATIC / "css" / "shell.css"
SHELL_JS = STATIC / "js" / "shell.js"
HARNESS = ROOT / "tests" / "shell_harness.js"

BOTTOM_BAR_ENDPOINTS = ["/", "/products/", "/scraping/", "/catalog/discovery"]
# Clasele noi, ascunse implicit pe desktop: singurele selectoare permise în afara `@media`.
ALLOWED_TOP_LEVEL = {".m-topbar", ".m-bottombar", ".drawer-backdrop", ".drawer-head", ".drawer-quick",
                     ".workflow-step-desc"}


def strip_comments(css):
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def split_blocks(css):
    """Împarte CSS-ul în blocuri de nivel 0: (prelude, corp). Corpul unui @media păstrează acoladele interioare."""
    blocks, depth, start, prelude_start = [], 0, 0, 0
    for index, char in enumerate(css):
        if char == "{":
            if depth == 0:
                prelude = css[prelude_start:index].strip()
                start = index + 1
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                blocks.append((prelude, css[start:index]))
                prelude_start = index + 1
    assert depth == 0, "acolade nepotrivite"
    return blocks


class ShellPages(unittest.TestCase):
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
            db.session.remove()
            db.drop_all()
            db.engine.dispose()
        cls.temp_dir.cleanup()

    def setUp(self):
        with self.app.app_context():
            db.drop_all()
            db.create_all()
            user = User(username="shell-admin", role="admin", is_active=True)
            user.set_password("synthetic-Pass-1")
            db.session.add(user)
            db.session.commit()
            self.user_id = user.id
        self.client = self.app.test_client()
        with self.client.session_transaction() as session:
            session["user_id"] = self.user_id

    def page(self, path="/"):
        response = self.client.get(path)
        self.assertEqual(response.status_code, 200, path)
        return response.get_data(as_text=True)

    # --- structură -------------------------------------------------------------------------------------------

    def test_viewport_covers_the_safe_areas(self):
        self.assertIn("viewport-fit=cover", self.page())

    def test_shell_assets_are_linked_after_the_other_styles(self):
        html = self.page()
        self.assertIn("css/shell.css", html)
        self.assertIn("js/shell.js", html)
        for earlier in ("css/tokens.css", "css/main.css", "css/sidebar.css", "css/guide.css"):
            self.assertLess(html.index(earlier), html.index("css/shell.css"), earlier)

    def test_the_shell_assets_are_served(self):
        for path in ("/static/css/shell.css", "/static/js/shell.js", "/static/css/tokens.css"):
            self.assertEqual(self.client.get(path).status_code, 200, path)

    def test_drawer_is_the_sidebar_and_is_reachable_from_every_toggle(self):
        html = self.page()
        self.assertRegex(html, r'<aside class="app-sidebar" id="app-drawer" tabindex="-1" aria-label="Meniu">')
        toggles = re.findall(r'data-shell-toggle="drawer"[^>]*', html)
        self.assertEqual(len(toggles), 2, "butonul din bara de sus și „Mai mult” din bara de jos")
        for toggle in toggles:
            self.assertIn('aria-controls="app-drawer"', toggle)
            self.assertIn('aria-expanded="false"', toggle)

    def test_drawer_has_a_close_button_backdrop_and_quick_links(self):
        html = self.page()
        self.assertIn('class="drawer-backdrop" data-shell-close', html)
        self.assertRegex(html, r'<button type="button" class="m-iconbtn" data-shell-close aria-label="Închide meniul">')
        quick = re.search(r'<nav class="drawer-quick".*?</nav>', html, re.S).group(0)
        for label in ("Competitori", "Setări", "Căutare", "Notificări"):
            self.assertIn(label, quick)

    def test_every_menu_step_shows_its_description_without_hover(self):
        html = self.page()
        steps = len(re.findall(r'class="workflow-step-number"', html))
        self.assertGreater(steps, 10)
        self.assertEqual(len(re.findall(r'class="workflow-step-desc"', html)), steps)

    def test_bottom_bar_has_the_four_destinations_and_more(self):
        html = self.page()
        bar = re.search(r'<nav class="m-bottombar".*?</nav>', html, re.S).group(0)
        hrefs = re.findall(r'<a href="([^"]+)"', bar)
        self.assertEqual(hrefs, BOTTOM_BAR_ENDPOINTS)
        labels = re.findall(r"<span>([^<]+)</span>", bar)
        self.assertEqual(labels, ["Acasă", "Produse", "Scanare", "Descoperire", "Mai mult"])

    def test_bottom_bar_marks_only_the_current_destination(self):
        for path, expected in (("/", "Acasă"), ("/products/", "Produse"), ("/scraping/", "Scanare")):
            with self.subTest(path=path):
                bar = re.search(r'<nav class="m-bottombar".*?</nav>', self.page(path), re.S).group(0)
                active = re.findall(r'class="is-active"[^>]*>\s*<i[^>]*></i><span>([^<]+)</span>', bar)
                self.assertEqual(active, [expected])
                self.assertEqual(bar.count('aria-current="page"'), 1)

    def test_top_bar_shows_the_page_name(self):
        for path, name in (("/", "Dashboard"), ("/products/", "Produse"), ("/scraping/", "Scraping Web")):
            with self.subTest(path=path):
                self.assertIn(f'<span class="m-title">{name}</span>', self.page(path))

    def test_page_title_is_escaped_in_the_top_bar(self):
        with self.app.app_context():
            db.session.add(Competitor(internal_code="XSS001", source_url="https://x.example/",
                                      source_host="x.example", display_name="<img src=x onerror=alert(1)>",
                                      source_type="competitor"))
            db.session.commit()
        html = self.page("/competitors/XSS001")
        self.assertNotIn("<img src=x onerror", html)
        self.assertIn("&lt;img", html)

    def test_user_menu_with_logout_is_in_the_top_bar(self):
        html = self.page()
        header = re.search(r'<header class="m-topbar".*?</header>', html, re.S).group(0)
        self.assertIn("shell-admin", header)
        self.assertIn('action="/auth/logout"', header)
        self.assertIn('name="csrf_token"', header)
        self.assertIn("Utilizatori", header)

    def test_operator_does_not_see_admin_links_in_the_top_bar(self):
        with self.app.app_context():
            operator = User(username="shell-op", role="operator", is_active=True)
            operator.set_password("synthetic-Pass-2")
            db.session.add(operator)
            db.session.commit()
            operator_id = operator.id
        with self.client.session_transaction() as session:
            session["user_id"] = operator_id
        header = re.search(r'<header class="m-topbar".*?</header>', self.page(), re.S).group(0)
        self.assertNotIn("Utilizatori", header)
        self.assertNotIn("Agenți AI", header)

    def test_search_is_hidden_until_opened_except_on_the_search_page(self):
        home = self.page("/")
        self.assertRegex(home, r'<header class="topbar" id="app-search">')
        self.assertRegex(home, r'data-shell-toggle="search" aria-controls="app-search" aria-expanded="false"')
        search = self.page("/search/")
        self.assertRegex(search, r'<header class="topbar is-open" id="app-search">')
        self.assertRegex(search, r'data-shell-toggle="search" aria-controls="app-search" aria-expanded="true"')

    def test_login_page_has_no_shell(self):
        self.client.get("/auth/logout")
        with self.client.session_transaction() as session:
            session.clear()
        response = self.client.get("/auth/login")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertNotIn("m-topbar", html)
        self.assertNotIn("m-bottombar", html)
        self.assertIn("viewport", html)

    def test_unread_notifications_badge_appears_on_more(self):
        from app.models.notification import Notification
        with self.app.app_context():
            columns = {c.name for c in Notification.__table__.columns}
            fields = {"message": "Test"}
            for name in ("title", "tip", "type", "level"):
                if name in columns and name not in fields:
                    fields[name] = "info"
            db.session.add(Notification(**{k: v for k, v in fields.items() if k in columns}))
            db.session.commit()
        html = self.page()
        bar = re.search(r'<nav class="m-bottombar".*?</nav>', html, re.S).group(0)
        self.assertIn('class="m-badge"', bar)


class ShellStyles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.css = strip_comments(SHELL_CSS.read_text(encoding="utf-8"))
        cls.blocks = split_blocks(cls.css)

    def test_desktop_is_untouched_only_new_classes_outside_media(self):
        outside = []
        for prelude, _body in self.blocks:
            if prelude.startswith("@"):
                continue
            outside.extend(part.strip() for part in prelude.split(","))
        self.assertTrue(outside)
        self.assertEqual(set(outside) - ALLOWED_TOP_LEVEL, set(), "regulă de desktop în shell.css")

    def test_every_at_rule_is_below_the_desktop_breakpoint(self):
        at_rules = [prelude for prelude, _ in self.blocks if prelude.startswith("@")]
        self.assertTrue(at_rules)
        for prelude in at_rules:
            self.assertEqual(prelude, "@media (max-width: 991.98px)", prelude)

    def test_nothing_in_the_shell_sets_text_below_12px(self):
        for match in re.finditer(r"font-size:\s*([^;]+);", self.css):
            value = match.group(1).strip()
            if value.startswith("var("):
                self.assertRegex(value, r"var\(--fs-(min|sm|base|input|lg|xl|2xl)\)", value)
            elif value.endswith("rem"):
                self.assertGreaterEqual(float(value[:-3]), 0.75, value)
            elif value.endswith("px"):
                self.assertGreaterEqual(float(value[:-2]), 12, value)

    def test_touch_targets_use_the_token(self):
        rules = {}
        for prelude, body in self.blocks:
            if prelude.startswith("@media") and "991.98" in prelude:
                for selector, inner in split_blocks(body):
                    rules[selector] = inner
        for selector in (".m-iconbtn",):
            self.assertIn("width: var(--touch-min)", rules[selector], selector)
            self.assertIn("height: var(--touch-min)", rules[selector], selector)
        self.assertIn("min-height: var(--touch-min)", rules[".app-sidebar .workflow-step-card"])
        self.assertIn("min-height: var(--bottombar-h)", rules[".m-bottombar > a,\n  .m-bottombar > button"])

    def test_bottom_bar_is_at_least_a_touch_target(self):
        tokens = (STATIC / "css" / "tokens.css").read_text(encoding="utf-8")
        self.assertGreaterEqual(int(re.search(r"--bottombar-h:\s*(\d+)px", tokens).group(1)), 44)
        self.assertGreaterEqual(int(re.search(r"--topbar-h:\s*(\d+)px", tokens).group(1)), 44)

    def test_the_drawer_is_hidden_from_assistive_tech_when_closed(self):
        self.assertRegex(self.css, r"\.app-sidebar\s*\{[^}]*visibility:\s*hidden")
        self.assertRegex(self.css, r"body\.drawer-open \.app-sidebar\s*\{[^}]*visibility:\s*visible")

    def test_the_drawer_is_not_trapped_under_the_page_layers(self):
        """`.app-shell` are `z-index: 1` pe desktop; pe telefon trebuie să nu creeze strat, altfel sertarul
        (z-index 1045, în interior) ar rămâne sub fundal (1044) și sub barele de sus și de jos (1030)."""
        rules = {}
        for prelude, body in self.blocks:
            if prelude.startswith("@media"):
                rules.update(dict(split_blocks(body)))
        self.assertRegex(rules[".app-shell"], r"z-index:\s*auto")
        main = strip_comments((STATIC / "css" / "main.css").read_text(encoding="utf-8"))
        self.assertRegex(main, r"\.app-shell\s*\{[^}]*z-index:\s*1;")

    def test_safe_areas_are_applied_to_the_fixed_bars(self):
        for token in ("--safe-bottom", "--safe-top", "--safe-left", "--safe-right"):
            self.assertIn(token, self.css)

    def test_old_stacking_rules_are_gone_from_main_css(self):
        main = strip_comments((STATIC / "css" / "main.css").read_text(encoding="utf-8"))
        for prelude, body in split_blocks(main):
            if prelude.startswith("@media") and ("1100px" in prelude or "991" in prelude):
                self.assertNotIn(".app-sidebar", body, prelude)
                self.assertNotIn(".app-shell", body, prelude)


@unittest.skipUnless(shutil.which("node"), "node nu este instalat")
class ShellScript(unittest.TestCase):
    def test_script_is_valid_javascript(self):
        result = subprocess.run(["node", "--check", str(SHELL_JS)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_behaviour_on_a_minimal_dom(self):
        result = subprocess.run(["node", str(HARNESS), str(SHELL_JS)], capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(result.returncode, 0, result.stderr)
        outcome = json.loads(result.stdout)
        self.assertEqual(outcome["aria_expanded_after_open"], ["true", "true"])
        failed = [name for name, value in outcome.items() if value is False]
        self.assertEqual(failed, [], outcome)
        # Butonul fără marcaj nu închide sertarul: semnalul (True) înseamnă „a rămas deschis”.
        self.assertTrue(outcome["close_button_does_not_close_without_marker"])
        self.assertGreaterEqual(len(outcome), 17)


if __name__ == "__main__":
    unittest.main()
