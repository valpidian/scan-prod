# Ghid funcțional SCAN-PROD — ordinea de lucru

Data: 2026-12-22. Sursa ordinii este `workflow_steps` din `app/__init__.py`.
Meniul din stânga afișează aceeași ordine.

## 1. Modelul de lucru

Aplicația lucrează în cinci faze, parcurse în această ordine:

| Fază | Întrebarea la care răspunde | Pași |
|---|---|---|
| **1 · Obținerea produselor** | Ce produse, și în ce categorii, au furnizorii și competitorii noștri? | 1–5 |
| **2 · Compararea produselor** | Care dintre ele sunt deja în panoucomanda.ro și care sunt noi? | 6–9 |
| **3 · Descoperire produse noi** | Care produse noi merită adăugate: brandurile noastre, în categoriile noastre, uzuale? | 10–13 |
| **4 · Rezultate** | Ce descărcăm pe sursă? | 14 |
| **5 · Integrare în platforme** | Cum ajung produsele aprobate în magazin? | 15–16 |

Pașii neimplementați apar în meniu estompați, cu eticheta „în lucru · Ex”.
Etapele, dependențele și starea lor sunt în [Plan de etape](Plan_etape_implementare.md).
Fluxurile cap-coadă, limitele, situațiile frecvente și legătura cu WooCommerce: [Fluxuri, limite și situații](Fluxuri_limite_situatii_WooCommerce.md).

Regula de bază: **întâi colectăm complet, apoi comparăm.** Comparația pe categorii
nu are sens până când produsele nu au categorie și brand corecte (pasul 5).

## 2. Faza 1 · Obținerea produselor

### Pas 1 — Surse: furnizori și competitori
- Se definește fiecare site: nume, URL, cod intern și tip sursă.
- Tipul sursei este `own` (panoucomanda.ro) sau `competitor` (orice site extern).
- Mulți competitori sunt și furnizorii noștri. Deocamdată această calitate se
  notează în nume sau în observații. Un câmp separat „furnizor” este o decizie
  de model de date, încă deschisă (vezi strategia, §7).

### Pas 2 — Scanare site-uri
- Pentru fiecare sursă se configurează URL-urile de start și selectorii: titlu,
  preț, SKU, brand, categorie.
- **Categoria se preia automat** dacă selectorul `categorie` e lăsat gol.
  Ordinea surselor:
  1. selectorul configurat manual (dacă există): sursa este `selector`;
  2. breadcrumb structurat (JSON-LD `BreadcrumbList`, inclusiv în `@graph`
     Yoast/Rank Math, sau microdata): sursa este `breadcrumb-structurat`;
  3. breadcrumb HTML (WooCommerce, Rank Math, Yoast, Bootstrap etc.): sursa este
     `breadcrumb-html`;
  4. câmpul `category` din datele produsului: sursa este `categorie-produs`.
- Calea se curăță și se salvează în forma `Pompe > Pompe submersibile`:
  - se elimină „Acasă / Home / Magazin / Shop / Produse”;
  - se elimină ultimul nivel, dacă acesta este chiar produsul;
  - se elimină nivelurile duplicate.
- Calea se limitează la 120 de caractere. Dacă e mai lungă, se păstrează
  nivelurile cele mai specifice.
- Butonul „Testează” de la selectorul categorie arată și sursa găsită.
- Produsele scanate înainte de 2026-12-22 au categoria goală. Ea apare doar după
  o **re-scanare**.
- **Prețul nu se pierde.** Dacă o pagină nu mai arată prețul (de exemplu stoc epuizat), produsul își
  păstrează ultimul preț; jurnalul scanării scrie „fără preț (păstrat …)”.
- **Alertele de preț** (`pret_alerta`) pornesc și la scanare, când prețul se schimbă și atinge pragul.
- **Sănătatea pe sursă:** în lista de la pasul 2 se văd produsele, cele fără preț, URL-urile cu eroare,
  produsele nevăzute de 14 zile și ultima rulare; avertismentele apar peste 30% fără preț, 20% URL-uri cu
  eroare sau 50% date învechite.

