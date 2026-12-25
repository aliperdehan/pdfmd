#!/usr/bin/env python3
"""Build dist/pdfmd.pyz: pdfmd as ONE file, for a machine that cannot `pip install` (no network: a sandbox that only
takes an upload).

    python3 scripts/build_zipapp.py                 # dist/pdfmd.pyz, with vendored PyYAML and pypdf copied in from this Python
    python3 scripts/build_zipapp.py -o /tmp/x.pyz   # elsewhere
    python3 pdfmd.pyz report.md                     # on the other machine: needs Python 3.9+, Pandoc and a PDF engine

The file is a zip with a small launcher. A zip cannot hold what Pandoc has to open as real files (the Lua filters, the
LaTeX headers), so the first run unpacks it into ~/.cache/pdfmd/pyz/<hash>/ and every run after that uses that folder.
PyYAML is always included as the private pure-Python pdfmd_yaml package. pypdf is taken from the Python this script
runs in; without it, pdfmd still builds, but without PDF stamping.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import sys
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent.parent
LIB = ROOT / "lib"
FOLDERS = {"pdfmd_web": ROOT / "gui" / "web"}      # a package that does not live in lib/: Colophon's page
PACKAGES = ("pdfmd_ansi", "pdfmd_args", "pdfmd_assemble", "pdfmd_attach", "pdfmd_base", "pdfmd_bibliography", "pdfmd_batch", "pdfmd_bridge", "pdfmd_build", "pdfmd_buildinfo", "pdfmd_cache", "pdfmd_calc", "pdfmd_chain", "pdfmd_check", "pdfmd_chem", "pdfmd_cite", "pdfmd_comments", "pdfmd_compat", "pdfmd_config", "pdfmd_crop", "pdfmd_css", "pdfmd_direct", "pdfmd_docs", "pdfmd_doctor", "pdfmd_edit", "pdfmd_engines", "pdfmd_excerpts", "pdfmd_filters", "pdfmd_flat", "pdfmd_flavours", "pdfmd_fullcite", "pdfmd_help", "pdfmd_history", "pdfmd_html", "pdfmd_hybrid",
            "pdfmd_images", "pdfmd_inkmd", "pdfmd_install", "pdfmd_kits", "pdfmd_kitset", "pdfmd_labels", "pdfmd_log", "pdfmd_lookup", "pdfmd_lua", "pdfmd_metadata", "pdfmd_mhchem", "pdfmd_native", "pdfmd_obsidian", "pdfmd_office", "pdfmd_output", "pdfmd_page", "pdfmd_paragraph", "pdfmd_parts", "pdfmd_pdfimages", "pdfmd_polish", "pdfmd_profile", "pdfmd_ranking", "pdfmd_raw", "pdfmd_reader", "pdfmd_report", "pdfmd_result", "pdfmd_restore", "pdfmd_routing", "pdfmd_rst", "pdfmd_run",
            "pdfmd_serve", "pdfmd_setup", "pdfmd_shrink", "pdfmd_smiles", "pdfmd_stamp", "pdfmd_tables", "pdfmd_templates", "pdfmd_tex", "pdfmd_unicode", "pdfmd_view", "pdfmd_watch", "pdfmd_web", "pdfmd_yaml", "pdfmd_yaml_support")      # = pyproject.toml's packages (test_packaging)
# the documents `pdfmd --doc` reads, as setup.py copies them into pdfmd_docs for a wheel; a checkout's lib/pdfmd_docs/ holds no .md
# file, so the zipapp gets them from here (= setup.py's DOCUMENTS, test_packaging)
DOCUMENTS = (("README.md", "README.md"), ("CHANGELOG.md", "CHANGELOG.md"), ("docs/recipes.md", "recipes.md"),
             ("docs/agents.md", "agents.md"), ("docs/reference.md", "reference.md"), ("docs/templates.md", "templates.md"),
             ("docs/windows.md", "windows.md"), ("docs/generated/README.md", "generated/README.md"),
             ("docs/generated/options.md", "generated/options.md"), ("docs/generated/settings.md", "generated/settings.md"),
             ("docs/generated/help-topics.md", "generated/help-topics.md"),
             ("docs/generated/diagnostics.md", "generated/diagnostics.md"), ("docs/generated/gaps.md", "generated/gaps.md"))
DEPENDENCIES = ("pypdf",)
SKIP_DIRS = {"__pycache__", "tests", "test", ".git"}
SKIP_SUFFIXES = (".so", ".pyd", ".dylib", ".pyc", ".pyo")
# the web UI's page is the files `pdfmd --serve` sends (package-data in pyproject.toml); the rest of its folder is for the maintainer
SKIP_PATHS = ("pdfmd_web/demo/", "pdfmd_web/tools/", "pdfmd_web/README.md", "pdfmd_web/vendor/cm/node_modules/", "pdfmd_web/vendor/cm/build.sh",
              "pdfmd_web/vendor/cm/entry.js", "pdfmd_web/vendor/cm/package.json", "pdfmd_web/vendor/cm/package-lock.json",
              "pdfmd_web/vendor/pdfjs/build.sh", "pdfmd_web/vendor/pdfjs/entry.js", "pdfmd_web/vendor/pdfjs/worker-entry.js",
              "pdfmd_web/syntax/engine.js", "pdfmd_web/syntax/cases.json")      # engine.js is inside codemirror.js already

LAUNCHER = '''\
"""pdfmd.pyz: unpack once, then run the real pdfmd.py."""
import hashlib, os, shutil, sys, tempfile, zipfile
from pathlib import Path

archive = Path(sys.argv[0]).resolve() if zipfile.is_zipfile(sys.argv[0]) else Path(__file__).resolve().parent
digest = hashlib.sha256(archive.read_bytes()).hexdigest()[:16]
base = Path(os.environ.get("XDG_CACHE_HOME") or (Path.home() / ".cache")) / "pdfmd" / "pyz"
target = base / digest
if not (target / "pdfmd.py").is_file():
    base.mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix="unpack-", dir=base))
    with zipfile.ZipFile(archive) as bundle:
        for name in bundle.namelist():
            if name != "__main__.py":
                bundle.extract(name, scratch)
    try:
        scratch.rename(target)
    except OSError:                       # another run got there first
        shutil.rmtree(scratch, ignore_errors=True)
sys.path.insert(0, str(target))
sys.argv[0] = "pdfmd"
import pdfmd
pdfmd.main()
'''


def add_tree(bundle: zipfile.ZipFile, source: Path, name: str) -> int:
    """Put the files of ``source`` into the archive's folder ``name``."""
    count = 0
    # Path.rglob includes the .kit manifests in pdfmd_kits/cards, including literal dotfiles.
    for path in sorted(source.rglob("*")):
        inside = PurePosixPath(name, *path.relative_to(source).parts)
        if path.is_dir() or any(part in SKIP_DIRS for part in inside.parts):
            continue
        if path.name.endswith(SKIP_SUFFIXES) or inside.as_posix().startswith(SKIP_PATHS):
            continue
        bundle.write(path, inside.as_posix())
        count += 1
    return count


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("-o", "--output", type=Path, default=ROOT / "dist" / "pdfmd.pyz")
    parser.add_argument("--no-dependencies", action="store_true", help="do not copy pypdf in")
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.output, "w", zipfile.ZIP_DEFLATED) as bundle:
        bundle.writestr("__main__.py", LAUNCHER)
        bundle.write(ROOT / "pdfmd.py", "pdfmd.py")
        files = 1
        for name in ("LICENSE-MIT", "LICENSE-APACHE"):
            bundle.write(ROOT / name, name)
            files += 1
        for package in PACKAGES:
            files += add_tree(bundle, FOLDERS.get(package, LIB / package), package)      # the packages sit at the archive root
        for source, name in DOCUMENTS:
            if (ROOT / source).is_file():
                bundle.write(ROOT / source, f"pdfmd_docs/{name}")
                files += 1
        for name in ([] if args.no_dependencies else DEPENDENCIES):
            spec = importlib.util.find_spec(name)
            if spec is None or not spec.submodule_search_locations:
                print(f"WARN  {name} is not installed here; the file will work without it (less)", file=sys.stderr)
                continue
            folder = Path(next(iter(spec.submodule_search_locations)))
            files += add_tree(bundle, folder, folder.name)
    size = args.output.stat().st_size
    digest = hashlib.sha256(args.output.read_bytes()).hexdigest()[:16]
    print(f"{args.output}  ({files} files, {size / 1048576:.1f} MB, id {digest})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
