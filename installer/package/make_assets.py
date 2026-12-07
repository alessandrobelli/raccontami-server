"""Writes the Windows app package's logos: the server's icon (as next to the clock, raccontami_sync/tray.py image(): a page
with three lines and one lit word, on the working blue), at every size the manifest and the taskbar use.
Standard library only (the bundled Python has no Pillow). Smooth edges from 4x supersampling.
  python make_assets.py OUT_FOLDER"""
import struct
import sys
import zlib
from pathlib import Path

BLUE, WHITE, YELLOW = (29, 79, 191), (255, 255, 255), (251, 226, 122)
# the tray icon's shapes on its 64-pixel grid: (x0, y0, x1, y1, radius, colour)
SHAPES = [(2, 2, 61, 61, 14, BLUE),
          (14, 18, 50, 23, 2, WHITE), (14, 30, 44, 35, 2, WHITE), (14, 42, 38, 47, 2, WHITE),
          (26, 28, 44, 37, 3, YELLOW)]
SS = 4


def inside(x, y, x0, y0, x1, y1, r):
    if not (x0 <= x <= x1 and y0 <= y <= y1):
        return False
    cx = min(max(x, x0 + r), x1 - r)
    cy = min(max(y, y0 + r), y1 - r)
    return (x - cx) ** 2 + (y - cy) ** 2 <= r * r


def draw(size: int, margin: float = 0.0) -> bytes:
    """PNG scanlines (filter byte + RGBA) of the icon at size x size; margin: the share of each side left empty."""
    big = size * SS
    scale = big * (1 - 2 * margin) / 64
    off = big * margin
    acc = [[0, 0, 0, 0] for _ in range(size * size)]
    for by in range(big):
        gy = (by + 0.5 - off) / scale
        for bx in range(big):
            gx = (bx + 0.5 - off) / scale
            colour = None
            for x0, y0, x1, y1, r, c in SHAPES:
                if inside(gx, gy, x0, y0, x1, y1, r):
                    colour = c
            if colour:
                a = acc[(by // SS) * size + bx // SS]
                a[0] += colour[0]; a[1] += colour[1]; a[2] += colour[2]; a[3] += 1
    n = SS * SS
    rows = bytearray()
    for y in range(size):
        rows.append(0)
        for x in range(size):
            r, g, b, k = acc[y * size + x]
            rows += bytes((r // k, g // k, b // k, 255 * k // n)) if k else b"\0\0\0\0"
    return bytes(rows)


def png(path: Path, size: int, margin: float = 0.0) -> None:
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    data = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(draw(size, margin), 9)) + chunk(b"IEND", b""))
    path.write_bytes(data)


out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
png(out / "Square150.png", 150, margin=0.2)  # Start tiles: the icon smaller on its tile
png(out / "StoreLogo.png", 50)
png(out / "Square44.png", 44)
for t in (16, 24, 32, 48, 256):  # the taskbar, Start's list and Alt+Tab pick these (resources.pri)
    png(out / f"Square44.targetsize-{t}.png", t)
    png(out / f"Square44.targetsize-{t}_altform-unplated.png", t)
