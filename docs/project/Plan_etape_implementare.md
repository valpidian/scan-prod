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
| 3 · Descoperire produse noi | 10–13 | E1a, E1b, B1, E2, E3, E4, E5 |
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
| B1 | 2, 5, 10 | Brand corect la scanare: date structurate, alias din dicționar în titlu, apoi selector; respinge numele site-ului; corectează valoarea fixă pe site după scanare și la cerere | E1a | FĂCUT 2026-12-22 |
| E2 | 11 | Audit de sursă (`source_audits`) și pagini-țintă (`category_target_pages`) | E1a | FĂCUT 2026-12-22 (fără date pilot) |
| E3 | 12 | Descoperire pe paginile-țintă: apariții (`discovery_sightings`) cu brand din dicționar, `model_code`, `mpn`, `gtin`; rulări (`discovery_runs`) | E2, B1 | FĂCUT 2026-12-22 (netestat pe site-uri reale) |
| E4 | 12 | Consolidare în candidați (GTIN → MPN → cod de model + titlu), filtre R1–R4, uzanță N = 2 | E3 | FĂCUT 2026-12-22 |
| E5 | 13 | Revizuire: aprobă, respinge, amână, în lot; respingerile nu reapar | E4 | FĂCUT 2026-12-22 |
| S1 | toate | Zona Setări (`/settings`: cont, utilizatori, agenți AI, parametri, integrări, jurnal, sistem) și serverul MCP (`/mcp`) cu mai mulți agenți, fiecare cu token și drepturi proprii: `docs/project/Server_MCP.md` | E5 | FĂCUT 2026-12-22 |
| P1 | 2 | Biblioteca de profiluri de site: recunoașterea platformei, sitemap-uri, evaluarea seturilor de selectori pe pagini reale, recomandare, profiluri salvate; unelte MCP: `docs/project/Profiluri_de_site.md` | — | FĂCUT 2026-12-22 (netestat pe site-uri reale) |
| W1 | toate | Pregătirea pentru server web cu domeniu: adresa publică (Setări → Domeniu și server web / `PUBLIC_URL`), proxy de încredere (`TRUSTED_PROXY_HOPS`), verificarea publicării, `/healthz`, `wsgi.py`, fișiere în `deploy/`: `docs/project/Publicare_server_web.md` | S1 | FĂCUT 2026-12-22 (publicarea propriu-zisă: la proprietar) |
| E6 | 15 | Export CSV WooCommerce, candidați aprobați, ca ciorne; trec în `exportat` | E5 | GATA DE ÎNCEPUT (formatul exact așteaptă exportul real, E0) |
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

**B1 — Brandul corect**

- Logica pură: `app/services/brand_resolution_service.py`.
- Ordinea la scanare: `brand` din JSON-LD/microdata → alias confirmat găsit în titlu → selectorul configurat.
  O valoare care e numele site-ului se respinge, cu excepția unui brand din dicționar.
- **Valoare fixă pe site:** brandul dominant (≥ 90% din produse) apare în < 50% din titluri, iar ≥ 20% din
  titluri au alt brand din dicționar. Produsele afectate primesc brandul din titlu sau rămân fără brand.
  Fără dovada din dicționar nu se schimbă nimic (un site cu un singur brand rămâne neatins).
- Se aplică automat după fiecare scanare (pe produsele scanate) și la cerere, pe sursă, la pasul 10
  („Verificarea brandului pe surse”, cu previzualizare).
- Pasul 10 arată și „Branduri găsite în titlurile proprii” (brand extern prezent în ≥ 3 titluri proprii),
  cu adăugare manuală în dicționar.
- Teste: `tests/test_brand_resolution.py`, plus clasele B1 din `tests/test_brand_catalog.py`.

**E2 — Audit și pagini-țintă**

