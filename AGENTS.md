# Reguli de lucru — SCAN-PROD

## Standard și domeniu

- Citește acest fișier și `docs/project/Profil_adoptare_CAPINA.md` înainte de orice modificare.
- Sursa standardului CAPINA este submodulul `docs/capina-software-engineering-standard`, fixat la commitul consemnat în profil. Nu modifica standardul din submodul pentru a adapta proiectul.
- Adoptarea locală curentă este limitată la standardele 04 și 05 și la regulile de validare relevante din 08. Restul standardelor rămân în așteptare până la o decizie locală.
- Profilul separă deciziile confirmate de informațiile încă necunoscute. Nu promova valori `PENDING` la decizii fără dovadă sau aprobare.

## Implementare

- Păstrează aplicația ca monolit Flask modular: rutele gestionează HTTP, serviciile aplică logica de business, modelele dețin persistența.
- Nu schimba permisiunile `admin`/`operator`, contractele externe, formatul datelor sau comportamentul de import fără a documenta compatibilitatea și testele relevante.
- Secretele nu intră în cod, Git, loguri, fixture-uri sau exporturi. Cheile API trebuie protejate cu `FERNET_KEY`; nu accepta sau returna plaintext ca fallback.
- Parolele se verifică prin hash adaptiv; orice tranziție de format păstrează verificarea hashurilor istorice până la rehash la autentificare.
- Importurile și migrările păstrează datele existente, raportează erorile și nu fac modificări distructive implicite.
- Nu loga rânduri CSV, credențiale, prompturi cu date de produs sau corpuri de cerere. Loghează identificatori minimali și coduri de eroare.

## Verificare și operare

- Folosește teste cu date sintetice și baze temporare/in-memory. Nu interoga sau modifica `instance/scan_pret.db` pentru verificări.
- Pentru schimbări de date, verifică migrările pe o bază temporară și păstrează downgrade-ul neexecutat până la revizuirea efectului.
- Notează comenzile, versiunile, revizia și rezultatele efectiv obținute în profil sau raportul incrementului. Marchează explicit `NOT_RUN`, `BLOCKED` ori `DEFERRED`.
- Nu instala dependențe, nu accesa servicii externe și nu executa deploy, migrare pe date reale, commit sau push fără o cerere explicită.
- `docs/capina-software-engineering-standard` este un repository separat, montat ca submodul. Pentru commiturile obișnuite SCAN-PROD, nu modifica și nu include submodulul, gitlink-ul lui sau `.gitmodules`; dacă apare ca schimbat, lasă-l în afara staging-ului. Actualizează referința submodulului numai la cererea explicită a utilizatorului. Modificările standardului se fac și se publică separat, în repository-ul CAPINA.
- La final raportează ce s-a schimbat, ce s-a verificat și ce a rămas în așteptare; nu declara conformitate pentru domenii neadoptate sau neverificate.
