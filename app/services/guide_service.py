"""Ghidul de lucru: spune operatorului unde se află și care este următorul pas.

Starea fluxului (docs/project/Ghid_functional_SCAN-PROD.md) se deduce din baza de date, doar prin
numărători. Nu scrie nimic și nu face cereri de rețea. Orice eroare de citire (de exemplu un tabel
încă neexistent) scoate din calcul doar numărătoarea respectivă; ghidul nu strică niciodată pagina.

Trei părți:
- `collect_facts()` citește numărătorile;
- `decide(facts)` alege următorul pas și starea fiecărui pas (funcție pură, ușor de testat);
- `guide_for_request(steps)` le leagă de pagina curentă pentru șabloane.
"""
import logging

from flask import g, url_for
from sqlalchemy import exists, func, or_
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db
from app.models.competitor import Competitor
from app.models.competitor_product import CompetitorProduct
from app.models.product_association import ProductAssociation
from app.models.scraping_job import ScrapingJob
from app.models.scraping_url import ScrapingUrl

logger = logging.getLogger(__name__)

# Sub acest procent de produse cu goluri (brand sau categorie), pasul 5 nu mai cere atenție.
MISSING_SHARE = 0.10

STATE_DONE = "done"
STATE_TODO = "todo"
STATE_ACTIVE = "active"

# Pentru fiecare pas: ce face, de ce contează, ce urmează. Sursa: Ghid_functional_SCAN-PROD.md.
STEP_HELP = {
    1: ("Definești fiecare site: nume, URL, cod intern, propriu sau extern.",
        "Totul pornește de la surse. Magazinul propriu trebuie marcat „Site propriu”, altfel nu avem cu ce compara.",
        "Treci la pasul 2 și configurezi scanarea sursei."),
    2: ("Descoperi URL-urile de produs ale unui site, configurezi selectorii și pornești scanarea.",
        "Comparația are sens doar dacă produsele au preț, brand și categorie corecte.",
        "După scanare verifici produsele la pasul 5; pentru un feed de la furnizor folosești pasul 3."),
    3: ("Încarci un CSV de la furnizor sau un export WooCommerce propriu și mapezi coloanele.",
        "Este alternativa la scanare pentru sursele care îți dau fișiere.",
        "Verifici produsele importate la pasul 5."),
    4: ("Curăți HTML-ul din descrieri, normalizezi URL-urile și elimini prefixele de SKU.",
        "Date curate dau scoruri de potrivire mai bune.",
        "Se rulează după fiecare scanare sau import mare; apoi pasul 5."),
    5: ("Verifici pe fiecare sursă brandul, categoria, URL-ul de produs și prețul.",
        "Este punctul de control dinaintea comparației: brandul nu are voie să fie numele site-ului.",
        "Corectezi sau excluzi produsele greșite, apoi treci la potrivire (pasul 7)."),
    6: ("Cauți punctual după SKU, titlu, descriere sau brand.",
        "Verificare manuală rapidă, fără să schimbi nimic.",
        "Dacă găsești o pereche, o asociezi direct sau o lași la pasul 7."),
    7: ("Calculează scoruri între produsele externe și cele proprii, după regulile configurate.",
        "Confirmarea unui scor creează asocierea; un produs extern fără asociere este candidat la „produs nou”.",
        "Pentru ce rămâne neclar, bifezi produsele la pasul 5 și le dai la AI (pasul 8)."),
    8: ("Din lista de produse bifezi produsele și apeși „Procesare AI în masă”, sau lucrezi unul câte unul.",
        "AI propune perechea, dar tu confirmi: serverul verifică din nou ID-urile.",
        "După confirmare, asocierea apare la produs; continui cu pasul 10."),
    9: ("Testezi scenarii de potrivire pe SKU înainte să schimbi regulile.",
        "Eviți să strici regulile bune pe baza unui singur caz.",
        "Aplici regulile la pasul 7."),
    10: ("Construiești dicționarul de branduri, confirmi alias-urile și verifici matricea brand–categorie.",
         "Descoperirea caută doar brandurile și categoriile noastre.",
         "Treci la pasul 11 și auditezi site-urile."),
    11: ("Auditezi fiecare site (brand real, pagini de produs, robots.txt) și legi paginile de categorie de ale noastre.",
         "Descoperirea rulează doar pe site-uri aprobate și pe paginile-țintă legate aici.",
         "Pornești descoperirea la pasul 12."),
    12: ("Parcurge paginile-țintă ale site-urilor aprobate și grupează aparițiile în candidați.",
         "Un produs apare propus când îl vezi pe cel puțin 2 site-uri și nu îl avem deja.",
         "Revizuiești candidații la pasul 13."),
    13: ("Aprobi, respingi sau amâni candidații, în lot, cu filtre.",
         "Decizia este întotdeauna umană; respingerile nu mai reapar.",
         "Candidații aprobați merg la export (pasul 15, în lucru)."),
    14: ("Descarci produsele unei surse în CSV.",
         "Rezultatul brut al lucrului, pentru alte instrumente.",
         "Exportul pentru WooCommerce (pasul 15) este în lucru."),
}


