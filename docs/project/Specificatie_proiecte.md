# Specificație — proiecte (magazine proprii alimentate de SCAN-PROD)

**Stare:** PROPOSED — 2026-12-22. Nu autorizează cod, schemă, migrare, scanare pe site-uri reale, commit sau
push. Fiecare increment (§10) cere aprobare separată.
**Proprietar:** proprietarul SCAN-PROD.
**Relații:** [Strategie descoperire](Strategie_descoperire_produse_branduri.md) ·
[Specificație relații](Specificatie_relatii_brand_categorie.md) ·
[Specificație CSV WooCommerce](Specificatie_CSV_WooCommerce.md) · [Plan de etape](Plan_etape_implementare.md) ·
`AGENTS.md`.

---

## 1. De ce

Proprietarul are sau va avea **mai multe magazine proprii** (panoucomanda.ro este primul). Pentru fiecare
vrea să:

1. aleagă ce **competitori** (și furnizori) se scanează pentru el;
2. țină separat **catalogul, categoriile, brandurile vândute și candidații** fiecărui magazin;
3. păstreze **toată relația** dintre ele: ce sursă a alimentat ce candidat, ce s-a aprobat, ce s-a exportat.

Astăzi schema nu are noțiunea de magazin. Categoriile proprii, matricea brand–categorie, paginile-țintă,
rulările de descoperire și candidații sunt globale. Cu două magazine s-ar amesteca. Panoucomanda.ro nu se
scanează: catalogul lui intră prin import CSV, iar el primește produse, nu prețuri.

## 2. Structura dorită

```
Proiect (un magazin propriu, ex. panoucomanda.ro)
 ├─ Prezentarea site-ului ..... scan de pornire; completează restul (§6)
 ├─ Catalog propriu ........... import CSV; fără URL-uri de scanat
 ├─ Categorii proprii ......... ierarhice, ale proiectului
 ├─ Branduri vândute .......... matrice brand–categorie, pe categoriile proiectului
 ├─ Surse de comparare ........ competitori / furnizori aleși pentru proiect  ──► scanați
 ├─ Pagini-țintă .............. categorie proprie ↔ pagină de categorie la o sursă
 ├─ Descoperire ............... rulări → apariții → candidați
 ├─ Revizuire ................. aprobă / respinge / amână
 └─ Exporturi ................. istoric CSV (E6), apoi încărcări automate (E7)
```

Un competitor este scanat **o singură dată**, indiferent câte proiecte îl folosesc. Prețurile și produsele
lui sunt date comune; proiectul decide doar dacă îl ține în lista lui de surse și cu ce rol.

## 3. Concepte

| Concept | Înseamnă | Observație |
|---|---|---|
| **Proiect** | un magazin propriu pe care îl alimentăm | entitate nouă, `projects` |
| **Catalog al proiectului** | produsele magazinului, importate din CSV | stocate ca `competitor_products` ale unei surse de tip `catalog` |
| **Sursă de comparare** | competitor sau furnizor scanat, ales pentru proiect | legătură `project_sources`; rol `comparator`, `discovery`, `supplier` |
| **Sursă `own` scanată** | magazin propriu ale cărui prețuri se urmăresc (cazul actual) | rămâne posibilă; un proiect poate avea una |
| **Proiect activ** | proiectul pe care lucrează operatorul acum | ales din bara de sus, păstrat în sesiune |

### 3.1. Resurse bifabile pe proiect

Fiecare proiect are opțiuni (`projects.capabilities`, listă fixă) care spun ce funcții folosește:

| Resursă | panoucomanda.ro (propus) | Alt proiect cu prețuri urmărite |
|---|---|---|
| Descoperire de produse noi (pașii 10–13) | da | da |
| Export CSV (pasul 15, E6) | da | da |
| Scanare de prețuri pe catalogul propriu | **nu** | da |
| Asociere produse proprii ↔ competitori (pașii 6–9) | **nu** | da |
| Alerte de preț | **nu** | da |

Resursele debifate nu apar în meniul și în ghidul proiectului respectiv și nu se calculează pentru el.

## 4. Model de date (aditiv)

Toate schimbările sunt noi sau nulabile; nicio coloană existentă nu se șterge sau schimbă de tip.

### 4.1. Tabele noi

