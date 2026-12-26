"""Pagina „Activitate” și indicatorul de procese active: date sintetice, bază temporară, fără rețea."""
import os
import tempfile
import unittest
from datetime import datetime, timedelta

from bs4 import BeautifulSoup

from app import create_app
from app.extensions import db
from app.models.competitor import Competitor
from app.models.scraping_job import ScrapingJob
from app.models.scraping_log import ScrapingLog
from app.models.scraping_url import ScrapingUrl
from app.models.user import User
from app.services import activity_service
from tests.test_security_data import TestConfig


class ActivityTests(unittest.TestCase):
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
            user = User(username="act-user", role="operator", is_active=True)
            user.set_password("synthetic-Pass-1")
            db.session.add(user)
            db.session.add(Competitor(internal_code="CMP001", display_name="Sursa de test", source_type="competitor",
                                   source_url="https://example.test", source_host="example.test"))
            db.session.commit()
            self.user_id = user.id
        self.anonymous = self.app.test_client()
        self.client = self.app.test_client()
        with self.client.session_transaction() as session:
            session["user_id"] = self.user_id

    def _running_job(self, processed=30, total=100, errors=3, idle_seconds=5, age_seconds=600):
        now = datetime.utcnow()
        db.session.add(ScrapingJob(job_id="J1", competitor_code="CMP001", status="running",
                                   started_at=now - timedelta(seconds=age_seconds)))
        db.session.add(ScrapingLog(competitor_code="CMP001", job_id="J1", status="start",
                                   message=f"Job pornit: {total} URL-uri | delay=1s",
                                   created_at=now - timedelta(seconds=age_seconds)))
        for index in range(processed):
            status = "error" if index < errors else "ok"
            at = now - timedelta(seconds=idle_seconds) if index == processed - 1 else now - timedelta(seconds=age_seconds - index)
            db.session.add(ScrapingLog(competitor_code="CMP001", job_id="J1", status=status, message="x", created_at=at))
        db.session.commit()

    def test_nothing_running_gives_an_empty_state(self):
        with self.app.app_context():
            self.assertEqual(activity_service.active_processes(), [])
            self.assertEqual(activity_service.active_count(), {"active": 0, "stuck": 0})
        page = self.client.get("/activity/")
        self.assertEqual(page.status_code, 200)
        self.assertIn("Nimic nu rulează", page.get_data(as_text=True))

    def test_running_scan_shows_progress_speed_and_remaining_time(self):
        with self.app.app_context():
            self._running_job()
            (item,) = activity_service.active_processes()
        self.assertEqual((item["processed"], item["total"], item["percent"], item["errors"]), (30, 100, 30, 3))
        self.assertEqual(item["label"], "Sursa de test")
        self.assertFalse(item["stuck"])
        self.assertAlmostEqual(item["rate_per_min"], 3.0, places=1)
        self.assertTrue(70 * 60 / 3 - 120 < item["eta"] < 70 * 60 / 3 + 120)

    def test_a_job_with_no_log_for_minutes_is_flagged_as_possibly_stuck(self):
        with self.app.app_context():
            self._running_job(idle_seconds=activity_service.STUCK_SECONDS + 60)
            self.assertEqual(activity_service.active_count(), {"active": 1, "stuck": 1})
            self.assertTrue(activity_service.active_processes()[0]["stuck"])

    def test_finished_jobs_are_listed_as_recent_not_active(self):
        with self.app.app_context():
            now = datetime.utcnow()
            db.session.add(ScrapingJob(job_id="J2", competitor_code="CMP001", status="done", total=50, inserted=40,
                                       updated=10, errors=2, started_at=now - timedelta(hours=1),
                                       finished_at=now - timedelta(minutes=30)))
            db.session.commit()
            self.assertEqual(activity_service.active_processes(), [])
            (row,) = activity_service.recent_processes()
        self.assertEqual((row["status"], row["errors"], row["duration"]), ("done", 2, 1800))
        self.assertIn("40 noi", row["summary"])

    def test_json_endpoints_need_login_and_carry_stop_and_open_links(self):
        for url in ("/activity/", "/activity/data", "/activity/count"):
            self.assertNotEqual(self.anonymous.get(url).status_code, 200, url)
        with self.app.app_context():
            self._running_job()
        data = self.client.get("/activity/data").get_json()
        self.assertEqual(len(data["active"]), 1)
        self.assertEqual(data["active"][0]["stop_url"], "/scraping/CMP001/stop")
        self.assertEqual(data["active"][0]["url"], "/scraping/CMP001")
        self.assertEqual(self.client.get("/activity/count").get_json(), {"active": 1, "stuck": 0})

    def test_every_page_has_the_activity_indicator_with_the_running_count(self):
        with self.app.app_context():
            self._running_job()
        soup = BeautifulSoup(self.client.get("/").get_data(as_text=True), "html.parser")
        pills = soup.select("[data-activity-pill]")
        self.assertEqual(len(pills), 2)  # desktop + telefon
        self.assertTrue(all("is-live" in pill["class"] for pill in pills))
        self.assertIn("1 în curs", soup.select_one(".activity-pill-text").get_text())

    def test_attention_list_points_to_pending_work(self):
        with self.app.app_context():
            db.session.add(ScrapingUrl(competitor_code="CMP001", url="https://example.test/a", status="pending"))
            db.session.commit()
            items = activity_service.attention_items()
        self.assertTrue(any("așteaptă scanarea" in item["text"] for item in items), items)


if __name__ == "__main__":
    unittest.main()
