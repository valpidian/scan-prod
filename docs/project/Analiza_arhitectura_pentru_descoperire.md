# Analiză — ce poate face arhitectura actuală SCAN-PROD pentru descoperirea produselor

**Stare:** analiză, 2026-12-22, pe baza codului de la commitul `e860326`. Nu modifică nimic.
**Întrebarea:** dacă înregistrăm site-urile din domeniu și catalogul panoucomanda.ro, poate SCAN-PROD să
stabilească relația produse–categorii–branduri și să propună produse noi, pe baza datelor obținute?
**Răspuns scurt:** da. Datele de bază există deja la fiecare produs scanat. Lipsesc trei piese:
o tabelă de branduri normalizate, maparea categoriilor între site-uri și sensul invers al potrivirii
(„ce au alții și noi nu avem”). Toate trei se pot construi peste structura actuală.
**Documente legate:** [Strategie](Strategie_descoperire_produse_branduri.md) ·
[Specificație relații](Specificatie_relatii_brand_categorie.md) ·
[Specificație CSV WooCommerce](Specificatie_CSV_WooCommerce.md)

---

## 1. Ce există deja și cum se folosește

| Componentă existentă | Unde | Ce ne dă pentru descoperire |
| --- | --- | --- |
| Surse `own` / `competitor` | `competitors.source_type`, `competitor_service.create_or_get_competitor` | panoucomanda.ro se adaugă ca `own`; site-urile din domeniu ca `competitor` |
| Produs scanat cu `brand` și `categorie` | `competitor_products` (text, max. 120 caractere) | materia primă pentru matrice și pentru mapare |
| Import CSV cu mapare de coloane | `csv_import_service.import_csv` (obligatoriu `sku`, `title`, `pret`; opțional `brand`, `categorie`, `descriere`, `url`) | încărcarea catalogului propriu din exportul WooCommerce |
| Descoperire URL-uri | `fetch_sitemap_urls`, `discover_category_product_urls`, `discover_category_product_urls_v2` | găsirea paginilor de produs pe un site, pe sitemap sau pe categorie |
| Extragere pagină de produs | `scrape_product_page`, `_extract_structured` (JSON-LD, microdata, OpenGraph) | SKU, titlu, preț, brand, categorie, descriere |
| Potrivire produs–produs | `scoring_engine` + `matching_rules` (SKU exact/parțial, SKU în titlu, cod model, similaritate titlu, bonus brand, interval preț) | recunoașterea aceluiași produs pe site-uri diferite |
| Asocieri confirmate | `product_associations` (pereche bidirecțională), `product_match_scores` (`pending`/`confirmed`) | dovezi „produsul X de la noi = produsul Y de la ei” |
| Asistență AI la potrivire | `ai_service` (OpenAI, Anthropic, DeepSeek) | cazurile de graniță la potrivire și la încadrare |
| Excluderi | `excluded_associations` | memoria respingerilor, ca să nu reapară |
| Export CSV | `csv_export_service.export_competitor_products` | punct de plecare pentru exportul WooCommerce |

Date observate în baza locală (citire, 2026-12-22): 7 surse (1 `own`, 6 `competitor`, toate din nișa de
pompe), 5.973 de produse scanate, 6.142 de URL-uri, 1.143 de scoruri de potrivire, 2 asocieri confirmate.
Gradul de completare a fost măsurat ulterior: vezi [Analiza datelor existente](Analiza_date_existente_2026-12-22.md).

## 2. Ce se poate deduce din date, fără informații noi

### 2.1. Matricea brand–categorie a magazinului — DA, direct

Din catalogul propriu importat: grupare după (brand normalizat, categorie) cu numărare. Este o simplă
agregare peste `competitor_products` pentru sursa `own`. Condiție: exportul să conțină brandul și
categoria (vezi [Specificație CSV](Specificatie_CSV_WooCommerce.md)).

### 2.2. Ce branduri are fiecare site din domeniu și în ce categorii — DA, direct

Aceeași agregare, pe fiecare sursă `competitor`. Ne arată, de exemplu, că un site are 40 de produse
Grundfos în „Pompe de puț” față de cele 6 ale noastre.

### 2.3. Corespondența categoriilor între site-uri — DA, se învață din asocieri

Este piesa cheie. Fiecare asociere confirmată leagă un produs propriu (cu categoria noastră) de un produs
al unui site (cu categoria lui). Pe multe asocieri, se vede statistic că „Pompe submersibile > Puț” de pe
site-ul X corespunde categoriei noastre „Pompe de puț”. Mecanismul complet, cu prag de încredere, este în
[Specificație relații](Specificatie_relatii_brand_categorie.md) §4. Cu cât sunt mai multe asocieri
confirmate, cu atât maparea se face mai mult automat. La început, câteva mapări manuale pe categorie
pornesc procesul.