| Tabel | Câmpuri principale |
|---|---|
| `projects` | `id`, `code` (unic, scurt), `name`, `platform` (`woocommerce`), `site_url`, `catalog_source_id` → `competitors.id` (nulabil), `capabilities` (JSON, listă fixă), `is_active`, `created_at`, `updated_at` |
| `project_sources` | `project_id`, `competitor_id`, `role` (`comparator`/`discovery`/`supplier`), `is_active`, `created_at`; unic pe (`project_id`, `competitor_id`, `role`) |
| `project_exports` | `id`, `project_id`, `kind` (`csv`/`upload`), `created_at`, `created_by`, `candidate_count`, `file_name`, `file_sha256`, `status`. Fără conținutul fișierului în baza de date |

### 4.2. Coloane noi pe tabele existente

| Tabel | Coloană | Rol |
|---|---|---|
| `own_categories` | `project_id` (FK, apoi obligatorie după backfill) | categoriile aparțin proiectului; identitatea devine (`project_id`, cale completă) |
| `discovery_runs` | `project_id` | rularea se face pentru un proiect |
| `discovered_candidates` | `project_id` | candidatul aparține proiectului; unicitatea de consolidare devine pe proiect |
| `scraping_jobs` | `project_id` (nulabil) | doar informativ: în numele cui a pornit scanarea |
| `competitors` | valoare nouă `source_type = 'catalog'` | catalog importat, exclus din orice listă de scanare |

Rămân **globale** și neschimbate: `competitors` (scanate o dată), `competitor_products` ale competitorilor,
`price_history`, `brands`, `brand_aliases` (dicționarul de branduri este comun; ce brand se vinde în ce
categorie rezultă din matricea de pe categoriile proiectului), `source_audits` (un site e potrivit sau nu,
indiferent de proiect).

Prin urmare `brand_categories`, `own_product_categories`, `category_target_pages` se leagă de proiect prin
categorie și nu au nevoie de coloană proprie. Interogările lor se filtrează prin `own_categories.project_id`.

### 4.3. Reguli de coerență

- Toate înregistrările legate de un candidat (categorie, pagină-țintă, rulare) trebuie să aparțină **aceluiași
  proiect**; serviciile verifică și refuză încrucișările, iar testele le acoperă.
- Un proiect nu poate lega ca sursă de comparare sursa lui de catalog.
- Ștergerea unui proiect este refuzată dacă are candidați sau exporturi; se dezactivează (`is_active = 0`).

## 5. Ce se întâmplă cu datele existente

- Datele de azi privesc pompele și **nu aparțin proiectului „Panou comandă”**. Se grupează într-un proiect
  separat, numit provizoriu „Pompe submersibile (existent)”. Sursa `own`
  pompesubmersibileprofesionale.ro rămâne **scanată**, cu resursele de preț active.
- Toate `own_categories`, `discovery_runs` și `discovered_candidates` existente primesc `project_id` al
  acestui proiect; toți competitorii existenți devin surse de comparare ale lui. Nicio funcție de azi nu își
  schimbă comportamentul.
- **„Panou comandă”** (panoucomanda.ro) este un proiect **nou și gol**: fără categorii, fără candidați și fără
  surse de comparare moștenite. Își găsește sursele (alte site-uri decât cele de pompe) prin etapa de
  prezentare (§6) și prin adăugare manuală. Catalogul lui, o sursă `catalog`, se completează prin import CSV la
  E1b.
- **Poartă de proprietar:** migrarea și completarea pe baza reală (`instance/scan_pret.db`) nu se rulează
  fără aprobare explicită; se verifică întâi pe bază temporară: upgrade de la zero, upgrade de la versiunea
  curentă, downgrade, re-upgrade.

## 6. Etapa de prezentare a site-ului (scan de pornire)

La crearea unui proiect, întâi se **prezintă site-ul**: se rulează un scan de pornire, iar datele proiectului se
completează din rezultatul lui, după revizuire. Este etapa 0 a fiecărui proiect nou.

### 6.1. Cursul

```
Proiect nou (nume, adresă) ─► Scan de prezentare ─► Revizuire constatări ─► Aplicare în proiect
        (operatorul îl pornește)   (doar citire)     (acceptă / respinge)     (categorii, branduri, surse)
                                                                                   │
                                          Import CSV catalog (E1b) ◄───────────────┘ apoi surse de comparare
```

### 6.2. Ce descoperă scanul (doar ce arată site-ul)

