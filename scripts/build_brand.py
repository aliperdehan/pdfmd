#!/usr/bin/env python3
"""Build the pdfmd logo files from one source of geometry.

    python3 scripts/build_brand.py            # SVGs into docs/brand/
    python3 scripts/build_brand.py --render   # also the macOS icon and PNGs into gui/mac/Resources/

The mark is three tilted sheets on a tile; the front sheet carries a `#`
heading, a bar and text lines.  Below 48 px the front sheet shows the `#`
alone, in drawings made for their size: `mark-small.svg` for 32 px (it serves
the other small sizes too) and `mark-24.svg` keep the tilted sheets.  At 32 px the
`#` leans with its sheet, a little soft; at 24 px it has level bars on whole
pixels between slanted uprights, since a bar that slopes by less than a pixel
smears over two rows.  `mark-16.svg` has no room for either: straight sheets,
all on whole pixels.  The animated mark of the
README is made by scripts/brand_gif.py.  The wordmark pairs an italic `pdf`
(STIX Two, the default math font) with a bold monospace `md` (JetBrains Mono,
the default code font): the same pairing as `$\\mathit{pdf}$`md``.

All lettering is outlined from the fonts (both under the SIL Open Font
License), so the SVGs do not depend on any installed font.  Font files are
looked up in the usual folders; set PDFMD_BRAND_FONTS to a folder to add one.

Needs fontTools; `--render` also needs rsvg-convert and, for the .icns,
macOS's iconutil.  Nothing here is imported by pdfmd itself.
"""
from __future__ import annotations

import argparse
import glob
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "brand"
RES = ROOT / "gui" / "mac" / "Resources"

# colours: the letters and the one-colour marks
NAVY, CREAM = "#22304A", "#F4F1EA"
BLUE, BLUE_ON_DARK = "#3B5F99", "#8AA9D6"
# colours: the mark; pairs run from top to bottom
TILE, TEAL, ROSE = ("#3A507C", "#1A253E"), ("#67C2C0", "#369194"), ("#E7879C", "#BB5472")
SHEET, HASH = ("#FFFFFF", "#F2EDE0"), ("#3F6FC4", "#28498F")
BAR, GREY, SMALL_BLUE = "#3563B0", "#BDB6A6", "#2F5CAB"

# sheet geometry on the 256 x 256 tile (the "V2" proportions)
SX, SY, SW, SH, SR = 68, 38, 120, 168, 11
TILT = (-16, -6, 6)           # back, middle, front, about the tile's centre
TILE_R = 58                   # corner of the 16 px tile
MONO_TILT = (-22, -9, 6)      # the one-colour mark is fanned wider
MONO_GAP = 7

# the # of the 32 px drawing, on the 256 x 256 tile: it leans with its sheet, and is placed so that its bars smear least
HASH_32 = ("M103.02 162.88 106.83 141.6H98.32V132.08H108.4L111.87 111.92H102.24V102.4H113.55L117.36 81.12H127.22L123.41 102.4H139.31L143.12 "
           "81.12H152.98L149.17 102.4H157.68V111.92H147.49L144.02 132.08H153.76V141.6H142.34L138.64 162.88H128.78L132.59 141.6H116.58L112.88 162.88Z"
           "M118.26 132.08H134.16L137.63 111.92H121.73Z")
HASH_32_AT = "translate(3.125 3.25) scale(.1005859) rotate(5 128 128) translate(-25.6 -20) scale(1.2)"

SMALL_BELOW = 48              # px: below this the front sheet shows the # only, drawn for the size
# macOS draws the tile at 824 of 1024 px with a margin round it
ICON_CANVAS, ICON_TILE = 1024, 824
ICON_EDGE = (ICON_CANVAS - ICON_TILE) // 2
# the tile's outline on that canvas, with macOS's soft corners
OUTLINE = ("M330 100H694C845.8 100 924 178.2 924 330V694C924 845.8 845.8 924 694 924"
           "H330C178.2 924 100 845.8 100 694V330C100 178.2 178.2 100 330 100Z")

