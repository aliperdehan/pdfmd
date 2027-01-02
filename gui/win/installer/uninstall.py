"""Optional per-user cleanup before Inno removes Colophon's Python."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import sys

MARK = ".pdfmd-program"


def ordinary(path):
    # Also reject Windows junctions and cloud reparse points.
    info = path.lstat()
    return not (stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400)


def verified(path, expected):
    if not path.is_file() or not ordinary(path):
        return False
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest() == expected


def tree(folder):
    mark = folder / MARK
    if not folder.is_dir() or not ordinary(folder) or not mark.is_file() or not ordinary(mark):
        return
    try:
        files = json.loads(mark.read_text(encoding="utf-8"))
    except ValueError:
        return  # Older, unitemised receipt.
    if not isinstance(files, dict):
        return
    # Never use a receipt entry as a path. Only visit real children.
    parents = set()
    for root, dirs, names in os.walk(folder):
        here = Path(root)
        dirs[:] = [name for name in dirs if ordinary(here / name)]
        for name in names:
            file = here / name
            expected = files.get(file.relative_to(folder).as_posix())
            if file != mark and expected and verified(file, expected):
                file.unlink()
                parent = here
                while parent != folder:
                    parents.add(parent)
                    parent = parent.parent
    mark.unlink()
    for directory in sorted(parents, key=lambda p: len(p.parts), reverse=True) + [folder]:
        if not any(directory.iterdir()):
            directory.rmdir()


def clean(home, *, settings, programs):
    if not ordinary(home):
        return
    app = home / "Colophon"
    if settings and app.is_dir() and ordinary(app):
        for name in ("settings.json", "page-settings.json", "window.json", "first-start.txt"):
            path = app / name
            if path.is_file() and ordinary(path):
                path.unlink()
    if not programs:
        return
    tools = home / "pdfmd" / "bin"
    if not tools.parent.is_dir() or not ordinary(tools.parent) or not tools.is_dir() or not ordinary(tools):
        return
    for name in ("pandoc.exe", "typst.exe", "tectonic.exe"):
        receipt = tools / ("." + name + MARK)
        if receipt.is_file() and ordinary(receipt) and verified(tools / name, receipt.read_text(encoding="ascii").strip()):
            (tools / name).unlink()
            receipt.unlink()
    for name in ("git", "qpdf"):
        tree(tools / name)


if __name__ == "__main__":
    clean(Path(os.environ["LOCALAPPDATA"]), settings="--settings" in sys.argv,
          programs="--programs" in sys.argv and not shutil.which("pdfmd"))
