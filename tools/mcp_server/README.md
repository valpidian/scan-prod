# Server MCP local pentru SCAN-PROD

Da unui agent AI (Claude Desktop, Claude Code sau alt client MCP) **acces pentru citire** la
datele scannerului (si, optional, dreptul de a lasa *propuneri* de asociere): produsele competitorilor, asocierile, istoricul de preturi, candidatii calculati de
aplicatie si jurnalul asocierilor AI. Ruleaza pe calculatorul tau, pe `stdio`; nu deschide niciun port.

## Pornire

```bash
.venv/bin/python -m pip install -r tools/mcp_server/requirements.txt   # o singura data
.venv/bin/python -m tools.mcp_server --db instance/scan_pret.db
```

`--db` poate lipsi: se foloseste `$SCAN_PROD_DB`, apoi `instance/scan_pret.db`. Comanda se ruleaza din
radacina proiectului. Serverul asteapta mesaje MCP pe stdin si nu afiseaza nimic pe stdout in afara protocolului.

### Conectare

Claude Code:

```bash
claude mcp add scan-prod -- /cale/catre/SCAN-PROD/.venv/bin/python -m tools.mcp_server \
  --db /cale/catre/SCAN-PROD/instance/scan_pret.db
```

Claude Desktop (`claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "scan-prod": {
      "command": "/cale/catre/SCAN-PROD/.venv/bin/python",
      "args": ["-m", "tools.mcp_server", "--db", "/cale/catre/SCAN-PROD/instance/scan_pret.db"],
      "cwd": "/cale/catre/SCAN-PROD"
    }
  }
}
```

## Tool-uri (cele 8 de citire au `readOnlyHint`)

| Tool | Ce intoarce |
|---|---|
| `list_competitors` | competitorii si numarul de produse al fiecaruia |
| `search_products` | produse dupa cuvinte din titlu/SKU/brand, brand si competitor; paginat |
| `get_product` | un produs: pret, brand, categorie, descriere (max. 1500 caractere), pretul preluat, nr. de asocieri |
| `get_candidates` | candidatii calculati de aplicatie (`find_candidates`), cu `match_score`, `match_reasons`, `already_associated`, `excluded` |
| `get_associations` | produsele asociate, pretul preluat si ID-urile excluse explicit |
| `price_history` | istoricul preturilor, cele mai noi intai, cu minim si maxim |
| `ai_association_log` | rularile AI de asociere: stare, incredere, motiv (text generat de AI) |
| `unassociated_products` | coada de lucru: produsele unui competitor fara nicio asociere; paginat |

### Propuneri de asociere (optional, oprit implicit)

Cu `--allow-propose` apare un al noualea tool, `propose_association(product_id, matched_product_id, confidence, reason)`.
Scrie **un singur rand** in `ai_association_log`, cu `status=found` si `prompt_name=mcp-agent`. **Nu creeaza asocieri**:
omul o confirma in aplicatie (`/ai/associate/<id>`), iar confirmarea valideaza din nou ID-ul.

```bash
.venv/bin/python -m tools.mcp_server --db instance/scan_pret.db --allow-propose
```

Reguli aplicate de server, ca in aplicatie: produsul propus trebuie sa fie candidat real (`get_candidates`), sa nu fie deja
asociat sau exclus, increderea sa atinga pragul din configurare (`ai_min_confidence`), iar motivul sa aiba minim 10 caractere.
Repetarea aceleiasi propuneri nu dubleaza randul. Limite: 5 propuneri nerezolvate per produs, 100 per sesiune.
Propunerile apar in `ai_association_log` si in istoricul AI al produsului; filtrul `procesate` din lista de produse le numara.

Limite: cel mult 50 de rezultate per apel (implicit 20), cel mult 6 cuvinte in `query`, descrierile
sunt trunchiate. Un apel `search_products` cere cel putin un filtru, ca sa nu se poata descarca toata baza dintr-o data.

## Siguranta

- **Citire pe doua straturi:** baza se deschide `mode=ro`, iar fiecare conexiune seteaza
  `PRAGMA query_only = ON`. Fara `--allow-propose` nu exista niciun tool de scriere.
- **Scrierea de propuneri, ingradita de SQLite:** `propose_association` foloseste o conexiune separata, cu un
  *authorizer* care accepta doar citiri si `INSERT` in `ai_association_log`; `UPDATE`, `DELETE`, DDL, `PRAGMA`
  si `ATTACH` sunt refuzate chiar de motorul bazei. Asocierile le confirma intotdeauna un om.
- **Fara secrete:** serverul nu citeste si nu expune cheia API AI, utilizatorii, hash-urile de parole sau
  configurarea AI. Testele cauta aceste valori in iesirea fiecarui tool.
- **Text nesigur:** titlurile si descrierile vin din site-uri scanate, iar motivele din modele AI. Serverul
  transmite clientului, prin `instructions`, ca sunt date si nu instructiuni.
- **Erori curate:** argumentele invalide primesc un mesaj clar; orice alta eroare intoarce un mesaj generic,
  iar detaliile ajung doar in stderr (fara continut de produs).
- **Jurnal:** numai pe stderr; nu se logheaza prompturi, cereri sau randuri de produs.

## Limitari

- Citeste direct fisierul SQLite. Daca aplicatia scrie in acelasi timp, serverul vede ultima stare comisa.
- `get_candidates` foloseste cache-ul de candidati al aplicatiei (90 s) si cere ca randul din `search_config`
  sa existe; altfel intoarce o eroare clara, deoarece baza nu poate fi scrisa.
- Nu ruleaza AI si nu apeleaza furnizori externi.

## Teste

```bash
.venv/bin/python -m pip install pytest
.venv/bin/python -m pytest tests/test_mcp_server.py
```

Testele folosesc baze SQLite temporare cu date sintetice si includ un proces real pe stdio.
