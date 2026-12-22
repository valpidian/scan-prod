# Specificație — CSV WooCommerce: importul catalogului propriu și exportul produselor noi

**Stare:** PROPOSED, 2026-12-22. Formatul exact al magazinului se confirmă pe un export real
(`NOT_RUN`).
**Documente legate:** [Strategie](Strategie_descoperire_produse_branduri.md) ·
[Analiză arhitectură](Analiza_arhitectura_pentru_descoperire.md) ·
[Specificație relații](Specificatie_relatii_brand_categorie.md)

---

## 1. Principii

- Formatul este cel al **exportatorului și importatorului de produse incluse în WooCommerce**
  (Produse → Export / Import), cu antetele lui în engleză.
- Importul catalogului propriu nu modifică nimic pe site; doar citește fișierul.
- Exportul produselor noi creează **ciorne** (`Published = 0`). Publicarea rămâne o decizie pe site.
- Fișierele nu conțin secrete, prețuri de achiziție sau date ale clienților.

## 2. Importul catalogului propriu (panoucomanda.ro → SCAN-PROD)

### 2.1. Coloane folosite

| Antet WooCommerce | Câmp SCAN-PROD | Obligatoriu | Observații |
| --- | --- | --- | --- |
| `ID` | identificator extern al produsului propriu | da | cheia stabilă pentru reimport |
| `Type` | — | da | se importă `simple` și `variable`; `variation` se leagă de părinte (§2.3) |
| `SKU` | `sku` | recomandat | dacă lipsește, cheia rămâne `ID` |
| `Name` | `title` | da | |
| `Published` | stare | da | `1` = activ; `0` / `-1` se importă ca inactiv și nu intră în matrice |
| `Categories` | categorii proprii | da | format „Părinte > Copil, Altă categorie” (§2.2) |
| brand (§2.4) | `brand` → `brand_id` | da | fără brand, produsul nu intră în matrice |
| `Regular price`, `Sale price` | `pret` | da | prețul curent = `Sale price` dacă există |
| `GTIN, UPC, EAN, or ISBN` (sau meta `_global_unique_id`) | `gtin` | nu | câmpul GTIN inclus în WooCommerce din 9.2; antetul exact se confirmă pe export |
| atribut sau meta cod producător | `mpn` | nu | de confirmat unde se ține pe site |
| `Short description`, `Description` | `descriere` | nu | doar pentru potrivire; nu se exportă înapoi |
| `Images` | — | nu | nu se importă |

### 2.2. Categoriile

- Coloana `Categories` conține mai multe categorii separate prin virgulă. Fiecare categorie este o cale
  ierarhică separată prin ` > `. Virgula și `>` din numele unei categorii apar escapate cu `\`.
- Fiecare cale se descompune în noduri `own_categories` (nume + părinte). Identitatea unei categorii
  este calea completă, nu doar numele (două „Accesorii” sub părinți diferiți sunt categorii diferite).
- Produsul se leagă de **frunza** fiecărei căi. Rezolvă limita actuală de 120 de caractere pentru
  `categorie` (analiză L2).

### 2.3. Produse variabile

- Matricea și potrivirea folosesc produsul **părinte** (`variable`). Variațiile contribuie doar cu SKU-uri
  și coduri suplimentare pentru recunoașterea produselor existente.

### 2.4. Unde se află brandul (de confirmat pe site)

Variante posibile, în ordinea preferinței:

1. coloana `Brands` (taxonomia de branduri inclusă în WooCommerce din versiunea 9.6, dacă e folosită);
2. un atribut global, de exemplu `Attribute 1 name = Brand` cu valoarea în `Attribute 1 value(s)`;
3. o taxonomie a unui modul de branduri exportată ca meta;
4. o categorie dedicată brandurilor (nerecomandat; se separă la import).

Importul primește prin mapare coloana sau atributul folosit, ca în interfața de mapare existentă.

### 2.5. Reimportul

- Cheia este `ID`. Produsele care dispar din export devin inactive, fără ștergere.
- După reimport se recalculează matricea (perechile `auto`) și se închid candidații `exportat` care au
  apărut între timp pe site (`publicat`).

## 3. Exportul produselor noi (SCAN-PROD → WooCommerce)

### 3.1. Coloane

| Antet WooCommerce | Valoare | Observații |
| --- | --- | --- |
| `Type` | `simple` | variațiile nu se generează automat |
| `SKU` | regula de SKU a magazinului (§3.2) | unic; validat față de catalogul propriu |
| `Name` | titlul aprobat de operator | |
| `Published` | `0` | ciornă |
| `Visibility in catalog` | `visible` | se aplică la publicare |
| `Categories` | calea completă a categoriei proprii | exact ca în export, ca să nu se creeze categorii noi |
| brand | coloana sau atributul de la §2.4 | aceeași formă ca la import |
| `Regular price` | prețul aprobat | gol dacă operatorul nu a stabilit preț |
| `GTIN, UPC, EAN, or ISBN` | GTIN, dacă e cunoscut | același antet ca la import |
| cod producător | MPN | aceeași locație ca la import |
| `Short description`, `Description` | doar conținut din surse aprobate (strategie §4) | gol în lipsa lor |
| `Images` | doar URL-uri din surse aprobate | gol în lipsa lor |
| `Meta: _scanprod_candidate_id` | ID-ul candidatului | trasabilitate și închiderea buclei |

### 3.2. SKU

- Regula de SKU este a magazinului (de confirmat): prefix + cod producător, cod intern secvențial sau
  MPN.
- Nu se folosește SKU-ul unui site din domeniu.
- Exportul se oprește pentru un produs dacă SKU-ul există deja în catalogul propriu sau apare de două ori
  în același fișier.

### 3.3. Reluare fără duplicate

- Fiecare export are un identificator și o listă de candidați. Un candidat `exportat` nu se mai exportă,
  decât la cererea explicită a operatorului.
- Importul pe site cu opțiunea „Actualizează produsele existente” se folosește doar pentru corecturi; la
  prima încărcare, opțiunea rămâne debifată, ca SKU-urile duplicate să fie refuzate de WooCommerce.

### 3.4. Validări înainte de scrierea fișierului

- categoria există în catalogul propriu importat;
- perechea (brand, categorie) este `activ` în matrice;
- SKU unic;
- candidatul este `aprobat` și nu e în `conflict`;
- codificare UTF-8 cu BOM (ca Excel să afișeze corect diacriticele), separator virgulă, ghilimele
  standard.

## 4. Pasul următor: încărcarea automată

Exportul CSV rămâne formatul de referință. Încărcarea automată (strategie §3.9) va trimite aceleași
câmpuri, tot ca ciorne, cu aceleași validări și cu identificatorul candidatului pentru reluare sigură.