FONT_DIRS = [Path.home() / "Library" / "Fonts", Path("/System/Library/Fonts/Supplemental"),
             Path("/Library/Fonts"), Path.home() / ".fonts", Path("/usr/share/fonts/truetype"),
             Path("/usr/share/fonts")]
if os.environ.get("PDFMD_BRAND_FONTS"):
    FONT_DIRS.insert(0, Path(os.environ["PDFMD_BRAND_FONTS"]))
_fonts: dict[str, TTFont] = {}


def font(name: str) -> TTFont:
    if name not in _fonts:
        for d in FONT_DIRS:
            hit = next(d.rglob(glob.escape(name)), None) if d.is_dir() else None
            if hit:
                _fonts[name] = TTFont(str(hit))
                break
        else:
            sys.exit(f"font file {name} not found (set PDFMD_BRAND_FONTS to its folder)")
    return _fonts[name]


ITALIC = "STIXTwoText-Italic.ttf"
MONO_BOLD = "JetBrainsMono-Bold.ttf"
MONO_REG = "JetBrainsMono[wght].ttf"      # default instance = Regular


def glyph_path(fname: str, ch: str, size: float, x: float, y: float):
    """(svg path data, advance, bbox) of one character set at baseline (x, y)."""
    f = font(fname)
    gs = f.getGlyphSet()
    name = f.getBestCmap()[ord(ch)]
    upem = f["head"].unitsPerEm
    k = size / upem
    pen = SVGPathPen(gs)
    gs[name].draw(TransformPen(pen, (k, 0, 0, -k, x, y)))
    bp = BoundsPen(gs)
    gs[name].draw(bp)
    b = bp.bounds
    box = None if b is None else (x + b[0] * k, y - b[3] * k, x + b[2] * k, y - b[1] * k)
    return pen.getCommands(), gs[name].width * k, box


def text_path(fname: str, s: str, size: float, x: float, y: float, track: float = 0.0):
    """One path for a string, outlined; returns (d, end x)."""
    ds = []
    for ch in s:
        d, adv, _ = glyph_path(fname, ch, size, x, y)
        ds.append(d)
        x += adv + track
    return " ".join(ds), x - track


def hash_path(size: float, cx: float, cy: float):
    """The # of the mark, outlined and centred on (cx, cy)."""
    _, _, b = glyph_path(MONO_BOLD, "#", size, 0, 0)
    d, _, _ = glyph_path(MONO_BOLD, "#", size, cx - (b[0] + b[2]) / 2, cy - (b[1] + b[3]) / 2)
    return d


def fade(name: str, pair: tuple[str, str], opacity: tuple[str, str] | None = None) -> str:
    """A gradient from top to bottom, used as url(#name)."""
    stops = (f'<stop offset="{i}" stop-color="{c}"' + (f' stop-opacity="{opacity[i]}"' if opacity else "") + "/>"
             for i, c in enumerate(pair))
    return f'<linearGradient id="{name}" x1="0" y1="0" x2="0" y2="1">{"".join(stops)}</linearGradient>'


def sheet(fill: str, rot: float, inner: str = "") -> str:
    """One tilted sheet: its shadow, a light edge and what stands on it."""
    return (f'<g transform="rotate({rot} 128 128)" filter="url(#s)">'
            f'<rect x="{SX}" y="{SY}" width="{SW}" height="{SH}" rx="{SR}" fill="url(#{fill})"/>'
            f'<rect x="{SX + .6}" y="{SY + .6}" width="{SW - 1.2:g}" height="{SH - 1.2:g}" rx="{SR - .6:g}" '
            f'fill="none" stroke="#fff" stroke-opacity="0.5" stroke-width="1.2"/>{inner}</g>')


