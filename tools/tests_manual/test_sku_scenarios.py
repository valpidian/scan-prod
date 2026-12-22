"""
Scenarii interne pentru validarea regulilor SKU/titlu/descriere.

Ruleaza cu:
  python tools/tests_manual/test_sku_scenarios.py
"""
from dataclasses import dataclass
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.services.matching_service import normalize_sku
from app.services.scoring_engine import score_pair_with_rules


@dataclass
class ProductStub:
    id: int
    sku: str
    title: str
    descriere: str = ""
    brand: str = ""
    pret: float = 0.0


@dataclass
class RuleStub:
    rule_type: str
    weight: float
    is_active: bool = True

    def get_params(self):
        return {}


def _rules():
    # Focus pe regulile SKU pentru scenarii interne.
    return [
        RuleStub("sku_exact", 1.00),
        RuleStub("sku_partial", 0.85),
        RuleStub("sku_in_title", 0.80),
    ]


def _assert(condition, message):
    if not condition:
        raise AssertionError(message)


def run():
    rules = _rules()

    # 1) SKU cu separatori diferiti => echivalent
    src = ProductStub(1, "20-40-etd", "Produs sursa")
    cnd = ProductStub(2, "20 40 etd", "Produs candidat")
    score, breakdown = score_pair_with_rules(src, cnd, rules)
    _assert(normalize_sku(src.sku) == normalize_sku(cnd.sku), "Normalizarea SKU trebuie sa fie echivalenta")
    _assert(score >= 0.99, f"Scor asteptat ~100%, primit {score}")
    _assert("SKU exact" in breakdown, "Trebuie sa activeze regula SKU exact")

    # 2) SKU sursa apare in titlul candidatului (format diferit)
    src = ProductStub(3, "20-40-etd", "Controller produs")
    cnd = ProductStub(4, "ALT-999", "Controler 20 40 ETD pentru pompa")
    score, breakdown = score_pair_with_rules(src, cnd, rules)
    _assert(score >= 0.80, f"Scor SKU-in-text asteptat >= 0.80, primit {score}")
    _assert("SKU sursa in text candidat" in breakdown, "Trebuie detectat SKU sursa in textul candidatului")

    # 3) SKU candidat apare in titlul sursei (bidirectional)
    src = ProductStub(5, "ALT-100", "Controller model S 150 pentru recirculare")
    cnd = ProductStub(6, "S-150", "Produs candidat")
    score, breakdown = score_pair_with_rules(src, cnd, rules)
    _assert(score >= 0.80, f"Scor SKU bidirectional asteptat >= 0.80, primit {score}")
    _assert("SKU candidat in text sursa" in breakdown, "Trebuie detectat SKU candidat in textul sursei")

    # 4) SKU fara legatura => nu ar trebui sa sara pragul de recomandare
    src = ProductStub(7, "ABC-123", "Titlu sursa")
    cnd = ProductStub(8, "XYZ-789", "Titlu candidat fara legatura")
    score, breakdown = score_pair_with_rules(src, cnd, rules)
    _assert(score < 0.40, f"Scor nerelevant trebuie sa fie sub prag, primit {score}")
    _assert(len(breakdown) == 0, "Nu trebuie reguli SKU active pe pereche nerelevanta")

    print("OK - toate scenariile SKU au trecut.")


if __name__ == "__main__":
    run()
