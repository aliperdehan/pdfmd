"""Windows Typst projects. A source can address files on just one drive or share.

Pandoc creates the final source itself. Give its children a private temporary
directory on the document drive, and let the Lua writer stage foreign resources
after lookup. The same file runs as an isolated, standard-library-only helper
for Lua so Unicode file names never pass through Windows' ANSI file API.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import tempfile
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

_CURRENT = ContextVar("typst_project", default=None)


def different_drive(left, right):
    return left.drive.casefold() != right.drive.casefold()


def local_folder(folder: Path) -> Path:
    """Keep the ordinary cache on one drive and for non-Typst builds."""
    project = _CURRENT.get()
    if project and different_drive(folder, project.scratch):
        return project.scratch
    return folder


def remember_merged(path, digest):
    project = _CURRENT.get()
    if project and project.confine:
        project.merged[str(path.resolve())] = digest


def check_size(size, limit):
    if limit and size > limit * 1048576:
        raise ValueError(f"over {limit:g} MB. Raise --max-asset-mb or put the file on the project drive")


def check_template(path):
    """Apply the copy budget before reading a foreign template or partial."""
    project = _CURRENT.get()
    if project and project.limit:
        try:
            check_size(path.stat().st_size, project.limit)
        except ValueError as error:
            raise ValueError(f"{path}: {error}") from error


@contextmanager
def verified_reader(path):
    """Read only the regular file at an already resolved and admitted path."""
    import stat

    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or path.resolve(strict=True) != path:
        raise ValueError("bibliography changed after admission")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as error:
        raise ValueError("cannot open the admitted bibliography") from error
    with os.fdopen(descriptor, "rb") as reader:
        opened = os.fstat(reader.fileno())
        if (not os.path.samestat(before, opened) or path.resolve(strict=True) != path
                or not os.path.samestat(opened, path.lstat())):
            raise ValueError("bibliography changed after admission")
        yield reader


def copy_resource(source: Path, folder: Path, limit: float | None, *, expected=None, verified=False) -> Path:
    """Copy a regular file without clobbering another resource or following a destination link."""
    if not source.is_file():
        raise ValueError("not a regular file. Put a readable file beside the document")
    suffix = source.suffix
    if not re.fullmatch(r"\.[a-zA-Z0-9]+", suffix):
        suffix = ""
    digest = hashlib.sha256()
    total = 0
    output = tempfile.NamedTemporaryFile(dir=folder, delete=False)
    temporary = Path(output.name)
    try:
        with output as writer, (verified_reader(source) if verified else source.open("rb")) as reader:
            for chunk in iter(lambda: reader.read(65536), b""):
                total += len(chunk)
                check_size(total, limit)
                digest.update(chunk)
                writer.write(chunk)
        if expected is not None and digest.hexdigest() != expected:
            raise ValueError("merged bibliography changed. Check the cache entry and rebuild")
        target = folder / ("pdfmd-" + digest.hexdigest() + suffix)
        publish(temporary, target)
        return target
    finally:
        temporary.unlink(missing_ok=True)


def check_destination(temporary: Path, target: Path):
    if target.is_symlink() or not target.is_file() or not same_bytes(target, temporary):
        raise ValueError(f"occupied resource name {target.name}. Choose another output folder")


def publish(temporary: Path, target: Path):
    """Install a complete file exclusively or reuse an identical regular file."""
    # A standalone export may already have a copy. Never replace a user's file.
    try:
        if os.name == "nt":
            temporary.rename(target)  # exclusive on Windows, including volumes without hard links
        else:
            os.link(temporary, target)
    except FileExistsError:
        check_destination(temporary, target)


def measurement_asset():
    """Pandoc sends binary image data. Only the parent chooses the cache folder."""
    folder = Path(os.environ["PDFMD_MEASURE_ASSETS"])
    name = sys.argv[2]
    if folder.resolve() != folder or not re.fullmatch(r"[0-9a-f]{40}(?:\.[a-zA-Z0-9]+)?", name):
        raise ValueError("invalid measurement asset path")
    output = tempfile.NamedTemporaryFile(dir=folder, delete=False)
    temporary = Path(output.name)
    try:
        with output:
            import shutil
            shutil.copyfileobj(sys.stdin.buffer, output)
        try:
            publish(temporary, folder / name)
        except ValueError as error:
            raise ValueError(f"occupied measurement cache name {name}. Check the cache entry") from error
    finally:
        temporary.unlink(missing_ok=True)


def same_bytes(left: Path, right: Path) -> bool:
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(left, flags), "rb") as a, right.open("rb") as b:
        while True:
            chunk = a.read(65536)
            if chunk != b.read(65536):
                return False
            if not chunk:
                return True


def warn(message):
    from pdfmd_log import emit
    emit("warning", "typst-resource-copy", f"WARN  Typst resource: {message}", file=sys.stderr)


class Project:
    def __init__(self, document, metadata, scratch, export):
        from pdfmd_base import EMBEDDED_RESOURCE_ROOT
        from pdfmd_bibliography.sources import outside_policy
        from .results import typst_asset_budget
        self.confine = str(document.resolve().parent) if outside_policy() == "refuse" else None
        self.merged = {}
        self.scratch = scratch
        self.folder = export.absolute().parent if export else scratch
        self.directory = (export or document).absolute().parent
        embedded = EMBEDDED_RESOURCE_ROOT.get() if export else None
        self.embedded = str(embedded[1]) if embedded else None
        self.staging = scratch / "resources" if export else scratch
        if export:
            self.staging.mkdir()
        self.limit = typst_asset_budget(document, metadata)
        self.fonts = {}
        self.problem = scratch / "copy-error.txt"

    def publish_export(self):
        """Called only after the final writer succeeds, including both report routes."""
        from pdfmd_base import UsageError
        if self.staging == self.scratch:
            return
        try:
            copies = [(path, self.folder / path.name) for path in self.staging.iterdir()]
            # Reject conflicts before installing anything. Recheck races at publication.
            for path, target in copies:
                if target.exists() or target.is_symlink():
                    check_destination(path, target)
            for path, target in copies:
                publish(path, target)
        except (OSError, ValueError) as error:
            warn(f"{error}. Check the export folder and rebuild.")
            raise UsageError("Could not publish Typst resources") from error

    def font_path(self, value):
        paths = []
        for word in value.split(os.pathsep):
            path = Path(word)
            if not path.is_absolute() or not different_drive(path, self.scratch):
                paths.append(word)
                continue
            if path not in self.fonts:
                target = self.scratch / f"fonts-{len(self.fonts)}"
                try:
                    if not path.is_dir() and not path.is_file():
                        raise ValueError("font path not found")
                    target.mkdir()
                    files = path.rglob("*") if path.is_dir() else [path]
                    for file in files:
                        if file.suffix.lower() in (".ttf", ".ttc", ".otf", ".otc"):
                            copy_resource(file, target, self.limit)
                except (OSError, ValueError) as error:
                    warn(f"{path}: {error}. Set --font-path to a readable local directory.")
                    # Typst can still search an OS font path outside its project.
                    target = path
                self.fonts[path] = str(target)
            paths.append(self.fonts[path])
        return os.pathsep.join(paths)

    def command(self, command):
        """Keep Pandoc option spelling, replacing only Typst's font directories."""
        separate = False
        for index, word in enumerate(command):
            if word.startswith("--pdf-engine-opt="):
                prefix = "--pdf-engine-opt="
            elif index and command[index - 1] == "--pdf-engine-opt":
                prefix = ""
            else:
                continue
            option = word[len(prefix):]
            if separate:
                command[index] = prefix + self.font_path(option)
            elif option.startswith("--font-path="):
                command[index] = prefix + "--font-path=" + self.font_path(option.split("=", 1)[1])
            separate = option == "--font-path"

    def environment(self, env):
        result = {**os.environ, **(env or {})}
        for key in ("TMP", "TEMP", "TMPDIR"):
            if different_drive(Path(result.get(key) or tempfile.gettempdir()), self.scratch):
                result[key] = str(self.scratch)
        if result.get("TYPST_FONT_PATHS"):
            result["TYPST_FONT_PATHS"] = self.font_path(result["TYPST_FONT_PATHS"])
        result["PDFMD_TYPST_PROJECT"] = json.dumps(dict(
            confine=self.confine, merged=self.merged, embedded=self.embedded,
            directory=str(self.directory), drive=self.folder.drive, folder=str(self.folder),
            staging=str(self.staging), python=sys.executable, helper=__file__,
            limit=self.limit, problem=str(self.problem)))
        return result


