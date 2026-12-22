# Strategie — descoperirea produselor noi ale brandurilor din catalog

**Stare:** PROPOSED — document de proiectare, 2026-12-22. Nu autorizează cod, schemă, migrare sau
scraping pe date reale; fiecare etapă de mai jos cere aprobare separată.
**Proprietar:** proprietarul SCAN-PROD.
**Magazin țintă inițial:** panoucomanda.ro (WooCommerce). Strategia rămâne valabilă pentru orice alt
magazin propriu configurat ca sursă `own`.
**Relații:** `README.md` (fluxul existent), `AGENTS.md` (reguli), `Profil_adoptare_CAPINA.md`.
**Documente de detaliu:** [Analiză arhitectură](Analiza_arhitectura_pentru_descoperire.md) ·
[Specificație relații](Specificatie_relatii_brand_categorie.md) ·
[Specificație CSV WooCommerce](Specificatie_CSV_WooCommerce.md) ·
[Analiza datelor existente](Analiza_date_existente_2026-12-22.md)

> **Actualizare 2026-12-22, după analiza datelor:** categoria lipsește la toate produsele scanate, iar brandul
> extras e uneori greșit. De aceea încadrarea se face prin **legarea directă a categoriei proprii de URL-urile
> de categorie ale fiecărui site** (§3.3), brandul se stabilește prin **dicționarul brandurilor proprii**
> (§3.4), iar fiecare site trece printr-un **audit de sursă** înainte de descoperire. Detalii în
> [Analiza datelor existente](Analiza_date_existente_2026-12-22.md) §3.

---

## 1. Problema

Magazinul are **produse**, **categorii** și **branduri**. Brandurile pe care le vindem au mai multe produse
decât avem pe site. Vrem să le descoperim pe cele care lipsesc, dar **nu pe toate**. Vrem doar:

1. produsele care intră în **categoriile pe care le avem deja**, pentru brandurile vândute în acele categorii;
2. produsele **uzuale**, adică cele care apar și pe alte site-uri din domeniul categoriei respective.

Rezultatul final este o listă revizuită de produse noi, fiecare cu brand și categorie existentă, pe care o
încărcăm pe site: întâi prin export CSV, ulterior printr-o încărcare automată.

## 2. Concepte și reguli de bază

| Concept | Definiție |
| --- | --- |
| **Catalog propriu** | Produsele, categoriile și brandurile magazinului (sursa `own`). Este referința pentru tot ce urmează. |
| **Relația brand–categorie** | Perechile (brand, categorie) existente în catalogul propriu: brandul B este vândut în categoria C dacă există cel puțin un produs propriu B în C. Aceasta este **matricea permisă**. |
| **Site din domeniu** | Un site extern (sursa `competitor`) relevant pentru una sau mai multe categorii. Un site poate fi relevant pentru o categorie și irelevant pentru alta. |
| **Apariție** | Un produs găsit pe un site extern (URL, titlu, brand, cod, preț, categorie de pe acel site, data). Corespunde unui rând din `competitor_products`. |
| **Candidat** | Un produs unic al unui brand, rezultat din gruparea aparițiilor de pe mai multe site-uri. Un candidat are una sau mai multe apariții. |
| **Uzanță** | Pe câte site-uri distincte din domeniul categoriei apare un candidat. Este criteriul principal de selecție. |

**Reguli (propuse, de confirmat de proprietar):**

- **R1. Doar categorii existente.** Un candidat se încadrează numai într-o categorie existentă. Nu se creează
  categorii noi automat. Candidații care nu se potrivesc niciunei categorii rămân „fără categorie” și nu
  se exportă.
- **R2. Doar perechi permise.** Un candidat (brand B, categorie C) este eligibil numai dacă perechea (B, C) se
  află în matricea permisă. Un brand cu multe produse descoperite nu aduce produse în categorii în care nu
  îl vindem.
- **R3. Doar produse care lipsesc.** Un candidat care se potrivește cu un produs propriu existent (după
  cod, apoi după titlu) nu este produs nou. Se poate marca drept „existent”, ca informație de preț.
- **R4. Uzanță minimă.** Un candidat devine propus doar dacă apare pe cel puțin **N site-uri distincte** din
  domeniul categoriei. N este configurabil per categorie; valoarea inițială propusă este **2**.
