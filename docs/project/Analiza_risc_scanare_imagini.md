# Analiză de risc: scanarea doar a imaginilor (2026-12-25)

Scop: ce poate influența sau strica scanarea de imagini pe serverul dedicat și ce nu era discutat până acum.

## Ce atinge scanarea de imagini
- Citește doar paginile produselor deja scanate (`ScrapingUrl` cu stare `scraped`, produs legat, fără `image_url`).
- Scrie un singur câmp: `competitor_products.image_url`, doar unde era gol.
- Nu atinge prețul, titlul, istoricul de preț, starea URL-urilor, `imported_at`, alertele sau brandurile.
- Notifică la final și lasă un rând în `scraping_jobs` cu `mode = images` și în `scraping_logs`.

## Verificat
| Subiect | Constatare |
|---|---|
| Ritm față de site-urile țintă | același ca la scanarea normală: `delay` din config (1 s CMP001/CMP007, 2 s CMP008), randomizat 0,5–1,5×, un singur fir per sursă |
| Siguranță la blocaj | oprire după `MAX_CONSECUTIVE_ERRORS` erori consecutive (404/410 nu contează) |
| Suprascriere | nu se suprascrie nicio imagine existentă (interogarea ia doar `image_url` gol) |
| Date fără valoare | `data:`, `javascript:`, `blob:` sunt respinse; nu se descarcă imaginea, se salvează doar adresa |
| Resurse server | 85 GB liberi, RAM disponibil ~5,4 GB, încărcare 0,6; firul rulează separat de cele 16 fire ale gunicorn |
| SQLite | câte 2 scrieri mici pe URL (imagine + jurnal), ca la scanarea normală |
| Copie de rezervă zilnică | 03:28 UTC, `backup_sqlite.py`, nu oprește serviciul |
| Sănătatea surselor | `source_health` considera ultimul job de orice fel „ultima scanare”; acum ignoră joburile `images` |
| `imported_at` | neschimbat, deci „date vechi” nu e ascuns artificial de scanarea de imagini |

## Neacoperit / de știut
1. **Repornirea serviciului omoară jobul** (firul e în proces). La pornire, joburile `running` rămase sunt marcate `error`. Nu se repornește serviciul cât timp rulează o scanare. Se reia ulterior, fiindcă se procesează doar produsele încă fără imagine.
2. **`respect_robots` nu e aplicat** de scanare (nici cea normală, nici cea de imagini): câmpul se salvează, dar nu e citit. CMP008 îl are bifat. Nu e o regresie nouă, dar setarea induce în eroare.
3. **Imagini generice**: dacă o pagină nu are imagine de produs, se poate prelua `og:image` al site-ului (logo). Nu există filtru de substituenți. De aceea se rulează întâi o sursă pilot și se verifică dacă aceeași adresă apare la multe produse.
4. **Produse fără pagină**: cele importate din CSV (fără `ScrapingUrl`) nu pot primi imagine din această scanare.
5. **Termeni/legal**: se salvează doar adresa imaginii (nu fișierul). Afișarea ei din site-ul concurentului (hotlink) depinde de acel site; dacă se schimbă adresa, miniatura dispare.
6. **IP-ul serverului** e partajat cu celelalte servicii de pe dedicat: un blocaj al unui site concurent afectează doar accesul la acel site.
7. **Unealta MCP** `start_scraping_job` nu avea parametrul `mode`; a fost adăugat (opțional, compatibil înapoi: fără parametru comportamentul e neschimbat).
8. **CMP009** (~40.000 URL-uri, ~17–33 h) rămâne doar la cerere explicită; sursele mici se fac primele.

## Plan de rulare
1. Pilot pe CMP001 (propriul site, 562 produse): după primele ~20 de URL-uri se verifică adresele salvate (distincte, nu logo).
2. Dacă e corect, se lasă să termine; apoi CMP007 (concurent, 247 produse).
3. CMP008 (propriu, 17 produse) doar după ce se decide cum tratăm `respect_robots`.
4. CMP002, CMP004, CMP005, CMP009: doar la cerere.
5. Oprire imediată prin `stop_scraping_job` dacă apare un indiciu de blocaj sau imagini greșite.

## Rezultate pilot (2026-12-26)
- **CMP001**: site-ul servește „Bot Verification” către IP-ul serverului; scanarea oprită după 7 pagini, nimic salvat. Acum o astfel de pagină e raportată ca eroare („Verificare anti-bot…”) și scanarea se oprește de siguranță, nu mai apare „fără imagine”.
- **CMP007**: selector `imagine` = `img[src*="/nagykep/"]`; 207 imagini din 247 pagini, 206 adrese distincte (max. 2 produse cu aceeași), 0 erori. Cele 40 fără imagine sunt, după adrese, pagini de categorie.
- Patch urcat: detectarea paginii anti-bot în `web_scraping_service.py` (se aplică și scanării normale: aceeași stare „error”, mesaj mai clar).
