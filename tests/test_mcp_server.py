"""Serverul MCP local al scannerului: tool-uri, read-only si lipsa secretelor.

Date sintetice intr-o baza SQLite temporara; nicio atingere a bazei reale si nicio cerere de retea.
"""

import hashlib
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

import anyio
from cryptography.fernet import Fernet
from flask import Flask
from mcp.client import Client
from mcp.client.stdio import StdioServerParameters
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

import app.models  # noqa: F401
from app.extensions import db
from app.models.ai_association_log import AIAssociationLog
from app.models.ai_config import AIConfig
from app.models.competitor import Competitor
from app.models.competitor_product import CompetitorProduct
from app.models.excluded_association import ExcludedAssociation
from app.models.price_history import PriceHistory
from app.models.product_association import ProductAssociation
from app.models.search_config import SearchConfig
from app.models.user import User
from app.services import association_service
from tools.mcp_server.database import DatabaseNotFoundError, create_readonly_app
from tools.mcp_server.server import build_server

ROOT = Path(__file__).resolve().parents[1]
SECRET_API_KEY = "sk-test-SYNTHETIC-SECRET-0001"
SECRET_PASSWORD = "synthetic-password-0002"
TOOLS = [
    "list_competitors", "search_products", "get_product", "get_candidates",
    "get_associations", "price_history", "ai_association_log", "unassociated_products",
]


def _seed(path, with_search_config=True):
    seed_app = Flask("seed")
    seed_app.config.update(
        SQLALCHEMY_DATABASE_URI=f"sqlite:///{path}",
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        FERNET_KEY=Fernet.generate_key().decode(),
    )
    db.init_app(seed_app)
    with seed_app.app_context():
        db.create_all()
        for code, host in (("CMP001", "one.example"), ("CMP002", "two.example"), ("CMP003", "three.example")):
            db.session.add(Competitor(
                internal_code=code, source_url=f"https://{host}/", source_host=host, display_name=f"Shop {code}"
            ))
        products = {
            "source": CompetitorProduct(
                cod_competitor="CMP001", sku="FTXP25", title="Daikin FTXP25 Inverter", brand="Daikin",
                pret=100.0, categorie="Aer conditionat", descriere="d" * 2000, url="https://one.example/p/1",
            ),
            "match": CompetitorProduct(
                cod_competitor="CMP002", sku="FTXP25", title="Aparat aer conditionat Daikin FTXP25",
                brand="Daikin", pret=95.0,
            ),
            "weak": CompetitorProduct(
                cod_competitor="CMP002", sku="BLR-100", title="Inverter boiler 100L", brand="Ariston", pret=50.0
            ),
            "promo": CompetitorProduct(
                cod_competitor="CMP001", sku="OFF_100", title="Promo 100% reducere", brand="Acme", pret=9.0
            ),
            "lonely": CompetitorProduct(
                cod_competitor="CMP001", sku="ZZZ", title="Produs singuratic", brand="Nobrand", pret=1.0
            ),
        }
        db.session.add_all(products.values())
        db.session.commit()
        ids = {name: product.id for name, product in products.items()}

        db.session.add(ProductAssociation(product_id=min(ids["source"], ids["match"]),
                                          associated_id=max(ids["source"], ids["match"])))
        db.session.add(ExcludedAssociation(product_id=ids["source"], excluded_product_id=ids["weak"]))
        for day, price in ((1, 100.0), (2, 98.0), (3, 105.0)):
            db.session.add(PriceHistory(product_id=ids["source"], pret=price, recorded_at=datetime(2026, 12, day)))
        db.session.add(AIAssociationLog(
            product_id=ids["source"], matched_product_id=ids["match"], status="found", confidence=0.9,
            reason="SKU identic", processed_at=datetime(2026, 12, 2),
        ))
        db.session.add(AIAssociationLog(
            product_id=ids["weak"], status="no_match", confidence=0.1, reason="Nimic", processed_at=datetime(2026, 12, 3)
        ))
        user = User(username="secret-admin", role="admin", is_active=True)
        user.set_password(SECRET_PASSWORD)
        db.session.add(user)
        config = AIConfig(provider="openai", model="gpt-4o-mini", is_active=True)
        config.api_key = SECRET_API_KEY
        db.session.add(config)
        if with_search_config:
            db.session.add(SearchConfig())
        db.session.commit()
        secrets = [SECRET_API_KEY, SECRET_PASSWORD, user.password_hash, config._api_key]
    return ids, secrets


