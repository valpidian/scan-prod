"""Salvarea scanărilor (preț păstrat, alertă, SKU stabil), sănătatea pe sursă și erorile fără detalii interne.

Date sintetice, bază SQLite temporară; scanarea de pagină este înlocuită, deci nu există cereri de rețea.
"""
import os
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from unittest import mock

from app import create_app
from app.extensions import db
from app.models.competitor import Competitor
from app.models.competitor_product import CompetitorProduct
from app.models.notification import Notification
from app.models.price_history import PriceHistory
from app.models.scraping_config import ScrapingConfig
from app.models.scraping_job import ScrapingJob
from app.models.scraping_log import ScrapingLog
from app.models.scraping_url import ScrapingUrl
from app.models.user import User
from app.routes import scraping as scraping_routes
from app.services.scrape_health_service import STALE_DAYS, source_health
from app.services.scrape_store_service import fallback_sku, store_scrape_result
from tests.test_security_data import TestConfig

SECRET = "SECRET-INTERNAL-DETAIL /srv/app/private.py"


class ScrapeTestBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.TemporaryDirectory()
        root = cls.temp_dir.name

        class Config(TestConfig):
            SQLALCHEMY_DATABASE_URI = f"sqlite:///{root}/scrape.db"
            UPLOAD_FOLDER = os.path.join(root, "uploads")
            EXPORT_FOLDER = os.path.join(root, "exports")
            LOG_FOLDER = os.path.join(root, "logs")
            APP_LOG_FILE = os.path.join(root, "logs", "app.log")
            ACCESS_LOG_FILE = os.path.join(root, "logs", "access.log")
            ERROR_LOG_FILE = os.path.join(root, "logs", "error.log")
            AUDIT_LOG_FILE = os.path.join(root, "logs", "audit.log")

        cls.app = create_app(Config)

    @classmethod
    def tearDownClass(cls):
        with cls.app.app_context():
            db.session.remove()
            db.drop_all()
            db.engine.dispose()
        cls.temp_dir.cleanup()

    def setUp(self):
        scraping_routes._jobs.clear()
        with self.app.app_context():
            db.session.remove()
            db.drop_all()
            db.create_all()
            user = User(username="scrape-admin", role="admin", is_active=True)
            user.set_password("synthetic-Pass-1")
            db.session.add(user)
            db.session.add(Competitor(internal_code="CMP001", source_url="https://one.example/",
                                      source_host="one.example", display_name="One", source_type="competitor"))
            db.session.commit()
            self.user_id = user.id
        self.client = self.app.test_client()
        with self.client.session_transaction() as session:
            session["user_id"] = self.user_id

    def add_url(self, path="p/1", status="pending"):
        with self.app.app_context():
            url = ScrapingUrl(competitor_code="CMP001", url=f"https://one.example/{path}", status=status)
            db.session.add(url)
            db.session.commit()
            return url.id


def page(title="Pompa IBO", pret=100.0, sku="IBO-1", **extra):
    return {"title": title, "pret": pret, "sku": sku, "brand": "IBO", "descriere": None, "categorie": None, **extra}


