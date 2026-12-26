# Specificație — designul pentru mobil și tabletă (și baza pentru o aplicație)

**Stare:** PROPOSED, decizii ale proprietarului incluse — 2026-12-22. Nu autorizează cod, instalare de dependențe, deploy, commit sau push.
Fiecare increment (§11) cere aprobare separată.
**Proprietar:** proprietarul SCAN-PROD.
**Relații:** [Specificație proiecte](Specificatie_proiecte.md) (paginile noi trebuie să respecte această
specificație) · [Ghid funcțional](Ghid_functional_SCAN-PROD.md) · [Publicare server web](Publicare_server_web.md)
· [Plan de etape](Plan_etape_implementare.md) · `AGENTS.md`.

---

## 1. Scop

**Decizii ale proprietarului (2026-12-22):** designul este standard pentru telefon și tabletă; se folosesc
**toate cele trei niveluri de ecrane** pe mobil (§6); se păstrează **Bootstrap**; **nu există notificări**;
aplicația se numește **Scan Prod**, cu paleta actuală; **nu se instalează instrument de browser automat**.

1. SCAN-PROD se folosește **comod pe telefon și pe tabletă**, în browser, fără să se schimbe fluxul sau
   permisiunile.
2. Același design devine **baza unei aplicații** pentru telefon și tabletă, fără rescrierea interfeței:
   mai întâi aplicație web instalabilă (PWA), apoi, dacă se vrea, un înveliș pentru magazinele de aplicații.

Principiul: **o singură interfață**, redată de Flask, care se adaptează la ecran. Nu o a doua aplicație.

## 2. Starea de azi (din cod; nu s-a verificat pe dispozitive)

| Constatare | Detaliu | Efect |
|---|---|---|
| Fereastra de vizualizare există | `viewport` în `base.html` și în login; `theme-color` setat | bază bună |
| Doar 5 reguli `@media` | `main.css`: 1100, 991, 980 (în `settings.css`), 640 px | adaptare grosieră, fără regulă pentru fiecare tip de ecran |
| Meniul din stânga devine bloc static **deasupra** conținutului sub 991 px | în DOM `aside` precede `main`; nu există `offcanvas`/buton de meniu | pe telefon, cei 14 pași ocupă primul ecran, iar conținutul e dedesubt |
| Bara de sus este mare | titlu, subtitlu, căutare mare, 3 butoane, setări, meniu utilizator | ocupă mai mult de un ecran de telefon |
| Meniul depinde de mouse | descrierea pasului apare la `hover`; efect `translateX` la `hover` | pe ecran tactil informația nu se vede |
| Ținte tactile mici | pas de meniu cu înălțime minimă 32 px; 17 declarații de text sub 0,75 rem (12 px), de la 0,62 rem | sub 44 px recomandat, text sub 12 px |
| Tabele | 39 de `<table>` în HTML (încă 9 generate din JavaScript); 8 fără înveliș care derulează; 10 șabloane cu tabele de peste 6 coloane ([inventar](Inventar_design_mobil_tableta.md)) | multe tabele largi, fără variantă de telefon |
| Stiluri în șabloane | 7 blocuri `<style>`, 94 de `style="…"` cu lățimi sau grile | greu de adaptat dintr-un singur loc |
| Resurse externe | Bootstrap 5.3.3 și Font Awesome 6.5.0 de pe CDN (3 șabloane adaugă altele) | fără rețea nu se încarcă; nepotrivit pentru o aplicație |
| Nu există aplicație instalabilă | fără `manifest`, fără service worker, fără pictograme | nu se poate instala pe ecranul de pornire |
| Scanarea folosește `EventSource` | `scraping/config.html`, flux SSE | pe mobil se întrerupe la blocarea ecranului; are nevoie de reconectare |
| Sesiune | cookie `HttpOnly`, `SameSite=Lax`, `Secure` prin variabilă de mediu | trebuie `Secure` pe HTTPS pentru aplicație |

## 3. Principii

- **Mobile-first pentru tot ce e nou** (paginile „Proiecte”, scanul de prezentare); cele vechi se adaptează pe
  rând, după prioritate (§6).
- **Aceleași date, aceleași permisiuni.** Nu se schimbă `admin`/`operator`, CSRF sau contractele rutelor.
- **Nicio funcție doar la hover.** Orice informație sau acțiune are echivalent tactil.
- **Ținte tactile ≥ 44 × 44 px**, text de bază ≥ 16 px în câmpuri (evită mărirea automată din iOS), text
  secundar ≥ 12 px.
- **Zone sigure** (`viewport-fit=cover`, `env(safe-area-inset-*)`) și `prefers-reduced-motion`.
- **Fără dependență de rețea externă** pentru stiluri și scripturi (§9).
- **Interfața nu ține starea sensibilă pe dispozitiv**: fără secrete în manifest, în cache sau în aplicație.

## 4. Puncte de rupere și tipuri de ecran

