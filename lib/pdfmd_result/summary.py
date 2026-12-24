"""One sentence for the error of a failed build: what a window or a program shows beside its buttons.

`error.message` keeps everything the converter said. The rules for picking the sentence live here, once, and not in each client.
"""

from __future__ import annotations

import os
import re

_AT_LINE = re.compile(r"l\.\d+\s")
_COMMAND = re.compile(r"\\(?:[A-Za-z@]+|[^A-Za-z@\s])")


def summary(message, folders=()):
    """The sentence, or None for an empty message. `folders` are the inputs' own: a path below one loses it."""
    lines = [line.strip() for line in (message or "").splitlines() if line.strip()]
    if not lines:
        return None
    tex = next((index for index, line in enumerate(lines) if line.startswith("! ")), None)
    if tex is not None:                              # LaTeX's own mark, below Pandoc's "Error producing PDF."
        text = lines[tex][2:].strip()
        if text.startswith("Undefined control sequence"):
            # LaTeX breaks its quote of the line off right after the command it does not know
            quoted = next((line for line in lines[tex + 1:] if _AT_LINE.match(line)), "")
            commands = _COMMAND.findall(quoted)
            if commands:
                text = f"Undefined control sequence: {commands[-1]}"
    else:
        text = lines[0].removeprefix("ERROR").strip()
        if text.endswith(":") and len(lines) > 1:    # "Error parsing YAML metadata at ...:", the reason is on the next line
            text = f"{text} {lines[1]}"
    for folder in sorted(map(str, folders), key=len, reverse=True):
        text = text.replace(folder.rstrip(os.sep) + os.sep, "") if folder.strip(os.sep) else text
    return text