- **R5. Decizia este umană.** Nimic nu ajunge pe site fără aprobarea unui operator, produs cu produs sau
  în lot.

## 3. Fluxul propus

```text
 [1] Catalog propriu ──► [2] Matricea brand–categorie
                                   │
 [3] Site-uri din domeniu pe categorii + maparea categoriilor externe
                                   │
                                   ▼
 [4] Descoperire: pentru fiecare pereche permisă (B, C), caută produsele lui B pe site-urile lui C
                                   │  apariții
                                   ▼
 [5] Consolidare: apariții ─► candidați (grupare după brand + cod / titlu normalizat)
                                   │
                                   ▼
 [6] Filtrare: R1 categorie, R2 pereche permisă, R3 lipsește din catalog, R4 uzanță ≥ N
                                   │  candidați propuși, ordonați după uzanță
                                   ▼
 [7] Revizuire operator: aprobă / respinge / amână; completează datele lipsă
                                   │  produse aprobate
                                   ▼
 [8] Export CSV WooCommerce (ciorne)  ──►  ulterior: [9] încărcare automată
```

### 3.1. Pasul 1 — catalogul propriu

- Sursa propusă pentru început: **exportul CSV de produse din WooCommerce**, importat prin importul CSV
  existent, cu maparea coloanelor. Câmpurile necesare: ID/SKU, titlu, brand, categorie sau categorii,
  cod producător, GTIN/EAN (dacă există), preț, stare.
- Magazinul se înregistrează ca sursă `own` separată (de exemplu `panoucomanda.ro`), distinctă de sursa
  `own` existentă (pompesubmersibileprofesionale.ro).
- Catalogul propriu se reîmprospătează la fiecare rulare, ca matricea să reflecte situația curentă.
- **De decis:** unde se ține brandul în WooCommerce (atribut `pa_brand`, taxonomie de brand sau meta) și
  dacă un produs poate avea mai multe categorii (în WooCommerce da; propunerea este să conteze toate).

### 3.2. Pasul 2 — matricea brand–categorie

- Se calculează automat din catalogul propriu: (brand, categorie, număr de produse proprii).
- Operatorul o poate ajusta:
  - **exclude** o pereche (vindem accidental un singur produs, nu vrem extindere);
  - **adaugă** o pereche (vrem să extindem un brand într-o categorie existentă în care încă nu are produse).
- Fiecare pereche are o stare `activ` / `exclus` și, opțional, un plafon de produse noi pe rulare.

### 3.3. Pasul 3 — site-urile din domeniu și maparea categoriilor

- Fiecare categorie proprie are lista ei de site-uri din domeniu (relație categorie ↔ site). Un site se
  adaugă o singură dată ca sursă `competitor` și se leagă de una sau mai multe categorii.
- Pentru fiecare site se configurează **cum se caută un brand**, în ordinea preferinței:
  1. pagina de brand a site-ului (de exemplu `/brand/<slug>/`), dacă există;
  2. pagina de categorie a site-ului (`discover_category_product_urls_v2`, care acceptă `url_filter`),
     cu filtrarea după brand la extragere, pentru că funcția nu filtrează acum după brand;
  3. sitemap-ul de produse cu filtru de URL (`fetch_sitemap_urls` + `url_filter`);
  4. căutarea site-ului (`?s=<brand>`), ultima variantă, cu volum limitat.
- **Varianta principală (după analiza datelor):** fiecare categorie proprie se leagă de unul sau mai multe
  URL-uri de categorie pe fiecare site. Produsele descoperite pornind de la acele pagini primesc direct
  categoria proprie, fără mapare de text.
- **Maparea categoriilor externe** (varianta secundară, pentru site-urile scanate prin sitemap): textul de categorie de pe fiecare site (de exemplu „Pompe submersibile
  > Pompe de puț”) se leagă manual de o categorie proprie. Fără mapare, apariția rămâne neîncadrată.
  Maparea se face o dată și se refolosește la rulările următoare.

### 3.4. Pasul 4 — descoperirea

