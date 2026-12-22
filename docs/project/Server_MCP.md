# Zona Setări și serverul MCP al aplicației

Prin serverul MCP, un agent AI (Claude Code, Claude Desktop sau alt client MCP) lucrează în SCAN-PROD la fel ca un
administrator. Poate adăuga site-uri și popula URL-uri. Poate găsi și testa selectorii. Pornește scanări, citește
rezultatele și ajustează configurarea până extragerea iese corectă. Mai departe compară produsele, verifică
brandurile și categoriile, conduce descoperirea și decide asupra candidaților.

Mai există și `tools/mcp_server/`, un server separat care rulează local pe `stdio`, doar pentru citire, direct pe
fișierul bazei. Serverul descris aici face parte din aplicație: rulează în procesul Flask și se configurează din
zona Setări → Agenți AI (MCP).

## 1. Zona Setări

Se deschide din **rotița** din bara de sus, din meniul utilizatorului (dreapta sus) sau din butonul **Setări** din
meniul din stânga. Are navigație proprie pe secțiuni:

| Secțiune | Cine o vede | Ce conține |
|---|---|---|
| Prezentare | toți | starea MCP, numărul de agenți, contul curent, accesul la secțiuni |
| Contul meu | toți | datele contului, schimbarea parolei (minimum 8 caractere) |
| Utilizatori | admin | conturi, rol admin/operator, activare/dezactivare, setarea parolei, utilizator nou |
| Agenți AI (MCP) | admin | serverul MCP (activare, IP-uri, origini), agenții, tokenurile, drepturile, conectarea, uneltele |
| Domeniu și server web | admin | adresa publică (domeniul), cum vede aplicația cererea (proxy, IP, https), verificarea publicării |
| Parametri aplicație | toți (modifică admin) | pragurile descoperirii, ale catalogului și ale candidaților |
| AI și potrivire | toți | trimiteri la configurarea AI, prompturi, sensibilitatea căutării, regulile de potrivire, scanare |
| Jurnal MCP | admin | ultimele 200 de apeluri, filtrabile după agent și erori |
| Sistem | toți | adresa publică, adresa serverului, baza de date, versiunea schemei (bază vs. cod), numărători |

Reguli la utilizatori: nimeni nu își schimbă singur rolul și nu își dezactivează singur contul. Rămâne mereu cel
puțin un admin activ. Utilizatorul de serviciu `mcp-agent` nu apare în listă. Rolurile au aceleași drepturi ca
înainte: nu s-a schimbat ce poate face un admin sau un operator.

## 2. Agenți AI: adăugare și conectare

1. Deschide **Setări → Agenți AI (MCP)**, bifează „Server MCP activ” și salvează.
2. La **Adaugă un agent AI** completezi un nume, alegi drepturile și, opțional, o descriere.
3. Tokenul apare **o singură dată**. În bază rămân doar hash-ul SHA-256 și primele caractere, ca să-l poți
   recunoaște.
4. Conectează clientul. Pagina agenților afișează comanda cu adresa corectă: domeniul din Setări → Domeniu și
   server web, apoi `PUBLIC_URL` din `.env`, apoi adresa cu care e deschisă pagina. Local:
   `http://192.168.1.133:5055/mcp`; pe serverul web: `https://scan.domeniu.ro/mcp`.

```bash
claude mcp add --transport http scan-prod https://scan.domeniu.ro/mcp \
  --header "Authorization: Bearer <token>"
```

```json
{"mcpServers": {"scan-prod": {"type": "http", "url": "https://scan.domeniu.ro/mcp",
  "headers": {"Authorization": "Bearer <token>"}}}}
```

Pe serverul web, aplicația stă în spatele nginx (`TRUSTED_PROXY_HOPS=1`): lista de IP-uri permise se aplică pe IP-ul
real al agentului, din `X-Forwarded-For`. Fără proxy declarat, antetul e ignorat și nu poate fi falsificat.
Publicarea completă: `Publicare_server_web.md`.

Fiecare agent are tokenul și drepturile lui. Din listă poți face, pentru fiecare agent:

