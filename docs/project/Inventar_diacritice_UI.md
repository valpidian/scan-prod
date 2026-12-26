# Inventar diacritice lipsă în textul interfeței (Scan Prod)

**Data:** 2026-12-23 · **Stare:** doar inventar. Nu s-a modificat niciun text din aplicație. Se așteaptă decizia proprietarului.

## 1. Rezumat

- **584 locuri** cu cel puțin un cuvânt fără diacritice, în **74 fișiere**; **219 cuvinte distincte** de corectat.
- Pe tip: șabloane HTML (text vizibil) 310, atribute HTML (`placeholder`, `title`, `aria-label`) 39, șiruri din JavaScript 122, mesaje din Python (rute/servicii) 113.
- Alte **139 locuri** conțin cuvinte care pot fi corecte și fără diacritice (forma articulată: „Pagina”, „Lista”, „Baza”, „Data”…) și trebuie judecate în context; sunt în §5.
- Cele mai frecvente: „preț/prețul/prețuri”, „în”, „și”, „selectează”, „șterge/ștergi”, „încarcă”, „candidați”, „există”, „salvează”, „căutare”.

## 2. Metodă și limite

- Extras text vizibil din `app/templates/**/*.html` (fără comentarii, `<style>`, expresii Jinja), atribute `placeholder/title/aria-label/alt/data-confirm/data-async-msg/label`, șiruri cu spațiu din `<script>` și din `app/static/js`, șiruri cu spațiu din `app/**/*.py` (fără docstring-uri și apeluri de logare).
- Corecturile propuse vin dintr-un dicționar făcut manual (~250 de cuvinte) pornind de la cuvintele care apar deja cu diacritice în aplicație. Un cuvânt care nu e în dicționar **nu e raportat**; lista poate fi incompletă. NOT_RUN: verificare cu dicționar ortografic complet sau cu un vorbitor nativ, pagini randate cu date reale.
- Lipsesc și textele venite din date (nume de produse, categorii, mesaje ale unor site-uri externe) — nu sunt ale interfeței.

## 3. Atenție înainte de orice corectare

Unele șiruri sunt **contract de date**, nu doar text afișat. Corectarea lor schimbă comportamentul și cere test de compatibilitate (regula din `AGENTS.md`):

- antetele CSV de import/export (`Alerta pret`, `Pret`…) — fișierele existente ale utilizatorilor folosesc forma actuală;
- cheile și descrierile uneltelor MCP (`pret`, `title`, `sku`) — agentul extern le citește;
- denumirile regulilor de potrivire și etichetele salvate în baza de date;
- mesajele din jurnal (`| fara pret`, `| ALERTA PRET`) — pot fi căutate/filtrate de cineva;
- promptul trimis modelului AI.

În tabelele de mai jos, coloana **Atenție** este „⚠” pentru fișierele din aceste categorii (`csv_import_service`, `mcp/`, `models/`, `scoring_engine`, `ai_service`, `scrape_store_service`, `ai_association_service`, `routes/scraping.py`). Restul (șabloane și `flash`/mesaje către utilizator) pot fi corectate fără risc pentru date.

## 4. Cuvinte de corectat (după frecvență)

| Fără diacritice | Corect | Locuri |
|---|---|---:|
| pret | preț | 80 |
| in | în | 58 |
| si | și | 37 |
| selecteaza | selectează | 19 |
| sterge | șterge | 18 |
| incarca | încarcă | 16 |
| candidati | candidați | 16 |
| exista | există | 15 |
| salveaza | salvează | 15 |
| cautare | căutare | 13 |
| stergi | ștergi | 10 |
| aplica | aplică | 10 |
| pretul | prețul | 10 |
| retea | rețea | 9 |
| cauta | caută | 9 |
| analizeaza | analizează | 9 |
| fara | fără | 9 |
| adauga | adaugă | 8 |
| inapoi | înapoi | 8 |
| anuleaza | anulează | 8 |
| reincarca | reîncarcă | 8 |
| verifica | verifică | 8 |
| calculeaza | calculează | 8 |
| sa | să | 7 |
| configureaza | configurează | 7 |
| inca | încă | 7 |
| confirma | confirmă | 6 |
| contine | conține | 6 |
| sterse | șterse | 6 |
| selectia | selecția | 6 |
| inainte | înainte | 6 |
| actiuni | acțiuni | 6 |
| preturi | prețuri | 6 |
| ruleaza | rulează | 6 |
| notificari | notificări | 6 |
| negasit | negăsit | 6 |
| fisierul | fișierul | 6 |
| camp | câmp | 5 |
| fisier | fișier | 5 |
| sters | șters | 5 |
| curatare | curățare | 5 |
| optional | opțional | 5 |
| toti | toți | 5 |
| gasit | găsit | 5 |
| returneaza | returnează | 5 |
| testeaza | testează | 5 |
| asteptare | așteptare | 5 |
| executie | execuție | 5 |
| actualizeaza | actualizează | 5 |
| dupa | după | 4 |
| campuri | câmpuri | 4 |
| sectiunea | secțiunea | 4 |
| randuri | rânduri | 4 |
| stergere | ștergere | 4 |
| deselecteaza | deselectează | 4 |
| esuat | eșuat | 4 |
| intai | întâi | 4 |
| sigura | sigură | 4 |
| salvata | salvată | 4 |
| incearca | încearcă | 3 |
| actiunea | acțiunea | 3 |
| campul | câmpul | 3 |
| schimba | schimbă | 3 |
| modifica | modifică | 3 |
| proceseaza | procesează | 3 |
| lasa | lasă | 3 |
| cautarea | căutarea | 3 |
| goala | goală | 3 |
| partial | parțial | 3 |
| cand | când | 3 |
| setari | setări | 3 |
| aplicatiei | aplicației | 3 |
| gasita | găsită | 3 |
| afisate | afișate | 3 |
| reseteaza | resetează | 3 |
| editeaza | editează | 3 |
| instaleaza | instalează | 3 |
| acelasi | același | 3 |
| esti | ești | 3 |
| poti | poți | 2 |
| descarca | descarcă | 2 |
| curati | curăți | 2 |
| curatate | curățate | 2 |
| afiseaza | afișează | 2 |
| ireversibila | ireversibilă | 2 |
| anulata | anulată | 2 |
| fisiere | fișiere | 2 |
| putin | puțin | 2 |
| gasiti | găsiți | 2 |
| tinta | țintă | 2 |
| selectati | selectați | 2 |
| catre | către | 2 |
| automata | automată | 2 |
| scurta | scurtă | 2 |
| stocata | stocată | 2 |
| apasa | apasă | 2 |
| minima | minimă | 2 |
| candidatilor | candidaților | 2 |
| candidatii | candidații | 2 |
| continut | conținut | 2 |
| identica | identică | 2 |
| genereaza | generează | 2 |
| inregistrari | înregistrări | 2 |
| spatiu | spațiu | 2 |
| rapida | rapidă | 2 |
| noua | nouă | 2 |
| selectie | selecție | 2 |
| descopera | descoperă | 2 |
| critica | critică | 2 |
| comuta | comută | 2 |
| intre | între | 2 |
| opreste | oprește | 2 |
| inregistrat | înregistrat | 2 |
| inchide | închide | 2 |
| interna | internă | 2 |
| afara | afară | 2 |
| compara | compară | 2 |
| confirmata | confirmată | 2 |
| sarcina | sarcină | 2 |
| specificatii | specificații | 2 |
| diferiti | diferiți | 2 |
| producator | producător | 1 |
| continua | continuă | 1 |
| implicita | implicită | 1 |
| optionala | opțională | 1 |
| sugerata | sugerată | 1 |
| necesara | necesară | 1 |
| curatat | curățat | 1 |
| sterg | șterg | 1 |
| stergerea | ștergerea | 1 |
| reanalizeaza | reanalizează | 1 |
| necesita | necesită | 1 |
| referinte | referințe | 1 |
| unealta | unealtă | 1 |
| increderea | încrederea | 1 |
| ignorata | ignorată | 1 |
| rationament | raționament | 1 |
| pastra | păstra | 1 |
| decriptata | decriptată | 1 |
| generala | generală | 1 |
| declanseaza | declanșează | 1 |
| cuvant | cuvânt | 1 |
| inclusi | incluși | 1 |
| exclusi | excluși | 1 |
| celalalt | celălalt | 1 |
| sectiune | secțiune | 1 |
| separata | separată | 1 |
| foloseste | folosește | 1 |
| inregistrati | înregistrați | 1 |
| documentatie | documentație | 1 |
| afisat | afișat | 1 |
| setarile | setările | 1 |
| seteaza | setează | 1 |
| preturile | prețurile | 1 |
| intr | într | 1 |
| multipla | multiplă | 1 |
| descrescator | descrescător | 1 |
| marcheaza | marchează | 1 |
| comparatii | comparații | 1 |
| gandit | gândit | 1 |
| informatia | informația | 1 |
| complexa | complexă | 1 |
| recenta | recentă | 1 |
| setati | setați | 1 |
| parseaza | parsează | 1 |
| atentie | atenție | 1 |
| copiaza | copiază | 1 |
| deruleaza | derulează | 1 |
| trimisa | trimisă | 1 |
| asteapta | așteaptă | 1 |
| conecteaza | conectează | 1 |
| reimporta | reimportă | 1 |
| inlocuieste | înlocuiește | 1 |
| numar | număr | 1 |
| incarcare | încărcare | 1 |
| fortat | forțat | 1 |
| masiva | masivă | 1 |
| blocheaza | blochează | 1 |
| optimizeaza | optimizează | 1 |
| rotatie | rotație | 1 |
| pastreaza | păstrează | 1 |
| graduala | graduală | 1 |
| tine | ține | 1 |
| exclusa | exclusă | 1 |
| asocieaza | asociază | 1 |
| directie | direcție | 1 |
| gresita | greșită | 1 |
| inregistrata | înregistrată | 1 |
| gasite | găsite | 1 |
| incarcate | încărcate | 1 |
| notifica | notifică | 1 |
| incarcat | încărcat | 1 |
| alti | alți | 1 |
| incompleta | incompletă | 1 |
| invalida | invalidă | 1 |
| raspunsul | răspunsul | 1 |
| instalata | instalată | 1 |
| principala | principală | 1 |
| creata | creată | 1 |
| alta | altă | 1 |
| corecteaza | corectează | 1 |
| asociaza | asociază | 1 |
| lipseste | lipsește | 1 |
| amanat | amânat | 1 |
| configuratie | configurație | 1 |
| pregateste | pregătește | 1 |
| initializeaza | inițializează | 1 |
| pastrat | păstrat | 1 |
| exceptie | excepție | 1 |
| reusit | reușit | 1 |
| completeaza | completează | 1 |
| insusi | înșiși | 1 |
| fata | față | 1 |
| identifica | identifică | 1 |
| conditionat | condiționat | 1 |
| diferenta | diferența | 1 |
| aceluiasi | aceluiași | 1 |
| diferentele | diferențele | 1 |
| imbunatatit | îmbunătățit | 1 |

## 5. De verificat în context (pot fi corecte fără diacritice)

Forma articulată („pagina”, „lista”) se scrie fără diacritice; forma nearticulată („o pagină”, „listă”) cere diacritice. Se judecă de la caz la caz; rândurile de mai jos conțin astfel de cuvinte și **nu** au altă greșeală sigură.

Cuvinte: pagina (22), sursa (20), adresa (17), lipsa (11), parola (10), curata (8), platforma (8), biblioteca (7), baza (6), schema (6), lista (6), pauza (4), etapa (3), regula (3), prima (2), faza (2), varianta (2), forma (2), coloana (1), coada (1), aceasta (1), durata (1), analiza (1), limita (1), alternativa (1).

<details><summary>Lista completă (139 locuri)</summary>