# ── Numărători ───────────────────────────────────────────────────────────────

def _count(make_query):
    """Rezultatul unei numărători sau None dacă nu se poate citi (tabel lipsă etc.)."""
    try:
        return int(make_query().scalar() or 0)
    except SQLAlchemyError as exc:
        db.session.rollback()
        logger.warning("Ghid: numaratoare indisponibila (%s)", type(exc).__name__)
        return None


def _first(make_query):
    try:
        return make_query().first()
    except SQLAlchemyError as exc:
        db.session.rollback()
        logger.warning("Ghid: citire indisponibila (%s)", type(exc).__name__)
        return None


def collect_facts():
    """Numărătorile din care se deduce starea fluxului. O valoare None înseamnă „necunoscut”."""
    from app.models import catalog, discovery

    q = db.session.query
    cp = CompetitorProduct
    external_codes = q(Competitor.internal_code).filter(Competitor.source_type == "competitor")
    own_codes = q(Competitor.internal_code).filter(Competitor.source_type == "own")
    associated = exists().where(or_(ProductAssociation.product_id == cp.id, ProductAssociation.associated_id == cp.id))
    gap = or_(cp.brand.is_(None), cp.brand == "", cp.categorie.is_(None), cp.categorie == "")

    facts = {
        "sources": _count(lambda: q(func.count(Competitor.id))),
        "own_sources": _count(lambda: q(func.count(Competitor.id)).filter(Competitor.source_type == "own")),
        "products": _count(lambda: q(func.count(cp.id))),
        "own_products": _count(lambda: q(func.count(cp.id)).filter(cp.cod_competitor.in_(own_codes))),
        "products_with_gaps": _count(lambda: q(func.count(cp.id)).filter(gap)),
        "pending_urls": _count(lambda: q(func.count(ScrapingUrl.id)).filter(ScrapingUrl.status == "pending")),
        "error_urls": _count(lambda: q(func.count(ScrapingUrl.id)).filter(ScrapingUrl.status == "error")),
        "associations": _count(lambda: q(func.count(ProductAssociation.id))),
        "unassociated_external": _count(
            lambda: q(func.count(cp.id)).filter(cp.cod_competitor.in_(external_codes), ~associated)),
        "brands": _count(lambda: q(func.count(catalog.Brand.id))),
        "aliases_proposed": _count(
            lambda: q(func.count(catalog.BrandAlias.id)).filter(catalog.BrandAlias.status == catalog.ALIAS_PROPOSED)),
        "target_pages": _count(
            lambda: q(func.count(discovery.CategoryTargetPage.id)).filter(discovery.CategoryTargetPage.is_active.is_(True))),
        "audits": _count(lambda: q(func.count(discovery.SourceAudit.id))),
        "discovery_runs": _count(lambda: q(func.count(discovery.DiscoveryRun.id))),
        "sightings": _count(lambda: q(func.count(discovery.DiscoverySighting.id))),
        "candidates": _count(lambda: q(func.count(discovery.DiscoveredCandidate.id))),
        "candidates_to_review": _count(
            lambda: q(func.count(discovery.DiscoveredCandidate.id)).filter(
                discovery.DiscoveredCandidate.decision.is_(None),
                discovery.DiscoveredCandidate.auto_status.in_(
                    (discovery.CANDIDATE_PROPOSED, discovery.CANDIDATE_MAYBE_EXISTING)))),
        "candidates_approved": _count(
            lambda: q(func.count(discovery.DiscoveredCandidate.id)).filter(
                discovery.DiscoveredCandidate.decision == discovery.DECISION_APPROVED)),
    }

    pending = _first(lambda: q(ScrapingUrl.competitor_code, func.count(ScrapingUrl.id).label("n"))
                     .filter(ScrapingUrl.status == "pending").group_by(ScrapingUrl.competitor_code)
                     .order_by(func.count(ScrapingUrl.id).desc(), ScrapingUrl.competitor_code))
    facts["pending_code"] = pending[0] if pending else None
    running = _first(lambda: q(ScrapingJob.competitor_code).filter(ScrapingJob.status == "running")
                     .order_by(ScrapingJob.started_at.desc()))
    facts["running_code"] = running[0] if running else None

    try:
        from app.services.source_audit_service import approved_competitor_ids

        facts["approved_audits"] = len(approved_competitor_ids())
    except SQLAlchemyError as exc:
        db.session.rollback()
        logger.warning("Ghid: audituri indisponibile (%s)", type(exc).__name__)
        facts["approved_audits"] = None
    return facts


