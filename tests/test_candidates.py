"""Etapele E4–E5: consolidarea în candidați, filtrele R1–R4 și revizuirea (date sintetice, in-memory)."""
import os
import tempfile
import unittest
from datetime import datetime

from flask import g

from app import create_app
from app.extensions import db
from app.models.catalog import Brand, BrandAlias, BrandCategory, OwnCategory
from app.models.competitor import Competitor
from app.models.competitor_product import CompetitorProduct
from app.models.discovery import DiscoveredCandidate, DiscoverySighting
from app.models.user import User
from app.services import candidate_service as candidates
from app.services import source_audit_service as audits
from app.services.brand_catalog_service import CatalogError
from app.services.candidate_service import SightingView, candidate_key, group_sightings
from tests.test_security_data import TestConfig


class GroupingTests(unittest.TestCase):
    def test_keys_and_same_site_rule(self):
        views = [
            SightingView(1, site=1, title="Pompa IBO SWQ 2200", gtin="5901234123457"),
            SightingView(2, site=2, title="Alt titlu complet", gtin="5901234123457"),
            SightingView(3, site=1, title="Pompa IBO 4SD 8-25", model_code="4SD825"),
            SightingView(4, site=2, title="Pompa submersibila IBO 4SD 8-25", model_code="4SD825"),
            SightingView(5, site=3, title="Cablu prelungitor", model_code="4SD825"),
            SightingView(6, site=1, title="Pompa A", mpn="M-1"),
            SightingView(7, site=1, title="Pompa A bis", mpn="M1"),
        ]
        groups = [sorted(s.id for s in g) for g in group_sightings(views)]
        self.assertIn([1, 2], groups)  # K1: GTIN, chiar cu titluri diferite
        self.assertIn([3, 4], groups)  # K3: cod de model + titlu asemănător
        self.assertIn([5], groups)  # același cod, titlu diferit
        self.assertIn([6], groups)
        self.assertIn([7], groups)  # același site: nu se unesc

    def test_candidate_key_priority(self):
        self.assertEqual(candidate_key([SightingView(1, 1, "x", gtin="G", mpn="M")]), ("gtin", "G"))
        self.assertEqual(candidate_key([SightingView(1, 1, "x", mpn="a-1", model_code="Z")]), ("mpn", "A1"))
        self.assertEqual(candidate_key([SightingView(1, 1, "x", model_code="Z9")]), ("model", "Z9"))
        self.assertEqual(candidate_key([SightingView(5, 1, "x", product_id=42)]), ("produs", "42"))
        self.assertEqual(candidate_key([SightingView(1, 1, "x", gtin="A"), SightingView(2, 2, "x", gtin="B")]),
                         ("produs", "1"))


