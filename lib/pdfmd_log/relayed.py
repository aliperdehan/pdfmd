"""Names for warnings that pdfmd only passes on from Pandoc. Their text is printed as Pandoc wrote it; the name is for the result
record and for `--mute`. A name here also means that the output is worse than asked, so the record's `degraded` has it."""

from __future__ import annotations

import re

from pdfmd_base import core, result_event

from . import is_muted, transcript

RELAYED = ((re.compile(r"\s*\[WARNING\]\s*Could not fetch resource\b"), "asset-skipped"),
           (re.compile(r"\s*\[WARNING\]\s*Could not convert TeX math\b"), "math-not-converted"))
# pdfmd's own filter warnings that formulas print as text in a writer without math.
MATH_AS_TEXT = frozenset({"ebook-math-text", "weasyprint-formula", "weasyprint-katex-failed", "weasyprint-math-text",
                          "weasyprint-mathjax-failed", "weasyprint-mathjax-text"})


def relayed_id(line: str) -> str | None:
    return next((name for pattern, name in RELAYED if pattern.match(line)), None)


def note_math(name: str, message: str) -> None:
    """`weasyprint-mathjax-failed` alone is no loss when KaTeX sets the formulas, which its text then says."""
    if name in MATH_AS_TEXT and (name != "weasyprint-mathjax-failed" or message.endswith("printed as text")):
        result_event("degrade", "math-not-converted", message.removeprefix("WARN  "))


def without_muted(text: str) -> str:
    """A good build's writer output without the relayed warnings that `--mute` names, each with its indented lines. They stay
    in the build record."""
    if not isinstance(text, str) or not any(is_muted(name) for _, name in RELAYED):
        return text
    kept, dropping = [], False
    for line in text.splitlines(keepends=True):
        name = relayed_id(line)
        if name is not None:
            dropping = is_muted(name)
        elif not line.startswith(" "):
            dropping = False
        if dropping:
            transcript.record(line.rstrip("\n"), muted=name is not None)
            core.record_note(line.rstrip("\n"))
        else:
            kept.append(line)
    return type(text)("".join(kept))
