# Strategie — descoperirea produselor noi ale brandurilor din catalog

**Stare:** PROPOSED, revizia 2 — 2026-12-22. Nu autorizează cod, schemă, migrare sau scraping pe date
reale; fiecare etapă cere aprobare separată.
**Proprietar:** proprietarul SCAN-PROD.
**Magazin țintă inițial:** panoucomanda.ro (WooCommerce). Strategia rămâne valabilă pentru orice magazin
propriu configurat ca sursă `own`.
**Relații:** `README.md` (fluxul existent), `AGENTS.md` (reguli), `Profil_adoptare_CAPINA.md`.
**Documente de detaliu:** [Analiză arhitectură](Analiza_arhitectura_pentru_descoperire.md) ·
[Analiza datelor existente](Analiza_date_existente_2026-12-22.md) ·
[Specificație relații](Specificatie_relatii_brand_categorie.md) ·
[Specificație CSV WooCommerce](Specificatie_CSV_WooCommerce.md)

**Ce s-a schimbat față de revizia 1:** analiza datelor a arătat că produsele scanate nu au categorie și că
brandul extras e uneori greșit. Revizia 2 încadrează produsele **după pagina de categorie din care au fost
descoperite**, stabilește brandul **după dicționarul brandurilor proprii**, recunoaște același produs
**după brand + cod de model** și introduce un **audit de sursă** obligatoriu înainte de descoperire.

---

## 1. Problema

Magazinul are **produse**, **categorii** și **branduri**. Brandurile vândute au mai multe produse decât
avem pe site. Vrem să le descoperim pe cele care lipsesc, dar **nu pe toate**, ci doar:

1. produsele care intră în **categoriile existente**, pentru brandurile vândute în acele categorii;
2. produsele **uzuale**, adică cele care apar și pe alte site-uri din domeniul categoriei.

Rezultatul este o listă revizuită de produse noi, fiecare cu brand și categorie existentă, încărcată pe
site întâi prin export CSV, ulterior automat.

## 2. Concepte și reguli

| Concept | Definiție |
| --- | --- |
| **Catalog propriu** | Produsele, categoriile și brandurile magazinului (sursa `own`). Referința pentru tot ce urmează. |
| **Dicționarul de branduri** | Brandurile din catalogul propriu, cu variantele lor de scriere (alias-uri). Doar aceste branduri intră în descoperire. |
| **Matricea brand–categorie** | Perechile (brand, categorie) din catalogul propriu, ajustabile de operator. Brandul B se extinde doar în categoriile C din matrice. |
| **Site din domeniu** | Un site extern (sursa `competitor`), relevant pentru una sau mai multe categorii. |
| **Pagină-țintă** | Un URL de categorie (sau de brand) de pe un site din domeniu, legat de o categorie proprie. Produsele descoperite de acolo primesc categoria proprie. |
| **Apariție** | Un produs găsit pe un site din domeniu: URL, titlu, brand, cod de model, preț, data. Un rând în `competitor_products`. |
| **Candidat** | Un produs unic al unui brand, rezultat din gruparea aparițiilor de pe mai multe site-uri. |
| **Uzanță** | Pe câte site-uri distincte din domeniul categoriei apare un candidat. Criteriul principal de selecție. |

**Reguli (de confirmat de proprietar):**

- **R1. Doar categorii existente.** Nu se creează categorii automat.
- **R2. Doar perechi din matrice.** Un brand cu multe produse descoperite nu aduce produse în categorii în
  care nu îl vindem.
- **R3. Doar produse care lipsesc.** Un candidat recunoscut ca produs propriu nu e nou.
- **R4. Uzanță minimă.** Candidatul e propus doar dacă apare pe cel puțin **N site-uri distincte** ale
  categoriei. Valoarea inițială este **N = 2**, configurabilă pe categorie.
- **R5. Doar surse auditate.** Un site intră în descoperire numai după ce auditul de sursă (§3.3) e aprobat.
- **R6. Decizia e umană.** Nimic nu ajunge pe site fără aprobarea operatorului.

## 3. Fluxul

