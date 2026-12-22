"""Asocierea produselor cu AI: reguli comune pentru pagina de asociere si procesarea in masa.

Date sintetice, baza SQLite in memorie; apelul catre furnizorul AI este inlocuit cu un mock.
Nicio cerere de retea si nicio atingere a bazei reale.
"""

import json
import os
import tempfile
import unittest
from unittest import mock

from cryptography.fernet import Fernet

from app import create_app
from app.extensions import db
from app.models.ai_association_log import AIAssociationLog
from app.models.ai_config import AIConfig
from app.models.competitor import Competitor
from app.models.competitor_product import CompetitorProduct
from app.models.product_association import ProductAssociation
from app.models.search_config import SearchConfig
from app.models.user import User
from app.services import association_service
from app.services.ai_service import build_prompt, parse_ai_response

CALL_AI = "app.services.ai_association_service.call_ai"
FERNET_KEY = Fernet.generate_key().decode()


class TestConfig:
    TESTING = True
    SECRET_KEY = "test-key-not-for-production"
    DEBUG = False
    HOST = "127.0.0.1"
    PORT = 5056
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"connect_args": {"timeout": 30}, "pool_pre_ping": True}
    WTF_CSRF_ENABLED = False
    WTF_CSRF_TIME_LIMIT = 3600
    MAX_CONTENT_LENGTH = 25 * 1024 * 1024
    ALLOW_RUNTIME_SCHEMA_CHANGES = True
    BOOTSTRAP_ADMIN_ENABLED = False
    ADMIN_USERNAME = ""
    ADMIN_PASSWORD = ""
    FERNET_KEY = FERNET_KEY
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = False
    SLOW_QUERY_MS = 250
    PRODUCTS_PER_PAGE = 50
    LOG_LEVEL = "INFO"
    LOG_MAX_BYTES = 100000
    LOG_BACKUP_COUNT = 1


def _ai_reply(ids, confidence=0.9, reason="SKU identic"):
    return json.dumps({"matched_ids": ids, "confidence": confidence, "reason": reason})


class AIAssociationBase(unittest.TestCase):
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
        association_service._CANDIDATE_CACHE.clear()
        with self.app.app_context():
            db.session.remove()
            db.drop_all()
            db.create_all()
            user = User(username="tester", role="admin", is_active=True)
            user.set_password("synthetic-password")
            db.session.add(user)
            for code, host in (("CMP001", "one.example"), ("CMP002", "two.example")):
                db.session.add(Competitor(
                    internal_code=code,
                    source_url=f"https://{host}/",
                    source_host=host,
                    display_name=f"Shop {code}",
                ))
            source = CompetitorProduct(
                cod_competitor="CMP001", sku="FTXP25", title="Daikin FTXP25 Inverter", brand="Daikin", pret=100.0
            )
            match = CompetitorProduct(
                cod_competitor="CMP002", sku="FTXP25", title="Aparat aer conditionat Daikin FTXP25",
                brand="Daikin", pret=95.0,
            )
            weak = CompetitorProduct(
                cod_competitor="CMP002", sku="BLR-100", title="Inverter boiler 100L", brand="Ariston", pret=50.0
            )
            db.session.add_all([source, match, weak])
            db.session.commit()
            self.user_id = user.id
            self.source_id, self.match_id, self.weak_id = source.id, match.id, weak.id

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()

    def _client(self):
        client = self.app.test_client()
        with client.session_transaction() as sess:
            sess["user_id"] = self.user_id
        return client

    def _configure_ai(self, **search_config):
        with self.app.app_context():
            cfg = AIConfig(provider="openai", model="gpt-4o-mini", is_active=True)
            cfg.api_key = "sk-test-synthetic-key"
            db.session.add(cfg)
            sc = SearchConfig.get()
            for name, value in search_config.items():
                setattr(sc, name, value)
            db.session.commit()

    def _run(self, **payload):
        return self._client().post(f"/ai/associate/{self.source_id}/run", json=payload)

    def _logs(self):
        with self.app.app_context():
            return [(row.status, row.matched_product_id, row.confidence) for row in AIAssociationLog.query.order_by(
                AIAssociationLog.id).all()]

    def _associations(self):
        with self.app.app_context():
            return [(a.product_id, a.associated_id) for a in ProductAssociation.query.all()]