- Modele: `app/models/discovery.py` (`SourceAudit`, `CategoryTargetPage`). Migrare `8d3f61a2b7c4`.
- Logica: `app/services/source_audit_service.py`. Ecran: `/catalog/sources`, pasul 11.
- Indicatori automați din produsele scanate, fără rețea: preț, brand, categorie, URL-uri de categorie,
  diagnosticul B1. Decizia e a operatorului.
- Un audit `aprobat` cere brand corect, pagini de produs și robots.txt respectat. Auditul cel mai recent
  e în vigoare; sursele inactive nu intră.
- Pagina-țintă trebuie să fie pe domeniul sursei. O categorie e „gata” cu pagini pe ≥ 2 site-uri aprobate.
- Limită: indicatorul de URL-uri de categorie nu a prins cazul ibo-pompa.ro (D3). Verificarea paginilor
  rămâne vizuală.
- Teste: `tests/test_source_audits.py`.

**E3 — Descoperirea**

- Modele: `DiscoveryRun`, `DiscoverySighting`. Migrare `a4c9e2f17b30`.
- Logica: `app/services/discovery_service.py`. Ecran: `/catalog/discovery`, pasul 12.
- Se citesc doar linkurile din grila de produse a listării (WooCommerce, PrestaShop, Magento, Shopify,
  OpenCart) sau din `ItemList`, plus paginarea `rel=next`. Restul site-ului nu se parcurge.
- Politica de acces: robots.txt (inaccesibil → site sărit), pauza și volumul maxim din audit (implicit 1 s,
  300 de cereri pe site și rulare).
- Se păstrează doar aparițiile cu brand din dicționar și pereche activă. Produsul se salvează în
  `competitor_products`, cu istoric de preț.
- Codul de model: MPN, „SKU: …” din titlu, model din titlu (`title_model_code`), SKU. Nu se folosește
  `extract_model`, pentru că prinde și puteri („2200 W”).
- Rulează într-un fir separat; o singură rulare odată; se poate opri; rulările întrerupte de o repornire
  devin `error`.
- Teste: `tests/test_discovery.py` (site simulat).
- Neverificat: rularea pe site-uri reale (`NOT_RUN`).

**E4–E5 — Candidați și revizuire**

- Modele: `DiscoveredCandidate`, `CandidateSighting`. Migrare `c71d5e09a8f2`.
- Logica: `app/services/candidate_service.py`. Ecrane: candidații la pasul 12, revizuirea la `/catalog/review`
  (pasul 13).
- Grupare: K1 GTIN, K2 MPN, K3 cod de model cu titlu asemănător (≥ 0,72). Același site nu se unește.
  GTIN-uri diferite → `conflict`.
- R3: cod identic cu un produs propriu al brandului sau asociere confirmată → `existent`. Scor ≥ 0,60 fără
  cod identic → `posibil existent`. Abatere de la specificație: scorul singur nu ascunde un candidat.
- R4: uzanța (site-uri aprobate distincte) ≥ 2 → `propus`, altfel `sub prag`.
- Decizii: `aprobat` doar pentru `propus` și `posibil existent`; `respins` rămâne și dacă aparițiile dispar;
  `amanat` revine la gruparea următoare; decizia se poate anula.
- Teste: `tests/test_candidates.py`.

**S1 — Setări și server MCP**

- Modele: `AppSetting`, `McpAgent`, `McpCall`. Migrare `e3a7f0c4d915`. Zona Setări are navigație proprie; rotița
  și meniul utilizatorului sunt în bara de sus. Administrarea utilizatorilor: `user_admin_service.py`, fără
  schimbarea drepturilor rolurilor. Setările: `app/services/settings_service.py`;
  pragurile E2–E5 citesc de aici (implicitele sunt neschimbate).
- MCP: `app/services/mcp/` (protocol JSON-RPC, 54 de unelte pe trei niveluri de drepturi, cereri interne ca
  `mcp-agent`), endpoint `app/routes/mcp.py`. Oprit implicit; fiecare agent are tokenul (afișat o singură dată,
  stocat ca hash) și drepturile lui.
