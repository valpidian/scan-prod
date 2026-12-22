# Plan de etape — implementarea fluxului SCAN-PROD

**Rol:** registrul de lucru pentru oricine (om sau agent) continuă implementarea.
**Actualizat:** 2026-12-22.
**Documente de referință:**
[Ghid funcțional](Ghid_functional_SCAN-PROD.md) ·
[Strategie](Strategie_descoperire_produse_branduri.md) ·
[Specificație relații](Specificatie_relatii_brand_categorie.md) ·
[Specificație CSV](Specificatie_CSV_WooCommerce.md) ·
[Analiza datelor](Analiza_date_existente_2026-12-22.md)

## 1. Cum se lucrează cu acest plan

1. Citește `AGENTS.md` și `docs/project/Profil_adoptare_CAPINA.md`. Regulile lor au prioritate.
2. Alege **prima etapă `GATA DE ÎNCEPUT`** din §3, în ordinea coloanei „Depinde de”.
   Nu începe o etapă `BLOCAT` și nu sări peste dependențe.
3. Un increment înseamnă o singură etapă sau sub-etapă: cod, migrare, teste și documentare.
4. **Porți care cer aprobarea proprietarului**, fiecare separat:
   - instalarea de dependențe;
   - aplicarea migrărilor pe `instance/scan_pret.db`;
   - accesul la site-uri externe în afara unei scanări pornite de operator;
   - commit, push, deploy.
5. La final:
   - completează rândul etapei în §3 (stare, rezultat);
   - adaugă o intrare în jurnalul din §5;
   - marchează explicit `NOT_RUN`, `BLOCKED` sau `DEFERRED` pentru ce nu s-a verificat.
6. Pasul din meniu al unei etape neîncepute apare „în lucru · Ex”. Se definește cu
   `_planned_step(...)` în `app/__init__.py`. La implementare, pasul primește `url` și `endpoints`,
   iar testul `test_planned_steps_are_marked_without_link` se actualizează.

**Stări:** `FĂCUT` · `ÎN LUCRU` · `GATA DE ÎNCEPUT` · `BLOCAT (motiv)`.

## 2. Fazele aplicației

| Fază | Pași în meniu | Etape |
|---|---|---|
| 1 · Obținerea produselor | 1–5 | existente; C1 |
| 2 · Compararea produselor | 6–9 | existente |
| 3 · Descoperire produse noi | 10–13 | E1a, E1b, E2, E3, E4, E5 |
| 4 · Rezultate | 14 | existent |
| 5 · Integrare în platforme | 15–16 | E6, E7 |

## 3. Etapele

| ID | Pas | Conținut | Depinde de | Stare |
|---|---|---|---|---|
| M0 | toate | Ordinea de lucru în 5 faze, pașii viitori marcați „în lucru” | — | FĂCUT 2026-12-22 |
| C1 | 2 | Categoria din breadcrumb la scanare (`category_path_service.py`) | — | FĂCUT 2026-12-22 |
| E0 | — | Decizii de proprietar (strategie §7), export CSV panoucomanda.ro, categoria pilot și 3–4 site-uri | — | BLOCAT (proprietar) |
| E1a | 10 | Dicționar de branduri, alias-uri, categorii proprii, matrice brand–categorie, din sursele `own` | C1 | FĂCUT 2026-12-22 (tabelele există local; versiunea Alembic nu e actualizată) |
| E1b | 3, 10 | Import catalog propriu din CSV WooCommerce: categorii multiple ierarhice (`own_product_categories.origin = csv`), brandul din taxonomia/atributul WooCommerce | E1a, E0 (fișier) | BLOCAT (exportul CSV) |
| B1 | 2, 5 | Brand corect la scanare: JSON-LD `brand`, apoi alias din dicționar găsit în titlu; respinge numele site-ului și valorile fixe pe tot site-ul (analiza D2–D3) | E1a | GATA DE ÎNCEPUT |
| E2 | 11 | Audit de sursă (`source_audits`) și pagini-țintă (`category_target_pages`) | E1a; E0 pentru pilot | GATA DE ÎNCEPUT (fără date pilot) |
| E3 | 12 | Descoperire pe paginile-țintă: apariții cu brand din dicționar, `model_code`, `mpn`, `gtin`, `discovery_run_id` | E2, B1 | BLOCAT (E2) |
| E4 | 12 | Consolidare în candidați (GTIN → brand+MPN → brand+cod model), filtre R1–R4, uzanță N = 2 | E3 | BLOCAT (E3) |
| E5 | 13 | Revizuire: aprobă, respinge, amână, în lot; respingerile nu reapar | E4 | BLOCAT (E4) |
| E6 | 15 | Export CSV WooCommerce, produse aprobate, ca ciorne | E5 | BLOCAT (E5) |
| E7 | 16 | Încărcare automată în panoucomanda.ro, cu jurnal și fără duplicate | E6, E0 §7.9 | BLOCAT (E6) |

