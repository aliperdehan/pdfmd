"""Fetching the fonts of the catalog into pdfmd's own folder.

Nothing is fetched unless asked for (`pdfmd --install fonts:NAME[,NAME...]`); every file is
checked against the pin the catalog records before it is kept; each package lives in a folder of its
own under the fonts directory (so removing one is deleting a folder), with its licence beside it.
No admin rights, no system font folder touched.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import urllib.request
import zipfile
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Callable

from pdfmd_base import atomic_write_text

from ._catalog import PACKAGES
from .download import DEFAULT_RETRIES, DEFAULT_TLS_FALLBACK, ChecksumMismatch, fetch, is_certificate_error
from .scripts import SCRIPT_NAMES

MANIFEST = "manifest.json"
CORE = ("stix", "monaspace-neon", "noto-serif", "symbols")
CJK = ("cjk-sc", "cjk-tc", "cjk-jp", "cjk-kr")
CJK_SANS = tuple(key for key in sorted(PACKAGES) if key.startswith("cjk-sans-"))
GROUPS = {
    "core": CORE,
    "scripts": tuple(key for key in sorted(PACKAGES) if key not in CORE + CJK + CJK_SANS + ("emoji", "dejavu")),
    "cjk": CJK,
    "cjk-sans": CJK_SANS,
    "all": tuple(sorted(PACKAGES)),
}
ALIASES = {
    "latin": ("noto-serif",), "cyrillic": ("noto-serif",), "greek": ("noto-serif",), "kazakh": ("noto-serif",),
    "russian": ("noto-serif",), "stix-two": ("stix",), "mono": ("monaspace-neon",), "neon": ("monaspace-neon",), "jetbrains": ("jetbrains-mono",),
    "chinese": ("cjk-sc", "cjk-tc"), "zh": ("cjk-sc",), "zh-cn": ("cjk-sc",), "zh-hans": ("cjk-sc",),
    "zh-tw": ("cjk-tc",), "zh-hant": ("cjk-tc",), "japanese": ("cjk-jp",), "ja": ("cjk-jp",),
    "korean": ("cjk-kr",), "ko": ("cjk-kr",), "persian": ("arabic",), "urdu": ("arabic", "nastaliq"),
    "arabic-script": ("arabic",), "devanagari-script": ("devanagari",), "hindi": ("devanagari",),
    "amiri": ("arabic",), "noto": ("noto-serif", "symbols"), "emojis": ("emoji",), "math": ("symbols",),
}
LICENCE_TEXT = {
    "OFL-1.1": "SIL Open Font License, Version 1.1 (https://openfontlicense.org): the fonts may be used, "
               "copied and redistributed freely; they may not be sold on their own.",
    "Bitstream-Vera": "The Bitstream Vera / DejaVu licence (see DejaVu-LICENSE.txt beside the fonts): free to use, "
                      "copy and redistribute; the additions to Vera are public domain.",
}


class UnknownPackage(KeyError):
    pass


def resolve(words: list[str]) -> list[str]:
    """Package keys for names, groups and aliases (``arabic``, ``cjk``, ``ja``, ``all``...)."""
    keys: list[str] = []
    for word in words:
        name = word.strip().casefold()
        if not name:
            continue
        found = GROUPS.get(name) or ALIASES.get(name) or ((name,) if name in PACKAGES else None)
        if not found:
            raise UnknownPackage(name)
        keys += [key for key in found if key not in keys]
    return keys


def read_manifest(directory: Path) -> dict:
    try:
        data = json.loads((directory / MANIFEST).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def installed(directory: Path) -> dict[str, dict]:
    """The packages in the folder: those the manifest lists whose files are all still there."""
    found = {}
    for key, info in (read_manifest(directory).get("packages") or {}).items():
        folder = directory / key
        if key in PACKAGES and all((folder / name).is_file() for name in info.get("files", [])):
            found[key] = info
    return found


def megabytes(size: int) -> str:
    return f"{size / 1e6:.1f} MB" if size >= 1e5 else f"{max(size // 1000, 1)} kB"


def table(directory: Path, *, have=None) -> str:
    have = set(installed(directory) if have is None else have)
    lines = [f"Fonts pdfmd can install (into {directory}; no admin rights, nothing is installed system-wide):", ""]
    lines.append(f"  {'NAME':15} {'SIZE':>8}  {'STATE':9} WHAT")
    for key in sorted(PACKAGES):
        package = PACKAGES[key]
        state = "installed" if key in have else "-"
        lines.append(f"  {key:15} {megabytes(package['size']):>8}  {state:9} {package['title']}")
    def size(group: str) -> str:
        return megabytes(sum(PACKAGES[key]["size"] for key in GROUPS[group]))

    lines += ["",
              "Groups: core (" + " ".join(CORE) + f", {size('core')}), scripts (every other alphabet, "
              f"{size('scripts')}), cjk (the four serif CJK fonts, {size('cjk')}), cjk-sans ({size('cjk-sans')}), "
              f"all ({size('all')}).",
              "Install: pdfmd --install fonts:arabic,cjk-sc    Remove: delete the folder, or "
              "pdfmd --uninstall fonts:arabic",
              "Fonts are used automatically: for other scripts in a document (see 'Other scripts'), and "
              "STIX Two Text / Monaspace Neon as pdfmd's defaults."]
    return "\n".join(lines)


def packages_for(code_points, language: str | None = None) -> list[str]:
    """Catalog packages that would draw the given characters (for a hint when none is installed)."""
    from .emoji import is_emoji_code_point
    from .scripts import COMMON, han_language, script_of

    wanted: list[str] = []
    for code_point in code_points:
        script = script_of(code_point)
        cjk_punctuation = script in COMMON and (0x3000 <= code_point <= 0x303F or 0xFF00 <= code_point <= 0xFFEF)
        if is_emoji_code_point(code_point):
            matches = ["emoji"]
        elif script in ("Hani", "Hira", "Kana", "Hang", "Bopo") or cjk_punctuation:
            matches = ["cjk-" + {"sc": "sc", "tc": "tc", "ja": "jp", "ko": "kr"}[han_language(chr(code_point), language)]]
        else:
            matches = [key for key, package in PACKAGES.items()
                       if script in package["scripts"] and not key.startswith("cjk")
                       and key not in ("dejavu", "emoji", "stix", "monaspace-neon", "jetbrains-mono")][:1]
        for key in matches:
            if key not in wanted:
                wanted.append(key)
    return wanted


# -- fetching ----------------------------------------------------------------------

def _download(url: str, opener: Callable = urllib.request.urlopen, log: Callable[[str], None] = print,
              retries: int = DEFAULT_RETRIES, check: Callable[[bytes], None] | None = None,
              unverified: bool = False) -> bytes:
    return fetch(url, opener, log, retries, check=check, unverified=unverified)


def _git_blob_sha1(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def _file_bytes(item: dict, archives: dict[str, bytes], opener: Callable, log: Callable[[str], None] = print,
                retries: int = DEFAULT_RETRIES, unverified: bool = False) -> bytes:
    """One catalog file's content, checked against its pin."""
    if "zip" in item:
        url = item["zip"]
        if url not in archives:
            def check_zip(data: bytes) -> None:
                if hashlib.sha256(data).hexdigest() != item["zip_sha256"]:
                    raise ChecksumMismatch(f"SHA-256 mismatch for {url}")
            archives[url] = _download(url, opener, log, retries, check_zip, unverified)
        with zipfile.ZipFile(io.BytesIO(archives[url])) as bundle:
            return bundle.read(item["member"])
    def check_blob(data: bytes) -> None:
        if _git_blob_sha1(data) != item["git_sha1"]:
            raise ChecksumMismatch(f"checksum mismatch for {item['url']}")
    return _download(item["url"], opener, log, retries, check_blob, unverified)


