# Publicarea SCAN-PROD pe un server web cu domeniu

Ghid pentru mutarea aplicației de pe serverul local (http://192.168.1.133:5055) pe un server web cu domeniu propriu, de ex. `https://scan.domeniu.ro`. Fișierele gata făcute sunt în `deploy/`.

## 1. Ce s-a pregătit în aplicație

| Ce | Unde | Rol |
|---|---|---|
| Adresa publică (domeniul) | Setări → **Domeniu și server web** (`/settings/web`), sau `PUBLIC_URL` în `.env` | Apare în comanda de conectare MCP (`https://domeniu/mcp`) și în pagina Sistem. Setarea din aplicație are prioritate față de `.env`. |
| Proxy de încredere | `TRUSTED_PROXY_HOPS` în `.env` | Cu nginx în față: `1`. Aplicația citește atunci IP-ul real și `https` din antetele `X-Forwarded-*`. Cu `0`, antetele sunt ignorate, ca un client să nu-și poată falsifica IP-ul. |
| Verificarea publicării | `/settings/web` | Listă cu ce e în regulă și ce lipsește: domeniu, https, proxy, cookie Secure, DEBUG, server de dezvoltare, schema bazei, MCP. |
| Punct de intrare pentru gunicorn | `wsgi.py` | `gunicorn wsgi:app` |
| Verificare de sănătate | `GET /healthz` | Fără login; `{"status":"ok"}` sau 503 dacă baza nu răspunde. Pentru monitorizare. |
| Limită MCP | `/mcp` | 600 de cereri pe minut. |

Serverul MCP folosește aceeași adresă ca aplicația. Pe domeniu devine `https://scan.domeniu.ro/mcp`. Lista de IP-uri permise și verificarea `Origin` funcționează corect în spatele nginx doar cu `TRUSTED_PROXY_HOPS=1`.

## 2. Ce îți trebuie

- Un server Linux (Ubuntu/Debian) cu Python 3.11+, nginx și certbot.
- Un domeniu sau subdomeniu, cu înregistrare DNS `A` spre IP-ul serverului.
- Porturi deschise doar 80 și 443 (plus SSH). Portul 5055 rămâne doar pe `127.0.0.1`.

## 3. Instalare, pas cu pas

```bash
# utilizator dedicat și dosarul aplicației
sudo adduser --system --group --home /opt/scan-prod scanprod
sudo -u scanprod git clone https://github.com/valpidian/scan-prod.git /opt/scan-prod
cd /opt/scan-prod

# mediul Python
sudo -u scanprod python3 -m venv .venv
sudo -u scanprod .venv/bin/pip install -r requirements.txt -r deploy/requirements-server.txt

# configurarea
sudo -u scanprod cp deploy/env.production.example .env
sudo chmod 600 .env
```

Completează `.env` pe server, nu îl pune în Git:

- `SECRET_KEY`: `python3 -c "import secrets; print(secrets.token_hex(32))"`.
- `FERNET_KEY`: `.venv/bin/python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. Dacă aduci baza de pe serverul local, folosește **aceeași** cheie ca acolo, altfel cheile API salvate criptat nu se mai pot citi.
- `PUBLIC_URL=https://scan.domeniu.ro`, `TRUSTED_PROXY_HOPS=1`, `SESSION_COOKIE_SECURE=true`, `DEBUG=false`, `ALLOW_RUNTIME_SCHEMA_CHANGES=false`.

### Baza de date

Variantă A: bază nouă.

```bash
sudo -u scanprod mkdir -p instance logs uploads
sudo -u scanprod env FLASK_APP=wsgi.py .venv/bin/flask db upgrade
```

Pentru primul administrator, pune temporar în `.env` `BOOTSTRAP_ADMIN_ENABLED=true`, `ADMIN_USERNAME`, `ADMIN_PASSWORD` (cel puțin 8 caractere). Pornește aplicația o dată, apoi pune `BOOTSTRAP_ADMIN_ENABLED=false` și șterge parola din `.env`.

Variantă B: aduci baza de pe serverul local.

1. Oprește aplicația locală, copiază `instance/scan_pret.db` în `/opt/scan-prod/instance/`.
2. Fă o copie: `cp instance/scan_pret.db instance/scan_pret.db.inainte-de-upgrade`.
3. `sudo -u scanprod env FLASK_APP=wsgi.py .venv/bin/flask db upgrade`. Migrările sunt aditive și sar peste tabelele care există deja.
4. **Schimbă parola contului `admin`** (local e o parolă simplă) din Setări → Contul meu, imediat după prima autentificare.

### Serviciul și nginx

```bash
sudo cp deploy/scan-prod.service.example /etc/systemd/system/scan-prod.service
sudo systemctl daemon-reload && sudo systemctl enable --now scan-prod
curl -s http://127.0.0.1:5055/healthz        # {"status":"ok"}

sudo cp deploy/nginx-scan-prod.conf.example /etc/nginx/sites-available/scan-prod
# înlocuiește scan.domeniu.ro cu domeniul tău în fișier
sudo ln -s /etc/nginx/sites-available/scan-prod /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d scan.domeniu.ro
```

**Un singur worker gunicorn.** Joburile de scanare și descoperire, starea lor și limitarea cererilor stau în memoria procesului. Cu mai mulți workeri, o pagină ar vedea alt proces decât cel care rulează jobul. Paralelismul vine din fire (`--threads 16`). Nu mări `--workers`.

## 4. După pornire

1. Deschide `https://scan.domeniu.ro`, autentifică-te ca admin.
2. Setări → **Domeniu și server web**: verifică lista. Toate rândurile ar trebui să fie „ok”. Poți scrie domeniul și aici; are prioritate față de `PUBLIC_URL`.
3. Setări → **Agenți AI (MCP)**: pornește serverul MCP, completează lista de IP-uri permise (IP-urile de unde rulează agenții), creează agenții. Comanda afișată folosește deja domeniul:

   ```bash
   claude mcp add --transport http scan-prod https://scan.domeniu.ro/mcp --header "Authorization: Bearer <token>"
   ```

4. Monitorizare: verifică periodic `https://scan.domeniu.ro/healthz`.

### Configurația activă CyberPanel/OpenLiteSpeed

Instanța publicată pe dedicat folosește `scan.smo-manager.ro`. CyberPanel păstrează vhost-ul și certificatul, iar OpenLiteSpeed face proxy către Gunicorn pe `127.0.0.1:5055`. Serviciul rulează ca utilizatorul de sistem `scanprod`, cu un singur worker și 16 fire.

- DNS pentru `scan.smo-manager.ro` și `www.scan.smo-manager.ro` indică IP-ul dedicat; certificatul Let's Encrypt acoperă ambele nume.
- Vhost-ul redirecționează HTTP la HTTPS și `www` la domeniul principal.
- `.env` este în `/opt/scan-prod/.env`, cu permisiuni `600`; baza SQLite este `/opt/scan-prod/instance/scan_pret.db`.
- Aplicația folosește SQLite. Nu este necesară o bază MariaDB pentru această instalare.
- La reconfigurare, folosește `cyberpanel issueSSL --domainName scan.smo-manager.ro` și apoi `/usr/local/lsws/bin/lswsctrl reload`.
- Proxy-ul este un `context /` de tip `proxy` spre `scan_prod_backend` (același model ca la `spv.smo-manager.ro`), cu anteturile `Strict-Transport-Security`, `X-Content-Type-Options`, `X-Frame-Options` și `Referrer-Policy` în `extraHeaders`. Regulile de rescriere fac doar redirecționările HTTPS și `www`. Înainte de reîncărcare: `/usr/local/lsws/bin/openlitespeed -t`.
- Permisiuni: dosarele aplicației `750`, baza și `.env` `600`, logurile `640`; serviciul are `UMask=0027` (`/etc/systemd/system/scan-prod.service.d/umask.conf`), ca alte conturi de pe server să nu citească datele.

## 5. Securitate pe internet

- MCP dă acces la toate funcțiile aplicației. Pe un domeniu public lasă-l oprit până ai nevoie de el, setează lista de IP-uri permise și dă fiecărui agent doar domeniul de acțiune necesar (citire / operare / complet).
- Tokenurile agenților și parola admin nu se trimit pe canale nesecurizate. Un token compromis se regenerează din pagina agentului.
- `/settings/web` se poate citi doar de admin; prin MCP domeniul nu se poate schimba.
- Fără https, cookie-ul de sesiune și tokenurile MCP circulă necriptat: pagina de verificare marchează asta ca problemă.

## 6. Copii de siguranță

SQLite: o copie consistentă cu aplicația pornită:

```bash
sudo systemctl start scan-prod-backup.service
sudo systemctl list-timers scan-prod-backup.timer
```

Instalare: copiază `deploy/scan-prod-backup.service.example` și `deploy/scan-prod-backup.timer.example` în `/etc/systemd/system/` (fără `.example`), creează întâi dosarul cu `install -d -m 700 -o scanprod -g scanprod /opt/scan-prod/backup` (serviciul poate scrie doar acolo și nu pornește dacă dosarul lipsește), apoi `systemctl daemon-reload && systemctl enable --now scan-prod-backup.timer`.

Unit-ul `deploy/scan-prod-backup.timer.example` pornește zilnic `deploy/backup_sqlite.py`. Scriptul păstrează șapte zile de copii SQLite și `.env` în `/opt/scan-prod/backup`, cu permisiuni restrictive. Fără copia `.env` și `FERNET_KEY`, cheile API salvate nu se pot decripta.

## 7. Actualizare la o versiune nouă

```bash
cd /opt/scan-prod
sudo -u scanprod git pull
sudo -u scanprod .venv/bin/pip install -r requirements.txt -r deploy/requirements-server.txt
sqlite3 instance/scan_pret.db ".backup 'instance/scan_pret-inainte.db'"
sudo -u scanprod env FLASK_APP=wsgi.py .venv/bin/flask db upgrade
sudo systemctl restart scan-prod
```

Joburile în curs se opresc la repornire; pornește-le din nou după actualizare.

## 8. Verificarea instanței CyberPanel

- La 2026-12-22, `https://scan.smo-manager.ro/healthz` răspunde `{"status":"ok"}`; DNS public rezolvă la IP-ul dedicat, TLS este valid, HTTP redirecționează la HTTPS, iar `www` redirecționează la domeniul principal.
- Baza publicată a trecut `PRAGMA integrity_check`, nu are încălcări de chei străine și este la revizia Alembic `f5b8c2d6e413`.
- Migrarea a păstrat 7 competitori și 5.975 de produse. Cheia AI existentă a fost recriptată pentru producție cu o cheie Fernet nouă; baza locală nu a fost modificată.
- Codul publicat este cel din commit-ul care urmează după `c7f281b` pe `main` (toate modificările locale de la publicare).
- Suita `unittest` a trecut local pe același cod (241 de teste). Pe server s-a verificat serviciul live și baza, read-only.
- Backup zilnic activ din 2026-12-22 (timer `scan-prod-backup.timer`, 03:15 UTC); prima copie a fost creată și verificată cu `integrity_check`.
- Verificat prin proxy: autentificarea (CSRF cu verificarea Referer pe HTTPS), IP-ul real al vizitatorului în jurnal, anteturile de securitate.
- Un DNS care a întrebat de nume înainte de crearea înregistrării păstrează răspunsul „inexistent” până la o oră (TTL negativ 3600 s din SOA). Între timp: `ipconfig /flushdns` (ca administrator), alt DNS (1.1.1.1 / 8.8.8.8) sau `chrome://net-internals/#dns` → Clear host cache.
