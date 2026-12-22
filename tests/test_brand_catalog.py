"""Etapa E1a: dicționarul de branduri, categoriile proprii și matricea (date sintetice, bază in-memory)."""
import os
import tempfile
import unittest

from app import create_app
from app.extensions import db
from app.models.catalog import Brand, BrandAlias, BrandCategory, OwnCategory, OwnProductCategory
from app.models.competitor import Competitor
from app.models.competitor_product import CompetitorProduct
from app.models.user import User
from app.services import brand_catalog_service as catalog
from tests.test_security_data import TestConfig


class BrandNormalizationTests(unittest.TestCase):
    def test_canonical_brand(self):
        self.assertEqual(catalog.canonical_brand("  Ibo  Polonia "), "IBO POLONIA")
        self.assertEqual(catalog.canonical_brand("Speroni S.p.A."), "SPERONI")
        self.assertEqual(catalog.canonical_brand("Grundfos GmbH"), "GRUNDFOS")
        self.assertEqual(catalog.canonical_brand("Ștăger"), "STAGER")
        self.assertEqual(catalog.canonical_brand("AL-KO"), "AL-KO")
        self.assertIsNone(catalog.canonical_brand("N/A"))
        self.assertIsNone(catalog.canonical_brand("  "))
        self.assertIsNone(catalog.canonical_brand(None))

    def test_match_score(self):
        self.assertEqual(catalog.brand_match_score("IBO", "IBO"), 1.0)
        self.assertGreaterEqual(catalog.brand_match_score("ALKO", "AL-KO"), 0.92)
        self.assertGreaterEqual(catalog.brand_match_score("IPRO PROFESSIONAL IBO POLONIA", "IBO"), 0.92)
        self.assertLess(catalog.brand_match_score("MAGAZINULDEPOMPE", "WILO"), 0.92)
        # nume scurte: nu se propun prin „conținere”
        self.assertLess(catalog.brand_match_score("SA POMPE", "SA"), 0.92)

    def test_split_category_path(self):
        self.assertEqual(catalog.split_category_path("Pompe >  Submersibile > "), ["Pompe", "Submersibile"])
        self.assertEqual(catalog.split_category_path(""), [])


class _CatalogDbCase(unittest.TestCase):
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
        db.session.add_all([
            Competitor(internal_code="OWN1", source_url="https://propriu.test", source_host="propriu.test",
                       display_name="Propriu", source_type="own"),
            Competitor(internal_code="CMP1", source_url="https://alt.test", source_host="alt.test",
                       display_name="Alt site", source_type="competitor"),
        ])
        self._seq = 0
        own = [
            ("IBO", "Pompe > Submersibile"), ("IBO", "Pompe > Submersibile"), ("IBO", "Hidrofoare"),
            ("Ibo Polonia", "Pompe > Submersibile"), ("Speroni S.p.A.", "Pompe > Suprafață"),
            ("Stager", None),
        ]
        for brand, category in own:
            self._product("OWN1", brand, category)
        for brand in ("IBO", "Pompe IBO", "ALT-SITE", "Speroni"):
            self._product("CMP1", brand, "Ceva > Altceva")
        db.session.commit()

    def tearDown(self):
        db.session.remove()
        self.ctx.pop()

    def _product(self, code, brand, category):
        self._seq += 1
        product = CompetitorProduct(cod_competitor=code, sku=f"SKU{self._seq}", title=f"Produs {self._seq}",
                                    brand=brand, categorie=category)
        db.session.add(product)
        return product

    @staticmethod
    def _pairs():
        return {
            (pair.brand.name, pair.category.path): (pair.n_own, pair.status, pair.origin)
            for pair in BrandCategory.query.all()
        }


