"""Bootstrap, Font Awesome și Chart.js se servesc de pe serverul propriu (fără CDN).

Fără rețea. Verifică: fișierele există și nu s-au modificat (SHA-256), CSS-ul de pictograme nu trimite la fișiere
lipsă, șabloanele nu mai conțin adrese de CDN, iar paginile randate trimit la fișiere care răspund 200.
"""
import hashlib
import os
import re
import tempfile
import unittest
from pathlib import Path

from app import create_app
from app.extensions import db
from tests.test_security_data import TestConfig

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"
VENDOR = STATIC / "vendor"
TEMPLATES = ROOT / "app" / "templates"

SHA256 = {
    "bootstrap-5.3.3/bootstrap.bundle.min.js": "073254afbfc06331b8b548b7fc0532b4ffe2cfdd588368dcc338e7abd50810e1",
    "bootstrap-5.3.3/bootstrap.min.css": "26db49828d6701fcfce37a96da6ec3f0ed481abae49c8c9969a575b064413cad",
    "chartjs-4.4.3/chart.umd.min.js": "9a83d5774d14628b76d98e109fa56432a4db50c207b587b5e3fbb70b5162f7bf",
    "fontawesome-6.5.0/css/all.min.css": "42d58946465db3ccd92104ecc6bd9ee10a8733e88f70962d3f3c4e2cf4e6b7c9",
    "fontawesome-6.5.0/webfonts/fa-brands-400.woff2": "b66b3da5ff7b2db79b6cb5a22c3e762e2bf16958a11987e69eeb1980bbbcdfb0",
    "fontawesome-6.5.0/webfonts/fa-regular-400.woff2": "3a74c08d486310c03731b458616f0172375fe3780e96165f8a1adc02d1355eaa",
    "fontawesome-6.5.0/webfonts/fa-solid-900.woff2": "f4c5a5b297e623bc159679563a4d1eb16e409ca3b57698fbc00fd2c907dadae0",
    "fontawesome-6.5.0/webfonts/fa-v4compatibility.woff2": "33e73fb0656f23945b0d160507dba4dbcd315c3c18eedd0c1fd128ba88272b41",
}
CDN = re.compile(r"https?://[^\"'\s)]*(cdn\.|jsdelivr|cdnjs|unpkg|googleapis|gstatic|bootstrapcdn)", re.I)


class VendorFilesTests(unittest.TestCase):
    def test_files_are_present_and_unmodified(self):
        for rel, expected in SHA256.items():
            path = VENDOR / rel
            self.assertTrue(path.is_file(), rel)
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), expected, rel)

    def test_no_unlisted_files_in_vendor(self):
        found = {p.relative_to(VENDOR).as_posix() for p in VENDOR.rglob("*") if p.is_file()}
        self.assertEqual(found - {"README.md"}, set(SHA256))

    def test_icon_css_points_only_to_existing_fonts(self):
        css = (VENDOR / "fontawesome-6.5.0/css/all.min.css").read_text(encoding="utf-8")
        urls = re.findall(r"url\(([^)]+)\)", css)
        self.assertTrue(urls)
        for url in urls:
            target = (VENDOR / "fontawesome-6.5.0/css" / url.strip("\"'")).resolve()
            self.assertTrue(target.is_file(), url)

    def test_no_source_map_references(self):
        for rel in SHA256:
            if rel.endswith((".js", ".css")):
                self.assertNotIn("sourceMappingURL", (VENDOR / rel).read_text(encoding="utf-8"), rel)

    def test_no_cdn_addresses_in_templates_or_own_assets(self):
        offenders = []
        for base in (TEMPLATES, STATIC / "css", STATIC / "js", STATIC / "pwa"):
            for path in base.rglob("*"):
                if path.is_file() and path.suffix in {".html", ".css", ".js"}:
                    for match in CDN.finditer(path.read_text(encoding="utf-8", errors="ignore")):
                        offenders.append(f"{path.relative_to(ROOT)}: {match.group(0)}")
        self.assertEqual(offenders, [])


class VendorServedTests(unittest.TestCase):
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
        with cls.app.app_context():
            db.drop_all()
            db.create_all()

    @classmethod
    def tearDownClass(cls):
        with cls.app.app_context():
            db.session.remove()
            db.drop_all()
            db.engine.dispose()
        cls.temp_dir.cleanup()

    def test_login_page_uses_local_bootstrap(self):
        client = self.app.test_client()
        html = client.get("/auth/login").get_data(as_text=True)
        self.assertIn("/static/vendor/bootstrap-5.3.3/bootstrap.min.css", html)
        self.assertFalse(CDN.search(html))
        self.assertEqual(client.get("/static/vendor/bootstrap-5.3.3/bootstrap.min.css").status_code, 200)

    def test_every_vendor_file_is_served(self):
        client = self.app.test_client()
        for rel in SHA256:
            response = client.get(f"/static/vendor/{rel}")
            self.assertEqual(response.status_code, 200, rel)
            response.close()

    def test_base_layout_uses_local_assets(self):
        base = (TEMPLATES / "base.html").read_text(encoding="utf-8")
        for name in ("bootstrap-5.3.3/bootstrap.min.css", "fontawesome-6.5.0/css/all.min.css",
                     "bootstrap-5.3.3/bootstrap.bundle.min.js"):
            self.assertIn(f"vendor/{name}", base)
        for template in ("products/list.html", "products/detail.html"):
            self.assertIn("vendor/chartjs-4.4.3/chart.umd.min.js",
                          (TEMPLATES / template).read_text(encoding="utf-8"), template)


if __name__ == "__main__":
    unittest.main()
