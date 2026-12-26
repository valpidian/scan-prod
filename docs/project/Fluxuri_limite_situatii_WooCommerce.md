# Fluxuri, limite și situații — de la sursă la WooCommerce

**Stare:** ciornă pentru verificarea proprietarului, 2026-12-25. Descrie ce face aplicația **astăzi** și ce urmează
(E6, E7). Ce nu s-a putut verifica este marcat `de confirmat` sau `NOT_RUN`.
**Complementar cu:** [Ghid funcțional](Ghid_functional_SCAN-PROD.md) (ordinea pașilor în aplicație) ·
[Specificație CSV WooCommerce](Specificatie_CSV_WooCommerce.md) (formatul exact al fișierului) ·
[Server MCP](Server_MCP.md) · [Publicare server web](Publicare_server_web.md).

---

## 1. Scopul aplicației și cuvintele folosite

Scan Prod **aduce produse din surse externe** (site-uri de furnizori și competitori, fișiere), le curăță, le
compară cu catalogul propriu (panoucomanda.ro) și pregătește **produsele noi, aprobate de un om**, pentru
WooCommerce. Nu publică nimic singură: ce ajunge în magazin ajunge ca **ciornă**.

| Cuvânt | Înseamnă |
|---|---|
| **Sursă** | Un site (furnizor, competitor sau site propriu), cu un cod intern `CMP001`… |
| **Feed de produse** (în engleză *product feed* sau *data feed*) | Un fișier cu multe produse deodată, dat de un furnizor sau exportat dintr-un magazin: CSV, XML sau JSON. Aplicația citește astăzi doar **CSV**. „Data source” din limbajul de lucru înseamnă, de regulă, un astfel de feed. |
| **Scanare** (*scraping*) | Citirea paginilor de produs ale unui site, câte una, cu selectori CSS. |
| **Produs extern / produs propriu** | Produsul unei surse / produsul din panoucomanda.ro (sursă de tip „Site propriu”). |
| **Asociere** | Legătura confirmată între același produs de pe două surse. |
| **Matrice brand–categorie** | Ce branduri vindem în ce categorii proprii; doar în ele căutăm produse noi. |
| **Candidat** | Un produs nou propus, adunat de pe mai multe site-uri; are nevoie de decizie umană. |
| **Ciornă** | Produs trimis în WooCommerce cu `Published = 0`: nu se vede în magazin până nu îl publici tu. |

---

## 2. Harta fluxurilor

```
 F1 Scanare site ─┐
                  ├─► produse externe ─► F3 Curățare ─► F4 Comparare ─► F5 Descoperire ─► F6 Export CSV ─► WooCommerce
 F2 Feed CSV ─────┘        (SQLite)                      (reguli + AI)    (candidați)       (E6, ciorne)     (E7: automat)
                                                                                                │
                      F9 Operare prin MCP (agent AI): poate conduce F1, F3, F4, F5 ─────────────┘
```

Regula de bază a aplicației: **întâi colectăm complet, apoi comparăm.**

### F1 — Scanare de site (pașii 1–2) · gata

| | |
|---|---|
| **Intră** | adresa unui site, sitemap sau o categorie, selectori CSS (titlu, preț, SKU, brand, descriere, categorie, **imagine**) |
| **Pași** | adaugi sursa → aduni URL-urile (sitemap, categorie, manual) → configurezi selectorii (sau „Profil și optimizare”) → pornești scanarea |
| **Iese** | produse externe: SKU, titlu, preț, brand, categorie (cale), descriere, URL, **imagine**, istoric de preț |
| **Ritm măsurat** | ≈ 3 secunde pe URL (CMP009, 1.060 URL-uri în ~51 min, 24.12.2026) |
| **Se reia** | da: URL-urile rămase rămân „în așteptare” și scanarea continuă de unde a rămas |

Reguli deja în aplicație: prețul nu se pierde când pagina nu mai are preț; schimbarea de preț intră în istoric și
poate declanșa alerta de prag; categoria se ia automat din breadcrumb dacă selectorul e gol; imaginea se ia din
selectorul „Imagine”, altfel din JSON-LD / `og:image` / `twitter:image`.

### F2 — Feed CSV (pasul 3) · gata (formatul general), WooCommerce propriu `în lucru`

