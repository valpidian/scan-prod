"""Potrivirea produselor din aceeași familie, cu coduri de articol diferite (ex. contoare Noark Ex9EM)."""
import unittest
from types import SimpleNamespace

from app.services.matching_service import score_pair
from app.services.scoring_engine import score_pair_with_rules


def product(sku, title, brand="NOARK", pk=1):
    return SimpleNamespace(id=pk, sku=sku, title=title, brand=brand, categorie=None, descriere=None, pret=None)


RULES = [SimpleNamespace(rule_type=t, weight=w, is_active=True, get_params=dict)
         for t, w in (("sku_in_title", 0.85), ("model_match", 0.80), ("brand_bonus", 0.10))]
OURS = product("EX9EM-3P-4M-80A-1T-107285", "Contor energie NOARK Ex9EM 3P 4M 80A 1T")


class ArticleCodeTests(unittest.TestCase):
    def test_other_article_of_the_same_family_is_capped(self):
        other = product("107282", "Contor de energie 45 A Ex9EM 1P - Noark - 107282")
        for score in (score_pair_with_rules(OURS, other, RULES)[0], score_pair(OURS, other).score):
            self.assertEqual(score, 0.50)

    def test_same_article_keeps_a_high_score(self):
        same = product("107285", "Contor de energie 80 A Ex9EM 3P - Noark - 107285")
        self.assertGreaterEqual(score_pair_with_rules(OURS, same, RULES)[0], 0.9)

    def test_internal_shop_codes_are_not_compared(self):
        # Codul magazinului nu apare în titlu și marca poate coincide: nu e dovadă că e alt produs.
        shop = product("458712", "Contor energie Noark Ex9EM 3P 80A")
        self.assertGreater(score_pair_with_rules(OURS, shop, RULES)[0], 0.8)
        other_brand = product("107282", "Contor Ex9EM 107282", brand="ALT")
        self.assertGreater(score_pair_with_rules(OURS, other_brand, RULES)[0], 0.7)


if __name__ == "__main__":
    unittest.main()