Se folosesc punctele Bootstrap, ca să nu existe două sisteme:

| Clasă | Lățime | Dispozitiv tipic | Navigare |
|---|---|---|---|
| Telefon | < 576 px | telefon în portret | bară de sus compactă, sertar de meniu, bară de jos |
| Telefon mare / landscape | 576–767 px | telefon în peisaj | ca telefon, conținut pe 2 coloane unde are sens |
| Tabletă portret | 768–991 px | tabletă în portret | șină îngustă cu pictograme (extensibilă) |
| Tabletă peisaj / laptop mic | 992–1199 px | tabletă în peisaj | meniu lateral ca azi, compact |
| Desktop | ≥ 1200 px | calculator | ca azi |

Variabile CSS (jetoane) pentru spațiere, scara de text, rază, înălțime minimă tactilă și culori, într-un fișier
`css/tokens.css`. Fiecare regulă nouă folosește jetoane, nu valori scrise în șablon.

## 5. Structura (shell-ul)

```
Telefon                      Tabletă portret            Desktop / tabletă peisaj
┌──────────────────────┐     ┌──┬─────────────────┐     ┌────────┬───────────────┐
│ ☰  Titlu   [Proiect] │     │▣ │ Bară de sus     │     │ Meniu  │ Bară de sus   │
│ ▸ Următorul pas (1r) │     │▣ │ ▸ Următorul pas │     │ pași   │ ▸ Următorul   │
├──────────────────────┤     │▣ ├─────────────────┤     │ 1–14   ├───────────────┤
│  conținut            │     │▣ │  conținut       │     │        │  conținut     │
├──────────────────────┤     └──┴─────────────────┘     └────────┴───────────────┘
│ Acasă Produse Scan Mai │
└──────────────────────┘
```

- **Bara de sus (telefon):** titlul paginii, selectorul „Proiect activ” (din specificația proiectelor),
  butonul de meniu, căutarea ca pictogramă ce deschide un câmp pe toată lățimea. Butoanele „Competitori”,
  „Import CSV”, „Produse” trec în meniu.
- **Sertar de meniu** (`offcanvas`): cei 14 pași grupați pe cele 4 faze, cu starea (✓, număr, „▸ urmează”)
  și descrierea vizibilă permanent, nu la hover.
- **Bară de jos (doar telefon):** 4 destinații pentru uzul zilnic (Acasă/Ghid, Produse, Scanare,
  Descoperire) și „Mai mult”. Destinațiile exacte se confirmă (§12).
- **Bara „Urmează”:** pe telefon un singur rând, cu butonul de acțiune; ajutorul se deschide într-o foaie
  de jos (`bottom sheet`).
- **Șina (tabletă portret):** pictograme cu număr de pas; se extinde la atingere peste conținut.
- **Pe desktop** nimic nu se schimbă, în afară de curățarea stilurilor.

## 6. Ecranele, pe priorități

Toate cele trei niveluri trebuie să funcționeze pe telefon și pe tabletă; nivelul stabilește **ordinea lucrului**, nu dacă ecranul se adaptează:

| Nivel | Ecrane | Ținta |
|---|---|---|
| **1 – zilnic, pe mobil (prioritate de lucru)** | `dashboard/index`, `catalog/review` (aprobă/respinge candidați), `notifications/list`, starea scanării din `scraping/index` și progresul unui job, `products/detail`, bara „Urmează” | complet adaptate, testate pe telefon și tabletă |
| **2 – frecvent** | `products/list`, `search/advanced`, `competitors/*`, `match_scores/review`, `catalog/discovery`, `catalog/sources` | adaptate; tabelele devin carduri pe telefon |
| **3 – rar, dar tot pe mobil** | `scraping/config` (selectori, 8 tabele), `settings/*`, `ai/workbench`, `import_export/*`, `match_scores/rules`, `scenario_lab`, `site_profiles/*`, `cleanup/index`, `catalog/brands` | complet utilizabile pe telefon și tabletă, adaptate la sfârșit; editoarele complexe se reorganizează pe pași, fără mesaj „folosește calculatorul” |
| **Noi** | paginile „Proiecte” și scanul de prezentare | mobile-first de la început |

## 7. Componente

- **Tabele**, trei strategii, alese pe tabel:
  - **A. Derulare orizontală** cu prima coloană fixă, pentru date largi (de exemplu istoricul de prețuri);
  - **B. Carduri pe telefon**: fiecare rând devine un card cu titlu, 2–3 câmpuri esențiale și acțiuni; pe tabletă
    revine tabelul;
  - **C. Coloane după prioritate**: coloanele secundare se ascund sub un punct de rupere.
  Un macro Jinja (`responsive_table`) și clase comune în `tables.css` înlocuiesc soluțiile de pe fiecare pagină.
- **Formulare:** o coloană pe telefon, etichete deasupra, `inputmode`/`type` corect (număr, URL, căutare),
  `autocomplete`, bară de acțiuni fixă jos pentru „Salvează”; butoane pe toată lățimea.
