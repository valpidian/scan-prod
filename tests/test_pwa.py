"""M6 — aplicația instalabilă (docs/project/Specificatie_design_mobil_tableta.md §9).

Fără rețea și fără browser: manifest, pictograme, service worker (pe simulatoare, cu node), pagina „fără conexiune”,
accesul public strict la cele trei adrese și reconectarea fluxului la revenirea în prim-plan.
Instalarea efectivă pe un dispozitiv se verifică de proprietar (NOT_RUN aici).
"""
import json
import os
import re
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

from bs4 import BeautifulSoup

from app import create_app
from app.extensions import db
from app.models.user import User
from tests.test_security_data import TestConfig

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"
TEMPLATES = ROOT / "app" / "templates"
SW = STATIC / "pwa" / "sw.js"
PWA_JS = STATIC / "js" / "pwa.js"
HARNESS = ROOT / "tests" / "sw_harness.js"
NODE = shutil.which("node") or "/home/valpidian/.local/share/capina-dev/node/bin/node"

ICONS = {"icon-192.png": 192, "icon-512.png": 512, "icon-maskable-512.png": 512, "apple-touch-icon.png": 180}


def png_size(path):
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", path
    width, height = struct.unpack(">II", data[16:24])
    return width, height


class PwaPages(unittest.TestCase):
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
        with self.app.app_context():
            db.drop_all()
            db.create_all()
            user = User(username="pwa-admin", role="admin", is_active=True)
            user.set_password("synthetic-Pass-1")
            db.session.add(user)
            db.session.commit()
            self.user_id = user.id
        self.anonymous = self.app.test_client()
        self.client = self.app.test_client()
        with self.client.session_transaction() as session:
            session["user_id"] = self.user_id

    # --- manifest și pictograme ---------------------------------------------------------------------------------

    def test_manifest_is_public_json_with_the_decided_identity(self):
        response = self.anonymous.get("/manifest.webmanifest")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.headers["Content-Type"].startswith("application/manifest+json"))
        data = json.loads(response.get_data(as_text=True))
        self.assertEqual((data["name"], data["short_name"]), ("Scan Prod", "Scan Prod"))
        self.assertEqual((data["display"], data["start_url"], data["scope"]), ("standalone", "/", "/"))
        self.assertEqual((data["theme_color"], data["background_color"]), ("#0f172a", "#0f172a"))
        self.assertEqual(data["lang"], "ro")

    def test_manifest_theme_matches_the_page_meta(self):
        page = self.client.get("/").get_data(as_text=True)
        meta = re.search(r'<meta name="theme-color" content="([^"]+)"', page).group(1)
        data = self.anonymous.get("/manifest.webmanifest").get_json(force=True)
        self.assertEqual(meta, data["theme_color"])

    def test_manifest_icons_exist_with_the_declared_sizes(self):
        data = self.anonymous.get("/manifest.webmanifest").get_json(force=True)
        purposes = {(i["sizes"], i["purpose"]) for i in data["icons"]}
        self.assertEqual(purposes, {("192x192", "any"), ("512x512", "any"), ("512x512", "maskable")})
        for icon in data["icons"]:
            self.assertEqual(self.anonymous.get(icon["src"]).status_code, 200, icon["src"])
            width, height = png_size(STATIC / "pwa" / Path(icon["src"]).name)
            self.assertEqual(f"{width}x{height}", icon["sizes"])
            self.assertEqual(icon["type"], "image/png")

    def test_all_icon_files_are_valid_pngs_of_the_right_size(self):
        for name, size in ICONS.items():
            self.assertEqual(png_size(STATIC / "pwa" / name), (size, size), name)

    def test_pages_declare_the_install_metadata(self):
        soup = BeautifulSoup(self.client.get("/").get_data(as_text=True), "html.parser")
        self.assertEqual(soup.find("link", rel="manifest")["href"], "/manifest.webmanifest")
        self.assertIn("apple-touch-icon", soup.find("link", rel="apple-touch-icon")["href"])
        self.assertEqual(soup.find("meta", attrs={"name": "apple-mobile-web-app-title"})["content"], "Scan Prod")
        self.assertEqual(soup.find("meta", attrs={"name": "mobile-web-app-capable"})["content"], "yes")
        self.assertTrue([s for s in soup.find_all("script") if (s.get("src") or "").endswith("js/pwa.js")])

    # --- service worker -------------------------------------------------------------------------------------------

    def test_service_worker_is_public_root_scoped_and_never_cached(self):
        response = self.anonymous.get("/sw.js")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.headers["Content-Type"].startswith("text/javascript"))
        self.assertEqual(response.headers["Service-Worker-Allowed"], "/")
        self.assertEqual(response.headers["Cache-Control"], "no-cache")
        self.assertEqual(response.get_data(as_text=True), SW.read_text(encoding="utf-8"))

    def test_service_worker_source_follows_the_documented_rules(self):
        source = SW.read_text(encoding="utf-8")
        self.assertIn('request.method !== "GET"', source)
        self.assertIn('request.mode === "navigate"', source)
        self.assertNotIn("cache.put(request, copy)", source.split('request.mode === "navigate"')[1].split("isStaticAsset(url)")[0])

    def test_service_worker_behaviour_on_simulators(self):
        if not os.path.exists(NODE):
            self.skipTest("node nu este disponibil")
        result = subprocess.run([NODE, str(HARNESS), str(SW)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        outcomes = json.loads(result.stdout)
        self.assertGreaterEqual(len(outcomes), 20)
        self.assertEqual([name for name, ok in outcomes.items() if not ok], [])

    def test_registration_script_runs_only_in_secure_contexts(self):
        if not os.path.exists(NODE):
            self.skipTest("node nu este disponibil")
        script = r"""
const vm = require('vm'); const fs = require('fs');
const src = fs.readFileSync(process.argv[1], 'utf8');
function run(protocol, hostname, hasSw) {
  let registered = null; let onLoad = null;
  const sandbox = {
    location: { protocol, hostname },
    navigator: hasSw ? { serviceWorker: { register: (url, opts) => { registered = [url, opts.scope]; return Promise.resolve(); } } } : {},
    window: { addEventListener: (t, fn) => { if (t === 'load') onLoad = fn; } },
  };
  vm.runInNewContext(src, sandbox);
  if (onLoad) onLoad();
  return registered;
}
const out = {
  https: run('https:', 'scan.exemplu.test', true),
  localhost: run('http:', 'localhost', true),
  http_public: run('http:', 'scan.exemplu.test', true),
  no_support: run('https:', 'scan.exemplu.test', false),
};
console.log(JSON.stringify(out));
"""
        result = subprocess.run([NODE, "-e", script, str(PWA_JS)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        out = json.loads(result.stdout)
        self.assertEqual(out["https"], ["/sw.js", "/"])
        self.assertEqual(out["localhost"], ["/sw.js", "/"])
        self.assertIsNone(out["http_public"])
        self.assertIsNone(out["no_support"])

    # --- pagina „fără conexiune” ----------------------------------------------------------------------------------

    def test_offline_page_is_self_contained(self):
        response = self.anonymous.get("/offline")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        soup = BeautifulSoup(html, "html.parser")
        self.assertIn("Fără conexiune", soup.title.get_text())
        self.assertIsNone(soup.find("script"))
        self.assertEqual([l["href"] for l in soup.find_all("link", rel="stylesheet")], ["/static/css/offline.css"])
        self.assertNotIn("http", " ".join(l["href"] for l in soup.find_all("link")))
        self.assertIn("viewport-fit=cover", html)
        self.assertEqual(response.headers["Cache-Control"], "no-cache")

    def test_offline_assets_are_in_the_precache_list(self):
        source = SW.read_text(encoding="utf-8")
        for asset in ("/offline", "/static/css/offline.css", "/static/pwa/icon-192.png"):
            self.assertIn(f'"{asset}"', source)
            if asset.startswith("/static/"):
                self.assertTrue((ROOT / "app" / asset.lstrip("/")).exists(), asset)

    # --- acces ----------------------------------------------------------------------------------------------------

    def test_only_the_three_exact_paths_are_public(self):
        for path in ("/manifest.webmanifest", "/sw.js", "/offline", "/favicon.ico"):
            self.assertEqual(self.anonymous.get(path).status_code, 200, path)
        for path in ("/offline/x", "/offline2", "/sw.js.map", "/manifest.webmanifest/x", "/products/", "/"):
            response = self.anonymous.get(path)
            self.assertEqual(response.status_code, 302, path)  # 404 ar însemna că adresa e publică
            self.assertIn("/auth/login", response.headers["Location"], path)

    def test_the_public_paths_are_the_only_addition_to_the_open_list(self):
        from app.utils.auth import OPEN_EXACT_PATHS, OPEN_PREFIXES
        self.assertEqual(OPEN_EXACT_PATHS, ("/manifest.webmanifest", "/sw.js", "/offline", "/favicon.ico"))
        self.assertEqual(OPEN_PREFIXES, ("/auth/", "/static/", "/favicon.ico", "/mcp", "/healthz"))

    def test_login_page_keeps_working_and_has_no_shell(self):
        response = self.anonymous.get("/auth/login")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("m-topbar", response.get_data(as_text=True))


class ReconnectOnReturn(unittest.TestCase):
    def test_scraping_page_reopens_the_stream_when_the_app_comes_back(self):
        html = (TEMPLATES / "scraping" / "config.html").read_text(encoding="utf-8")
        block = html.split("document.addEventListener('visibilitychange'")[1].split("// ── APPEND LOG LINE")[0]
        self.assertIn("visibilityState !== 'visible'", block)
        self.assertIn("ctrl-running", block)
        self.assertIn("running.classList.contains('d-none')", block)
        self.assertIn("readyState === 2", block)
        self.assertIn("!_pollInterval", block)
        self.assertIn("openStream()", block)

    def test_the_handler_uses_names_that_exist_in_the_page(self):
        html = (TEMPLATES / "scraping" / "config.html").read_text(encoding="utf-8")
        for name in ("let _eventSource", "let _pollInterval", "function openStream()", 'id="ctrl-running"'):
            self.assertIn(name, html)


if __name__ == "__main__":
    unittest.main()