| | |
|---|---|
| **Intră** | un fișier CSV, UTF-8, maximum 25 MB; coloane obligatorii `sku`, `title`, `pret`; opționale `brand`, `descriere`, `categorie`, `url` |
| **Pași** | alegi sursa → încarci fișierul → mapezi coloanele → confirmi |
| **Iese** | produse externe, ca la F1 (fără imagine: CSV-ul de import nu are coloană de imagine) |
| **Importul catalogului propriu din WooCommerce** | planificat (E1/E6): format `Specificatie_CSV_WooCommerce.md` §2; nu modifică nimic pe site |

### F3 — Curățare (pasul 4) · gata
Curăță HTML din descrieri, normalizează URL-uri, scoate prefixe de SKU. Se rulează după fiecare scanare sau import mare.

### F4 — Comparare (pașii 5–9) · gata
Punct de control (pasul 5): brand, categorie, URL de produs, preț. Apoi potrivire după reguli, asociere cu AI (din
lista de produse bifezi produse), laborator SKU. Un produs extern **fără asociere confirmată** este candidat la
„produs nou”.

### F5 — Descoperire produse noi (pașii 10–13) · gata
Branduri și categorii → surse auditate și pagini-țintă → produse propuse → revizuire. Se propun doar produse din
branduri și categorii **din matrice**, care **lipsesc** din catalogul propriu, apărute pe cel puțin **N = 2** site-uri
auditate. Decizia (aprobă / respinge / amână) e întotdeauna umană; respingerile nu mai reapar.

### F6 — Export (pașii 14–15)
- **Export CSV pe sursă (pasul 14) · gata:** coloanele `id, cod_competitor, sku, title, pret, pret_preluat,
  pret_preluat_sursa, brand, descriere, url, asociere, imported_at`. **Nu este** format WooCommerce și nu conține
  imaginea.
- **Export CSV WooCommerce (pasul 15, E6) · în lucru:** candidații **aprobați**, ca ciorne. Vezi §5.

### F7 — Încărcare automată în WooCommerce (pasul 16, E7) · în lucru
Aceleași câmpuri ca la F6, trimise direct în magazin, ca ciorne, cu jurnal și fără duplicate. Începe după ce F6 a
fost verificat pe un import real.

### F9 — Operare prin MCP · gata
Un agent AI conectat la `https://scan.smo-manager.ro/mcp` poate conduce F1, F3, F4 și F5 (adaugă site-uri, testează
selectori, pornește scanări, citește starea, decide candidați) în limita drepturilor lui (`citire` sau `operare`).
Nu poate schimba setările MCP. Detalii: `Server_MCP.md`.

---

## 3. Limite

### 3.1. Limite tehnice (valori reale)

| Zonă | Limită | Efect |
|---|---|---|
| Încărcare CSV | 25 MB, doar UTF-8 | fișierul mai mare sau în alt format e refuzat cu mesaj |
| Format feed | doar CSV | XML, JSON, Google Merchant, Excel nu se citesc; trebuie convertite în CSV |
| Server | 1 proces, 16 fire de execuție | o singură scanare mare nu blochează aplicația, dar paginile grele (jurnale mari) încetinesc pe toți |
| Bază de date | SQLite, un singur scriitor | scanarea scrie continuu; operațiile lungi de scriere pot întârzia alte salvări |
| Scanări în curs | țin starea în memoria procesului | **orice repornire a aplicației oprește scanările**; URL-urile rămase se reiau cu „Start” |
| Pauză între cereri | implicit 1 s, aleator ±50% | scanarea e lentă ca să nu fim blocați; 40.000 de URL-uri ≈ 17–33 de ore |
| Cerere către un site | timeout 15 s, 2 reîncercări, 5 s între ele | URL-urile care tot eșuează devin „eroare”; se pot reîncerca |
| Categorie | cale de maximum 120 de caractere | calea prea lungă își păstrează nivelurile cele mai specifice |
| Descoperire | implicit 300 de cereri pe site și rulare (10–20.000), 20 de pagini de listare | volumul se reglează în Setări → Parametri aplicație |
| Descoperire | pauză implicită 1 s, doar site-uri auditate | un site neauditat nu se parcurge |
| Imagine produs | o singură adresă (prima găsită), de maximum 2.000 de caractere | galeria completă nu se culege |
| Imagini | se păstrează **adresa**, nu fișierul | dacă site-ul sursă își mută sau șterge imaginea, ea dispare și la noi |
| Sesiune web | 1 oră pentru formulare (CSRF) | un formular lăsat deschis peste o oră cere reîncărcarea paginii |