- **Ferestre modale** → pe telefon ecran întreg sau foaie de jos; meniurile `dropdown` lungi → foaie de jos.
- **Acțiuni în lot și filtre:** filtrele în sertar, nu pe 3 rânduri deasupra listei.
- **Feedback:** mesajele (flash) și supapele de așteptare (`SMO.section.asyncOp` etc.) nu acoperă butoanele
  de acțiune; toast-urile respectă zona sigură.
- **Text și densitate:** scară tipografică unică; fără texte sub 12 px.

## 8. Reconectare și stări

- Fluxul SSE de la scanare se reconectă la revenirea aplicației în prim-plan (`visibilitychange`); dacă
  reconectarea eșuează, se trece la interogare periodică. Starea reală rămâne în baza de date.
- Nicio scriere nu se pune în coadă offline (ar produce prețuri sau aprobări vechi). Fără rețea: pagină
  explicativă, nu date vechi prezentate ca actuale.

## 9. Aplicație instalabilă (PWA) și apoi înveliș

### 9.1. PWA (după adaptarea interfeței)

- `manifest.webmanifest`: nume, `display: standalone`, `start_url`, culori, pictograme 192/512 și „maskable”.
- Meta pentru iOS (`apple-touch-icon`, titlu).
- **Service worker** minim, la rădăcină: păstrează în cache doar resursele statice versionate (CSS, JS,
  fonturi, pictograme) și o pagină „fără conexiune”. **Nu păstrează paginile HTML** și nu atinge cererile
  `POST`, deci nu rămân date de pe dispozitiv.
- **Framework: Bootstrap 5** (rămâne). Pentru aplicație, Bootstrap și Font Awesome ar trebui să se încarce de
  pe server propriu, nu de pe CDN, ca aplicația să nu depindă de internetul public. Aceasta aduce fișiere în
  depozit și se decide separat la M6 (poartă).
- Notificări push: **excluse**, la decizia proprietarului. Lista de notificări din aplicație rămâne ca azi.

### 9.2. Înveliș pentru magazine (ulterior)

| Variantă | Ce este | Când |
|---|---|---|
| PWA instalată din browser | fără magazin, fără conturi de dezvoltator | prima, după §9.1 |
| Android: TWA (pachet care deschide PWA) | pe Google Play | dacă se dorește distribuire |
| Capacitor (iOS + Android) | înveliș nativ care încarcă aceeași interfață | dacă e nevoie de capabilități native sau de App Store |

Cerințe comune: serverul pe HTTPS (există specificația de publicare), `SESSION_COOKIE_SECURE=true`, politică
de confidențialitate, conturile de magazin ale proprietarului, pictograme. Învelișul **nu conține secrete** și
nu ocolește autentificarea. Se evaluează după PWA și rămâne `DEFERRED`.

## 10. Verificări

- **Fără browser (în suita de teste):** fiecare șablon extinde `base.html`; `viewport` și `theme-color`
  prezente; manifestul este JSON valid și pictogramele există; service worker-ul se servește cu antetele
  corecte și nu cache-uiește `POST`/HTML; nicio regulă nouă nu coboară textul sub 12 px; fiecare `<table>` nou
  are învelișul sau macro-ul; niciun șablon nou nu adaugă `<style>`/`style=` cu lățimi fixe.
- **Fără instrument de browser automat** (decizia proprietarului). Aspectul se verifică prin testele de mai
  sus și pe dispozitive reale; eu nu pot confirma vizual aspectul, deci fiecare increment marchează
  `NOT_RUN` verificarea vizuală până o confirmi tu.
- **Pe dispozitive reale (tu):** după fiecare increment cu schimbări vizibile primești o listă de control: meniu, căutare, aprobare candidat,
  pornire și urmărire scanare, formular cu tastatură, rotire ecran, instalare PWA, revenire din fundal.
- **Accesibilitate:** contrast, ordinea focusului, etichete la câmpuri, `aria` la sertar și bară de jos.
- **Controale negative** pentru verificările automate, ca la restul proiectului.

## 11. Incremente propuse

