# Specificație — date de produs complete, comparare și aplicația pe toate dispozitivele (propunere, 2026-12-26)

**Written for:** proprietarul aplicației și agenții care continuă implementarea.
**Stare:** deciziile din §7 au fost confirmate de proprietar la 2026-12-26 (propunerile din document, inclusiv: monedă lipsă = RON, TVA inclus, specificații ca JSON, cheie de comparare GTIN/MPN apoi asocieri, imaginile pe CMP002/CMP005 se opresc până se închide lista de câmpuri).
**DP1 și DP2: publicate pe serverul dedicat la 2026-12-26** (migrarea `c8e1a5f3d927` aplicată, copie de rezervă în `/opt/scan-prod/backup/dp1_dp2_20261226/`).
**DP3 (mod „completează câmpurile goale”) și DP4 (filtre în lista de produse): făcute local**, de publicat. DP5–DP7: de făcut.
**Relații:** [Plan de etape](Plan_etape_implementare.md) ·
[Fluxuri, limite, WooCommerce](Fluxuri_limite_situatii_WooCommerce.md) ·
[Specificație design mobil și tabletă](Specificatie_design_mobil_tableta.md) ·
[Analiza de risc a scanării de imagini](Analiza_risc_scanare_imagini.md).

## 1. Scop

Fiecare produs scanat trebuie să aibă destule date încât să poată fi:
1. **căutat și filtrat** după sursă, brand, categorie, preț, disponibilitate;
2. **comparat** cu alte produse (aceleași sau echivalente), în același loc, pe orice ecran;
3. **urmărit în timp**: evoluția prețului, ce s-a schimbat și când a fost scanat ultima dată;
4. **afișat complet**: imagine, descriere, parametri, unitate de măsură.

**Regula de ordine:** întâi se hotărăște lista completă de câmpuri, apoi se scanează. Un câmp adăugat după
scanare cere o nouă trecere peste sursă; pe CMP009 asta înseamnă ~40.000 de pagini (17–33 de ore). Din acest motiv
nu se pornesc scanări mari înainte de DP1–DP2.

## 2. Ce există astăzi

| Domeniu | Stare |
|---|---|
| Câmpuri stocate pe produs | SKU, titlu, preț, brand, descriere, categorie (cale din breadcrumb), imagine (adresă), URL, data scanării (`imported_at`), data creării |
| Istoric de preț | tabel `price_history` (preț + dată + sursă); grafic pe pagina produsului |
| Selectori configurabili | sku, titlu, preț, brand, descriere, categorie, imagine (per sursă) |
| Citite din pagină dar **aruncate** | `mpn`, `gtin` (se păstrează doar în tabelele de descoperire), `is_product` |
| Descrierea | din date structurate se taie la 300 de caractere |
| Filtre în lista de produse | sursă, text, sortare, stare AI. **Nu există**: brand, categorie, interval de preț, „fără imagine/preț/categorie”, „scanat înainte de” |
| Comparare | asocieri între produsul propriu și ale concurenței (AI, scoruri de potrivire). **Nu există** o vedere unică pe 2–N produse, una lângă alta |
| Dispozitive | structură pentru telefon, tabletă și desktop (M0–M8), Activitate, „Toate sursele”. Verificarea pe dispozitive reale (lista de control M1) rămâne necompletată |

### Acoperirea datelor, măsurată pe serverul real (2026-12-26)

| Sursă | Produse | Cu preț | Cu brand | Cu categorie | Cu imagine |
|---|---|---|---|---|---|
| CMP001 | 562 | 89% | 100% | 0% | 0% (site blocat de verificarea anti-bot pentru IP-ul serverului) |
| CMP002 | 639 | 100% | 100% | 0% | 0% |
| CMP004 | 251 | 81% | 100% | 0% | 0% (certificatul HTTPS al site-ului a expirat) |
| CMP005 | 4.276 | 100% | 100% | 0% | 0% |
| CMP007 | 247 | 84% | 0% | 0% | ~84% (207 imagini) |
| CMP008 | 17 | 0% | 100% | 100% | 0% |
| CMP009 | 40.077 | 95% | 100% | 100% | 0% |