**Profil și optimizare** (buton pe pagina de scanare a sursei): recunoaște platforma magazinului și găsește
sitemap-urile. Pe un eșantion de pagini reale compară configurarea actuală cu datele structurate, profilul
platformei și profilurile salvate, apoi recomandă cel mai bun selector pe fiecare câmp. Un set care merge se
salvează în biblioteca de profiluri, pentru alte site-uri. Detalii: `Profiluri_de_site.md`.

### Pas 3 — Import CSV
Este o alternativă la scanare, pentru sursele care ne dau fișiere: feed de
furnizor sau export WooCommerce propriu. Coloanele se mapează la câmpurile
produsului.

### Pas 4 — Curățare date
Curăță HTML-ul din descrieri, normalizează URL-urile și elimină prefixele de SKU.
Se rulează după fiecare scanare sau import mare.

### Pas 5 — Produse obținute (punct de control)
Înainte de faza 2 se verifică pe fiecare sursă:
- **brandul**: să nu fie numele site-ului și să nu fie același brand pe tot
  site-ul (vezi `Analiza_date_existente_2026-12-22.md`, D2–D3);
- **categoria**: să fie completată;
- **URL-urile**: să fie pagini de produs, nu de categorie (D4);
- **prețul**: să existe.

Produsele greșite se corectează sau se exclud. Din această listă se pornește și
asocierea cu AI (pasul 8).

## 3. Faza 2 · Compararea produselor

| Pas | Ce face |
|---|---|
| 6 · Căutare produs | Caută punctual după SKU, titlu, descriere sau brand, ca verificare manuală. |
| 7 · Potrivire după reguli | Calculează scoruri între produsele externe și cele proprii, după regulile configurate. Scorurile se revizuiesc și se confirmă; confirmarea creează asocierea. |
| 8 · Asociere cu AI | Nu are pagină proprie. Din pasul 5 se bifează produsele, apoi se apasă „Procesare AI in masa” din bara care apare. Promptul se configurează din „Prompturi AI”, în subsolul meniului. |
| 9 · Laborator SKU | Testează scenarii de potrivire pe SKU înainte de a schimba regulile. |

Un produs extern **fără asociere confirmată** este candidat la „produs nou”.
Comparația pe categorii folosește categoria din pasul 2.

## 4. Faza 3 · Descoperire produse noi

| Pas | Ce face | Stare |
|---|---|---|
| 10 · Branduri și categorii | Construiește din sursele proprii dicționarul de branduri, categoriile proprii și matricea brand–categorie. Tu confirmi alias-urile („IBO POLONIA” = „IBO”), excluzi perechile greșite și adaugi extinderi intenționate. | gata (E1a) |
| 11 · Surse auditate și pagini-țintă | Pe fiecare site: indicatorii din produsele scanate și auditul tău (brand real, pagini de produs, robots.txt, pauză, volum). Apoi legi URL-urile de categorie ale site-ului de categoriile noastre. | gata (E2) |
| 12 · Produse propuse | „Pornește descoperirea” parcurge paginile-țintă ale site-urilor aprobate și păstrează produsele brandurilor și categoriilor din matrice. „Grupează aparițiile în candidați” unește același produs de pe mai multe site-uri și verifică dacă îl avem deja. | gata (E3–E4) |
| 13 · Revizuire și aprobare | Aprobi, respingi sau amâni, în lot, cu filtre pe stare, categorie și brand. Vezi prețurile și produsul nostru asemănător. Respingerile nu mai reapar. | gata (E5) |

Regulile (strategie §2):
- doar categoriile existente;
- doar perechile brand–categorie din matrice;
- doar produsele care lipsesc;
- uzanță minimă N = 2;
- doar surse auditate;
- decizia e întotdeauna umană.

**Pasul 10, pe scurt:**
1. marchează magazinul propriu ca „Site propriu” (pasul 1) și scanează-l (pasul 2);
2. apasă „Recalculează din sursele proprii”;
3. la „Branduri găsite în titlurile proprii”, adaugă brandurile pe care le vindem;
4. la „Verificarea brandului pe surse”, aplică corecția unde apare „valoare fixă” sau „numele site-ului”;
5. apasă din nou „Recalculează”, apoi confirmă alias-urile și verifică matricea.