# ── Decizia ──────────────────────────────────────────────────────────────────

def _n(facts, key):
    return facts.get(key) or 0


def _many(count, one, other):
    return f"{count} {one if count == 1 else other}"


def _action(step, title, message, endpoint, label, params=None, level="todo"):
    return {"step": step, "title": title, "message": message, "endpoint": endpoint, "params": params or {},
            "label": label, "level": level}


def _has_gaps(facts):
    products = _n(facts, "products")
    return products > 0 and _n(facts, "products_with_gaps") / products > MISSING_SHARE


def next_action(facts):
    """Primul pas care are încă ceva de făcut, în ordinea fluxului. Întoarce un dicționar fără URL-uri."""
    products, pending = _n(facts, "products"), _n(facts, "pending_urls")

    if _n(facts, "sources") == 0:
        return _action(1, "Surse", "Nu ai nicio sursă. Adaugă primul site: magazinul propriu sau un competitor.",
                       "competitors.index", "Adaugă o sursă")
    if facts.get("running_code"):
        code = facts["running_code"]
        return _action(2, "Scanare site-uri", f"Scanarea rulează pe {code}. Poți urmări progresul.",
                       "scraping.config_view", "Vezi scanarea", {"code": code}, level="active")
    if products == 0 and pending == 0:
        return _action(2, "Scanare site-uri",
                       "Nu ai produse. Descoperă URL-urile unui site și scanează-le, sau importă un CSV (pasul 3).",
                       "scraping.index", "Configurează scanarea")
    if pending > 0 and facts.get("pending_code"):
        return _action(2, "Scanare site-uri",
                       f"{_many(pending, 'URL așteaptă', 'URL-uri așteaptă')} scanarea; începe cu {facts['pending_code']}.",
                       "scraping.config_view", "Pornește scanarea", {"code": facts["pending_code"]})
    if _n(facts, "error_urls") > 0 and products > 0:
        return _action(2, "Scanare site-uri",
                       f"{_many(_n(facts, 'error_urls'), 'URL a dat', 'URL-uri au dat')} eroare. "
                       "Reia-le cu opțiunea „include erori”.",
                       "scraping.index", "Vezi sursele", level="warn")
    if _has_gaps(facts):
        gaps = _n(facts, "products_with_gaps")
        return _action(5, "Produse obținute",
                       f"{_many(gaps, 'produs nu are', 'produse nu au')} brand sau categorie. "
                       "Verifică-le înainte de comparare; categoria apare după (re)scanare.",
                       "products.list_view", "Verifică produsele")
    if _n(facts, "own_sources") == 0:
        return _action(1, "Surse", "Nu ai marcat magazinul propriu. Fără el nu avem cu ce compara produsele externe.",
                       "competitors.index", "Marchează „Site propriu”")
    unassociated = _n(facts, "unassociated_external")
    if unassociated > 0 and _n(facts, "own_products") > 0:
        return _action(7, "Potrivire după reguli",
                       f"{_many(unassociated, 'produs extern nu are', 'produse externe nu au')} asociere. "
                       "Rulează potrivirea după reguli; ce rămâne neclar îl dai la AI.",
                       "match_scores.review", "Potrivește produsele")
    if _n(facts, "brands") == 0:
        return _action(10, "Branduri și categorii", "Dicționarul de branduri e gol. Construiește-l din sursa proprie.",
                       "catalog.brands", "Construiește dicționarul")
    if _n(facts, "aliases_proposed") > 0:
        count = _n(facts, "aliases_proposed")
        return _action(10, "Branduri și categorii",
                       f"{_many(count, 'alias de confirmat', 'alias-uri de confirmat')} în dicționarul de branduri.",
                       "catalog.brands", "Confirmă alias-urile")
    if _n(facts, "approved_audits") == 0:
        return _action(11, "Surse auditate", "Niciun site nu e auditat și aprobat. Descoperirea rulează doar pe site-uri aprobate.",
                       "catalog.sources", "Auditează un site")
    if _n(facts, "target_pages") == 0:
        return _action(11, "Pagini-țintă", "Adaugă paginile de categorie ale site-urilor aprobate, legate de categoriile tale.",
                       "catalog.sources", "Adaugă pagini-țintă")
    if _n(facts, "sightings") == 0:
        return _action(12, "Produse propuse", "Paginile-țintă sunt gata. Pornește descoperirea.",
                       "catalog.discovery", "Pornește descoperirea")
    review = _n(facts, "candidates_to_review")
    if review > 0:
        return _action(13, "Revizuire și aprobare",
                       f"{_many(review, 'candidat așteaptă', 'candidați așteaptă')} decizia ta.",
                       "catalog.review", "Revizuiește candidații")
    approved = _n(facts, "candidates_approved")
    if approved > 0:
        return _action(15, "Export CSV WooCommerce",
                       f"{_many(approved, 'candidat aprobat așteaptă', 'candidați aprobați așteaptă')} exportul. "
                       "Pasul 15 este încă în lucru (etapa E6).",
                       "catalog.review", "Vezi candidații aprobați", level="info")
    return _action(14, "Export CSV", "Fluxul este la zi. Poți descărca produsele unei surse.",
                   "import_export.export_view", "Export CSV", level="done")