- schimbi drepturile;
- îl oprești sau îl pornești;
- generezi un token nou (cel vechi nu mai funcționează);
- îl ștergi (jurnalul lui rămâne).

Lista arată și ultima folosire, cu data și IP-ul. Acțiunile unui agent apar în aplicație ca `mcp:<nume>`, de
exemplu la „auditat de” sau „decis de”.

## 3. Securitate

| Control | Cum funcționează |
|---|---|
| Activare | `mcp.enabled` e oprit implicit. Cât timp e oprit, `/mcp` răspunde 404 oricărui agent. |
| Token | Antetul `Authorization: Bearer`. Agentul se caută după hash-ul tokenului; un agent oprit sau șters primește 401. |
| IP-uri | `mcp.allowed_ips` primește IP-uri și rețele (`192.168.1.0/24`). Gol înseamnă orice IP care are token. Altfel: 403. |
| Origine | O cerere cu antet `Origin` trece doar dacă originea e în `mcp.allowed_origins` (protecție la DNS rebinding). |
| Drepturi | Fiecare agent are drepturile lui, vezi tabelul de mai jos. Uneltele peste nivelul agentului nu apar în `tools/list` și sunt refuzate. |
| Utilizator | Cererile interne rulează ca `mcp-agent` (rol admin). Parola lui e aleatoare și nu e cunoscută, deci nu se poate autentifica în interfață. |
| Auto-protecție | Prin MCP nu se pot schimba setările MCP, agenții, utilizatorii sau parolele: zona `/settings` e doar de citit, iar `/mcp`, `/auth/` și `/static/` sunt blocate pentru `app_request`. |
| Jurnal | `mcp_calls` păstrează agentul, metoda, unealta, rezultatul, durata și IP-ul. **Argumentele nu se salvează.** Se păstrează cel mult ~5000 de rânduri. |
| CSRF | `/mcp` e scutit de CSRF, pentru că se autentifică prin token. Cererile interne trimit tokenul CSRF al aplicației. |

Drepturile:

| Nivel | Ce permite |
|---|---|
| `citire` | Doar interogări, plus `app_request` cu GET. |
| `operare` | Și modificări: surse, selectori, scanări, asocieri, catalog, audit, descoperire, decizii, setări (în afara celor MCP). |
| `complet` | Și ștergeri, plus `app_request` cu orice metodă pe orice rută. Practic, orice buton din interfață. Implicit. |

Uneltele marcate „web” (`openWorldHint`) fac cereri spre site-uri externe. `run_ai_association` apelează și
furnizorul AI configurat, ceea ce costă.

## 4. Protocol

- **Transport:** Streamable HTTP, doar POST pe `/mcp`. Răspunsurile sunt JSON simplu, fără SSE și fără sesiuni.
  GET și DELETE întorc 405.
- **JSON-RPC 2.0:** `initialize`, `notifications/*` (răspunsul e 202), `ping`, `tools/list`, `tools/call`.
  Sunt acceptate și loturile (cel mult 50 de mesaje).
- **Versiuni:** 2025-06-18, 2025-03-26 și 2024-11-05. O versiune necunoscută primește 2025-06-18.
- **Rezultate:** JSON ca text, plus `structuredContent`. Peste 200.000 de caractere textul se trunchiază: cere mai
  puțin, cu `limit` și `offset`.
- **Erori de unealtă** (argumente greșite, stare nepermisă, HTTP ≥ 400 pe o rută) vin cu `isError: true` și un
  mesaj, ca agentul să se poată corecta. **Erori de protocol** vin cu codurile JSON-RPC: -32600, -32601, -32602,
  -32700.
- **Implementare fără dependențe noi:** `app/services/mcp/` (`protocol.py`, `tools.py`, `access.py`,
  `internal.py`) și `app/routes/mcp.py`.

## 5. Uneltele, pe fluxul aplicației

