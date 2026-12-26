"""Scanarea doar a imaginilor: selecția produselor fără imagine, pornirea jobului și că nu schimbă prețul.

Date sintetice, bază temporară; paginile de produs sunt simulate (nicio cerere de rețea).
"""
import time
import unittest
from unittest import mock

from app.extensions import db
from app.models.competitor_product import CompetitorProduct
from app.models.scraping_config import ScrapingConfig
from app.models.scraping_job import ScrapingJob
from app.models.scraping_url import ScrapingUrl
from app.services import activity_service
from app.services.web_scraping_service import scrape_image_only
from tests.test_scrape_store import ScrapeTestBase


class FakeResponse:
    def __init__(self, text):
        self.text = text


HTML_WITH_IMAGE = '<html><head><meta property="og:image" content="https://cdn.example/p.jpg"></head><body>x</body></html>'
HTML_NO_IMAGE = "<html><body>fara imagine</body></html>"


class ImageOnlyTests(ScrapeTestBase):
    def seed(self):
        with self.app.app_context():
            db.session.add(ScrapingConfig(competitor_code="CMP001", sel_title="h1", delay=0.0, randomize_delay=False))
            products = []
            for index, image in enumerate((None, "", "https://cdn.example/has.jpg", None)):
                product = CompetitorProduct(cod_competitor="CMP001", sku=f"S{index}", title=f"Produs {index}", pret=10.0,
                                            image_url=image, url=f"https://one.example/p/{index}")
                db.session.add(product)
                products.append(product)
            db.session.flush()
            for index, product in enumerate(products):
                db.session.add(ScrapingUrl(competitor_code="CMP001", url=f"https://one.example/p/{index}",
                                           status="scraped", product_id=product.id))
            db.session.commit()

    def test_only_scanned_products_without_image_are_selected(self):
        self.seed()
        with self.app.app_context():
            from app.routes.scraping import _missing_image_query

            urls = [u.url for u in _missing_image_query("CMP001").order_by(ScrapingUrl.id)]
        self.assertEqual(urls, ["https://one.example/p/0", "https://one.example/p/1", "https://one.example/p/3"])

    def test_scrape_image_only_reads_only_the_image(self):
        with mock.patch("app.services.web_scraping_service._get_with_retry",
                        return_value=(FakeResponse(HTML_WITH_IMAGE), 10, None)):
            result = scrape_image_only("https://one.example/p/0", {})
        self.assertEqual(result["imagine"], "https://cdn.example/p.jpg")
        self.assertEqual(set(result), {"url", "error", "duration_ms", "imagine"})
        with mock.patch("app.services.web_scraping_service._get_with_retry", return_value=(None, 5, "404 Not Found")):
            self.assertEqual(scrape_image_only("https://one.example/x", {})["error"], "404 Not Found")

    def test_start_refuses_when_nothing_is_missing_and_marks_mode(self):
        response = self.client.post("/scraping/CMP001/start", json={"mode": "images"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("deja imagine", response.get_json()["error"])

    def test_job_saves_images_and_leaves_price_and_url_state_alone(self):
        self.seed()
        pages = {"https://one.example/p/0": HTML_WITH_IMAGE, "https://one.example/p/1": HTML_NO_IMAGE,
                 "https://one.example/p/3": HTML_WITH_IMAGE}

        def fake_get(url, **kwargs):
            return FakeResponse(pages[url]), 5, None

        with mock.patch("app.services.web_scraping_service._get_with_retry", side_effect=fake_get), \
                mock.patch("app.services.web_scraping_service.make_session", return_value=object()):
            response = self.client.post("/scraping/CMP001/start", json={"mode": "images"})
            self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
            for _ in range(100):
                with self.app.app_context():
                    job = ScrapingJob.query.filter_by(competitor_code="CMP001").first()
                    finished = job.status != "running"
                if finished:
                    break
                time.sleep(0.1)
        with self.app.app_context():
            job = ScrapingJob.query.filter_by(competitor_code="CMP001").first()
            self.assertEqual((job.mode, job.status, job.total, job.updated, job.errors), ("images", "done", 3, 2, 0))
            images = {p.sku: p.image_url for p in CompetitorProduct.query.order_by(CompetitorProduct.sku)}
            self.assertEqual(images["S0"], "https://cdn.example/p.jpg")
            self.assertEqual(images["S3"], "https://cdn.example/p.jpg")
            self.assertFalse(images["S1"])
            self.assertEqual(images["S2"], "https://cdn.example/has.jpg")
            self.assertEqual({p.pret for p in CompetitorProduct.query}, {10.0})
            self.assertEqual({u.status for u in ScrapingUrl.query}, {"scraped"})
            row = [s for s in activity_service.sources_overview() if s["code"] == "CMP001"][0]
            self.assertEqual((row["products"], row["with_image"], row["images_missing"]), (4, 3, 1))
            self.assertEqual(activity_service.recent_processes()[0]["label"], "One · imagini")


    def test_mcp_start_forwards_images_mode_only_when_asked(self):
        from app.services.mcp import tools

        sent = []

        class Ctx:
            class client:  # noqa: N801
                @staticmethod
                def request(method, path, **kwargs):
                    sent.append((method, path, kwargs["json"]))
                    return {"status": 200, "json": {"ok": True}}

        with self.app.app_context():
            tools.start_scraping_job({"code": "CMP001", "mode": "images"}, Ctx)
            tools.start_scraping_job({"code": "CMP001"}, Ctx)
        self.assertEqual(sent[0][2].get("mode"), "images")
        self.assertNotIn("mode", sent[1][2])

    def test_image_job_does_not_count_as_last_scan_in_source_health(self):
        from datetime import datetime, timedelta
        from app.services.scrape_health_service import source_health

        with self.app.app_context():
            db.session.add(ScrapingJob(job_id="full1", competitor_code="CMP001", status="done", mode="full",
                                       started_at=datetime.utcnow() - timedelta(days=3)))
            db.session.add(ScrapingJob(job_id="img1", competitor_code="CMP001", status="done", mode="images",
                                       started_at=datetime.utcnow()))
            db.session.commit()
            health = source_health(["CMP001"])["CMP001"]
            self.assertLess(datetime.utcnow() - health["last_job_at"], timedelta(days=4))
            self.assertGreater(datetime.utcnow() - health["last_job_at"], timedelta(days=2))


    def test_bot_verification_page_is_an_error_not_a_missing_image(self):
        from app.services.web_scraping_service import BOT_CHALLENGE_ERROR, _get_with_retry

        class Resp:
            status_code = 200

            def __init__(self, text):
                self.text = text

            def raise_for_status(self):
                return None

        class Session:
            def __init__(self, text):
                self.text = text

            def get(self, url, **kwargs):
                return Resp(self.text)

        blocked = _get_with_retry("https://one.example/p/0", session=Session("<html><title>Bot Verification</title></html>"))
        self.assertEqual((blocked[0], blocked[2]), (None, BOT_CHALLENGE_ERROR))
        normal = _get_with_retry("https://one.example/p/0", session=Session(HTML_NO_IMAGE))
        self.assertIsNotNone(normal[0])
        self.assertIsNone(normal[2])


if __name__ == "__main__":
    unittest.main()
