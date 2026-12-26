"""Audit de interfață în browser (conformitate WCAG 2.2 AA + criteriile mobile). OPȚIONAL, local.

Rulează pe instanța de demonstrație (`tools/demo_server.py`, date sintetice, bază temporară), niciodată pe date reale:

    .venv/bin/python tools/demo_server.py --port 5070 --workdir /tmp/scanprod-demo &
    <python cu Playwright> tools/ui_audit.py --workdir /tmp/scanprod-demo --viewports 320,375,768,1440

Playwright NU este dependență a proiectului (nu se instalează aici); se folosește un Python care îl are deja și un
Chrome/Chromium existent (`--chrome`). Pentru fiecare pagină și lățime măsoară: depășirea orizontală a paginii,
ținte sub 24 px, text sub 12 px, câmpuri sub 16 px pe telefon, controale fără nume, identificatori duplicați,
contrast sub 4,5:1 (3:1 la text mare), erori de consolă și răspunsuri HTTP >= 400.
Limite: contrastul nu ține seama de fundaluri cu gradient sau imagine; focusul și cititoarele de ecran se verifică manual
(lista de control a dispozitivelor). Portul 5060 nu se folosește: Chrome îl blochează (ERR_UNSAFE_PORT, SIP).
Codul de ieșire este 1 dacă există depășire orizontală, controale fără nume, id-uri duplicate, erori de consolă/HTTP
sau contrast sub prag.
"""
import argparse
import json
import sys
import time
from pathlib import Path

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # pragma: no cover
    sys.exit("Playwright lipsește din acest Python; folosește unul care îl are (nu se instalează în proiect).")

PAGES = ["/", "/ai/associate/1", "/ai/config", "/catalog/brands", "/catalog/discovery", "/catalog/review",
         "/catalog/sources", "/cleanup/", "/competitors/", "/competitors/DEMO2", "/io/export", "/io/import",
         "/match-scores/review", "/match-scores/rules", "/match-scores/scenario-lab", "/notifications/", "/offline",
         "/products/", "/products/1", "/products/excluded", "/search-config/", "/search/", "/settings/",
         "/settings/agenti", "/settings/cont", "/settings/integrari", "/settings/jurnal", "/settings/parametri",
         "/settings/sistem", "/settings/utilizatori", "/settings/web", "/site-profiles/",
         "/site-profiles/sursa/DEMO2", "/scraping/", "/scraping/DEMO2"]
VIEWPORTS = {320: (320, 640), 360: (360, 740), 375: (375, 812), 414: (414, 896), 768: (768, 1024),
             1024: (1024, 768), 1440: (1440, 900)}

