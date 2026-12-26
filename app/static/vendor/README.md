# Biblioteci terțe găzduite local

Interfața nu mai depinde de CDN-uri: aplicația (inclusiv instalată ca PWA) își ia stilurile, pictogramele și
graficele de pe propriul server. Directoarele poartă versiunea, ca să poată fi ținute în cache fără risc.

| Bibliotecă | Versiune | Licență | Fișiere |
|---|---|---|---|
| Bootstrap | 5.3.3 | MIT | `bootstrap-5.3.3/bootstrap.min.css`, `bootstrap.bundle.min.js` |
| Font Awesome Free | 6.5.0 | pictograme CC BY 4.0, fonturi SIL OFL 1.1, cod MIT | `fontawesome-6.5.0/css/all.min.css`, `webfonts/*.woff2` |
| Chart.js | 4.4.3 | MIT | `chartjs-4.4.3/chart.umd.min.js` |

Notele de licență rămân în antetul fișierelor. Sumele de control (SHA-256) sunt în `tests/test_vendor_local.py`;
un test pică dacă un fișier se modifică.

Provenință: aceleași versiuni care se încărcau înainte de pe `cdn.jsdelivr.net` și `cdnjs.cloudflare.com`
(descărcate o singură dată, 2026-12-23). Singurele modificări față de originale: s-au scos comentariile
`sourceMappingURL` (fișierele `.map` nu sunt incluse, ar fi dat 404 la deschiderea instrumentelor de dezvoltare) și,
din `all.min.css`, rezervele `.ttf` (fonturile `.woff2` sunt suportate de toate browserele actuale).

## Actualizare

Se descarcă noua versiune într-un director nou (`bootstrap-5.3.x`), se schimbă căile din șabloane și din test,
se rulează suita. Directorul vechi se șterge după verificare.
