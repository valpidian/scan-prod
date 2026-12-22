# Analiză — datele existente în SCAN-PROD și efectul asupra strategiei de descoperire

**Data:** 2026-12-22. **Metodă:** interogări doar de citire (`mode=ro`) pe `instance/scan_pret.db`, la cererea
explicită a proprietarului. Nicio scriere, nicio interogare externă.
**Documente legate:** [Strategie](Strategie_descoperire_produse_branduri.md) ·
[Analiză arhitectură](Analiza_arhitectura_pentru_descoperire.md) ·
[Specificație relații](Specificatie_relatii_brand_categorie.md)

---

## 1. Ce conține baza

Datele sunt din **19–20 mai 2026** (circa 7 luni) și acoperă nișa de **pompe**. Sursa proprie este
pompesubmersibileprofesionale.ro, nu panoucomanda.ro.

| Sursă | Tip | Produse | Brand completat | Branduri distincte | Categorie completată | URL-uri cu eroare |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| pompesubmersibileprofesionale.ro | own | 562 | 100% | 1 | 0% | 0 |
| pompesubmersibile.ro | competitor | 637 | 100% | 8 | 0% | 124 |
| hidropompe.ro | competitor | 0 | — | — | — | nescanat |
| magazinuldepompe.ro | competitor | 251 | 100% | 1 | 0% | 40 |
| micul-meserias.ro | competitor | 4.276 | 100% | 79 | 0% | 0 |
| pompe-ibo.ro | competitor | 0 | — | — | — | nescanat |
| ibo-pompa.ro | competitor | 247 | 0% | 0 | 0% | 0 |

Toate sursele se scanează prin **sitemap**, fără filtru de URL, cu `respect_robots = 0` și **fără selector de
categorie** configurat.

Potrivire și asocieri:

- `product_match_scores`: 1.143 de scoruri, toate `pending` (niciunul revizuit), cu scorul între 0,85 și
  1,00. Toate pornesc de la sursa proprie: 941 spre pompesubmersibile.ro, 103 spre ibo-pompa.ro, 99 spre
  micul-meserias.ro.
- `product_associations`: 2 asocieri confirmate.
- `ai_association_log`: 1.487 de evaluări AI (1.347 `no_match`, 138 `found`, 2 `confirmed`).
- `price_history`: 5 înregistrări.

## 2. Constatări

**D1. Categoria lipsește complet (0% pe toate sursele).** Nu s-a configurat niciun selector de categorie, iar
extragerea structurată nu a completat câmpul. Consecință: maparea categoriilor „învățată din asocieri”
(specificația relații §4) **nu are date** în forma actuală.

**D2. Brandul extras nu este de încredere, deși e completat 100%.**

| Sursă | Brand în câmpul `brand` | Brand real (din titlu) |
| --- | --- | --- |
| pompesubmersibileprofesionale.ro | SPERONI la toate cele 562 | IBO 298, SPERONI 172, STAGER 16, nerecunoscut 76 |
| magazinuldepompe.ro | „MAGAZINUL DE POMPE” la toate cele 251 (numele site-ului) | WILO 246 |
| pompesubmersibile.ro | 8 branduri, consistente cu titlurile | consistent |
| micul-meserias.ro | 79 de branduri, cu variante („IBO POLONIA”, „IPRO PROFESSIONAL IBO POLONIA”) | IBO, RURIS, HECHT etc. |

Selectorul de brand prinde uneori un element fix al paginii: logo, nume de site sau un brand afișat în
temă. Câmpul trebuie validat, nu luat ca atare.

