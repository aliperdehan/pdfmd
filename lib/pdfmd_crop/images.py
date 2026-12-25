"""Draw PDF pages as picture files or a multipage TIFF or PostScript file."""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

from . import CropError, ghostscript, rendering, tools

KINDS = ("png", "jpg", "tiff", "eps", "ps", "svg", "webp")
ONE_FILE = ("tiff", "ps")   # formats that hold all the pages in one file
DEFAULT_DPI = 300   # pixels per inch of a PNG or JPEG; `--image-dpi`
DEFAULT_QUALITY = 90   # JPEG quality, 1-100; `--image-quality`
PAGE_NUMBER_WIDTH = 3


def check_page_folder(directory: Path) -> None:
    if directory.is_symlink():
        raise CropError(f"linked picture page folder {directory.name!r} is refused")


def written_pages(target: Path, kind: str, folder: bool):
    """The files that are there already under the names a multi-page export gives its pages."""
    directory = target.with_suffix("") if folder else target.parent
    if kind not in KINDS or kind in ONE_FILE or not directory.is_dir():
        return
    prefix = "" if folder else target.stem + "-"
    for path in directory.iterdir():
        number = path.stem[len(prefix):]
        if len(number) < PAGE_NUMBER_WIDTH or not number.isascii() or not number.isdecimal():
            continue
        expected = directory / f"{prefix}{number}{target.suffix}"
        if path.name.casefold() == expected.name.casefold() and os.path.lexists(expected):
            yield expected


def existing_page(target: Path, kind: str, folder: bool, *, protected=False, check_existing=True) -> Path | None:
    """Find a destination shaped like one of a multi-page export's files."""
    if kind not in KINDS or kind in ONE_FILE:
        return None
    if folder and protected:
        check_page_folder(target.with_suffix(""))
    return next(written_pages(target, kind, folder), None) if check_existing else None


def _pages(pdf: Path) -> int:
    try:
        from pypdf import PdfReader
    except ImportError as error:
        raise CropError("Picture exports need pypdf (pip install pypdf)") from error
    try:
        count = len(PdfReader(str(pdf)).pages)
    except Exception as error:  # pypdf raises several errors for unreadable PDFs
        raise CropError(f"{pdf.name} is not a readable PDF ({error})") from error
    if not count:
        raise CropError(f"{pdf.name} has no pages")
    return count


def pictures(pdf: Path, target: Path, kind: str, dpi: float = DEFAULT_DPI, quality: int = DEFAULT_QUALITY,
             folder: bool = True, *, background=None, protected=False, rewrite=True) -> list[Path]:
    """Draw every page of `pdf` as `kind` ("png", "jpg" or "svg"). One page is written to `target`; several go into a folder
    named like `target` without its suffix, as `001.png`, `002.png`... (zero-padded so they sort); with `folder` off
    they are written beside it as `NAME-001.png`... Returns the files written. Raises CropError."""
    if kind not in KINDS:
        raise CropError(f"cannot draw a PDF as {kind}: {', '.join(KINDS)} only")
    if dpi <= 0:
        raise CropError("--image-dpi takes a number above 0")
    if not 1 <= quality <= 100:
        raise CropError("--image-quality takes a number from 1 to 100")
    count = _pages(pdf)
    width = max(PAGE_NUMBER_WIDTH, len(str(count)))
    folder_of_pages = target.with_suffix("")
    if count == 1 or kind in ONE_FILE:
        names = [target]
    elif folder:
        names = [folder_of_pages / f"{number:0{width}d}{target.suffix}" for number in range(1, count + 1)]
    else:
        names = [target.with_name(f"{target.stem}-{number:0{width}d}{target.suffix}") for number in range(1, count + 1)]
    from pdfmd_base import atomic_file
    from pdfmd_output import stale

    derived_folder = protected and names[0].parent != target.parent
    if derived_folder:
        check_page_folder(folder_of_pages)
    for name in names:
        stale.remember(name, sources=(pdf,))
    with tempfile.TemporaryDirectory(prefix="pdfmd-pictures-") as scratch:
        work = Path(scratch)
        if background is not None:
            from pdfmd_crop.colour import colour_for, matte
            if colour := colour_for(background):
                painted = work / "background.pdf"
                matte(pdf, painted, colour)
                pdf = painted
        if kind in ("tiff", "eps", "ps"):
            gs = ghostscript()
            if gs is None:
                raise CropError(f"--to {kind} needs Ghostscript (brew install ghostscript, apt install ghostscript)")
            device = {"tiff": ["-sDEVICE=tiff24nc", "-sCompression=lzw", f"-r{dpi:g}"], "eps": ["-sDEVICE=eps2write"],
                      "ps": ["-sDEVICE=ps2write"]}[kind]
            pattern = "pages." + kind if kind in ONE_FILE else "page-%d." + kind
            done = tools.run([gs, "-q", "-dBATCH", "-dNOPAUSE", "-dUseCropBox", *device, f"-sOutputFile={work / pattern}", str(pdf)])
            made = [work / pattern] if kind in ONE_FILE else [work / f"page-{number}.{kind}" for number in range(1, count + 1)]
            if done.returncode != 0 or not all(path.is_file() for path in made):
                detail = (done.stderr.strip().splitlines() or ["no picture was made"])[-1]
                raise CropError(f"could not draw {pdf.name} as {kind}: {detail}")
        else:
            gs = ghostscript()
            made = [work / f"page-{number}.{kind}" for number in range(1, count + 1)]
            for number, path in enumerate(made, 1):
                if kind == "png":
                    rendering.png(pdf, path, number, dpi, gs)
                elif kind == "webp":
                    from pdfmd_crop.colour import webp
                    png = path.with_suffix(".png")
                    rendering.png(pdf, png, number, dpi, gs)
                    webp(png, path, quality)
                elif kind == "svg":
                    rendering.svg(pdf, path, number, gs)
                else:
                    if gs is None:
                        raise CropError("--to jpg needs Ghostscript (brew install ghostscript, apt install ghostscript)")
                    rendering.gs_page(gs, pdf, path, number, "jpeg", f"-dJPEGQ={quality}",
                                      "-dTextAlphaBits=4", "-dGraphicsAlphaBits=4", f"-r{dpi:g}")
        for source, name in zip(made, names):
            try:
                if derived_folder:
                    check_page_folder(name.parent)
                name.parent.mkdir(parents=True, exist_ok=True)
                if protected:
                    with atomic_file(name, replace=rewrite, follow_symlinks=False) as temporary:
                        shutil.copyfile(source, temporary)
                        if derived_folder:
                            check_page_folder(name.parent)
                else:
                    shutil.move(str(source), str(name))
            except OSError as error:
                if protected and isinstance(error, FileExistsError):
                    raise CropError(f"{name.name} already exists. Use --rewrite to replace it or choose another -o path.") from error
                raise CropError(f"could not write {name}: {error}") from error
    return names