### 2.4. Produsele care lipsesc — DA, prin inversarea potrivirii

Astăzi potrivirea pornește de la un produs propriu și caută echivalentul la concurență (monitorizare de
preț). Pentru descoperire, sensul se inversează: un produs al unui site, pentru un brand din matrice, care
**nu are nicio asociere** cu un produs propriu și nici un scor de potrivire peste prag, este un posibil
produs lipsă. Se refolosesc regulile și motorul de scor existente, cu altă întrebare.

### 2.5. Cât de uzual este un produs — DA, după consolidare

După gruparea aparițiilor aceluiași produs de pe site-uri diferite (cu aceleași reguli de potrivire),
uzanța este numărul de site-uri distincte pe care apare. Un produs găsit pe 4 din 5 site-uri ale
categoriei este uzual; unul găsit pe un singur site, mai puțin.

## 3. Ce lipsește în arhitectura actuală

| # | Lipsă | Efect dacă rămâne așa | Rezolvare propusă |
| --- | --- | --- | --- |
| L1 | Brandul e text liber pe produs, fără normalizare | „GRUNDFOS”, „Grundfos ”, „Grundfos A/S” devin branduri diferite | tabel `brands` cu alias-uri (spec. relații §2) |
| L2 | Categoria e un singur text de 120 de caractere | exportul WooCommerce are mai multe categorii, ierarhice („A > B, C”), care se trunchiază sau se amestecă | tabel `own_categories` ierarhic + legătură produs–categorie multiplă pentru sursa `own` |
| L3 | Nu există corespondență între categoriile site-urilor | nu putem încadra automat un produs descoperit | `category_mappings` învățat din asocieri + manual |
| L4 | Potrivirea merge doar „de la noi spre ei” | nu vedem ce lipsește | detecția lipsurilor (spec. relații §5) |
| L5 | Asocierile sunt perechi, nu grupuri | același produs pe 5 site-uri înseamnă până la 10 perechi, fără un „produs unic” | `discovered_candidates` + `candidate_sightings` |
| L6 | Nu se extrag `mpn` și `gtin` | consolidarea se bazează doar pe SKU-ul site-ului (diferit de la un site la altul) și pe titlu | extragere din JSON-LD, câmpuri noi |
| L7 | Scrapingul pornește de la o listă de URL-uri sau o categorie, nu de la un brand | nu putem cere „produsele Grundfos din categoria X de pe site-ul Y” | configurare pe site a metodei de căutare a brandului (strategie §3.3) |
| L8 | `respect_robots` este `false` implicit | risc de acces nedorit la descoperire | `true` implicit pentru descoperire (decizie proprietar) |
| L9 | Exportul CSV nu are formatul WooCommerce | nu se poate importa direct pe site | export dedicat (spec. CSV §3) |

## 4. Concluzie

Arhitectura actuală (monolit Flask, servicii separate, scraping configurabil, motor de reguli, asocieri,
AI opțional) **este potrivită**. Descoperirea se adaugă ca un modul nou (`app/features/discovery`), cu
servicii proprii, peste aceleași tabele de produse. Nu e nevoie de rescrierea părților existente.
Monitorizarea de preț continuă să funcționeze neschimbată.

Riscul principal nu e tehnic, ci de **calitatea datelor**: cât de des au produsele scanate brandul și
categoria completate și cât de bine se recunoaște același produs pe site-uri diferite. De aceea, prima
etapă propusă este o măsurare, nu cod nou.

## 5. Ce trebuie verificat înainte de implementare

| Verificare | Cum | Stare |
| --- | --- | --- |
| Procentul de produse scanate cu `brand` completat, pe sursă | interogare de citire, la cererea proprietarului | **făcut 2026-12-22:** completat 100%, dar greșit la 2 surse — vezi [Analiza datelor](Analiza_date_existente_2026-12-22.md) D2 |
| Procentul cu `categorie` completată și forma ei (breadcrumb complet sau ultimul nivel) | idem | **făcut 2026-12-22:** 0% pe toate sursele — vezi D1 |
| Prezența JSON-LD `Product` cu `brand`, `mpn`, `gtin` pe site-urile din domeniu | `diagnose_product_metadata` pe 3–5 pagini de produs pe site | `NOT_RUN` |
| Exportul de produse din panoucomanda.ro: coloanele reale, unde e brandul | un export de probă | `NOT_RUN` |
| Numărul de variații de scriere ale aceluiași brand | după importul catalogului propriu | `NOT_RUN` |