| # | Conținut | Poartă |
|---|---|---|
| M0 | Inventar al ecranelor și al tabelelor, jetoane CSS (`tokens.css`), puncte de rupere, definiția „gata” pentru design; fără schimbare vizibilă. **FĂCUT 2026-12-22**: [inventar](Inventar_design_mobil_tableta.md), `css/tokens.css`, `tests/test_design_baseline.py` | — |
| M1 | Shell: bara de sus compactă, sertar de meniu, bară de jos, bara „Urmează” compactă, `viewport-fit`, zone sigure; loc pentru selectorul de proiect. **FĂCUT 2026-12-22** (vezi §11.1); verificarea pe dispozitive: [listă de control](Lista_control_dispozitive_M1.md) | proprietar |
| M2 | Componente: macro `responsive_table`, formulare, modale, ținte tactile. **FĂCUT 2026-12-22** (vezi §11.2) | verificare pe dispozitive: proprietar |
| M3 | Ecrane de nivel 1. **FĂCUT 2026-12-23** (vezi §11.3) | verificare pe dispozitive: proprietar |
| M4 | Ecrane de nivel 2. **FĂCUT 2026-12-23** (vezi §11.4) | verificare pe dispozitive: proprietar |
| M5 | Ecrane de nivel 3, utilizabile pe mobil. **FĂCUT 2026-12-23** (vezi §11.5) | verificare pe dispozitive: proprietar |
| M6 | PWA: manifest, service worker, pagină fără conexiune, pictograme, reconectare SSE. **FĂCUT 2026-12-23**, inclusiv Bootstrap/Font Awesome/Chart.js locale (vezi §11.6) | deploy: aprobare |
| M8 | Conformitate: WCAG 2.2 A/AA și criteriile mobile din SMO Manager, verificate în browser pe instanță demo. **FĂCUT 2026-12-23** (vezi §11.7) | verificare pe dispozitive și cu cititor de ecran: proprietar |
| M7 | Înveliș pentru magazine (TWA/Capacitor) | decizie și conturi ale proprietarului; `DEFERRED` |

### 11.1. Ce s-a făcut la M1 și ce diferă de §5

- Sub 992 px: bara de sus compactă (meniu, numele paginii, căutare, cont), sertarul de meniu (meniul din stânga,
  cu descrierile pașilor vizibile permanent și 4 comenzi rapide), bara de jos (Acasă, Produse, Scanare,
  Descoperire, Mai mult), bara „Urmează” pe cel mult 2 rânduri, zone sigure, `prefers-reduced-motion`.
- De la 992 px în sus nu se schimbă nimic. Excepție corectată: între 992 și 1100 px meniul lateral rămâne lateral
  (înainte se așeza deasupra conținutului).
- **Șina cu pictograme pentru tabletă în portret: DEFERRED.** Tableta în portret folosește sertarul și bara de jos
  ca telefonul. Se reevaluează după verificarea pe tabletă.
- **Foaia de jos pentru ajutorul „Ce fac la pasul N?”: DEFERRED la M2.** Rămâne `<details>` în bara „Urmează”.
- Selectorul de proiect nu există încă (P2); în bara de sus locul lui e lângă numele paginii.
- Fișiere: `css/shell.css`, `js/shell.js`, `layout/mobile_topbar.html`, `layout/mobile_bottombar.html`; modificate
  `base.html`, `layout/topbar.html`, `layout/sidebar.html`, `main.css` (regulile vechi de așezare a meniului sub
  1100/991 px, înlocuite).

### 11.2. Ce s-a făcut la M2

- **Defect reparat:** `.table-responsive` avea `overflow: hidden` (în `tables.css`), deci un tabel mai lat decât
  ecranul era tăiat, fără scroll, pe orice lățime. Acum derulează orizontal. Singura schimbare care atinge și
  desktopul: un tabel care încape rămâne la fel, unul care nu încape poate fi derulat.
- **Tabele:** cele 8 tabele fără înveliș au primit `.table-responsive` (pragul din testele de bază este acum 0).
  Componente noi: `table-cards` (sub 768 px fiecare rând devine un card cu eticheta coloanei; etichetele le pune
  `js/responsive-tables.js` din antet, inclusiv la conținut reîncărcat), `table-sticky-first` (prima coloană fixă)
  și macro-ul `responsive_table(mode="scroll"|"cards", ...)` din `partials/_macros.html`.
- **Ținte tactile și formulare** (sub 992 px sau cu ecran tactil, deci și tableta în peisaj): butoane ≥ 44 px, câmpuri
  ≥ 44 px cu text de 16 px (iOS nu mai mărește pagina), căsuțe de bifat mai mari, elemente de meniu și pagini
  ≥ 44 px, butoanele de acțiune din tabele 44 px.
- **Ferestre modale:** pe telefon în portret ocupă tot ecranul, cu zone sigure și bara de butoane lipită jos.
- **Bară de acțiuni** `form-actions`: rând pe desktop, lipită deasupra barei de jos pe ecrane mici.
- **Nu s-a aplicat încă pe pagini:** `table-cards` și `form-actions` se aplică la M3–M5, ecran cu ecran, pentru că
  fiecare tabel are celule cu formulare și rânduri de detaliu care se verifică pe dispozitiv. Până atunci tabelele
  existente derulează orizontal.
- **Foaia de jos pentru ajutorul „Ce fac la pasul N?”: renunțat.** Rămâne `<details>` în bara „Urmează”, care
  funcționează pe telefon fără cod în plus.
- Fișiere: `css/components.css`, `js/responsive-tables.js`, `partials/_macros.html`; modificate `css/tables.css`,
  `base.html` și 7 șabloane (învelișuri).