| Fișier:linie | Text curent | Cuvinte de verificat |
|---|---|---|
| `app/features/products/routes.py:492` | product_id lipsa | lipsă |
| `app/features/products/routes.py:511` | matched_ids lipsa | lipsă |
| `app/features/products/routes.py:537` | excluded_id lipsa | lipsă |
| `app/routes/catalog.py:69` | Varianta a fost legată de brand. | variantă |
| `app/routes/catalog.py:156` | Pagina-țintă a fost adăugată. | pagină |
| `app/routes/catalog.py:163` | Pagina-țintă a fost actualizată. | pagină |
| `app/routes/catalog.py:169` | Pagina-țintă a fost ștearsă. | pagină |
| `app/routes/cleanup.py:99` | Prefix lipsa | lipsă |
| `app/routes/cleanup.py:130` | Prefix lipsa | lipsă |
| `app/routes/cleanup.py:148` | Prefix lipsa | lipsă |
| `app/routes/cleanup.py:170` | Prefix lipsa | lipsă |
| `app/routes/search.py:37` | ID-uri lipsa | lipsă |
| `app/routes/settings.py:42` | Adresa publică (domeniul), HTTPS, proxy și verificarea publicării pe internet. | adresă |
| `app/routes/settings.py:50` | Serverul, baza de date, versiunea schemei, numărători. | bază |
| `app/routes/settings.py:107` | Parola a fost schimbată. | parolă |
| `app/routes/settings.py:150` | Parola pentru „ | parolă |
| `app/routes/settings.py:300` | Biblioteca de profiluri de site | bibliotecă |
| `app/routes/settings.py:365` | Adresa publică a fost salvată. | adresă |
| `app/routes/settings.py:409` | Baza de date | bază |
| `app/services/category_path_service.py:25` | prima pagina | pagină, primă |
| `app/services/csv_import_service.py:104` | : SKU sau titlul depaseste limita | limită |
| `app/services/deploy_check_service.py:66` | Adresa publică nu e setată | adresă |
| `app/services/deploy_check_service.py:67` | Se folosește adresa cu care e deschisă pagina: | adresă, pagină |
| `app/services/deploy_check_service.py:70` | Adresa publică | adresă |
| `app/services/deploy_check_service.py:72` | Adresa publică (rețea locală) | adresă |
| `app/services/deploy_check_service.py:75` | Adresa publică fără HTTPS | adresă |
| `app/services/deploy_check_service.py:76` | Pune un certificat (certbot) și schimbă adresa în https://. | adresă |
| `app/services/deploy_check_service.py:79` | Pagina e deschisă pe altă adresă | pagină |
| `app/services/deploy_check_service.py:80` | · adresa publică: | adresă |
| `app/services/deploy_check_service.py:86` | ) e al proxy-ului, iar lista de IP-uri MCP nu funcționează corect. | listă |
| `app/services/deploy_check_service.py:114` | ALLOW_RUNTIME_SCHEMA_CHANGES=true ocolește migrările. | schemă |
| `app/services/deploy_check_service.py:115` | Pe server: ALLOW_RUNTIME_SCHEMA_CHANGES=false și `flask db upgrade` la fiecare versiune. | schemă |
| `app/services/deploy_check_service.py:118` | Schema bazei de date | schemă |
| `app/services/deploy_check_service.py:120` | Schema bazei de date nu e la zi | schemă |
| `app/services/discovery_service.py:69` | [itemtype*='schema.org/Product'] a[href] | schemă |
| `app/services/guide_service.py:43` | Este alternativa la scanare pentru sursele care îți dau fișiere. | alternativă |
| `app/services/guide_service.py:57` | Din lista de produse bifezi produsele și apeși „Procesare AI în masă”, sau lucrezi unul câte unul. | listă |
| `app/services/guide_service.py:61` | Eviți să strici regulile bune pe baza unui singur caz. | bază |
| `app/services/guide_service.py:222` | Dicționarul de branduri e gol. Construiește-l din sursa proprie. | sursă |
| `app/services/guide_service.py:246` | exportul. Pasul 15 este încă în lucru (etapa E6). | etapă |
| `app/services/mcp/internal.py:72` | Calea trebuie să fie o rută internă, de forma /scraping/CMP001. | formă |
| `app/services/mcp/tools.py:493` | Scanează de probă o pagină cu selectorii salvați sau cu cei trimiși; nu salvează nimic. Arată și sur… | sursă |
| `app/services/mcp/tools.py:577` | Recunoaște platforma site-ului (WooCommerce, PrestaShop, Magento, Shopify, OpenCart, Gomag, Merchant… | platformă |
| `app/services/mcp/tools.py:591` | Biblioteca de profiluri: platformele cunoscute (selectori, filtru URL, sitemap-uri tipice), profilur… | bibliotecă, platformă |
| `app/services/mcp/tools.py:604` | platforma:&lt;cheie&gt; sau salvat:&lt;id&gt; | platformă |
| `app/services/mcp/tools.py:635` | Aplică pe sursă selectorii unui profil (platforma:&lt;cheie&gt; sau salvat:&lt;id&gt;), opțional și … | platformă |
| `app/services/mcp/tools.py:637` | ex. platforma:woocommerce, salvat:3 | platformă |
| `app/services/settings_service.py:40` | Adresa publică (domeniul) | adresă |
| `app/services/settings_service.py:41` | De ex. https://scan.domeniu.ro. Apare în instrucțiunile de conectare MCP și în legăturile trimise în… | adresă, pagină |
| `app/services/settings_service.py:190` | Adresa publică: de forma https://scan.domeniu.ro (fără parametri). | adresă, formă |
| `app/services/site_profile_service.py:501` | Sursa nu are URL-uri de produs. Populează întâi URL-urile (sitemap sau categorie). | sursă |
| `app/services/site_profile_service.py:605` | Sursa nu are selectori configurați: nu e nimic de salvat. | sursă |
| `app/services/source_audit_service.py:119` | Pauza dintre cereri trebuie să fie un număr. | pauză |
| `app/services/source_audit_service.py:136` | Sursa proprie e referința, nu se auditează pentru descoperire. | sursă |
| `app/services/source_audit_service.py:182` | Pagina-țintă există deja pentru această categorie. | pagină |
| `app/services/user_admin_service.py:26` | Parola trebuie să aibă cel puțin | parolă |
| `app/services/user_admin_service.py:32` | Parola actuală nu este corectă. | parolă |
| `app/services/user_admin_service.py:34` | Parola nouă și confirmarea nu coincid. | parolă |
| `app/services/web_scraping_service.py:110` | Pagina nu mai există | pagină |
| `app/services/web_scraping_service.py:254` | category_url lipsa | lipsă |
| `app/services/web_scraping_service.py:383` | URL lipsa | lipsă |
| `app/services/web_scraping_service.py:449` | category_url lipsa | lipsă |
| `app/templates/ai/config.html:79` | Biblioteca de prompturi | bibliotecă |
| `app/templates/ai/queue.html:7` | Coada AI | coadă |
| `app/templates/ai/workbench.html:11` | Vezi pagina produsului | pagină |
| `app/templates/ai/workbench.html:35` | Produs sursa | sursă |
| `app/templates/ai/workbench.html:212` | Biblioteca: | bibliotecă |
| `app/templates/ai/workbench.html:214` | Biblioteca de prompturi | bibliotecă |
| `app/templates/catalog/brands.html:63` | Re-scanează sursa proprie (pasul 2): categoria se preia acum automat din breadcrumb. | sursă |
| `app/templates/catalog/brands.html:310` | Varianta | variantă |
| `app/templates/catalog/discovery.html:13` | Robots.txt, pauza și volumul maxim vin din auditul sursei. Gruparea aparițiilor în candidați | pauză |
| `app/templates/catalog/discovery.html:14` | (același produs pe mai multe site-uri, uzanță ≥ 2) este etapa următoare, E4 . | etapă |
| `app/templates/catalog/discovery.html:48` | Cererile pleacă spre site-urile externe; durata depinde de pauza din audit. | durată, pauză |
| `app/templates/catalog/sources.html:131` | Nu există încă categorii proprii. Scanează sursa proprie și apasă „Recalculează” la pasul 10. | sursă |
| `app/templates/cleanup/index.html:17` | Curata tot ( ) | curată/curăță |
| `app/templates/cleanup/index.html:249` | Curata | curată/curăță |
| `app/templates/cleanup/index.html:364` | &lt;i class="fas fa-spinner fa-spin me-1"&gt;&lt;/i&gt; Se curata... | curată/curăță |
| `app/templates/cleanup/index.html:543` | pagina ${skuPage}/${totalPages} | pagină |
| `app/templates/cleanup/index.html:557` | Curata prefix din SKU | curată/curăță |
| `app/templates/cleanup/index.html:610` | Se curata SKU-ul produsului #${id}... | curată/curăță |
| `app/templates/cleanup/index.html:645` | Se curata ${ids.length} SKU-uri... | curată/curăță |
| `app/templates/competitors/detail.html:60` | Tip sursa | sursă |
| `app/templates/competitors/detail.html:110` | URL pagina produs | pagină |
| `app/templates/competitors/index.html:34` | Tip sursa | sursă |
| `app/templates/competitors/index.html:52` | Lista competitori | listă |
| `app/templates/competitors/index.html:63` | Tip sursa | sursă |
| `app/templates/import_export/export.html:28` | Exportul se face pe baza codului intern generat automat din URL. | bază |
| `app/templates/import_export/mapping.html:32` | Coloana CSV | coloană |
| `app/templates/layout/sidebar.html:35` | {{ step.title }} — {{ step.subtitle }}{% if step.planned %} · în lucru, etapa {{ step.stage }}{% end… | etapă |
| `app/templates/match_scores/review.html:85` | pagina / | pagină |
| `app/templates/match_scores/review.html:100` | Produs sursa | sursă |
| `app/templates/match_scores/review.html:191` | Mergi la lista produse pentru a calcula potriviri | listă |
| `app/templates/match_scores/review.html:315` | Confirmi toate cele ${ids.length} potriviri din aceasta pagina? | această, pagină |
| `app/templates/match_scores/rules.html:30` | Tip regula | regulă |
| `app/templates/match_scores/rules.html:87` | Activează regula {{ rule.name }} | regulă |
| `app/templates/match_scores/scenario_lab.html:24` | Produse sursa testate | sursă |
| `app/templates/match_scores/scenario_lab.html:45` | ID produse sursa | sursă |
| `app/templates/match_scores/scenario_lab.html:126` | /pagina | pagină |
| `app/templates/match_scores/scenario_lab.html:209` | Produs sursa | sursă |
| `app/templates/match_scores/scenario_lab.html:251` | Nicio regula activa | regulă |
| `app/templates/products/partials/_bulk_bar.html:24` | Pagina curenta | pagină |
| `app/templates/products/partials/_filter_bar.html:42` | Produse / pagina | pagină |
| `app/templates/products/partials/_modals.html:14` | Motorul de scoring va analiza | analiză |
| `app/templates/products/partials/_products_table.html:5` | Lista produse | listă |
| `app/templates/products/partials/_products_table.html:7` | pagina / | pagină |
| `app/templates/products/partials/_scripts.html:31` | &lt;span class="association-pill"&gt;${escHtml(p.pret_preluat_sursa)}&lt;/span&gt;${sursa ? | sursă |
| `app/templates/scraping/config.html:6` | Înapoi la lista de scanări | listă |
| `app/templates/scraping/config.html:16` | Recunoaște platforma site-ului, evaluează și optimizează selectorii pe pagini reale | platformă |
| `app/templates/scraping/config.html:208` | Curata media | curată/curăță |
| `app/templates/scraping/config.html:244` | &lt;span class="spinner-border spinner-border-sm me-1"&gt;&lt;/span&gt;Se curata... | curată/curăță |
| `app/templates/scraping/config.html:813` | Faza 1/2: Extragere linkuri | fază |
| `app/templates/scraping/config.html:814` | Faza 2/2: Validare metadata | fază |
| `app/templates/scraping/config.html:891` | NU pare pagina produs | pagină |
| `app/templates/scraping/config.html:891` | PAGINA PRODUS | pagină |
| `app/templates/scraping/config.html:1434` | (sursa: ${data[sourceKey]}) | sursă |
| `app/templates/settings/account.html:20` | Schimbă parola | parolă |
| `app/templates/settings/account.html:24` | Parola actuală | parolă |
| `app/templates/settings/account.html:26` | Parola nouă | parolă |
| `app/templates/settings/account.html:29` | Confirmă parola nouă | parolă |
| `app/templates/settings/account.html:31` | Schimbă parola | parolă |
| `app/templates/settings/agents.html:50` | Adresa serverului (Streamable HTTP, doar POST): | adresă |
| `app/templates/settings/agents.html:145` | Pune adresa și tokenul în clientul MCP. | adresă |
| `app/templates/settings/integrations.html:7` | Configurările care existau deja în aplicație, adunate aici. Fiecare se deschide în pagina ei. | pagină |
| `app/templates/settings/system.html:22` | În baza de date | bază |
| `app/templates/settings/system.html:26` | Schema e la zi. | schemă |
| `app/templates/settings/system.html:28` | Baza nu e la ultima versiune. Administratorul serverului rulează flask db upgrade (cu copie de sigur… | bază |
| `app/templates/settings/web.html:9` | Adresa publică (domeniul) | adresă |
| `app/templates/settings/web.html:20` | Adresa folosită acum | adresă |
| `app/templates/settings/web.html:21` | Adresa serverului MCP /mcp | adresă |
| `app/templates/settings/web.html:23` | Pagina e deschisă pe ( ) | pagină |
| `app/templates/site_profiles/library.html:8` | Biblioteca de profiluri de site | bibliotecă |
| `app/templates/site_profiles/library.html:15` | Sursele și platforma lor | platformă |
| `app/templates/site_profiles/library.html:36` | Nume Platformă Selectori Calitate la salvare Din sursa | sursă |
| `app/templates/site_profiles/source.html:13` | Biblioteca de profiluri | bibliotecă |
| `app/templates/site_profiles/source.html:22` | 1 · Platforma site-ului | platformă |
| `app/templates/site_profiles/source.html:45` | Încă nerecunoscută. Se citesc prima pagină și o pagină de produs, plus robots.txt și sitemap-urile t… | primă |
| `app/templates/site_profiles/source.html:59` | Se descarcă un eșantion de pagini de produs ale sursei, o singură dată, cu pauza din configurarea ei… | pauză |
| `app/templates/site_profiles/source.html:71` | Sursa nu are URL-uri: completează câmpul de mai sus | sursă |
| `app/templates/site_profiles/source.html:139` | Pune și filtrul de URL al profilului, dacă sursa nu are unul | sursă |

</details>

## 6. Inventar pe fișiere

Coloane: linie, tip (TEXT = text vizibil, ATTR = atribut, JS, PY), text curent, text propus, atenție. Textul propus corectează doar cuvintele din §4.

### `app/templates/scraping/config.html` — 84

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 2 | TEXT | Scraping \| Scan Pret | Scraping \| Scan Preț |  |
| 31 | TEXT | Job scraping in executie | Job scraping în execuție |  |
| 39 | TEXT | OPRESTE | Oprește |  |
| 42 | ATTR | Reseteaza job blocat (fara thread activ) | Resetează job blocat (fără thread activ) |  |
| 43 | TEXT | Reset fortat | Reset forțat |  |
| 94 | TEXT | Filtru URL (regex, optional) | Filtru URL (regex, opțional) |  |
| 102 | JS | &lt;i class="fas fa-search me-1"&gt;&lt;/i&gt;Analizeaza | &lt;i class="fas fa-search me-1"&gt;&lt;/i&gt;Analizează |  |
| 102 | TEXT | Analizeaza | Analizează |  |
| 105 | ATTR | Reimporta (sterge existente) | Reimportă (șterge existente) |  |
| 117 | TEXT | URL-uri in baza de date &mdash; | URL-uri în baza de date &mdash; |  |
| 134 | TEXT | Parcurgere in 2 faze: extragere masiva linkuri -&gt; deduplicare -&gt; validare metadata produs pe fiecare link. | Parcurgere în 2 faze: extragere masivă linkuri -&gt; deduplicare -&gt; validare metadata produs pe fiecare link. |  |
| 155 | TEXT | Cauta | Caută |  |
| 158 | ATTR | Inlocuieste URL-urile curente | Înlocuiește URL-urile curente |  |
| 188 | TEXT | Nu exista URL-uri. Mergi la tab-ul Sitemap si analizeaza mai intai. | Nu există URL-uri. Mergi la tab-ul Sitemap și analizează mai întâi. |  |
| 198 | ATTR | Numar URL-uri per incarcare | Număr URL-uri per încărcare |  |
| 207 | ATTR | Sterge URL-urile de imagini/PDF/media ramase din import | Șterge URL-urile de imagini/PDF/media ramase din import |  |
| 213 | ATTR | Selecteaza sau deselecteaza toate URL-urile afisate | Selectează sau deselectează toate URL-urile afișate |  |
| 214 | JS | &lt;i class="fas fa-check-square me-1"&gt;&lt;/i&gt;Selecteaza toate | &lt;i class="fas fa-check-square me-1"&gt;&lt;/i&gt;Selectează toate |  |
| 214 | TEXT | Selecteaza toate | Selectează toate |  |
| 220 | ATTR | Sterge URL-urile selectate | Șterge URL-urile selectate |  |
| 221 | TEXT | Sterge selectia | Șterge selecția |  |
| 233 | ATTR | Selecteaza | Selectează |  |
| 234 | ATTR | Selecteaza toate URL-urile de pe pagina | Selectează toate URL-urile de pe pagina |  |
| 244 | JS | &lt;span class="spinner-border spinner-border-sm me-1"&gt;&lt;/span&gt;Se analizeaza... | &lt;span class="spinner-border spinner-border-sm me-1"&gt;&lt;/span&gt;Se analizează... |  |
| 244 | JS | &lt;span class="spinner-border spinner-border-sm me-1"&gt;&lt;/span&gt;Se cauta... | &lt;span class="spinner-border spinner-border-sm me-1"&gt;&lt;/span&gt;Se caută... |  |
| 244 | JS | &lt;span class="spinner-border spinner-border-sm me-1"&gt;&lt;/span&gt;Se sterge... | &lt;span class="spinner-border spinner-border-sm me-1"&gt;&lt;/span&gt;Se șterge... |  |
| 258 | JS | &lt;i class="fas fa-magic me-1"&gt;&lt;/i&gt;Descopera automat | &lt;i class="fas fa-magic me-1"&gt;&lt;/i&gt;Descoperă automat |  |
| 258 | TEXT | Descopera automat | Descoperă automat |  |
| 283 | TEXT | Camp Selector CSS | Câmp Selector CSS |  |
| 318 | TEXT | Salveaza selectori | Salvează selectori |  |
| 354 | ATTR | Pauza intre requesturi | Pauza între requesturi |  |
| 407 | TEXT | Blocheaza imagini / CSS / JS | Blochează imagini / CSS / JS |  |
| 410 | TEXT | si optimizeaza traficul de retea. | și optimizează traficul de rețea. |  |
| 420 | TEXT | (gol = rotatie automata) | (gol = rotație automată) |  |
| 430 | TEXT | Salveaza parametri | Salvează parametri |  |
| 432 | TEXT | Salvarea pastreaza si selectorii CSS curenti. | Salvarea păstrează și selectorii CSS curenti. |  |
| 449 | TEXT | Analizeaza mai intai un sitemap in Tab 1. | Analizează mai întâi un sitemap în Tab 1. |  |
| 454 | TEXT | Configureaza selectorul Titlu in Tab 3. | Configurează selectorul Titlu în Tab 3. |  |
| 481 | ATTR | Reseteaza TOATE URL-urile la pending | Resetează TOATE URL-urile la pending |  |
| 522 | TEXT | In executie... | În execuție... |  |
| 534 | TEXT | Opreste job | Oprește job |  |
| 538 | TEXT | Oprirea este graduala &mdash; URL-ul curent se finalizeaza inainte de stop. | Oprirea este graduală &mdash; URL-ul curent se finalizeaza înainte de stop. |  |
| 551 | TEXT | Se verifica... | Se verifică... |  |
| 564 | TEXT | Reincarca | Reîncarcă |  |
| 571 | JS | &lt;div class="alert alert-warning py-2 small mb-0"&gt;&lt;strong&gt;Atentie:&lt;/strong&gt;&lt;br&gt;${errs.map(e =&gt; | &lt;div class="alert alert-warning py-2 small mb-0"&gt;&lt;strong&gt;Atenție:&lt;/strong&gt;&lt;br&gt;${errs.map(e =&gt; |  |
| 575 | TEXT | Reincarca pagina | Reîncarcă pagina |  |
| 581 | JS | &lt;div class="alert alert-danger py-2 small mb-0"&gt;Eroare retea: ${e}&lt;/div&gt; | &lt;div class="alert alert-danger py-2 small mb-0"&gt;Eroare rețea: ${e}&lt;/div&gt; |  |
| 596 | ATTR | Sterge log | Șterge log |  |
| 611 | ATTR | Reincarca | Reîncarcă |  |
| 615 | ATTR | Sterge tot istoricul | Șterge tot istoricul |  |
| 616 | TEXT | Sterge tot | Șterge tot |  |
| 621 | JS | &lt;div class="text-center text-muted py-4 small"&gt;Niciun job gasit.&lt;/div&gt; | &lt;div class="text-center text-muted py-4 small"&gt;Niciun job găsit.&lt;/div&gt; |  |
| 622 | JS | Se incarca... | Se încarcă... |  |
| 645 | JS | &lt;span class="text-muted"&gt;Se incarca...&lt;/span&gt; | &lt;span class="text-muted"&gt;Se încarcă...&lt;/span&gt; |  |
| 645 | TEXT | Se incarca... | Se încarcă... |  |
| 711 | JS | &lt;div class="text-muted small"&gt;&lt;span class="spinner-border spinner-border-sm me-1"&gt;&lt;/span&gt;Se parseaza sitemap-ul.… | &lt;div class="text-muted small"&gt;&lt;span class="spinner-border spinner-border-sm me-1"&gt;&lt;/span&gt;Se parsează sitemap-ul.… |  |
| 790 | JS | fara URL-uri | fără URL-uri |  |
| 818 | JS | In lucru | În lucru |  |
| 959 | JS | Copiaza URL | Copiază URL |  |
| 979 | JS | Deruleaza pentru mai multe | Derulează pentru mai multe |  |
| 979 | JS | Toate URL-urile sunt afisate | Toate URL-urile sunt afișate |  |
| 1112 | JS | &lt;i class="fas fa-minus-square me-1"&gt;&lt;/i&gt;Deselecteaza toate | &lt;i class="fas fa-minus-square me-1"&gt;&lt;/i&gt;Deselectează toate |  |
| 1141 | JS | Stergi ${ids.length} URL-uri selectate? | Ștergi ${ids.length} URL-uri selectate? |  |
| 1154 | JS | Eroare la stergere. | Eroare la ștergere. |  |
| 1157 | JS | &lt;i class="fas fa-check me-1"&gt;&lt;/i&gt;${data.deleted \|\| 0} sterse | &lt;i class="fas fa-check me-1"&gt;&lt;/i&gt;${data.deleted \|\| 0} șterse |  |
| 1157 | JS | &lt;i class="fas fa-check me-1"&gt;&lt;/i&gt;${data.deleted} sterse | &lt;i class="fas fa-check me-1"&gt;&lt;/i&gt;${data.deleted} șterse |  |
| 1199 | JS | Eroare la curatare. | Eroare la curățare. |  |
| 1332 | JS | &lt;span class="text-muted" style="font-size:0.75rem;"&gt;Negasit&lt;/span&gt; | &lt;span class="text-muted" style="font-size:0.75rem;"&gt;Negăsit&lt;/span&gt; |  |
| 1402 | JS | &lt;i class="fas fa-check me-1"&gt;&lt;/i&gt;${count} campuri populate | &lt;i class="fas fa-check me-1"&gt;&lt;/i&gt;${count} câmpuri populate |  |
| 1422 | JS | Introdu un URL in campul de auto-descoperire. | Introdu un URL în câmpul de auto-descoperire. |  |
| 1435 | JS | ✗ ${field}: negasit | ✗ ${field}: negăsit |  |
| 1485 | JS | Cerere de oprire trimisa. Se asteapta finalizarea URL-ului curent... | Cerere de oprire trimisă. Se așteaptă finalizarea URL-ului curent... |  |
| 1491 | JS | Reseteaza job-ul blocat?\nFoloseste doar daca job-ul apare "in executie" dar nu mai proceseaza nimic. | Resetează job-ul blocat?\nFoloseste doar daca job-ul apare "în execuție" dar nu mai procesează nimic. |  |
| 1544 | JS | Eroare critica: | Eroare critică: |  |
| 1580 | JS | Se conecteaza la stream... | Se conectează la stream... |  |
| 1588 | JS | SSE indisponibil &mdash; se comuta la polling... | SSE indisponibil &mdash; se comută la polling... |  |
| 1609 | JS | SSE eroare &mdash; se comuta la polling... | SSE eroare &mdash; se comută la polling... |  |
| 1710 | JS | Se verifica rezultatele... | Se verifică rezultatele... |  |
| 1723 | JS | ${issues.fara_pret} fara pret | ${issues.fără_preț} fără preț |  |
| 1752 | JS | &lt;div class="text-center text-muted py-3 small"&gt;&lt;span class="spinner-border spinner-border-sm me-1"&gt;&lt;/span&gt;Se inc… | &lt;div class="text-center text-muted py-3 small"&gt;&lt;span class="spinner-border spinner-border-sm me-1"&gt;&lt;/span&gt;Se înc… |  |
| 1775 | JS | Sterge acest job | Șterge acest job |  |
| 1803 | JS | Stergi log-ul jobului ${jobId}? | Ștergi log-ul jobului ${jobId}? |  |
| 1827 | JS | Stergi TOT istoricul de log-uri pentru acest competitor? | Ștergi TOT istoricul de log-uri pentru acest competitor? |  |
| 1857 | JS | &lt;span class="text-muted"&gt;Nicio intrare in log.&lt;/span&gt; | &lt;span class="text-muted"&gt;Nicio intrare în log.&lt;/span&gt; |  |

### `app/templates/cleanup/index.html` — 46

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 2 | TEXT | Curatare Date \| Scan Pret | Curățare Date \| Scan Preț |  |
| 9 | TEXT | Curatare Date | Curățare Date |  |
| 13 | TEXT | Reanalizeaza | Reanalizează |  |
| 33 | TEXT | Necesita curatare | Necesită curățare |  |
| 49 | TEXT | Fisiere: | Fișiere: |  |
| 59 | TEXT | Curatare prefix SKU | Curățare prefix SKU |  |
| 60 | TEXT | Sterge prefixe gen "COD:", "SKU:", "Cod produs:" din campul SKU | Șterge prefixe gen "COD:", "SKU:", "Cod produs:" din câmpul SKU |  |
| 65 | TEXT | Prefix de sters | Prefix de șters |  |
| 71 | ATTR | Sterge | Șterge |  |
| 85 | TEXT | Filtru competitor (optional) | Filtru competitor (opțional) |  |
| 87 | TEXT | Toti competitorii | Toți competitorii |  |
| 95 | TEXT | Analizeaza | Analizează |  |
| 108 | JS | &lt;i class="fas fa-list me-1"&gt;&lt;/i&gt;Afiseaza in tabel | &lt;i class="fas fa-list me-1"&gt;&lt;/i&gt;Afișează în tabel |  |
| 108 | TEXT | Afiseaza in tabel | Afișează în tabel |  |
| 111 | JS | &lt;i class="fas fa-check-double me-1"&gt;&lt;/i&gt;Aplica tuturor | &lt;i class="fas fa-check-double me-1"&gt;&lt;/i&gt;Aplică tuturor |  |
| 111 | TEXT | Aplica tuturor | Aplică tuturor |  |
| 130 | TEXT | Curata selectia | Curata selecția |  |
| 133 | TEXT | Sterge selectia | Șterge selecția |  |
| 136 | TEXT | Deselecteaza tot | Deselectează tot |  |
| 146 | ATTR | Selecteaza pagina curenta | Selectează pagina curenta |  |
| 147 | TEXT | Lista produse cu prefix in SKU | Lista produse cu prefix în SKU |  |
| 152 | TEXT | Randuri/pag.: | Rânduri/pag.: |  |
| 167 | TEXT | SKU inainte | SKU înainte |  |
| 169 | TEXT | SKU dupa | SKU după |  |
| 171 | TEXT | Actiuni | Acțiuni |  |
| 192 | TEXT | Nu s-au gasit taguri HTML, URL-uri sau referinte la fisiere. | Nu s-au găsit taguri HTML, URL-uri sau referințe la fișiere. |  |
| 216 | TEXT | Campuri afectate | Câmpuri afectate |  |
| 218 | TEXT | Actiuni | Acțiuni |  |
| 238 | TEXT | Fisier | Fișier |  |
| 261 | TEXT | Se incarca... | Se încarcă... |  |
| 316 | JS | &lt;p class="text-muted mb-0"&gt;Nicio modificare necesara.&lt;/p&gt; | &lt;p class="text-muted mb-0"&gt;Nicio modificare necesară.&lt;/p&gt; |  |
| 361 | JS | Curati ${ids.length} produse? | Curăți ${ids.length} produse? |  |
| 373 | JS | ${data.cleaned} produse curatate. Pagina se reincarca... | ${data.cleaned} produse curățate. Pagina se reîncarcă... |  |
| 469 | JS | Introdu un prefix de sters. | Introdu un prefix de șters. |  |
| 477 | JS | &lt;span class="spinner-border spinner-border-sm me-1"&gt;&lt;/span&gt;Se analizeaza... | &lt;span class="spinner-border spinner-border-sm me-1"&gt;&lt;/span&gt;Se analizează... |  |
| 477 | JS | &lt;span class="spinner-border spinner-border-sm me-1"&gt;&lt;/span&gt;Se aplica... | &lt;span class="spinner-border spinner-border-sm me-1"&gt;&lt;/span&gt;Se aplică... |  |
| 505 | JS | &lt;span class="text-muted"&gt;&lt;i class="fas fa-info-circle me-1"&gt;&lt;/i&gt;Niciun SKU nu contine prefixul &lt;strong&gt;"${… | &lt;span class="text-muted"&gt;&lt;i class="fas fa-info-circle me-1"&gt;&lt;/i&gt;Niciun SKU nu conține prefixul &lt;strong&gt;"${… |  |
| 630 | JS | Produs #${id} curatat cu succes. | Produs #${id} curățat cu succes. |  |
| 643 | JS | Curati prefixul "${prefix}" din ${ids.length} SKU-uri selectate? | Curăți prefixul "${prefix}" din ${ids.length} SKU-uri selectate? |  |
| 667 | JS | ${data.updated} SKU-uri curatate cu succes. | ${data.updated} SKU-uri curățate cu succes. |  |
| 678 | JS | Stergi definitiv ${skuSelectedIds.size} produse selectate din baza de date? Actiunea este ireversibila. | Ștergi definitiv ${skuSelectedIds.size} produse selectate din baza de date? Acțiunea este ireversibilă. |  |
| 681 | JS | Se sterg ${ids.length} produse... | Se șterg ${ids.length} produse... |  |
| 697 | JS | ${data.deleted} produse sterse cu succes. | ${data.deleted} produse șterse cu succes. |  |
| 701 | JS | Eroare la stergere: ${err.message} | Eroare la ștergere: ${err.message} |  |
| 710 | JS | Stergi prefixul "${prefix}" din ${skuStripCount} SKU-uri? Actiunea nu poate fi anulata. | Ștergi prefixul "${prefix}" din ${skuStripCount} SKU-uri? Acțiunea nu poate fi anulată. |  |
| 715 | JS | Se aplica stergerea prefixului la ${skuStripCount} SKU-uri... | Se aplică ștergerea prefixului la ${skuStripCount} SKU-uri... |  |

### `app/templates/ai/workbench.html` — 31

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 2 | TEXT | AI Workbench \| Scan Pret | AI Workbench \| Scan Preț |  |
| 22 | TEXT | Inapoi | Înapoi |  |
| 63 | TEXT | Pret | Preț |  |
| 96 | TEXT | Competitori tinta | Competitori țintă |  |
| 97 | TEXT | — cauta asocierea doar in competitorii selectati | — caută asocierea doar în competitorii selectați |  |
| 100 | TEXT | Toti | Toți |  |
| 120 | JS | &lt;i class="fas fa-sync-alt me-1"&gt;&lt;/i&gt;Reincarca candidati | &lt;i class="fas fa-sync-alt me-1"&gt;&lt;/i&gt;Reîncarcă candidați |  |
| 120 | TEXT | Reincarca candidati | Reîncarcă candidați |  |
| 131 | TEXT | Candidati gasiti | Candidați găsiți |  |
| 142 | TEXT | Pret | Preț |  |
| 182 | TEXT | Niciun candidat gasit pentru acest produs. | Niciun candidat găsit pentru acest produs. |  |
| 200 | TEXT | Prompt catre AI | Prompt către AI |  |
| 215 | TEXT | -- selecteaza prompt -- | -- selectează prompt -- |  |
| 218 | JS | &lt;i class="fas fa-arrow-down me-1"&gt;&lt;/i&gt;Aplica &amp; reincarca | &lt;i class="fas fa-arrow-down me-1"&gt;&lt;/i&gt;Aplică &amp; reîncarcă |  |
| 218 | TEXT | Aplica &amp; reincarca | Aplică &amp; reîncarcă |  |
| 232 | ATTR | Configureaza AI mai intai | Configurează AI mai întâi |  |
| 250 | TEXT | Se proceseaza... | Se procesează... |  |
| 291 | JS | Selecteaza un prompt din biblioteca. | Selectează un prompt din biblioteca. |  |
| 295 | JS | &lt;i class="fas fa-spinner fa-spin me-1"&gt;&lt;/i&gt;Se incarca... | &lt;i class="fas fa-spinner fa-spin me-1"&gt;&lt;/i&gt;Se încarcă... |  |
| 295 | JS | &lt;i class="fas fa-spinner fa-spin me-1"&gt;&lt;/i&gt; Se salveaza... | &lt;i class="fas fa-spinner fa-spin me-1"&gt;&lt;/i&gt; Se salvează... |  |
| 307 | JS | ${data.count} candidati, prompt aplicat. | ${data.count} candidați, prompt aplicat. |  |
| 331 | JS | Selecteaza cel putin un competitor. | Selectează cel puțin un competitor. |  |
| 352 | JS | ${data.count} candidati gasiti. | ${data.count} candidați găsiți. |  |
| 429 | JS | Eroare de retea: | Eroare de rețea: |  |
| 446 | JS | &lt;a href="/ai/config" class="btn btn-sm btn-primary ms-3"&gt;Configureaza AI&lt;/a&gt; | &lt;a href="/ai/config" class="btn btn-sm btn-primary ms-3"&gt;Configurează AI&lt;/a&gt; |  |
| 496 | JS | &lt;i class="fas fa-check me-1"&gt;&lt;/i&gt; Confirma si salveaza asocierile selectate | &lt;i class="fas fa-check me-1"&gt;&lt;/i&gt; Confirmă și salvează asocierile selectate |  |
| 504 | JS | &lt;div class="mt-1 small"&gt;Increderea AI (${confidence}%) este sub pragul configurat (${Math.round((data.threshold \|\| 0) * 10… | &lt;div class="mt-1 small"&gt;Încrederea AI (${confidence}%) este sub pragul configurat (${Math.round((data.threshold \|\| 0) * 10… |  |
| 505 | JS | &lt;div class="mt-1 small"&gt;AI a propus ID-uri care nu sunt candidati si au fost ignorate: ${escapeHtml((data.rejected_ids \|\| … | &lt;div class="mt-1 small"&gt;AI a propus ID-uri care nu sunt candidați și au fost ignorate: ${escapeHtml((data.rejected_ids \|\| … |  |
| 523 | JS | Selecteaza cel putin o potrivire. | Selectează cel puțin o potrivire. |  |
| 536 | JS | Salvarea a esuat. | Salvarea a eșuat. |  |
| 577 | JS | &lt;i class="fas fa-tag"&gt;&lt;/i&gt; Preia pret | &lt;i class="fas fa-tag"&gt;&lt;/i&gt; Preia preț |  |

### `app/templates/search_config/index.html` — 27

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 2 | TEXT | Configurare Cautare \| Scan Pret | Configurare Căutare \| Scan Preț |  |
| 8 | TEXT | Sensibilitate Cautare & Matching | Sensibilitate Căutare & Matching |  |
| 10 | TEXT | Inapoi | Înapoi |  |
| 20 | TEXT | Cautare generala | Căutare generală |  |
| 24 | TEXT | Lungime minima query (caractere) | Lungime minimă query (caractere) |  |
| 31 | TEXT | Sub aceasta lungime cautarea nu se declanseaza. Recomandat: 2-3. | Sub aceasta lungime căutarea nu se declanșează. Recomandat: 2-3. |  |
| 35 | TEXT | Limita rezultate cautare | Limita rezultate căutare |  |
| 42 | TEXT | Max rezultate returnate la cautare. Recomandat: 100. | Max rezultate returnate la căutare. Recomandat: 100. |  |
| 46 | TEXT | Lungime minima cuvant din titlu | Lungime minimă cuvânt din titlu |  |
| 53 | TEXT | Cuvintele mai scurte din titlu sunt ignorate la cautarea candidatilor. | Cuvintele mai scurte din titlu sunt ignorate la căutarea candidaților. |  |
| 64 | TEXT | Primele N cuvinte semnificative din titlu folosite pentru cautarea candidatilor. | Primele N cuvinte semnificative din titlu folosite pentru căutarea candidaților. |  |
| 74 | TEXT | Candidati pentru AI | Candidați pentru AI |  |
| 78 | TEXT | Limita candidati trimisi la AI | Limita candidați trimisi la AI |  |
| 85 | TEXT | Max candidati inclusi in promptul AI. Recomandat: 15-25. | Max candidați incluși în promptul AI. Recomandat: 15-25. |  |
| 96 | TEXT | Se fetch-uiesc candidati × multiplicator din DB, apoi se re-rankeaza. Recomandat: 3. | Se fetch-uiesc candidați × multiplicator din DB, apoi se re-rankeaza. Recomandat: 3. |  |
| 107 | TEXT | Candidatii sub acest scor sunt exclusi. 0% = toti candidatii. | Candidații sub acest scor sunt excluși. 0% = toți candidații. |  |
| 111 | TEXT | Confidence minim AI (sub care returneaza gol) | Confidence minim AI (sub care returnează gol) |  |
| 118 | TEXT | AI-ul este instruit sa returneze lista goala sub acest prag. Recomandat: 60%. | AI-ul este instruit să returneze lista goală sub acest prag. Recomandat: 60%. |  |
| 144 | TEXT | Scor SKU partial | Scor SKU parțial |  |
| 151 | TEXT | Un SKU continut in celalalt. | Un SKU conținut în celălalt. |  |
| 162 | TEXT | Model extras din SKU/titlu gasit la ambele. | Model extras din SKU/titlu găsit la ambele. |  |
| 166 | TEXT | Prag potrivire sigura | Prag potrivire sigură |  |
| 173 | TEXT | Peste acest prag potrivirea e considerata sigura (verde). | Peste acest prag potrivirea e considerata sigură (verde). |  |
| 184 | TEXT | Adaugat la scor cand brand-ul e identic. | Adaugat la scor când brand-ul e identic. |  |
| 188 | TEXT | Bonus categorie identica | Bonus categorie identică |  |
| 195 | TEXT | Adaugat la scor cand categoria e identica. | Adaugat la scor când categoria e identică. |  |
| 207 | TEXT | Salveaza configurarea | Salvează configurarea |  |

### `app/templates/competitors/detail.html` — 25

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 2 | TEXT | \| Competitori \| Scan Pret | \| Competitori \| Scan Preț |  |
| 49 | TEXT | Setari competitor | Setări competitor |  |
| 55 | TEXT | Nume afisat | Nume afișat |  |
| 69 | TEXT | Selector CSS — pretul produsului | Selector CSS — prețul produsului |  |
| 71 | ATTR | Documentatie CSS selectors | Documentație CSS selectors |  |
| 80 | TEXT | Elementul HTML care contine pretul pe pagina de produs a acestui competitor. | Elementul HTML care conține prețul pe pagina de produs a acestui competitor. |  |
| 81 | TEXT | Testeaza selectorul mai jos inainte de a-l salva. | Testează selectorul mai jos înainte de a-l salva. |  |
| 92 | TEXT | Salveaza setarile | Salvează setările |  |
| 102 | TEXT | Testeaza selectorul CSS | Testează selectorul CSS |  |
| 107 | TEXT | si verifica daca selectorul extrage corect pretul. | și verifică daca selectorul extrage corect prețul. |  |
| 117 | TEXT | (optional — implicit cel de mai sus) | (opțional — implicit cel de mai sus) |  |
| 125 | JS | &lt;i class="fas fa-flask me-1"&gt;&lt;/i&gt; Testeaza | &lt;i class="fas fa-flask me-1"&gt;&lt;/i&gt; Testează |  |
| 125 | TEXT | Testeaza | Testează |  |
| 158 | TEXT | Produse cu pret | Produse cu preț |  |
| 162 | TEXT | Produse cu alerta pret activa | Produse cu alerta preț activa |  |
| 178 | TEXT | Actualizare preturi — Scraper | Actualizare prețuri — Scraper |  |
| 183 | TEXT | Selectorul CSS nu este configurat. Seteaza-l mai intai. | Selectorul CSS nu este configurat. Setează-l mai întâi. |  |
| 193 | TEXT | va extrage pretul folosind selectorul CSS si va actualiza baza de date. | va extrage prețul folosind selectorul CSS și va actualiza baza de date. |  |
| 194 | TEXT | Preturile modificate sunt salvate in istoricul de preturi. | Prețurile modificate sunt salvate în istoricul de prețuri. |  |
| 200 | TEXT | Ruleaza scraper | Rulează scraper |  |
| 208 | TEXT | Se proceseaza produse... | Se procesează produse... |  |
| 247 | JS | &lt;span class="text-warning"&gt;Introdu sau salveaza un selector CSS.&lt;/span&gt; | &lt;span class="text-warning"&gt;Introdu sau salvează un selector CSS.&lt;/span&gt; |  |
| 250 | JS | &lt;i class="fas fa-spinner fa-spin me-1"&gt;&lt;/i&gt; Se testeaza... | &lt;i class="fas fa-spinner fa-spin me-1"&gt;&lt;/i&gt; Se testează... |  |
| 270 | JS | &lt;span class="text-danger"&gt;Eroare retea: ${e.message}&lt;/span&gt; | &lt;span class="text-danger"&gt;Eroare rețea: ${e.message}&lt;/span&gt; |  |
| 297 | JS | &lt;div class="alert alert-danger mb-0 py-2"&gt;Eroare retea: ${e.message}&lt;/div&gt; | &lt;div class="alert alert-danger mb-0 py-2"&gt;Eroare rețea: ${e.message}&lt;/div&gt; |  |

### `app/templates/products/partials/_scripts.html` — 25

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 50 | JS | &lt;i class="fas fa-save me-1"&gt;&lt;/i&gt; Salveaza | &lt;i class="fas fa-save me-1"&gt;&lt;/i&gt; Salvează |  |
| 72 | JS | Istoric preturi | Istoric prețuri |  |
| 74 | JS | Calculeaza potriviri (scoring) | Calculează potriviri (scoring) |  |
| 74 | JS | Calculeaza potriviri | Calculează potriviri |  |
| 76 | JS | return confirm('Stergi produsul #${p.id}?') | return confirm('Ștergi produsul #${p.id}?') |  |
| 193 | JS | &lt;i class="fas fa-spinner fa-spin me-1"&gt;&lt;/i&gt; Se calculeaza... | &lt;i class="fas fa-spinner fa-spin me-1"&gt;&lt;/i&gt; Se calculează... |  |
| 193 | JS | &lt;i class="fas fa-spinner fa-spin me-1"&gt;&lt;/i&gt; Se sterge ${selectedIds.size}... | &lt;i class="fas fa-spinner fa-spin me-1"&gt;&lt;/i&gt; Se șterge ${selectedIds.size}... |  |
| 193 | JS | &lt;i class="fas fa-spinner fa-spin me-1"&gt;&lt;/i&gt; Se salveaza... | &lt;i class="fas fa-spinner fa-spin me-1"&gt;&lt;/i&gt; Se salvează... |  |
| 215 | JS | &lt;div class="alert alert-danger mt-3 mb-0"&gt;Eroare retea: ${err.message}&lt;/div&gt; | &lt;div class="alert alert-danger mt-3 mb-0"&gt;Eroare rețea: ${err.message}&lt;/div&gt; |  |
| 222 | JS | &lt;i class="fas fa-calculator me-1"&gt;&lt;/i&gt; Calculeaza | &lt;i class="fas fa-calculator me-1"&gt;&lt;/i&gt; Calculează |  |
| 229 | JS | Stergi ${selectedIds.size} produse selectate? Actiunea este ireversibila.\nSe vor sterge si istoricul de preturi, asocierile si lo… | Ștergi ${selectedIds.size} produse selectate? Acțiunea este ireversibilă.\nSe vor șterge și istoricul de prețuri, asocierile și lo… |  |
| 263 | JS | Eroare la stergere: | Eroare la ștergere: |  |
| 266 | JS | &lt;i class="fas fa-trash me-1"&gt;&lt;/i&gt; Sterge selectia | &lt;i class="fas fa-trash me-1"&gt;&lt;/i&gt; Șterge selecția |  |
| 293 | JS | &lt;p class="text-muted small mb-0"&gt;Niciun produs asociat gasit.&lt;/p&gt; | &lt;p class="text-muted small mb-0"&gt;Niciun produs asociat găsit.&lt;/p&gt; |  |
| 308 | JS | &lt;i class="fas fa-tag"&gt;&lt;/i&gt; Preia pret | &lt;i class="fas fa-tag"&gt;&lt;/i&gt; Preia preț |  |
| 319 | JS | Exclude asociere gresita | Exclude asociere greșită |  |
| 365 | JS | Excludi aceasta asociere? Va fi salvata in registrul de excluderi. | Excludi aceasta asociere? Va fi salvată în registrul de excluderi. |  |
| 428 | JS | &lt;span class="text-danger"&gt;Eroare retea&lt;/span&gt; | &lt;span class="text-danger"&gt;Eroare rețea&lt;/span&gt; |  |
| 457 | JS | &lt;p class="text-muted small mb-0 py-1"&gt;Nicio procesare AI inregistrata inca.&lt;/p&gt; | &lt;p class="text-muted small mb-0 py-1"&gt;Nicio procesare AI înregistrată încă.&lt;/p&gt; |  |
| 457 | JS | &lt;p class="text-muted small mb-0 py-1"&gt;Niciun istoric de pret inregistrat inca.&lt;/p&gt; | &lt;p class="text-muted small mb-0 py-1"&gt;Niciun istoric de preț înregistrat încă.&lt;/p&gt; |  |
| 529 | JS | Pret (lei) | Preț (lei) |  |
| 615 | JS | ${n} potriviri gasite &mdash; click pentru revizuire | ${n} potriviri găsite &mdash; click pentru revizuire |  |
| 616 | JS | Nicio potrivire gasita | Nicio potrivire găsită |  |
| 666 | JS | &lt;small class="text-muted"&gt;Toate ${data.total} produsele au fost incarcate.&lt;/small&gt; | &lt;small class="text-muted"&gt;Toate ${data.total} produsele au fost încărcate.&lt;/small&gt; |  |
| 681 | JS | &lt;div class="spinner-border spinner-border-sm text-primary me-2"&gt;&lt;/div&gt;&lt;small class="text-muted"&gt;Se incarca toate… | &lt;div class="spinner-border spinner-border-sm text-primary me-2"&gt;&lt;/div&gt;&lt;small class="text-muted"&gt;Se încarcă toate… |  |

### `app/templates/products/detail.html` — 24

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 2 | TEXT | Produs # \| Scan Pret | Produs # \| Scan Preț |  |
| 20 | TEXT | Inapoi la produse | Înapoi la produse |  |
| 37 | JS | &lt;i class="fas fa-pen me-1"&gt;&lt;/i&gt;Editeaza | &lt;i class="fas fa-pen me-1"&gt;&lt;/i&gt;Editează |  |
| 37 | TEXT | Editeaza | Editează |  |
| 60 | TEXT | Pret | Preț |  |
| 71 | TEXT | Pret preluat | Preț preluat |  |
| 127 | TEXT | Pret | Preț |  |
| 131 | TEXT | Alerta pret (≤) | Alerta preț (≤) |  |
| 145 | TEXT | Salveaza | Salvează |  |
| 147 | TEXT | Anuleaza | Anulează |  |
| 169 | TEXT | Pret | Preț |  |
| 215 | TEXT | Asocieaza cu AI | Asociază cu AI |  |
| 230 | TEXT | Istoric preturi | Istoric prețuri |  |
| 232 | ATTR | Actualizeaza pretul | Actualizează prețul |  |
| 233 | JS | &lt;i class="fas fa-sync-alt me-1"&gt;&lt;/i&gt;Actualizeaza | &lt;i class="fas fa-sync-alt me-1"&gt;&lt;/i&gt;Actualizează |  |
| 233 | TEXT | Actualizeaza | Actualizează |  |
| 239 | TEXT | Se incarca... | Se încarcă... |  |
| 250 | TEXT | Ruleaza AI | Rulează AI |  |
| 255 | TEXT | Se incarca... | Se încarcă... |  |
| 275 | JS | &lt;i class="fas fa-times me-1"&gt;&lt;/i&gt;Anuleaza | &lt;i class="fas fa-times me-1"&gt;&lt;/i&gt;Anulează |  |
| 311 | JS | &lt;span class="text-danger"&gt;Eroare retea&lt;/span&gt; | &lt;span class="text-danger"&gt;Eroare rețea&lt;/span&gt; |  |
| 322 | JS | &lt;p class="text-muted mb-0 text-center py-2"&gt;Niciun istoric de pret inregistrat.&lt;/p&gt; | &lt;p class="text-muted mb-0 text-center py-2"&gt;Niciun istoric de preț înregistrat.&lt;/p&gt; |  |
| 332 | JS | Pret (lei) | Preț (lei) |  |
| 426 | JS | &lt;i class="fas fa-spinner fa-spin me-1"&gt;&lt;/i&gt;Se actualizeaza... | &lt;i class="fas fa-spinner fa-spin me-1"&gt;&lt;/i&gt;Se actualizează... |  |

### `app/templates/ai/config.html` — 20

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 2 | TEXT | Configurare AI \| Scan Pret | Configurare AI \| Scan Preț |  |
| 12 | TEXT | Provider, model, API key si promptul activ | Provider, model, API key și promptul activ |  |
| 41 | TEXT | API key criptat (lasa gol pentru a pastra) | API key criptat (lasă gol pentru a păstra) |  |
| 45 | TEXT | FERNET_KEY nu este configurat; cheia stocata nu poate fi folosita. Configureaza FERNET_KEY si reintrodu cheia. | FERNET_KEY nu este configurat; cheia stocată nu poate fi folosita. Configurează FERNET_KEY și reintrodu cheia. |  |
| 47 | TEXT | Cheia stocata nu poate fi decriptata. Verifica FERNET_KEY si reintrodu cheia. | Cheia stocată nu poate fi decriptată. Verifică FERNET_KEY și reintrodu cheia. |  |
| 55 | TEXT | {descriere} , {candidates} . Lasa gol pentru promptul implicit. | {descriere} , {candidates} . Lasă gol pentru promptul implicit. |  |
| 59 | ATTR | Lasa gol pentru promptul implicit... | Lasă gol pentru promptul implicit... |  |
| 65 | TEXT | Salveaza configurarea | Salvează configurarea |  |
| 67 | TEXT | Inapoi | Înapoi |  |
| 80 | TEXT | Selecteaza un prompt si apasa Aplica | Selectează un prompt și apasă Aplică |  |
| 94 | TEXT | Descriere (optional) | Descriere (opțional) |  |
| 95 | ATTR | Scurta descriere | Scurtă descriere |  |
| 100 | TEXT | Salveaza | Salvează |  |
| 102 | TEXT | Anuleaza | Anulează |  |
| 110 | TEXT | Se incarca... | Se încarcă... |  |
| 120 | TEXT | Aplica in prompt activ | Aplică în prompt activ |  |
| 135 | JS | Modele recomandate: deepseek-chat (general), deepseek-reasoner (rationament complex) | Modele recomandate: deepseek-chat (general), deepseek-reasoner (raționament complex) |  |
| 266 | JS | Scrie un prompt in campul "Prompt activ" inainte de a salva | Scrie un prompt în câmpul "Prompt activ" înainte de a salva |  |
| 284 | JS | Stergi promptul "${t.name}"? | Ștergi promptul "${t.name}"? |  |
| 286 | JS | Eroare la stergere | Eroare la ștergere |  |

### `app/templates/match_scores/scenario_lab.html` — 16

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 2 | TEXT | Laborator Scenarii SKU \| Scan Pret | Laborator Scenarii SKU \| Scan Preț |  |
| 49 | TEXT | Separare cu virgula sau punct si virgula. | Separare cu virgula sau punct și virgula. |  |
| 62 | TEXT | Competitori tinta experiment | Competitori țintă experiment |  |
| 70 | TEXT | Ctrl/Cmd + click pentru selectie multipla. | Ctrl/Cmd + click pentru selecție multiplă. |  |
| 74 | TEXT | Ruleaza scenarii | Rulează scenarii |  |
| 85 | TEXT | Selectie produse pentru laborator | Selecție produse pentru laborator |  |
| 87 | TEXT | afisate | afișate |  |
| 92 | TEXT | Trimite selectia in Laborator | Trimite selecția în Laborator |  |
| 105 | TEXT | Toti competitorii | Toți competitorii |  |
| 115 | TEXT | Pret | Preț |  |
| 142 | ATTR | Selecteaza | Selectează |  |
| 142 | ATTR | Selecteaza toate | Selectează toate |  |
| 147 | TEXT | Pret | Preț |  |
| 155 | ATTR | Selecteaza produsul {{ p.id }} | Selectează produsul {{ p.id }} |  |
| 203 | TEXT | Sortate descrescator dupa scor | Sortate descrescător după scor |  |
| 258 | TEXT | Introdu unul sau mai multe ID-uri si apasa Ruleaza scenarii . | Introdu unul sau mai multe ID-uri și apasă Rulează scenarii . |  |

### `app/templates/products/partials/_products_table.html` — 16

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 4 | ATTR | Selecteaza pagina | Selectează pagina |  |
| 54 | TEXT | Actiuni | Acțiuni |  |
| 106 | ATTR | {{ _si.count }} potriviri in asteptare - deschide laborator scenarii | {{ _si.count }} potriviri în așteptare - deschide laborator scenarii |  |
| 140 | ATTR | Editeaza | Editează |  |
| 144 | ATTR | Istoric preturi | Istoric prețuri |  |
| 153 | ATTR | Calculeaza potriviri (scoring) | Calculează potriviri (scoring) |  |
| 158 | ATTR | Actualizeaza pretul | Actualizează prețul |  |
| 166 | ATTR | Sterge | Șterge |  |
| 195 | TEXT | Pret | Preț |  |
| 205 | TEXT | Alerta pret (notifica â‰¤ valoare) | Alerta preț (notifică â‰¤ valoare) |  |
| 220 | TEXT | Salveaza | Salvează |  |
| 223 | TEXT | Anuleaza | Anulează |  |
| 235 | TEXT | Se incarca... | Se încarcă... |  |
| 246 | TEXT | Se incarca... | Se încarcă... |  |
| 257 | TEXT | Se incarca... | Se încarcă... |  |
| 264 | TEXT | Nu exista date. | Nu există date. |  |

### `app/templates/match_scores/rules.html` — 15

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 2 | TEXT | Reguli de potrivire \| Scan Pret | Reguli de potrivire \| Scan Preț |  |
| 15 | TEXT | Regula noua | Regula nouă |  |
| 22 | TEXT | Adauga regula noua | Adaugă regula nouă |  |
| 33 | TEXT | sku_partial | sku_parțial |  |
| 34 | TEXT | sku_in_title | sku_în_title |  |
| 46 | TEXT | Params JSON (optional) | Params JSON (opțional) |  |
| 51 | ATTR | Descriere scurta a regulii | Descriere scurtă a regulii |  |
| 56 | TEXT | Salveaza | Salvează |  |
| 58 | TEXT | Anuleaza | Anulează |  |
| 66 | TEXT | Reguli active si inactive | Reguli active și inactive |  |
| 67 | TEXT | Regulile sistem (★) nu pot fi sterse | Regulile sistem (★) nu pot fi șterse |  |
| 133 | TEXT | Modifica greutatea | Modifică greutatea |  |
| 142 | TEXT | Salveaza | Salvează |  |
| 143 | TEXT | Anuleaza | Anulează |  |
| 210 | JS | Stergi regula "${name}"? | Ștergi regula "${name}"? |  |

### `app/templates/match_scores/review.html` — 14

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 2 | TEXT | Revizuire potriviri \| Scan Pret | Revizuire potriviri \| Scan Preț |  |
| 25 | TEXT | In asteptare | În așteptare |  |
| 49 | TEXT | In asteptare | În așteptare |  |
| 70 | TEXT | Confirma selectate | Confirmă selectate |  |
| 76 | TEXT | Sterge selectate | Șterge selectate |  |
| 89 | TEXT | Confirma toate din pagina | Confirmă toate din pagina |  |
| 97 | ATTR | Selecteaza | Selectează |  |
| 98 | ATTR | Selecteaza toate | Selectează toate |  |
| 105 | TEXT | Actiuni | Acțiuni |  |
| 118 | ATTR | Selecteaza potrivirea {{ rec.id }} | Selectează potrivirea {{ rec.id }} |  |
| 157 | TEXT | In asteptare | În așteptare |  |
| 168 | ATTR | Confirma | Confirmă |  |
| 189 | TEXT | Nicio potrivire gasita cu aceste filtre. | Nicio potrivire găsită cu aceste filtre. |  |
| 259 | JS | Stergi ${ids.length} inregistrari? | Ștergi ${ids.length} înregistrări? |  |

### `app/templates/import_export/import.html` — 12

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 3 | TEXT | Import \| Scan Pret | Import \| Scan Preț |  |
| 38 | TEXT | Nu exista competitori. Adauga un URL in sectiunea Competitori . | Nu există competitori. Adaugă un URL în secțiunea Competitori . |  |
| 43 | TEXT | Fisier CSV | Fișier CSV |  |
| 47 | TEXT | Se analizeaza... | Se analizează... |  |
| 51 | TEXT | Categorie implicita (optionala) | Categorie implicită (opțională) |  |
| 61 | TEXT | Fisier: &nbsp;\|&nbsp; | Fișier: &nbsp;\|&nbsp; |  |
| 73 | TEXT | Confirma si Importa | Confirmă și Importa |  |
| 76 | TEXT | Inapoi | Înapoi |  |
| 97 | JS | Brand / Producator | Brand / Producător |  |
| 161 | JS | &lt;thead class="table-light"&gt;&lt;tr&gt;&lt;th&gt;Camp baza de date&lt;/th&gt;&lt;th&gt;Coloana CSV&lt;/th&gt;&lt;/tr&gt;&lt;/t… | &lt;thead class="table-light"&gt;&lt;tr&gt;&lt;th&gt;Câmp baza de date&lt;/th&gt;&lt;th&gt;Coloana CSV&lt;/th&gt;&lt;/tr&gt;&lt;/t… |  |
| 204 | JS | &lt;div class="alert alert-warning"&gt;Campuri obligatorii nemapate: &lt;strong&gt;${missing.join(', ')}&lt;/strong&gt;&lt;/div&gt… | &lt;div class="alert alert-warning"&gt;Câmpuri obligatorii nemapate: &lt;strong&gt;${missing.join(', ')}&lt;/strong&gt;&lt;/div&gt… |  |
| 207 | JS | &lt;div class="alert alert-success"&gt;Mapare completa. Poti continua importul.&lt;/div&gt; | &lt;div class="alert alert-success"&gt;Mapare completa. Poți continuă importul.&lt;/div&gt; |  |

### `app/templates/competitors/index.html` — 10

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 3 | TEXT | Competitori \| Scan Pret | Competitori \| Scan Preț |  |
| 8 | TEXT | Sectiune separata | Secțiune separată |  |
| 11 | TEXT | Adaugi doar URL-ul competitorului. Sistemul genereaza automat un cod intern de tip CMP001 , CMP002 si il foloseste in import, expo… | Adaugi doar URL-ul competitorului. Sistemul generează automat un cod intern de tip CMP001 , CMP002 și il folosește în import, expo… |  |
| 19 | TEXT | Adauga sursa | Adaugă sursa |  |
| 41 | TEXT | Codul intern este generat automat si este unic. | Codul intern este generat automat și este unic. |  |
| 43 | TEXT | Genereaza cod | Generează cod |  |
| 53 | TEXT | inregistrari | înregistrări |  |
| 65 | TEXT | Actiuni | Acțiuni |  |
| 104 | ATTR | Setari competitor | Setări competitor |  |
| 112 | TEXT | Nu exista competitori inregistrati inca. | Nu există competitori înregistrați încă. |  |

### `app/features/products/routes.py` — 10

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 182 | PY | ) OR matched_product_id IN ( | ) OR matched_product_id În ( |  |
| 185 | PY | ) OR associated_id IN ( | ) OR associated_id În ( |  |
| 188 | PY | ) OR excluded_product_id IN ( | ) OR excluded_product_id În ( |  |
| 223 | PY | Produs sters. | Produs șters. |  |
| 309 | PY | Nu s-a putut extrage pretul. Verifica URL-ul si selectorul CSS. | Nu s-a putut extrage prețul. Verifică URL-ul și selectorul CSS. |  |
| 316 | PY | Alerta pret | Alerta preț |  |
| 377 | PY | Produs negasit | Produs negăsit |  |
| 494 | PY | decision invalida | decision invalidă |  |
| 498 | PY | Produs negasit | Produs negăsit |  |
| 586 | PY | Excludere anulata. | Excludere anulată. |  |

### `app/templates/import_export/mapping.html` — 9

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 3 | TEXT | Mapare Coloane CSV \| Scan Pret | Mapare Coloane CSV \| Scan Preț |  |
| 15 | TEXT | Fisier: | Fișier: |  |
| 17 | TEXT | Randuri: Aproximativ | Rânduri: Aproximativ |  |
| 56 | TEXT | Sugerata automat | Sugerată automat |  |
| 76 | TEXT | Campuri obligatorii: | Câmpuri obligatorii: |  |
| 80 | TEXT | Pret | Preț |  |
| 88 | TEXT | Previzualizare Date (primele randuri) | Previzualizare Date (primele rânduri) |  |
| 115 | TEXT | Confirma Mapare | Confirmă Mapare |  |
| 118 | TEXT | Anuleaza | Anulează |  |

### `app/templates/search/advanced.html` — 8

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 3 | TEXT | Cautare \| Scan Pret | Căutare \| Scan Preț |  |
| 12 | TEXT | Minim caractere. Configureaza in Sensibilitate cautare . | Minim caractere. Configurează în Sensibilitate căutare . |  |
| 36 | TEXT | Pret | Preț |  |
| 100 | ATTR | Introdu ID-ul produsului cu care vrei sa asociezi | Introdu ID-ul produsului cu care vrei să asociezi |  |
| 124 | TEXT | Incearca un alt termen — SKU, titlu sau descriere | Încearcă un alt termen — SKU, titlu sau descriere |  |
| 133 | TEXT | Introdu un termen de cautare in bara de sus | Introdu un termen de căutare în bara de sus |  |
| 134 | TEXT | Cauta dupa SKU, titlu produs, descriere sau brand | Caută după SKU, titlu produs, descriere sau brand |  |
| 195 | JS | Eroare retea: | Eroare rețea: |  |

### `app/templates/dashboard/index.html` — 8

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 3 | TEXT | Dashboard \| Scan Pret | Dashboard \| Scan Preț |  |
| 10 | TEXT | Un spatiu curat pentru importuri, comparatii si asociere AI | Un spațiu curat pentru importuri, comparații și asociere AI |  |
| 12 | TEXT | Fluxul este gandit ca un client de mail: navigare rapida, carduri dense si informatia cea mai importanta la vedere. | Fluxul este gândit ca un client de mail: navigare rapidă, carduri dense și informația cea mai importanta la vedere. |  |
| 18 | TEXT | Cautare complexa | Căutare complexă |  |
| 32 | TEXT | Notificari necitite | Notificări necitite |  |
| 36 | TEXT | Produse externe fara asociere | Produse externe fără asociere |  |
| 47 | TEXT | Activitate recenta | Activitate recentă |  |
| 65 | TEXT | Nu exista activitate inca. | Nu există activitate încă. |  |

### `app/templates/products/partials/_filter_bar.html` — 8

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 7 | TEXT | Toti | Toți |  |
| 16 | TEXT | Cautare | Căutare |  |
| 25 | TEXT | Pret | Preț |  |
| 26 | TEXT | Pret preluat | Preț preluat |  |
| 31 | TEXT | Sursa pret | Sursa preț |  |
| 35 | TEXT | Directie | Direcție |  |
| 60 | TEXT | Aplica | Aplică |  |
| 64 | TEXT | Sortare si filtre | Sortare și filtre |  |

### `app/templates/products/partials/_bulk_bar.html` — 8

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 6 | TEXT | Procesare AI in masa | Procesare AI în masa |  |
| 10 | TEXT | Calculeaza potriviri | Calculează potriviri |  |
| 14 | TEXT | Trimite in Laborator | Trimite în Laborator |  |
| 17 | TEXT | Sterge selectia | Șterge selecția |  |
| 20 | TEXT | Deselecteaza tot | Deselectează tot |  |
| 23 | TEXT | Selecteaza rapid: | Selectează rapid: |  |
| 25 | TEXT | Tot ce e incarcat | Tot ce e încărcat |  |
| 26 | TEXT | Fara asociere | Fără asociere |  |

### `app/templates/products/excluded.html` — 7

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 2 | TEXT | Asocieri excluse \| Scan Pret | Asocieri excluse \| Scan Preț |  |
| 12 | TEXT | Inapoi la produse | Înapoi la produse |  |
| 23 | TEXT | Actiuni | Acțiuni |  |
| 46 | TEXT | # (produs sters) | # (produs șters) |  |
| 67 | TEXT | # (produs sters) | # (produs șters) |  |
| 79 | TEXT | Anuleaza | Anulează |  |
| 88 | TEXT | Nicio asociere exclusa inca. | Nicio asociere exclusă încă. |  |

### `app/templates/products/partials/_modals.html` — 7

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 8 | TEXT | Calculeaza potriviri | Calculează potriviri |  |
| 10 | ATTR | Inchide | Închide |  |
| 16 | TEXT | si va cauta candidati potriviti din alti competitori pe baza | și va caută candidați potriviti din alți competitori pe baza |  |
| 24 | TEXT | 50% — potriviri medii si bune | 50% — potriviri medii și bune |  |
| 31 | TEXT | Rezultatele sunt salvate in baza de date si pot fi revizuite inainte de confirmare. | Rezultatele sunt salvate în baza de date și pot fi revizuite înainte de confirmare. |  |
| 38 | TEXT | Calculeaza | Calculează |  |
| 40 | TEXT | Inchide | Închide |  |

### `app/routes/ai_association.py` — 7

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 108 | PY | Asociere confirmata | Asociere confirmată |  |
| 112 | PY | Asociere confirmata \| product_id=%s \| ids=%s | Asociere confirmată \| product_id=%s \| ids=%s |  |
| 129 | PY | Pret preluat \| product_id=%s \| de la=%s \| pret=%s | Preț preluat \| product_id=%s \| de la=%s \| preț=%s |  |
| 152 | PY | Numele si corpul sunt obligatorii | Numele și corpul sunt obligatorii |  |
| 174 | PY | Templateurile sistem nu pot fi sterse | Templateurile sistem nu pot fi șterse |  |
| 196 | PY | Configureaza un FERNET_KEY valid in mediul aplicatiei inainte de a salva cheia AI. | Configurează un FERNET_KEY valid în mediul aplicației înainte de a salva cheia AI. |  |
| 202 | PY | Configurare AI salvata. | Configurare AI salvată. |  |

### `app/templates/scraping/index.html` — 6

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 2 | TEXT | Scraping Web \| Scan Pret | Scraping Web \| Scan Preț |  |
| 23 | TEXT | Nu exista competitori. Adauga un URL in sectiunea | Nu există competitori. Adaugă un URL în secțiunea |  |
| 56 | TEXT | Selectori setati | Selectori setați |  |
| 67 | TEXT | fara pret &middot; URL-uri cu eroare / | fără preț &middot; URL-uri cu eroare / |  |
| 68 | TEXT | &middot; invechite &middot; in asteptare | &middot; invechite &middot; în așteptare |  |
| 80 | TEXT | Configureaza | Configurează |  |

### `app/templates/import_export/export.html` — 5

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 3 | TEXT | Export CSV \| Scan Pret | Export CSV \| Scan Preț |  |
| 23 | TEXT | Nu exista competitori inca. Adauga un URL in sectiunea Competitori . | Nu există competitori încă. Adaugă un URL în secțiunea Competitori . |  |
| 32 | TEXT | Descarca export | Descarcă export |  |
| 34 | TEXT | Descarca export | Descarcă export |  |
| 36 | TEXT | Inapoi la produse | Înapoi la produse |  |

### `app/routes/competitors.py` — 5

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 20 | PY | Completeaza URL-ul competitorului. | Completează URL-ul competitorului. |  |
| 68 | PY | Setari salvate. | Setări salvate. |  |
| 79 | PY | URL si selector sunt necesare | URL și selector sunt necesare |  |
| 82 | PY | Nu s-a putut extrage pretul. Verifica URL-ul si selectorul. | Nu s-a putut extrage prețul. Verifică URL-ul și selectorul. |  |
| 124 | PY | Alerta pret | Alerta preț |  |

### `app/templates/layout/sidebar.html` — 4

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 20 | TEXT | Fluxul aplicatiei | Fluxul aplicației |  |
| 63 | TEXT | Notificari recente | Notificări recente |  |
| 84 | TEXT | Serverul ruleaza in mod de lucru local. | Serverul rulează în mod de lucru local. |  |
| 95 | TEXT | Sensibilitate cautare | Sensibilitate căutare |  |

### `app/templates/layout/topbar.html` — 4

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 5 | TEXT | Scan Pret | Scan Preț |  |
| 8 | TEXT | Import, cautare, asociere si export intr-un spatiu compact. | Import, căutare, asociere și export într-un spațiu compact. |  |
| 12 | TEXT | Cautare rapida | Căutare rapidă |  |
| 23 | TEXT | Cauta | Caută |  |

### `app/templates/notifications/list.html` — 4

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 3 | TEXT | Notificari \| Scan Pret | Notificări \| Scan Preț |  |
| 7 | TEXT | Notificari | Notificări |  |
| 22 | TEXT | Marcheaza | Marchează |  |
| 30 | TEXT | Nu exista notificari. | Nu există notificări. |  |

### `app/templates/ai/queue.html` — 3

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 3 | TEXT | Coada AI \| Scan Pret | Coada AI \| Scan Preț |  |
| 9 | TEXT | Aceasta pagina poate deveni ulterior coada de procesare pentru asociere automata. | Aceasta pagina poate deveni ulterior coada de procesare pentru asociere automată. |  |
| 10 | TEXT | Inapoi la produse | Înapoi la produse |  |

### `app/__init__.py` — 3

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 108 | PY | Schema DB lipsa/incompleta. Ruleaza migrarile Alembic. Missing: | Schema DB lipsa/incompletă. Rulează migrarile Alembic. Missing: |  |
| 169 | PY | &lt;h1&gt;404&lt;/h1&gt;&lt;p&gt;Pagina nu a fost gasita.&lt;/p&gt; | &lt;h1&gt;404&lt;/h1&gt;&lt;p&gt;Pagina nu a fost găsită.&lt;/p&gt; |  |
| 177 | PY | &lt;h1&gt;500&lt;/h1&gt;&lt;p&gt;A aparut o eroare interna.&lt;/p&gt; | &lt;h1&gt;500&lt;/h1&gt;&lt;p&gt;A aparut o eroare internă.&lt;/p&gt; |  |

### `app/routes/import_export.py` — 3

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 21 | PY | Alege codul intern al competitorului si fisierul CSV. | Alege codul intern al competitorului și fișierul CSV. |  |
| 41 | PY | Import reusit: | Import reușit: |  |
| 48 | PY | Importul a esuat. Datele nu au fost importate. | Importul a eșuat. Datele nu au fost importate. |  |

### `app/templates/settings/agents.html` — 2

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 2 | TEXT | Agenți AI (MCP) \| Setări \| Scan Pret | Agenți AI (MCP) \| Setări \| Scan Preț |  |
| 152 | TEXT | Agentul începe cu unealta app_overview . Setările MCP, agenții și utilizatorii nu se pot schimba prin MCP. | Agentul începe cu unealtă app_overview . Setările MCP, agenții și utilizatorii nu se pot schimbă prin MCP. |  |

### `app/templates/settings/parameters.html` — 2

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 2 | TEXT | Parametri \| Setări \| Scan Pret | Parametri \| Setări \| Scan Preț |  |
| 9 | TEXT | Doar un administrator le poate modifica. | Doar un administrator le poate modifică. |  |

### `app/templates/settings/account.html` — 2

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 2 | TEXT | Contul meu \| Setări \| Scan Pret | Contul meu \| Setări \| Scan Preț |  |
| 12 | TEXT | Rol · poate modifica tot · poate lucra, dar nu modifică zonele rezervate adminului | Rol · poate modifică tot · poate lucra, dar nu modifică zonele rezervate adminului |  |

### `app/templates/catalog/brands.html` — 2

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 3 | TEXT | Branduri și categorii \| Scan Pret | Branduri și categorii \| Scan Preț |  |
| 71 | TEXT | auto = calculată din produsele proprii · manual = adăugată de tine | auto = calculată din produsele proprii · manual = adăugată de ține |  |

### `app/services/settings_service.py` — 2

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 48 | PY | Când auditul sursei nu stabilește alta. | Când auditul sursei nu stabilește altă. |  |
| 137 | PY | nu se poate schimba prin MCP. | nu se poate schimbă prin MCP. |  |

### `app/services/guide_service.py` — 2

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 37 | PY | Totul pornește de la surse. Magazinul propriu trebuie marcat „Site propriu”, altfel nu avem cu ce compara. | Totul pornește de la surse. Magazinul propriu trebuie marcat „Site propriu”, altfel nu avem cu ce compară. |  |
| 213 | PY | Nu ai marcat magazinul propriu. Fără el nu avem cu ce compara produsele externe. | Nu ai marcat magazinul propriu. Fără el nu avem cu ce compară produsele externe. |  |

### `app/routes/match_scores.py` — 2

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 76 | PY | name si rule_type obligatorii | name și rule_type obligatorii |  |
| 105 | PY | Regulile sistem nu pot fi sterse | Regulile sistem nu pot fi șterse |  |

### `app/routes/search.py` — 2

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 43 | PY | Produs negasit | Produs negăsit |  |
| 45 | PY | Nu poti asocia un produs cu el insusi | Nu poți asocia un produs cu el înșiși |  |

### `app/templates/base.html` — 1

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 13 | TEXT | Scan Pret | Scan Preț |  |

### `app/templates/settings/web.html` — 1

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 2 | TEXT | Domeniu și server web \| Setări \| Scan Pret | Domeniu și server web \| Setări \| Scan Preț |  |

### `app/templates/settings/integrations.html` — 1

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 2 | TEXT | AI și potrivire \| Setări \| Scan Pret | AI și potrivire \| Setări \| Scan Preț |  |

### `app/templates/settings/index.html` — 1

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 2 | TEXT | Setări \| Scan Pret | Setări \| Scan Preț |  |

### `app/templates/settings/system.html` — 1

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 2 | TEXT | Sistem \| Setări \| Scan Pret | Sistem \| Setări \| Scan Preț |  |

### `app/templates/settings/users.html` — 1

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 2 | TEXT | Utilizatori \| Setări \| Scan Pret | Utilizatori \| Setări \| Scan Preț |  |

### `app/templates/settings/mcp_log.html` — 1

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 2 | TEXT | Jurnal MCP \| Setări \| Scan Pret | Jurnal MCP \| Setări \| Scan Preț |  |

### `app/templates/site_profiles/source.html` — 1

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 2 | TEXT | Profil și optimizare \| Scan Pret | Profil și optimizare \| Scan Preț |  |

### `app/templates/site_profiles/library.html` — 1

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 2 | TEXT | Biblioteca de profiluri \| Scan Pret | Biblioteca de profiluri \| Scan Preț |  |

### `app/templates/layout/footer.html` — 1

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 2 | TEXT | Scan Pret - Flask + SQLite control room | Scan Preț - Flask + SQLite control room |  |

### `app/templates/partials/notifications.html` — 1

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 11 | TEXT | Nu exista notificari. | Nu există notificări. |  |

### `app/templates/catalog/discovery.html` — 1

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 3 | TEXT | Produse propuse \| Scan Pret | Produse propuse \| Scan Preț |  |

### `app/templates/catalog/review.html` — 1

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 3 | TEXT | Revizuire și aprobare \| Scan Pret | Revizuire și aprobare \| Scan Preț |  |

### `app/templates/catalog/sources.html` — 1

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 3 | TEXT | Surse auditate și pagini-țintă \| Scan Pret | Surse auditate și pagini-țintă \| Scan Preț |  |

### `app/templates/products/ai_batch.html` — 1

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 2 | TEXT | AI Batch Processing \| Scan Pret | AI Batch Processing \| Scan Preț |  |

### `app/templates/products/list.html` — 1

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 2 | TEXT | Produse \| Scan Pret | Produse \| Scan Preț |  |

### `app/templates/products/partials/_pagination.html` — 1

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 31 | TEXT | Se incarca mai multe produse... | Se încarcă mai multe produse... |  |

### `app/services/deploy_check_service.py` — 1

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 127 | PY | Activează HTTPS înainte de a conecta agenți din afara rețelei. | Activează HTTPS înainte de a conecta agenți din afară rețelei. |  |

### `app/services/web_scraping_service.py` — 1

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 115 | PY | Timeout dupa | Timeout după |  |

### `app/services/user_admin_service.py` — 1

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 72 | PY | Nu îți poți schimba singur rolul sau dezactiva contul. | Nu îți poți schimbă singur rolul sau dezactiva contul. |  |

### `app/services/matching_service.py` — 1

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 138 | PY | SKU partial: | SKU parțial: |  |

### `app/services/category_path_service.py` — 1

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 25 | PY | pagina principala | pagina principală |  |

### `app/services/notification_service.py` — 1

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 10 | PY | Notificare creata \| level=%s \| title=%s | Notificare creată \| level=%s \| title=%s |  |

### `app/services/csv_export_service.py` — 1

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 13 | PY | Codul intern al competitorului nu exista. | Codul intern al competitorului nu există. |  |

### `app/routes/search_config.py` — 1

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 29 | PY | Configurare salvata. | Configurare salvată. |  |

### `app/services/csv_import_service.py` — 16 ⚠

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 26 | PY | Fisierul CSV nu poate fi citit. | Fișierul CSV nu poate fi citit. | ⚠ |
| 34 | PY | Fisierul CSV trebuie sa fie UTF-8. | Fișierul CSV trebuie să fie UTF-8. | ⚠ |
| 36 | PY | Fisierul CSV este gol. | Fișierul CSV este gol. | ⚠ |
| 40 | PY | Fisierul CSV nu contine un antet. | Fișierul CSV nu conține un antet. | ⚠ |
| 62 | PY | Maparea CSV contine un camp necunoscut. | Maparea CSV conține un câmp necunoscut. | ⚠ |
| 64 | PY | Maparea CSV asociaza acelasi camp de mai multe ori. | Maparea CSV asociază același câmp de mai multe ori. | ⚠ |
| 101 | PY | : SKU sau titlul lipseste | : SKU sau titlul lipsește | ⚠ |
| 107 | PY | : SKU duplicat in fisier | : SKU duplicat în fișier | ⚠ |
| 115 | PY | : pretul nu poate fi negativ | : prețul nu poate fi negativ | ⚠ |
| 119 | PY | : pret invalid | : preț invalid | ⚠ |
| 161 | PY | si inca | și încă | ⚠ |
| 162 | PY | Import anulat; corecteaza CSV-ul: | Import anulat; corectează CSV-ul: | ⚠ |
| 164 | PY | Fisierul CSV nu contine randuri de produs. | Fișierul CSV nu conține rânduri de produs. | ⚠ |
| 177 | PY | Codul intern al competitorului nu exista. Adauga URL-ul din sectiunea Competitori. | Codul intern al competitorului nu există. Adaugă URL-ul din secțiunea Competitori. | ⚠ |
| 191 | PY | Import anulat; exista SKU-uri duplicate in baza de date (linia | Import anulat; există SKU-uri duplicate în baza de date (linia | ⚠ |
| 204 | PY | Alerta pret | Alerta preț | ⚠ |

### `app/routes/scraping.py` — 14 ⚠

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 32 | PY | Eroare interna ( | Eroare internă ( | ⚠ |
| 120 | PY | Configuratie salvata. | Configurație salvată. | ⚠ |
| 401 | PY | se incarca | se încarcă | ⚠ |
| 453 | PY | se incarca | se încarcă | ⚠ |
| 559 | PY | Auto-discover a esuat ( | Auto-discover a eșuat ( | ⚠ |
| 637 | PY | Nu exista URL-uri de procesat. | Nu există URL-uri de procesat. | ⚠ |
| 642 | PY | Job deja in executie. | Job deja în execuție. | ⚠ |
| 653 | PY | Job deja in executie (DB). | Job deja în execuție (DB). | ⚠ |
| 690 | PY | pornit, se initializeaza thread-ul... | pornit, se inițializează thread-ul... | ⚠ |
| 719 | PY | Thread activ, se pregateste contextul aplicatiei... | Thread activ, se pregătește contextul aplicației... | ⚠ |
| 848 | PY | Titlu negasit | Titlu negăsit | ⚠ |
| 876 | PY | \| fara pret (pastrat | \| fără preț (păstrat | ⚠ |
| 878 | PY | \| fara pret | \| fără preț | ⚠ |
| 920 | PY | Exceptie critica: | Excepție critică: | ⚠ |

### `app/services/ai_association_service.py` — 11 ⚠

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 55 | PY | target_competitors trebuie sa fie o lista. | target_competitors trebuie să fie o lista. | ⚠ |
| 57 | PY | Prea multi competitori selectati. | Prea multi competitori selectați. | ⚠ |
| 75 | PY | matched_ids trebuie sa fie o lista. | matched_ids trebuie să fie o lista. | ⚠ |
| 105 | PY | Promptul trebuie sa fie text. | Promptul trebuie să fie text. | ⚠ |
| 172 | PY | AI neconfigurat — adauga API key in Configurare AI | AI neconfigurat — adaugă API key în Configurare AI | ⚠ |
| 179 | PY | Cheia AI nu poate fi folosita; verifica FERNET_KEY si reintrodu cheia daca este necesar. | Cheia AI nu poate fi folosita; verifică FERNET_KEY și reintrodu cheia daca este necesar. | ⚠ |
| 183 | PY | AI neconfigurat — adauga API key in Configurare AI | AI neconfigurat — adaugă API key în Configurare AI | ⚠ |
| 195 | PY | Biblioteca furnizorului AI nu este instalata pe server. | Biblioteca furnizorului AI nu este instalată pe server. | ⚠ |
| 202 | PY | Apelul catre furnizorul AI a esuat. Incearca din nou sau verifica configurarea. | Apelul către furnizorul AI a eșuat. Încearcă din nou sau verifică configurarea. | ⚠ |
| 222 | PY | Nu exista candidati pentru acest produs. | Nu există candidați pentru acest produs. | ⚠ |
| 237 | PY | Raspunsul AI nu a putut fi citit (posibil incomplet). Incearca din nou. | Răspunsul AI nu a putut fi citit (posibil incomplet). Încearcă din nou. | ⚠ |

### `app/models/matching_rule.py` — 10 ⚠

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 8 | PY | SKU normalizat identic =&gt; potrivire sigura | SKU normalizat identic =&gt; potrivire sigură | ⚠ |
| 9 | PY | SKU normalizat (contine) | SKU normalizat (conține) | ⚠ |
| 10 | PY | SKU sursa continut in SKU candidat sau invers | SKU sursa conținut în SKU candidat sau invers | ⚠ |
| 11 | PY | SKU in titlu / descriere | SKU în titlu / descriere | ⚠ |
| 12 | PY | SKU sursa apare in titlul sau descrierea candidatului (bidirectional) | SKU sursa apare în titlul sau descrierea candidatului (bidirectional) | ⚠ |
| 14 | PY | Cod model extras din SKU/titlu exista in candidat | Cod model extras din SKU/titlu există în candidat | ⚠ |
| 17 | PY | Ratio de similaritate text intre titluri &gt;= threshold | Ratio de similaritate text între titluri &gt;= threshold | ⚠ |
| 19 | PY | Bonus aditiv cand brand-ul coincide (se aplica doar daca scor de baza &gt; 0) | Bonus aditiv când brand-ul coincide (se aplică doar daca scor de baza &gt; 0) | ⚠ |
| 20 | PY | Interval pret (bonus) | Interval preț (bonus) | ⚠ |
| 22 | PY | Bonus aditiv daca pretul candidatului este in intervalul +/- X% fata de sursa | Bonus aditiv daca prețul candidatului este în intervalul +/- X% față de sursa | ⚠ |

### `app/services/ai_service.py` — 5 ⚠

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 16 | PY | You are an expert in identifying and matching technical/commercial products. Your task is to analyze a source product and identify… | You are an expert în identifying and matching technical/commercial products. Your task is to analyze a source product and identify… | ⚠ |
| 76 | PY | \| Pret: | \| Preț: | ⚠ |
| 116 | PY | Instaleaza openai: pip install openai | Instalează openai: pip install openai | ⚠ |
| 132 | PY | Instaleaza anthropic: pip install anthropic | Instalează anthropic: pip install anthropic | ⚠ |
| 147 | PY | Instaleaza openai: pip install openai | Instalează openai: pip install openai | ⚠ |

### `app/models/prompt_template.py` — 5 ⚠

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 5 | PY | Esti un expert in identificarea si potrivirea produselor tehnice/comerciale. Sarcina ta este sa analizezi un produs sursa si sa id… | Ești un expert în identificarea și potrivirea produselor tehnice/comerciale. Sarcină ta este să analizezi un produs sursa și să id… | ⚠ |
| 23 | PY | Esti un expert in identificarea produselor tehnice/comerciale (HVAC, climatizare, echipamente). SARCINA: Identifica produsele IDEN… | Ești un expert în identificarea produselor tehnice/comerciale (HVAC, climatizare, echipamente). Sarcină: Identifică produsele IDEN… | ⚠ |
| 81 | PY | Potrivire pe SKU, titlu, brand si specificatii tehnice. | Potrivire pe SKU, titlu, brand și specificații tehnice. | ⚠ |
| 86 | PY | Imbunatatit HVAC | Îmbunătățit HVAC | ⚠ |
| 87 | PY | SKU bidirectional, SKU compus, extragere model tehnic, validare BTU/kW. Recomandat pentru climatizare si echipamente tehnice. | SKU bidirectional, SKU compus, extragere model tehnic, validare BTU/kW. Recomandat pentru climatizare și echipamente tehnice. | ⚠ |

### `app/services/mcp/tools.py` — 4 ⚠

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 414 | PY | Salvează configurarea scanării unei surse. Doar câmpurile trimise se schimbă. Selectorii: CSS sau „jsonld:camp”; categoria goală =… | Salvează configurarea scanării unei surse. Doar câmpurile trimise se schimbă. Selectorii: CSS sau „jsonld:câmp”; categoria goală =… | ⚠ |
| 416 | PY | Chei: sku, title, pret, brand, descriere, categorie | Chei: sku, title, preț, brand, descriere, categorie | ⚠ |
| 573 | PY | Seturi proprii de încercat: [{name, selectors: {title, pret, sku, brand, categorie, descriere}}] | Seturi proprii de încercat: [{name, selectors: {title, preț, sku, brand, categorie, descriere}}] | ⚠ |
| 974 | PY | de revizuit (implicit), propus, posibil existent, sub prag, existent, conflict, aprobat, amanat, respins, exportat, toate | de revizuit (implicit), propus, posibil existent, sub prag, existent, conflict, aprobat, amânat, respins, exportat, toate | ⚠ |

### `app/services/scoring_engine.py` — 3 ⚠

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 94 | PY | SKU sursa in text candidat | SKU sursa în text candidat | ⚠ |
| 101 | PY | SKU candidat in text sursa | SKU candidat în text sursa | ⚠ |
| 149 | PY | Pret ± | Preț ± | ⚠ |

### `app/services/scrape_store_service.py` — 1 ⚠

| Linie | Tip | Text curent | Text propus | ⚠ |
|---:|---|---|---|---|
| 71 | PY | Alerta pret | Alerta preț | ⚠ |
