# Listă de control pe dispozitive — shell-ul și componentele pentru telefon și tabletă (M1, M2)

**Stare:** de completat de proprietar. Eu nu pot deschide aplicația într-un browser, deci verificarea vizuală
este `NOT_RUN` până o confirmi. Testele automate (`tests/test_shell.py`) apără structura și comportamentul
sertarului pe un DOM simulat, nu aspectul.

**Cum se încearcă:** deschide aplicația pe telefon și pe tabletă (sau în browserul de calculator cu fereastra
îngustată sub 992 px, de exemplu cu `F12` → mod dispozitiv). Notează `OK` sau ce nu merge, cu dispozitivul.

## 1. Telefon, portret (sub 576 px)

| # | Verificare | Rezultat |
|---|---|---|
| 1 | Sus apare bara închisă cu ☰, numele paginii, lupa și pictograma de cont; jos, bara cu Acasă, Produse, Scanare, Descoperire, Mai mult | |
| 2 | Meniul din stânga nu mai apare deasupra conținutului; conținutul începe imediat sub bara de sus | |
| 3 | ☰ și „Mai mult” deschid sertarul din stânga; fundalul se întunecă; conținutul din spate nu derulează | |
| 4 | Sertarul se închide: din ×, atingând fundalul, la alegerea unui link, cu butonul „înapoi” al telefonului | |
| 5 | În sertar: titlul, 4 comenzi rapide, cei 14 pași cu descriere vizibilă, starea (✓, număr, „▸”) și textul pașilor se citește întreg | |
| 6 | Lupa deschide câmpul de căutare sub bara de sus; pe pagina Căutare e deschis de la început | |
| 7 | Pictograma de cont arată Contul meu, Setări, Sistem (la admin și Utilizatori, Agenți) și Logout | |
| 8 | Bara „Urmează” are cel mult 2 rânduri de mesaj; butonul și × se ating ușor; „Ce fac la pasul N?” se deschide | |
| 9 | Elementul activ din bara de jos e evidențiat pe paginile Produse, Scanare, Descoperire | |
| 10 | Pe un telefon cu decupaj sau bară de gesturi, barele nu sunt tăiate (zonele sigure) | |
| 11 | Nimic nu se suprapune cu bara de jos: butoanele de la capătul paginilor și subsolul sunt accesibile | |

## 2. Telefon, peisaj (576–767 px) și tabletă, portret (768–991 px)

| # | Verificare | Rezultat |
|---|---|---|
| 12 | Aceleași bare și același sertar; sertarul nu depășește 320 px | |
| 13 | Rotirea ecranului cu sertarul deschis nu lasă ecranul blocat | |

## 3. Tabletă, peisaj (992 px și peste) și calculator

| # | Verificare | Rezultat |
|---|---|---|
| 14 | Se vede meniul lateral ca înainte, fără barele de telefon și fără sertar | |
| 15 | La 992–1100 px meniul lateral rămâne lateral (înainte se așeza deasupra conținutului) | |
| 16 | Pe calculator nimic nu arată diferit față de înainte | |

## 4. Componente (M2)

| # | Verificare | Rezultat |
|---|---|---|
| 17 | Un tabel mai lat decât ecranul (de exemplu Produse sau Scanare) derulează orizontal cu degetul; coloanele nu mai sunt tăiate | |
| 18 | Câmpurile de text și listele au cel puțin 44 px înălțime, iar la atingere iOS nu mărește pagina | |
| 19 | Butoanele, paginarea și elementele din meniurile derulante se ating ușor | |
| 20 | Pe telefon în portret, o fereastră modală (de exemplu la Produse) ocupă tot ecranul, iar butoanele rămân jos | |
| 21 | Pe tabletă în peisaj (≥ 992 px, cu ecran tactil) butoanele și câmpurile au aceleași dimensiuni mari; cu mouse, pe calculator, nimic nu s-a schimbat | |

## 5. Ecrane de nivel 1 (M3)

| # | Verificare | Rezultat |
|---|---|---|
| 22 | Dashboard: „Următorul pas” apare primul, indicatorii sunt în 2 coloane, nu apare derulare orizontală | |
| 23 | Revizuire candidați: lista e în carduri; bara Aprobă / Amână / Respinge stă lipită deasupra barei de jos cât derulezi și nu acoperă ultimul card | |
| 24 | Revizuire: „Bifează toți” din antet bifează toate cardurile; Aprobă bifații funcționează | |
| 25 | Scanare: fiecare competitor e un card, „Configurează” pe toată lățimea | |
| 26 | Un job pornit: bara roșie OPREȘTE rămâne sub bara de sus pe oricare filă; cele 5 file se derulează lateral | |
| 27 | Jurnalul live al jobului se citește fără să ocupe tot ecranul | |
| 28 | Notificări: textul lung nu iese din card, „Marchează” se atinge ușor | |
| 29 | Detaliu produs: titlul lung nu iese din ecran; „Produse asociate” și istoricul AI sunt carduri; Editează/Salvează merg | |
| 30 | Pe calculator, Revizuire candidați: bara de decizie e deasupra listei (pe rând separat), restul neschimbat | |

## 6. Ecrane de nivel 2 (M4)