| Faza / pas | Unelte |
|---|---|
| Stare generală | `app_overview` (start), `list_routes`, `app_request`, `get_settings`, `update_settings` |
| 1 · Surse | `list_sources`, `get_source`, `add_source`, `update_source` |
| 2 · Scanare: populare | `import_sitemap_urls`, `discover_category_urls`, `add_scraping_urls`, `list_scraping_urls` |
| 2 · Scanare: selectori | `diagnose_product_url`, `auto_discover_selectors`, `test_scrape_url` (fără salvare), `save_scraping_config` |
| 2 · Scanare: profiluri și optimizare | `detect_site_platform`, `evaluate_selectors`, `optimize_selectors`, `apply_site_profile`, `save_site_profile`, `list_site_profiles`, `delete_site_profile` (vezi `Profiluri_de_site.md`) |
| 2 · Scanare: rulare | `start_scraping_job`, `scraping_job_status`, `stop_scraping_job`, `reset_scraping_urls` |
| 5 · Rezultate scanare | `source_quality`, `brand_statistics`, `search_products` (cu `missing=price/brand/category`), `get_product`, `update_product`, `delete_products` |
| 6–9 · Comparare | `association_candidates`, `run_match_scores`, `decide_match_scores`, `confirm_association`, `get_associations`, `take_associated_price`, `run_ai_association` |
| 10 · Branduri și categorii | `catalog_overview`, `catalog_rebuild`, `catalog_add_brand`, `catalog_set_alias`, `catalog_link_alias`, `catalog_merge_brands`, `catalog_set_pair`, `catalog_add_pair`, `apply_source_brands` |
| 11 · Audit și pagini-țintă | `sources_audit_overview`, `record_audit`, `add_target_page`, `set_target_page_active`, `delete_target_page` |
| 12 · Descoperire | `discovery_overview`, `start_discovery`, `stop_discovery`, `consolidate_candidates` |
| 13 · Revizuire | `list_candidates`, `decide_candidates` |

Pentru orice altceva (import CSV, curățare, prompturi, reguli de potrivire, configurarea AI) agentul folosește
`list_routes` și `app_request`.

**Bucla recomandată pentru o scanare bună:** `add_source` → `import_sitemap_urls` → `auto_discover_selectors`
pe 2–3 URL-uri → `test_scrape_url` până când titlul, prețul, brandul (`brand_sursa`) și categoria ies corect →
`save_scraping_config` → `start_scraping_job` → `scraping_job_status` → `source_quality` și
`search_products missing=…` → corectezi selectorii → `reset_scraping_urls which=suspicious` → repornești
scanarea.

## 6. Parametrii aplicației

Setările sunt perechi cheie–valoare în `app_settings`. O cheie lipsă din tabel înseamnă valoarea implicită, așa
că aplicația funcționează și înainte de migrare.

| Cheie | Implicit | Folosită de |
|---|---|---|
| `discovery.usage_min` | 2 | uzanța minimă N (pașii 11–13) |
| `discovery.default_delay` | 1.0 s | pauza dintre cereri, dacă auditul nu stabilește alta |
| `discovery.default_max_requests` | 300 | volumul pe site și rulare, dacă auditul nu stabilește altul |
| `discovery.max_listing_pages` | 20 | paginile de paginare urmate pe o pagină-țintă |
| `catalog.alias_propose_min` | 0.92 | similaritatea minimă pentru un alias propus |
| `catalog.title_proposal_min` | 3 | câte titluri proprii trebuie să conțină un brand propus |
| `candidates.title_similarity_min` | 0.72 | gruparea K3 (cod de model + titlu) |
| `candidates.match_review` | 0.60 | scorul minim pentru „posibil existent” |

Modificările cer rol de admin. Prefixele `/settings/utilizatori`, `/settings/agenti`, `/settings/parametri` și
`/settings/jurnal` sunt în `ADMIN_PATH_PREFIXES`, iar rutele lor au și `role_required("admin")`. `/settings/cont`
rămâne deschis oricărui utilizator autentificat.

Cod:

- rutele: `app/routes/settings.py`;
- logica: `app/services/settings_service.py`, `app/services/user_admin_service.py` și `app/services/mcp/`;
- șabloanele: `app/templates/settings/`.

Migrarea este `e3a7f0c4d915` (`app_settings`, `mcp_agents`, `mcp_calls`). Testele sunt în `tests/test_mcp.py`.
