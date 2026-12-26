import re
import time
import json
import random
import requests
from bs4 import BeautifulSoup
from datetime import datetime
from urllib.parse import urljoin

from app.utils.normalizers import normalize_price
from app.services.brand_resolution_service import resolve_brand
from app.services.category_path_service import breadcrumb_from_items, resolve_category
from app.utils.helpers import normalize_text
from app.services.product_fields_service import (
    currency_from_text, normalize_availability, normalize_currency, normalize_unit, specs_from_html,
    specs_from_structured, unit_from_price_text,
)

_USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36 Edg/123.0.0.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 Firefox/125.0",
]

_BASE_HEADERS = {
    "Accept-Language": "ro-RO,ro;q=0.9,en;q=0.8",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    # Nu include "br" — requests nu are Brotli nativ si returneaza bytes comprimate nedecodati
    "Accept-Encoding": "gzip, deflate",
    "Connection": "keep-alive",
}


def _make_headers(user_agent=None):
    ua = user_agent or random.choice(_USER_AGENTS)
    return {**_BASE_HEADERS, "User-Agent": ua}


def make_session(user_agent=None, base_url=None, block_resources=False):
    """Session requests cu headers browser-like complete.
    Refoloseste conexiunile TCP si pastreaza cookie-urile intre requesturi.

    block_resources=True: adauga header Accept restrictiv care semnaleaza
    serverului ca dorim doar HTML (nu imagini/CSS/JS). Nu blocheaza efectiv
    download-ul la nivel de TCP (pentru asta ar fi nevoie de Playwright),
    dar elimina URL-urile de resurse din coada de scraping si reduce
    traficul de erori 404 pentru fisierele media."""
    from urllib.parse import urlparse
    ua = user_agent or random.choice(_USER_AGENTS)
    # Intotdeauna browser-like — */* e necesar pentru Cloudflare/bot detection.
    # "block_resources" nu se refera la Accept header (care nu blocheaza oricum
    # imaginile separate), ci la filtrarea URL-urilor media din coada de scraping.
    accept = "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8"
    # Nu setam Accept-Encoding explicit: requests/urllib3 il seteaza automat
    # cu "gzip, deflate" (encoding-uri pe care le poate decoda). Daca specificam
    # "br" (Brotli) fara pachetul brotli instalat, serverul returneaza raspuns
    # comprimat Brotli pe care requests nu il poate decoda → resp.text e bytes
    # comprimate → BeautifulSoup nu gaseste nimic.
    headers = {
        "User-Agent": ua,
        "Accept": accept,
        "Accept-Language": "ro-RO,ro;q=0.9,en;q=0.8",
        "Connection": "keep-alive",
        "Upgrade-Insecure-Requests": "1",
        "Cache-Control": "max-age=0",
    }
    if base_url:
        parsed = urlparse(base_url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        headers["Referer"] = origin + "/"
    s = requests.Session()
    s.headers.update(headers)
    return s


def _get(url, timeout=15, user_agent=None, session=None):
    if session:
        resp = session.get(url, timeout=timeout, allow_redirects=True)
    else:
        resp = requests.get(url, headers=_make_headers(user_agent), timeout=timeout, allow_redirects=True)
    resp.raise_for_status()
    return resp


BOT_CHALLENGE_ERROR = "Verificare anti-bot: site-ul nu a returnat pagina produsului (acces blocat pentru acest IP)"
_BOT_CHALLENGE_TITLES = ("bot verification", "just a moment", "attention required", "verify you are human",
                         "access denied", "are you a robot", "captcha")


def _is_bot_challenge(resp):
    """Pagina de verificare a unui site (nu produsul): titlu de tip „Bot Verification”, pagină scurtă."""
    try:
        text = resp.text
    except Exception:  # noqa: BLE001
        return False
    if not isinstance(text, str) or len(text) > 30000:
        return False
    match = re.search(r"<title[^>]*>(.*?)</title>", text[:5000], re.I | re.S)
    title = match.group(1).strip().lower() if match else ""
    return any(marker in title for marker in _BOT_CHALLENGE_TITLES)


def _get_with_retry(url, timeout=15, max_retries=2, retry_delay=5.0, user_agent=None, session=None):
    """Fetch cu retry automat la erori 429/5xx. Returneaza (resp, duration_ms, error)."""
    last_error = None
    for attempt in range(max_retries + 1):
        t0 = time.time()
        try:
            if session:
                resp = session.get(url, timeout=timeout, allow_redirects=True)
            else:
                resp = requests.get(
                    url, headers=_make_headers(user_agent),
                    timeout=timeout, allow_redirects=True
                )
            duration_ms = int((time.time() - t0) * 1000)
            if resp.status_code == 429:
                wait = retry_delay * (attempt + 1)
                last_error = f"HTTP 429 Too Many Requests (retry {attempt+1}/{max_retries}, wait {wait:.0f}s)"
                if attempt < max_retries:
                    time.sleep(wait)
                    continue
                return None, duration_ms, last_error
            if resp.status_code >= 500:
                last_error = f"HTTP {resp.status_code} (retry {attempt+1}/{max_retries})"
                if attempt < max_retries:
                    time.sleep(retry_delay)
                    continue
                return None, duration_ms, last_error
            if resp.status_code in (404, 410):  # pagină dispărută: a doua cerere nu schimbă nimic
                return None, duration_ms, f"{resp.status_code} Pagina nu mai există"
            resp.raise_for_status()
            if _is_bot_challenge(resp):
                return None, duration_ms, BOT_CHALLENGE_ERROR
            return resp, duration_ms, None
        except requests.exceptions.Timeout:
            duration_ms = int((time.time() - t0) * 1000)
            last_error = f"Timeout dupa {timeout}s (retry {attempt+1}/{max_retries})"
            if attempt < max_retries:
                time.sleep(retry_delay)
        except Exception as exc:
            duration_ms = int((time.time() - t0) * 1000)
            last_error = str(exc)
            if attempt < max_retries:
                time.sleep(retry_delay)
    return None, duration_ms, last_error


def _sleep_delay(delay, randomize=True):
    if delay <= 0:
        return
    if randomize:
        actual = delay * random.uniform(0.5, 1.5)
    else:
        actual = delay
    time.sleep(actual)


_MEDIA_EXTENSIONS = frozenset([
    # Imagini
    ".jpg", ".jpeg", ".jfif", ".pjpeg", ".pjp",
    ".png", ".gif", ".webp", ".svg", ".svgz",
    ".ico", ".bmp", ".tiff", ".tif", ".avif",
    ".heic", ".heif", ".raw", ".cr2", ".nef", ".dng",
    # Documente
    ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
    ".odt", ".ods", ".odp", ".rtf", ".txt",
    # Arhive
    ".zip", ".rar", ".7z", ".gz", ".tar", ".bz2", ".xz", ".zst",
    # Video
    ".mp4", ".avi", ".mov", ".wmv", ".mkv", ".flv", ".webm",
    ".m4v", ".mpg", ".mpeg", ".3gp", ".ogv",
    # Audio
    ".mp3", ".ogg", ".wav", ".flac", ".aac", ".m4a", ".wma", ".opus",
    # Scripturi / stiluri
    ".css", ".js", ".ts", ".jsx", ".tsx", ".map", ".min",
    # Fonturi
    ".woff", ".woff2", ".ttf", ".eot", ".otf",
    # Executabile / date binare
    ".exe", ".dll", ".so", ".dmg", ".deb", ".rpm", ".apk",
    ".iso", ".img",
])


def _is_page_url(url):
    """Returneaza True doar pentru URL-uri de pagini HTML (nu imagini/media/scripturi)."""
    from urllib.parse import urlparse
    path = urlparse(url).path.lower()
    last_segment = path.rsplit("/", 1)[-1]
    if "." in last_segment:
        ext = "." + last_segment.rsplit(".", 1)[-1].split("?")[0]
        return ext not in _MEDIA_EXTENSIONS
    return True


def fetch_sitemap_urls(sitemap_url, url_filter=None, timeout=15):
    """Extrage URL-uri dintr-un sitemap XML (inclusiv sitemap index).
    Filtreaza automat URL-uri de imagini/media (image:loc si extensii media)."""
    from urllib.parse import urlparse
    try:
        resp = _get(sitemap_url, timeout=timeout)
    except Exception as exc:
        # Shopify poate returna 400 pe sitemap_products_*.xml;
        # fallback robust pe sitemap index.
        lower_url = (sitemap_url or "").lower()
        if "sitemap_products_" in lower_url and ".xml" in lower_url:
            parsed = urlparse(sitemap_url)
            fallback = f"{parsed.scheme}://{parsed.netloc}/sitemap.xml"
            resp = _get(fallback, timeout=timeout)
        else:
            raise exc
    soup = BeautifulSoup(resp.content, "xml")

    sitemaps = soup.find_all("sitemap")
    if sitemaps:
        urls = []
        for sm in sitemaps:
            loc = sm.find("loc")
            if loc:
                urls.extend(fetch_sitemap_urls(loc.text.strip(), url_filter, timeout))
        return urls

    # find_all("loc") cu lxml xml preia si <image:loc> — pastram doar <loc> directe
    locs = []
    for tag in soup.find_all("loc"):
        # Excludem tagurile care sunt copii ai <image:*> sau <video:*>
        parent = tag.parent
        if parent and parent.name and ":" in parent.name:
            continue
        url = tag.text.strip()
        if _is_page_url(url):
            locs.append(url)

    if url_filter:
        pattern = re.compile(url_filter, re.IGNORECASE)
        locs = [u for u in locs if pattern.search(u)]
    return locs


def collect_urls(sources, url_filter=None):
    seen = set()
    result = []
    for src in sources:
        src_type = src.get("type", "url")
        src_url = src.get("url", "").strip()
        if not src_url:
            continue
        if src_type == "sitemap":
            for u in fetch_sitemap_urls(src_url, url_filter):
                if u not in seen:
                    seen.add(u)
                    result.append(u)
        else:
            if src_url not in seen:
                seen.add(src_url)
                result.append(src_url)
    return result


def discover_category_product_urls(
    category_url,
    url_filter=None,
    max_pages=120,
    timeout=15,
    user_agent=None,
    session=None,
):
    """Crawl simplu de categorie/subcategorie si extragere URL-uri de produs.
    Strategia combina:
    1) semnale Schema.org/JSON-LD Product;
    2) euristici pe URL/atribute/clase;
    3) parcurgere BFS pe acelasi domeniu.
    """
    from urllib.parse import urljoin, urlparse

    if not category_url:
        return {"visited": 0, "candidates": 0, "product_urls": [], "errors": ["category_url lipsa"]}

    base_host = urlparse(category_url).netloc.lower()
    http_session = session or make_session(user_agent=user_agent, base_url=category_url, block_resources=True)
    queue = [category_url]
    visited = set()
    product_urls = set()
    candidate_pages = set()
    errors = []

    product_hints = (
        "/produs", "/product", "/p/", "/item/", "/shop/", "/catalog/product", "/products/"
    )
    category_hints = (
        "/categorie", "/category", "/catalog", "/shop", "/collections", "/produse", "/products"
    )
    deny_parts = ("#","javascript:","mailto:","tel:")

    def _meta_content(soup, key, attr="property"):
        tag = soup.find("meta", attrs={attr: key})
        if not tag:
            return ""
        return (tag.get("content") or "").strip().lower()

    def _is_product_by_meta(soup):
        og_type = _meta_content(soup, "og:type", "property")
        if og_type in {"product", "og:product"} or og_type.startswith("product"):
            return True
        # fallback-uri utile pe magazine diferite
        product_meta_keys = [
            ("property", "product:price:amount"),
            ("property", "product:retailer_item_id"),
            ("property", "product:item_id"),
            ("property", "product:brand"),
            ("name", "sku"),
        ]
        for attr_name, key in product_meta_keys:
            if _meta_content(soup, key, attr_name):
                return True
        return False

    def is_same_host(u):
        return urlparse(u).netloc.lower() == base_host

    def normalize(u):
        try:
            p = urlparse(u)
            return f"{p.scheme}://{p.netloc}{p.path}".rstrip("/")
        except Exception:
            return u

    while queue and len(visited) < max_pages:
        current = queue.pop(0)
        current = normalize(current)
        if current in visited:
            continue
        visited.add(current)

        try:
            resp, _, err = _get_with_retry(
                current, timeout=timeout, max_retries=1, retry_delay=1.5, user_agent=user_agent, session=http_session
            )
            if err or resp is None:
                errors.append(f"{current}: {err or 'no response'}")
                continue
            soup = BeautifulSoup(resp.text, "html.parser")
            structured = _extract_structured(resp.text, current) or {}
            is_product_page = _is_product_by_meta(soup) or bool(structured.get("sku"))
            if is_product_page:
                product_urls.add(current)

            for a in soup.select("a[href]"):
                href = (a.get("href") or "").strip()
                if not href or any(href.lower().startswith(x) for x in deny_parts):
                    continue
                full = normalize(urljoin(current, href))
                if not full.startswith("http") or not is_same_host(full) or not _is_page_url(full):
                    continue
                low = full.lower()
                txt = (a.get_text(" ", strip=True) or "").lower()
                cls = " ".join(a.get("class", [])).lower()

                is_product = (
                    any(h in low for h in product_hints)
                    or "add-to-cart" in cls
                    or "product" in cls
                    or "sku" in txt
                )
                is_category = any(h in low for h in category_hints) or "category" in cls or "categorie" in cls

                if url_filter:
                    try:
                        if re.search(url_filter, full, flags=re.IGNORECASE):
                            is_product = True
                    except re.error:
                        pass

                if is_product:
                    product_urls.add(full)
                elif is_category and full not in visited and full not in queue:
                    queue.append(full)
                    candidate_pages.add(full)

            # paginare categorie
            for nxt in soup.select("a[rel='next'], a.next, .pagination a[href]"):
                href = (nxt.get("href") or "").strip()
                if not href:
                    continue
                full = normalize(urljoin(current, href))
                if full.startswith("http") and is_same_host(full) and _is_page_url(full):
                    if full not in visited and full not in queue:
                        queue.append(full)
                        candidate_pages.add(full)

        except Exception as exc:
            errors.append(f"{current}: {exc}")

    product_list = sorted(product_urls)
    return {
        "visited": len(visited),
        "candidates": len(candidate_pages),
        "product_urls": product_list,
        "errors": errors[:25],
    }


def diagnose_product_metadata(url, timeout=15, user_agent=None, session=None):
    """Diagnostic rapid pentru identificarea unei pagini de produs prin metadata."""
    if not url:
        return {"ok": False, "error": "URL lipsa"}
    http_session = session or make_session(user_agent=user_agent, base_url=url, block_resources=True)
    resp, duration_ms, err = _get_with_retry(
        url, timeout=timeout, max_retries=1, retry_delay=1.5, user_agent=user_agent, session=http_session
    )
    if err or resp is None:
        return {"ok": False, "error": err or "no response", "duration_ms": duration_ms}

    soup = BeautifulSoup(resp.text, "html.parser")
    structured = _extract_structured(resp.text, url) or {}

    def _meta(prop=None, name=None):
        tag = None
        if prop:
            tag = soup.find("meta", attrs={"property": prop})
        elif name:
            tag = soup.find("meta", attrs={"name": name})
        if not tag:
            return ""
        return (tag.get("content") or "").strip()

    og_type = _meta(prop="og:type")
    product_signals = {
        "og_type": og_type,
        "product_price_amount": _meta(prop="product:price:amount"),
        "product_retailer_item_id": _meta(prop="product:retailer_item_id"),
        "product_item_id": _meta(prop="product:item_id"),
        "product_brand": _meta(prop="product:brand"),
        "meta_sku": _meta(name="sku"),
        "structured_sku": str(structured.get("sku") or ""),
        "structured_title": str(structured.get("title") or ""),
    }
    is_product = (
        og_type.lower().startswith("product")
        or bool(product_signals["product_price_amount"])
        or bool(product_signals["product_retailer_item_id"])
        or bool(product_signals["product_item_id"])
        or bool(product_signals["meta_sku"])
        or bool(product_signals["structured_sku"])
    )
    return {
        "ok": True,
        "url": url,
        "is_product": is_product,
        "signals": product_signals,
        "duration_ms": duration_ms,
    }


def discover_category_product_urls_v2(
    category_url,
    url_filter=None,
    max_pages=200,
    max_links=5000,
    timeout=15,
    user_agent=None,
    session=None,
    progress_callback=None,
):
    """Crawl pe 2 faze:
    1) colecteaza toate linkurile interne (deduplicat);
    2) verifica fiecare link pentru semnale metadata de produs.
    """
    from urllib.parse import urljoin, urlparse

    if not category_url:
        return {"visited_pages": 0, "all_links_count": 0, "checked_links": 0, "product_urls": [], "errors": ["category_url lipsa"]}

    base_host = urlparse(category_url).netloc.lower()
    http_session = session or make_session(user_agent=user_agent, base_url=category_url, block_resources=True)

    # Faza 1: colectare linkuri
    queue = [category_url]
    visited_pages = set()
    all_links = set()
    errors = []
    deny_prefix = ("#", "javascript:", "mailto:", "tel:")

    def _norm(u):
        p = urlparse(u)
        return f"{p.scheme}://{p.netloc}{p.path}".rstrip("/")

    while queue and len(visited_pages) < max_pages and len(all_links) < max_links:
        current = _norm(queue.pop(0))
        if current in visited_pages:
            continue
        visited_pages.add(current)
        try:
            resp, _, err = _get_with_retry(
                current, timeout=timeout, max_retries=1, retry_delay=1.0, user_agent=user_agent, session=http_session
            )
            if err or resp is None:
                errors.append(f"{current}: {err or 'no response'}")
                continue
            soup = BeautifulSoup(resp.text, "html.parser")
            for a in soup.select("a[href]"):
                href = (a.get("href") or "").strip()
                if not href or any(href.lower().startswith(x) for x in deny_prefix):
                    continue
                full = _norm(urljoin(current, href))
                parsed = urlparse(full)
                if parsed.netloc.lower() != base_host:
                    continue
                if not full.startswith("http") or not _is_page_url(full):
                    continue
                all_links.add(full)
                if full not in visited_pages and full not in queue and len(queue) < max_links:
                    queue.append(full)
        except Exception as exc:
            errors.append(f"{current}: {exc}")
        if progress_callback:
            try:
                progress_callback({
                    "phase": "collect_links",
                    "visited_pages": len(visited_pages),
                    "queued_pages": len(queue),
                    "all_links_count": len(all_links),
                    "checked_links": 0,
                    "product_hits": 0,
                })
            except Exception:
                pass

    # Faza 2: validare metadata produs
    product_urls = []
    checked = 0
    for link in sorted(all_links):
        checked += 1
        diag = diagnose_product_metadata(
            link,
            timeout=timeout,
            user_agent=user_agent,
            session=http_session,
        )
        if not diag.get("ok"):
            continue
        is_product = diag.get("is_product", False)
        if url_filter:
            try:
                is_product = is_product or bool(re.search(url_filter, link, flags=re.IGNORECASE))
            except re.error:
                pass
        if is_product:
            product_urls.append(link)
        if progress_callback and (checked % 20 == 0 or checked == len(all_links)):
            try:
                progress_callback({
                    "phase": "validate_metadata",
                    "visited_pages": len(visited_pages),
                    "queued_pages": len(queue),
                    "all_links_count": len(all_links),
                    "checked_links": checked,
                    "product_hits": len(product_urls),
                })
            except Exception:
                pass

    return {
        "visited_pages": len(visited_pages),
        "all_links_count": len(all_links),
        "checked_links": checked,
        "product_urls": sorted(set(product_urls)),
        "errors": errors[:50],
    }


def _extract(soup, selector, structured=None):
    if not selector:
        return None
    if isinstance(selector, str) and selector.startswith("jsonld:"):
        key = selector.split(":", 1)[1].strip().lower()
        return (structured or {}).get(key)
    el = soup.select_one(selector)
    if not el:
        return None
    # data-price-amount = valoarea numerica curata pe site-uri Magento/OpenMage.
    # HTML-ul afisat contine formatare cu <sup> (ex: 2.489<sup>99</sup>Lei) care
    # rupe get_text() in "2.48999Lei" → interpretare gresita de price_parser.
    dpa = el.get("data-price-amount")
    if dpa:
        return dpa.strip()
    text = el.get_text(strip=True)
    if text:
        return text
    for attr in ("content", "value", "datetime", "alt", "title"):
        val = el.get(attr)
        if val:
            return str(val).strip()
    return None


_IMAGE_ATTRS = ("data-zoom-image", "data-large-image", "data-full-url", "data-src", "data-lazy-src",
                "data-original", "src", "content", "href")


def _clean_image_url(value, base_url):
    """Adresă http(s) absolută, sau None (data:, goală, fără schemă recunoscută)."""
    if not value or not isinstance(value, str):
        return None
    value = value.strip().split(" ")[0]
    if not value or value.lower().startswith(("data:", "javascript:", "blob:")):
        return None
    absolute = urljoin(base_url or "", value)
    if not absolute.lower().startswith(("http://", "https://")):
        return None
    return absolute[:2000]


def _image_from_structured(value, base_url):
    """`image` din JSON-LD/microdata: text, listă sau ImageObject (`url`/`contentUrl`)."""
    if isinstance(value, (list, tuple)):
        for entry in value:
            found = _image_from_structured(entry, base_url)
            if found:
                return found
        return None
    if isinstance(value, dict):
        return _clean_image_url(value.get("url") or value.get("contentUrl") or value.get("@id"), base_url)
    return _clean_image_url(str(value), base_url) if value else None


def _image_from_element(el, base_url):
    """Adresa imaginii dintr-un element: <img>/<source>/<meta>/<a> sau prima <img> dinăuntru."""
    if el is None:
        return None
    if el.name not in ("img", "source", "meta", "a", "link"):
        inner = el.select_one("img, source")
        if inner is not None:
            el = inner
    for attr in _IMAGE_ATTRS:
        found = _clean_image_url(el.get(attr), base_url)
        if found:
            return found
    srcset = el.get("srcset") or el.get("data-srcset")
    if srcset:
        return _clean_image_url(srcset.split(",")[0].strip().split(" ")[0], base_url)
    return None


def _extract_image(soup, selector, structured, base_url):
    """Imaginea produsului: selectorul configurat (opțional), apoi JSON-LD/OpenGraph, apoi meta-etichete.

    Un selector care nu dă rezultat nu blochează câmpul: se încearcă automat metadatele paginii.
    """
    if selector and isinstance(selector, str):
        if selector.startswith("jsonld:"):
            found = (structured or {}).get("imagine")
            if found:
                return found
        else:
            try:
                found = _image_from_element(soup.select_one(selector), base_url)
            except Exception:
                found = None
            if found:
                return found
    found = (structured or {}).get("imagine")
    if found:
        return found
    for meta in ("meta[property='og:image']", "meta[property='og:image:secure_url']",
                 "meta[name='twitter:image']", "meta[itemprop='image']", "link[rel='image_src']"):
        found = _image_from_element(soup.select_one(meta), base_url)
        if found:
            return found
    return None


def _clean_meta_content(value):
    if value is None:
        return ""
    if not isinstance(value, str):
        value = str(value)
    return re.sub(r"\s+", " ", value).strip()


def _is_valid_meta_value(field, content):
    if not content or content in {".", "-", "|"}:
        return False
    if field == "title":
        return len(content) <= 300
    if field == "descriere":
        return len(content) >= 10
    if field == "pret":
        from price_parser import Price
        return bool(Price.fromstring(content).amount)
    return True


def _response_debug(resp, requested_url):
    if not resp:
        return {
            "requested_url": requested_url,
            "final_url": None,
            "status_code": None,
            "content_type": None,
            "redirects": [],
        }
    redirects = []
    for hop in getattr(resp, "history", []) or []:
        redirects.append({
            "status_code": hop.status_code,
            "url": hop.url,
            "location": hop.headers.get("Location"),
        })
    return {
        "requested_url": requested_url,
        "final_url": getattr(resp, "url", None),
        "status_code": getattr(resp, "status_code", None),
        "content_type": resp.headers.get("Content-Type"),
        "redirects": redirects,
    }


def _meta_entry(field, prop_name, meta_selector, content, accepted, reason):
    preview = _clean_meta_content(content)[:200]
    return {
        "field": field,
        "property": prop_name,
        "selector": meta_selector,
        "content": preview,
        "accepted": bool(accepted),
        "reason": reason,
    }


def _collect_meta_tags(soup, limit=80):
    tags = []
    for tag in (soup.find_all("meta") or [])[:limit]:
        entry = {}
        for attr in ("property", "name", "content", "charset", "http-equiv"):
            value = tag.get(attr)
            if value is not None:
                entry[attr] = str(value)
        if entry:
            tags.append(entry)
    return tags


def _resolve_page_category(soup, selectors, structured, title):
    """Categoria produsului: selectorul configurat are prioritate; altfel breadcrumb-ul.

    Întoarce `(categorie, sursa)`. Fără selector, categoria se ia din breadcrumb-ul
    din date structurate, apoi din breadcrumb-ul HTML, apoi din `category` al
    produsului (vezi `category_path_service.resolve_category`).
    """
    if selectors.get("categorie"):
        value = normalize_text(_extract(soup, selectors.get("categorie"), structured=structured) or "") or None
        return value, ("selector" if value else None)
    return resolve_category(structured=structured, soup=soup, product_title=title)


def _resolve_page_brand(soup, selectors, structured, title, brand_context):
    """Brandul produsului: date structurate → dicționar în titlu → selector (vezi brand_resolution_service)."""
    selector = selectors.get("brand")
    selector_brand = None
    if selector and not str(selector).startswith("jsonld:"):
        selector_brand = _extract(soup, selector, structured=structured)
    return resolve_brand(structured.get("brand"), selector_brand, title, brand_context)


def scrape_product_page(url, selectors, timeout=15, max_retries=2, retry_delay=5.0, user_agent=None, session=None,
                        brand_context=None):
    resp, duration_ms, error = _get_with_retry(url, timeout=timeout, max_retries=max_retries,
                                               retry_delay=retry_delay, user_agent=user_agent, session=session)
    if error or resp is None:
        return {"url": url, "error": error or "No response", "duration_ms": duration_ms}
    try:
        result = parse_product_html(resp.text, url, selectors, brand_context=brand_context)
    except Exception as exc:
        return {"url": url, "error": str(exc), "duration_ms": duration_ms}
    result.update(url=url, error=None, duration_ms=duration_ms)
    return result


def scrape_image_only(url, selectors, timeout=15, max_retries=2, retry_delay=5.0, user_agent=None, session=None):
    """Doar imaginea unei pagini de produs (pentru produsele deja scanate); nu atinge prețul, titlul sau alte câmpuri."""
    resp, duration_ms, error = _get_with_retry(url, timeout=timeout, max_retries=max_retries,
                                               retry_delay=retry_delay, user_agent=user_agent, session=session)
    if error or resp is None:
        return {"url": url, "error": error or "No response", "duration_ms": duration_ms, "imagine": None}
    try:
        soup = BeautifulSoup(resp.text, "html.parser")
        image = _extract_image(soup, (selectors or {}).get("imagine"), _extract_structured(resp.text, url), url)
    except Exception as exc:  # noqa: BLE001
        return {"url": url, "error": f"Eroare de analiza ({type(exc).__name__})", "duration_ms": duration_ms, "imagine": None}
    return {"url": url, "error": None, "duration_ms": duration_ms, "imagine": image}


def _extract_comparison_fields(soup, selectors, structured, raw_price):
    """Moneda, prețul vechi, unitatea, disponibilitatea și specificațiile: selectorul sursei întâi, apoi datele
    structurate ale paginii, apoi (unitate, monedă) textul prețului. Ce nu se găsește rămâne None."""
    structured = structured or {}
    old_raw = _extract(soup, selectors.get("pret_vechi"), structured=structured)
    old_price = normalize_price(old_raw) if old_raw else None
    if old_price is None and structured.get("pret_vechi"):
        old_price = normalize_price(structured["pret_vechi"])

    unit_raw = _extract(soup, selectors.get("unitate"), structured=structured)
    unit = normalize_unit(unit_raw) or normalize_unit(structured.get("unitate")) or unit_from_price_text(raw_price)

    stock_raw = _extract(soup, selectors.get("stoc"), structured=structured)
    availability = normalize_availability(stock_raw) or normalize_availability(structured.get("disponibilitate"))

    currency = (normalize_currency(structured.get("moneda")) or currency_from_text(raw_price)
                or currency_from_text(old_raw))

    specs = {}
    selector = selectors.get("specificatii")
    if selector and isinstance(selector, str):
        try:
            specs = specs_from_html(soup.select_one(selector))
        except Exception:  # noqa: BLE001 - selector invalid: se folosesc datele structurate
            specs = {}
    specs = specs or structured.get("specificatii") or {}
    return {"moneda": currency, "pret_vechi": old_price, "unitate": unit, "disponibilitate": availability,
            "specificatii": specs or None}


def parse_product_html(html, url, selectors, brand_context=None, soup=None, structured=None):
    """Câmpurile produsului dintr-o pagină deja descărcată (fără rețea).

    `soup` și `structured` se pot transmite gata calculate, ca aceeași pagină să fie evaluată
    cu mai multe seturi de selectori (vezi site_profile_service).
    """
    soup = soup if soup is not None else BeautifulSoup(html, "html.parser")
    structured = structured if structured is not None else _extract_structured(html, url)
    raw_pret = _extract(soup, selectors.get("pret"), structured=structured)
    pret_val = normalize_price(raw_pret) if raw_pret else None
    sku   = _extract(soup, selectors.get("sku"), structured=structured) or ""
    title = _extract(soup, selectors.get("title"), structured=structured) or ""
    categorie, categorie_sursa = _resolve_page_category(soup, selectors, structured, title)
    brand, brand_sursa = _resolve_page_brand(soup, selectors, structured, title, brand_context)
    extra = _extract_comparison_fields(soup, selectors, structured, raw_pret)
    return {
        "sku":       normalize_text(sku) if sku else None,
        "title":     normalize_text(title) if title else None,
        "pret":      pret_val,
        "brand":     brand,
        "brand_sursa": brand_sursa,
        "descriere": ((normalize_text(_extract(soup, selectors.get("descriere"), structured=structured) or "")
                       or normalize_text(structured.get("descriere") or "") or None) or None),
        "categorie": categorie,
        "categorie_sursa": categorie_sursa,
        "imagine":   _extract_image(soup, selectors.get("imagine"), structured, url),
        "mpn":       structured.get("mpn"),
        "gtin":      structured.get("gtin"),
        "is_product": bool(structured.get("is_product")),
        **extra,
    }


def test_scrape_url(url, selectors, timeout=15, user_agent=None, session=None, brand_context=None):
    result = scrape_product_page(
        url,
        selectors,
        timeout=timeout,
        user_agent=user_agent,
        session=session,
        brand_context=brand_context,
    )
    if session and "error" not in result:
        try:
            resp = session.get(url, timeout=timeout, allow_redirects=True)
            result["debug"] = _response_debug(resp, url)
        except Exception as exc:
            result["debug"] = {"requested_url": url, "error": str(exc)}
    return result


# ── Auto-descoperire selectori ─────────────────────────────────────────────

# Mapari directe la meta properties — prioritate mare in auto-discovery
_METADATA_PROPERTIES = {
    "title": [
        ("og:title", "meta[property='og:title']"),
        ("twitter:title", "meta[name='twitter:title']"),
        ("title", "meta[name='title']"),
        ("product:title", "meta[property='product:title']"),
    ],
    "pret": [
        ("product:price:amount", "meta[property='product:price:amount']"),
        ("product:price:currency", "meta[property='product:price:currency']"),
    ],
    "sku": [
        ("product:retailer_item_id", "meta[property='product:retailer_item_id']"),
        ("product:item_id", "meta[property='product:item_id']"),
        ("sku", "meta[name='sku']"),
    ],
    "brand": [
        ("product:brand", "meta[property='product:brand']"),
        ("brand", "meta[name='brand']"),
    ],
    "descriere": [
        ("og:description", "meta[property='og:description']"),
        ("description", "meta[name='description']"),
        ("twitter:description", "meta[name='twitter:description']"),
        ("product:description", "meta[property='product:description']"),
    ],
    "categorie": [
        ("product:category", "meta[property='product:category']"),
        ("category", "meta[name='category']"),
    ],
}

_CSS_HINTS = {
    "title": [
        "h1[itemprop='name']", "[itemprop='name']",
        "h1.product-title", "h1.product_title", "h1.entry-title",
        "h1.product-name", "h1",
    ],
    "pret": [
        # Magento / OpenMage — pretul numeric e in atribut, nu in text
        "span[data-price-amount][data-price-type='finalPrice']",
        ".product-info-price [data-price-amount]",
        "[data-price-amount]",
        # Schema.org / generic
        "[itemprop='price']", "[data-price]",
        ".woocommerce-Price-amount", ".price ins .amount",
        ".product-price", ".current-price", ".special-price",
        ".price", "[class*='price']",
    ],
    "sku": [
        "[itemprop='sku']", ".sku span", ".sku",
        ".product-reference", "[class*='product-code']",
        "[class*='product-id']", "[class*='sku']",
    ],
    "brand": [
        "[itemprop='brand'] [itemprop='name']", "[itemprop='brand']",
        ".product-brand", ".brand a", ".brand",
        "[class*='brand']", "[itemprop='manufacturer']",
    ],
    "descriere": [
        "[itemprop='description']",
        ".product-short-description", ".product-description",
        "#tab-description", ".description", "[class*='description']",
    ],
    "categorie": [
        ".breadcrumb-item:last-child a", ".breadcrumb li:last-child a",
        ".breadcrumbs li:last-child a", ".breadcrumb li:last-child",
        "[itemprop='category']", "[class*='breadcrumb'] li:last-child",
    ],
}


def _css_selector_for(el):
    """Construieste cel mai specific selector CSS testabil pentru un element BS4."""
    tag = el.name
    itemprop = el.get("itemprop")
    if itemprop:
        return f"{tag}[itemprop='{itemprop}']"
    el_id = el.get("id")
    if el_id:
        return f"#{el_id}"
    classes = [c for c in (el.get("class") or []) if len(c) > 2]
    if classes:
        return f"{tag}." + ".".join(classes[:2])
    return tag


def _structured_brand_text(value):
    """`brand` din JSON-LD: text, obiect {name}, listă; un URL sau un @id fără nume nu e brand."""
    if isinstance(value, list):
        value = next((v for v in value if v), None)
    if isinstance(value, dict):
        value = value.get("name")
        if isinstance(value, list):
            value = next((v for v in value if v), None)
    text = str(value or "").strip()
    if not text or text.lower().startswith(("http://", "https://", "#")):
        return None
    return text[:120]


def _flatten_graph(items):
    """Elementele JSON-LD, inclusiv cele grupate în „@graph” (Rank Math, Yoast, multe magazine)."""
    for item in items:
        if not isinstance(item, dict):
            continue
        yield item
        graph = item.get("@graph")
        if isinstance(graph, list):
            yield from _flatten_graph(graph)


MAX_DESCRIPTION = 4000


def _structured_offer_fields(offers, item, found):
    """Moneda, disponibilitatea, prețul vechi și unitatea dintr-o ofertă schema.org (fiecare doar dacă există)."""
    from price_parser import Price

    if not isinstance(offers, dict):
        return
    currency = normalize_currency(offers.get("priceCurrency"))
    if currency:
        found["moneda"] = currency
    availability = normalize_availability(offers.get("availability"))
    if availability:
        found["disponibilitate"] = availability
    specs = offers.get("priceSpecification")
    specs = specs if isinstance(specs, list) else [specs] if isinstance(specs, dict) else []
    current = Price.fromstring(str(offers.get("price") or offers.get("lowPrice") or "")).amount
    for spec in specs:
        price_type = str(spec.get("priceType") or "").lower()
        if any(word in price_type for word in ("listprice", "strikethrough", "msrp", "srp")):
            old = Price.fromstring(str(spec.get("price") or "")).amount
            if old and (current is None or old > current):
                found.setdefault("pret_vechi", str(old))
        unit = normalize_unit(spec.get("unitCode") or spec.get("unitText"))
        if unit:
            found.setdefault("unitate", unit)
    unit = normalize_unit(offers.get("unitCode") or offers.get("unitText") or item.get("unitText"))
    if unit:
        found.setdefault("unitate", unit)


def _extract_structured(html, base_url):
    """
    Extrage campuri produs din JSON-LD / microdata / OpenGraph cu extruct.
    Returneaza dict {field: value}.
    """
    import extruct
    from price_parser import Price

    found = {}
    try:
        data = extruct.extract(
            html, base_url=base_url,
            syntaxes=["json-ld", "microdata", "opengraph"],
            uniform=True,
        )
    except Exception:
        return found

    for syntax in ("json-ld", "microdata"):
        for item in _flatten_graph(data.get(syntax, [])):
            typ = item.get("@type", "")
            if isinstance(typ, list):
                typ = " ".join(typ)
            if "product" not in typ.lower():
                continue
            found["is_product"] = True
            if item.get("mpn") and "mpn" not in found:
                found["mpn"] = str(item["mpn"])[:80]
            for gtin_key in ("gtin13", "gtin", "gtin14", "gtin12", "gtin8"):
                if item.get(gtin_key) and "gtin" not in found:
                    found["gtin"] = str(item[gtin_key])[:32]
            if "name" in item and "title" not in found:
                found["title"] = str(item["name"])[:200]
            if "sku" in item and "sku" not in found:
                found["sku"] = str(item["sku"])
            if "brand" in item and "brand" not in found:
                brand_text = _structured_brand_text(item["brand"])
                if brand_text:
                    found["brand"] = brand_text
            if "description" in item and "descriere" not in found:
                found["descriere"] = str(item["description"])[:MAX_DESCRIPTION]
            if item.get("additionalProperty") and "specificatii" not in found:
                specs = specs_from_structured(item["additionalProperty"])
                if specs:
                    found["specificatii"] = specs
            if "category" in item and "categorie" not in found:
                found["categorie"] = str(item["category"])
            if item.get("image") and "imagine" not in found:
                image = _image_from_structured(item["image"], base_url)
                if image:
                    found["imagine"] = image
            offers = item.get("offers") or item.get("Offers")
            if offers and "pret" not in found:
                if isinstance(offers, list):
                    offers = offers[0]
                raw = offers.get("price") or offers.get("lowPrice", "")
                p = Price.fromstring(str(raw))
                if p.amount:
                    found["pret"] = str(p.amount_text)
                _structured_offer_fields(offers, item, found)

    for item in data.get("opengraph", []):
        props = {p["property"]: p["content"] for p in item.get("properties", [])}
        if "og:title" in props and "title" not in found:
            found["title"] = props["og:title"]
        og_image = props.get("og:image") or props.get("og:image:secure_url") or props.get("og:image:url")
        if og_image and "imagine" not in found:
            image = _clean_image_url(og_image, base_url)
            if image:
                found["imagine"] = image

    crumbs = breadcrumb_from_items(data.get("json-ld", [])) or breadcrumb_from_items(data.get("microdata", []))
    if crumbs:
        found["breadcrumb"] = crumbs

    return found


_IMAGE_META_HINTS = (
    ("og:image", "meta[property='og:image']"),
    ("og:image:secure_url", "meta[property='og:image:secure_url']"),
    ("twitter:image", "meta[name='twitter:image']"),
    ("image_src", "link[rel='image_src']"),
)
_IMAGE_CSS_HINTS = (
    "[itemprop='image']", ".woocommerce-product-gallery__image img", ".product-image img",
    ".product-gallery img", ".product-images img", ".gallery img", "#image", "#product-image img",
    ".fotorama__img", "img.product-image-photo", "[class*='product'] img",
)


def _discover_image(soup, structured, base_url):
    """Candidații pentru imaginea produsului, în formatul celorlalte câmpuri din auto-descoperire."""
    candidates, seen = [], set()
    for _name, meta_selector in _IMAGE_META_HINTS:
        try:
            image = _image_from_element(soup.select_one(meta_selector), base_url)
        except Exception:
            image = None
        if image and meta_selector not in seen:
            seen.add(meta_selector)
            candidates.append({"selector": meta_selector, "preview": image[:150], "score": 100, "source": "metadata"})
    if structured.get("imagine"):
        candidates.append({"selector": "jsonld:imagine", "preview": structured["imagine"][:150], "score": 95,
                           "source": "structured"})
    for index, hint in enumerate(_IMAGE_CSS_HINTS):
        try:
            elements = soup.select(hint)
        except Exception:
            continue
        for el in elements[:2]:
            image = _image_from_element(el, base_url)
            if not image:
                continue
            selector = _css_selector_for(el)
            try:
                if not soup.select_one(selector):
                    selector = hint
            except Exception:
                selector = hint
            if selector in seen:
                continue
            seen.add(selector)
            candidates.append({"selector": selector, "preview": image[:150], "score": max(10, 85 - index * 7),
                               "source": "css"})
    candidates.sort(key=lambda item: -item["score"])
    return {
        "source": candidates[0]["source"] if candidates else "not_found",
        "value": candidates[0]["preview"] if candidates else None,
        "selector": candidates[0]["selector"] if candidates else None,
        "candidates": candidates[:5],
        "metadata_debug": [],
    }


def auto_discover_selectors(url, timeout=15, user_agent=None, session=None):
    """
    Nivel 1 — Metadate (OpenGraph, product:* properties) → PRIORITARE
    Nivel 2 — Structurate (JSON-LD / microdata) → fallback
    Nivel 3 — CSS hints + price-parser → fallback

    Returneaza dict:
    {
      field: {
        "source": "metadata" | "structured" | "css" | "not_found",
        "value": "...",          # preview valoare gasita
        "selector": "...",       # cel mai bun selector CSS
        "candidates": [{selector, preview, score, source}, ...]
      }
    }
    """
    from price_parser import Price

    try:
        http_session = session or make_session(user_agent=user_agent, base_url=url, block_resources=True)
        resp, _, error = _get_with_retry(
            url,
            timeout=timeout,
            max_retries=1,
            retry_delay=1.0,
            user_agent=user_agent,
            session=http_session,
        )
        if error or resp is None:
            return {"error": error or "No response", "debug": _response_debug(resp, url)}
        html = resp.text
        soup = BeautifulSoup(html, "html.parser")
    except Exception as exc:
        return {"error": str(exc), "debug": _response_debug(None, url)}

    structured = _extract_structured(html, url)
    results = {}
    metadata_debug = {}
    response_debug = _response_debug(resp, url)
    response_debug["meta_tags"] = _collect_meta_tags(soup)
    response_debug["document_title"] = _clean_meta_content(soup.title.get_text(" ", strip=True)) if soup.title else None

    for field, hints in _CSS_HINTS.items():
        struct_val = structured.get(field)
        candidates = []
        seen = set()
        metadata_debug[field] = []

        # ── NIVEL 1: Metadate (OpenGraph, product:* properties) ────────────
        if field in _METADATA_PROPERTIES:
            for prop_name, meta_selector in _METADATA_PROPERTIES[field]:
                try:
                    meta_el = soup.select_one(meta_selector)
                    if not meta_el:
                        continue
                    content = _clean_meta_content(meta_el.get("content", "") or meta_el.get("value", ""))
                    debug_valid = True
                    debug_reason = "ok"
                    if not content:
                        debug_valid = False
                        debug_reason = "empty content"
                    elif field == "title" and len(content) > 300:
                        debug_valid = False
                        debug_reason = "title too long"
                    elif field == "descriere" and len(content) < 10:
                        debug_valid = False
                        debug_reason = "description too short"
                    elif field == "pret":
                        p = Price.fromstring(content)
                        if not p.amount:
                            debug_valid = False
                            debug_reason = "price not parseable"
                    metadata_debug[field].append(_meta_entry(field, prop_name, meta_selector, content, debug_valid, debug_reason))
                    if content:
                            # Validare per camp
                            valid = True
                            if field == "title" and len(content) > 300:
                                valid = False
                            if field == "descriere" and len(content) < 10:
                                valid = False
                            if field == "pret":
                                p = Price.fromstring(content)
                                if not p.amount:
                                    valid = False

                            if valid and meta_selector not in seen:
                                seen.add(meta_selector)
                                candidates.append({
                                    "selector": meta_selector,
                                    "preview": content[:150],
                                    "score": 100,  # Maxim — metadate sunt cele mai fiabile
                                    "source": "metadata",
                                })
                except Exception:
                    pass

        # ── NIVEL 2: Date structurate (JSON-LD, microdata) ──────────────────
        if struct_val and field not in seen:
            candidates.append({
                "selector": f"jsonld:{field}",
                "preview": struct_val[:150],
                "score": 95,
                "source": "structured",
            })

        # ── NIVEL 3: CSS hints + price-parser ───────────────────────────────
        for hint in hints:
            try:
                els = soup.select(hint)
            except Exception:
                continue
            for el in els[:2]:
                text = el.get_text(strip=True)
                if not text:
                    continue
                # Validare per camp
                if field == "pret":
                    # Prefer data-price-amount (Magento): HTML afisat poate fi
                    # fragmentat cu <sup> si get_text() da valori gresite.
                    dpa = el.get("data-price-amount")
                    if dpa:
                        p_dpa = Price.fromstring(dpa)
                        if p_dpa.amount:
                            text = dpa
                    if text != dpa:  # text vine din get_text() — valideaza
                        p = Price.fromstring(text)
                        if not p.amount:
                            raw_attr = el.get("data-price") or el.get("content") or ""
                            p2 = Price.fromstring(raw_attr)
                            if not p2.amount:
                                continue
                            text = raw_attr
                if field == "title" and len(text) > 300:
                    continue
                if field == "descriere" and len(text) < 10:
                    continue

                # Construieste selector specific; fallback la hint
                sel = _css_selector_for(el)
                try:
                    if not soup.select_one(sel):
                        sel = hint
                except Exception:
                    sel = hint

                if sel in seen:
                    continue
                seen.add(sel)

                score = max(10, 85 - hints.index(hint) * 10)
                if struct_val and struct_val[:50] in text:
                    score = 90  # Confirmat de date structurate

                candidates.append({
                    "selector": sel,
                    "preview": text[:150],
                    "score": score,
                    "source": "css",
                })

        candidates.sort(key=lambda x: -x["score"])

        # Determina sursa pentru rezultat final
        source = "not_found"
        if candidates:
            source = candidates[0].get("source", "css")

        results[field] = {
            "source": source,
            "value": candidates[0]["preview"] if candidates else None,
            "selector": candidates[0]["selector"] if candidates else None,
            "candidates": candidates[:5],
            "metadata_debug": metadata_debug.get(field, []),
        }

    results["imagine"] = _discover_image(soup, structured, url)
    results["debug"] = response_debug
    return results


def _brand_context(competitor_code):
    """Contextul de brand pentru scanare; fără tabelele catalogului, doar numele site-ului."""
    from app.services.brand_catalog_service import brand_context_for

    return brand_context_for(competitor_code)


def repair_job_brands(competitor_code, product_ids):
    """După o scanare: corectează valorile fixe pe site și numele site-ului. Întoarce câte s-au schimbat."""
    from app.services.brand_catalog_service import apply_source_brands

    if not product_ids:
        return 0
    return len(apply_source_brands(competitor_code, product_ids=product_ids).changes)
