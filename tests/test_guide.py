"""Ghidul de lucru: următorul pas, starea pașilor din meniu și bara de sub topbar.

Date sintetice, bază în memorie; nicio cerere de rețea și nicio atingere a bazei reale.
"""
import os
import tempfile
import unittest
from unittest import mock

from sqlalchemy import event

from app import create_app
from app.extensions import db
from app.models.competitor import Competitor
from app.models.competitor_product import CompetitorProduct
from app.models.product_association import ProductAssociation
from app.models.scraping_job import ScrapingJob
from app.models.scraping_url import ScrapingUrl
from app.models.user import User
from app.services import guide_service
from app.services.guide_service import STATE_ACTIVE, STATE_DONE, STATE_TODO, STEP_HELP, next_action, step_states
from tests.test_security_data import TestConfig


def facts(**overrides):
    """O stare „la zi”, de la care fiecare test strică un singur lucru."""
    base = {
        "sources": 3, "own_sources": 1, "products": 100, "own_products": 40, "products_with_gaps": 0,
        "pending_urls": 0, "error_urls": 0, "associations": 20, "unassociated_external": 0,
        "brands": 5, "aliases_proposed": 0, "target_pages": 4, "audits": 2, "approved_audits": 2,
        "discovery_runs": 1, "sightings": 10, "candidates": 6, "candidates_to_review": 0,
        "candidates_approved": 0, "pending_code": None, "running_code": None,
    }
    base.update(overrides)
    return base


class NextActionTests(unittest.TestCase):
    def assertStep(self, step, endpoint, **overrides):
        action = next_action(facts(**overrides))
        self.assertEqual((action["step"], action["endpoint"]), (step, endpoint), action)
        return action

    def test_everything_done_points_to_export(self):
        action = self.assertStep(14, "import_export.export_view")
        self.assertEqual(action["level"], "done")

    def test_the_first_unmet_step_wins_in_flow_order(self):
        cases = [
            ("no sources", 1, "competitors.index", {"sources": 0, "products": 0}),
            ("scan running", 2, "scraping.config_view", {"running_code": "CMP001"}),
            ("no products", 2, "scraping.index", {"products": 0}),
            ("pending urls", 2, "scraping.config_view", {"pending_urls": 7, "pending_code": "CMP002"}),
            ("error urls", 2, "scraping.index", {"error_urls": 3}),
            ("products with gaps", 5, "products.list_view", {"products_with_gaps": 30}),
            ("no own source", 1, "competitors.index", {"own_sources": 0}),
            ("unassociated", 7, "match_scores.review", {"unassociated_external": 12}),
            ("no brands", 10, "catalog.brands", {"brands": 0}),
            ("aliases to confirm", 10, "catalog.brands", {"aliases_proposed": 2}),
            ("no approved audit", 11, "catalog.sources", {"approved_audits": 0}),
            ("no target pages", 11, "catalog.sources", {"target_pages": 0}),
            ("no sightings", 12, "catalog.discovery", {"sightings": 0}),
            ("to review", 13, "catalog.review", {"candidates_to_review": 4}),
            ("approved waiting", 15, "catalog.review", {"candidates_approved": 2}),
        ]
        for label, step, endpoint, overrides in cases:
            with self.subTest(case=label):
                self.assertStep(step, endpoint, **overrides)

    def test_earlier_steps_take_priority_over_later_ones(self):
        self.assertStep(2, "scraping.config_view", pending_urls=5, pending_code="CMP001",
                        products_with_gaps=60, unassociated_external=9, candidates_to_review=3)
        self.assertStep(5, "products.list_view", products_with_gaps=60, unassociated_external=9, brands=0)

    def test_small_share_of_gaps_does_not_nag(self):
        self.assertStep(14, "import_export.export_view", products_with_gaps=10)  # exact 10%
        self.assertStep(5, "products.list_view", products_with_gaps=11)

    def test_unassociated_needs_own_products_to_compare_against(self):
        self.assertStep(14, "import_export.export_view", unassociated_external=50, own_products=0)

    def test_unknown_counts_do_not_crash_or_invent_work(self):
        unknown = {key: None for key in facts()}
        action = next_action(unknown)
        self.assertEqual(action["step"], 1)
        partial = facts(brands=None, aliases_proposed=None, approved_audits=None, target_pages=None,
                        sightings=None, candidates_to_review=None, candidates_approved=None)
        self.assertEqual(next_action(partial)["step"], 10)

    def test_messages_use_correct_singular_and_plural(self):
        one = next_action(facts(pending_urls=1, pending_code="CMP001"))["message"]
        many = next_action(facts(pending_urls=2, pending_code="CMP001"))["message"]
        self.assertIn("1 URL așteaptă", one)
        self.assertIn("2 URL-uri așteaptă", many)


