"""Setări și serverul MCP: protocol, acces (token, IP, origine, drepturi), unelte, cereri interne.

Date sintetice, bază in-memory, fără rețea.
"""
import os
import tempfile
import unittest

from flask import g

from app import create_app
from app.extensions import db
from app.models.app_setting import McpAgent, McpCall
from app.models.competitor import Competitor
from app.models.competitor_product import CompetitorProduct
from app.models.scraping_config import ScrapingConfig
from app.models.scraping_url import ScrapingUrl
from app.models.user import User
from app.services import settings_service
from app.services.mcp import access, tools
from tests.test_security_data import TestConfig


def _configure_paths(config, root):
    for key, sub in (("UPLOAD_FOLDER", "uploads"), ("EXPORT_FOLDER", "exports"), ("LOG_FOLDER", "logs")):
        setattr(config, key, os.path.join(root, sub))
    for key, name in (("APP_LOG_FILE", "app.log"), ("ACCESS_LOG_FILE", "access.log"),
                      ("ERROR_LOG_FILE", "error.log"), ("AUDIT_LOG_FILE", "audit.log")):
        setattr(config, key, os.path.join(root, "logs", name))


class SettingsServiceTests(unittest.TestCase):
    def test_validation(self):
        self.assertEqual(settings_service.validate("discovery.usage_min", "3"), "3")
        self.assertEqual(settings_service.validate("candidates.match_review", "0,7"), "0.7")
        self.assertEqual(settings_service.validate("mcp.enabled", True), "1")
        with self.assertRaises(settings_service.SettingsError):
            settings_service.validate("discovery.usage_min", "0")
        with self.assertRaises(settings_service.SettingsError):
            settings_service.validate("discovery.usage_min", "doi")
        with self.assertRaises(settings_service.SettingsError):
            settings_service.validate("mcp.allowed_ips", "nu-e-ip")
        with self.assertRaises(settings_service.SettingsError):
            settings_service.validate("mcp.allowed_ips", "300.1.1.1")
        with self.assertRaises(settings_service.SettingsError):
            settings_service.validate("nu.exista", "1")

    def test_networks_and_scopes(self):
        nets = settings_service.parse_networks("192.168.1.0/24, 10.0.0.5")
        self.assertEqual(len(nets), 2)
        self.assertTrue(access.scope_allows("complet", "operare"))
        self.assertTrue(access.scope_allows("operare", "citire"))
        self.assertFalse(access.scope_allows("citire", "operare"))
        self.assertFalse(access.scope_allows("necunoscut", "citire"))
        self.assertEqual(access.bearer_token("Bearer abc"), "abc")
        self.assertIsNone(access.bearer_token("Basic abc"))

    def test_tool_schemas_are_valid(self):
        for tool in tools.TOOLS.values():
            schema = tool.schema()
            self.assertEqual(schema["inputSchema"]["type"], "object")
            for key in tool.required:
                self.assertIn(key, tool.properties, tool.name)
            self.assertIn(tool.scope, access.SCOPE_RANK)
        self.assertIn("app_request", tools.TOOLS)
        self.assertEqual(tools.TOOLS["delete_products"].scope, "complet")