class RunTests(AIAssociationBase):
    def test_only_real_candidates_are_returned_and_ignored_ids_are_reported(self):
        self._configure_ai()
        with mock.patch(CALL_AI, return_value=_ai_reply([self.match_id, 999999])):
            response = self._run()
        body = response.get_json()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(body["matched_ids"], [str(self.match_id)])
        self.assertEqual(body["rejected_ids"], [999999])
        self.assertEqual(self._logs(), [("found", self.match_id, 0.9)])

    def test_confidence_below_configured_threshold_is_not_a_match(self):
        self._configure_ai(ai_min_confidence=0.7)
        with mock.patch(CALL_AI, return_value=_ai_reply([self.match_id], confidence=0.5)):
            body = self._run().get_json()
        self.assertEqual(body["matched_ids"], [])
        self.assertTrue(body["below_threshold"])
        self.assertEqual(self._logs(), [("no_match", None, 0.5)])

    def test_confidence_equal_to_threshold_is_accepted(self):
        self._configure_ai(ai_min_confidence=0.6)
        with mock.patch(CALL_AI, return_value=_ai_reply([self.match_id], confidence=0.6)):
            body = self._run().get_json()
        self.assertEqual(body["matched_ids"], [str(self.match_id)])

    def test_out_of_range_confidence_is_clamped(self):
        self._configure_ai()
        with mock.patch(CALL_AI, return_value=_ai_reply([self.match_id], confidence=7)):
            body = self._run().get_json()
        self.assertEqual(body["confidence"], 1.0)

    def test_truncated_reply_is_an_error_not_a_silent_no_match(self):
        self._configure_ai()
        with mock.patch(CALL_AI, return_value='{"matched_ids": [1], "confidence": 0.9, "reason": "taiat'):
            response = self._run()
        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.get_json()["code"], "ai_response_unreadable")
        self.assertEqual(self._logs(), [("error", None, None)])

    def test_provider_exception_text_is_not_returned_to_the_browser(self):
        self._configure_ai()
        with mock.patch(CALL_AI, side_effect=RuntimeError("Incorrect API key sk-live-SECRET123")):
            response = self._run()
        self.assertEqual(response.status_code, 502)
        self.assertNotIn("SECRET123", response.get_data(as_text=True))
        self.assertEqual(response.get_json()["code"], "ai_call_failed")

    def test_missing_ai_configuration_is_a_clear_400(self):
        response = self._run()
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["code"], "ai_not_configured")

    def test_source_without_candidates_does_not_call_the_provider(self):
        self._configure_ai()
        with self.app.app_context():
            lonely = CompetitorProduct(cod_competitor="CMP001", sku="ZZZ999", title="Zzzzz Qqqqq", brand="Nobrand")
            db.session.add(lonely)
            db.session.commit()
            lonely_id = lonely.id
        with mock.patch(CALL_AI) as call:
            response = self._client().post(f"/ai/associate/{lonely_id}/run", json={})
        call.assert_not_called()
        self.assertEqual(response.get_json()["matched_ids"], [])
        self.assertEqual(self._logs()[0][0], "no_match")

    def test_invalid_inputs_are_400_not_500(self):
        self._configure_ai()
        for payload in ({"prompt_id": "abc"}, {"target_competitors": "CMP002"}, {"prompt": 5}, {"prompt": "x" * 20001}):
            with self.subTest(payload=payload), mock.patch(CALL_AI, return_value=_ai_reply([])):
                response = self._run(**payload)
                self.assertIn(response.status_code, (400, 413))
                self.assertIn("code", response.get_json())

    def test_body_that_is_not_json_is_treated_as_empty(self):
        self._configure_ai()
        with mock.patch(CALL_AI, return_value=_ai_reply([self.match_id])):
            response = self._client().post(
                f"/ai/associate/{self.source_id}/run", data="nu e json", content_type="text/plain"
            )
        self.assertEqual(response.status_code, 200)

    def test_batch_run_applies_the_same_rules_and_keeps_its_response_shape(self):
        self._configure_ai()
        with mock.patch(CALL_AI, return_value=_ai_reply([self.match_id, 999999])):
            body = self._client().post("/products/ai-batch/run", json={"product_id": self.source_id}).get_json()
        self.assertEqual(body["product_id"], self.source_id)
        self.assertEqual(body["matched_ids"], [str(self.match_id)])
        self.assertEqual([d["id"] for d in body["matched_details"]], [self.match_id])
        self.assertEqual(body["rejected_ids"], [999999])

    def test_batch_run_errors_carry_the_product_id(self):
        response = self._client().post("/products/ai-batch/run", json={"product_id": self.source_id})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["product_id"], self.source_id)
        missing = self._client().post("/products/ai-batch/run", json={"product_id": 424242})
        self.assertEqual(missing.status_code, 404)