class ConsolidationTests(unittest.TestCase):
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
        self.sites = [Competitor(internal_code=f"CMP{i}", source_url=f"https://site{i}.ro", source_host=f"site{i}.ro",
                                 display_name=f"site{i}.ro", source_type="competitor") for i in (1, 2, 3)]
        self.category = OwnCategory(path="Pompe > Submersibile", name="Submersibile", depth=2)
        self.ibo = Brand(name="IBO")
        db.session.add_all([self.own, *self.sites, self.category, self.ibo])
        db.session.flush()
        db.session.add_all([
            BrandAlias(alias="IBO", brand_id=self.ibo.id, status="confirmat", origin="auto"),
            BrandCategory(brand_id=self.ibo.id, category_id=self.category.id, n_own=2, status="activ", origin="auto"),
            CompetitorProduct(cod_competitor="OWN1", sku="4SD825", title="Pompa IBO 4SD 8-25", brand="IBO"),
            CompetitorProduct(cod_competitor="OWN1", sku="FY-1100", title="Pompa de drenaj IBO Fury", brand="IBO"),
        ])
        db.session.commit()
        for site in self.sites:
            audits.record_audit(site.id, "aprobat", True, True)
            audits.add_target_page(self.category.id, site.id, f"https://{site.source_host}/categorie/sub/")
        self._sightings = 0
        # A: SWQ2200 pe două site-uri → propus
        self._sighting(0, "Pompa submersibila IBO SWQ 2200", "SWQ2200", price=1000)
        self._sighting(1, "Pompa submersibila IBO SWQ-2200", "SWQ2200", price=1200)
        # B: 4SD825 e la noi → existent
        self._sighting(0, "Pompa IBO 4SD 8-25 cu cablu", "4SD825")
        self._sighting(1, "Pompa IBO 4SD 8-25", "4SD825")
        # C: doar pe un site → sub prag
        self._sighting(2, "Pompa IBO X100 automata", "X100")
        # D: GTIN-uri diferite, același MPN → conflict
        self._sighting(0, "Pompa IBO WQ 15", None, mpn="WQ15", gtin="5901234123457")
        self._sighting(1, "Pompa IBO WQ 15", None, mpn="WQ-15", gtin="4006381333931")
        # E: seamănă cu produsul propriu FY-1100 → posibil existent
        self._sighting(2, "Pompa IBO Fury B", None, sku="FY1100B")
        db.session.commit()

    def tearDown(self):
        db.session.remove()
        self.ctx.pop()

    def _sighting(self, site_index, title, model_code, price=None, mpn=None, gtin=None, sku=None):
        self._sightings += 1
        site = self.sites[site_index]
        product = CompetitorProduct(cod_competitor=site.internal_code, sku=sku or f"S{self._sightings}", title=title,
                                    brand="IBO", pret=price, url=f"https://{site.source_host}/p/{self._sightings}")
        db.session.add(product)
        db.session.flush()
        db.session.add(DiscoverySighting(product_id=product.id, competitor_id=site.id, category_id=self.category.id,
                                         brand_id=self.ibo.id, model_code=model_code, mpn=mpn, gtin=gtin,
                                         last_seen_at=datetime(2026, 12, 20)))

    def _by_title(self):
        return {c.title: c for c in DiscoveredCandidate.query.all()}

    def test_consolidation_statuses(self):
        stats = candidates.consolidate()
        self.assertEqual((stats.sightings, stats.candidates), (8, 5))
        found = {(c.key_type, c.key_value): c for c in DiscoveredCandidate.query.all()}
        a = found[("model", "SWQ2200")]
        self.assertEqual((a.auto_status, a.usage, a.sites_in_category), ("propus", 2, 3))
        self.assertEqual((a.price_min, a.price_median, a.price_max), (1000, 1100, 1200))
        b = found[("model", "4SD825")]
        self.assertEqual((b.auto_status, b.own_product.sku), ("existent", "4SD825"))
        self.assertEqual(found[("model", "X100")].auto_status, "sub prag")
        conflict = next(c for c in found.values() if c.auto_status == "conflict")
        self.assertEqual(conflict.usage, 2)
        maybe = next(c for c in found.values() if c.auto_status == "posibil existent")
        self.assertEqual(maybe.own_product.sku, "FY-1100")
        self.assertEqual((stats.proposed, stats.existing, stats.below_threshold, stats.conflicts,
                          stats.maybe_existing), (1, 1, 1, 1, 1))

    def test_unapproved_site_does_not_count(self):
        audits.record_audit(self.sites[1].id, "de corectat", True, False)
        candidates.consolidate()
        a = next(c for c in DiscoveredCandidate.query.all() if c.key_value == "SWQ2200")
        self.assertEqual((a.usage, a.auto_status, a.sites_in_category), (1, "sub prag", 2))

    def test_decisions_survive_reconsolidation(self):
        candidates.consolidate()
        ids = {c.key_value: c.id for c in DiscoveredCandidate.query.all()}
        self.assertEqual(candidates.decide([ids["SWQ2200"], ids["X100"]], "aprobat", user="admin1"), 1)  # sub prag: nu
        self.assertEqual(candidates.decide([ids["4SD825"]], "respins", "deja la noi"), 1)
        maybe = next(c for c in DiscoveredCandidate.query.all() if c.auto_status == "posibil existent")
        candidates.decide([maybe.id], "amanat")
        with self.assertRaises(CatalogError):
            candidates.decide([], "aprobat")
        with self.assertRaises(CatalogError):
            candidates.decide([ids["X100"]], "altceva")

        candidates.consolidate()
        after = {c.id: c for c in DiscoveredCandidate.query.all()}
        self.assertEqual(set(after), set(ids.values()) | {maybe.id})  # aceleași rânduri, fără duplicate
        self.assertEqual((after[ids["SWQ2200"]].status, after[ids["SWQ2200"]].decided_by), ("aprobat", "admin1"))
        self.assertEqual(after[ids["4SD825"]].status, "respins")
        self.assertEqual(after[maybe.id].status, "posibil existent")  # amânatul revine

        candidates.reopen(ids["SWQ2200"])
        self.assertEqual(db.session.get(DiscoveredCandidate, ids["SWQ2200"]).status, "propus")

    def test_rejected_candidate_kept_when_sightings_disappear(self):
        candidates.consolidate()
        x100 = next(c for c in DiscoveredCandidate.query.all() if c.key_value == "X100")
        candidates.decide([x100.id], "respins")
        DiscoverySighting.query.filter_by(model_code="X100").delete()
        db.session.commit()
        stats = candidates.consolidate()
        self.assertEqual(db.session.get(DiscoveredCandidate, x100.id).status, "respins")
        self.assertEqual(stats.removed, 0)

    def test_review_list_order_and_filters(self):
        candidates.consolidate()
        reviewable = candidates.review_list()
        self.assertEqual([c.auto_status for c in reviewable], ["propus", "posibil existent"])  # uzanța întâi
        self.assertEqual(len(candidates.review_list("toate")), 5)
        self.assertEqual(candidates.status_counts()["de revizuit"], 2)

    def test_routes(self):
        user = User(username="admin1", role="admin", is_active=True)
        user.set_password("synthetic-password")
        db.session.add(user)
        db.session.commit()
        g.pop("current_user", None)
        client = self.app.test_client()
        with client.session_transaction() as sess:
            sess["user_id"] = user.id
        self.assertEqual(client.post("/catalog/candidates/rebuild").status_code, 302)
        html = client.get("/catalog/review").get_data(as_text=True)
        self.assertIn("Pompa submersibila IBO SWQ", html)
        self.assertIn("Pompa de drenaj IBO Fury", html)  # produsul propriu alăturat
        a = next(c for c in DiscoveredCandidate.query.all() if c.key_value == "SWQ2200")
        response = client.post("/catalog/review/decide", data={"candidate_ids": [a.id], "decision": "aprobat",
                                                              "back": "https://evil.example/"})
        self.assertTrue(response.headers["Location"].endswith("/catalog/review"))
        self.assertEqual(db.session.get(DiscoveredCandidate, a.id).decision, "aprobat")
        self.assertIn("aprobat: 1", client.get("/catalog/discovery").get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