```text
 [1] Catalog propriu (CSV WooCommerce) ─► [2] Dicționar de branduri + matrice brand–categorie
                                                     │
 [3] Site-uri din domeniu: audit de sursă + pagini-țintă legate de categoriile proprii
                                                     │
                                                     ▼
 [4] Descoperire: pentru fiecare categorie C, parcurge paginile-țintă ale fiecărui site;
     păstrează produsele ale căror branduri sunt în matrice pentru C
                                                     │  apariții (cu categoria C și brandul din dicționar)
                                                     ▼
 [5] Consolidare: apariții ─► candidați (GTIN → brand + MPN → brand + cod de model)
                                                     │
                                                     ▼
 [6] Filtrare R1–R4 și ordonare după uzanță
                                                     │  candidați propuși
                                                     ▼
 [7] Revizuire operator ─► [8] Export CSV WooCommerce (ciorne) ─► ulterior [9] încărcare automată
```

### 3.1. Catalogul propriu

- Sursa: exportul CSV de produse din WooCommerce (Produse → Export), importat cu maparea coloanelor.
  Formatul este descris în [Specificație CSV](Specificatie_CSV_WooCommerce.md) §2.
- panoucomanda.ro se înregistrează ca sursă `own` nouă, separată de pompesubmersibileprofesionale.ro.
- Categoriile se importă **ierarhic și multiple**, ca în WooCommerce (câmpul actual `categorie`, un singur
  text de 120 de caractere, nu ajunge).
- Catalogul se reimportă înaintea fiecărei rulări.

### 3.2. Dicționarul de branduri și matricea

- Brandurile catalogului propriu sunt referința. Variantele de scriere („IBO”, „IBO POLONIA”, „IPRO
  PROFESSIONAL IBO POLONIA”) se leagă de același brand prin alias-uri propuse automat și confirmate de
  operator ([Specificație relații](Specificatie_relatii_brand_categorie.md) §2).
- Matricea se calculează din catalog: (brand, categorie, număr de produse proprii). Operatorul poate
  exclude o pereche sau adăuga una nouă, pentru extindere intenționată. Opțional, un plafon de propuneri
  pe rulare.

### 3.3. Site-urile din domeniu: audit și pagini-țintă

**Auditul de sursă (obligatoriu, R5).** Pentru fiecare site nou:

1. se testează 5–10 pagini de produs (`test_scrape_url`, `diagnose_product_metadata`);
2. se verifică faptul că brandul extras e real, nu numele site-ului sau o valoare fixă din temă;
3. se verifică faptul că paginile detectate sunt de produs, nu de categorie;
4. se notează ce date structurate oferă site-ul (JSON-LD `Product`, `brand`, `mpn`, `gtin`,
   `BreadcrumbList`);
5. se stabilește politica de acces: `robots.txt` respectat, pauză între cereri, volum maxim;
6. rezultatul: `aprobat` sau `de corectat`, cu data și observațiile.

Analiza datelor existente arată de ce e necesar: pe două site-uri brandul extras era greșit, iar unul a
scanat pagini de categorie în loc de produse.

**Paginile-țintă (varianta principală de încadrare).** Pentru fiecare categorie proprie C și fiecare site,
operatorul indică unul sau mai multe URL-uri de categorie de pe acel site care corespund lui C. Se face o
singură dată și se verifică ușor vizual. Opțional se pot adăuga pagini de brand (`/brand/<slug>/`), legate
tot de C.

**Variante secundare**, pentru site-urile fără pagini de categorie potrivite:

- sitemap-ul de produse cu filtru de URL, cu încadrarea după breadcrumb (JSON-LD `BreadcrumbList`) și
  maparea textului de categorie la C ([Specificație relații](Specificatie_relatii_brand_categorie.md) §4);
- căutarea site-ului (`?s=<brand>`), cu volum limitat și încadrare prin aceeași mapare.

Încadrarea prin variantele secundare e doar `propus` până la confirmarea mapării de către operator.

### 3.4. Descoperirea

- Pentru fiecare categorie C, se parcurg paginile-țintă ale fiecărui site auditat
  (`discover_category_product_urls_v2` pornește deja de la un URL de categorie), apoi se extrag paginile
  de produs găsite.
- **Brandul fiecărei apariții** se stabilește în ordinea: JSON-LD `brand` → alias din dicționar găsit în
  titlu → selectorul de brand (respins dacă e numele site-ului sau o valoare fixă pe tot site-ul).
- Se păstrează doar aparițiile cu brand din dicționar și cu perechea (brand, C) activă în matrice.
  Restul se ignoră.