Concluzii: **categoria lipsește pe 5 din 7 surse**, deci „liste pe categorii” nu merge încă; imaginea lipsește aproape peste tot;
descrierea nu e măsurată (trebuie adăugată în raportul de calitate).

## 3. Catalogul de câmpuri țintă

Legendă: **E** = există, **P** = parțial, **L** = lipsește. „Sursa” = de unde se poate lua fără selector special.

| Grup | Câmp | Stare | Sursa / observație |
|---|---|---|---|
| Identitate | titlu, SKU, brand | E | JSON-LD, selector |
| | GTIN, MPN | L (citite, nepăstrate) | JSON-LD; cheie de comparare între surse |
| | URL, sursă | E | |
| Preț | preț curent | E | |
| | monedă | L | `offers.priceCurrency`; presupus RON dacă lipsește |
| | preț vechi / redus | L | `priceSpecification`, selector |
| | TVA inclus | L | de stabilit pe sursă (întrebare deschisă din documentul de fluxuri) |
| | unitate de măsură (buc, m, kg, set…) | L | `unitCode` din JSON-LD, selector, sau extragere din text lângă preț/titlu |
| | preț pe unitate (lei/m, lei/kg) | L | calculat când există unitate și cantitate |
| Stoc | disponibilitate | L | `offers.availability`, selector |
| Conținut | descriere completă | P | scoaterea limitei de 300 de caractere; selector |
| | imagine principală | P | există câmpul; lipsește conținutul (scanarea de imagini) |
| | imagini suplimentare | L | opțional, doar adrese |
| Clasificare | categorie (cale) | P | doar CMP008/CMP009 |
| | categorie normalizată (arborele propriu) | P | tabelele există (E1a), fără legătură cu căile surselor |
| Parametri | specificații (tensiune, putere, debit, dimensiuni…) | L | `additionalProperty` din JSON-LD sau tabelul de specificații din pagină |
| Timp | prima apariție | E (`created_at`) | |
| | ultima scanare | P | `imported_at` se schimbă doar la scanarea completă; scanările parțiale (imagini) nu o ating |
| | evoluția prețului | P | grafic pe produs; lipsesc vederea pe sursă/categorie și lista „ce s-a schimbat” |

## 4. Funcții necesare (fluxul)

1. **Raport de completitudine pe sursă și pe câmp** (în „Toate sursele” și în Calitate): cât din fiecare câmp e completat.
2. **Scanare completă într-o singură trecere**: aceleași cereri aduc toate câmpurile din §3 (nu câte o trecere pe câmp).
3. **Scanare parțială „doar câmpurile lipsă”** (generalizarea modului de imagini): completează ce lipsește, fără să atingă restul.
4. **Listă de produse cu filtre** (sursă, brand, categorie, preț de la–până la, lipsuri, data scanării) și coloane alese de utilizator.
5. **Pagina de categorii**: lista pe categorii, cu număr de produse și acoperire; legarea căilor surselor la categoriile proprii.
6. **Compararea produselor**: selectezi 2–N produse (sau pornești de la un produs propriu și asocierile lui) și le vezi alăturat:
   imagine, preț, preț pe unitate, parametri, disponibilitate, data scanării.
7. **Evoluția prețurilor**: grafic cu mai multe surse pe același produs echivalent; vedere „schimbări de preț” (ce a crescut/scăzut, de la/până la).
8. **Reguli de siguranță**: o schimbare de preț ieșită din comun (de exemplu >50%) se marchează, nu se acceptă mut; detectarea paginilor anti-bot există deja.

## 5. Dispozitive: ce trebuie să respecte fiecare ecran nou

Reguli preluate din specificația de design (nu se reinventează):
- **Telefon (<576 px):** tabelele devin carduri (`table-cards`); acțiunile principale la îndemâna degetului; ținte de atingere ≥ 44 px; fără derulare orizontală a paginii.
- **Tabletă (768–991 px):** aceleași bare, sertar de cel mult 320 px; tabelele cu priorități pe coloane.
- **Desktop:** meniu lateral, tabele complete.
- **Comparare** are nevoie de o regulă proprie: pe telefon, produsele se așază **unul sub altul pe secțiuni** (parametru cu parametru), nu în coloane care derulează orizontal.
- Fiecare ecran nou intră în `tests/test_design_baseline.py` (pragurile nu au voie să crească) și în lista de control pe dispozitive.
- Verificarea pe telefon și tabletă reale rămâne a proprietarului (lista M1, necompletată).

