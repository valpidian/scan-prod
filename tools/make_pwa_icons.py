"""Generează pictogramele aplicației „Scan Prod” (PNG) doar cu biblioteca standard.

Rulare (din rădăcina proiectului):  python tools/make_pwa_icons.py
Scrie în app/static/pwa/: icon-192.png, icon-512.png, icon-maskable-512.png, apple-touch-icon.png.
Desen: trei bare crescătoare (prețuri) pe fundalul culorii aplicației (#0f172a). Fără rețea, fără dependențe.
"""
import struct
import sys
import zlib
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "app" / "static" / "pwa"
BG = (15, 23, 42)          # --brand-ink
BARS = [(148, 163, 184), (47, 128, 237), (110, 231, 200)]  # gri-albastru, accent, mentă
DOT = (255, 255, 255)
SAMPLES = 3                # 3x3 puncte pe pixel (margini netede)


def _inside_rounded(x, y, size, radius):
    """Pătrat cu colțuri rotunjite pe [0, size]²."""
    cx = min(max(x, radius), size - radius)
    cy = min(max(y, radius), size - radius)
    return (x - cx) ** 2 + (y - cy) ** 2 <= radius ** 2


def _shapes(size, safe):
    """Bare și punct, în coordonate normalizate la zona sigură `safe` (fracție din latură, centrată)."""
    side = size * safe
    left = (size - side) / 2
    top = (size - side) / 2

    def box(fx0, fy0, fx1, fy1):
        return (left + fx0 * side, top + fy0 * side, left + fx1 * side, top + fy1 * side)

    bars = [
        (box(0.10, 0.58, 0.30, 0.90), BARS[0]),
        (box(0.40, 0.38, 0.60, 0.90), BARS[1]),
        (box(0.70, 0.18, 0.90, 0.90), BARS[2]),
    ]
    dot = (left + 0.50 * side, top + 0.18 * side, 0.075 * side)   # centru x, y, rază
    return bars, dot


def render(size, rounded, safe):
    bars, dot = _shapes(size, safe)
    radius = size * 0.22
    rows = []
    for py in range(size):
        row = bytearray()
        for px in range(size):
            acc = [0.0, 0.0, 0.0, 0.0]
            for sy in range(SAMPLES):
                for sx in range(SAMPLES):
                    x = px + (sx + 0.5) / SAMPLES
                    y = py + (sy + 0.5) / SAMPLES
                    if rounded and not _inside_rounded(x, y, size, radius):
                        continue
                    color = BG
                    for (x0, y0, x1, y1), c in bars:
                        if x0 <= x <= x1 and y0 <= y <= y1:
                            color = c
                    dx, dy, r = dot[0] - x, dot[1] - y, dot[2]
                    if dx * dx + dy * dy <= r * r:
                        color = DOT
                    acc[0] += color[0]; acc[1] += color[1]; acc[2] += color[2]; acc[3] += 1
            n = SAMPLES * SAMPLES
            if acc[3] == 0:
                row += bytes((0, 0, 0, 0))
            else:
                row += bytes((round(acc[0] / acc[3]), round(acc[1] / acc[3]), round(acc[2] / acc[3]),
                              round(255 * acc[3] / n)))
        rows.append(bytes(row))
    return rows


def write_png(path, size, rows):
    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    raw = b"".join(b"\x00" + r for r in rows)
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    path.write_bytes(png)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = [
        ("icon-192.png", 192, True, 0.80),
        ("icon-512.png", 512, True, 0.80),
        ("icon-maskable-512.png", 512, False, 0.60),   # pe tot câmpul; conținutul rămâne în zona sigură de 60%
        ("apple-touch-icon.png", 180, False, 0.76),    # iOS rotunjește singur
    ]
    for name, size, rounded, safe in jobs:
        write_png(OUT / name, size, render(size, rounded, safe))
        print("scris", name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
