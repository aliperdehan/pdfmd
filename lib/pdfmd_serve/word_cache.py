"""Private Word previews. The optional cache is never a source of build results."""

import base64
import hashlib
from pathlib import Path
import re
import tempfile
import threading

from .core import ApiError

_lock = threading.Lock()
_generation = 0


def _home(studio):
    from pdfmd_cache import cache_root

    folder = cache_root() / "word-pages"
    if folder.is_symlink() or folder.resolve().is_relative_to(studio.root):
        raise OSError("Unsafe cache folder")
    return folder


def _trim(folder, limit):
    if not folder.is_dir():
        return
    entries = []
    for file in folder.iterdir():
        if re.fullmatch(r"[0-9a-f]{64}\.page", file.name) and not file.is_symlink() and file.is_file():
            info = file.stat()
            entries.append((info.st_mtime_ns, file, info.st_size))
    for _, file, size in sorted(entries, reverse=True):
        if not limit or size > limit:
            file.unlink(missing_ok=True)
        else:
            limit -= size


def resize(studio, limit):
    if type(limit) is not int or not 0 <= limit <= 4096:
        raise ApiError(400, "cache", "Choose a whole number from 0 to 4096 MiB.")
    global _generation
    with _lock:
        _generation += 1
        _trim(_home(studio), limit * 1024 * 1024)
    return 200, {}


def _lookup(studio, page, data):
    from .programs import _run_probe_isolated

    try:
        folder = _home(studio)
        with _lock:
            generation = _generation
            _trim(folder, page.limit)
        if not page.limit:
            return None, None
        status, version = _run_probe_isolated(Path(page.program), ["--version"], 5)
        if status != "ok" or not version:
            return None, None
        digest = hashlib.sha256(data)
        digest.update(b"\0" + version.encode())
        path = folder / (digest.hexdigest() + ".page")
        with _lock:
            if not path.is_symlink() and path.is_file() and path.stat().st_size <= min(page.limit, 67108865):
                entry = path.read_bytes()
                if entry[:1] in (b"0", b"1") and entry[1:6] == b"%PDF-":
                    path.touch()
                    return None, {"pdf": base64.b64encode(entry[1:]).decode("ascii"), "omitted": entry[:1] == b"1"}
        return (path, generation), None
    except OSError:
        return None, None


def cached(studio, page, data, convert):
    destination, hit = _lookup(studio, page, data)
    if hit:
        return hit
    result = convert()
    if not destination:
        return result
    path, generation = destination
    folder = path.parent
    entry = (b"1" if result["omitted"] else b"0") + base64.b64decode(result["pdf"])
    if len(entry) <= page.limit:
        with _lock:
            if page.stop.is_set() or generation != _generation:
                return result
            pending = None
            try:
                folder.mkdir(mode=0o700, parents=True, exist_ok=True)
                with tempfile.NamedTemporaryFile(dir=folder, delete=False) as temp:
                    pending = Path(temp.name)
                    temp.write(entry)
                pending.replace(path)
                _trim(folder, page.limit)
            except OSError:
                pass
            finally:
                if pending is not None:
                    pending.unlink(missing_ok=True)
    return result