class McpTestBase(unittest.TestCase):
    config = TestConfig

    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.TemporaryDirectory()
        _configure_paths(cls.config, cls.temp_dir.name)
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
        self.own = Competitor(internal_code="OWN1", source_url="https://propriu.test", source_host="propriu.test",
                              display_name="Propriu", source_type="own")
        db.session.add_all([self.admin, self.operator, self.own])
        db.session.commit()
        db.session.add_all([
            CompetitorProduct(cod_competitor="OWN1", sku="A1", title="Pompa IBO 4SD 1.1", pret=1000, brand="IBO",
                              categorie="Pompe > Submersibile"),
            CompetitorProduct(cod_competitor="OWN1", sku="A2", title="Hidrofor Speroni 24L", pret=None, brand="",
                              categorie="Hidrofoare"),
        ])
        db.session.commit()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        self.ctx.pop()

    # Cererile din teste rulează în contextul deschis în setUp: `g` e comun, se golește înainte.
    def _open(self, method, path, **kwargs):
        g.pop("current_user", None)
        try:
            return self.client.open(path, method=method, **kwargs)
        finally:
            g.pop("current_user", None)

    def _login(self, user):
        with self.client.session_transaction() as sess:
            sess["user_id"] = user.id

    def _enable(self, scope="complet", name="Agent test", **extra):
        values = {"mcp.enabled": True}
        values.update(extra)
        settings_service.set_many(values)
        self.agent, token = access.create_agent(name, scope)
        return token

    def _set_scope(self, scope):
        access.update_agent(self.agent.id, scope=scope)

    def _rpc(self, token, method, params=None, msg_id=1, headers=None):
        message = {"jsonrpc": "2.0", "method": method}
        if msg_id is not None:
            message["id"] = msg_id
        if params is not None:
            message["params"] = params
        all_headers = {"Authorization": f"Bearer {token}"}
        all_headers.update(headers or {})
        return self._open("POST", "/mcp", json=message, headers=all_headers)

    def _call(self, token, name, arguments=None):
        response = self._rpc(token, "tools/call", {"name": name, "arguments": arguments or {}})
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        return response.get_json()["result"]