### 3.2. Ce nu face aplicația (acum)
- Nu citește stocul, variantele (mărime, culoare), taxele, greutatea, dimensiunile, atributele tehnice.
- Nu citește fluxuri XML/JSON, nu apelează API-uri de furnizori, nu are autentificare pe site-urile sursă.
- Nu randează JavaScript: un site care își încarcă prețul doar prin JavaScript nu se poate scana cu selectori.
- Nu publică produse în WooCommerce și nu modifică produse existente.
- Nu descarcă imagini; nu verifică drepturile de utilizare ale imaginilor sau textelor.
- Nu are monedă: prețul e un număr (lei), fără TVA separat; `de confirmat` dacă prețurile surselor sunt cu sau fără TVA.

---

## 4. Situații și ce faci

| Situație | Ce se întâmplă | Ce faci |
|---|---|---|
| Aplicația a fost repornită în timpul unei scanări | scanarea s-a oprit; produsele deja salvate rămân | pornești din nou scanarea sursei: continuă cu URL-urile „în așteptare” |
| Pagina nu mai are preț (stoc epuizat) | produsul păstrează ultimul preț; jurnalul scrie „fără preț” | nimic; verifici „fără preț” în starea sursei |
| Peste 30% fără preț / 20% URL-uri cu eroare / 50% date vechi | avertisment în lista de la pasul 2 | verifici selectorii (Profil și optimizare) sau dacă site-ul ne blochează |
| Multe erori la rând (blocaj) | scanarea se oprește singură și lasă paginile în așteptare | schimbi pauza/User-Agent, aștepți, apoi reiei |
| Un URL dă 404 / 410 | e normal, produsul a dispărut; URL-ul rămâne „eroare” | îl resetezi doar dacă vrei să îl reîncerci |
| Imagine lipsă la un produs | nu s-a găsit imagine în pagină | setezi selectorul „Imagine” al sursei și **rescanezi**; produsele vechi primesc imaginea doar la rescanare |
| Imaginea nu se afișează în aplicație | site-ul sursă blochează afișarea din alt site | e normal pe unele site-uri; adresa rămâne salvată |
| Brand = numele site-ului sau același pe tot site-ul | produsul nu se poate compara/propune | pasul 10: „Verificarea brandului pe surse”, apoi „Recalculează” |
| CSV cu coloane în altă ordine / alte nume | se mapează manual la import | mapezi coloanele; `sku`, `title`, `pret` sunt obligatorii |
| CSV cu diacritice stricate | nu e UTF-8 | salvezi din Excel ca „CSV UTF-8” |
| Același SKU apare de două ori | se actualizează produsul existent (după sursă + SKU) | verifici dacă SKU-ul sursei e într-adevăr unic |
| Un candidat există deja la noi | marcat „posibil existent”; nu se exportă ca nou | confirmi sau respingi potrivirea |
| Candidatul a fost deja exportat | nu se mai exportă decât la cerere explicită | — |
| O sursă își schimbă designul | selectorii nu mai găsesc câmpurile | refaci selectorii; rescanezi |
| Vrei să afli starea de pe orice dispozitiv | — | aplicația merge pe telefon și tabletă; agentul MCP poate raporta starea |

---

## 5. WooCommerce

### 5.1. Ce trimitem și ce nu
- Se trimit **doar candidații aprobați**, ca **ciorne** (`Published = 0`). Publicarea e decizia ta, în WooCommerce.
- Categoria trimisă este întotdeauna **a ta** (din matrice), nu a competitorului: nu se creează categorii noi în magazin.
- Fișierul nu conține secrete, prețuri de achiziție sau date ale clienților.
- SKU-ul urmează regula magazinului (de confirmat). SKU-ul unui site-sursă nu se folosește ca SKU al tău.
- Un produs al cărui SKU există deja în catalogul propriu sau apare de două ori în fișier **nu se exportă**.

### 5.2. Harta câmpurilor: Scan Prod → WooCommerce