JS = r"""
() => {
  const out = {};
  const de = document.documentElement;
  out.scrollW = de.scrollWidth; out.innerW = window.innerWidth;
  const vis = e => { const r = e.getBoundingClientRect(); const cs = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && cs.visibility !== 'hidden' && cs.display !== 'none' && cs.opacity !== '0'; };
  const sel = e => e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + (e.className && typeof e.className === 'string' ? '.' + e.className.trim().split(/\s+/).slice(0,3).join('.') : '');
  // elemente care ies din viewport (nu în containere cu overflow propriu)
  const clipped = (e) => { let p = e.parentElement; while (p && p !== document.body) { const o = getComputedStyle(p); if (/(auto|scroll)/.test(o.overflowX)) return true; p = p.parentElement; } return false; };  // doar containerele care DERULEAZĂ; `hidden`/`clip` taie conținutul fără să-l facă accesibil
  out.overflowers = [];
  for (const e of document.body.querySelectorAll('*')) {
    if (!vis(e)) continue; const r = e.getBoundingClientRect();
    if (r.right > window.innerWidth + 1 && !clipped(e) && getComputedStyle(e).position !== 'fixed') { out.overflowers.push(sel(e) + ' r=' + Math.round(r.right)); if (out.overflowers.length >= 8) break; }
  }
  // ținte tactile
  const targets = [...document.querySelectorAll('a[href], button, input:not([type=hidden]), select, textarea, [role=button], summary, label.btn')].filter(vis);
  out.targets = targets.length;
  out.small24 = []; out.small44 = 0;
  for (const e of targets) { const r = e.getBoundingClientRect();
    if (e.matches('input[type=checkbox],input[type=radio]') && e.labels && e.labels.length) { const lr = e.labels[0].getBoundingClientRect(); if (lr.width >= 24 && lr.height >= 24) continue; }
    if (r.width < 24 || r.height < 24) { out.small24.push(sel(e) + ' ' + Math.round(r.width) + 'x' + Math.round(r.height)); }
    if (r.height < 44 || r.width < 44) out.small44++; }
  out.small24 = out.small24.slice(0, 8);
  // text
  out.tinyText = []; out.inputFontSmall = [];
  for (const e of document.body.querySelectorAll('*')) {
    if (!vis(e)) continue;
    const hasText = [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim().length > 1);
    if (hasText) { const fs = parseFloat(getComputedStyle(e).fontSize); if (fs < 12) out.tinyText.push(sel(e) + ' ' + fs + 'px'); }
    if (e.matches('input:not([type=checkbox]):not([type=radio]):not([type=hidden]):not([type=range]),select,textarea')) { const fs = parseFloat(getComputedStyle(e).fontSize); if (fs < 16) out.inputFontSmall.push(sel(e) + ' ' + fs + 'px'); }
  }
  out.tinyText = [...new Set(out.tinyText)].slice(0, 8); out.inputFontSmall = [...new Set(out.inputFontSmall)].slice(0, 6);
  // nume accesibile
  const name = e => (e.getAttribute('aria-label') || e.getAttribute('aria-labelledby') && [...e.getAttribute('aria-labelledby').split(' ')].map(i => (document.getElementById(i)||{}).textContent).join(' ') || (e.labels && e.labels[0] && e.labels[0].textContent) || e.getAttribute('title') || e.getAttribute('placeholder') || e.textContent || e.value || '').trim();
  out.noName = [];
  for (const e of document.querySelectorAll('a[href], button, input:not([type=hidden]), select, textarea, [role=button]')) {
    if (!vis(e) && !e.matches('input[type=checkbox],input[type=radio]')) continue;
    if (!name(e) && !(e.querySelector('img[alt]:not([alt=""])'))) out.noName.push(sel(e)); }
  out.noName = [...new Set(out.noName)].slice(0, 8);
  out.noLabelInput = [...document.querySelectorAll('input:not([type=hidden]):not([type=submit]):not([type=button]),select,textarea')].filter(e => vis(e) && !(e.getAttribute('aria-label') || e.getAttribute('aria-labelledby') || (e.labels && e.labels.length) || e.getAttribute('title'))).map(sel).slice(0, 8);
  out.imgNoAlt = [...document.querySelectorAll('img')].filter(e => !e.hasAttribute('alt')).length;
  const ids = {}; for (const e of document.querySelectorAll('[id]')) ids[e.id] = (ids[e.id]||0)+1; out.dupIds = Object.keys(ids).filter(k => ids[k] > 1).slice(0, 6);
  out.h1 = document.querySelectorAll('h1').length; out.lang = de.lang; out.main = document.querySelectorAll('main').length;
  out.title = document.title; out.skip = !!document.querySelector('a[href^="#"][class*="skip"], a.visually-hidden-focusable');
  out.tableNoTh = [...document.querySelectorAll('table')].filter(t => vis(t) && !t.querySelector('th')).length;
  // contrast
  const lum = c => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
  const parse = s => { const m = s.match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(/[ ,\/]+/).filter(Boolean).map(Number); return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1]; };
  const bgOf = e => { let c = [255,255,255]; const stack = []; let p = e; while (p) { if (getComputedStyle(p).backgroundImage !== 'none') return null; const b = parse(getComputedStyle(p).backgroundColor); if (b && b[3] > 0) { stack.push(b); if (b[3] >= 1) break; } p = p.parentElement; }
    for (let i = stack.length - 1; i >= 0; i--) { const b = stack[i]; c = [0,1,2].map(k => b[k] * b[3] + c[k] * (1 - b[3])); } return c; };
  out.lowContrast = []; const seen = new Set();
  for (const e of document.body.querySelectorAll('*')) {
    if (!vis(e)) continue;
    const t = [...e.childNodes].filter(n => n.nodeType === 3 && n.textContent.trim().length > 1).map(n => n.textContent.trim()).join(' ');
    if (!t) continue; const cs = getComputedStyle(e);
    const fg = parse(cs.color); if (!fg) continue; if (e.disabled || e.closest('[disabled],.disabled')) continue; const bg = bgOf(e); if (!bg) continue;
    const op = parseFloat(cs.opacity); const fgc = [0,1,2].map(k => fg[k] * fg[3] * op + bg[k] * (1 - fg[3] * op));
    const L1 = lum(fgc), L2 = lum(bg); const ratio = (Math.max(L1, L2) + 0.05) / (Math.min(L1, L2) + 0.05);
    const fs = parseFloat(cs.fontSize), bold = parseInt(cs.fontWeight) >= 700; const large = fs >= 24 || (fs >= 18.66 && bold);
    const need = large ? 3 : 4.5;
    if (ratio < need) { const key = sel(e) + Math.round(ratio * 10); if (!seen.has(key)) { seen.add(key); out.lowContrast.push(sel(e) + ' ' + ratio.toFixed(2) + ' (' + cs.color + ' pe rgb(' + bg.map(Math.round) + ')) "' + t.slice(0, 24) + '"'); } }
  }
  out.lowContrast = out.lowContrast.slice(0, 10);
  return out;
}
"""

