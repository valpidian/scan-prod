# Specificație — relațiile produs, categorie, brand și detecția produselor lipsă

**Stare:** PROPOSED, 2026-12-22. Descrie algoritmii; nu autorizează cod, schemă sau migrare.
**Documente legate:** [Strategie](Strategie_descoperire_produse_branduri.md) ·
[Analiză arhitectură](Analiza_arhitectura_pentru_descoperire.md) ·
[Specificație CSV WooCommerce](Specificatie_CSV_WooCommerce.md)

Notații: **O** = sursa proprie (panoucomanda.ro); **S** = un site din domeniu; **B** = brand;
**C** = categorie proprie; **c** = categorie de pe un site extern.

---

## 1. Entități și relații

```text
 brands ──< brand_aliases
   │
   ├──< brand_categories >── own_categories ──< own_categories (parent_id, ierarhie)
   │        (matricea permisă)       │
   │                                 ├──< category_sources >── competitors (site-uri din domeniu)
   │                                 │
   │                                 └──< category_mappings >── (competitor, text categorie externă c)
   │
 competitor_products (apariții; pentru O = catalogul propriu)
   │   brand_id (nou, rezolvat din alias), mpn, gtin (noi)
   ├──< own_product_categories >── own_categories      (doar pentru O; mai multe categorii)
   └──< candidate_sightings >── discovered_candidates ──> brands, own_categories
```

Relațiile principale:

- **produs propriu – categorie:** multe-la-multe, din export, ca în WooCommerce;
- **brand – categorie (matricea):** derivată din catalogul propriu, ajustabilă manual;
- **categorie proprie – site din domeniu:** configurată manual;
- **categorie externă – categorie proprie:** învățată din asocieri, plus confirmare manuală;
- **candidat – apariții:** unul-la-mai-multe, după consolidare.

## 2. Normalizarea brandurilor

1. Forma canonică a textului: litere mari, fără diacritice, spații multiple comprimate, fără sufixe juridice
   frecvente (`SRL`, `SA`, `GMBH`, `A/S`, `S.P.A.`, `LTD`, `INC`) și fără punctuație de capăt.
2. Căutare în `brand_aliases` (forma canonică → `brand_id`). Dacă alias-ul nu există:
   - dacă un brand existent are similaritatea textului ≥ 0,92, se **propune** alias-ul, fără creare automată;
   - altfel brandul rămâne „nerezolvat” și apare în lista de normalizare pentru operator.
3. Brandurile catalogului propriu se creează la import. Ele sunt referința; brandurile de pe site-uri
   externe se leagă doar prin alias-uri.
4. Un produs extern al cărui brand nu se rezolvă la un brand propriu **nu intră** în descoperire.
   Asta aplică automat regula „doar brandurile pe care le avem”.

## 3. Matricea brand–categorie

Pentru fiecare pereche (B, C) din catalogul propriu:

```text
n_own(B, C) = numărul de produse proprii active cu brand B și categoria C
              (un produs în mai multe categorii contează în fiecare)
```

Regulă de generare automată: perechea intră în matrice cu `status = activ`, `origin = auto` dacă
`n_own(B, C) ≥ MIN_OWN` (propunere: `MIN_OWN = 1`). Operatorul poate:

- trece o pereche în `exclus` (de exemplu, un produs pus accidental în categorie);
- adăuga o pereche `origin = manual` cu `n_own = 0` (extindere intenționată);
- seta `max_new_per_run` (plafon de propuneri la o rulare).

**Categoriile părinte:** o pereche (B, C) se aplică doar categoriei C, nu și subcategoriilor sau
părinților, ca încadrarea să rămână precisă. Agregatele pe părinți sunt doar pentru raportare.

La fiecare reimport al catalogului propriu, perechile `auto` se recalculează; cele `manual` și `exclus`
se păstrează.

## 4. Maparea categoriilor externe (învățată din asocieri)

> **Revizia 2 a strategiei:** încadrarea principală se face prin **paginile-țintă** (categorie proprie ↔ URL de
> categorie pe site, `category_target_pages`). O apariție descoperită pe o pagină-țintă a lui C are categoria C
> fără mapare. Mecanismul de mai jos rămâne pentru variantele secundare (sitemap, căutarea site-ului) și ca
> verificare. Datele actuale nu au categorie completată (vezi analiza datelor, D1), deci el pornește doar după
> ce se extrag breadcrumb-urile și se confirmă asocieri.

### 4.1. Sursa de dovezi

O **dovadă** este o asociere confirmată între un produs propriu p (cu categoriile C₁…Cₖ) și un produs
extern q de pe site-ul S (cu textul de categorie c). Sursele de asocieri confirmate:
`product_associations`, `product_match_scores.status = confirmed` și potrivirile sigure (GTIN identic sau
brand + MPN identic) din consolidare.

### 4.2. Calcul

Pentru fiecare (S, c) și fiecare categorie proprie C:

```text
votes(S, c, C) = numărul de dovezi în care q are (S, c), iar p are categoria C
total(S, c)    = numărul de dovezi cu (S, c)
share(S, c, C) = votes(S, c, C) / total(S, c)
```

Maparea propusă pentru (S, c) este categoria C cu `share` maxim. Starea se stabilește astfel:

| Condiție | Stare mapare |
| --- | --- |
| `total ≥ 5` și `share ≥ 0,80` | `auto` (folosită direct; operatorul o poate corecta) |
| `total ≥ 2` și `share ≥ 0,60` | `propus` (cere confirmare) |
| altfel | `nedeterminat` (mapare manuală sau asistată de AI) |
| confirmare sau introducere de operator | `manual` (are prioritate și nu se recalculează) |