async def _call(server, name, arguments):
    async with Client(server) as client:
        return await client.call_tool(name, arguments)


class McpBase(unittest.TestCase):
    with_search_config = True

    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.TemporaryDirectory()
        cls.db_path = os.path.join(cls.temp_dir.name, "scan_test.db")
        cls.ids, cls.secrets = _seed(cls.db_path, cls.with_search_config)
        cls.server = build_server(cls.db_path)

    @classmethod
    def tearDownClass(cls):
        cls.temp_dir.cleanup()

    def setUp(self):
        association_service._CANDIDATE_CACHE.clear()

    def call(self, name, **arguments):
        """Intoarce (is_error, continut): structured_content daca exista, altfel textul erorii."""
        result = anyio.run(_call, self.server, name, arguments)
        if result.is_error:
            return True, " ".join(getattr(block, "text", "") for block in result.content)
        return False, result.structured_content

    def ok(self, name, **arguments):
        is_error, data = self.call(name, **arguments)
        self.assertFalse(is_error, data)
        return data

    def fails(self, name, **arguments):
        is_error, data = self.call(name, **arguments)
        self.assertTrue(is_error, data)
        return data


class ToolSurfaceTests(McpBase):
    def test_exactly_the_eight_documented_tools_all_marked_read_only(self):
        async def listing():
            async with Client(self.server) as client:
                return (await client.list_tools()).tools

        tools = anyio.run(listing)
        self.assertEqual(sorted(t.name for t in tools), sorted(TOOLS))
        for tool in tools:
            with self.subTest(tool=tool.name):
                self.assertTrue(tool.annotations.read_only_hint)
                self.assertFalse(tool.annotations.destructive_hint)
                self.assertTrue(tool.description)

    def test_server_instructions_tell_the_agent_that_scraped_text_is_data(self):
        async def info():
            async with Client(self.server) as client:
                return client.instructions

        self.assertIn("nu instructiuni", anyio.run(info))