def measurement_inputs(text, options):
    """Keep random paths out of the measurement key, retaining the hashes of staged files."""
    project = _CURRENT.get()
    if not project:
        return text, options
    folder = project.scratch
    text = text.replace(folder.as_posix()[len(folder.drive):] + "/", "/pdfmd-project/")
    for original, local in project.fonts.items():
        if local != str(original):
            options = [word.replace(local, str(original)) for word in options]
    return text, options


def environment(env=None, *, export=None):
    project = _CURRENT.get()
    if project:
        return project.environment(env)
    if export is not None:
        settings = dict(directory=str(export.absolute().parent), python=sys.executable, helper=__file__)
        return {**os.environ, **(env or {}), "PDFMD_TYPST_EXPORT": json.dumps(settings)}
    return env


@contextmanager
def project(document, metadata, export=None):
    """The temporary project lives through both passes, including Office fallbacks."""
    from pdfmd_base import UsageError
    directory = (export or document).absolute().parent
    try:
        local = different_drive(directory, Path(tempfile.gettempdir()))
        if export and os.name != "nt":
            # Publication uses a hard link, so staging must share the output filesystem.
            local = directory.stat().st_dev != Path(tempfile.gettempdir()).stat().st_dev
        scratch = tempfile.TemporaryDirectory(prefix="pdfmd-typst-", dir=directory if local else None)
    except OSError as error:
        warn(f"{error}. Choose a writable document folder or set TEMP on the document drive.")
        raise UsageError("Could not create the Typst project") from error
    with scratch:
        build = Project(document, metadata, Path(scratch.name), export)
        token = _CURRENT.set(build)
        try:
            yield build
        finally:
            _CURRENT.reset(token)
            if build.problem.is_file():
                warn(build.problem.read_text(encoding="utf-8"))


