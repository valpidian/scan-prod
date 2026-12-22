"""Etapa B1: brandul corect la scanare și corecția după scanare (date sintetice, fără rețea)."""
import json
import unittest
from unittest import mock

from app.services import web_scraping_service
from app.services.brand_resolution_service import (
    BrandContext,
    TitleBrandLookup,
    is_site_name,
    plan_brand_repair,
    resolve_brand,
    site_name_keys,
    title_contains_brand,
)

LOOKUP = TitleBrandLookup({
    "IBO": "IBO", "IBO POLONIA": "IBO", "SPERONI": "SPERONI", "STAGER": "STAGER", "WILO": "WILO", "AL-KO": "AL-KO",
})


class SiteNameTests(unittest.TestCase):
    def test_keys_from_host_and_display_name(self):
        self.assertEqual(site_name_keys("www.magazinuldepompe.ro", "magazinuldepompe.ro"), {"MAGAZINULDEPOMPE"})
        self.assertEqual(site_name_keys("x.ro", None), set())  # prea scurt pentru o decizie

    def test_site_name_detection(self):
        keys = site_name_keys("magazinuldepompe.ro", "Magazinul de Pompe")
        self.assertTrue(is_site_name("MAGAZINUL DE POMPE", keys))
        self.assertTrue(is_site_name("magazinuldepompe.ro", keys))
        self.assertFalse(is_site_name("WILO", keys))
        # brandul conținut în numele site-ului nu e numele site-ului
        self.assertFalse(is_site_name("GRUNDFOS", site_name_keys("grundfos-pompe.ro")))
        self.assertFalse(is_site_name("IBO", site_name_keys("ibo-pompa.ro")))


class TitleLookupTests(unittest.TestCase):
    def test_whole_words_and_longest_alias(self):
        self.assertEqual(LOOKUP.find("Pompa submersibila IBO 4SD 8-25"), "IBO")
        self.assertEqual(LOOKUP.find("Pompa IBO Polonia SWQ"), "IBO")
        self.assertEqual(LOOKUP.find("Motocoasa AL-KO 4000"), "AL-KO")
        self.assertIsNone(LOOKUP.find("Pompa IBOX 4000"))
        self.assertIsNone(TitleBrandLookup().find("Pompa IBO"))
        self.assertTrue(title_contains_brand("Pompa Speroni CAM 100", "SPERONI"))

    def test_known_brand_is_not_rejected_as_site_name(self):
        context = BrandContext(site_keys=site_name_keys("speroni.ro"), lookup=LOOKUP)
        self.assertEqual(resolve_brand("Speroni", None, "Pompa CAM", context), ("Speroni", "date-structurate"))
        self.assertEqual(resolve_brand("Speroni", None, "Pompa CAM", BrandContext(site_keys=context.site_keys)),
                         (None, None))


class ResolveBrandTests(unittest.TestCase):
    def setUp(self):
        self.context = BrandContext(site_keys=site_name_keys("magazinuldepompe.ro"), lookup=LOOKUP)

    def test_order_structured_title_selector(self):
        self.assertEqual(resolve_brand("Wilo", "Altceva", "Pompa IBO", self.context), ("Wilo", "date-structurate"))
        self.assertEqual(resolve_brand(None, "Altceva", "Pompa IBO", self.context), ("IBO", "titlu"))
        self.assertEqual(resolve_brand(None, "  Grundfos ", "Pompa", self.context), ("Grundfos", "selector"))
        self.assertEqual(resolve_brand(None, "N/A", "Pompa", self.context), (None, None))

    def test_site_name_is_skipped(self):
        self.assertEqual(resolve_brand("MAGAZINUL DE POMPE", None, "Pompa WILO Star", self.context), ("WILO", "titlu"))
        self.assertEqual(resolve_brand(None, "Magazinul de pompe", "Pompa", self.context), (None, None))