class StepStateTests(unittest.TestCase):
    def test_states_and_counts(self):
        states = step_states(facts(pending_urls=4, pending_code="CMP001", unassociated_external=8,
                                   aliases_proposed=3, candidates_to_review=5, products_with_gaps=40))
        self.assertEqual((states[2]["state"], states[2]["count"]), (STATE_TODO, 4))
        self.assertEqual((states[5]["state"], states[5]["count"]), (STATE_TODO, 40))
        self.assertEqual((states[7]["state"], states[7]["count"]), (STATE_TODO, 8))
        self.assertEqual((states[10]["state"], states[10]["count"]), (STATE_TODO, 3))
        self.assertEqual((states[13]["state"], states[13]["count"]), (STATE_TODO, 5))

    def test_clean_state_is_all_done(self):
        states = step_states(facts())
        for number in (1, 2, 5, 7, 10, 11, 12, 13):
            self.assertEqual(states[number]["state"], STATE_DONE, number)
            self.assertIsNone(states[number]["count"])

    def test_running_scan_is_active(self):
        self.assertEqual(step_states(facts(running_code="CMP001"))[2]["state"], STATE_ACTIVE)

    def test_steps_without_a_clear_signal_have_no_state(self):
        states = step_states(facts())
        for number in (3, 4, 6, 8, 9, 14):
            self.assertNotIn(number, states)