class ConfirmTests(AIAssociationBase):
    def _confirm(self, ids):
        return self._client().post(f"/ai/associate/{self.source_id}/confirm", json={"matched_ids": ids})

    def test_confirm_saves_a_candidate_and_marks_the_found_log(self):
        self._configure_ai()
        with mock.patch(CALL_AI, return_value=_ai_reply([self.match_id])):
            self._run()
        response = self._confirm([str(self.match_id)])
        self.assertEqual(response.get_json(), {"saved": True})
        self.assertEqual(self._associations(), [tuple(sorted((self.source_id, self.match_id)))])
        self.assertEqual(self._logs()[0][0], "confirmed")

    def test_confirm_refuses_an_id_that_is_not_a_candidate(self):
        response = self._confirm([self.source_id + 1000])
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["code"], "invalid_matched_ids")
        self.assertEqual(self._associations(), [])

    def test_confirm_refuses_the_product_itself(self):
        response = self._confirm([self.source_id])
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self._associations(), [])

    def test_confirm_with_nothing_to_save_is_400(self):
        for ids in ([], None, ["abc"]):
            with self.subTest(ids=ids):
                self.assertEqual(self._confirm(ids).status_code, 400)

    def test_confirm_with_a_malformed_body_is_400_not_500(self):
        client = self._client()
        for kwargs in ({"data": "nu e json", "content_type": "text/plain"}, {"json": ["lista"]}, {"json": {"matched_ids": "5"}}):
            with self.subTest(kwargs=kwargs):
                response = client.post(f"/ai/associate/{self.source_id}/confirm", **kwargs)
                self.assertEqual(response.status_code, 400)

    def test_a_no_match_log_is_not_flipped_to_confirmed(self):
        self._configure_ai()
        with mock.patch(CALL_AI, return_value=_ai_reply([])):
            self._run()
        self._confirm([self.match_id])
        self.assertEqual(self._logs()[0][0], "no_match")


class CandidateTests(AIAssociationBase):
    def _candidate_ids(self, **search_config):
        with self.app.app_context():
            sc = SearchConfig.get()
            for name, value in search_config.items():
                setattr(sc, name, value)
            db.session.commit()
            association_service._CANDIDATE_CACHE.clear()
            source = db.session.get(CompetitorProduct, self.source_id)
            return [row["product"].id for row in association_service.find_candidates(source)]

    def test_minimum_score_filter_removes_weak_candidates(self):
        self.assertEqual(sorted(self._candidate_ids(min_score_filter=0.0)), sorted([self.match_id, self.weak_id]))
        self.assertEqual(self._candidate_ids(min_score_filter=0.5), [self.match_id])

    def test_rows_carry_score_and_reasons_into_the_prompt(self):
        with self.app.app_context():
            source = db.session.get(CompetitorProduct, self.source_id)
            rows = association_service.find_candidates(source)
            self.assertEqual(rows[0]["product"].id, self.match_id)
            prompt = build_prompt(source, rows)
            # a doua citire vine din cache si trebuie sa pastreze aceleasi motive
            cached = association_service.find_candidates(source)
        payload = json.loads(prompt.split("CANDIDATE PRODUCTS (JSON array, each with unique id):")[1].split("ANALYSIS")[0])
        self.assertEqual(payload[0]["score"], 1.0)
        self.assertIn("SKU exact", payload[0]["reason"])
        self.assertEqual(cached[0]["match_reasons"], rows[0]["match_reasons"])

    def test_like_wildcards_in_the_source_are_matched_literally(self):
        with self.app.app_context():
            source = CompetitorProduct(cod_competitor="CMP001", sku="", title="%", brand="%")
            db.session.add(source)
            db.session.commit()
            self.assertEqual(association_service.find_candidates(source), [])

    def test_escape_like_escapes_the_three_special_characters(self):
        self.assertEqual(association_service._escape_like("a%b_c\\"), "a\\%b\\_c\\\\")

    def test_quotes_in_the_title_do_not_break_the_search(self):
        with self.app.app_context():
            source = db.session.get(CompetitorProduct, self.source_id)
            source.title = 'Daikin "FTXP25" Inverter'
            db.session.commit()
            ids = [row["product"].id for row in association_service.find_candidates(source)]
        self.assertIn(self.match_id, ids)


class ParseTests(unittest.TestCase):
    def test_text_without_json_is_not_parsed(self):
        self.assertFalse(parse_ai_response("Nu am gasit nimic.")["parsed"])
        self.assertFalse(parse_ai_response(None)["parsed"])
        self.assertFalse(parse_ai_response("[1, 2]")["parsed"])

    def test_non_numeric_or_non_finite_confidence_becomes_zero(self):
        for value in ('"abc"', "NaN", "Infinity", "null"):
            with self.subTest(value=value):
                result = parse_ai_response('{"matched_ids": ["5"], "confidence": %s}' % value)
                self.assertTrue(result["parsed"])
                self.assertEqual(result["confidence"], 0.0)

    def test_singular_and_scalar_ids_are_normalized(self):
        self.assertEqual(parse_ai_response('{"matched_id": 7, "confidence": 0.8}')["matched_ids"], ["7"])
        self.assertEqual(parse_ai_response('{"matched_ids": 7, "confidence": 0.8}')["matched_ids"], ["7"])


class FrontendGuardTests(unittest.TestCase):
    def test_workbench_never_puts_model_text_into_html_unescaped(self):
        path = os.path.join(os.path.dirname(__file__), "..", "app", "templates", "ai", "workbench.html")
        with open(path, encoding="utf-8") as handle:
            html = handle.read()
        self.assertNotIn("${data.reason}", html)
        self.assertNotIn("${data.error}", html)


if __name__ == "__main__":
    unittest.main()