- **Codul de model** se extrage din datele structurate (`mpn`, `sku`), din „SKU: …” din titlu și cu
  `extract_model` din titlu. Titlurile din domeniu conțin de regulă tipul produsului, brandul, modelul și
  parametrii tehnici.
- Câmpuri noi la apariție: `mpn`, `gtin`, `model_code`, `discovery_run_id`, categoria proprie și pagina-țintă
  de origine.
- Un produs găsit pe pagini-țintă ale unor categorii proprii diferite intră în toate.

### 3.5. Consolidarea în candidați

Aparițiile de pe site-uri diferite se grupează în ordinea încrederii:

1. **GTIN** identic (cu cifra de control verificată);
2. **brand + MPN** normalizat;
3. **brand + cod de model** normalizat, confirmat de similaritatea titlului;
4. **brand + scor de potrivire** între pragul de revizuire și pragul sigur: doar propunere, confirmată de
   operator.

Detaliile, restricțiile și conflictele sunt în [Specificație relații](Specificatie_relatii_brand_categorie.md)
§6. Fiecare candidat reține brandul, codurile, un titlu reprezentativ, categoria proprie, aparițiile,
uzanța, prețurile minim, median și maxim și data ultimei apariții.

### 3.6. Filtrarea și ordonarea

- **R3:** un candidat e `existent` dacă se recunoaște ca produs propriu (GTIN, brand + MPN, brand + cod de
  model sau scor sigur). Între pragul de revizuire și cel sigur devine `posibil existent` și se arată
  lângă produsul propriu.
- **R4:** `usage ≥ N(C)`, altfel `sub prag` (păstrat pentru rulările următoare).
- Ordonare: uzanța, apoi acoperirea (uzanță raportată la numărul de site-uri ale categoriei), apoi
  prospețimea, apoi forța brandului la noi.

### 3.7. Revizuirea

- Stări: `propus` → `aprobat` / `respins` / `amânat`. Respingerea se memorează, ca să nu reapară.
- Operatorul confirmă sau corectează categoria, titlul, codurile și prețul propus. Lucrează pe categorie
  și brand, cu acțiuni în lot.

### 3.8. Exportul CSV

- Formatul importatorului WooCommerce, produsele ca **ciorne** (`Published = 0`), doar candidații
  `aprobat`. Detalii și validări: [Specificație CSV](Specificatie_CSV_WooCommerce.md) §3.
- La reimportul catalogului, candidații `exportat` care apar pe site trec în `publicat`.

### 3.9. Încărcarea automată (ulterior)

- Aceleași câmpuri și validări ca la CSV, tot ca ciorne, cu jurnal pe produs și reluare fără duplicate.
- Se proiectează după ce fluxul CSV a funcționat pe câteva loturi reale.

## 4. Conținutul produselor (decizie deschisă)

Titlurile, descrierile și imaginile de pe site-urile din domeniu aparțin acelor site-uri. Propunerea:

- site-urile din domeniu sunt **semnal**: produsul există, e uzual, circulă la un anumit preț, sub un cod;
- conținutul produsului nou vine din **surse oficiale ale brandului** (site-ul producătorului, cataloage,
  feed-uri de la distribuitor) sau se redactează intern;
- exportul nu include automat descrieri sau imagini copiate de pe site-urile din domeniu.

## 5. Model de date propus (de aprobat înainte de migrare)

| Tabel | Rol | Notă |
| --- | --- | --- |
| `competitors` (existent) | site-uri; `source_type` `own` / `competitor` | panoucomanda.ro ca `own` nou |
| `competitor_products` (existent) | apariții; catalogul propriu pentru sursa `own` | + `mpn`, `gtin`, `model_code`, `discovery_run_id` |
| `own_categories` (nou) | categoriile magazinului propriu, ierarhic | `parent_id`; identitate = calea completă |
| `own_product_categories` (nou) | produs propriu ↔ categorii (mai multe) | ca în WooCommerce |
| `brands` + `brand_aliases` (noi) | dicționarul de branduri | alias-uri propuse automat, confirmate manual |
| `brand_categories` (nou) | matricea | `activ` / `exclus`, `auto` / `manual`, plafon |
| `source_audits` (nou) | auditul de sursă | rezultat, data, observații, politica de acces |
| `category_target_pages` (nou) | categorie proprie ↔ URL de categorie sau de brand pe un site | varianta principală de încadrare |
| `category_mappings` (nou) | text de categorie extern → categorie proprie | doar pentru variantele secundare |
| `discovery_runs` (nou) | o rulare: categorii, site-uri, contori, erori | jurnal fără date sensibile |
| `discovered_candidates` (nou) | candidați: uzanță, prețuri, stare, decizie | |
| `candidate_sightings` (nou) | candidat ↔ apariții | |