def front(heading: bool = True) -> str:
    """# (unless `heading` is off) + heading bar + three text lines (scaled from the 104 x 146 original)."""
    s = SW / 104
    X = lambda v: SX + (v - 76) * s
    Y = lambda v: SY + (v - 50) * s
    h, _, _ = glyph_path(MONO_BOLD, "#", 52 * s, X(90), Y(116))
    bits = [f'<path d="{h}" fill="url(#k)"/>' if heading else "",
            f'<rect x="{X(128):.2f}" y="{Y(94):.2f}" width="{38*s:.2f}" height="{8*s:.2f}" rx="{4*s:.2f}" fill="{BAR}"/>']
    for yy, ww in ((134, 76), (150, 76), (166, 46)):
        bits.append(f'<rect x="{X(90):.2f}" y="{Y(yy):.2f}" width="{ww*s:.2f}" height="{6*s:.2f}" '
                    f'rx="{3*s:.2f}" fill="{GREY}"/>')
    return "".join(bits)


def mark_body(rim: bool = True, sheets: str = "") -> str:
    """The mark on the 1024 px canvas of macOS, margin included; `rim` is the light line round the tile, `sheets` replaces the pile."""
    defs = (fade("t", TILE) + fade("a", TEAL) + fade("b", ROSE) + fade("w", SHEET) + fade("k", HASH)
            + fade("r", ("#fff", "#fff"), ("0.55", "0.15")) + f'<clipPath id="c"><path d="{OUTLINE}"/></clipPath>'
            '<filter id="s" x="-20%" y="-20%" width="140%" height="150%"><feGaussianBlur in="SourceAlpha" stdDeviation="5"/>'
            '<feOffset dy="3.5"/><feComponentTransfer><feFuncA type="linear" slope=".4"/></feComponentTransfer>'
            '<feMerge><feMergeNode/><feMergeNode in="SourceGraphic"/></feMerge></filter>')
    sheets = sheets or sheet("a", TILT[0]) + sheet("b", TILT[1]) + sheet("w", TILT[2], front())
    edge = f'<path d="{OUTLINE}" fill="none" stroke="url(#r)" stroke-width="14"/>' if rim else ""
    return (f'<defs>{defs}</defs><g clip-path="url(#c)"><path d="{OUTLINE}" fill="url(#t)"/>'
            f'<g transform="translate({ICON_EDGE} {ICON_EDGE}) scale({ICON_TILE / 256})">{sheets}</g>{edge}</g>')


def mark_at(x: float, y: float, side: float) -> str:
    """The mark inside another drawing: its tile, without the margin, `side` wide at (x, y)."""
    k = side / ICON_TILE
    return f'<g transform="translate({x - ICON_EDGE * k:.3f} {y - ICON_EDGE * k:.3f}) scale({k:.5f})">{mark_body()}</g>'


def px(x: float, y: float, w: float, h: float, fill: str, r: float = 0) -> str:
    round_ = f' rx="{r:g}"' if r else ""
    return f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}"{round_} fill="{fill}"/>'


def small_sheets(size: int, w: float, h: float, tilt: tuple[float, float, float]) -> str:
    c = size / 2
    return "".join(f'<rect x="{c - w / 2:g}" y="{c - h / 2:g}" width="{w:g}" height="{h:g}" rx="1.2" '
                   f'transform="rotate({t:g} {c:g} {c:g})" fill="url(#{f})"/>' for t, f in zip(tilt, "abw"))


def small_hash(x: int, y: int, w: int, h: int, bar: int, bars: tuple[int, int], upright: float,
               uprights: tuple[float, float], lean: float) -> str:
    """A slanted # whose bars lie level on whole pixels, the upper one a pixel to the right; `lean` is how far the uprights' tops stand to the right."""
    legs = "".join(f'<path d="M{x + a:g} {y + h}L{x + a + lean:g} {y}h{upright:g}L{x + a + upright:g} {y + h}Z" '
                   f'fill="{SMALL_BLUE}"/>' for a in uprights)
    return legs + px(x + 1, y + bars[0], w, bar, SMALL_BLUE) + px(x, y + bars[1], w, bar, SMALL_BLUE)


