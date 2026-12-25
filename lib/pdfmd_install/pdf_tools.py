"""System PDF tools. Previews never contact a package source."""
from __future__ import annotations

import os
import platform
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from pdfmd_base import core
from pdfmd_log import emit

# Homebrew formula and exact winget display name. Both MuPDF spellings
# request the tools, including mutool. Ghostscript has its own Windows setup.
PACKAGES = {
    "qpdf": ("qpdf", "QPDF"),
    "mutool": ("mupdf-tools", "MuPDF"),
    "ghostscript": ("ghostscript", None),
    "poppler": ("poppler", "Poppler"),
}
PACKAGES["mupdf"] = PACKAGES["mutool"]
GHOSTSCRIPT = "ArtifexSoftware/ghostpdl-downloads"
INSTALLER = "ghostscript-installer.exe"
WINDOWS_COMMAND = ".\\" + INSTALLER
TARGET = "system installer chooses the folder (pdfmd destination settings do not apply)"


def command(kind):
    formula, name = PACKAGES[kind]
    if sys.platform != "win32":
        return ["brew", "install", formula]
    if name is None:
        return [WINDOWS_COMMAND]
    return ["winget", "install", "--source", "winget", "--exact", "--name", name]


def advice(kind, otherwise):
    """What to run to get `kind`: this command where its installer can run (Homebrew, winget, or the Windows download of
    Ghostscript), else `otherwise`, a system command. Advice only: a system install always asks first."""
    program = command(kind)[0]
    return f"pdfmd --install {kind}" if program == WINDOWS_COMMAND or core.which(program) else otherwise


def preview(argv):
    if argv[0] == WINDOWS_COMMAND:
        return (f"Download gs<VERSION>w64.exe or gs<VERSION>w32.exe from github.com/{GHOSTSCRIPT}/releases/latest "
                f"(AGPL-3.0), verify SHA-256 and run in a temporary folder: {argv[0]}")
    return " ".join(argv)


def ghostscript_installer(argv):
    machine = platform.machine().casefold()
    if machine not in ("amd64", "x86_64", "x86", "i386", "i686"):
        raise ValueError(f"no Windows Ghostscript installer for {machine}")
    bits = "64" if machine in ("amd64", "x86_64") else "32"
    asset = core.release_asset_matching(GHOSTSCRIPT, rf"gs[0-9]+w{bits}\.exe")
    if not asset or not re.fullmatch("[0-9a-fA-F]{64}", asset[2]):
        raise ValueError(f"no checked {bits}-bit Windows Ghostscript release available")
    name, url, digest = asset
    prefix = f"https://github.com/{GHOSTSCRIPT}/releases/download/"
    if not re.fullmatch(re.escape(prefix) + r"[^/?#]+/" + re.escape(name), url):
        raise ValueError("unexpected Ghostscript release URL")
    print(f"Source: {url}\nSHA-256: {digest}", flush=True)
    with TemporaryDirectory() as folder:
        path = Path(folder) / INSTALLER
        core.download_file(url, path, digest)
        # On Windows cwd does not determine where CreateProcess looks for
        # the executable. Bind the displayed argv to the file we just checked.
        return subprocess.run(argv, executable=str(path), cwd=folder)


def install(kind, assume_yes):
    from http.client import HTTPException
    from pdfmd_setup.userpath import confirm

    def declined(message):
        emit("note", "pdf-tool-confirm", f"NOTE  --install {kind}: {message}", file=sys.stderr)

    argv = command(kind)
    print(f"INSTALL  {kind} ({TARGET})\n{preview(argv)}", flush=True)
    try:
        download = argv[0] == WINDOWS_COMMAND
        if not download:
            executable = core.which(argv[0])
            if not executable:
                raise ValueError(f"{argv[0]} is unavailable. Install {kind} with your system package manager.")
        interactive = sys.stdin.isatty() and sys.stdout.isatty() and not os.environ.get("PDFMD_NO_PROMPT")
        if not confirm(f"Run the system installer for {kind}? [y/N] ", assume_yes, declined, input, interactive):
            return False
        done = ghostscript_installer(argv) if download else subprocess.run(argv, executable=executable)
        if done.returncode:
            raise ValueError(f"{argv[0]} exited with status {done.returncode}")
    except (OSError, ValueError, TypeError, KeyError, AttributeError, HTTPException, subprocess.SubprocessError) as error:
        emit("error", "pdf-tool-install", f"ERROR  --install {kind}: {error}", file=sys.stderr)
        return False
    return True