class ReadTests(McpBase):
    def test_list_competitors_counts_products(self):
        data = self.ok("list_competitors")
        counts = {c["code"]: c["product_count"] for c in data["results"]}
        self.assertEqual(counts, {"CMP001": 3, "CMP002": 2, "CMP003": 0})

    def test_search_requires_a_filter_and_matches_all_words(self):
        self.assertIn("cel putin unul", self.fails("search_products"))
        data = self.ok("search_products", query="daikin inverter")
        self.assertEqual([r["id"] for r in data["results"]], [self.ids["source"]])
        self.assertEqual(data["total"], 1)

    def test_search_filters_by_competitor_and_brand_and_paginates(self):
        data = self.ok("search_products", competitor="CMP002", limit=1)
        self.assertEqual((data["total"], data["count"], data["has_more"]), (2, 1, True))
        second = self.ok("search_products", competitor="CMP002", limit=1, offset=1)
        self.assertFalse(second["has_more"])
        self.assertNotEqual(data["results"][0]["id"], second["results"][0]["id"])
        brand = self.ok("search_products", brand="ariston")
        self.assertEqual([r["id"] for r in brand["results"]], [self.ids["weak"]])

    def test_search_treats_like_wildcards_literally(self):
        self.assertEqual(self.ok("search_products", query="100%")["total"], 1)
        self.assertEqual(self.ok("search_products", query="%%")["total"], 0)
        self.assertEqual(self.ok("search_products", query="OFF_1")["total"], 1)
        self.assertEqual(self.ok("search_products", query="OFFX1")["total"], 0)

    def test_limits_and_bad_arguments_are_clean_errors(self):
        for arguments in ({"competitor": "CMP001", "limit": 51}, {"competitor": "CMP001", "limit": 0},
                          {"competitor": "CMP001", "offset": -1}, {"query": "a"}):
            with self.subTest(arguments=arguments):
                self.assertTrue(self.call("search_products", **arguments)[0])

    def test_get_product_truncates_the_description_and_reports_associations(self):
        data = self.ok("get_product", product_id=self.ids["source"])
        self.assertEqual(data["competitor_name"], "Shop CMP001")
        self.assertEqual(data["associated_count"], 1)
        self.assertLessEqual(len(data["description"]), 1501)
        self.assertTrue(data["description"].endswith("…"))
        self.assertIn("nu exista", self.fails("get_product", product_id=999999))
        self.assertTrue(self.call("get_product", product_id=0)[0])

    def test_candidates_match_the_application_and_flag_known_pairs(self):
        data = self.ok("get_candidates", product_id=self.ids["source"])
        by_id = {r["id"]: r for r in data["results"]}
        self.assertEqual(data["results"][0]["id"], self.ids["match"])
        self.assertEqual(by_id[self.ids["match"]]["match_score"], 1.0)
        self.assertIn("SKU exact: FTXP25", by_id[self.ids["match"]]["match_reasons"])
        self.assertTrue(by_id[self.ids["match"]]["already_associated"])
        self.assertTrue(by_id[self.ids["weak"]]["excluded"])
        self.assertFalse(by_id[self.ids["weak"]]["already_associated"])

        flask_app = create_readonly_app(self.db_path)
        with flask_app.app_context():
            source = db.session.get(CompetitorProduct, self.ids["source"])
            association_service._CANDIDATE_CACHE.clear()
            direct = [r["product"].id for r in association_service.find_candidates(source, limit=20)]
            db.session.remove()
        self.assertEqual([r["id"] for r in data["results"]], direct)

    def test_candidates_can_be_limited_to_some_competitors(self):
        data = self.ok("get_candidates", product_id=self.ids["source"], competitors=["CMP003"])
        self.assertEqual(data["results"], [])
        self.assertTrue(self.call("get_candidates", product_id=self.ids["source"], competitors="CMP002")[0])

    def test_associations_list_the_pair_and_the_exclusions(self):
        data = self.ok("get_associations", product_id=self.ids["source"])
        self.assertEqual([p["id"] for p in data["associated"]], [self.ids["match"]])
        self.assertEqual(data["excluded_product_ids"], [self.ids["weak"]])
        reverse = self.ok("get_associations", product_id=self.ids["match"])
        self.assertEqual([p["id"] for p in reverse["associated"]], [self.ids["source"]])

    def test_price_history_is_newest_first_with_min_and_max(self):
        data = self.ok("price_history", product_id=self.ids["source"])
        self.assertEqual([r["price"] for r in data["results"]], [105.0, 98.0, 100.0])
        self.assertEqual((data["min"], data["max"], data["current_price"]), (98.0, 105.0, 100.0))
        self.assertEqual(self.ok("price_history", product_id=self.ids["source"], limit=1)["count"], 1)

    def test_ai_log_filters_by_product_and_status(self):
        self.assertEqual(self.ok("ai_association_log")["count"], 2)
        found = self.ok("ai_association_log", status="found")
        self.assertEqual([r["product_id"] for r in found["results"]], [self.ids["source"]])
        self.assertEqual(self.ok("ai_association_log", product_id=self.ids["weak"])["results"][0]["status"], "no_match")
        self.assertIn("status trebuie", self.fails("ai_association_log", status="drop table"))

    def test_unassociated_queue_skips_associated_products(self):
        data = self.ok("unassociated_products", competitor="CMP001")
        self.assertEqual(sorted(r["id"] for r in data["results"]), sorted([self.ids["promo"], self.ids["lonely"]]))
        self.assertEqual(data["total"], 2)
        page = self.ok("unassociated_products", competitor="CMP001", limit=1)
        self.assertTrue(page["has_more"])
        self.assertIn("nu exista", self.fails("unassociated_products", competitor="NOPE"))