class StoreTests(ScrapeTestBase):
    def store(self, url_id, result):
        with self.app.app_context():
            url = db.session.get(ScrapingUrl, url_id)
            info = store_scrape_result("CMP001", url, result, datetime(2026, 12, 20))
            info["product_id"] = info["product"].id
            info["price"] = info["product"].pret
            del info["product"]
            return info

    def history(self):
        with self.app.app_context():
            return [(h.product_id, h.pret, h.sursa) for h in PriceHistory.query.order_by(PriceHistory.id)]

    def notifications(self):
        with self.app.app_context():
            return [n.title for n in Notification.query.all()]

    def test_new_product_is_inserted_and_url_is_linked(self):
        url_id = self.add_url()
        info = self.store(url_id, page())
        self.assertEqual((info["action"], info["price"]), ("inserat", 100.0))
        with self.app.app_context():
            url = db.session.get(ScrapingUrl, url_id)
            self.assertEqual((url.status, url.product_id), ("scraped", info["product_id"]))
            self.assertIsNotNone(url.scraped_at)

    def test_a_page_without_price_keeps_the_known_price(self):
        first = self.add_url("p/1")
        info = self.store(first, page(pret=100.0))
        second = self.add_url("p/1b")
        again = self.store(second, page(title="Pompa IBO (stoc epuizat)", pret=None))
        self.assertEqual(again["action"], "actualizat")
        self.assertEqual(again["price"], 100.0)
        self.assertEqual(again["kept_price"], 100.0)
        self.assertTrue(again["price_missing"])
        self.assertEqual(self.history(), [])
        with self.app.app_context():
            product = db.session.get(CompetitorProduct, info["product_id"])
            self.assertEqual((product.pret, product.title), (100.0, "Pompa IBO (stoc epuizat)"))

    def test_price_change_is_recorded_and_unchanged_price_is_not(self):
        info = self.store(self.add_url("a"), page(pret=100.0))
        self.store(self.add_url("b"), page(pret=100.0))
        self.assertEqual(self.history(), [])
        changed = self.store(self.add_url("c"), page(pret=90.0))
        self.assertTrue(changed["price_changed"])
        self.assertEqual(self.history(), [(info["product_id"], 90.0, "scraping")])

    def test_alert_fires_only_on_a_change_that_reaches_the_threshold(self):
        info = self.store(self.add_url("a"), page(pret=100.0))
        with self.app.app_context():
            db.session.get(CompetitorProduct, info["product_id"]).pret_alerta = 85.0
            db.session.commit()
        above = self.store(self.add_url("b"), page(pret=90.0))
        self.assertFalse(above["alerted"])
        self.assertEqual(self.notifications(), [])
        same = self.store(self.add_url("c"), page(pret=90.0))
        self.assertFalse(same["alerted"])
        missing = self.store(self.add_url("d"), page(pret=None))
        self.assertFalse(missing["alerted"])
        below = self.store(self.add_url("e"), page(pret=80.0))
        self.assertTrue(below["alerted"])
        self.assertEqual(self.notifications(), ["Alerta pret"])
        again = self.store(self.add_url("f"), page(pret=80.0))  # acelasi pret, deja sub prag: fara alerta noua
        self.assertFalse(again["alerted"])
        self.assertEqual(self.notifications(), ["Alerta pret"])

    def test_fallback_sku_is_stable_per_url_and_not_per_position(self):
        first = self.add_url("x")
        second = self.add_url("y")
        a = self.store(first, page(sku="", title="Produs X"))
        b = self.store(second, page(sku="", title="Produs Y"))
        self.assertNotEqual(a["product_id"], b["product_id"])
        # Aceeași scanare repetată în altă ordine nu amestecă produsele.
        b2 = self.store(second, page(sku="", title="Produs Y", pret=5.0))
        a2 = self.store(first, page(sku="", title="Produs X", pret=7.0))
        self.assertEqual((a2["product_id"], b2["product_id"]), (a["product_id"], b["product_id"]))
        with self.app.app_context():
            self.assertEqual(db.session.get(CompetitorProduct, a["product_id"]).sku, fallback_sku("CMP001", first))

    def test_a_previous_error_message_is_cleared_on_success(self):
        url_id = self.add_url(status="error")
        with self.app.app_context():
            db.session.get(ScrapingUrl, url_id).error_msg = "HTTP 500"
            db.session.commit()
        self.store(url_id, page())
        with self.app.app_context():
            self.assertIsNone(db.session.get(ScrapingUrl, url_id).error_msg)


