"""Etapa E2: auditul de sursă și paginile-țintă (date sintetice, bază in-memory, fără rețea)."""
import os
import tempfile
import unittest

from flask import g

from app import create_app
from app.extensions import db
from app.models.catalog import OwnCategory
from app.models.competitor import Competitor
from app.models.competitor_product import CompetitorProduct
from app.models.discovery import CategoryTargetPage, SourceAudit
from app.models.user import User
from app.services import source_audit_service as audits
from app.services.brand_catalog_service import CatalogError
from tests.test_security_data import TestConfig


class CategoryUrlTests(unittest.TestCase):
    def test_category_like_urls(self):
        self.assertTrue(audits.is_category_like_url("https://s.ro/product-category/pompe/"))
        self.assertTrue(audits.is_category_like_url("https://s.ro/categorie/pompe"))
        self.assertTrue(audits.is_category_like_url("https://s.ro/c/pompe"))
        self.assertFalse(audits.is_category_like_url("https://s.ro/produs/pompa-ibo-4sd"))
        self.assertFalse(audits.is_category_like_url("https://s.ro/pompe-categoria-a/x"))
        self.assertFalse(audits.is_category_like_url(None))


class SourceAuditTests(unittest.TestCase):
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
        self.ctx = self.app.app_context()
        self.ctx.push()
        db.drop_all()
        db.create_all()
        self.own = Competitor(internal_code="OWN1", source_url="https://propriu.test", source_host="propriu.test",
                              display_name="Propriu", source_type="own")
        self.good = Competitor(internal_code="CMP1", source_url="https://pompe-bune.ro", source_host="pompe-bune.ro",
                               display_name="pompe-bune.ro", source_type="competitor")
        self.bad = Competitor(internal_code="CMP2", source_url="https://magazinuldepompe.ro",
                              source_host="magazinuldepompe.ro", display_name="magazinuldepompe.ro",
                              source_type="competitor")
        self.third = Competitor(internal_code="CMP3", source_url="https://alt.ro", source_host="alt.ro",
                                display_name="alt.ro", source_type="competitor")
        db.session.add_all([self.own, self.good, self.bad, self.third])
        for i in range(10):
            db.session.add(CompetitorProduct(cod_competitor="CMP1", sku=f"G{i}", title=f"Pompa WILO {i}", pret=100 + i,
                                             brand="WILO", url=f"https://pompe-bune.ro/produs/p{i}"))
            db.session.add(CompetitorProduct(cod_competitor="CMP2", sku=f"B{i}", title=f"Pompe {i}",
                                             brand="MAGAZINUL DE POMPE",
                                             url=f"https://magazinuldepompe.ro/categorie/c{i}"))
        self.category = OwnCategory(path="Pompe > Submersibile", name="Submersibile", depth=2)
        db.session.add(self.category)
        db.session.commit()
        for name, role in (("admin1", "admin"), ("operator1", "operator")):
            user = User(username=name, role=role, is_active=True)
            user.set_password("synthetic-password")
            db.session.add(user)
        db.session.commit()

    def tearDown(self):
        db.session.remove()
        self.ctx.pop()

    def _client(self, username):
        client = self.app.test_client()
        with client.session_transaction() as sess:
            sess["user_id"] = User.query.filter_by(username=username).one().id
        return client

    def test_indicators_from_scanned_products(self):
        good = audits.source_indicators(self.good)
        self.assertEqual((good.total, good.with_price, good.with_brand), (10, 1.0, 1.0))
        self.assertTrue(good.brand_ok and good.product_pages_ok)
        bad = audits.source_indicators(self.bad)
        self.assertEqual(bad.brand_site_name_hits, 10)
        self.assertEqual(bad.category_like_urls, 1.0)
        self.assertFalse(bad.brand_ok or bad.product_pages_ok)
        self.assertEqual(audits.source_indicators(self.third).total, 0)

    def test_approval_rules_and_latest_audit_wins(self):
        with self.assertRaises(CatalogError):
            audits.record_audit(self.bad.id, "aprobat", brand_ok=False, product_pages_ok=True)
        with self.assertRaises(CatalogError):
            audits.record_audit(self.good.id, "aprobat", True, True, robots_respected=False)
        with self.assertRaises(CatalogError):
            audits.record_audit(self.own.id, "aprobat", True, True)
        with self.assertRaises(CatalogError):
            audits.record_audit(self.good.id, "aprobat", True, True, delay_seconds="repede")

        audits.record_audit(self.good.id, "aprobat", True, True, structured_data="Product, brand", delay_seconds="2.5",
                            max_requests_per_run="200", audited_by="admin1")
        self.assertEqual(audits.approved_competitor_ids(), {self.good.id})
        audits.record_audit(self.good.id, "de corectat", True, False, notes="tema s-a schimbat")
        self.assertEqual(audits.approved_competitor_ids(), set())
        self.assertEqual(SourceAudit.query.filter_by(competitor_id=self.good.id).count(), 2)

        audits.record_audit(self.good.id, "aprobat", True, True)
        self.good.is_active = False
        db.session.commit()
        self.assertEqual(audits.approved_competitor_ids(), set())  # sursele inactive nu intră

    def test_target_pages_validation_and_coverage(self):
        with self.assertRaises(CatalogError):
            audits.add_target_page(self.category.id, self.good.id, "https://alt-site.ro/categorie/pompe/")
        with self.assertRaises(CatalogError):
            audits.add_target_page(self.category.id, self.good.id, "ftp://pompe-bune.ro/x")
        with self.assertRaises(CatalogError):
            audits.add_target_page(self.category.id, self.own.id, "https://propriu.test/c/x")
        with self.assertRaises(CatalogError):
            audits.add_target_page(None, self.good.id, "https://pompe-bune.ro/c/x")

        page1 = audits.add_target_page(self.category.id, self.good.id, "https://www.pompe-bune.ro/categorie/sub/")
        with self.assertRaises(CatalogError):
            audits.add_target_page(self.category.id, self.good.id, "https://www.pompe-bune.ro/categorie/sub/")
        page2 = audits.add_target_page(self.category.id, self.third.id, "https://shop.alt.ro/brand/wilo/", kind="brand")

        audits.record_audit(self.good.id, "aprobat", True, True)
        self.assertEqual([p.id for p in audits.active_target_pages()], [page1.id])

        coverage = audits.category_coverage(CategoryTargetPage.query.all(), audits.approved_competitor_ids())
        self.assertEqual(len(coverage), 1)
        self.assertFalse(coverage[0]["ready"])
        audits.record_audit(self.third.id, "aprobat", True, True)
        coverage = audits.category_coverage(CategoryTargetPage.query.all(), audits.approved_competitor_ids())
        self.assertTrue(coverage[0]["ready"])

        audits.set_target_active(page2.id, False)
        self.assertEqual([p.id for p in audits.active_target_pages(self.category.id)], [page1.id])
        audits.delete_target_page(page1.id)
        self.assertEqual(audits.active_target_pages(), [])

    def test_routes(self):
        admin = self._client("admin1")
        html = admin.get("/catalog/sources").get_data(as_text=True)
        self.assertIn("Auditul surselor externe", html)
        self.assertIn("numele site-ului ca brand: 10", html)
        self.assertNotIn("sursa-%d\"" % self.own.id, html)

        response = admin.post(f"/catalog/sources/{self.good.id}/audit",
                              data={"status": "aprobat", "brand_ok": "1", "product_pages_ok": "1",
                                    "robots_respected": "1"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(SourceAudit.query.one().audited_by, "admin1")
        admin.post("/catalog/targets/add", data={"category_id": self.category.id, "competitor_id": self.good.id,
                                                 "url": "https://pompe-bune.ro/categorie/sub/", "kind": "categorie"})
        self.assertEqual(CategoryTargetPage.query.count(), 1)

        # contextul aplicației e comun testului: utilizatorul memorat în `g` se golește între clienți
        g.pop("current_user", None)
        operator = self._client("operator1")
        self.assertEqual(operator.get("/catalog/sources").status_code, 200)
        self.assertEqual(operator.post(f"/catalog/sources/{self.good.id}/audit", data={"status": "aprobat"}).status_code,
                         403)


if __name__ == "__main__":
    unittest.main()
