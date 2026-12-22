# Profil de adoptare — CAPINA Software Engineering Standard

**Proiect:** Scan Prod (`valpidian/scan-prod`)  
**Decizie:** ACCEPTED pentru domeniul primei etape; adoptare generală: PARTIAL  
**Aprobare:** instrucțiunea explicită a proprietarului din 2026-12-22, pentru profil local și securitatea/integritatea datelor  
**Standard:** CAPINA Software Engineering Standard 0.3.0, submodul la commit `5bcf1363`  
**Implementare:** PARTIAL; incrementul inițial de securitate/integritate este implementat local
**Verificare:** T1 PASS și migrare T2 PASS pe baze SQLite temporare; fără verificare pe DB reală

## Misiune și domeniu

- **Scop:** importă și extrage date publice despre produse concurente, normalizează și caută produse, asistă potrivirea și exportă rezultate.
- **Utilizatori:** operatorii aplicației; numărul, rolurile și responsabilul operațional necesită confirmare.
- **Date deținute:** catalogul local și istoricul de prețuri sunt date operaționale ale aplicației; URL-urile și prețurile provin din sursele configurate. Proprietatea juridică, temeiul colectării și retenția necesită confirmare.
- **Date sensibile:** nume de utilizator și hashuri de parole; chei API AI configurate de operator; loguri de acces și activitate. Baza de date reală nu a fost inspectată pentru această adoptare.
- **Non-obiective:** publicarea automată, schimbarea rolurilor/permisiunilor, schimbarea furnizorilor AI și migrarea datelor reale nu sunt autorizate de această decizie.

## Tehnologii și medii

| Domeniu | Fapt observat / decizie locală |
|---|---|
| Limbaj și runtime | Python; mediul local observat este 3.12.3, iar `.env.example` indică și un runtime 3.13. Versiunea țintă certificată este `PENDING`. |
| Framework | Flask 3.0.3, Flask-SQLAlchemy 3.1.1, Flask-WTF, Flask-Migrate/Alembic; versiunile sunt definite în `requirements.txt`. |
| Persistență | SQLite implicit în `instance/scan_pret.db`; URL-ul DB se configurează prin mediu. Compatibilitatea PostgreSQL nu este confirmată. |
| UI și integrări | Jinja, CSS și JavaScript; import/export CSV; scraping HTTP; OpenAI, Anthropic și DeepSeek opționale. |
| Hosting și OS | Există scripturi locale Windows și Linux; mediile de staging/producție, hostingul și proprietarii lor sunt `PENDING`. |
| Secrete | `SECRET_KEY`, `FERNET_KEY` și credențialele bootstrap sunt variabile de mediu. Nu se includ valorile în raport. La verificarea read-only, `FERNET_KEY` lipsea din `.env`; a fost aprobat fail-closed pentru cheile AI. |
| Backup și observabilitate | Loguri rotative și audit local existente. Politica de backup, criptarea backupului și proba de restore sunt `PENDING`. |

## Arhitectură și date

- Stil: monolit Flask modular, cu blueprint-uri în `app/features`, logică în `app/services`, entități în `app/models` și interfață în `app/templates`/`app/static`.
- Migrarea schemei este versionată cu Alembic. `ALLOW_RUNTIME_SCHEMA_CHANGES` este dezactivat implicit; verificările acestei etape folosesc baze temporare, nu baza reală.
- Identitatea produsului este cheia locală; `cod_competitor` identifică sursa, iar SKU este identificator extern în contextul competitorului. Unicitatea globală SKU și politica de reconciliere sunt `PENDING`.
- `price_history` trebuie să păstreze sursa și timpul capturii. Unitățile, fusul orar, retenția și politica de deduplicare sunt `PENDING`.
- Exporturile includ numai datele funcționale; secretele nu se exportă. Inventarul complet de entități, relații, clasificări și retenție este `PENDING`.

## Aplicabilitate și excepții