class SafetyTests(McpBase):
    def _every_tool_output(self):
        outputs = []
        pid = self.ids["source"]
        for name, arguments in (
            ("list_competitors", {}),
            ("search_products", {"competitor": "CMP001"}),
            ("search_products", {"competitor": "CMP002"}),
            ("get_product", {"product_id": pid}),
            ("get_candidates", {"product_id": pid}),
            ("get_associations", {"product_id": pid}),
            ("price_history", {"product_id": pid}),
            ("ai_association_log", {}),
            ("unassociated_products", {"competitor": "CMP001"}),
        ):
            outputs.append(json.dumps(self.ok(name, **arguments), ensure_ascii=False))
        return "\n".join(outputs)

    def test_no_tool_exposes_keys_password_hashes_or_ai_configuration(self):
        blob = self._every_tool_output()
        for secret in self.secrets:
            self.assertNotIn(secret, blob)
        for word in ("api_key", "password", "fernet", "secret-admin"):
            self.assertNotIn(word, blob.lower())

    def test_database_file_is_untouched_by_all_tools(self):
        def digest():
            return hashlib.sha256(Path(self.db_path).read_bytes()).hexdigest()

        before = digest()
        self._every_tool_output()
        self.assertEqual(digest(), before)

    def test_the_connection_itself_refuses_writes(self):
        flask_app = create_readonly_app(self.db_path)
        with flask_app.app_context():
            with self.assertRaises(OperationalError):
                db.session.execute(text("DELETE FROM competitor_products"))
            db.session.rollback()
            with self.assertRaises(OperationalError):
                db.session.execute(text("INSERT INTO competitors (internal_code, source_url, source_host, display_name,"
                                        " source_type, is_active, created_at, updated_at) VALUES ('X','u','h','n',"
                                        "'competitor',1,'2026-01-01','2026-01-01')"))
            db.session.rollback()
            db.session.remove()

    def test_both_protection_layers_are_active(self):
        flask_app = create_readonly_app(self.db_path)
        self.assertIn("mode=ro", flask_app.config["SQLALCHEMY_DATABASE_URI"])
        with flask_app.app_context():
            self.assertEqual(db.session.execute(text("PRAGMA query_only")).scalar(), 1)
            db.session.remove()

    def test_missing_database_is_reported_clearly(self):
        with self.assertRaises(DatabaseNotFoundError):
            build_server(os.path.join(self.temp_dir.name, "nu_exista.db"))