- Cu drepturi `complet`, `app_request` acoperă orice rută a aplicației; uneltele structurate acoperă fluxul
  principal (surse → scanare → comparare → catalog → descoperire → revizuire).
- Compatibilitate: nicio rută existentă nu își schimbă comportamentul. `/settings/` a fost adăugat la rutele
  rezervate adminului, iar `/mcp` la rutele deschise (are autentificare proprie).
- Teste: `tests/test_mcp.py`.
- Server separat, neschimbat: `tools/mcp_server/` (stdio, doar citire).

## 4. Note pentru etapele următoare

- **Datele actuale (2026-12-22, din ecranele aplicației):** pasul 10 propune IBO, SPERONI, PROGARDEN și
  ROTOR din titlurile proprii. magazinuldepompe.ro are numele site-ului la toate cele 251 de produse.
  Sursa proprie are SPERONI la 100% din produse, dar doar în 31% din titluri: valoarea fixă se confirmă
  după ce IBO intră în dicționar.
- **E6:** exportă candidații `aprobat` în formatul din `Specificatie_CSV_WooCommerce.md` §3, ca ciorne,
  și îi trece în `exportat`. Categoria din CSV este calea categoriei proprii.
- **Competitori care sunt și furnizori.** Nu există încă un câmp separat. Propunerea este
  `competitors.is_supplier`, pentru un filtru și o ordonare a surselor. Se decide la E0.
- **Conținut.** Nu se copiază automat descrieri sau imagini de pe site-urile externe (strategie §4).

## 5. Jurnal

