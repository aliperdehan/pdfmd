"""One sentence for the error of a failed build: what a window or a program shows beside its buttons.

`error.message` keeps everything the converter said. The rules for picking the sentence live here, once, and not in each client.
"""

from __future__ import annotations

import os
import re

_AT_LINE = re.compile(r"l\.\d+\s")
_COMMAND = re.compile(r"\\(?:[A-Za-z@]+|[^A-Za-z@\s])")
# Pandoc's words, Python's and the numbers of Windows (its words are in the language of the system)
_REFUSED = re.compile(r"permission denied|resource busy|\[Errno 13\]|\[WinError (?:5|32|33)\]", re.IGNORECASE)


def _locked(message, outputs):
    """The output that was there and could not be replaced, when the message says so. Only a whole path counts: an input may have the same name."""
    if not _REFUSED.search(message):
        return None
    plain = message.replace("\\\\", "\\")                        # Python quotes a Windows path with doubled backslashes
    return next((path for path in outputs for form in (str(path), os.path.realpath(path))
                 if re.search(r"(?:^|[\s'\"])" + re.escape(form) + r"(?=['\":\s]|$)", plain)), None)


def summary(message, folders=(), outputs=()):
    """The sentence, or None for an empty message. `folders` are the inputs' own: a path below one loses it. `outputs`: earlier files the build
    was to replace."""
    lines = [line.strip() for line in (message or "").splitlines() if line.strip()]
    if not lines:
        return None
    locked = _locked(message, outputs)
    if locked is not None:
        return f"{os.path.basename(locked)} cannot be replaced: it is open in another program or write-protected. Close it there and try again."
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
