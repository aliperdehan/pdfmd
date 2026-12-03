"""Read a bounded, confined table measurement for the Pandoc Lua filter."""

from pathlib import Path
import os
import re
import stat
import sys


CACHE_BYTES = 16 * 1024 * 1024


def read(folder: Path, name: str) -> bytes:
    if re.fullmatch(r"[0-9a-f]{64}\.json", name) is None:
        raise ValueError("invalid measurement cache name")
    path = folder / name
    if path.resolve() != path or not path.is_file():
        raise ValueError("measurement cache entry is not a regular file in its own folder")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            raise ValueError("measurement cache entry is not a regular file")
        content = handle.read(CACHE_BYTES + 1)
    if len(content) > CACHE_BYTES:
        raise ValueError("measurement cache file exceeds its byte ceiling")
    return content


if __name__ == "__main__":
    try:
        cache = (Path(sys.argv[1]) / "pdfmd").resolve() / "column-measure"
        content = read(cache, sys.argv[2])
    except (OSError, ValueError, RuntimeError):
        sys.exit(1)
    sys.stdout.buffer.write(content)
