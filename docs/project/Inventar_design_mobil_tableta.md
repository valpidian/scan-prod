# Inventar — ecrane și tabele pentru designul mobil și tabletă (M0, actualizat la M2)

**Stare:** măsurat din șabloane la 2026-12-22 (analiză statică; nu s-a deschis aplicația în browser).
**Relații:** [Specificație design mobil și tabletă](Specificatie_design_mobil_tableta.md) §6, §7, §10 ·
`tests/test_design_baseline.py` (aceleași numere, ca prag care nu are voie să crească).

## 1. Totaluri

| Măsură | Valoare |
|---|---|
| Șabloane | 59 |
| Tabele `<table>` în HTML | 40 (în plus, 9 sunt generate din șiruri JavaScript și nu apar mai jos) |
| Tabele într-un înveliș care derulează (`.table-responsive` sau `overflow-x`) | 40 |
| **Tabele fără înveliș** | **0** |
| Blocuri `<style>` în șabloane | 7 |
| `style="…"` cu lățime sau grilă | 90 |
| Texte sub 12 px (0,75 rem) în CSS și șabloane | 17 |

## 2. Cum se citește

- **Nivel** = prioritatea din specificație §6 (1 zilnic, 2 frecvent, 3 rar; toate trebuie să meargă pe mobil).
- **Tabele / fără înveliș**: câte tabele are șablonul și câte nu derulează orizontal pe ecran îngust.
- **Coloane**: cel mai lat tabel (număr de `<th>`); peste 6 coloane are nevoie de strategia B (carduri) sau C
  (coloane după prioritate).
- **Stiluri**: blocuri `<style>` / `style` cu lățime sau grilă; se mută treptat în CSS cu jetoane.

## 3.1. Nivel 1 — zilnic, pe mobil

| Șablon | Tabele | Fără înveliș | Coloane | `<style>` | Lățimi în linie | Formulare |
|---|---|---|---|---|---|---|
| `auth/login.html` | 0 | 0 | – | 0 | 0 | 1 |
| `catalog/review.html` | 1 | 0 | 7 | 0 | 1 | 2 |
| `dashboard/index.html` | 0 | 0 | – | 0 | 0 | 0 |
| `layout/sidebar.html` | 0 | 0 | – | 1 | 0 | 0 |
| `layout/topbar.html` | 0 | 0 | – | 0 | 0 | 2 |
| `notifications/list.html` | 0 | 0 | – | 0 | 0 | 1 |
| `partials/guide_bar.html` | 0 | 0 | – | 0 | 0 | 0 |
| `products/detail.html` | 2 | 0 | 6 | 1 | 1 | 0 |
| `scraping/index.html` | 1 | 0 | 7 | 0 | 0 | 0 |

## 3.2. Nivel 2 — frecvent

| Șablon | Tabele | Fără înveliș | Coloane | `<style>` | Lățimi în linie | Formulare |
|---|---|---|---|---|---|---|
| `catalog/discovery.html` | 2 | 0 | 10 | 0 | 0 | 3 |
| `catalog/sources.html` | 2 | 0 | 4 | 0 | 2 | 4 |
| `competitors/detail.html` | 1 | 0 | – | 0 | 1 | 1 |
| `competitors/index.html` | 1 | 0 | 7 | 0 | 1 | 1 |
| `match_scores/review.html` | 1 | 0 | 7 | 0 | 6 | 1 |
| `products/excluded.html` | 1 | 0 | 5 | 0 | 1 | 1 |
| `products/list.html` | 0 | 0 | – | 0 | 0 | 0 |
| `products/partials/_bulk_bar.html` | 0 | 0 | – | 0 | 0 | 0 |
| `products/partials/_filter_bar.html` | 0 | 0 | – | 0 | 0 | 1 |
| `products/partials/_modals.html` | 0 | 0 | – | 0 | 0 | 0 |
| `products/partials/_pagination.html` | 0 | 0 | – | 0 | 0 | 0 |
| `products/partials/_products_table.html` | 1 | 0 | 3 | 0 | 2 | 1 |
| `products/partials/_scripts.html` | 0 | 0 | – | 0 | 0 | 0 |
| `products/partials/_styles.html` | 0 | 0 | – | 1 | 0 | 0 |
| `search/advanced.html` | 1 | 0 | 9 | 0 | 2 | 0 |

## 3.3. Nivel 3 — rar, dar tot pe mobil