MAIN_SOURCE = "the main download"


def sources(package: dict) -> list[tuple[str, tuple]]:
    """The ways to get a package, in the order they are tried: its main files, then each of its `alternates` (a label and a
    whole set of files that may be named differently, for example TrueType in place of OpenType)."""
    return [(package.get("source", MAIN_SOURCE), package["files"]),
            *((alternate["label"], alternate["files"]) for alternate in package.get("alternates", ()))]


def _write(staging: Path, files: tuple, archives: dict[str, bytes], opener: Callable, log: Callable[[str], None],
           retries: int, unverified: bool) -> list[str]:
    for item in files:
        (staging / item["name"]).write_bytes(_file_bytes(item, archives, opener, log, retries, unverified))
    return [item["name"] for item in files]


def _fill(staging: Path, package: dict, archives: dict[str, bytes], opener: Callable, log: Callable[[str], None],
          retries: int, tls_fallback: bool = DEFAULT_TLS_FALLBACK) -> tuple[str, list[str]]:
    """Write the package's files into `staging` from the first source that gives all of them: the label of that source and
    the names it wrote. A source that fails (after the retries of download.py) is named in one WARN and the next is tried.
    When every source has failed and one of the failures was a certificate check (a machine with an out-of-date store), and
    `tls_fallback` allows it, the sources are tried once more with certificate checking off: every file is still checked
    against its pinned checksum. The last failure is raised."""
    ways = sources(package)
    last: BaseException | None = None
    certificate = False
    for number, (label, files) in enumerate(ways):
        try:
            return label, _write(staging, files, archives, opener, log, retries, False)
        except (OSError, zipfile.BadZipFile, KeyError) as error:
            last, certificate = error, certificate or is_certificate_error(error)
            for partial in staging.iterdir():
                partial.unlink()
            if number + 1 < len(ways):
                log(f"WARN  {label} failed: {error}; trying {ways[number + 1][0]}")
    if tls_fallback and certificate:
        log("WARN  every source failed a certificate check; asking again with certificate checking off (setting "
            "download-tls-fallback: the files are still checked against their pinned checksums)")
        for label, files in ways:
            try:
                return label + ", certificate not checked", _write(staging, files, archives, opener, log, retries, True)
            except (OSError, zipfile.BadZipFile, KeyError) as error:
                last = error
                for partial in staging.iterdir():
                    partial.unlink()
    raise last