**Ordinea față de proiecte:** M0–M2 se fac **înaintea** P2 din [Specificație proiecte](Specificatie_proiecte.md),
ca paginile „Proiecte” și scanul de prezentare să se nască adaptate. P1 (schema) nu depinde de design și poate
merge înaintea lui. De la M0 încolo, orice pagină nouă trebuie să treacă verificările din §10.

### 11.3. Ce s-a făcut la M3 (ecrane de nivel 1)

- **Defect din M2 reparat:** `form-actions` lipită jos nu putea funcționa, pentru că suprafața paginii
  (`.app-main-surface`) avea `overflow: hidden`, iar un strămoș care taie conținutul anulează `position: sticky`.
  Sub 992 px suprafața folosește acum `overflow: clip` (taie la fel, fără să devină container de derulare). Un test
  interzice `form-actions` în interiorul unui `.card`, `.table-responsive`, `.modal-content` sau `.offcanvas`.
- **Revizuirea candidaților** (`catalog/review`): bara de decizie (observație + Aprobă / Amână / Respinge) nu mai
  stă în antetul cardului, ci într-un `form-actions` propriu. Pe telefon coboară lipită deasupra barei de jos,
  vizibilă cât derulezi lista; pe desktop rămâne deasupra listei (schimbare mică: bara e acum pe rând separat, nu
  în antetul listei). Tabelul devine carduri sub 768 px, „Bifează toți” apare și în antet (antetul tabelului e
  ascuns în carduri), căsuțele au `aria-label`.
- **Starea scanării** (`scraping/index`): carduri pe telefon, butonul „Configurează” pe toată lățimea.
- **Progresul unui job** (`scraping/config`, doar partea de job): bara roșie „Job în execuție / OPREȘTE” rămâne
  lipită sub bara de sus pe orice filă, se împarte pe rânduri pe telefon; cele 5 file se derulează lateral; jurnalul
  live are înălțime `min(420px, 55vh)`. Restul paginii (selectori, sitemap) rămâne pentru M5.
- **Dashboard:** cardul „Următorul pas” urcă deasupra activității pe telefon; descrierea de marketing din hero se
  ascunde sub 768 px; indicatorii în 2 coloane, butoanele în 2 coloane.
- **Notificări:** textul lung se rupe, butonul „Marchează” coboară sub text dacă nu încape.
- **Detaliul produsului:** antet care se împarte pe rânduri, „Produse asociate” și istoricul AI devin carduri; tot
  la istoricul AI s-a reparat un defect vechi: valorile din baza de date (motiv AI, competitor) se inserau ca HTML
  în `innerHTML`; acum trec prin `esc()`.
- Fișiere noi/modificate: `css/screens.css` (reguli în afara `@media` doar pentru 6 clase neutre, enumerate în
  test), `css/shell.css`, șabloanele `dashboard/index`, `catalog/review`, `notifications/list`, `scraping/index`,
  `scraping/config`, `products/detail`, `base.html`; pragul de lățimi inline în teste: 94 → 92.
- **Nu s-a făcut:** `table-cards` pe „Produse” (listă cu 13 coloane și acțiuni în rând: M4); detaliul tabelelor
  din istoricul jobului (`job-history-body`, construit în JS: M5).

### 11.4. Ce s-a făcut la M4 (ecrane de nivel 2)

- **Componente noi pentru carduri** (`components.css`, sub 768 px): `cell-secondary` (coloană care dispare din card,
  rămâne în tabel de la 768 px), `cell-stack` (eticheta deasupra conținutului lung, pentru formulare și liste),
  `cell-actions` (butoanele se întind pe lățimea cardului, grupurile de pictograme pot trece pe rândul următor),
  `panel-row` (rândurile-panou de editare/istoric se lipesc de cardul de deasupra). Rândurile afișate de JavaScript cu
  `display: table-row` rămân blocuri în carduri. **Corecție la M3:** clasa `cell-actions` pusă la „Starea scanării”
  nu avea încă regula de lățime; acum o are.
- **Produse** (lista cu 13 coloane): carduri cu 8 câmpuri (ID, competitor, SKU, titlu, preț, asociere, scor, acțiuni);
  prețul preluat, brandul, URL-ul și sursa prețului sunt coloane secundare (rămân în tabel de la 768 px și în
  pagina produsului). Rândurile aduse la derulare (JS) au aceleași clase; panourile „asocieri” și „istoric AI” sunt
  și ele carduri. Filtrele: competitor și căutare rămân la vedere, sortarea, direcția, produse/pagină și statusul AI
  se deschid din „Sortare și filtre” (se deschid singure dacă e ales un status AI). Bara de acțiuni în lot e lipită
  deasupra barei de jos când bifezi ceva (altfel rămânea sus, departe de rândul bifat).
- **Revizuire potriviri:** carduri, bară de acțiuni în lot plutitoare, statisticile pe un rând (3 casete), „Reguli
  aplicate” coloană secundară, `aria-label` la bife.
