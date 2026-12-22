"""Publicarea pe un server web: domeniu, proxy (X-Forwarded-*), verificări, /healthz, adresa MCP.

Bază in-memory, cereri prin clientul de test (fără rețea).
"""
import os
import tempfile
import unittest

from flask import g

from app import create_app
from app.extensions import db
from app.models.user import User
from app.services import deploy_check_service as deploy
from app.services import settings_service
from app.services.mcp import access
from tests.test_security_data import TestConfig

FORWARDED = {"X-Forwarded-For": "203.0.113.7", "X-Forwarded-Proto": "https", "X-Forwarded-Host": "scan.exemplu.ro"}


class ProxyConfig(TestConfig):
    TRUSTED_PROXY_HOPS = 1
    PUBLIC_URL = "https://scan.exemplu.ro"


class PublicUrlTests(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(settings_service.normalize_public_url(" https://scan.ro/ "), "https://scan.ro")
        self.assertEqual(settings_service.normalize_public_url("https://ex.ro/scan"), "https://ex.ro/scan")
        self.assertEqual(settings_service.normalize_public_url(""), "")
        for bad in ("scan.ro", "ftp://scan.ro", "https://scan.ro/?a=1", "https://u:p@scan.ro", "https://"):
            with self.assertRaises(settings_service.SettingsError, msg=bad):
                settings_service.normalize_public_url(bad)

    def test_local_hosts(self):
        self.assertTrue(deploy._is_local_host("192.168.1.133"))
        self.assertTrue(deploy._is_local_host("localhost"))
        self.assertFalse(deploy._is_local_host("scan.exemplu.ro"))
        self.assertFalse(deploy._is_local_host("8.8.8.8"))


class _Base(unittest.TestCase):
    config = TestConfig

    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.TemporaryDirectory()
        root = cls.temp_dir.name
        for key, sub in (("UPLOAD_FOLDER", "uploads"), ("EXPORT_FOLDER", "exports"), ("LOG_FOLDER", "logs")):
            setattr(cls.config, key, os.path.join(root, sub))
        for key, name in (("APP_LOG_FILE", "app.log"), ("ACCESS_LOG_FILE", "access.log"),
                          ("ERROR_LOG_FILE", "error.log"), ("AUDIT_LOG_FILE", "audit.log")):
            setattr(cls.config, key, os.path.join(root, "logs", name))
        cls.app = create_app(cls.config)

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
        self.admin = User(username="admin", role="admin")
        self.admin.set_password("parola-admin")
        self.operator = User(username="operator", role="operator")
        self.operator.set_password("parola-operator")
        db.session.add_all([self.admin, self.operator])
        db.session.commit()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        self.ctx.pop()

    def _open(self, method, path, **kwargs):
        g.pop("current_user", None)
        try:
            return self.client.open(path, method=method, **kwargs)
        finally:
            g.pop("current_user", None)

    def _login(self, user):
        with self.client.session_transaction() as sess:
            sess["user_id"] = user.id


class DirectAccessTests(_Base):
    def test_healthz_is_open(self):
        response = self._open("GET", "/healthz")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"status": "ok"})

    def test_forwarded_headers_ignored_without_proxy(self):
        # Fără TRUSTED_PROXY_HOPS, un client nu își poate falsifica IP-ul prin antet.
        settings_service.set_many({"mcp.enabled": True, "mcp.allowed_ips": "203.0.113.0/24"})
        _, token = access.create_agent("Agent", "citire")
        response = self._open("POST", "/mcp", headers={"Authorization": f"Bearer {token}", **FORWARDED},
                              json={"jsonrpc": "2.0", "id": 1, "method": "ping"})
        self.assertEqual(response.status_code, 403)

    def test_web_page_and_setting(self):
        self._login(self.operator)
        self.assertEqual(self._open("GET", "/settings/web").status_code, 403)
        self.assertEqual(self._open("POST", "/settings/web/salveaza", data={"web.public_url": "https://x.ro"}).status_code, 403)
        self._login(self.admin)
        page = self._open("GET", "/settings/web").get_data(as_text=True)
        self.assertIn("Adresa publică nu e setată", page)
        self._login(self.admin)
        self._open("POST", "/settings/web/salveaza", data={"web.public_url": "https://scan.domeniu.ro/"})
        self.assertEqual(settings_service.get("web.public_url"), "https://scan.domeniu.ro")
        self._login(self.admin)
        bad = self._open("POST", "/settings/web/salveaza", data={"web.public_url": "scan.domeniu.ro"},
                         follow_redirects=True).get_data(as_text=True)
        self.assertIn("de forma https://", bad)
        self._login(self.admin)
        agents = self._open("GET", "/settings/agenti").get_data(as_text=True)
        self.assertIn("https://scan.domeniu.ro/mcp", agents)
        self._login(self.admin)
        self.assertIn("https://scan.domeniu.ro", self._open("GET", "/settings/sistem").get_data(as_text=True))
        # Domeniul nu se poate schimba prin MCP.
        with self.assertRaises(settings_service.SettingsError):
            settings_service.set_many({"web.public_url": "https://alt.ro"}, via_mcp=True)
        self._login(self.admin)
        params = self._open("GET", "/settings/parametri").get_data(as_text=True)
        self.assertNotIn("web.public_url", params)

    def test_undeclared_proxy_is_reported(self):
        self._login(self.admin)
        page = self._open("GET", "/settings/web", headers={"X-Forwarded-For": "203.0.113.7"}).get_data(as_text=True)
        self.assertIn("Proxy nedeclarat", page)


class BehindProxyTests(_Base):
    config = ProxyConfig

    def test_real_client_ip_and_https(self):
        settings_service.set_many({"mcp.enabled": True, "mcp.allowed_ips": "203.0.113.0/24"})
        agent, token = access.create_agent("Agent", "citire")
        response = self._open("POST", "/mcp", headers={"Authorization": f"Bearer {token}", **FORWARDED},
                              json={"jsonrpc": "2.0", "id": 1, "method": "ping"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(agent.last_ip, "203.0.113.7")
        other = self._open("POST", "/mcp", headers={"Authorization": f"Bearer {token}", **FORWARDED,
                                                     "X-Forwarded-For": "198.51.100.9"},
                           json={"jsonrpc": "2.0", "id": 1, "method": "ping"})
        self.assertEqual(other.status_code, 403)

    def test_public_url_from_env_and_checks(self):
        self._login(self.admin)
        page = self._open("GET", "/settings/web", headers=FORWARDED).get_data(as_text=True)
        self.assertIn("https://scan.exemplu.ro/mcp", page)
        self.assertIn("Proxy declarat", page)
        self.assertIn("Cookie de sesiune fără Secure", page)
        self.assertNotIn("Proxy nedeclarat", page)
        # Redirecționările se construiesc pe domeniul public, cu https.
        self._login(self.admin)
        redirect = self._open("POST", "/settings/web/salveaza", data={"web.public_url": ""}, headers=FORWARDED)
        self.assertTrue(redirect.headers["Location"].endswith("/settings/web"))
        with self.app.test_request_context("/", headers=FORWARDED, environ_base={"REMOTE_ADDR": "127.0.0.1"}):
            self.assertEqual(settings_service.public_base_url(), "https://scan.exemplu.ro")


if __name__ == "__main__":
    unittest.main()
