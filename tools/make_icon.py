"""Vygeneruje assets/hddscan.ico: mapa disku z barevných obdélníků. Bez závislostí (PNG uvnitř ICO)."""
import struct
import zlib
from pathlib import Path

SIZES = [16, 20, 24, 32, 40, 48, 64, 128, 256]
SS = 4  # vyhlazení: vzorků na pixel v každém směru
# x0, y0, x1, y1 (v 256 dílcích), barva
RECTS = [(28, 28, 138, 154, 0x2A78D6), (28, 166, 138, 228, 0x4A3AA7), (150, 28, 228, 92, 0xE34948),
         (150, 104, 228, 160, 0xEDA100), (150, 172, 228, 228, 0x008300)]


def inside(x, y, x0, y0, x1, y1, r):
    if not (x0 <= x < x1 and y0 <= y < y1):
        return False
    dx, dy = max(x0 + r - x, x - (x1 - r), 0), max(y0 + r - y, y - (y1 - r), 0)
    return dx * dx + dy * dy <= r * r


def sample(x, y):
    if not inside(x, y, 0, 0, 256, 256, 52):
        return None
    for *box, color in RECTS:
        if inside(x, y, *box, 12):
            return color >> 16, color >> 8 & 255, color & 255
    return 255, 255, 255


def png(size):
    rows = bytearray()
    for py in range(size):
        rows.append(0)
        for px in range(size):
            hits = [sample((px + (i + .5) / SS) * 256 / size, (py + (j + .5) / SS) * 256 / size)
                    for i in range(SS) for j in range(SS)]
            hits = [h for h in hits if h]
            rows += bytes([sum(c) // len(hits) for c in zip(*hits)] if hits else (0, 0, 0))
            rows.append(255 * len(hits) // (SS * SS))

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(rows), 9)) + chunk(b"IEND", b""))


if __name__ == "__main__":
    images = [png(s) for s in SIZES]
    out = struct.pack("<HHH", 0, 1, len(SIZES))
    offset = 6 + 16 * len(SIZES)
    for s, data in zip(SIZES, images):
        out += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    target = Path(__file__).resolve().parent.parent / "assets" / "hddscan.ico"
    target.write_bytes(out + b"".join(images))
    print("OK", target)