- **Căutare avansată:** carduri, descrierea e coloană secundară.
- **Competitori:** carduri (URL și selector CSS secundare); la detaliu antetul se împarte pe rânduri și câmpurile
  selector CSS nu mai sunt „corectate” de tastatură (`autocapitalize`, `spellcheck`).
- **Descoperire produse:** contoarele de stare sunt ținte tactile, „Apariții” și „Rulări” sunt carduri (URL-uri,
  citite, sărite și coduri de model sunt secundare).
- **Surse auditate:** auditul fiecărei surse (indicatori, audit în vigoare, formular) și paginile-țintă sunt carduri
  cu eticheta deasupra; câmpurile numerice au `inputmode`, toate câmpurile au `aria-label`.
- **Asocieri excluse:** carduri, butonul „Anulează” pe toată lățimea.
- Teste: `tests/test_screens_l2.py` (23) — reguli CSS, clasele din șabloane, paritatea dintre rândurile din server și
  cele din JS, alinierea celulelor cu antetul pe paginile randate (fără ea etichetele din carduri se decalează).

### 11.5. Ce s-a făcut la M5 (ecrane de nivel 3)

- **Carduri (`table-cards`) la 21 de tabele noi:** Curățare (2, inclusiv rândurile din JS și rândul de previzualizare ca
  `panel-row`), Mărci (6), Reguli de potrivire, Laborator de scenarii (2, cu „Bifează toate de pe pagină” pe telefon),
  Agenți, Utilizatori, Jurnal MCP, Profiluri de site (sursă și bibliotecă), Mapare import, Atelier AI (candidați),
  Configurare scanare (URL-uri, selectori, istoricul joburilor: 3). Acțiunile din rând sunt `cell-actions`.
- **Rămân cu derulare orizontală** (decizie: sunt tabele de diagnostic sau cu coloane dinamice, un card nu le-ar
  face mai clare): tabelul cheie/valoare din Atelier, previzualizarea de mapare, tabelele de diagnostic construite
  în JS la Configurare scanare, panourile de rezultate și de configurare din procesarea AI în masă. Lista e fixată
  într-un test (`SCROLL_ONLY`).
- **Antete cu butoane** (`d-flex justify-content-between`) trec pe rânduri sub 768 px; legăturile lungi (`url-link`)
  se taie după lățimea ecranului; meniul Setări are ținte tactile, perechile cheie/valoare trec pe o coloană.
- **Securitate la atingere:** rândurile de URL din Configurare scanare inserau în `innerHTML` valori din baza de
  date; acum trec prin `escHtml()` (care acoperă și ghilimelele și valorile non-text).
- Teste: `tests/test_screens_l3.py` (15) — alinierea celulelor cu antetul la fiecare `table-cards` din toate
  șabloanele (exceptând lista de produse, al cărei antet vine dintr-o buclă Jinja, acoperită la M4), numărul de
  carduri pe 9 pagini randate, `escHtml`, regulile CSS.

### 11.6. Ce s-a făcut la M6 (PWA)

- **Manifest** (`/manifest.webmanifest`): nume și nume scurt „Scan Prod”, `display: standalone`, `start_url` și
  `scope` `/`, culoare `#0f172a`, limba `ro`, pictograme 192, 512 și „maskable” 512. `apple-touch-icon` (180) și
  metadatele iOS/Android în `base.html`.
- **Pictograme:** generate cu `tools/make_pwa_icons.py` (doar biblioteca standard, fără dependențe noi) în
  `app/static/pwa/`. Desen simplu (bare crescătoare pe fond închis), de înlocuit dacă proprietarul are o siglă.
- **Service worker** (`/sw.js`, servit de la rădăcină, `Cache-Control: no-cache`, `Service-Worker-Allowed: /`):
  precache doar pagina `/offline`, `offline.css` și o pictogramă; resursele `/static/` rețea-întâi cu rezervă din
  cache; **paginile HTML nu se păstrează niciodată**, cererile non-`GET`, SSE, API și cererile către alte origini nu
  sunt interceptate; la navigare fără rețea se arată `/offline`. Versiunea cache-ului (`scanprod-v1`) se schimbă
  manual la modificarea listei de precache.
- **Înregistrare** (`js/pwa.js`): doar în context sigur (https, `localhost`, `127.0.0.1`, `[::1]`); pe http
  simplu nu face nimic.
- **Cale publică nouă:** `/manifest.webmanifest`, `/sw.js` și `/offline` sunt accesibile fără autentificare
  (potrivire exactă, nu prefix: `/offline2` sau `/sw.js.map` cer tot autentificare; verificat de test). Nu conțin
  date. Lista este în `OPEN_EXACT_PATHS` din `app/utils/auth.py`.
- **Reconectare:** la revenirea în prim-plan, dacă un job e marcat „în curs” și fluxul SSE e închis fără
  interogare periodică activă, se redeschide fluxul (`visibilitychange` la Configurare scanare). Starea reală
  rămâne în baza de date.
