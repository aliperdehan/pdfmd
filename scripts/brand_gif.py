#!/usr/bin/env python3
"""Draw the animated mark of the README: the pile fans out, closes up on the `#`, and folds back.

    python3 scripts/brand_gif.py [OUT.gif]      # docs/brand/logo.gif by default

The colours, the tile and the lettering are scripts/build_brand.py's.  Needs
fontTools (as that script does), rsvg-convert and ffmpeg.
"""
from __future__ import annotations

import math
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import build_brand as brand

SIDE, FPS, SECONDS = 256, 25, 5.9
# per page, back to front: angle and top left corner at rest, the same closed up, and what the fan adds
REST = [(-16, 45.517, 58.027), (-6, 58.919, 44.764), (6, 77.739, 32.224)]
NEAR = [(-17, -13.153, 49.438), (-6, 29.303, 59.085), (5, 65.514, 78.677)]
FAN = [(-15, -12.21, 24.64), (-6, 0.79, 14.64), (4, 22.79, 16.64)]
SMALL_HASH, BIG_HASH = (86.25, 70.25, 32.0, 44.0), (98.25, 81.0, 59.5, 82.0)  # boxes of the two # shapes


def mix(a, b, t):
    return a + (b - a) * t


def part(t, a, b):
    return max(0.0, min(1.0, (t - a) / (b - a)))


def cubic(t):
    return 4 * t**3 if t < 0.5 else 1 - (2 - 2 * t) ** 3 / 2


def pose(t):
    """How far the pile is fanned out and closed up, t seconds in."""
    if t < 3.4:
        u = part(t, 1.2, 1.7) - 1
        return (1 + 2.7 * u**3 + 1.7 * u**2 if t > 1.2 else 0), cubic(part(t, 1.85, 2.75))
    return 0.5 + 0.5 * math.cos(math.pi * part(t, 4.85, 5.65)), 1 - cubic(part(t, 3.75, 4.65))


def pages(fan, near, big_hash, lines):
    out = []
    for (r0, x0, y0), (r1, x1, y1), (dr, dx, dy), fill in zip(REST, NEAR, FAN, "abw"):
        f, scale, rx = fan * (1 - near), mix(1, 2.5, near), mix(11, 8, near)
        body = ""
        if fill == "w":
            (hx, hy, hw, hh), (bx, by, bw, bh) = SMALL_HASH, BIG_HASH
            k = mix(hh / bh, 1.316 / 2.5, near)
            cx = mix(hx + hw / 2 - 68, ((bx + bw / 2) * 1.316 - 78.5) / 2.5, near)
            cy = mix(hy + hh / 2 - 38, ((by + bh / 2) * 1.316 - 76) / 2.5, near)
            body = (f'<g transform="translate(-68 -38)" opacity="{max(0, 1 - near * 2.2):.3f}">{lines}</g>'
                    f'<path transform="translate({cx - (bx + bw / 2) * k:.3f} {cy - (by + bh / 2) * k:.3f}) scale({k:.4f})" '
                    f'd="{big_hash}" fill="url(#k)"/>')
        out.append(f'<g transform="translate({mix(x0, x1, near) + dx * f:.3f} {mix(y0, y1, near) + dy * f:.3f}) '
                   f'rotate({mix(r0, r1, near) + dr * f:.3f}) scale({scale:.4f})" filter="url(#s)">'
                   f'<rect width="120" height="168" rx="{rx:.2f}" fill="url(#{fill})"/>'
                   f'<rect x=".5" y=".5" width="119" height="167" rx="{rx - .5:.2f}" fill="none" stroke="#fff" '
                   f'stroke-opacity=".5" stroke-width="{1.2 / scale:.3f}"/>{body}</g>')
    return "".join(out)


def main():
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else brand.OUT / "logo.gif"
    lines = brand.front(heading=False)
    big_hash = brand.hash_path(112, brand.SX + brand.SW / 2, brand.SY + brand.SH / 2)
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)

        def draw(i):
            drawing = brand.svg(brand.mark_body(sheets=pages(*pose(i / FPS), big_hash, lines)), 840, 840, vb="92 92 840 840")
            (folder / f"{i:03d}.svg").write_text(drawing, encoding="utf-8")
            subprocess.run(["rsvg-convert", "-w", str(2 * SIDE), "-h", str(2 * SIDE), str(folder / f"{i:03d}.svg"),
                            "-o", str(folder / f"{i:03d}.png")], check=True)

        with ThreadPoolExecutor(4) as pool:
            list(pool.map(draw, range(int(SECONDS * FPS))))
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(FPS), "-i", str(folder / "%03d.png"), "-vf",
                        f"scale={SIDE}:{SIDE}:flags=lanczos,split[a][b];[a]palettegen=reserve_transparent=1[p];"
                        "[b][p]paletteuse=dither=none:alpha_threshold=128:diff_mode=rectangle",
                        "-loop", "0", str(target)], check=True)


if __name__ == "__main__":
    main()