| Șablon | Tabele | Fără înveliș | Coloane | `<style>` | Lățimi în linie | Formulare |
|---|---|---|---|---|---|---|
| `ai/config.html` | 0 | 0 | – | 0 | 0 | 1 |
| `ai/queue.html` | 0 | 0 | – | 0 | 0 | 0 |
| `ai/workbench.html` | 2 | 0 | 5 | 0 | 4 | 0 |
| `catalog/brands.html` | 6 | 0 | 6 | 0 | 4 | 9 |
| `cleanup/index.html` | 2 | 0 | 8 | 1 | 7 | 0 |
| `import_export/export.html` | 0 | 0 | – | 0 | 0 | 1 |
| `import_export/import.html` | 0 | 0 | – | 0 | 4 | 1 |
| `import_export/mapping.html` | 2 | 0 | 3 | 1 | 0 | 1 |
| `layout/mobile_bottombar.html` | 0 | 0 | – | 0 | 0 | 0 |
| `layout/mobile_topbar.html` | 0 | 0 | – | 0 | 0 | 1 |
| `match_scores/rules.html` | 1 | 0 | 7 | 0 | 2 | 0 |
| `match_scores/scenario_lab.html` | 2 | 0 | 7 | 0 | 7 | 2 |
| `partials/_macros.html` | 1 | 0 | – | 0 | 0 | 0 |
| `products/ai_batch.html` | 0 | 0 | – | 0 | 0 | 0 |
| `products/partials/ai_batch/_configuration_panel.html` | 1 | 0 | – | 0 | 1 | 0 |
| `products/partials/ai_batch/_results_panel.html` | 1 | 0 | 6 | 0 | 0 | 0 |
| `pwa/offline.html` | 0 | 0 | – | 0 | 0 | 0 |
| `scraping/config.html` | 2 | 0 | 6 | 1 | 22 | 2 |
| `search_config/index.html` | 0 | 0 | – | 1 | 14 | 1 |
| `settings/_layout.html` | 0 | 0 | – | 0 | 0 | 0 |
| `settings/account.html` | 0 | 0 | – | 0 | 0 | 1 |
| `settings/agents.html` | 1 | 0 | 6 | 0 | 2 | 6 |
| `settings/index.html` | 0 | 0 | – | 0 | 0 | 0 |
| `settings/integrations.html` | 0 | 0 | – | 0 | 0 | 0 |
| `settings/mcp_log.html` | 1 | 0 | 7 | 0 | 0 | 2 |
| `settings/parameters.html` | 0 | 0 | – | 0 | 1 | 1 |
| `settings/system.html` | 0 | 0 | – | 0 | 0 | 0 |
| `settings/users.html` | 1 | 0 | 5 | 0 | 3 | 4 |
| `settings/web.html` | 0 | 0 | – | 0 | 0 | 1 |
| `site_profiles/library.html` | 2 | 0 | 6 | 0 | 0 | 1 |
| `site_profiles/source.html` | 1 | 0 | 4 | 0 | 2 | 5 |

## 4. Shell și părți comune

| Șablon | Tabele | Fără înveliș | Coloane | `<style>` | Lățimi în linie | Formulare |
|---|---|---|---|---|---|---|
| `base.html` | 0 | 0 | – | 0 | 0 | 0 |
| `layout/footer.html` | 0 | 0 | – | 0 | 0 | 0 |
| `partials/flash_messages.html` | 0 | 0 | – | 0 | 0 | 0 |
| `partials/notifications.html` | 0 | 0 | – | 0 | 0 | 0 |

## 5. Ce a rămas de făcut

Tabele fără înveliș care derulează orizontal: **niciunul** (cele 8 au fost învelite la M2; pragul din
`tests/test_design_baseline.py` este 0).


Tabele late (peste 6 coloane), candidate pentru `table-cards` la M3–M5 (componenta există din M2: macro
`responsive_table(mode="cards")` sau clasa `table-cards` pe un `<table>` cu `<thead>`):

- `catalog/discovery.html`: 10 coloane
- `catalog/review.html`: 7 coloane
- `cleanup/index.html`: 8 coloane
- `competitors/index.html`: 7 coloane
- `match_scores/review.html`: 7 coloane
- `match_scores/rules.html`: 7 coloane
- `match_scores/scenario_lab.html`: 7 coloane
- `scraping/index.html`: 7 coloane
- `search/advanced.html`: 9 coloane
- `settings/mcp_log.html`: 7 coloane

## 6. Definiția „gata” pentru o pagină adaptată

1. Se folosește doar ce e în `base.html` și `css/tokens.css`; fără `<style>` nou și fără lățimi fixe în `style=`.
2. Fiecare `<table>` are înveliș care derulează, sau macro-ul `responsive_table` (M2).
3. Ținte tactile ≥ 44 px, text ≥ 12 px, câmpuri ≥ 16 px; nicio informație sau acțiune doar la hover.
4. Funcționează la 360, 390, 768, 1024 și 1280 px lățime, fără derulare orizontală a paginii.
5. Testele din `tests/test_design_baseline.py` trec; pragurile nu cresc.
6. Verificarea vizuală pe dispozitiv rămâne `NOT_RUN` până o confirmă proprietarul.