| Referință CAPINA | Stare locală | Motiv / acțiune |
|---|---|---|
| 04 — Inventar, autoritate și semantică date | APPLICABLE / PARTIAL | Modelul datelor și comportamentul de import necesită inventar și verificări. |
| 04 — Integritate, tranzacții și migrare | APPLICABLE / VERIFIED (increment) | Importul atomic și FK-ul `price_history` au teste; migrarea și respingerea rândurilor orfane au fost verificate pe SQLite temporar. DB-ul real rămâne neatins. |
| 04 — Portabilitate și export | APPLICABLE / PENDING | Exportul CSV există; round-trip versionat și manifestul de export nu sunt încă stabilite. |
| 05 — Clasificare și protecția secretelor | APPLICABLE / IMPLEMENTED; activare operațională PENDING | Cheile API folosesc Fernet fără fallback plaintext; testele acoperă lipsa cheii, criptarea și cheile vechi imposibil de decriptat. `FERNET_KEY` trebuie configurat manual, iar cheile existente nu au fost inspectate. |
| 05 — Autentificare și autorizare | APPLICABLE / PARTIAL | Există login, CSRF și roluri. Matricea de drepturi pe acțiune așteaptă decizia proprietarului; această etapă nu lărgește accesul. |
| 05 — Threat model, fișiere și loguri | APPLICABLE / VERIFIED (increment) | Importul CSV și redirect-urile au teste; logurile de acces nu includ query string-ul și nu au încredere implicită în `X-Forwarded-For`. Revizuirea completă a threat modelului rămâne deschisă. |
| 08 — T1/T2 pentru schimbări de securitate și date | APPLICABLE / T1 PASS, T2 PASS | 7 teste `unittest` trec pe SQLite în memorie; migrarea FK trece și refuză rândurile orfane pe baze SQLite temporare. T3–T5 rămân `NOT_RUN` până la definirea mediilor și gate-urilor. |
| 01–03, 06–07, 09 | PENDING | Nu sunt adoptate integral în prima etapă; se decide aplicabilitatea separat. |

Nu se declară conformitate generală. Nu există excepții aprobate pentru stocarea plaintext, autorizarea insuficient definită sau testarea lipsă.

## Git, permisiuni și operare

- Sursa locală de lucru este repository-ul `valpidian/scan-prod`, branch-ul `main`; submodulul CAPINA este o referință fixată în repository.
- Commit/push, CI, acces la producție, instalări și migrări pe date reale necesită aprobare separată.
- Nu se citesc sau modifică bazele reale, fișiere `.env`, loguri ori încărcări pentru testare. Datele de test sunt sintetice.
- Proprietarul legal, responsabilul de operare, politica de backup/restore, mediile și cerințele de retenție sunt `PENDING`.

## Planul primei etape și evidențe

1. Adoptarea profilului local și a regulilor de lucru — COMPLET.
2. Eliminarea fallback-urilor nesigure pentru parola, cheia de sesiune și cheia AI, păstrând tranzițiile compatibile unde pot fi demonstrate — IMPLEMENTAT; testele izolate trec.
3. Întărirea importului CSV și a integrității datelor fără a atinge DB-ul real — IMPLEMENTAT; migrarea și verificările folosesc numai baze temporare.
4. Verificări T1/T2 izolate — PASS pentru acoperirea acestui increment; limitările operaționale rămân deschise.

Evidențe curente: surse inspectate local la revizia `e860326`; Python local `3.12.3`; submodul CAPINA `5bcf1363`. `python -m unittest tests.test_security_data -v`: 7 teste trecute. Upgrade-ul FK și cazul de date orfane au fost verificate cu Alembic pe baze SQLite temporare. `py_compile` a trecut pentru fișierele Python modificate. Diagnosticele Pylance au arătat avertizări/tipuri existente în jurul SQLAlchemy dinamic și avertizarea deprecation pentru `datetime.utcnow`; nu au fost tratate ca dovezi de defect fără verificări suplimentare. Testele au emis avertizarea Flask-Limiter pentru backend-ul local in-memory; backend-ul și configurația de rate-limit în producție rămân de evaluat. Nu s-au rulat migrări pe baza reală sau teste de integrare cu servicii externe.