HARD = ("overflow", "noName", "noLabelInput", "dupIds", "logs", "lowContrast")


def violations(result, width):
    found = []
    if result["scrollW"] > result["innerW"] + 1 or result["overflowers"]:
        found.append("overflow")
    for key in ("noName", "noLabelInput", "dupIds", "logs", "lowContrast"):
        if result.get(key):
            found.append(key)
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--workdir", required=True, help="directorul instanței demo (conține credentials.json)")
    parser.add_argument("--base", default="http://127.0.0.1:5070")
    parser.add_argument("--viewports", default="320,375,768,1440")
    parser.add_argument("--chrome", default="/usr/bin/google-chrome")
    parser.add_argument("--out", default="", help="fișier JSON cu rezultatele complete")
    parser.add_argument("--shots", default="", help="director pentru capturi de ecran (opțional)")
    args = parser.parse_args()
    cred = json.loads((Path(args.workdir) / "credentials.json").read_text(encoding="utf-8"))
    results, bad = {}, 0
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=args.chrome, args=["--no-sandbox"])
        for vp in (int(v) for v in args.viewports.split(",")):
            width, height = VIEWPORTS[vp]
            ctx = browser.new_context(viewport={"width": width, "height": height}, locale="ro-RO",
                                      has_touch=width < 1024, is_mobile=width < 768)
            page = ctx.new_page()
            logs = []
            page.on("console", lambda m: logs.append(m.type + ": " + m.text[:120]) if m.type == "error" else None)
            page.on("pageerror", lambda e: logs.append("pageerror: " + str(e)[:120]))
            page.on("response", lambda r: logs.append("http%d %s" % (r.status, r.url.replace(args.base, "")[:80])) if r.status >= 400 else None)
            page.goto(args.base + "/auth/login")
            page.fill("input[name=username]", "admin")
            page.fill("input[name=password]", cred["password"])
            page.click("button[type=submit]")
            page.wait_for_load_state("networkidle")
            for path in PAGES:
                logs.clear()
                page.goto(args.base + path, wait_until="networkidle", timeout=20000)
                time.sleep(0.3)
                res = page.evaluate(JS)
                res["logs"] = list(logs)[:5]
                found = violations(res, width)
                results[f"{vp}|{path}"] = res
                if args.shots:
                    shot = Path(args.shots) / str(vp)
                    shot.mkdir(parents=True, exist_ok=True)
                    page.screenshot(path=str(shot / ((path.strip("/").replace("/", "_") or "home") + ".png")))
                if found:
                    bad += 1
                    print(f"[{vp}] {path}: {', '.join(found)}")
            ctx.close()
        browser.close()
    if args.out:
        Path(args.out).write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(results)} verificări, {bad} cu probleme")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