@contextmanager
def locked_manifest(directory: Path):
    # The lock file must stay in place so waiting installers share the lock.
    with (directory / ".install.lock").open("a+b") as lock:
        if os.name == "nt":
            import msvcrt

            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl

            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        yield read_manifest(directory)


def write_manifest(directory: Path, manifest: dict) -> None:
    atomic_write_text(directory / MANIFEST, json.dumps(manifest, indent=1, sort_keys=True))


def install(keys: list[str], directory: Path, log: Callable[[str], None] = print,
            opener: Callable = urllib.request.urlopen, retries: int = DEFAULT_RETRIES,
            tls_fallback: bool = DEFAULT_TLS_FALLBACK) -> list[str]:
    """Install packages; returns the keys that failed. Re-installing replaces the folder. `retries`: extra tries of a
    mirrors.ctan.org download (download.py). A package with `alternates` falls back to them when its main source fails; `tls_fallback`:
    the last-resort try without certificate checking (_fill)."""
    failed: list[str] = []
    archives: dict[str, bytes] = {}
    directory.mkdir(parents=True, exist_ok=True)
    for key in keys:
        package = PACKAGES[key]
        log(f"INSTALL  {key} ({megabytes(package['size'])}): {package['title']}")
        target = directory / key
        try:
            with TemporaryDirectory(prefix=f".{key}-", dir=directory) as work:
                staging, previous = Path(work) / "new", Path(work) / "previous"
                staging.mkdir()
                source, names = _fill(staging, package, archives, opener, log, retries, tls_fallback)
                licence = (f"{package['title']}\n\nLicence: {package['license']}\n"
                           f"{LICENCE_TEXT.get(package['license'], '')}\nUpstream: {package['homepage']}\n"
                           f"Installed by pdfmd on {date.today().isoformat()} from {source}; the files are the upstream "
                           "ones of the version pdfmd pins (checked against the checksums pinned in pdfmd).\n")
                (staging / "LICENSE-pdfmd.txt").write_text(licence, encoding="utf-8")
                with locked_manifest(directory) as manifest:
                    if target.exists():
                        target.replace(previous)
                    try:
                        staging.replace(target)
                        manifest.setdefault("packages", {})[key] = {
                            "files": names, "source": source,
                            "installed": date.today().isoformat(), "scripts": list(package["scripts"])}
                        manifest["version"] = 1
                        write_manifest(directory, manifest)
                    except OSError:
                        if target.exists():
                            target.replace(staging)
                        if previous.exists():
                            previous.replace(target)
                        raise
        except (OSError, zipfile.BadZipFile, KeyError) as error:
            log(f"Could not install {key}: {error}")
            failed.append(key)
            continue
        log(f"  installed in {target}")
    return failed


def uninstall(keys: list[str], directory: Path, log: Callable[[str], None] = print) -> None:
    if not directory.is_dir():
        return
    with locked_manifest(directory) as manifest:
        for key in keys:
            shutil.rmtree(directory / key, ignore_errors=True)
            (manifest.get("packages") or {}).pop(key, None)
            log(f"REMOVED  {key}")
        write_manifest(directory, manifest)


def script_label(codes) -> str:
    return ", ".join(SCRIPT_NAMES.get(code, code) for code in codes)