class RepairPlanTests(unittest.TestCase):
    @staticmethod
    def _rows(brand, titles):
        return [(i + 1, brand, title) for i, title in enumerate(titles)]

    def test_fixed_value_replaced_with_title_brand(self):
        titles = ["Pompa IBO SWQ"] * 10 + ["Pompa STAGER X"] * 2 + ["Pompa Speroni CAM"] * 6 + ["Pompa fara nume"] * 2
        plan = plan_brand_repair(self._rows("SPERONI", titles), BrandContext(lookup=LOOKUP))
        self.assertTrue(plan.fixed_value)
        new_values = [new for _, _, new in plan.changes]
        self.assertEqual((new_values.count("IBO"), new_values.count("STAGER"), new_values.count(None)), (10, 2, 2))
        self.assertEqual(plan.cleared, 2)
        self.assertEqual(len(plan.changes), 14)  # cele 6 SPERONI din titlu rămân

    def test_single_brand_site_without_brand_in_titles_is_left_alone(self):
        plan = plan_brand_repair(self._rows("IBO", ["Pompa submersibila 4SD"] * 20), BrandContext(lookup=LOOKUP))
        self.assertFalse(plan.fixed_value)
        self.assertEqual(plan.changes, [])

    def test_without_dictionary_nothing_is_cleared(self):
        titles = ["Pompa IBO SWQ"] * 15 + ["Pompa Speroni"] * 5
        plan = plan_brand_repair(self._rows("SPERONI", titles), BrandContext())
        self.assertFalse(plan.fixed_value)
        self.assertEqual(plan.changes, [])

    def test_site_name_and_empty_brand(self):
        context = BrandContext(site_keys=site_name_keys("magazinuldepompe.ro"), lookup=LOOKUP)
        rows = [(1, "MAGAZINUL DE POMPE", "Pompa WILO Star"), (2, "MAGAZINUL DE POMPE", "Pompa"),
                (3, None, "Pompa IBO 4SD"), (4, "", "Pompa"), (5, "WILO", "Pompa WILO")]
        plan = plan_brand_repair(rows, context)
        self.assertEqual(plan.site_name_hits, 2)
        self.assertEqual(plan.changes, [(1, "MAGAZINUL DE POMPE", "WILO"), (2, "MAGAZINUL DE POMPE", None),
                                        (3, None, "IBO")])


class _FakeResponse:
    def __init__(self, text):
        self.text = text
        self.status_code = 200
        self.url = "https://magazinuldepompe.ro/p/1"


def _product_html(brand_json):
    data = {"@context": "https://schema.org", "@type": "Product", "name": "Pompa WILO Star RS 25/6"}
    if brand_json is not None:
        data["brand"] = brand_json
    return (f'<html><head><script type="application/ld+json">{json.dumps(data)}</script></head>'
            '<body><h1>Pompa WILO Star RS 25/6</h1><span class="brand">Magazinul de pompe</span></body></html>')


class ScrapeBrandTests(unittest.TestCase):
    def _scrape(self, html, selectors, context):
        with mock.patch.object(web_scraping_service, "_get_with_retry", return_value=(_FakeResponse(html), 5, None)):
            return web_scraping_service.scrape_product_page("https://magazinuldepompe.ro/p/1", selectors,
                                                            brand_context=context)

    def test_site_name_in_jsonld_and_selector_falls_back_to_title(self):
        context = BrandContext(site_keys=site_name_keys("magazinuldepompe.ro"), lookup=LOOKUP)
        result = self._scrape(_product_html({"@type": "Brand", "name": "Magazinul de Pompe"}),
                              {"title": "h1", "brand": "span.brand"}, context)
        self.assertEqual((result["brand"], result["brand_sursa"]), ("WILO", "titlu"))

    def test_structured_brand_object_and_url_values(self):
        context = BrandContext()
        result = self._scrape(_product_html([{"@type": "Brand", "name": "Wilo"}]), {"title": "h1"}, context)
        self.assertEqual((result["brand"], result["brand_sursa"]), ("Wilo", "date-structurate"))
        result = self._scrape(_product_html("https://example.test/brand/wilo"), {"title": "h1"}, context)
        self.assertEqual((result["brand"], result["brand_sursa"]), (None, None))

    def test_without_context_selector_still_works(self):
        result = self._scrape(_product_html(None).replace("Magazinul de pompe", "Wilo"),
                              {"title": "h1", "brand": "span.brand"}, None)
        self.assertEqual((result["brand"], result["brand_sursa"]), ("Wilo", "selector"))


if __name__ == "__main__":
    unittest.main()