class HealthTests(ScrapeTestBase):
    def test_metrics_are_grouped_per_source(self):
        now = datetime(2026, 12, 22, 12, 0)
        old = now - timedelta(days=STALE_DAYS + 1)
        with self.app.app_context():
            db.session.add(Competitor(internal_code="CMP002", source_url="https://two.example/",
                                      source_host="two.example", display_name="Two", source_type="competitor"))
            db.session.add_all([
                CompetitorProduct(cod_competitor="CMP001", sku="1", title="a", pret=1.0, imported_at=now),
                CompetitorProduct(cod_competitor="CMP001", sku="2", title="b", pret=None, imported_at=old),
                CompetitorProduct(cod_competitor="CMP001", sku="3", title="c", pret=3.0, imported_at=None),
                CompetitorProduct(cod_competitor="CMP002", sku="1", title="d", pret=4.0, imported_at=now),
                ScrapingUrl(competitor_code="CMP001", url="u1", status="error"),
                ScrapingUrl(competitor_code="CMP001", url="u2", status="pending"),
                ScrapingUrl(competitor_code="CMP001", url="u3", status="scraped"),
                ScrapingJob(job_id="j1", competitor_code="CMP001", status="done", started_at=now,
                            finished_at=now),
            ])
            db.session.commit()
            health = source_health(["CMP001", "CMP002", "CMP003"], now=now)
        one = health["CMP001"]
        self.assertEqual((one["products"], one["no_price"], one["stale"]), (3, 1, 2))
        self.assertEqual((one["urls"], one["url_errors"], one["url_pending"]), (3, 1, 1))
        self.assertEqual((one["last_job_status"], one["last_job_at"]), ("done", now))
        self.assertEqual(health["CMP002"]["products"], 1)
        self.assertEqual(health["CMP003"]["products"], 0)
        self.assertEqual(health["CMP003"]["warnings"], [])
        self.assertEqual(len(one["warnings"]), 3)

    def test_warnings_only_above_thresholds(self):
        now = datetime(2026, 12, 22)
        with self.app.app_context():
            db.session.add_all([CompetitorProduct(cod_competitor="CMP001", sku=str(i), title="t", pret=1.0,
                                                  imported_at=now) for i in range(10)])
            db.session.commit()
            self.assertEqual(source_health(["CMP001"], now=now)["CMP001"]["warnings"], [])

    def test_no_codes_means_no_queries(self):
        with self.app.app_context():
            self.assertEqual(source_health([]), {})

    def test_index_page_shows_health_and_stays_flat_in_queries(self):
        from sqlalchemy import event

        def count_for(extra):
            with self.app.app_context():
                for index in range(extra):
                    db.session.add(Competitor(internal_code=f"X{index:03d}", source_url=f"https://x{index}.example/",
                                              source_host=f"x{index}.example", display_name=f"X{index}",
                                              source_type="competitor"))
                db.session.commit()
            statements = []

            def record(conn, cursor, statement, parameters, context, executemany):
                if "scraping_urls" in statement or "competitor_products" in statement or "scraping_jobs" in statement:
                    statements.append(statement)

            with self.app.app_context():
                event.listen(db.engine, "before_cursor_execute", record)
            try:
                response = self.client.get("/scraping/")
            finally:
                with self.app.app_context():
                    event.remove(db.engine, "before_cursor_execute", record)
            self.assertEqual(response.status_code, 200)
            return len(statements), response.get_data(as_text=True)

        few, html = count_for(0)
        self.assertIn("Stare scanare", html)
        many, _ = count_for(6)
        # numărul de interogări pe tabelele de scanare crește doar prin cele câte una pe sursă din pagina existentă
        self.assertLessEqual(many - few, 6 + 2)