**Pașii 11–13, pe scurt:** auditează site-urile și adaugă paginile-țintă → pornește descoperirea →
grupează în candidați → revizuiește. Doar candidații aprobați ajung la export (pasul 15, în lucru).

Brandurile de pe alte site-uri care nu seamănă cu ale noastre rămân „nerezolvate” și nu intră în
descoperire.

## 5. Faza 4 · Rezultate

**Pas 14 — Export CSV**: descărcarea produselor pe sursă, ca până acum.

## 6. Faza 5 · Integrare în platforme

| Pas | Ce face | Stare |
|---|---|---|
| 15 · Export CSV WooCommerce | Produsele aprobate, în formatul importatorului WooCommerce, ca ciorne (`Published = 0`). Formatul: `Specificatie_CSV_WooCommerce.md`. | în lucru (E6) |
| 16 · Încărcare automată | Aceleași produse, trimise direct în panoucomanda.ro, ca ciorne, cu jurnal și fără duplicate. | în lucru (E7) |

Categoria trimisă în magazin este întotdeauna categoria **noastră**, din matrice, nu a competitorului.

## 7. Ghidul de lucru („Urmează”)

Pe fiecare pagină, sub bara de sus, apare o bară cu **următorul pas** din flux și un buton direct către el.
Starea se calculează din baza de date, prin numărători; nu scrie nimic și nu face cereri de rețea.

- **Regula:** se alege primul pas care mai are ceva de făcut, în ordinea fluxului (surse → scanare → produse
  → potrivire → branduri → audit → descoperire → revizuire → export). Un pas ulterior nu apare cât timp unul
  anterior are treabă.
- **Pasul 5** cere atenție doar dacă peste 10% dintre produse nu au brand sau categorie.
- **Meniul din stânga** arată pe pașii cu semnal clar: ✓ la zi, un număr = câte sunt de făcut, „…” = în curs;
  pasul următor are marcajul „▸ urmează”. Pașii 3, 4, 6, 8, 9 și 14 nu au stare.
- **„Ce fac la pasul N?”** deschide trei rânduri: ce face pasul, de ce contează, ce urmează. Pe paginile din
  afara fluxului arată pasul următor.
- **Ascundere:** × ascunde bara până se schimbă pasul următor (în sesiunea curentă).
- **Dashboard:** cardul „Următorul pas” înlocuiește vechiul flux de 4 pași și arată starea fluxului.
- Dacă o numărătoare nu se poate citi (de exemplu un tabel încă neexistent), ghidul o ignoră; dacă ghidul
  în ansamblu eșuează, pagina se afișează fără el.

Cod: `app/services/guide_service.py` (regulile și textele de ajutor), `templates/partials/guide_bar.html`,
`static/css/guide.css`. Teste: `tests/test_guide.py`.

## 8. Setări și acces pentru agenți AI (MCP)

Zona **Setări** se deschide din rotița din bara de sus, din meniul utilizatorului (dreapta sus) sau din butonul
„Setări” din meniul din stânga. Are opt secțiuni:

- **Contul meu:** schimbarea parolei.
- **Utilizatori** (admin): conturi, roluri, activare, parole.
- **Agenți AI (MCP)** (admin): pornirea serverului MCP, agenții cu tokenul și drepturile lor, instrucțiuni de
  conectare.
- **Domeniu și server web** (admin): adresa publică a aplicației (de ex. https://scan.domeniu.ro) și verificarea
  publicării pe serverul web. Ghid: `Publicare_server_web.md`.
- **Parametri aplicație:** pragurile descoperirii, ale catalogului și ale candidaților.
- **AI și potrivire:** configurarea AI, prompturi, sensibilitatea căutării, reguli de potrivire, scanare.
- **Jurnal MCP** (admin).
- **Sistem:** server, bază de date, versiunea schemei.

Un agent AI conectat la `/mcp` poate executa tot fluxul de mai sus, în limita drepturilor lui:

- adaugă site-uri și populează URL-uri;
- găsește și testează selectori;
- pornește scanări, analizează rezultatele și corectează configurarea;
- continuă cu compararea, brandurile, descoperirea și revizuirea.

Detalii: `Server_MCP.md`.