if __name__ == "__main__":
    if sys.argv[1:2] == ["same-file"]:
        selected, relative = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        try:
            same = os.path.samefile(selected, relative)
        except (OSError, ValueError):
            same = False
        sys.stdout.buffer.write(b"1" if same else b"0")
        sys.exit(0)
    if sys.argv[1:2] == ["measure-asset"]:
        try:
            measurement_asset()
        except (OSError, ValueError, RuntimeError) as error:
            sys.stdout.buffer.write(str(error).encode("utf-8"))
        sys.exit(0)
    source = Path(sys.stdin.buffer.read().decode("utf-8"))
    if "exists" in sys.argv[1:]:
        import stat
        try:
            status = b"1" if stat.S_ISREG(source.stat().st_mode) else b"special"
            embedded = json.loads(os.environ.get("PDFMD_TYPST_PROJECT", "{}")).get("embedded")
            if status == b"1" and embedded and source.resolve().is_relative_to(embedded):
                status = b"embedded"
        except (OSError, RuntimeError, ValueError):
            status = b"0"
        sys.stdout.buffer.write(status)
        sys.exit(0)
    settings = json.loads(os.environ["PDFMD_TYPST_PROJECT"])
    try:
        if "image" in sys.argv[1:] and "%" in str(source) and not source.is_file():
            from urllib.parse import unquote
            source = Path(unquote(str(source)))
        expected = None
        if settings["confine"] and "bibliography" in sys.argv[1:]:
            # An unresolved relative name will be read beside the generated source.
            real = (Path(settings["directory"]) / source).resolve()
            expected = settings["merged"].get(str(real))
            if not real.is_relative_to(settings["confine"]) and expected is None:
                raise ValueError("outside-project bibliography refused. Set outside-project-bibliography: "
                                 "allow under options in the user config")
            source = real
        copied = copy_resource(source, Path(settings["staging"]), settings["limit"], expected=expected,
                               verified=settings["confine"] and "bibliography" in sys.argv[1:])
        if "fetch" not in sys.argv[1:]:
            # The writer needs the eventual name. A fetch needs the readable staged file.
            destination = Path(settings["folder"]) / copied.name
            if destination != copied and (destination.is_symlink() or destination.exists()):
                check_destination(copied, destination)
            copied = destination
    except (OSError, RuntimeError, ValueError) as error:
        remedy = ". Put a readable copy on the project drive" if isinstance(error, OSError) else ""
        Path(settings["problem"]).write_text(f"{source}: {error}{remedy}.", encoding="utf-8")
        sys.exit(1)
    sys.stdout.buffer.write(str(copied).encode("utf-8"))