| Câmp WooCommerce (antet CSV) | Din Scan Prod | Stare |
|---|---|---|
| `Type` | `simple` | hotărât; variațiile nu se generează |
| `SKU` | regula magazinului | de confirmat regula |
| `Name` | titlul aprobat de operator | gata (titlul candidatului) |
| `Published` | `0` | hotărât |
| `Categories` | calea categoriei proprii | gata (matricea) |
| Brand (coloana `Brands` sau atribut) | brandul din dicționar | de confirmat unde îl ține magazinul |
| `Regular price` | prețul aprobat de operator | candidatul are minim/mediană/maxim; **prețul îl stabilești tu** |
| `GTIN, UPC, EAN, or ISBN` | GTIN, dacă e cunoscut | doar dacă sursele îl au |
| `Short description`, `Description` | doar din surse aprobate | gol în lipsa lor |
| `Images` | **adresa imaginii** culeasă la scanare (`image_url`), doar din surse aprobate | **nou**: datele există de la 2026-12-25; regula de alegere a imaginii pentru un candidat (de pe care sursă) se stabilește la E6 |
| `Stock`, `In stock?`, `Weight`, `Dimensions`, `Tax class`, atribute | — | nu se culeg astăzi; rămân de completat în WooCommerce |
| `Meta: _scanprod_candidate_id` | ID-ul candidatului | pentru trasabilitate și reluare fără duplicate |

### 5.3. Imaginile: ce trebuie să știi
- WooCommerce **descarcă imaginea de la adresa din coloana `Images`** la importul fișierului. Dacă adresa e a
  site-ului sursă, imaginea se copiază în magazinul tău; după import, ea nu mai depinde de sursă.
- Imaginile și textele sunt ale altora: se exportă numai din **surse aprobate** de tine; verifici drepturile de
  utilizare înainte de publicare. Aplicația nu face această verificare.
- Dacă imaginea lipsește, coloana rămâne goală și produsul se completează manual.

### 5.4. Cum ajunge fișierul în magazin (E6, pe scurt)
1. În aplicație, la pasul 15, descarci CSV-ul candidaților aprobați (aplicația verifică înainte: categoria există,
   perechea brand–categorie e activă, SKU unic, candidatul e aprobat și fără conflict).
2. În WooCommerce: **Produse → Import**. Încarci fișierul și **lași debifată** opțiunea „Actualizează produsele
   existente” la prima încărcare (SKU-urile duplicate sunt astfel refuzate de WooCommerce).
3. Verifici ciornele, completezi stocul/greutatea/atributele, publici.
4. Codificarea fișierului: UTF-8 cu BOM, separator virgulă, ghilimele standard.

### 5.5. Încărcarea automată (E7)
Aceleași câmpuri ca la 5.2, trimise direct în magazin, ca ciorne, cu jurnal și identificator de candidat. Cere o cheie
API WooCommerce (nu e creată încă) și un test pe un produs înainte de volum.

### 5.6. De confirmat înainte de E6
- un export real din panoucomanda.ro (antetele exacte, locul brandului, coloana GTIN);
- regula de SKU pentru produsele noi;
- dacă prețurile surselor sunt cu TVA și cum se transformă în prețul tău;
- ce surse sunt „aprobate” pentru descrieri și imagini;
- dacă produsele variabile din catalogul tău trebuie tratate altfel decât în §2.3 din specificație.

---

## 6. Ghid scurt: „am o sursă nouă, ce fac?”

1. **Pasul 1:** adaugi site-ul (tip competitor sau site propriu).
2. **Pasul 2:** aduni URL-urile (sitemap) → „Profil și optimizare” pe un eșantion → setezi selectorii (inclusiv imaginea,
   dacă vrei una anume) → pornești scanarea → urmărești „fără preț” și „erori”.
   *Dacă sursa îți dă un fișier*, mergi la pasul 3 (CSV) în loc de scanare.
3. **Pasul 4:** curățare.
4. **Pasul 5:** verifici brandul, categoria, URL-urile și prețul.
5. **Pașii 6–9:** compari cu catalogul propriu.
6. **Pașii 10–13:** brandurile și categoriile tale → audit → descoperire → revizuire și aprobare.
7. **Pasul 15:** exporți CSV-ul pentru WooCommerce (când e gata E6) → import în magazin → completezi → publici.

---

## 7. Cum se ține la zi acest document

- La fiecare etapă nouă (E6, E7) se mută rândurile din „în lucru” în „gata” și se completează §5.
- Limitele din §3.1 vin din `config.py`, `Setări → Parametri aplicație` și din măsurători; la o schimbare, se actualizează
  valoarea și data.
- Nimic din acest document nu autorizează o modificare pe server sau în magazin.