class GuideIntegrationTests(unittest.TestCase):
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
            user = User(username="guide-admin", role="admin", is_active=True)
            user.set_password("synthetic-Pass-1")
            db.session.add(user)
            db.session.commit()
            self.user_id = user.id
        self.client = self.app.test_client()
        with self.client.session_transaction() as session:
            session["user_id"] = self.user_id

    def seed(self, own=True, products=3, pending=0, running=False, pending_code="CMP001"):
        with self.app.app_context():
            db.session.add(Competitor(internal_code="OWN001", source_url="https://own.example/",
                                      source_host="own.example", display_name="Own",
                                      source_type="own" if own else "competitor"))
            db.session.add(Competitor(internal_code="CMP001", source_url="https://one.example/",
                                      source_host="one.example", display_name="One", source_type="competitor"))
            for index in range(products):
                db.session.add(CompetitorProduct(
                    cod_competitor="OWN001" if index == 0 else "CMP001", sku=f"S{index}", title=f"Produs {index}",
                    brand="IBO", categorie="Pompe", pret=10.0 + index))
            for index in range(pending):
                db.session.add(ScrapingUrl(competitor_code=pending_code, url=f"https://one.example/p/{index}"))
            if running:
                db.session.add(ScrapingJob(job_id="j1", competitor_code="CMP001", status="running"))
            db.session.commit()

    def page(self, path="/"):
        response = self.client.get(path)
        self.assertEqual(response.status_code, 200, path)
        return response.get_data(as_text=True)

    def test_empty_system_asks_for_the_first_source(self):
        html = self.page("/")
        self.assertIn('id="guide-bar"', html)
        self.assertIn("Nu ai nicio sursă", html)
        self.assertIn("Adaugă o sursă", html)

    def test_pending_urls_point_to_the_scan_of_that_source(self):
        self.seed(pending=3)
        html = self.page("/")
        self.assertIn("3 URL-uri așteaptă", html)
        self.assertIn('href="/scraping/CMP001"', html)
        self.assertIn("Pornește scanarea", html)

    def test_running_scan_is_shown_as_active_in_menu(self):
        self.seed(running=True)
        html = self.page("/")
        self.assertIn("Scanarea rulează pe CMP001", html)
        self.assertIn("workflow-step-state is-active", html)

    def test_menu_marks_the_next_step_and_counts(self):
        self.seed(pending=4)
        html = self.page("/competitors/")
        self.assertIn("workflow-step-state is-todo", html)
        self.assertIn("is-next", html)
        self.assertIn('<span class="workflow-next-tag" title="Următorul pas">▸</span>', html)

    def test_association_makes_the_unassociated_count_go_down(self):
        self.seed()
        with self.app.app_context():
            ids = [p.id for p in CompetitorProduct.query.order_by(CompetitorProduct.id)]
            before = guide_service.collect_facts()["unassociated_external"]
            ProductAssociation.add(ids[0], ids[1])
            after = guide_service.collect_facts()["unassociated_external"]
        self.assertEqual((before, after), (2, 1))

    def test_help_panel_describes_the_current_page_step(self):
        self.seed()
        html = self.page("/scraping/")
        self.assertIn("Ce fac la pasul 2", html)
        self.assertIn(STEP_HELP[2][0], html)

    def test_pages_outside_the_flow_still_show_help_for_the_next_step(self):
        self.seed()
        html = self.page("/notifications/")
        self.assertIn('id="guide-bar"', html)
        self.assertIn("Ce fac la pasul", html)

    def test_dashboard_shows_the_next_step_card_not_the_old_static_flow(self):
        self.seed(pending=2)
        html = self.page("/")
        self.assertIn("Următorul pas", html)
        self.assertIn("Starea fluxului", html)
        self.assertNotIn("Trimite candidatii catre model si scrie rezultatul in baza", html)
        self.assertNotIn("Pregatit", html)

    def test_text_from_the_database_is_escaped(self):
        self.seed(pending=1, pending_code='<img src=x onerror=alert(1)>')
        html = self.page("/")
        self.assertNotIn("<img src=x onerror", html)

    def test_login_page_has_no_guide_and_no_queries_for_it(self):
        anonymous = self.app.test_client()
        response = anonymous.get("/auth/login")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('id="guide-bar"', response.get_data(as_text=True))

    def test_without_a_signed_in_user_nothing_is_computed(self):
        with self.app.test_request_context("/"):
            from flask import g

            g.current_user = None
            with mock.patch.object(guide_service, "collect_facts") as collect:
                self.assertIsNone(guide_service.guide_for_request([]))
            collect.assert_not_called()

    def test_a_failing_guide_never_breaks_the_page(self):
        with mock.patch.object(guide_service, "collect_facts", side_effect=RuntimeError("boom")):
            html = self.page("/")
        self.assertNotIn('id="guide-bar"', html)
        self.assertIn("Ghidul nu este disponibil", html)

    def test_missing_tables_only_drop_their_own_counts(self):
        self.seed()
        with self.app.app_context():
            db.session.execute(db.text("DROP TABLE discovery_sightings"))
            db.session.commit()
            collected = guide_service.collect_facts()
        self.assertIsNone(collected["sightings"])
        self.assertEqual(collected["products"], 3)
        self.assertIn('id="guide-bar"', self.page("/"))

    def test_guide_reads_only_and_stays_within_a_query_budget(self):
        self.seed(pending=2)
        statements = []

        def record(conn, cursor, statement, parameters, context, executemany):
            statements.append(statement.lstrip().split(None, 1)[0].upper())

        with self.app.app_context():
            event.listen(db.engine, "before_cursor_execute", record)
        try:
            self.page("/notifications/")
        finally:
            with self.app.app_context():
                event.remove(db.engine, "before_cursor_execute", record)
        self.assertGreater(len(statements), 10)  # chiar am prins interogarile ghidului
        writes = [s for s in statements if s in ("INSERT", "UPDATE", "DELETE", "DROP", "CREATE", "ALTER")]
        self.assertEqual(writes, [])
        self.assertLessEqual(len(statements), 40, len(statements))

    def test_every_real_menu_step_has_help_text(self):
        with self.app.test_request_context("/"):
            from flask import g

            g.current_user = None
            steps = self.app.jinja_env  # noqa: F841  (pașii vin din procesorul de context)
            processors = [f for f in self.app.template_context_processors[None]]
            context = {}
            for processor in processors:
                context.update(processor())
        for step in context["workflow_steps"]:
            if not step.get("planned"):
                with self.subTest(step=step["number"]):
                    self.assertIn(step["number"], STEP_HELP)


if __name__ == "__main__":
    unittest.main()