def pixel_body(size: int, inset: int = 0) -> str:
    """The mark drawn for `size` pixels, one unit a pixel.

    24 and 32 stand in macOS's margin; 16 fills its square, or stands `inset` pixels in from the edge."""
    defs = f'<defs>{fade("t", TILE)}{fade("a", TEAL)}{fade("b", ROSE)}{fade("w", SHEET)}</defs>'
    if size == 32:
        return (defs.replace("</defs>", fade("k", HASH) + "</defs>") + px(3, 3, 26, 26, "url(#t)", 6.5)
                + small_sheets(32, 14, 19.5, (-19, -8, 5)) + f'<path transform="{HASH_32_AT}" d="{HASH_32}" fill="url(#k)"/>')
    if size == 24:
        return (defs + px(2, 2, 20, 20, "url(#t)", 5) + small_sheets(24, 11.4, 15.4, (-20, -9, 5))
                + small_hash(8, 8, 7, 8, 1, (2, 5), 1.2, (1, 4), 1.3))
    side, teal, rose = size - 2 * inset, TEAL[0], ROSE[0]
    return (f'<defs>{fade("t", TILE)}</defs>' + px(inset, inset, side, side, "url(#t)", TILE_R * side / 256)
            + px(3, 4, 2, 7, teal) + px(11, 6, 2, 6, teal) + px(4, 3, 2, 9, rose) + px(5, 2, 5, 2, rose)
            + px(5, 3, 7, 10, SHEET[0], .5)
            + px(7, 5, 1, 6, BAR) + px(9, 5, 1, 6, BAR) + px(6, 6, 5, 1, BAR) + px(6, 9, 5, 1, BAR))


def pixel_svg(size: int, inset: int = 0) -> str:
    return svg(pixel_body(size, inset), size, size, title="pdfmd")


def svg(body: str, w: float, h: float, vb: str | None = None, title: str = "") -> str:
    t = f"<title>{title}</title>" if title else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb or f"0 0 {w} {h}"}" width="{w:g}" height="{h:g}">'
            f"{t}{body}</svg>\n")


def mono_body(ink: str, tile: str = "") -> str:
    """Three sheets in one colour with gaps between them and the # cut out."""
    def ms(rot, gap, inner=""):
        g = (f'<rect x="{SX}" y="{SY}" width="{SW}" height="{SH}" rx="{SR}" fill="#000" stroke="#000" '
             f'stroke-width="{gap}"/>') if gap else ""
        return (f'<g transform="rotate({rot} 128 128)">{g}<rect x="{SX}" y="{SY}" width="{SW}" height="{SH}" '
                f'rx="{SR}" fill="#fff"/>{inner}</g>')
    cut = f'<path d="{hash_path(112, SX + SW / 2, SY + SH / 2)}" fill="#000"/>'
    mask = ('<mask id="m" maskUnits="userSpaceOnUse" x="0" y="0" width="256" height="256">'
            '<rect width="256" height="256" fill="#000"/>' + ms(MONO_TILT[0], 0) + ms(MONO_TILT[1], MONO_GAP)
            + ms(MONO_TILT[2], MONO_GAP, cut) + "</mask>")
    return f'{tile}<defs>{mask}</defs><rect width="256" height="256" fill="{ink}" mask="url(#m)"/>'


def wordmark(ink: str, md: str, mark: bool = True) -> str:
    """`pdf` + `md`, with the mark (128 px) before them unless `mark` is off; returns a complete SVG."""
    d1, x = text_path(ITALIC, "pdf", 84, 150, 88)
    d2, x2 = text_path(MONO_BOLD, "md", 76, x + 4, 88, track=-3)
    left = 0 if mark else 146
    return svg((mark_at(0, 0, 128) if mark else "") + f'<path d="{d1}" fill="{ink}"/><path d="{d2}" fill="{md}"/>',
               x2 + 10 - left, 128, vb=f"{left} 0 {x2 + 10 - left:g} 128", title="pdfmd")