| Data | Etapă | Ce s-a făcut | Verificat | Rămas |
|---|---|---|---|---|
| 2026-12-22 | M0, C1 | Meniu pe faze; categorie din breadcrumb | `unittest`: 23 OK | — |
| 2026-12-22 | M0 | Fazele 3 și 5 în meniu, pași „în lucru” | `unittest` | — |
| 2026-12-22 | W1 | Pregătire pentru server web: domeniu, proxy, verificări, `/healthz`, `wsgi.py`, gunicorn/systemd/nginx în `deploy/` | `unittest` OK (`tests/test_web_deploy.py`: 8) | gunicorn și nginx reale: NOT_RUN (nu sunt instalate local); publicarea: la proprietar |
| 2026-12-22 | P1, M1 | Biblioteca de profiluri de site și optimizarea selectorilor (7 unelte MCP noi, 61 în total); meniul din stânga mai lat, un pas pe un rând | `unittest` 233 OK (`tests/test_site_profiles.py`: 13); migrarea `f5b8c2d6e413` pe bază temporară (upgrade, downgrade, re-upgrade, tabele preexistente; un singur head) | evaluare pe site-uri reale: NOT_RUN; aspectul în browser: NOT_RUN |
| 2026-12-22 | S1 | Zona Setări (7 secțiuni, rotiță și meniu utilizator în bara de sus) și server MCP (`/mcp`) cu agenți multipli, 54 de unelte | `unittest` OK (`tests/test_mcp.py`); migrarea `e3a7f0c4d915` pe bază temporară (upgrade de la zero, downgrade, re-upgrade, tabele preexistente; un singur head) | conectarea unui client MCP real: NOT_RUN; `flask db upgrade` pe baza reală: NOT_RUN |
| 2026-12-22 | B1, E2, E3, E4, E5 | Brand corect; audit și pagini-țintă; descoperire; candidați; revizuire. Pașii 11–13 activi în meniu | `unittest` 79 OK; migrările `8d3f61a2b7c4`, `a4c9e2f17b30`, `c71d5e09a8f2` pe bază temporară (upgrade, re-creare, downgrade, re-upgrade; un singur head); paginile live 200 | descoperire pe site-uri reale: NOT_RUN; `flask db upgrade` pe baza reală: NOT_RUN |
| 2026-12-22 | E1a | Dicționar, categorii proprii, matrice; ecranul `/catalog/brands` | `unittest` 39 OK; migrare pe bază temporară: upgrade de la zero, upgrade de la `c4be7a91f230`, downgrade, re-upgrade; un singur head | `flask db upgrade` pe baza reală: NOT_RUN (aprobare); tabelele create de modul runtime-schema la repornire; ecranul live: 1 sursă proprie, 562 produse, 0 cu categorie |
| 2026-12-22 | G1 | Ghid de lucru: bara „Urmează”, stare pe pașii din meniu, card în dashboard, ajutor pe pas (`guide_service.py`) | `unittest` 166 OK (`tests/test_guide.py`: 25); paginile live 200 pe bază sintetică; fără migrări | aspectul în browser: NOT_RUN; măsurat pe baza reală: NOT_RUN |
| 2026-12-22 | G2 | Scanare: prețul cunoscut nu se mai șterge când pagina nu are preț; alerta `pret_alerta` pornește și la scanare; salvarea într-un singur loc (`scrape_store_service.py`); `job_id` unic; erorile arată doar tipul; indicator de sănătate pe sursă; eliminat `run_scraping_job` (cod mort) | `unittest` 182 OK (`tests/test_scrape_store.py`: 16, cu fir real de scanare și scanarea de pagină înlocuită); fără migrări | scanare pe site-uri reale: NOT_RUN; `respect_robots` din configurare rămâne neutilizat (decizie de proprietar) |
| 2026-12-22 | M0 | Design mobil și tabletă, baza: inventar al ecranelor și tabelelor, `css/tokens.css` (doar variabile, legat în `base.html`), pragurile care nu au voie să crească | `pytest tests` 262 OK (`tests/test_design_baseline.py`: 17); 12 controale negative DETECTATE; fără schimbare vizibilă. NOT_RUN: verificare vizuală pe dispozitive. Specificațiile: `Specificatie_design_mobil_tableta.md`, `Specificatie_proiecte.md` (PROPOSED) |
| 2026-12-22 | M1 | Shell pentru telefon și tabletă: bară de sus compactă, sertar de meniu, bară de jos (Acasă, Produse, Scanare, Descoperire, Mai mult), bara „Urmează” compactă, zone sigure; desktopul neschimbat (`css/shell.css`, `js/shell.js`) | `pytest tests` 288 OK (`tests/test_shell.py`: 25 + `test_design_baseline.py`: 17); comportamentul sertarului pe un DOM simulat cu `node`; 31 de controale negative DETECTATE. NOT_RUN: aspectul și gesturile pe dispozitive reale, [lista de control](Lista_control_dispozitive_M1.md). DEFERRED: șina de tabletă, foaia de jos pentru ajutor |
| 2026-12-22 | M2 | Componente pentru telefon și tabletă: scroll real la tabele (defect `overflow: hidden`), cele 8 tabele fără înveliș învelite, `table-cards`, `table-sticky-first`, macro `responsive_table`, ținte tactile și formulare, modale pe tot ecranul pe telefon, `form-actions` (`css/components.css`, `js/responsive-tables.js`) | `pytest tests` OK (`tests/test_components.py`: 21; praguri de bază: 0 tabele fără înveliș); eticheta și celulele goale pe un DOM simulat cu `node`; controale negative DETECTATE. NOT_RUN: aspectul pe dispozitive reale. Aplicarea `table-cards` pe pagini: M3–M5 |
| 2026-12-23 | M3 | Ecrane de nivel 1 pe telefon: revizuirea candidaților (bară de decizie lipită jos, carduri, „Bifează toți”), starea scanării, bara de oprire a jobului și file derulabile, dashboard compact, notificări, detaliul produsului (`css/screens.css`); reparat `form-actions` lipită (suprafața paginii nu mai taie conținutul sub 992 px) și inserarea brută a valorilor în istoricul AI | `pytest tests` OK (337 teste; `tests/test_screens.py`: 25; prag lățimi inline 94 → 92); randări pe date sintetice; controale negative DETECTATE (40/40 după întărirea unui test). NOT_RUN: aspectul pe dispozitive reale |
| 2026-12-23 | M4 | Ecrane de nivel 2 pe telefon: carduri la Produse (inclusiv rândurile din JS), Revizuire potriviri, Căutare, Competitori, Descoperire, Surse, Asocieri excluse; filtre secundare pliabile, bară de acțiuni în lot plutitoare; componente `cell-secondary`/`cell-stack`/`cell-actions`/`panel-row`; corectat `cell-actions` de la M3 (lipsea regula CSS) | `pytest tests` OK la a doua rulare (360 teste; la prima, un test din `tests/test_scrape_store.py`, fișier modificat de altă sesiune, a picat o dată și a trecut izolat și la rerulare); `tests/test_screens_l2.py`: 23; controale negative 44/44 DETECTATE. NOT_RUN: aspectul pe dispozitive reale |
| 2026-12-23 | M5 | Ecrane de nivel 3 pe telefon: 21 de tabele în carduri (Curățare, Mărci, Reguli, Laborator, Agenți, Utilizatori, Jurnal MCP, Profiluri de site, Mapare, Atelier AI, Configurare scanare), antete cu butoane pe rânduri, meniul Setări tactil; `escHtml` la rândurile de URL din JS; tabelele de diagnostic rămân cu derulare (listă în test) | `tests/test_screens_l3.py`: 15; controale negative 32/32 DETECTATE; suita completă la finalul M6. NOT_RUN: aspectul pe dispozitive reale |
| 2026-12-23 | M6 | PWA: manifest „Scan Prod”, pictograme generate fără dependențe, service worker (fără HTML în cache, fără interceptarea non-GET/SSE/API), pagină `/offline`, înregistrare doar în context sigur, reconectare SSE la revenire; trei căi publice noi cu potrivire exactă (`/manifest.webmanifest`, `/sw.js`, `/offline`). **Nu s-a făcut:** Bootstrap/Font Awesome locale (descărcare externă + fișiere noi: poartă), deploy | `pytest tests`: 392 trecute, 95 subteste; `tests/test_pwa.py`: 16; controale negative 35/35 DETECTATE (3 teste întărite după prima rulare). NOT_RUN: instalare pe dispozitiv, înregistrare reală pe HTTPS, aspect pe dispozitive |
| 2026-12-23 | M6 (completare) | La cererea explicită a proprietarului: Bootstrap 5.3.3, Font Awesome 6.5.0 (woff2) și Chart.js 4.4.3 găzduite local în `app/static/vendor/` (descărcare unică de pe cdn.jsdelivr.net și cdnjs.cloudflare.com, aceleași versiuni ca înainte; fără `.map` și fără rezerve `.ttf`); 4 șabloane trimit la ele; nicio adresă de CDN rămasă | `tests/test_vendor_local.py`: 8; controale negative 4/4 DETECTATE (fișier modificat, CDN readus, font lipsă, fișier în plus). Deploy: neefectuat (decizia proprietarului: dezvoltare locală, fără influențarea serverului) |
| 2026-12-23 | M8 | Prima verificare în browser (Chrome headless + Playwright din mediul SMO, doar localhost, date sintetice): 35 pagini × 7 lățimi, fără depășire orizontală și fără erori de consolă; corectate neconformități WCAG 2.2 AA: limba `ro`, legătură de salt, contrast (jetoane noi), text sub 12 px (51), ținte sub 24 px, ~45 de controale fără nume, antete de tabel, focus, mișcare redusă; pe telefon: o singură margine și bară „Urmează” compactă; bug: badge „în așteptare” invizibil în Laborator | `pytest tests`: 415 trecute, 95 subteste; `tests/test_conformity.py`: 15; controale negative 10/10 DETECTATE (2 teste întărite după prima rulare); `tools/ui_audit.py` pe instanța demo: 245 verificări (35 pagini × 7 lățimi) fără depășire orizontală, controale fără nume, id-uri duplicate, erori de consolă/HTTP sau contrast sub prag; text sub 12 px: 0 pagini; rămân ținte sub 24 px doar la legături în mijlocul propozițiilor (exceptate de WCAG 2.5.8). NOT_RUN: cititor de ecran, tastatură pe toate ecranele, dispozitive reale |
| 2026-12-23 | M8 (completare) | La observația proprietarului despre meniurile din conținut (Setări): meniul secțiunilor devine bandă de pastile care derulează lateral, lipită sub bara de sus; corectat conținutul tăiat la Setări → Domeniu (grilă `1fr` care se lărgea după un text lung; suprafața taie, nu derulează) și la Scanare (insigne); auditul numără acum depășirile ascunse de `overflow: hidden/clip`; filele din Import și Scanare derulează lateral; `tools/demo_server.py` primește `DEMO_PASSWORD` (parolă stabilă între reporniri) | `tests/test_content_menus.py`: 10; controale negative 10/10 DETECTATE; `tools/ui_audit.py` 320 și 375 px: 0 probleme. Instanța demo a fost pornită în rețeaua locală (192.168.100.50:5070) la cererea proprietarului; din Windows conexiunea la propria adresă de rețea expira (neclar dacă un telefon ajunge: neverificat din rețea) |
| 2026-12-23 | Publicare M0–M8 | **La cererea explicită a proprietarului („să îl urci”)**: copiat pe `/opt/scan-prod` doar `app/` (49 fișiere modificate + 30 noi, inclusiv `static/vendor/`, `static/pwa/`, `a11y.css`); fișierele altor sesiuni erau deja identice pe server. Copie de siguranță: `/opt/scan-prod/backup/mobil_20261223/app_before.tgz` (sha256 d7ac2a6c…); pregătit într-un director de probă, `py_compile` și sume de control verificate, apoi oprit serviciul, copiat, pornit (cu întoarcere automată la copie dacă `/healthz` nu răspundea). **Efect: repornirea a oprit scanarea CMP009** (pornită 03:00 UTC, ~17 h; rândurile URL rămân în baza de date, se reia cu „Start”). Rollback: `systemctl stop scan-prod; tar xzf app_before.tgz -C /opt/scan-prod; chown -R scanprod:scanprod /opt/scan-prod/app; systemctl start scan-prod` | Pe HTTPS: `/healthz`, `/manifest.webmanifest`, `/sw.js` (`no-cache`, `Service-Worker-Allowed: /`), `/offline`, resursele din `vendor/` și `pwa/` răspund 200; paginile aplicației redirecționează la login; `/mcp` 401 fără token; `lang="ro"`; error.log gol. NOT_RUN: instalarea PWA pe un dispozitiv și verificarea cu cont autentificat în browser |
| 2026-12-23 | Inventar diacritice UI | Inventar (fără modificări de text) al cuvintelor fără diacritice din interfață: 584 locuri / 74 fișiere / 219 cuvinte + 139 locuri de verificat în context. Document: `docs/project/Inventar_diacritice_UI.md`. Șirurile din fișiere cu contract de date sunt marcate ⚠ | Dicționar manual ~250 cuvinte; NOT_RUN: verificare ortografică completă. Corectarea așteaptă decizia proprietarului |
| 2026-12-25 | Meniu glisabil, imagini produs, selectori unificați | La cererea proprietarului, **doar local, nepublicat**: (1) meniul din stânga se ascunde/arată și își schimbă lățimea prin tragere stânga-dreapta (mâner pe margine, taste ←/→/Home, dublu clic = lățime implicită, stare în browser; pe tabletă/telefon glisare pe sertar); (2) scanarea culege imaginea produsului (selector opțional `sel_imagine`, altfel JSON-LD `image` / `og:image` / `twitter:image`), o salvează în `competitor_products.image_url` și o afișează ca miniatură în listă și imagine în pagina produsului; (3) „Competitori” arată selectorii din „Scanare site-uri” (`app/services/selector_service.py`), cu prioritate față de câmpul vechi `price_selector`, iar salvarea din Competitori actualizează și `sel_pret` | Migrarea `a7c3e91d5b28` (două coloane nule) verificată upgrade/downgrade pe bază temporară. Teste noi: `test_product_images_selectors.py` (16), `test_sidebar_slide.py` (9), controale negative făcute. Verificat în Chrome (desktop 1440/1024, tabletă 768 cu gesturi). **Înainte de publicare pe server: `flask db upgrade`, altfel interogările pe produse cad.** Produsele existente primesc imaginea abia la rescanare |
| 2026-12-25 | Fereastra „Vezi log”, antet, Scanare site-uri | **Eroare reală:** fereastra de log al unui job (și cea de greutate din Reguli) stătea în interiorul conținutului, sub un strat cu `z-index` propriu, deci fundalul întunecat Bootstrap o acoperea și interfața părea blocată; ferestrele au fost mutate în `{% block modals %}`. Antet: căutarea rapidă pe primul rând, butoanele grupate într-un panou sub ea (`css/topbar.css`, doar ≥ 992 px). Scanare site-uri, tabul 5: „Control job” primul, „Parametri anti-block” închis implicit cu rezumat; textele „Tab 3” corectate | Verificat în Chrome pe demo (fereastra primește clic, se închide). Doar local, nepublicat. Teste țintite rulate (67), fără suita completă |
| 2026-12-25 | Identitate, meniu, Competitori, file | Pictogramă (`static/img/favicon.svg`, PNG 192, `/favicon.ico`) și siglă (`img/logo.svg`) în meniu și la autentificare, titlu „Autentificare \| Scan Prod”, meta `application-name`/`description`; „Stare sistem” și „Notificări recente” compacte (stare închisă implicit, mesaje pe max. 2 rânduri, primele 4); „Adaugă sursa” în fereastră modală, lista pe toată lățimea; **cauza filelor Import/Scraping suprapuse:** regula de ținte tactile din `a11y.css` (M8) strânsese padding-ul `.nav-link` (`li > a:only-child`) — corectată; pasul 8 „Asociere cu AI” e acum legătură către Produse; tabelele din Branduri și categorii cu aceeași densitate (`css/catalog.css`) | Doar local. Teste țintite rulate; `OPEN_EXACT_PATHS` extins cu `/favicon.ico` (test actualizat). Regulile de branding CAPINA din HUB-CAPINA nu sunt pentru Scan Prod; s-a păstrat paleta existentă (#0f172a, #2f80ed, #6ee7c8) |
| 2026-12-25 | Documentație pe fluxuri | Document nou `Fluxuri_limite_situatii_WooCommerce.md`: fluxurile F1–F9, limite reale (config, setări, ritm măsurat), situații frecvente, harta câmpurilor către WooCommerce (inclusiv imaginea), ce nu face aplicația, ce e de confirmat înainte de E6 | Ciornă pentru verificarea proprietarului; formatul WooCommerce rămâne `de confirmat` pe un export real |
| 2026-12-25 | Activitate (procese active) | Pagina nouă `/activity/` („Activitate”) și indicatorul din antet (desktop și telefon): scanările și descoperirile în curs cu progres, viteză, timp rămas estimat, buton „Oprește”, avertisment „posibil blocat” după 5 minute fără activitate în jurnal, lista „Terminate recent” și „Necesită atenție” (URL-uri cu eroare/în așteptare, produse fără brand sau categorie, alias-uri de confirmat, candidați de revizuit, surse cu avertismente). Doar citire din tabelele existente, fără migrare. `services/activity_service.py`, `routes/activity.py`, `static/js/activity.js`, `tests/test_activity.py` (7). **Local, nepublicat.** |
| 2026-12-25 | Panou „Toate sursele” + scanare doar de imagini | **Publicat pe serverul dedicat 2026-12-25 (migrarea `b9d4f2a6c183` aplicată; 2026-12-26 + parametrul `mode` în MCP, detectarea paginii anti-bot, jobul `images` ignorat în „ultima scanare” a sănătății surselor).** (1) Pagina Activitate are tabelul „Toate sursele”: stare acum (scanare %, imagini %, posibil blocat), produse, % cu preț, % cu imagine, URL-uri în așteptare/eroare, ultima rulare, acțiuni (Scanare, Produse filtrate, Imagini). Coloana „Acum” și în Competitori și Scanare site-uri. (2) **Scanare doar imagini:** `POST /scraping/<cod>/start` cu `{"mode":"images"}` deschide doar paginile produselor deja scanate fără imagine și salvează imaginea; nu schimbă prețul, titlul, istoricul de preț sau starea URL-ului; nu cere selectorul de titlu; același ritm, aceeași oprire de siguranță. Migrare nouă `b9d4f2a6c183` (`scraping_jobs.mode`, implicit „full”). (3) Produse: titlul e link spre detaliu (și la încărcarea „Toate”), miniatura apare și la încărcarea „Toate”, detaliul spune de ce lipsește imaginea. Teste: `tests/test_image_only_scan.py` (4). Produsele din import CSV fără URL nu pot primi imagine. |
| 2026-12-26 | DP3 + DP4: completare câmpuri goale, filtre în lista de produse | (1) `POST /scraping/<cod>/start` cu `{"mode":"fields"}` (și `mode=fields` în MCP) deschide paginile produselor deja scanate cu cel puțin un câmp gol (imagine, descriere, categorie, unitate, disponibilitate, GTIN, specificații) și completează DOAR golurile; nu schimbă prețul, titlul, SKU-ul, brandul, istoricul de preț sau starea URL-ului și nu suprascrie nimic existent. Buton „Completează câmpuri” în Activitate și pe pagina sursei; jobul nu intră în „ultima scanare” a sănătății surselor. (2) Lista de produse: filtre brand, categorie (conține), preț de la–până la, „fără …” (preț, imagine, descriere, categorie, brand, GTIN, unitate, disponibilitate, specificații), „scanat înainte de”; se propagă la încărcarea „Toate”. Teste: `tests/test_product_comparison_fields.py` (14); `tests/test_screens_l2.py` actualizat (numărul de filtre secundare 4 → 10, 4 → 8). Neverificat pe site-uri reale. |
| 2026-12-26 | DP1 + DP2: câmpuri de produs pentru comparare | **Publicat pe dedicat 2026-12-26 (migrarea `c8e1a5f3d927` aplicată, copie DB înainte).** Produs: `moneda`, `pret_vechi`, `unitate`, `disponibilitate`, `gtin`, `mpn`, `specificatii` (JSON). Config sursă: selectori opționali `unitate`, `stoc`, `pret_vechi`, `specificatii` (formular, test, MCP). Scanerul le ia din JSON-LD/microdata, apoi din selector, apoi (unitate, monedă) din textul prețului; descrierea nu mai e tăiată la 300 și ia și valoarea din JSON-LD; GTIN/MPN nu se mai aruncă; o scanare mai săracă nu șterge ce se știa, iar prețul vechi dispare când pagina are preț fără reducere. Detaliul produsului arată câmpurile noi; Activitate are „Completitudinea datelor” pe sursă. Teste: `tests/test_product_comparison_fields.py` (12), 264 țintite trec. Neverificat pe site-uri reale. |
| 2026-12-26 | Specificație: date de produs complete, comparare, dispozitive | **Doar document, nimic implementat.** [Specificatie_date_produs_comparare.md](Specificatie_date_produs_comparare.md): catalogul de câmpuri țintă (monedă, preț vechi, unitate de măsură, stoc, GTIN/MPN, specificații, categorie, imagini, ultima scanare), acoperirea reală pe surse, funcțiile necesare și etapele DP1–DP7. Pilot imagini: CMP007 207/247 cu selector `img[src*="/nagykep/"]`; CMP002 și CMP005 extrag imaginea automat (netrecute); CMP001 blocat anti-bot, CMP004 certificat expirat. Așteaptă deciziile §7 ale proprietarului. |