Pragurile sunt valori inițiale, configurabile.

### 4.3. Pornirea la rece și cazurile fără dovezi

- **Pornire la rece:** cu puține asocieri, operatorul mapează manual primele categorii ale fiecărui site
  (de obicei câteva pe categorie proprie). Restul vine din dovezi, pe măsură ce se confirmă asocieri.
- **Fără dovezi:** se propune categoria după similaritatea textului c cu numele categoriilor proprii
  (inclusiv calea părinților) sau prin AI, întotdeauna ca `propus`, niciodată `auto`.
- **Text de categorie lipsă pe produsul extern:** se încearcă breadcrumb-ul din JSON-LD
  (`BreadcrumbList`), apoi categoria paginii din care a fost descoperit URL-ul (cunoscută din
  `category_sources`).

## 5. Detecția produselor lipsă

Pentru fiecare pereche activă (B, C) și fiecare site S auditat (`source_audits = aprobat`) din `category_sources(C)`:

1. **Apariții relevante:** produsele lui S cu `brand_id = B` descoperite pe o pagină-țintă a lui C sau,
   pentru variantele secundare, cu categoria externă mapată la C (`auto` sau `manual`). Cu mapare `propus`,
   apariția intră ca „de verificat”, nu ca propusă.
2. **Consolidare** în candidați (§6).
3. **Este deja la noi?** Un candidat este `existent` dacă oricare apariție a lui:
   - are o asociere confirmată cu un produs propriu; sau
   - are GTIN sau brand + MPN identic cu un produs propriu; sau
   - are scor de potrivire ≥ `MATCH_SURE` (propunere: 0,85) cu un produs propriu, după regulile active.
   Între `MATCH_REVIEW` (0,60) și `MATCH_SURE`, candidatul este `posibil existent` și merge la revizuire
   cu produsul propriu alăturat.
4. Rămân **lipsă** candidații care nu sunt `existent` sau `posibil existent`.

## 6. Consolidarea aparițiilor în candidați

Ordinea cheilor, de la cea mai sigură:

| Nivel | Cheie | Acțiune |
| --- | --- | --- |
| K1 | GTIN valid (cifră de control verificată) | grupare automată |
| K2 | brand_id + MPN normalizat (fără spații, cratime, puncte; litere mari) | grupare automată |
| K3 | brand_id + cod de model normalizat (`model_code`: MPN/SKU din date structurate, „SKU: …” din titlu, `extract_model`) identic + similaritate titlu ≥ 0,72 | grupare automată; cheia principală în practică, pentru că datele actuale nu au GTIN |
| K4 | brand_id + scor de potrivire între `MATCH_REVIEW` și `MATCH_SURE` | propunere de grupare, confirmată de operator |

Restricții:

- două apariții de pe **același site** nu se grupează între ele (sunt produse diferite ale aceluiași site,
  cu excepția duplicatelor de URL);
- un candidat nu poate avea branduri diferite;
- dacă două apariții ale unui candidat au GTIN diferite, candidatul se marchează `conflict` și nu se
  exportă până la decizia operatorului.

Atributele candidatului: brand_id, gtin, mpn, titlu reprezentativ (cel mai frecvent după normalizare sau
cel de pe site-ul cu prioritate), categoria proprie, uzanța, prețurile min/median/max, prima și ultima
apariție.

## 7. Scorul de uzanță și ordonarea

```text
usage(X)    = numărul de site-uri distincte din category_sources(C) pe care X are apariții
coverage(X) = usage(X) / numărul de site-uri active din category_sources(C)
```

Un candidat lipsă devine `propus` dacă `usage ≥ N(C)` (implicit 2). Pentru revizuire se ordonează după:

1. `usage` descrescător;
2. `coverage` descrescător (contează la categoriile cu puține site-uri);
3. prospețimea ultimei apariții (cele vechi de peste 90 de zile coboară);
4. `n_own(B, C)` descrescător (brandurile puternice la noi întâi).

Opțional, la decizia proprietarului: o pondere per site (un site de nișă relevant contează mai mult
decât un marketplace generalist).

## 8. Stările candidatului

```text
descoperit ─► (filtre R1–R4) ─► propus ─► aprobat ─► exportat ─► publicat (confirmat pe site)
              │                  ├─► respins  (memorat; nu reapare)
              │                  └─► amânat   (reapare la rularea următoare)
              ├─► existent           (e deja la noi)
              ├─► posibil existent   (de verificat lângă produsul propriu)
              ├─► sub prag           (usage < N; păstrat pentru rulările următoare)
              ├─► neîncadrat         (fără categorie mapată)
              └─► conflict           (date contradictorii)
```

La reimportul catalogului propriu, un candidat `exportat` care apare acum în catalog trece în
`publicat` (închiderea buclei).

## 9. Valori configurabile (inițiale)

| Parametru | Valoare | Semnificație |
| --- | --- | --- |
| `MIN_OWN` | 1 | produse proprii minime pentru o pereche auto în matrice |
| `N(C)` | 2 | uzanță minimă pe categorie |
| `MATCH_SURE` | 0,85 | „același produs” sigur |
| `MATCH_REVIEW` | 0,60 | prag de revizuire |
| mapare `auto` | total ≥ 5, share ≥ 0,80 | categorie externă mapată automat |
| mapare `propus` | total ≥ 2, share ≥ 0,60 | categorie externă propusă |
| alias brand propus | similaritate ≥ 0,92 | variantă de scriere a unui brand existent |
| vechime apariție | 90 de zile | după care apariția nu mai contează la prospețime |