### 3.1. Detaliile etapelor făcute

**M0, C1.** Descrise în [Ghid funcțional](Ghid_functional_SCAN-PROD.md) §1–§2.
Teste: `tests/test_category_path_and_workflow.py`.

**E1a — Branduri și categorii**

- Modele (`app/models/catalog.py`): `Brand`, `BrandAlias`, `OwnCategory`, `OwnProductCategory`, `BrandCategory`.
- Migrare: `5b2e8d41c9a7`.
  - Este aditivă și idempotentă.
  - Depinde de `c4be7a91f230`, migrarea proprietarului pentru `price_history`, încă necomisă.
- Logica: `app/services/brand_catalog_service.py`. Recalcularea:
  - creează brandurile din sursele `own`;
  - propune alias-uri cu similaritate ≥ 0,92 sau cu numele brandului conținut în variantă;
  - nu creează automat branduri din surse externe;
  - transformă căile de categorie în lanțuri `OwnCategory`;
  - recalculează perechile `auto` și păstrează perechile `manual` și `exclus`.
- Decizii ale operatorului:
  - confirmă sau respinge un alias;
  - leagă o variantă externă de un brand;
  - unește două branduri;
  - exclude sau activează o pereche;
  - adaugă o pereche manuală.
  O variantă proprie respinsă devine brand separat.
- Ecran: `/catalog/brands`, pasul 10 din meniu. Doar rolul `admin` poate face modificări (prefixul `/catalog/`).
- Teste: `tests/test_brand_catalog.py` (16).
- Baza locală: `.env` are `ALLOW_RUNTIME_SCHEMA_CHANGES=true`.
  - La repornirea din 2026-12-22, `db.create_all()` a creat cele 5 tabele noi, goale, în `instance/scan_pret.db`.
  - Datele existente și versiunea Alembic (`1dc7d52a89f1`) au rămas neschimbate.
  - Migrarea `5b2e8d41c9a7` e idempotentă: la `flask db upgrade` sare peste tabelele existente.
- Ce rămâne:
  - aducerea bazei reale la `head` cu `flask db upgrade` (poartă de aprobare; rulează întâi `c4be7a91f230`, care se oprește dacă `price_history` are rânduri orfane);
  - re-scanarea sursei proprii, ca produsele să aibă categorie;
  - corectarea brandului sursei proprii (B1).

## 4. Note pentru etapele următoare

- **B1 înainte de E3.** Datele actuale au brandul greșit: tot site-ul propriu are „SPERONI”, iar
  magazinuldepompe.ro are numele site-ului ca brand. Fără B1, descoperirea filtrează greșit.
- **E2 fără pilot.** Tabelele și ecranul se pot face acum, cu date sintetice. Configurarea reală
  așteaptă E0.
- **Competitori care sunt și furnizori.** Nu există încă un câmp separat. Propunerea este
  `competitors.is_supplier`, pentru un filtru și o ordonare a surselor. Se decide la E0.
- **Conținut.** Nu se copiază automat descrieri sau imagini de pe site-urile externe (strategie §4).

## 5. Jurnal

| Data | Etapă | Ce s-a făcut | Verificat | Rămas |
|---|---|---|---|---|
| 2026-12-22 | M0, C1 | Meniu pe faze; categorie din breadcrumb | `unittest`: 23 OK | — |
| 2026-12-22 | M0 | Fazele 3 și 5 în meniu, pași „în lucru” | `unittest` | — |
| 2026-12-22 | E1a | Dicționar, categorii proprii, matrice; ecranul `/catalog/brands` | `unittest` 39 OK; migrare pe bază temporară: upgrade de la zero, upgrade de la `c4be7a91f230`, downgrade, re-upgrade; un singur head | `flask db upgrade` pe baza reală: NOT_RUN (aprobare); tabelele create de modul runtime-schema la repornire; ecranul live: 1 sursă proprie, 562 produse, 0 cu categorie |