def step_states(facts):
    """Starea pașilor cu semnal clar: {număr: {"state", "count"}}. Ceilalți pași nu au stare."""
    products, pending = _n(facts, "products"), _n(facts, "pending_urls")
    states = {}

    def put(number, state, count=None):
        states[number] = {"state": state, "count": count or None, "next": False}

    put(1, STATE_DONE if _n(facts, "sources") > 0 and _n(facts, "own_sources") > 0 else STATE_TODO)
    if facts.get("running_code"):
        put(2, STATE_ACTIVE)
    elif pending > 0 or products == 0:
        put(2, STATE_TODO, pending)
    else:
        put(2, STATE_DONE)
    if products > 0:
        put(5, STATE_TODO if _has_gaps(facts) else STATE_DONE, _n(facts, "products_with_gaps") if _has_gaps(facts) else None)
    unassociated = _n(facts, "unassociated_external")
    if _n(facts, "own_products") > 0 and unassociated > 0:
        put(7, STATE_TODO, unassociated)
    elif _n(facts, "associations") > 0:
        put(7, STATE_DONE)
    if _n(facts, "brands") == 0 or _n(facts, "aliases_proposed") > 0:
        put(10, STATE_TODO, _n(facts, "aliases_proposed"))
    else:
        put(10, STATE_DONE)
    if _n(facts, "approved_audits") > 0 and _n(facts, "target_pages") > 0:
        put(11, STATE_DONE)
    elif _n(facts, "brands") > 0:
        put(11, STATE_TODO)
    if _n(facts, "sightings") > 0:
        put(12, STATE_DONE)
    elif _n(facts, "target_pages") > 0:
        put(12, STATE_TODO)
    if _n(facts, "candidates_to_review") > 0:
        put(13, STATE_TODO, _n(facts, "candidates_to_review"))
    elif _n(facts, "candidates") > 0:
        put(13, STATE_DONE)
    return states


# ── Legătura cu pagina ───────────────────────────────────────────────────────

def _current_step(steps, endpoint):
    for step in steps:
        if not step.get("planned") and endpoint in step.get("endpoints", ()):
            return step
    return None


def build_guide(facts, steps, endpoint):
    """Ghidul complet pentru o pagină. `steps` sunt pașii din meniu (cu `endpoints`)."""
    action = next_action(facts)
    states = step_states(facts)
    if action["step"] in states:
        states[action["step"]]["next"] = True
    current = _current_step(steps, endpoint)
    help_step = current["number"] if current else action["step"]
    help_text = STEP_HELP.get(help_step)
    return {
        "next": action,
        "states": states,
        "current_step": current["number"] if current else None,
        "help": {"step": help_step,
                 "title": next((s["title"] for s in steps if s["number"] == help_step), action["title"]),
                 "what": help_text[0], "why": help_text[1], "then": help_text[2]} if help_text else None,
        "facts": facts,
        "on_next_page": bool(current and current["number"] == action["step"]),
    }


def guide_for_request(steps):
    """Ghidul pentru cererea curentă, cu URL-urile rezolvate; None dacă nu e cazul sau dacă a eșuat."""
    from flask import request

    if not g.get("current_user") or request.endpoint in (None, "static"):
        return None
    try:
        guide = build_guide(collect_facts(), steps, request.endpoint)
        action = guide["next"]
        action["url"] = url_for(action["endpoint"], **action["params"])
        return guide
    except Exception as exc:  # ghidul nu are voie să strice pagina
        db.session.rollback()
        logger.error("Ghid indisponibil: %s", type(exc).__name__)
        return None