def social() -> str:
    """1280 x 640 social preview: the mark, the wordmark (large) and one line."""
    d1, x = text_path(ITALIC, "pdf", 190, 480, 360)
    d2, x2 = text_path(MONO_BOLD, "md", 172, x + 8, 360, track=-6)
    tag = " ".join(text_path(MONO_REG, line, 38, 484, y)[0]      # two lines, big enough for a 500 px unfurl
                   for line, y in (("One command from Markdown", 448), ("to a good-looking PDF.", 496)))
    body = (f'<rect width="1280" height="640" fill="{NAVY}"/>{mark_at(110, 150, 358)}'
            f'<path d="{d1}" fill="{CREAM}"/><path d="{d2}" fill="{BLUE_ON_DARK}"/>'
            f'<path d="{tag}" fill="#AEB6C6"/>')
    return svg(body, 1280, 640, title="pdfmd")


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    print("wrote", path.relative_to(ROOT))


def build_svgs() -> None:
    write(OUT / "mark.svg", svg(mark_body(), ICON_CANVAS, ICON_CANVAS, title="pdfmd"))
    write(OUT / "mark-small.svg", pixel_svg(32))
    write(OUT / "mark-24.svg", pixel_svg(24))
    write(OUT / "mark-16.svg", pixel_svg(16))
    write(OUT / "mark-mono.svg", svg(mono_body(NAVY), 256, 256, title="pdfmd"))
    write(OUT / "mark-mono-light.svg", svg(mono_body(CREAM), 256, 256, title="pdfmd"))
    write(OUT / "mark-menubar.svg", svg(mono_body(NAVY), 184, 204, vb="36 26 184 204", title="pdfmd"))
    write(OUT / "wordmark.svg", wordmark(NAVY, BLUE))
    write(OUT / "wordmark-dark.svg", wordmark(CREAM, BLUE_ON_DARK))
    write(OUT / "letters.svg", wordmark(NAVY, BLUE, mark=False))
    write(OUT / "letters-dark.svg", wordmark(CREAM, BLUE_ON_DARK, mark=False))
    write(OUT / "social-preview.svg", social())


def rsvg(src: Path, dst: Path, px: int) -> None:
    subprocess.run(["rsvg-convert", "-w", str(px), "-h", str(px), str(src), "-o", str(dst)], check=True)


def render() -> None:
    if not shutil.which("rsvg-convert"):
        sys.exit("--render needs rsvg-convert (brew install librsvg)")
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        full, small, tiny = td / "full.svg", td / "small.svg", td / "tiny.svg"
        # no rim: macOS 26 draws one of its own round every icon
        full.write_text(svg(mark_body(rim=False), ICON_CANVAS, ICON_CANVAS), encoding="utf-8")
        small.write_text(pixel_svg(32), encoding="utf-8")
        tiny.write_text(pixel_svg(16, inset=1), encoding="utf-8")
        iconset = td / "pdfmd.iconset"
        iconset.mkdir()
        for pt in (16, 32, 128, 256, 512):
            for scale in (1, 2):
                side = pt * scale
                src = tiny if side == 16 else small if side < SMALL_BELOW else full
                rsvg(src, iconset / f"icon_{pt}x{pt}{'@2x' if scale == 2 else ''}.png", side)
        RES.mkdir(parents=True, exist_ok=True)
        if shutil.which("iconutil"):
            subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(RES / "pdfmd.icns")], check=True)
            print("wrote", (RES / "pdfmd.icns").relative_to(ROOT))
        else:
            print("iconutil not found: .icns skipped")
        # menu-bar template image: black on transparent, 18 pt high (and 36 px for retina), cropped tight
        for px, name in ((18, "pdfmd-menubarTemplate.png"), (36, "pdfmd-menubarTemplate@2x.png")):
            subprocess.run(["rsvg-convert", "-h", str(px), str(OUT / "mark-menubar.svg"), "-o", str(RES / name)], check=True)
            print("wrote", (RES / name).relative_to(ROOT))
        subprocess.run(["rsvg-convert", "-w", "1280", "-h", "640", str(OUT / "social-preview.svg"),
                        "-o", str(OUT / "social-preview.png")], check=True)
        print("wrote", (OUT / "social-preview.png").relative_to(ROOT))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--render", action="store_true", help="also the .icns, the menu-bar PNGs and the social PNG")
    a = ap.parse_args()
    build_svgs()
    if a.render:
        render()


if __name__ == "__main__":
    main()