## 6. Etape propuse

| ID | Conținut | Depinde de | Atinge datele? |
|---|---|---|---|
| DP1 | Model de date: coloane noi pe `competitor_products` (monedă, preț vechi, unitate, disponibilitate, GTIN, MPN, specificații ca JSON, ultima scanare) + migrare aditivă, idempotentă; descrierea fără limita de 300 | decizii §7 | migrare pe date reale (cere aprobare) |
| DP2 | Scanner: extrage toate câmpurile din JSON-LD/microdata și, unde cere sursa, prin selectori noi (unitate, stoc, specificații, preț vechi); raport de completitudine | DP1 | nu |
| DP3 | Mod de scanare „doar câmpurile lipsă” (extinde modul de imagini); planul de rulare pe surse, cele mici întâi | DP2 | scanări pe surse externe (aprobare per sursă) |
| DP4 | Lista de produse: filtre, coloane, carduri pe telefon | DP1 | nu |
| DP5 | Categorii: arbore, legarea căilor surselor la categoriile proprii, pagină de categorii | DP4, E1a | nu |
| DP6 | Compararea produselor + evoluția prețurilor pe mai multe surse + „schimbări de preț” | DP4, DP2 | nu |
| DP7 | Poarta dispozitivelor: teste de structură + completarea listei de control pe telefon/tabletă | după fiecare etapă | nu |

Ordinea recomandată: **DP1 → DP2 → (scanare de probă pe CMP007/CMP002) → DP4 → DP3 pe restul surselor → DP5 → DP6**.
DP4 se poate face în paralel cu DP2, fiindcă lucrează pe câmpurile existente.

## 7. Decizii cerute proprietarului

1. **Câmpuri obligatorii vs opționale** pentru ca un produs să fie considerat „complet” (propunere: titlu, preț, monedă, imagine, categorie obligatorii; unitate, specificații, stoc opționale).
2. **Unitatea de măsură**: se ia din pagină (unde există) sau o stabilim noi pe categorie? Propunere: din pagină, cu completare manuală pe categorie.
3. **Specificațiile** (parametri): stocate ca JSON pe produs (simplu, suficient pentru afișare și comparare) sau tabel separat (căutare după valoare, mai mult de construit). Propunere: JSON acum, tabel când apare nevoia de filtrare după valoare.
4. **Cheia de comparare**: GTIN/MPN când există, apoi asocierile existente (AI + confirmare). Se acceptă?
5. **Moneda și TVA**: toate sursele în RON? Prețurile sunt cu TVA inclus pe toate?
6. **Blocajele de sursă**: CMP001 (verificare anti-bot pentru IP-ul serverului) și CMP004 (certificat expirat) au nevoie de acțiune la site-urile respective.
7. **Aprobarea migrării** DP1 pe baza de date de pe serverul dedicat (cu copie de rezervă), după ce se confirmă lista de câmpuri.

## 8. Pilot „completează câmpurile goale” pe CMP002 (2026-12-26)

- Trecerea 1 (fără selectori noi): 644 URL-uri, 639 produse completate, 0 erori, ~15 minute. Imagine 100%, preț 100%, monedă 99%, disponibilitate 99%. Imaginile sunt pe serie de produs (146 distincte; una apare la 74 de pompe Pedrollo 4SR), nu logo.
- Trecerea 2 (selector `specificatii` = `#tab-specification`, salvat în configurarea sursei): 573 produse completate, 71 fără tabel de specificații (accesorii), 0 erori. Pe un eșantion de 30: 26 cu specificații (în medie 8,3 parametri), toate cu descriere.
- Rămân goale pe CMP002: categorie (breadcrumb-ul are doar produsul; se ia din paginile de listare, DP5), unitate (se stabilește pe categorie), GTIN/MPN (site-ul nu le publică).
- Pentru DP6: numele parametrilor conțin unitatea („Putere (kw)”, „Debit maxim (l/min)”) și diferă între surse; compararea cere normalizarea numelor și a valorilor.
