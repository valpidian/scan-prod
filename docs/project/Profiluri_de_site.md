# Biblioteca de profiluri de site și optimizarea selectorilor

Pentru scanare (faza 1, pasul 2), selectorii buni se găsesc mai repede și cu mai puține greșeli dacă se știe pe
ce platformă rulează magazinul. Selectorii candidați se verifică pe pagini reale ale sursei, nu pe o singură
pagină. Un set care merge se refolosește pe alte site-uri.

Unde se găsește: pe pagina de scanare a unei surse, butonul **Profil și optimizare** (`/site-profiles/sursa/<cod>`),
și **Biblioteca de profiluri** (`/site-profiles/`, legată și din Setări → AI și potrivire).

## 1. Recunoașterea platformei

Se citesc prima pagină a sursei și o pagină de produs. Indiciile vin din:

- HTML (căile `wp-content/plugins/woocommerce`, `cdn.shopify.com`, `data-mage-init`...);
- `meta generator`, antetele HTTP (`x-shopify-*`, `x-magento-*`, `powered-by`) și numele cookie-urilor.

Platforme cunoscute: WooCommerce, PrestaShop, Magento/OpenMage, Shopify, OpenCart, Gomag, MerchantPro. Se
notează și ce date structurate are pagina: JSON-LD Product, breadcrumb, microdata, OpenGraph produs.

Sitemap-urile se caută în `robots.txt` (`Sitemap:`) și pe căile tipice platformei. Se păstrează doar cele care
răspund cu XML. Rezultatul se salvează pe sursă, în `source_platforms`.

## 2. Evaluarea pe pagini reale

Se descarcă **o singură dată** un eșantion de pagini de produs, implicit 5 și cel mult 20. Se iau întâi URL-urile
deja scanate, alese stabil, ca evaluările să fie comparabile. Între cereri se folosește pauza din configurarea
sursei. Pe aceleași pagini se aplică:

- configurarea actuală;
- datele structurate (`jsonld:*`; brandul și categoria automat);
- profilul platformei recunoscute;
- profilurile salvate (întâi cele de aceeași platformă, cel mult 5);
- opțional, propunerea automată (`auto_discover_selectors`, o cerere în plus);
- opțional, seturi proprii (agentul AI își poate trimite variantele).

Fiecare set primește, pe fiecare câmp, un **scor** egal cu proporția paginilor cu valoare validă:

| Câmp | Valoarea e validă dacă |
|---|---|
| Titlu | are 3–300 de caractere |
| Preț | e un număr mai mare ca 0 |
| SKU | are 1–120 de caractere |
| Descriere | are cel puțin 20 de caractere |
| Brand, categorie | nu e goală |

Pentru brand se aplică regulile de la B1, deci numele site-ului nu trece drept brand.

Pentru titlu, preț, SKU și descriere, **aceeași valoare pe toate paginile** (cel puțin 3) înmulțește scorul cu
0,2. Așa se prinde selectorul care ia titlul site-ului sau pragul de transport gratuit în loc de câmpul
produsului.

**Recomandarea** ia, pe fiecare câmp, setul cu scorul cel mai mare. La egalitate rămâne selectorul actual. Se
aplică doar câmpurile bifate. Implicit sunt bifate cele unde recomandarea e mai bună decât selectorul actual.
Nimic nu se salvează până nu aplici.

## 3. Profiluri

- **Aplicare:** se aleg selectorii unei platforme sau ai unui profil salvat. Filtrul de URL al profilului se pune
  doar dacă sursa nu are unul.
- **Salvare:** configurarea actuală a sursei se salvează în `site_profiles` cu nume, platformă, filtru de URL și
  scorurile din ultima evaluare.
- Selectorii platformelor sunt un **punct de plecare**, neverificați pe site-urile reale ale proprietarului. De aceea
  aplicarea e urmată de evaluare.

## 4. Pentru agenții AI (MCP)

Bucla recomandată:

1. `detect_site_platform`;
2. `evaluate_selectors` (eventual cu `extra_sets` propuși de agent);
3. `optimize_selectors` (aplică doar îmbunătățirile);
4. `test_scrape_url`, apoi `start_scraping_job`, `source_quality`;
5. `save_site_profile` pentru refolosire.

Alte unelte: `list_site_profiles`, `apply_site_profile`, `delete_site_profile` (doar cu drepturi „complet”).

## 5. Cod și verificare

- Logica: `app/services/site_profile_service.py`. Evaluarea (`evaluate_sets`) nu face cereri.
- Parsarea paginii e o funcție pură, `parse_product_html` în `web_scraping_service.py`. Scanarea obișnuită o
  folosește neschimbată.
- Rute: `app/routes/site_profiles.py`, prefix `/site-profiles` (modificări: admin).
- Ecrane: `app/templates/site_profiles/`.
- Migrare: `f5b8c2d6e413`.
- Teste: `tests/test_site_profiles.py`, cu pagini sintetice și descărcare simulată.
- Neverificat: pe site-uri reale (`NOT_RUN`).