- Pentru fiecare pereche permisă (B, C) se rulează căutarea lui B pe site-urile lui C, cu configurația de
  scraping existentă: întârziere, reîncercări, timeout, blocarea resurselor.
- Pentru fiecare pagină de produs se extrag câmpurile existente: SKU, titlu, preț, brand, descriere,
  categorie. Se extrag cu prioritate **datele structurate** (JSON-LD `Product`: `brand`, `mpn`, `gtin`,
  `sku`). `_extract_structured` citește deja JSON-LD și microdata; extragerea lui `mpn` și `gtin` trebuie
  adăugată. Aceste date dau un cod stabil pentru consolidare.
- **Câmpuri noi necesare la apariție:** `mpn` (cod producător), `gtin`, `discovery_run_id` și perechea
  (brand, categorie) care a declanșat căutarea.
- Brandul se stabilește prin dicționarul brandurilor proprii: JSON-LD `brand`, apoi alias-urile găsite în
  titlu, apoi selectorul (respins dacă e numele site-ului sau o valoare fixă pe tot site-ul).
- Se păstrează doar aparițiile al căror brand corespunde brandului căutat.
  Celelalte se ignoră, fiind zgomot de căutare.
- **Politică de acces** (recomandare, de confirmat): pentru descoperire, `respect_robots = true` (acum
  implicit `false`), un volum mic pe site și o pauză între cereri. Se descoperă doar pagini publice de
  produs.

### 3.5. Pasul 5 — consolidarea în candidați

Gruparea aparițiilor de pe site-uri diferite care reprezintă același produs, în ordinea încrederii:

1. **GTIN** identic, cel mai sigur;
2. **brand + MPN** normalizat (fără spații, cratime sau majuscule);
3. **brand + titlu normalizat**, prin motorul de potrivire existent (`scoring_engine`, `matching_rules`),
   cu scor peste prag și confirmare umană pentru scorurile de graniță.

Fiecare candidat reține: brandul, codul (GTIN/MPN), un titlu reprezentativ, categoria proprie propusă (din
maparea categoriilor), lista aparițiilor, **uzanța** (numărul de site-uri distincte), prețul minim, median
și maxim, și data ultimei apariții.

### 3.6. Pasul 6 — filtrarea și ordonarea

- Se aplică R1–R4. Candidatul care trece primește starea `propus`.
- Se verifică dacă există deja în catalogul propriu (R3), cu aceeași ordine: GTIN, brand + MPN, titlu. Dacă
  există, starea devine `existent` și nu se exportă.
- Ordonarea pentru revizuire: întâi uzanța, apoi numărul de apariții, apoi prețul median. Ordonarea
  răspunde la „cele mai uzuale”.

### 3.7. Pasul 7 — revizuirea

- Stări: `propus` → `aprobat` / `respins` / `amânat`. Respingerea se reține (ca `excluded_associations`),
  ca același candidat să nu reapară la rularea următoare.
- Operatorul confirmă sau corectează categoria proprie, titlul, codurile și prețul de vânzare propus.
- Revizuirea se face pe categorie și brand, cu acțiuni în lot.

### 3.8. Pasul 8 — exportul CSV

- CSV în formatul importatorului de produse WooCommerce: `Type`, `SKU`, `Name`, `Published`,
  `Categories`, `Regular price`, `Description`, `Short description`, `Images`, atributul de brand, GTIN.
- Produsele se exportă **nepublicate** (`Published = 0`, ciorne), pentru verificarea finală pe site.
- Exportul conține doar produsele `aprobat`; după export devin `exportat`, cu data și fișierul.

### 3.9. Pasul 9 — încărcarea automată (ulterior)

- Varianta propusă: încărcare prin API-ul WooCommerce sau printr-un canal existent de integrare a
  magazinului, tot ca **ciorne**, cu jurnal pe produs și reluare sigură (fără duplicate la reîncercare).
- Se proiectează separat, după ce fluxul CSV a funcționat pe câteva loturi reale.

## 4. Conținutul produselor (decizie importantă, deschisă)

Titlurile, descrierile și imaginile de pe site-urile din domeniu aparțin acelor site-uri. Propunerea:

- site-urile din domeniu se folosesc **ca semnal**: că produsul există, că e uzual, la ce preț circulă și
  sub ce cod;