class RebuildCatalogTests(_CatalogDbCase):
    def test_rebuild_builds_dictionary_categories_and_matrix(self):
        stats = catalog.rebuild_catalog()

        self.assertEqual(sorted(b.name for b in Brand.query.all()), ["IBO", "SPERONI", "STAGER"])
        aliases = {a.alias: (a.brand.name, a.status) for a in BrandAlias.query.all()}
        self.assertEqual(aliases["IBO POLONIA"], ("IBO", "propus"))
        self.assertEqual(aliases["POMPE IBO"], ("IBO", "propus"))
        self.assertNotIn("ALT-SITE", aliases)  # extern nerezolvat: nu devine brand
        self.assertEqual(stats.external_unresolved, 1)

        self.assertEqual(
            sorted(c.path for c in OwnCategory.query.all()),
            ["Hidrofoare", "Pompe", "Pompe > Submersibile", "Pompe > Suprafață"],
        )
        leaf = OwnCategory.query.filter_by(path="Pompe > Submersibile").one()
        self.assertEqual(leaf.parent_id, OwnCategory.query.filter_by(path="Pompe").one().id)
        self.assertEqual(OwnProductCategory.query.count(), 5)  # produsul fără categorie nu are legătură

        # IBO POLONIA încă nu e confirmat, deci nu contează la IBO
        self.assertEqual(self._pairs(), {
            ("IBO", "Pompe > Submersibile"): (2, "activ", "auto"),
            ("IBO", "Hidrofoare"): (1, "activ", "auto"),
            ("SPERONI", "Pompe > Suprafață"): (1, "activ", "auto"),
        })

    def test_rebuild_is_idempotent(self):
        catalog.rebuild_catalog()
        first = (self._pairs(), BrandAlias.query.count(), OwnProductCategory.query.count())
        stats = catalog.rebuild_catalog()
        self.assertEqual((self._pairs(), BrandAlias.query.count(), OwnProductCategory.query.count()), first)
        self.assertEqual((stats.brands_created, stats.aliases_proposed, stats.pairs_created), (0, 0, 0))

    def test_confirmed_alias_counts_in_matrix(self):
        catalog.rebuild_catalog()
        alias = BrandAlias.query.filter_by(alias="IBO POLONIA").one()
        catalog.set_alias_status(alias.id, "confirmat")
        catalog.rebuild_catalog()
        self.assertEqual(self._pairs()[("IBO", "Pompe > Submersibile")][0], 3)

    def test_rejected_own_variant_becomes_own_brand(self):
        catalog.rebuild_catalog()
        alias = BrandAlias.query.filter_by(alias="IBO POLONIA").one()
        catalog.set_alias_status(alias.id, "respins")
        catalog.rebuild_catalog()
        self.assertIn("IBO POLONIA", [b.name for b in Brand.query.all()])
        self.assertEqual(self._pairs()[("IBO POLONIA", "Pompe > Submersibile")], (1, "activ", "auto"))

    def test_manual_and_excluded_pairs_survive_rebuild(self):
        catalog.rebuild_catalog()
        speroni = Brand.query.filter_by(name="SPERONI").one()
        hidrofoare = OwnCategory.query.filter_by(path="Hidrofoare").one()
        catalog.add_manual_pair(speroni.id, hidrofoare.id)
        ibo_pair = BrandCategory.query.join(OwnCategory).filter(OwnCategory.path == "Hidrofoare",
                                                                BrandCategory.brand_id != speroni.id).one()
        catalog.set_pair_status(ibo_pair.id, "exclus")

        # produsul IBO din Hidrofoare dispare: perechea exclusă rămâne, cu n_own = 0
        CompetitorProduct.query.filter_by(cod_competitor="OWN1", categorie="Hidrofoare").delete()
        db.session.commit()
        catalog.rebuild_catalog()
        pairs = self._pairs()
        self.assertEqual(pairs[("SPERONI", "Hidrofoare")], (0, "activ", "manual"))
        self.assertEqual(pairs[("IBO", "Hidrofoare")], (0, "exclus", "auto"))

    def test_auto_pair_removed_when_products_disappear(self):
        catalog.rebuild_catalog()
        CompetitorProduct.query.filter_by(cod_competitor="OWN1", categorie="Pompe > Suprafață").delete()
        db.session.commit()
        stats = catalog.rebuild_catalog()
        self.assertNotIn(("SPERONI", "Pompe > Suprafață"), self._pairs())
        self.assertEqual(stats.pairs_removed, 1)

    def test_changed_category_moves_scan_link(self):
        catalog.rebuild_catalog()
        product = CompetitorProduct.query.filter_by(cod_competitor="OWN1", categorie="Hidrofoare").one()
        product.categorie = "Pompe > Suprafață"
        db.session.commit()
        catalog.rebuild_catalog()
        paths = [db.session.get(OwnCategory, link.category_id).path
                 for link in OwnProductCategory.query.filter_by(product_id=product.id)]
        self.assertEqual(paths, ["Pompe > Suprafață"])

    def test_merge_and_link(self):
        catalog.rebuild_catalog()
        ibo, stager = Brand.query.filter_by(name="IBO").one(), Brand.query.filter_by(name="STAGER").one()
        catalog.link_alias("alt-site", ibo.id)
        self.assertEqual(BrandAlias.query.filter_by(alias="ALT-SITE").one().status, "confirmat")

        catalog.merge_brands(stager.id, ibo.id)
        self.assertIsNone(Brand.query.filter_by(name="STAGER").first())
        self.assertEqual(BrandAlias.query.filter_by(alias="STAGER").one().brand_id, ibo.id)

    def test_invalid_decisions_are_refused(self):
        catalog.rebuild_catalog()
        ibo = Brand.query.filter_by(name="IBO").one()
        self_alias = BrandAlias.query.filter_by(alias="IBO").one()
        with self.assertRaises(catalog.CatalogError):
            catalog.set_alias_status(self_alias.id, "respins")
        with self.assertRaises(catalog.CatalogError):
            catalog.set_alias_status(self_alias.id, "altceva")
        with self.assertRaises(catalog.CatalogError):
            catalog.merge_brands(ibo.id, ibo.id)
        with self.assertRaises(catalog.CatalogError):
            catalog.link_alias("SPERONI", ibo.id)  # brand propriu, nu alias
        with self.assertRaises(catalog.CatalogError):
            catalog.add_manual_pair(ibo.id, 9999)

    def test_deleting_own_product_cascades_links(self):
        catalog.rebuild_catalog()
        product = CompetitorProduct.query.filter_by(cod_competitor="OWN1", categorie="Hidrofoare").one()
        db.session.delete(product)
        db.session.commit()
        self.assertEqual(OwnProductCategory.query.filter_by(product_id=product.id).count(), 0)