| Constatare | Cum se află | Se aplică în |
|---|---|---|
| **Prezentare**: nume, descriere (meta), limbă, monedă, platformă, sitemap-uri | `site_profile_service.detect_source` (recunoaștere de platformă, sitemap) | rezumatul proiectului |
| **Dimensiune estimată**: număr de produse din sitemap | sitemap-urile găsite | rezumat |
| **Categorii**: arborele din meniu și din breadcrumb-ul unui eșantion de pagini | `category_path_service`, meniul de navigare | `own_categories` ale proiectului |
| **Branduri**: pagini de brand, atributul de producător, brandul din date structurate | `brand_resolution_service` și dicționarul | `brands`, `brand_aliases`, matricea brand–categorie |
| **Furnizori propuși**: pagini „parteneri”/„producători”, legături externe de pe paginile de brand | linkuri din pagini deja citite | `project_sources` ca ciornă, rol `supplier` |

Limite oneste: un site nu își dezvăluie de obicei furnizorii. Scanul propune doar ce se vede pe paginile lui
(legături către producători, pagini de parteneri). Competitorii și ceilalți furnizori se adaugă manual sau
din sugestiile unui agent MCP, fără căutare pe motoare externe în această etapă.

### 6.3. Reguli

- **Doar la cererea operatorului**, cu butonul „Pornește scanul”; niciodată automat. Acces extern doar la
  adresa proiectului, nu și la linkurile externe găsite (acestea se doar notează).
- Doar citire, o cerere la o pagină, fără formulare, fără autentificare, fără încărcare de resurse.
- Limite fixe: număr maxim de pagini (propus 150), pauză între cereri, un singur scan pe proiect odată,
  oprire la eroare repetată. Fără cereri în paralel.
- Respectă `robots.txt` în această etapă (cod nou; politica pentru scanarea obișnuită rămâne decizie
  deschisă) și folosește un User-Agent care se identifică.
- Se păstrează doar constatările (URL-ul de dovadă, eticheta, încrederea); nu se salvează conținutul
  paginilor. Jurnalul conține doar identificatori și coduri de eroare.
- Nimic nu intră în datele proiectului fără acceptarea operatorului. Respingerile se rețin, ca scanul
  următor să nu le repropună.
- Scanul se poate repeta (de exemplu după schimbări în magazin); constatările noi se compară cu cele
  aplicate.

### 6.4. Model de date (tabele noi)

| Tabel | Câmpuri principale |
|---|---|
| `project_site_scans` | `id`, `project_id`, `status` (`running`/`done`/`failed`/`stopped`), `started_by`, `started_at`, `finished_at`, `pages_fetched`, `max_pages`, `platform`, `error_code` |
| `project_site_findings` | `id`, `scan_id`, `project_id`, `kind` (`presentation`/`sitemap`/`category`/`brand`/`supplier`), `value`, `parent_value` (pentru categorii), `evidence_url`, `confidence`, `status` (`proposed`/`accepted`/`rejected`/`applied`) |

### 6.5. Cum completează proiectul

La „Aplică”, constatările acceptate se scriu în proiect, într-o singură tranzacție, cu rezumat în jurnal:
categoriile în `own_categories` (cu `project_id`), brandurile în dicționar (alias-uri propuse, nu confirmate)
și în matricea proiectului, furnizorii ca `project_sources` în ciornă (cu sursa creată ca `competitor`
nescanat până la audit). Aplicarea este idempotentă: o a doua rulare nu creează dubluri.

## 7. Interfață

- Meniu: secțiune „Proiecte”, în afara celor 14 pași, cu listă și pagină de proiect. Un proiect nou trece
  printr-un asistent: Identitate → Prezentarea site-ului (§6) → Revizuire → Catalog → Surse.
- Pagina de proiect, file: **Rezumat** (stare, resurse bifate), **Prezentare** (scanuri și constatări), **Catalog**, **Categorii și branduri**,
  **Surse de comparare**, **Descoperire și candidați**, **Exporturi**, **Setări**.
- Paginile noi respectă [Specificație design mobil și tabletă](Specificatie_design_mobil_tableta.md) (mobile-first).
- Selector „Proiect activ” în bara de sus. Cu un singur proiect, selectorul nu apare.
- Pașii 10–15 și paginile din `/catalog/` lucrează pe proiectul activ; fără proiect activ cer alegerea lui.
- Pasul 1–4 (surse și scanare): lista surselor se poate filtra pe proiect; scanarea rămâne pe sursă.

## 8. Integrări existente

- **Ghidul de lucru** (`guide_service.py`): faptele pentru pașii 10–15 se calculează pe proiectul activ;
  pașii debifați la resurse dispar din ghid. Interogările rămân numărători, cu bugetul de interogări testat.