class McpAccessTests(McpTestBase):
    def test_disabled_by_default(self):
        response = self._rpc("orice", "ping")
        self.assertEqual(response.status_code, 404)

    def test_token_required(self):
        token = self._enable()
        self.assertEqual(self._rpc("gresit", "ping").status_code, 401)
        response = self._open("POST", "/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"})
        self.assertEqual(response.status_code, 401)
        self.assertIn("Bearer", response.headers.get("WWW-Authenticate", ""))
        self.assertEqual(self._rpc(token, "ping").status_code, 200)
        stored = McpAgent.query.one()
        self.assertNotIn(token, stored.token_hash)
        self.assertEqual(len(stored.token_hash), 64)
        self.assertTrue(token.startswith(stored.token_hint.rstrip("…")))
        self.assertIsNotNone(stored.last_used_at)

    def test_stopped_or_deleted_agent_is_refused(self):
        token = self._enable()
        access.update_agent(self.agent.id, active=False)
        self.assertEqual(self._rpc(token, "ping").status_code, 401)
        access.update_agent(self.agent.id, active=True)
        self.assertEqual(self._rpc(token, "ping").status_code, 200)
        access.delete_agent(self.agent.id)
        self.assertEqual(self._rpc(token, "ping").status_code, 401)

    def test_new_token_invalidates_old(self):
        old = self._enable()
        _, new = access.regenerate_token(self.agent.id)
        self.assertEqual(self._rpc(old, "ping").status_code, 401)
        self.assertEqual(self._rpc(new, "ping").status_code, 200)

    def test_agents_are_independent(self):
        first = self._enable(scope="citire", name="Cititor")
        second_agent, second = access.create_agent("Operator AI", "complet")
        names = lambda token: {t["name"] for t in self._rpc(token, "tools/list").get_json()["result"]["tools"]}
        self.assertNotIn("delete_products", names(first))
        self.assertIn("delete_products", names(second))
        access.update_agent(second_agent.id, active=False)
        self.assertEqual(self._rpc(second, "ping").status_code, 401)
        self.assertEqual(self._rpc(first, "ping").status_code, 200)
        with self.assertRaises(access.AgentError):
            access.create_agent("cititor", "citire")  # nume duplicat (fără diferență de majuscule)
        with self.assertRaises(access.AgentError):
            access.create_agent("X", "citire")
        with self.assertRaises(access.AgentError):
            access.create_agent("Agent nou", "root")

    def test_ip_allowlist(self):
        token = self._enable(**{"mcp.allowed_ips": "10.0.0.0/8"})
        self.assertEqual(self._rpc(token, "ping").status_code, 403)
        settings_service.set_many({"mcp.allowed_ips": "127.0.0.1"})
        self.assertEqual(self._rpc(token, "ping").status_code, 200)

    def test_origin_check(self):
        token = self._enable()
        self.assertEqual(self._rpc(token, "ping", headers={"Origin": "http://rau.test"}).status_code, 403)
        settings_service.set_many({"mcp.allowed_origins": "http://bun.test"})
        self.assertEqual(self._rpc(token, "ping", headers={"Origin": "http://bun.test"}).status_code, 200)

    def test_get_not_allowed(self):
        token = self._enable()
        response = self._open("GET", "/mcp", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(response.status_code, 405)

    def test_agent_user_is_service_admin(self):
        self._enable()
        agent = User.query.filter_by(username=access.AGENT_USERNAME).one()
        self.assertEqual(agent.role, "admin")
        self.assertFalse(agent.check_password(""))


class McpProtocolTests(McpTestBase):
    def test_initialize_and_notifications(self):
        token = self._enable()
        result = self._rpc(token, "initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                                                 "clientInfo": {"name": "test", "version": "1"}}).get_json()["result"]
        self.assertEqual(result["protocolVersion"], "2025-03-26")
        self.assertEqual(result["serverInfo"]["name"], "scan-prod")
        self.assertIn("tools", result["capabilities"])
        unknown = self._rpc(token, "initialize", {"protocolVersion": "1999-01-01"}).get_json()["result"]
        self.assertEqual(unknown["protocolVersion"], "2025-06-18")
        response = self._rpc(token, "notifications/initialized", msg_id=None)
        self.assertEqual(response.status_code, 202)

    def test_errors(self):
        token = self._enable()
        self.assertEqual(self._rpc(token, "nu/exista").get_json()["error"]["code"], -32601)
        response = self._rpc(token, "tools/call", {"name": "nu_exista"})
        self.assertEqual(response.get_json()["error"]["code"], -32602)
        bad = self._open("POST", "/mcp", data="{nu e json", content_type="application/json",
                         headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(bad.get_json()["error"]["code"], -32700)
        invalid = self._open("POST", "/mcp", json={"id": 1, "method": "ping"},
                             headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(invalid.get_json()["error"]["code"], -32600)

    def test_batch(self):
        token = self._enable()
        response = self._open("POST", "/mcp", headers={"Authorization": f"Bearer {token}"}, json=[
            {"jsonrpc": "2.0", "id": 1, "method": "ping"},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        ])
        body = response.get_json()
        self.assertEqual([r["id"] for r in body], [1, 2])

    def test_tools_list_follows_scope(self):
        token = self._enable(scope="citire")
        names = {t["name"] for t in self._rpc(token, "tools/list").get_json()["result"]["tools"]}
        self.assertIn("app_overview", names)
        self.assertNotIn("add_source", names)
        self.assertNotIn("delete_products", names)
        self._set_scope("complet")
        names = {t["name"] for t in self._rpc(token, "tools/list").get_json()["result"]["tools"]}
        self.assertTrue({"add_source", "delete_products", "app_request"} <= names)
        tool = next(t for t in self._rpc(token, "tools/list").get_json()["result"]["tools"]
                    if t["name"] == "delete_products")
        self.assertTrue(tool["annotations"]["destructiveHint"])

    def test_call_log_has_no_arguments(self):
        token = self._enable()
        self._call(token, "search_products", {"query": "secret-de-cautat"})
        log = McpCall.query.filter_by(tool="search_products").one()
        self.assertTrue(log.ok)
        self.assertEqual(log.agent_name, "Agent test")
        row = {c.name: getattr(log, c.name) for c in McpCall.__table__.columns}
        self.assertNotIn("secret-de-cautat", repr(row))


class McpToolTests(McpTestBase):
    def test_read_tools(self):
        token = self._enable(scope="citire")
        overview = self._call(token, "app_overview")["structuredContent"]
        self.assertEqual(overview["sources"][0]["code"], "OWN1")
        self.assertEqual(overview["sources"][0]["products"], 2)
        found = self._call(token, "search_products", {"query": "IBO"})["structuredContent"]
        self.assertEqual(found["total"], 1)
        missing = self._call(token, "search_products", {"code": "OWN1", "missing": "price"})["structuredContent"]
        self.assertEqual([p["sku"] for p in missing["products"]], ["A2"])
        no_brand = self._call(token, "search_products", {"missing": "brand"})["structuredContent"]
        self.assertEqual(no_brand["total"], 1)
        product = self._call(token, "get_product", {"product_id": found["products"][0]["id"]})["structuredContent"]
        self.assertEqual(product["brand"], "IBO")
        routes = self._call(token, "list_routes", {"contains": "/catalog"})["structuredContent"]["routes"]
        self.assertTrue(any(r["path"] == "/catalog/brands" for r in routes))
        settings = self._call(token, "get_settings")["structuredContent"]["settings"]
        self.assertTrue(any(row["key"] == "discovery.usage_min" for row in settings))
        quality = self._call(token, "source_quality", {"code": "OWN1"})["structuredContent"]
        self.assertEqual(quality["total"], 2)

    def test_scope_blocks_writes(self):
        token = self._enable(scope="citire")
        result = self._call(token, "add_source", {"url": "https://pompe.test"})
        self.assertTrue(result["isError"])
        self.assertIsNone(Competitor.query.filter_by(source_host="pompe.test").first())
        result = self._call(token, "app_request", {"method": "POST", "path": "/catalog/rebuild"})
        self.assertTrue(result["isError"])

    def test_argument_validation(self):
        token = self._enable()
        self.assertTrue(self._call(token, "get_product", {})["isError"])
        self.assertTrue(self._call(token, "get_product", {"product_id": "abc"})["isError"])
        self.assertTrue(self._call(token, "get_product", {"product_id": 1, "extra": 1})["isError"])
        self.assertTrue(self._call(token, "reset_scraping_urls", {"code": "OWN1", "which": "tot"})["isError"])
        self.assertTrue(self._call(token, "get_source", {"code": "NUEXISTA"})["isError"])

    def test_source_setup_flow(self):
        token = self._enable(scope="operare")
        created = self._call(token, "add_source", {"url": "https://pompe.test/"})["structuredContent"]
        code = created["source"]["internal_code"]
        self.assertTrue(created["created"])
        config = self._call(token, "save_scraping_config", {
            "code": code, "selectors": {"title": "h1.product_title", "pret": "jsonld:price"}, "delay": 2.5,
            "respect_robots": True})["structuredContent"]
        self.assertEqual(config["selectors"]["title"], "h1.product_title")
        self.assertEqual(config["delay"], 2.5)
        again = self._call(token, "save_scraping_config", {"code": code, "selectors": {"brand": ".brand"}})
        stored = ScrapingConfig.query.filter_by(competitor_code=code).one()
        self.assertEqual((stored.sel_title, stored.sel_brand, stored.respect_robots),
                         ("h1.product_title", ".brand", True))
        self.assertFalse(again["isError"])
        bad = self._call(token, "save_scraping_config", {"code": code, "selectors": {"pretul": "x"}})
        self.assertTrue(bad["isError"])
        added = self._call(token, "add_scraping_urls", {"code": code, "urls": [
            "https://pompe.test/p/1", "https://pompe.test/p/1", "ftp://x", "https://pompe.test/p/2"]})
        self.assertEqual(added["structuredContent"]["added"], 2)
        listed = self._call(token, "list_scraping_urls", {"code": code, "status": "pending"})["structuredContent"]
        self.assertEqual(listed["total"], 2)
        status = self._call(token, "scraping_job_status", {"code": code})["structuredContent"]
        self.assertEqual(status["status"], "idle")
        reset = self._call(token, "reset_scraping_urls", {"code": code, "which": "all"})
        self.assertFalse(reset["isError"], reset)
        updated = self._call(token, "update_source", {"code": code, "display_name": "Pompe Test"})
        self.assertEqual(updated["structuredContent"]["display_name"], "Pompe Test")

    def test_update_settings_guards_mcp_keys(self):
        token = self._enable(scope="operare")
        ok = self._call(token, "update_settings", {"values": {"discovery.usage_min": 3}})
        self.assertFalse(ok["isError"])
        self.assertEqual(settings_service.get("discovery.usage_min"), 3)
        blocked = self._call(token, "update_settings", {"values": {"mcp.allowed_ips": ""}})
        self.assertTrue(blocked["isError"])
        self.assertTrue(self._call(token, "update_settings", {"values": {"mcp.enabled": False}})["isError"])
        self.assertTrue(settings_service.get("mcp.enabled"))
        invalid = self._call(token, "update_settings", {"values": {"discovery.usage_min": 0}})
        self.assertTrue(invalid["isError"])

    def test_update_product_records_price(self):
        token = self._enable(scope="operare")
        product = CompetitorProduct.query.filter_by(sku="A2").one()
        result = self._call(token, "update_product", {"product_id": product.id, "price": 750, "brand": "SPERONI"})
        self.assertEqual(result["structuredContent"]["price"], 750)
        history = self._call(token, "get_product", {"product_id": product.id})["structuredContent"]["price_history"]
        self.assertEqual(history[0]["price"], 750)

    def test_catalog_tools(self):
        token = self._enable(scope="operare")
        stats = self._call(token, "catalog_rebuild")["structuredContent"]
        self.assertGreaterEqual(stats["brands_created"], 1)
        brand = self._call(token, "catalog_add_brand", {"name": "Wilo"})["structuredContent"]
        self.assertEqual(brand["name"], "WILO")
        overview = self._call(token, "catalog_overview")["structuredContent"]
        self.assertIn("WILO", [b["name"] for b in overview["brands"]])

    def test_discovery_tools(self):
        token = self._enable(scope="operare")
        self.assertFalse(self._call(token, "sources_audit_overview")["isError"])
        self.assertFalse(self._call(token, "discovery_overview")["isError"])
        self.assertFalse(self._call(token, "consolidate_candidates")["isError"])
        listed = self._call(token, "list_candidates", {"status": "toate"})["structuredContent"]
        self.assertEqual(listed["candidates"], [])
        refused = self._call(token, "record_audit", {"code": "OWN1", "status": "aprobat", "brand_ok": True,
                                                    "product_pages_ok": True})
        self.assertTrue(refused["isError"])  # sursa proprie nu se auditează
        started = self._call(token, "start_discovery")
        self.assertTrue(started["isError"])  # nicio pagină-țintă

    def test_delete_requires_full_scope(self):
        token = self._enable(scope="operare")
        product = CompetitorProduct.query.filter_by(sku="A1").one()
        self.assertTrue(self._call(token, "delete_products", {"product_ids": [product.id]})["isError"])
        self._set_scope("complet")
        result = self._call(token, "delete_products", {"product_ids": [product.id]})
        self.assertEqual(result["structuredContent"]["deleted"], 1)
        self.assertIsNone(db.session.get(CompetitorProduct, product.id))


class McpInternalRequestTests(McpTestBase):
    def test_app_request_runs_as_agent(self):
        token = self._enable()
        page = self._call(token, "app_request", {"path": "/catalog/brands"})["structuredContent"]
        self.assertEqual(page["status"], 200)
        self.assertIn("title", page["page"])
        rebuilt = self._call(token, "app_request", {"method": "POST", "path": "/catalog/rebuild"})["structuredContent"]
        self.assertEqual(rebuilt["status"], 200)
        self.assertTrue(rebuilt["page"]["messages"])
        api = self._call(token, "app_request", {"path": "/scraping/OWN1/status"})["structuredContent"]
        self.assertEqual(api["json"]["status"], "idle")

    def test_blocked_paths(self):
        token = self._enable()
        for args in ({"path": "/mcp"}, {"path": "/auth/logout", "method": "POST"},
                     {"path": "/settings/agenti/adauga", "method": "POST", "form": {"name": "Alt agent"}},
                     {"path": "/settings/cont/parola", "method": "POST", "form": {"new": "x"}},
                     {"path": "https://extern.test/"}, {"path": "//extern.test/"}):
            self.assertTrue(self._call(token, "app_request", args)["isError"], args)
        self.assertFalse(self._call(token, "app_request", {"path": "/settings/"})["isError"])

    def test_scraping_routes_through_tools(self):
        token = self._enable()
        db.session.add(ScrapingUrl(competitor_code="OWN1", url="https://propriu.test/p/1", status="error"))
        db.session.commit()
        result = self._call(token, "reset_scraping_urls", {"code": "OWN1", "which": "errors"})
        self.assertFalse(result["isError"], result)
        self.assertEqual(ScrapingUrl.query.filter_by(status="pending").count(), 1)
        missing = self._call(token, "import_sitemap_urls", {"code": "OWN1", "sitemap_url": " "})
        self.assertTrue(missing["isError"])


class McpComparisonTests(McpTestBase):
    def test_association_flow(self):
        token = self._enable(scope="operare")
        other = Competitor(internal_code="CMP1", source_url="https://pompe.test", source_host="pompe.test",
                           display_name="pompe.test", source_type="competitor")
        db.session.add(other)
        db.session.commit()
        twin = CompetitorProduct(cod_competitor="CMP1", sku="X9", title="Pompa IBO 4SD 1.1 submersibila", pret=950,
                                 brand="IBO")
        db.session.add(twin)
        db.session.commit()
        source = CompetitorProduct.query.filter_by(sku="A1").one()
        candidates = self._call(token, "association_candidates", {"product_id": source.id})["structuredContent"]
        self.assertNotIn("prompt", candidates)
        self.assertIn(twin.id, [c["id"] for c in candidates["candidates"]])
        scored = self._call(token, "run_match_scores", {"product_ids": [source.id], "min_score": 0.1})
        self.assertFalse(scored["isError"], scored)
        confirmed = self._call(token, "confirm_association", {"product_id": source.id, "matched_ids": [twin.id]})
        self.assertFalse(confirmed["isError"], confirmed)
        links = self._call(token, "get_associations", {"product_id": source.id})["structuredContent"]
        self.assertEqual([p["id"] for p in links["associated"]], [twin.id])
        taken = self._call(token, "take_associated_price", {"product_id": source.id, "associated_id": twin.id})
        self.assertEqual(taken["structuredContent"]["pret_preluat"], 950)
        missing = self._call(token, "association_candidates", {"product_id": 99999})
        self.assertTrue(missing["isError"])


class CsrfEnabledConfig(TestConfig):
    WTF_CSRF_ENABLED = True


class McpWithCsrfTests(McpTestBase):
    config = CsrfEnabledConfig

    def test_internal_post_sends_csrf_token(self):
        token = self._enable()
        rebuilt = self._call(token, "app_request", {"method": "POST", "path": "/catalog/rebuild"})["structuredContent"]
        self.assertEqual(rebuilt["status"], 200)
        self.assertNotIn("CSRF", " ".join(rebuilt["page"]["messages"]))


class HttpsConfig(CsrfEnabledConfig):
    # Ca pe serverul web: PUBLIC_URL https, cookie Secure.
    PREFERRED_URL_SCHEME = "https"
    SESSION_COOKIE_SECURE = True


class McpOverHttpsTests(McpTestBase):
    config = HttpsConfig

    def test_internal_post_passes_the_https_referrer_check(self):
        token = self._enable()
        result = self._call(token, "app_request", {"method": "POST", "path": "/catalog/rebuild"})
        self.assertFalse(result["isError"], result)
        self.assertEqual(result["structuredContent"]["status"], 200)


class SettingsPageTests(McpTestBase):
    def test_all_pages_render(self):
        self._login(self.admin)
        for path in ("/settings/", "/settings/cont", "/settings/utilizatori", "/settings/agenti",
                     "/settings/parametri", "/settings/integrari", "/settings/jurnal", "/settings/sistem"):
            response = self._open("GET", path)
            self.assertEqual(response.status_code, 200, path)
        home = self._open("GET", "/").get_data(as_text=True)
        self.assertIn('href="/settings/"', home)  # rotița din bara de sus
        self.assertIn('href="/settings/agenti"', home)

    def test_operator_access(self):
        self._login(self.operator)
        for path in ("/settings/", "/settings/cont", "/settings/parametri", "/settings/integrari", "/settings/sistem"):
            self.assertEqual(self._open("GET", path).status_code, 200, path)
        for path in ("/settings/utilizatori", "/settings/agenti", "/settings/jurnal"):
            self.assertEqual(self._open("GET", path).status_code, 403, path)
        for path, data in (("/settings/parametri/salveaza", {"group": "discovery", "discovery.usage_min": "4"}),
                           ("/settings/agenti/adauga", {"name": "Agent", "scope": "complet"}),
                           ("/settings/agenti/server", {"mcp.enabled": "1"}),
                           ("/settings/utilizatori/adauga", {"username": "nou", "role": "admin",
                                                             "password": "parola-lunga"})):
            self.assertEqual(self._open("POST", path, data=data).status_code, 403, path)
        home = self._open("GET", "/").get_data(as_text=True)
        self.assertNotIn('href="/settings/utilizatori"', home)

    def test_parameters_save(self):
        self._login(self.admin)
        response = self._open("POST", "/settings/parametri/salveaza",
                              data={"group": "discovery", "discovery.usage_min": "4"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(settings_service.get("discovery.usage_min"), 4)
        bad = self._open("POST", "/settings/parametri/salveaza",
                         data={"group": "discovery", "discovery.usage_min": "99"}, follow_redirects=True)
        self.assertIn("între", bad.get_data(as_text=True))
        self.assertEqual(settings_service.get("discovery.usage_min"), 4)
        # Grupul mcp nu se salvează pe aici.
        self._open("POST", "/settings/parametri/salveaza", data={"group": "mcp", "mcp.enabled": "1"})
        self.assertFalse(settings_service.get("mcp.enabled"))

    def test_agent_lifecycle_from_page(self):
        self._login(self.admin)
        self._open("POST", "/settings/agenti/server", data={"mcp.enabled": "1", "mcp.allowed_ips": "",
                                                             "mcp.allowed_origins": ""})
        self.assertTrue(settings_service.get("mcp.enabled"))
        response = self._open("POST", "/settings/agenti/adauga",
                              data={"name": "Claude laptop", "scope": "operare", "description": "test"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers.get("Cache-Control"), "no-store")
        html = response.get_data(as_text=True)
        start = html.index('id="mcp-token" value="') + len('id="mcp-token" value="')
        token = html[start:html.index('"', start)]
        self.assertTrue(token.startswith("scanprod_"))
        agent = McpAgent.query.filter_by(name="Claude laptop").one()
        self.assertEqual((agent.scope, agent.created_by), ("operare", "admin"))
        self.assertNotIn(token, self._open("GET", "/settings/agenti").get_data(as_text=True))
        self.assertEqual(self._rpc(token, "ping").status_code, 200)

        self._login(self.admin)
        self._open("POST", f"/settings/agenti/{agent.id}/actualizeaza", data={"scope": "complet"})
        self.assertEqual(db.session.get(McpAgent, agent.id).scope, "complet")
        self._login(self.admin)
        regenerated = self._open("POST", f"/settings/agenti/{agent.id}/token").get_data(as_text=True)
        start = regenerated.index('id="mcp-token" value="') + len('id="mcp-token" value="')
        new_token = regenerated[start:regenerated.index('"', start)]
        self.assertEqual(self._rpc(token, "ping").status_code, 401)
        self.assertEqual(self._rpc(new_token, "ping").status_code, 200)
        self._login(self.admin)
        self._open("POST", f"/settings/agenti/{agent.id}/sterge")
        self.assertEqual(self._rpc(new_token, "ping").status_code, 401)
        self.assertEqual(McpCall.query.filter_by(agent_name="Claude laptop").count(), 2)  # jurnalul rămâne
        self._login(self.admin)
        duplicate = self._open("POST", "/settings/agenti/adauga", data={"name": "A", "scope": "citire"},
                               follow_redirects=True)
        self.assertIn("Numele agentului", duplicate.get_data(as_text=True))
        # Oprirea serverului (checkbox nebifat).
        self._login(self.admin)
        self._open("POST", "/settings/agenti/server", data={"mcp.allowed_ips": ""})
        self.assertFalse(settings_service.get("mcp.enabled"))


class UserSettingsTests(McpTestBase):
    def test_change_own_password(self):
        self._login(self.operator)
        wrong = self._open("POST", "/settings/cont/parola",
                           data={"current": "gresit", "new": "parola-noua-1", "confirm": "parola-noua-1"},
                           follow_redirects=True)
        self.assertIn("Parola actuală nu este corectă", wrong.get_data(as_text=True))
        self._login(self.operator)
        short = self._open("POST", "/settings/cont/parola",
                           data={"current": "parola-operator", "new": "scurt", "confirm": "scurt"},
                           follow_redirects=True)
        self.assertIn("cel puțin 8", short.get_data(as_text=True))
        self._login(self.operator)
        ok = self._open("POST", "/settings/cont/parola",
                        data={"current": "parola-operator", "new": "parola-noua-1", "confirm": "parola-noua-1"})
        self.assertEqual(ok.status_code, 302)
        self.assertTrue(db.session.get(User, self.operator.id).check_password("parola-noua-1"))

    def test_admin_manages_users(self):
        self._login(self.admin)
        self._open("POST", "/settings/utilizatori/adauga",
                   data={"username": "ana", "role": "operator", "password": "parola-ana-1"})
        ana = User.query.filter_by(username="ana").one()
        self.assertEqual(ana.role, "operator")
        self._login(self.admin)
        self._open("POST", f"/settings/utilizatori/{ana.id}/actualizeaza", data={"role": "admin"})
        self.assertEqual(db.session.get(User, ana.id).role, "admin")
        self._login(self.admin)
        self._open("POST", f"/settings/utilizatori/{ana.id}/actualizeaza", data={"active": "0"})
        self.assertFalse(db.session.get(User, ana.id).is_active)
        self._login(self.admin)
        self._open("POST", f"/settings/utilizatori/{ana.id}/parola", data={"password": "alta-parola-2"})
        self.assertTrue(db.session.get(User, ana.id).check_password("alta-parola-2"))
        self._login(self.admin)
        page = self._open("GET", "/settings/utilizatori").get_data(as_text=True)
        self.assertNotIn(access.AGENT_USERNAME, page)

    def test_safety_rules(self):
        from app.services import user_admin_service as users

        with self.assertRaises(users.UserAdminError):
            users.update_user(self.admin.id, self.admin, role="operator")  # propriul rol
        with self.assertRaises(users.UserAdminError):
            users.update_user(self.admin.id, self.admin, active=False)  # propriul cont
        other = users.create_user("sef2", "admin", "parola-sef-2")
        users.update_user(self.admin.id, other, role="operator")  # alt admin poate, rămâne sef2
        with self.assertRaises(users.UserAdminError):
            users.update_user(other.id, db.session.get(User, self.operator.id), active=False)  # ultimul admin
        agent_user = access.ensure_agent_user()
        with self.assertRaises(users.UserAdminError):
            users.reset_password(agent_user.id, "parola-lunga-3")
        with self.assertRaises(users.UserAdminError):
            users.create_user("admin", "operator", "parola-lunga-3")  # există deja
        with self.assertRaises(users.UserAdminError):
            users.create_user("x y", "operator", "parola-lunga-3")


if __name__ == "__main__":
    unittest.main()