class SourceBrandRepairTests(_CatalogDbCase):
    """B1 pe produse salvate: sursa proprie are „SPERONI” peste tot, deși titlurile spun altceva."""

    def setUp(self):
        super().setUp()
        CompetitorProduct.query.delete()
        titles = ["Pompa IBO SWQ"] * 8 + ["Pompa STAGER X"] * 2 + ["Pompa Speroni CAM"] * 3 + ["Pompa"] * 1
        for title in titles:
            product = self._product("OWN1", "SPERONI", "Pompe")
            product.title = title
        for _ in range(3):
            self._product("CMP1", "IBO", "Pompe")
        product = self._product("CMP1", "Alt Site", "Pompe")
        product.title = "Pompa STAGER Y"
        db.session.commit()
        catalog.rebuild_catalog()

    def test_title_proposals_then_repair_then_rebuild(self):
        data = catalog.catalog_overview()
        self.assertEqual([row["variant"] for row in data["title_proposals"]], ["IBO"])
        speroni = next(row for row in data["brands"] if row["brand"].name == "SPERONI")
        self.assertEqual((speroni["own_products"], speroni["own_in_titles"]), (14, 3))

        # fără IBO și STAGER în dicționar nu există dovada valorii fixe: nu se schimbă nimic
        self.assertEqual(catalog.plan_source_brands("OWN1").changes, [])

        catalog.add_brand("IBO")
        catalog.add_brand("stager")
        with self.assertRaises(catalog.CatalogError):
            catalog.add_brand("Ibo")
        plan = catalog.apply_source_brands("OWN1")
        self.assertTrue(plan.fixed_value)
        brands = sorted((p.brand or "-") for p in CompetitorProduct.query.filter_by(cod_competitor="OWN1"))
        self.assertEqual(brands, ["-"] + ["IBO"] * 8 + ["SPERONI"] * 3 + ["STAGER"] * 2)

        catalog.rebuild_catalog()
        self.assertEqual({k: v[0] for k, v in self._pairs().items()},
                         {("IBO", "Pompe"): 8, ("SPERONI", "Pompe"): 3, ("STAGER", "Pompe"): 2})
        self.assertEqual(catalog.apply_source_brands("OWN1").changes, [])  # a doua aplicare nu mai schimbă

    def test_site_name_brand_fixed_by_job_repair(self):
        from app.services.web_scraping_service import repair_job_brands

        catalog.add_brand("STAGER")
        competitor = Competitor.query.filter_by(internal_code="CMP1").one()
        competitor.source_host = "altsite.test"
        db.session.commit()
        ids = [p.id for p in CompetitorProduct.query.filter_by(cod_competitor="CMP1", brand="Alt Site")]
        self.assertEqual(repair_job_brands("CMP1", ids), 1)
        self.assertEqual(db.session.get(CompetitorProduct, ids[0]).brand, "STAGER")
        self.assertEqual(repair_job_brands("CMP1", []), 0)


class CatalogRoutesTests(_CatalogDbCase):
    def setUp(self):
        super().setUp()
        for name, role in (("admin1", "admin"), ("operator1", "operator")):
            user = User(username=name, role=role, is_active=True)
            user.set_password("synthetic-password")
            db.session.add(user)
        db.session.commit()
        self.ids = {u.username: u.id for u in User.query.all()}

    def _client(self, username):
        client = self.app.test_client()
        with client.session_transaction() as sess:
            sess["user_id"] = self.ids[username]
        return client

    def test_page_and_rebuild(self):
        client = self._client("admin1")
        html = client.get("/catalog/brands").get_data(as_text=True)
        self.assertIn("Branduri și categorii", html)
        self.assertIn("Matricea e goală", html)

        response = client.post("/catalog/rebuild")
        self.assertEqual(response.status_code, 302)
        html = client.get("/catalog/brands").get_data(as_text=True)
        self.assertIn("Pompe &gt; Submersibile", html)
        self.assertIn("IBO POLONIA", html)
        self.assertIn("ALT-SITE", html)

    def test_brand_add_and_source_repair_routes(self):
        client = self._client("admin1")
        client.post("/catalog/rebuild")
        self.assertEqual(client.post("/catalog/brands/add", data={"name": "Wilo"}).status_code, 302)
        self.assertIsNotNone(Brand.query.filter_by(name="WILO").first())
        response = client.post("/catalog/sources/OWN1/brands")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.headers["Location"].endswith("#verificare-brand"))
        html = client.get("/catalog/brands").get_data(as_text=True)
        self.assertIn("Verificarea brandului pe surse", html)

    def test_operator_can_view_but_not_change(self):
        client = self._client("operator1")
        self.assertEqual(client.get("/catalog/brands").status_code, 200)
        self.assertEqual(client.post("/catalog/rebuild").status_code, 403)


if __name__ == "__main__":
    unittest.main()