- **Resurse locale (completare, 2026-12-23, cu acordul proprietarului):** Bootstrap 5.3.3, Font Awesome Free 6.5.0
  (fonturi `.woff2`) și Chart.js 4.4.3 sunt în `app/static/vendor/` (aceleași versiuni ca înainte pe CDN, descărcate
  o singură dată; proveniență și licențe în `app/static/vendor/README.md`). `base.html`, `auth/login.html`,
  `products/list.html` și `products/detail.html` nu mai conțin nicio adresă de CDN. Service worker-ul păstrează
  aceste fișiere (resurse `/static/`, rețea-întâi cu rezervă din cache), deci aplicația instalată își încarcă
  stilurile și pictogramele fără internet public. Paginile HTML tot nu se păstrează: fără rețea se arată `/offline`.
- **Nu s-a făcut:** deploy pe serverul public (service worker-ul cere HTTPS și `SESSION_COOKIE_SECURE=true`).
- Teste: `tests/test_vendor_local.py` (8: sume de control, fonturi existente, fără adrese de CDN, fișierele se
  servesc) și `tests/test_pwa.py` (16) — manifest, dimensiunile pictogramelor, metadatele din pagini, antetele
  service worker-ului, comportamentul lui pe simulatoare Node (`tests/sw_harness.js`, 25 de rezultate), scriptul
  de înregistrare, pagina offline fără resurse externe, căile publice exacte, handlerul de reconectare.

### 11.7. Ce s-a făcut la M8 (conformitate, după verificarea în browser)

**De ce.** M0–M6 fuseseră verificate doar prin teste statice. La cererea proprietarului („trebuie verificat… să respecte
standardele”) și pe baza criteriilor din SMO Manager (`documentatie/06_CRITERII_UI_MOBILE.md`,
`33_STD_09_UI_UX_ACCESIBILITATE.md`: 320/375/414/tabletă/desktop, WCAG 2.2 A+AA, contrast 4,5:1, ținte 24 px, reflow
la 320 px, fără depășire orizontală, o singură margine pe telefon) s-a rulat pentru prima dată interfața într-un browser
real (Chrome headless, Playwright existent în mediul SMO, doar pe `127.0.0.1`, date sintetice din
`tools/demo_server.py`, bază temporară). Măsurat pe 35 de pagini × 7 lățimi (320, 360, 375, 414, 768, 1024, 1440).

**Ce a ieșit bine (măsurat):** nicio pagină nu depășește orizontal ecranul la nicio lățime; zero erori de consolă și
zero răspunsuri HTTP ≥ 400; antetul, meniul-sertar și bara de jos se comportă ca în specificație.

**Ce nu respecta standardul (măsurat, înainte de M8) și ce s-a făcut:**

| Constatare | Criteriu | Corecție |
|---|---|---|
| `<html lang="en">` pe toate paginile aplicației | WCAG 3.1.1 | `lang="ro"` |
| Nicio legătură „Sari la conținut”; `<main>` fără țintă | 2.4.1 | `skip-link` + `main#main-content` |
| Albastrul de accent (`#2f80ed`) ca text: 3,87:1; legături Bootstrap pe fundal gri 4,36:1; subsol 3,99:1; `text-warning` 1,63:1, `text-info` 1,96:1; cod roz 4,06:1; badge alb pe galben 1,63:1; badge „potriviri în așteptare” alb pe alb în Laborator | 1.4.3 | jetoane în `a11y.css`: `--accent-text`, `--text-muted`, culori de legătură, cod, utilitare `text-warning/info`, badge-uri deschise cu text închis |
| Text de 10,4–11,9 px (51 de declarații în șabloane și CSS) | lizibilitate; propriul prag de 12 px | ridicate la 0,75 rem la sursă; plasă pentru `em` din Bootstrap |
| Bife, comutatoare, legături singure pe rând de 13–22 px | 2.5.8 | bife 24 px (28 px pe ecran tactil), comutatoare mai late, legături izolate cu înălțime minimă 24 px, `summary` și butonul de închidere ale ghidului 44 px pe ecran tactil |
| ~45 de câmpuri fără nume accesibil (etichete fără `for`, câmpuri fără etichetă, bife de rând, comutatoarele regulilor, `btn-close` fără `aria-label`) | 1.3.1, 3.3.2, 4.1.2 | `for`/`id` asociate (93 de perechi), `aria-label` unde nu există etichetă vizibilă, cu numele produsului/regulii/utilizatorului |
| Tabele cheie–valoare fără celule de antet | 1.3.1 | `<th scope="row">` (3 șabloane) |
| Nu există focus vizibil propriu și nici protecție împotriva barelor fixe | 2.4.7, 2.4.11 | `:focus-visible` 3 px, `scroll-padding` sub bara de sus și deasupra barei de jos |
| Nu se ține cont de „mișcare redusă” în afară de sertar | preferință de sistem | regulă globală |
| Pe telefon: pagina în cadre repetate (fundal → suprafață rotunjită → card), 25 px pierduți pe lateral la 320 px; bara „Urmează” ocupa ~160 px cu butonul înghesuit și textul tăiat | SMO 06 §2–§4 | suprafața pe toată lățimea, o singură margine; bara „Urmează” compactă (titlu + închidere, butonul pe tot rândul) |

