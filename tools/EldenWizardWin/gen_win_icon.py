#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Pure-Python stdlib generator for EldenWizard.ico (zero Pillow dependency).

Writes a crisp 256x256 PNG-in-ICO macOS-style squircle app icon at build time so no binary
.ico file is ever committed to git.
"""
from __future__ import annotations

from pathlib import Path
import struct
import sys
import zlib


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def _render_rgba(size: int = 256) -> bytes:
    rows = bytearray()
    for y in range(size):
        rows.append(0)  # PNG filter type 0
        ny = y / (size - 1)
        for x in range(size):
            nx = x / (size - 1)
            # Rounded squircle bounds [0.09 .. 0.91], radius 0.19
            in_x = 0.09 <= nx <= 0.91
            in_y = 0.09 <= ny <= 0.91
            inside = False
            if in_x and in_y:
                dx = max(0.0, 0.28 - nx, nx - 0.72)
                dy = max(0.0, 0.28 - ny, ny - 0.72)
                inside = (dx * dx + dy * dy) <= (0.19 * 0.19)
            if not inside:
                rows.extend((0, 0, 0, 0))
                continue
            # Apple Blue gradient (#38B6FF -> #0062E6)
            t = 0.55 * ny + 0.45 * nx
            r = int(56 * (1 - t) + 0 * t)
            g = int(182 * (1 - t) + 98 * t)
            b = int(255 * (1 - t) + 230 * t)
            a = 255
            # Tablet white frame [0.20..0.80] x [0.26..0.74]
            if 0.20 <= nx <= 0.80 and 0.26 <= ny <= 0.74:
                r, g, b = 255, 255, 255
                # Inner dark screen [0.24..0.76] x [0.30..0.70]
                if 0.24 <= nx <= 0.76 and 0.30 <= ny <= 0.70:
                    r, g, b = 22, 27, 38
                    # Multi-OS colored bar [0.46..0.55]
                    if 0.46 <= ny <= 0.55:
                        if 0.28 <= nx <= 0.41:
                            r, g, b = 52, 199, 89   # Android Green
                        elif 0.43 <= nx <= 0.54:
                            r, g, b = 175, 82, 222  # Linux Purple
                        elif 0.56 <= nx <= 0.72:
                            r, g, b = 10, 132, 255  # macOS Blue
                    # Progress strip [0.60..0.64]
                    elif 0.60 <= ny <= 0.64 and 0.28 <= nx <= 0.72:
                        r, g, b = (50, 168, 255) if nx <= 0.58 else (72, 78, 92)
            rows.extend((r, g, b, a))
    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(rows), 9)
    return b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", idat) + _png_chunk(b"IEND", b"")


def write_ico(out_path: Path) -> None:
    png = _render_rgba(256)
    # ICONDIR (6 B) + ICONDIRENTRY (16 B) + PNG payload
    header = struct.pack("<HHH", 0, 1, 1)
    entry = struct.pack("<BBBBHHII", 0, 0, 0, 0, 1, 32, len(png), 22)
    out_path.write_bytes(header + entry + png)


if __name__ == "__main__":
    dst = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("EldenWizard.ico")
    write_ico(dst)
    print(f"Wrote {dst} ({dst.stat().st_size} B)")