- conținutul produsului nou (descriere, imagini, fișe tehnice) se ia din **surse oficiale ale brandului**
  (site-ul producătorului, cataloage, feed-uri de la distribuitor) sau se redactează intern;
- exportul CSV nu include automat descrieri sau imagini copiate de pe site-urile din domeniu.

**De decis de proprietar:** sursa de conținut acceptată pentru fiecare brand.

## 5. Model de date propus (de aprobat înainte de migrare)

Se refolosesc tabelele existente. Se adaugă doar ce lipsește:

| Tabel | Rol | Notă |
| --- | --- | --- |
| `competitors` (existent) | site-uri; `source_type` `own` / `competitor` | panoucomanda.ro ca `own` nou |
| `competitor_products` (existent) | apariții, plus catalogul propriu pentru sursa `own` | + `mpn`, `gtin`, `discovery_run_id` |
| `own_categories` (nou) | categoriile magazinului propriu | ierarhie prin `parent_id` |
| `brands` (nou) | branduri normalizate, cu alias-uri | „Grundfos” = „GRUNDFOS” = „grundfos” |
| `brand_categories` (nou) | matricea permisă | `status` activ/exclus, `origin` auto/manual, plafon |
| `category_sources` (nou) | categorie ↔ site din domeniu + metoda de căutare a brandului | |
| `category_mappings` (nou) | categorie de pe site extern → categorie proprie | |
| `discovery_runs` (nou) | o rulare: perechi acoperite, contori, erori | jurnal fără date sensibile |
| `discovered_candidates` (nou) | candidați consolidați; uzanță, prețuri, stare, decizie | |
| `candidate_sightings` (nou) | legătură candidat ↔ apariții (`competitor_products`) | |

Migrările sunt aditive și verificate pe o bază temporară, conform `AGENTS.md`. Datele existente rămân
neatinse.

## 6. Etape de implementare (fiecare cu aprobare proprie)

| Etapă | Conținut | Rezultat verificabil |
| --- | --- | --- |
| **E0** | Decizii deschise (§7) | Document actualizat |
| **E1** | Import catalog propriu + calcul matrice brand–categorie + ecran de ajustare | Matricea pentru panoucomanda.ro, din CSV |
| **E2** | Site-uri pe categorii + maparea categoriilor externe | Configurare pentru 1–2 categorii pilot |
| **E3** | Descoperire per pereche (B, C) + câmpuri `mpn`/`gtin` | Apariții pentru categoriile pilot |
| **E4** | Consolidare în candidați + filtre R1–R4 + scor de uzanță | Listă de candidați propuși, ordonată |
| **E5** | Ecran de revizuire (aprobă / respinge / amână, în lot) | Decizii persistate, fără reapariții |
| **E6** | Export CSV WooCommerce (ciorne) | Fișier importat de probă pe un site de test |
| **E7** | Încărcare automată | Proiectare separată, după E6 |

Pilot propus: **o categorie și 2–3 branduri**, cu 3–4 site-uri din domeniu.

## 7. Întrebări deschise pentru proprietar

1. Cum se exportă catalogul propriu din panoucomanda.ro (CSV WooCommerce sau alt canal) și unde e brandul?
2. Pragul de uzanță N: 2 site-uri pentru toate categoriile sau diferit pe categorie?
3. Contează pentru uzanță și un singur site foarte mare (de exemplu un marketplace) sau doar site-urile de
   nișă?
4. Sursa de conținut (descrieri, imagini) pentru produsele noi, pe brand (§4).
5. Prețul de vânzare propus: din prețul median al aparițiilor, din lista de preț a distribuitorului sau
   manual?
6. Respectarea `robots.txt` și volumul maxim de cereri pe site la descoperire.
7. Cine revizuiește și cât de des rulează descoperirea (manual sau periodic)?
8. Pentru încărcarea automată (E7): direct în WooCommerce sau printr-un sistem intermediar?

## 8. În afara acestui document

- Crearea automată de categorii sau branduri noi.
- Publicarea automată pe site.
- Monitorizarea continuă a prețurilor concurenței (există deja separat în aplicație).
- Standardizarea titlurilor și a descrierilor.