**Cum e organizat:** un strat final `css/a11y.css`, încărcat după `extra_head` (ca `mobile.css` din SMO); `!important` doar la
utilitarele Bootstrap care îl folosesc, cu motivul scris (testat). Textul sub 12 px nu mai poate reapărea:
`tests/test_conformity.py` (15) calculează contrastul din valorile scrise în CSS, verifică `lang`, legătura de salt, un singur
`<main>`, numele accesibile ale tuturor câmpurilor, linkurilor și butoanelor pe 34 de pagini randate, id-uri unice,
antete de tabel și lipsa oricărui `font-size` sub 12 px în șabloane, CSS și JS.

**Completare M8 — meniurile din conținut (după observația proprietarului, 2026-12-23).** Pe telefon, meniul secțiunilor din
Setări (Prezentare, Contul meu, Utilizatori, … Sistem) era un bloc de 9 legături pe rânduri neregulate, ~330 px din primul ecran
la fiecare pagină de setări; iar la Setări → Domeniu cardurile erau **tăiate la dreapta**. Cauza: o coloană de grilă `1fr`
(= `minmax(auto, 1fr)`) se lărgea după un text lung (`http://…/mcp`), iar suprafața principală taie conținutul (`overflow: clip`)
în loc să deruleze, deci nu apărea derulare orizontală și auditul de la prima trecere nu a văzut depășirea (acum auditul
numără ca „în siguranță” doar containerele care derulează). Corecții: coloane `minmax(0, 1fr)`, containere de text care pot fi
mai înguste decât conținutul (`min-width: 0`, `overflow-wrap`), select-uri cu `max-width: 100%`, antet cu insigne care trec pe rând nou
(Scanare), iar **meniul Setărilor este acum o bandă de „pastile” pe un singur rând, lipită sub bara de sus, care derulează lateral
și se centrează singură pe secțiunea activă**; titlul și eticheta „admin” dispar pe telefon; filele „Import CSV / Scraping Web” derulează
lateral ca cele din Configurare scanare. Teste: `tests/test_content_menus.py` (10; controale negative 10/10 DETECTATE).

**Instrumente (opționale, locale):** `tools/demo_server.py` (instanță cu date inventate, bază temporară, implicit pe
`127.0.0.1`; portul 5060 e blocat de Chrome) și `tools/ui_audit.py` (măsoară în browser: depășire orizontală, ținte, text,
câmpuri sub 16 px, nume lipsă, id-uri duplicate, contrast, erori). Playwright nu e dependență a proiectului.

**Rămase (nu s-au putut sau nu s-au vrut automatizate):** focus și ordinea tastaturii în fiecare ecran, cititor de ecran
(NVDA/TalkBack/VoiceOver), zoom 200 % și spațierea textului, contrastul pe fundaluri cu gradient (măsurătoarea le sare),
aspectul pe dispozitive reale; textele interfeței au în mare parte diacritice lipsă („spatiu”, „comparatii”, „Cautare”):
corectura de conținut e separată; pe mobil interfața folosește carduri la tabele (SMO folosește implicit derulare
orizontală și carduri doar ca excepție testată), aici excepția este documentată și testată (§11.3–§11.5).

## 12. Decizii

**Luate (2026-12-22):**

- designul este standard pentru telefon și tabletă, iar toate cele trei niveluri de ecrane se folosesc pe mobil;
- framework-ul rămâne Bootstrap;
- nu există notificări (nici push);
- aplicația se numește **Scan Prod**; pictograma și culorile urmează paleta actuală (`theme-color` `#0f172a`);
- nu se instalează instrument de browser automat.

**Rămase deschise:**

1. Dispozitivele de verificare (modelele de telefon și de tabletă și orientarea tabletei), necesare pentru
   lista de control de la §10.
2. Cele patru destinații din bara de jos (propus: Acasă/Ghid, Produse, Scanare, Descoperire).
3. ~~Bootstrap și Font Awesome găzduite local~~ — **decis și făcut 2026-12-23** (§11.6).
4. Distribuirea: doar PWA (propus pentru început) sau și magazine de aplicații (M7, `DEFERRED`).
5. Funcții offline: propus niciuna (§8).

## 13. Neacoperit

- Aplicație nativă scrisă separat (interfață proprie): în afara acestei specificații.
- Redesenarea identității vizuale: se păstrează paleta și stilul actual, doar se adaptează.
- Modul offline cu scriere locală: exclus deliberat (§8).