Migrările sunt aditive și se verifică pe o bază temporară (`AGENTS.md`). Datele existente rămân neatinse,
iar monitorizarea de preț continuă neschimbată.

## 6. Etape de implementare (fiecare cu aprobare proprie)

| Etapă | Conținut | Rezultat verificabil |
| --- | --- | --- |
| **E0** | Decizii deschise (§7); exportul CSV din panoucomanda.ro; categoria pilot și site-urile ei | Document actualizat, fișier de export, listă de site-uri |
| **E1** | Import catalog propriu (categorii ierarhice multiple) + dicționar de branduri + matrice | Matricea panoucomanda.ro, cu alias-urile confirmate |
| **E2** | Audit de sursă + pagini-țintă pentru categoria pilot | Site-uri `aprobat`, pagini-țintă configurate |
| **E3** | Descoperire pe paginile-țintă + brand din dicționar + extragere cod de model, MPN, GTIN | Apariții pentru categoria pilot |
| **E4** | Consolidare în candidați + filtre R1–R4 + uzanță | Listă de candidați propuși, ordonată |
| **E5** | Ecran de revizuire (aprobă / respinge / amână, în lot) | Decizii persistate, fără reapariții |
| **E6** | Export CSV WooCommerce (ciorne) | Fișier importat de probă pe un site de test |
| **E7** | Încărcare automată | Proiectare separată, după E6 |

Pilot: **o categorie, 2–3 branduri, 3–4 site-uri din domeniu**. Datele existente din nișa de pompe pot
servi ca teren de test pentru algoritmi (consolidare după cod de model, validarea brandului), fără să se
amestece cu panoucomanda.ro.

## 7. Întrebări deschise pentru proprietar

1. Exportul catalogului din panoucomanda.ro: CSV WooCommerce și unde se ține brandul (taxonomia
   „Brands”, atribut sau alt modul)?
2. Categoria pilot și cele 3–4 site-uri din domeniu pentru ea.
3. Pragul de uzanță N: 2 pentru toate categoriile sau diferit pe categorie?
4. Contează pentru uzanță și marketplace-urile mari sau doar site-urile de nișă?
5. Sursa de conținut (descrieri, imagini) pentru produsele noi, pe brand (§4).
6. Prețul de vânzare propus: median al aparițiilor, lista de preț a distribuitorului sau manual?
7. Politica de acces la descoperire: `robots.txt` respectat (recomandat) și volumul maxim pe site.
8. Cine revizuiește și cât de des rulează descoperirea?
9. Pentru încărcarea automată (E7): direct în WooCommerce sau printr-un sistem intermediar?

## 8. Ce s-a făcut și ce a rămas

| Subiect | Stare |
| --- | --- |
| Strategia, analiza de arhitectură, specificațiile de relații și CSV | făcut (PROPOSED) |
| Analiza datelor existente (citire, 2026-12-22) | făcut; concluziile sunt integrate în revizia 2 |
| Decizii de proprietar (§7) | în așteptare |
| Exportul CSV din panoucomanda.ro | în așteptare (proprietar) |
| Categoria pilot și site-urile ei | în așteptare (proprietar) |
| Revizuirea pe eșantion a celor 1.143 de potriviri existente (pompe) | opțional; arată dacă pragul 0,85 e sigur |
| E1a (dicționar de branduri, categorii proprii, matrice) | făcut 2026-12-22; migrarea pe baza reală așteaptă aprobare |
| E1b, E2–E7 | starea curentă: [Plan de etape](Plan_etape_implementare.md) |

## 9. În afara acestui document

- Crearea automată de categorii sau branduri noi.
- Publicarea automată pe site.
- Monitorizarea prețurilor concurenței (există deja separat în aplicație).
- Standardizarea titlurilor și a descrierilor.