class JobTests(ScrapeTestBase):
    def run_job(self, scan):
        with mock.patch("app.services.web_scraping_service.scrape_product_page", side_effect=scan):
            response = self.client.post("/scraping/CMP001/start", json={})
            self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
            deadline = time.time() + 20
            while time.time() < deadline:
                status = self.client.get("/scraping/CMP001/status").get_json()
                if status["status"] != "running":
                    return status
                time.sleep(0.1)
        self.fail("jobul nu s-a terminat")

    def configure(self):
        with self.app.app_context():
            db.session.add(ScrapingConfig(competitor_code="CMP001", sel_title="h1", delay=0.01, randomize_delay=False,
                                          max_retries=0))
            db.session.commit()

    def reset_urls(self):
        with self.app.app_context():
            for url in ScrapingUrl.query.all():
                url.status = "pending"
            db.session.commit()

    def test_job_keeps_price_when_a_page_loses_it_and_alerts_on_a_drop(self):
        self.configure()
        self.add_url("p/1")
        first = self.run_job(lambda url, *a, **k: page(pret=100.0, duration_ms=1))
        self.assertEqual(first["status"], "done")
        with self.app.app_context():
            product = CompetitorProduct.query.one()
            product.pret_alerta = 90.0
            db.session.commit()
        self.reset_urls()
        self.run_job(lambda url, *a, **k: page(pret=80.0, duration_ms=1))
        with self.app.app_context():
            self.assertEqual(CompetitorProduct.query.one().pret, 80.0)
            self.assertEqual([n.title for n in Notification.query.filter_by(title="Alerta pret")], ["Alerta pret"])
        self.reset_urls()
        self.run_job(lambda url, *a, **k: page(title="Pompa IBO", pret=None, duration_ms=1))
        with self.app.app_context():
            self.assertEqual(CompetitorProduct.query.one().pret, 80.0)
            self.assertEqual(PriceHistory.query.count(), 1)
            messages = [log.message for log in ScrapingLog.query.all()]
        self.assertTrue(any("pastrat 80.00 lei" in (m or "") for m in messages), messages)

    def test_job_stops_after_too_many_errors_in_a_row(self):
        self.configure()
        for number in range(6):
            self.add_url(f"p/{number}")
        failed = page(title=None, error="HTTP 403 Forbidden", duration_ms=1)
        with mock.patch.object(scraping_routes, "MAX_CONSECUTIVE_ERRORS", 3):
            status = self.run_job(lambda url, *a, **k: failed)
        self.assertEqual(status["status"], "error")
        self.assertIn("Oprit de siguranță", status["error"])
        with self.app.app_context():
            states = [u.status for u in ScrapingUrl.query.order_by(ScrapingUrl.id)]
        self.assertEqual(states, ["error"] * 3 + ["pending"] * 3)

    def test_missing_pages_do_not_stop_the_job(self):
        self.configure()
        for number in range(5):
            self.add_url(f"p/{number}")
        gone = page(title=None, error="404 Pagina nu mai există", duration_ms=1)
        with mock.patch.object(scraping_routes, "MAX_CONSECUTIVE_ERRORS", 3):
            status = self.run_job(lambda url, *a, **k: gone)
        self.assertEqual(status["status"], "done")
        self.assertEqual(status["stats"]["errors"], 5)

    def test_job_does_not_keep_all_urls_in_the_session(self):
        self.configure()
        ids = [self.add_url(f"p/{number}") for number in range(30)]
        loaded = []

        def scrape(url, *a, **k):
            loaded.append(len(db.session.identity_map))
            if len(loaded) == 1:  # un URL șters în timpul job-ului este sărit
                db.session.execute(db.delete(ScrapingUrl).where(ScrapingUrl.id == ids[-1]))
                db.session.commit()
            return page(sku=f"IBO-{len(loaded)}")

        status = self.run_job(scrape)
        self.assertEqual(status["status"], "done")
        self.assertEqual(status["stats"]["inserted"], 29)
        self.assertLess(max(loaded), 10)

    def test_a_crash_shows_only_the_error_type_everywhere(self):
        self.configure()
        self.add_url("p/1")

        def boom(*args, **kwargs):
            raise RuntimeError(SECRET)

        status = self.run_job(boom)
        self.assertEqual(status["status"], "error")
        self.assertIn("RuntimeError", status["error"])
        self.assertNotIn("SECRET", str(status))
        with self.app.app_context():
            blob = " ".join((log.message or "") for log in ScrapingLog.query.all())
            blob += " ".join((n.message or "") for n in Notification.query.all())
        self.assertNotIn("SECRET", blob)
        self.assertNotIn("/srv/app", blob)

    def test_sitemap_and_selector_discovery_errors_do_not_leak_the_message(self):
        with mock.patch("app.services.web_scraping_service.fetch_sitemap_urls", side_effect=RuntimeError(SECRET)):
            response = self.client.post("/scraping/CMP001/analyze-sitemap", json={"sitemap_url": "https://one.example/s.xml"})
        self.assertEqual(response.status_code, 422)
        self.assertNotIn("SECRET", response.get_data(as_text=True))
        with mock.patch("app.services.web_scraping_service.auto_discover_selectors", side_effect=RuntimeError(SECRET)):
            response = self.client.post("/scraping/CMP001/discover", json={"url": "https://one.example/p"})
        self.assertEqual(response.status_code, 500)
        self.assertNotIn("SECRET", response.get_data(as_text=True))

    def test_routes_never_format_raw_exceptions_into_responses(self):
        source = open(scraping_routes.__file__, encoding="utf-8").read()
        for needle in ("str(exc)", "{exc}", "str(_import_err)", "{_import_err}"):
            self.assertNotIn(needle, source, needle)

    def test_two_jobs_started_in_the_same_second_get_distinct_ids(self):
        self.configure()
        self.add_url("p/1")
        frozen = datetime(2026, 12, 22, 10, 0, 0)
        ids = []
        for _ in range(2):
            with mock.patch.object(scraping_routes, "datetime") as fake:
                fake.utcnow.return_value = frozen
                self.run_job(lambda url, *a, **k: page(duration_ms=1))
            ids.append(self.client.get("/scraping/CMP001/status").get_json())
            self.reset_urls()
            scraping_routes._jobs.clear()
        with self.app.app_context():
            job_ids = [job.job_id for job in ScrapingJob.query.all()]
        self.assertEqual(len(job_ids), 2)
        self.assertEqual(len(set(job_ids)), 2)
        self.assertTrue(all(job_id.startswith("20261222_100000_") for job_id in job_ids), job_ids)

    def test_dead_duplicate_job_runner_is_gone(self):
        from app.services import web_scraping_service

        self.assertFalse(hasattr(web_scraping_service, "run_scraping_job"))


if __name__ == "__main__":
    unittest.main()