| # | Verificare | Rezultat |
|---|---|---|
| 31 | Produse: fiecare produs e un card (ID, competitor, SKU, titlu, preț, asociere, scor, acțiuni); butoanele-pictogramă trec pe al doilea rând dacă nu încap | |
| 32 | Produse: „Sortare și filtre” deschide sortarea, direcția, produse/pagină și status AI; cele două filtre principale rămân la vedere | |
| 33 | Produse: „Editează”, „Istoric preț”, „Istoric AI” deschid panoul lipit de cardul produsului și îl închid la a doua atingere | |
| 34 | Produse: bifezi un produs din mijlocul listei și bara „Procesare AI în masă…” apare deasupra barei de jos, fără să acopere toată pagina | |
| 35 | Produse: derulând până jos se încarcă mai multe produse și au același aspect de card | |
| 36 | Revizuire potriviri: carduri, 3 casete de statistică pe un rând, bara Confirmă/Respinge plutește când bifezi | |
| 37 | Căutare: rezultatele sunt carduri; câmpul „ID produs” + butonul de asociere merg cu degetul | |
| 38 | Competitori: carduri; la detaliu, selectorul CSS se scrie fără majusculă automată | |
| 39 | Descoperire: contoarele (propus, aprobat…) se ating ușor; „Apariții” și „Rulări” sunt carduri | |
| 40 | Surse: auditul unei surse (4 secțiuni + formular) e citibil, câmpurile numerice deschid tastatura numerică | |
| 41 | Asocieri excluse: carduri, „Anulează” pe toată lățimea | |
| 42 | Pe tabletă în portret (768–991 px) și pe calculator tabelele au toate coloanele ca înainte | |

## 7. Ecrane de nivel 3 (M5)

| # | Verificare | Rezultat |
|---|---|---|
| 43 | Curățare, Mărci, Reguli de potrivire, Laborator de scenarii: fiecare rând e un card; butoanele rândului sunt pe lățimea cardului | |
| 44 | Laborator: „Bifează toate de pe pagină” bifează toate cardurile | |
| 45 | Setări (Agenți, Utilizatori, Jurnal MCP): carduri, fără derulare orizontală a paginii; meniul Setări se atinge ușor | |
| 46 | Profiluri de site (sursă, bibliotecă) și Mapare import: carduri; previzualizarea mapării derulează lateral | |
| 47 | Configurare scanare: URL-urile, selectorii și istoricul joburilor sunt carduri; URL-urile lungi nu ies din ecran | |
| 48 | Antetele cu titlu + butoane trec pe două rânduri, fără butoane tăiate | |

## 8. PWA (M6; doar pe HTTPS, după publicare aprobată)

| # | Verificare | Rezultat |
|---|---|---|
| 49 | Chrome/Android: „Instalează aplicația” apare; pictograma de pe ecranul de start arată corect, inclusiv decupată rotund (maskable) | |
| 50 | Safari/iOS: „Adaugă pe ecranul de pornire”; pictograma și numele „Scan Prod” sunt corecte | |
| 51 | Pornită din pictogramă: se deschide fără bara browserului, culoarea barei de stare e închisă | |
| 52 | Cu rețeaua oprită, deschiderea unei pagini arată pagina „Fără conexiune”, nu date vechi; „Reîncearcă” revine când e rețea | |
| 53 | Cu un job de scanare în curs: treci în altă aplicație 1 minut și revii; jurnalul live continuă | |
| 54 | După o actualizare a aplicației, noua versiune apare după închiderea și redeschiderea ei | |

## 9. Conformitate și accesibilitate (M8)

| # | Verificare | Rezultat |
|---|---|---|
| 55 | Cu tastatură (tabletă cu tastatură sau desktop): Tab de la începutul paginii: prima oprire e „Sari la conținut”, Enter duce la conținut | |
| 56 | Pe fiecare ecran, Tab parcurge controalele în ordine logică, cu inel de focus vizibil, fără capcane; Escape închide modalele și focusul revine pe butonul care le-a deschis | |
| 57 | Zoom 200 % (și textul mărit din setările telefonului): nimic nu se suprapune, nu apare derulare orizontală a paginii | |
| 58 | Cititor de ecran (TalkBack sau VoiceOver) pe Produse, Revizuire și un formular: câmpurile se citesc cu numele lor, bifele de rând cu produsul | |
| 59 | Lumină puternică în exterior: textul albastru mic (etichete, legături) se citește | |
| 60 | „Reducere animații” activată în sistem: sertarul și barele nu se mai animează | |
| 61 | Setări: meniul secțiunilor e o bandă pe un rând; se derulează cu degetul, secțiunea curentă apare centrată și rămâne lipită sub bara de sus la derulare | |
| 62 | Setări → Domeniu și celelalte pagini de setări: niciun card tăiat la dreapta, adresele lungi trec pe rândul următor | |

## 10. Observații

- Bootstrap, Font Awesome și Chart.js se încarcă de pe server (nu de pe CDN); verifică că pictogramele apar și cu datele mobile.
- Tabelele de diagnostic (Atelier AI, previzualizare mapare, diagnostic scanare, rezultate AI în masă) derulează orizontal.
- Fiecare pagină se cercetează pentru derulare orizontală a întregii pagini; notează cele la care apare.