**D3. O sursă a scanat pagini de categorie în loc de produse.** La ibo-pompa.ro, cele 247 de „produse” au
URL-uri și titluri de categorie (de exemplu „Pompe submersibile de 4" rezistente la nisip / 4SD 8-25…”).
Detecția paginii de produs trebuie verificată pe fiecare site.

**D4. Titlurile sunt bogate și utile.** Exemplu propriu: „Pompa submersibila cu agitator IBO SWQ – 2.2(kW) |
9A | 18(m) | 417(l/min) | 14.5 kg - SKU: SWQ2200”. Titlul conține tipul produsului (care sugerează
categoria), brandul, codul de model și parametrii tehnici. Codul de model este cheia practică de
consolidare (GTIN nu apare în date).

**D5. Potrivirea există, dar nu a fost revizuită.** Cele 1.143 de scoruri de cel puțin 0,85 sunt candidați
buni de asociere, încă neconfirmați. Doar 2 asocieri sunt confirmate.

**D6. Datele sunt vechi și incomplete.** Două surse n-au fost scanate niciodată, iar ultima scanare e din mai.

**D7. Nișa este alta.** Sursele actuale sunt pentru pompe (catalogul pompesubmersibileprofesionale.ro).
Pentru panoucomanda.ro trebuie înregistrate site-urile din nișa lui. Motorul se refolosește, datele nu.

## 3. Ce schimbă în strategie

### S1. Categoria vine din locul descoperirii, nu din pagina produsului

În loc să extragem textul categoriei de pe fiecare produs și apoi să-l mapăm, **legăm direct categoria
noastră C de paginile de categorie ale fiecărui site** (unul sau mai multe URL-uri pe site). Orice produs
descoperit pe o pagină legată de C primește automat categoria C.

- Configurarea se face o dată, de mână: pentru fiecare categorie proprie, câteva URL-uri de categorie pe
  fiecare site din domeniu. Este ușor de verificat vizual.
- Se refolosește `discover_category_product_urls_v2`, care pornește deja de la un URL de categorie.
- Breadcrumb-ul (JSON-LD `BreadcrumbList`) devine doar o verificare secundară, iar maparea învățată din
  asocieri rămâne pentru site-urile scanate prin sitemap.
- Un produs găsit pe pagini legate de categorii proprii diferite intră în toate, ca la WooCommerce.

### S2. Brandul se stabilește prin dicționarul brandurilor proprii, nu prin selector

- Lista brandurilor vine din catalogul propriu (export panoucomanda.ro), cu alias-uri.
- Brandul unui produs extern se stabilește, în ordine: JSON-LD `brand` → căutarea alias-urilor în titlu →
  selectorul de brand. Valoarea selectorului se respinge dacă este numele site-ului sau dacă e identică
  la peste 90% din produsele unui site cu mai multe branduri.
- Un produs fără brand din dicționar nu intră în descoperire (aplică regula R2).

### S3. Consolidarea se face după codul de model

Cheia principală devine **brand + cod de model normalizat** (`extract_model`, plus „SKU: …” din titlu,
unde există). GTIN și MPN se folosesc când apar. Similaritatea titlului rămâne pentru confirmare.

### S4. Etapă nouă înainte de descoperire: auditul de sursă

Pentru fiecare site nou, înainte de orice rulare:

1. 5–10 pagini de produs testate cu `test_scrape_url` / `diagnose_product_metadata`;
2. verificat că brandul extras e real (nu numele site-ului) și că paginile sunt de produs (nu de categorie);
3. confirmat URL-urile de categorie legate de categoriile proprii (S1);
4. rezultatul notat pe sursă: `aprobat` / `de corectat`.

Doar sursele `aprobat` intră în descoperire.

### S5. Folosim potrivirile existente ca dovezi, după revizuire

Cele 1.143 de scoruri `pending` sunt un punct de plecare pentru asocieri confirmate. O revizuire pe
eșantion (de exemplu 50 de perechi) ne spune dacă pragul 0,85 e sigur. Dacă da, pot fi confirmate în
lot și devin dovezi pentru consolidare și pentru maparea categoriilor de la S1.

## 4. Pași propuși, în ordine

| Pas | Ce | De ce |
| --- | --- | --- |
| P1 | Exportul de produse din panoucomanda.ro (CSV WooCommerce) | catalogul de referință: branduri, categorii, coduri |
| P2 | Lista site-urilor din domeniu pentru 1 categorie pilot a panoucomanda.ro | sursele pentru pilot |
| P3 | Auditul de sursă (S4) pe site-urile pilot | evităm D2 și D3 de la început |
| P4 | Legarea categoriei pilot de URL-urile de categorie ale site-urilor (S1) | încadrare fără mapare de text |
| P5 | Descoperire + consolidare după cod de model, pe pilot | primii candidați reali |
| P6 | Revizuire și export CSV de probă | validarea întregului flux |

Datele actuale despre pompe pot servi, opțional, ca teren de test pentru algoritmi (consolidare după cod
de model, validarea brandului), fără să fie amestecate cu panoucomanda.ro.