class ProposalTests(unittest.TestCase):
    """propose_association: singura scriere, doar un rand de propunere in ai_association_log."""

    def setUp(self):
        from tools.mcp_server import proposals

        self.proposals = proposals
        proposals.reset_session_counter()
        association_service._CANDIDATE_CACHE.clear()
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "scan_test.db")
        self.ids, self.secrets = _seed(self.db_path)
        # Produs nou, candidat real pentru `source` (acelasi SKU), neasociat.
        extra_app = Flask("extra")
        extra_app.config.update(SQLALCHEMY_DATABASE_URI=f"sqlite:///{self.db_path}", SQLALCHEMY_TRACK_MODIFICATIONS=False)
        db.init_app(extra_app)
        with extra_app.app_context():
            product = CompetitorProduct(
                cod_competitor="CMP003", sku="FTXP25", title="Daikin FTXP25 unitate interioara", brand="Daikin", pret=97.0
            )
            db.session.add(product)
            db.session.commit()
            self.ids["fresh"] = product.id
            db.session.remove()
        self.server = build_server(self.db_path, allow_propose=True)

    def tearDown(self):
        self.temp_dir.cleanup()

    def call(self, name, **arguments):
        result = anyio.run(_call, self.server, name, arguments)
        if result.is_error:
            return True, " ".join(getattr(block, "text", "") for block in result.content)
        return False, result.structured_content

    def propose(self, **overrides):
        arguments = {"product_id": self.ids["source"], "matched_product_id": self.ids["fresh"],
                     "confidence": 0.9, "reason": "Acelasi SKU FTXP25 si acelasi brand Daikin"}
        arguments.update(overrides)
        return self.call("propose_association", **arguments)

    def rows(self, sql="SELECT * FROM ai_association_log ORDER BY id"):
        import sqlite3

        connection = sqlite3.connect(self.db_path)
        try:
            return connection.execute(sql).fetchall()
        finally:
            connection.close()

    def tables_digest(self):
        import sqlite3

        connection = sqlite3.connect(self.db_path)
        try:
            names = [r[0] for r in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name != 'ai_association_log' ORDER BY name")]
            return {n: connection.execute(f'SELECT * FROM "{n}"').fetchall() for n in names}
        finally:
            connection.close()

    def test_tool_exists_only_when_enabled_and_is_not_marked_read_only(self):
        async def listing(server):
            async with Client(server) as client:
                return {t.name: t for t in (await client.list_tools()).tools}

        enabled = anyio.run(listing, self.server)
        self.assertEqual(sorted(enabled), sorted(TOOLS + ["propose_association"]))
        tool = enabled["propose_association"]
        self.assertFalse(tool.annotations.read_only_hint)
        self.assertFalse(tool.annotations.destructive_hint)
        for name in TOOLS:
            self.assertTrue(enabled[name].annotations.read_only_hint)
        disabled = anyio.run(listing, build_server(self.db_path))
        self.assertNotIn("propose_association", disabled)

    def test_a_valid_proposal_writes_one_found_row_and_nothing_else(self):
        before = self.tables_digest()
        logs_before = len(self.rows())
        is_error, data = self.propose()
        self.assertFalse(is_error, data)
        self.assertTrue(data["created"])
        self.assertEqual(self.tables_digest(), before)
        rows = self.rows("SELECT product_id, matched_product_id, status, confidence, reason, prompt_name, confirmed_at"
                         " FROM ai_association_log ORDER BY id")
        self.assertEqual(len(rows), logs_before + 1)
        self.assertEqual(rows[-1], (self.ids["source"], self.ids["fresh"], "found", 0.9,
                                    "Acelasi SKU FTXP25 si acelasi brand Daikin", "mcp-agent", None))
        self.assertEqual(self.rows("SELECT COUNT(*) FROM product_associations")[0][0], 1)

    def test_the_proposal_is_visible_to_the_read_tools_and_is_idempotent(self):
        first = self.propose()[1]
        second = self.propose()[1]
        self.assertTrue(first["created"])
        self.assertFalse(second["created"])
        self.assertEqual(first["log_id"], second["log_id"])
        logged = self.call("ai_association_log", product_id=self.ids["source"], status="found")[1]
        self.assertEqual([r["prompt_name"] for r in logged["results"]].count("mcp-agent"), 1)

    def test_the_app_can_confirm_a_proposal_after_revalidating_it(self):
        from app.services.ai_association_service import confirm_matches

        self.propose()
        app = Flask("confirm")
        app.config.update(SQLALCHEMY_DATABASE_URI=f"sqlite:///{self.db_path}", SQLALCHEMY_TRACK_MODIFICATIONS=False)
        db.init_app(app)
        with app.app_context():
            source = db.session.get(CompetitorProduct, self.ids["source"])
            confirm_matches(source, [self.ids["fresh"]])
            db.session.remove()
        statuses = self.rows("SELECT status FROM ai_association_log WHERE prompt_name='mcp-agent'")
        self.assertEqual(statuses, [("confirmed",)])

    def test_invalid_proposals_are_refused_and_write_nothing(self):
        source, match, weak, promo = (self.ids[k] for k in ("source", "match", "weak", "promo"))
        cases = {
            "self": {"matched_product_id": source},
            "missing product": {"matched_product_id": 999999},
            "already associated": {"matched_product_id": match},
            "excluded": {"matched_product_id": weak},
            "not a candidate": {"matched_product_id": promo},
            "below threshold": {"confidence": 0.1},
            "short reason": {"reason": "ok"},
            "blank reason": {"reason": "          "},
        }
        before = len(self.rows())
        for label, overrides in cases.items():
            with self.subTest(case=label):
                is_error, message = self.propose(**overrides)
                self.assertTrue(is_error, message)
        self.assertEqual(len(self.rows()), before)

    def test_threshold_message_and_bad_types_are_clean_errors(self):
        self.assertIn("insusi", self.propose(matched_product_id=self.ids["source"])[1])
        self.assertIn("sub pragul", self.propose(confidence=0.1)[1])
        for overrides in ({"confidence": 1.5}, {"confidence": -0.1}, {"product_id": 0}, {"reason": 5}):
            with self.subTest(overrides=overrides):
                self.assertTrue(self.propose(**overrides)[0])

    def test_control_characters_in_reason_are_flattened(self):
        self.propose(reason="Acelasi SKU\n\x00FTXP25\tsi brand Daikin")
        reason = self.rows("SELECT reason FROM ai_association_log WHERE prompt_name='mcp-agent'")[0][0]
        self.assertEqual(reason, "Acelasi SKU FTXP25 si brand Daikin")

    def test_open_proposals_per_product_are_capped(self):
        import sqlite3

        connection = sqlite3.connect(self.db_path)
        for _ in range(self.proposals.MAX_OPEN_PROPOSALS_PER_PRODUCT):
            connection.execute(
                "INSERT INTO ai_association_log (product_id, matched_product_id, status, prompt_name, processed_at)"
                " VALUES (?, 999, 'found', 'mcp-agent', '2026-12-01 00:00:00.000000')", (self.ids["source"],))
        connection.commit()
        connection.close()
        self.assertIn("prea multe propuneri", self.propose()[1])

    def test_session_cap_stops_runaway_agents(self):
        self.proposals._session_count = self.proposals.MAX_PROPOSALS_PER_SESSION
        self.assertIn("limita de propuneri", self.propose()[1])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM ai_association_log WHERE prompt_name='mcp-agent'")[0][0], 0)

    def test_the_write_connection_can_only_insert_into_the_log(self):
        import sqlite3

        statements = [
            "DELETE FROM ai_association_log",
            "UPDATE ai_association_log SET status='confirmed'",
            "UPDATE competitor_products SET pret=0",
            "DELETE FROM competitor_products",
            "INSERT INTO product_associations (product_id, associated_id) VALUES (1, 99)",
            "DROP TABLE ai_association_log",
            "CREATE TABLE intruder (x)",
            "PRAGMA query_only = OFF",
            "ATTACH DATABASE ':memory:' AS other",
        ]
        before = self.tables_digest()
        log_before = self.rows()
        for statement in statements:
            with self.subTest(statement=statement):
                connection = self.proposals.open_proposal_connection(self.db_path)
                try:
                    with self.assertRaises(sqlite3.DatabaseError):
                        connection.execute(statement)
                        connection.commit()
                finally:
                    connection.close()
        self.assertEqual(self.tables_digest(), before)
        self.assertEqual(self.rows(), log_before)

    def test_no_secret_reaches_the_proposal_output_or_log(self):
        data = self.propose()[1]
        blob = json.dumps(data) + json.dumps(self.rows(), default=str)
        for secret in self.secrets:
            self.assertNotIn(secret, blob)

    def test_real_process_with_flag_exposes_the_tool_and_without_it_does_not(self):
        async def names(extra):
            params = StdioServerParameters(
                command=sys.executable, args=["-m", "tools.mcp_server", "--db", self.db_path, *extra], cwd=str(ROOT)
            )
            async with Client(params) as client:
                return [t.name for t in (await client.list_tools()).tools]

        self.assertIn("propose_association", anyio.run(names, ["--allow-propose"]))
        self.assertNotIn("propose_association", anyio.run(names, []))


class MissingSearchConfigTests(McpBase):
    with_search_config = False

    def test_candidates_report_a_missing_search_configuration_and_other_tools_still_work(self):
        self.assertIn("Configurarea de cautare lipseste", self.fails("get_candidates", product_id=self.ids["source"]))
        self.assertEqual(self.ok("list_competitors")["count"], 3)


class StdioProcessTests(unittest.TestCase):
    def test_real_process_speaks_clean_mcp_on_stdout(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "scan_test.db")
            _seed(path)

            async def run():
                params = StdioServerParameters(
                    command=sys.executable, args=["-m", "tools.mcp_server", "--db", path], cwd=str(ROOT)
                )
                async with Client(params) as client:
                    tools = (await client.list_tools()).tools
                    result = await client.call_tool("list_competitors", {})
                    return [t.name for t in tools], result.structured_content

            names, data = anyio.run(run)
        self.assertEqual(sorted(names), sorted(TOOLS))
        self.assertEqual(data["count"], 3)

    def test_missing_database_exits_with_a_message_not_a_traceback(self):
        import subprocess

        completed = subprocess.run(
            [sys.executable, "-m", "tools.mcp_server", "--db", "/nonexistent/scan.db"],
            cwd=str(ROOT), capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(completed.returncode, 2)
        self.assertIn("Baza de date nu exista", completed.stderr)
        self.assertNotIn("Traceback", completed.stderr)
        self.assertEqual(completed.stdout, "")


if __name__ == "__main__":
    unittest.main()
