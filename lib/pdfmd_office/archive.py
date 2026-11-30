"""Publish a finished Office archive using a private sibling file."""

import shutil
import zipfile
from pathlib import Path
from tempfile import NamedTemporaryFile


def replace_archive(path: Path, entries: dict, infos: dict) -> None:
    handle = NamedTemporaryFile(dir=path.parent, prefix=".pdfmd-office-", suffix=".part", delete=False)
    temporary = Path(handle.name)
    try:
        with handle:
            with zipfile.ZipFile(handle, "w", zipfile.ZIP_DEFLATED) as archive:
                for name, data in entries.items():
                    archive.writestr(infos.get(name, name), data)
        shutil.copymode(path, temporary)
        temporary.replace(path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