- **Server MCP** (`tools/mcp_server/`, `app/services/mcp/`): uneltele de citire primesc parametrul opțional
  `project`; fără el se comportă ca acum. Nicio unealtă nouă de scriere; `propose_association` rămâne
  neschimbată.
- **Export CSV (E6)**: se face pe proiect și scrie o înregistrare în `project_exports`.
- **Permisiuni:** crearea și editarea proiectelor, a surselor lor și a exporturilor sunt doar pentru
  `admin`; `operator` poate lucra în proiectele existente (revizuire, rulări). Noul prefix `/projects` se
  adaugă la `ADMIN_PATH_PREFIXES` pentru scriere. Permisiunile existente nu se schimbă.

## 9. Reguli de securitate

- Credențialele unui magazin (la E7) se păstrează în Setări, criptate cu `FERNET_KEY`, fără fallback în clar;
  nu intră în cod, Git, jurnale sau exporturi.
- Jurnalele conțin doar identificatori de proiect, nu rânduri CSV sau conținut de produs.
- Datele de test sunt sintetice, pe baze temporare; nicio verificare nu interoghează `instance/scan_pret.db`.

## 10. Incremente propuse

| # | Conținut | Poartă |
|---|---|---|
| P1 | Modele `projects`, `project_sources`, `project_exports`; coloanele `project_id`; migrare reversibilă; proiectul pentru datele existente și backfill-ul în migrare; teste de schemă și de migrare pe bază temporară | migrarea pe baza reală: aprobare |
| P2 | Pagini „Proiecte” (listă, detaliu, creare, surse de comparare, resurse); selector de proiect activ; permisiuni | — |
| P3 | Etapa de prezentare (§6): tabelele de scan și constatări, serviciul de scan cu `fetch` injectabil (teste fără rețea), ecranul de revizuire, aplicarea în proiect | primul scan pe un site real: pornit de proprietar |
| P4 | Pașii 10–13 și `/catalog/` filtrate pe proiectul activ; verificări de coerență între entități | — |
| P5 | Ghidul pe proiect (inclusiv etapa de prezentare); MCP cu parametrul `project` | — |
| P6 | Export CSV (E6) cu istoric în `project_exports` | formatul final: exportul real de la E0 |

Ordinea P1 → P6 este obligatorie; fiecare increment lasă aplicația funcțională și suita de teste verde.

## 11. Verificări obligatorii

- Migrarea: upgrade de la zero, upgrade de la versiunea curentă, downgrade, re-upgrade, pe bază temporară.
- Izolare: două proiecte sintetice cu aceeași categorie, același brand și același competitor nu își văd
  reciproc candidații, matricea sau exporturile.
- Coerență: un candidat nu poate lega categorie, pagină-țintă sau rulare din alt proiect.
- Compatibilitate: pagina de scanare, ghidul și uneltele MCP fără parametrul `project` dau același rezultat ca
  înainte, pe proiectul implicit.
- Sursa de tip `catalog` nu apare în scanare, în sănătatea surselor și nu se poate programa.
- Scanul de prezentare: pe pagini sintetice și `fetch` fals; respectă limita de pagini, `robots.txt` și pauza; nu
  scrie în proiect fără acceptare; aplicarea e idempotentă; respingerile nu reapar; nu urmează linkuri externe.
- Resursele debifate dispar din meniu, ghid și rutele corespunzătoare.
- Controale negative: fiecare protecție de mai sus se strică pe rând și testul trebuie să pice.

## 12. Decizii rămase de la proprietar

1. Numele proiectului pentru datele de pompe (provizoriu „Pompe submersibile (existent)”).
2. Dicționarul de branduri rămâne comun tuturor proiectelor (propus) sau pe proiect?
3. Rolurile `operator` în proiecte: toate proiectele vizibile (propus) sau doar cele atribuite?
4. Un competitor care este și furnizor (`is_supplier`, rămas deschis la E0): rolul `supplier` din
   `project_sources` ține locul câmpului separat (propus) sau se adaugă și `competitors.is_supplier`?
5. Scanul de prezentare (§6): limita de pagini (propus 150), respectarea `robots.txt` (propus: da) și
   User-Agent care se identifică (propus: da).
6. Limita numărului de proiecte active, dacă există.

## 13. Neacoperit

- Încărcarea automată în magazin (E7): se specifică separat, după E6.
- Sincronizarea bidirecțională a catalogului cu WooCommerce (API): în afara acestei etape.
- Conținut (descrieri, imagini) de pe site-uri externe: nu se copiază automat (Strategie §4).
