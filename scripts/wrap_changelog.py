#!/usr/bin/env python3
"""Hard-wrap CHANGELOG.md text at about 90 columns (decisions D170 and D198).

usage: python3 scripts/wrap_changelog.py [--check | --write] [--width 90] [--limit 100] [FILE]

What is reflowed: PARAGRAPH text (plain lines) and SIMPLE LIST ITEMS (a marker line plus plain continuation lines
indented under it; the continuation keeps a hanging indent). What is never touched: headings, table rows, quotations,
HTML lines, indented code, fenced code, nested lists, an item or paragraph that holds a hard break (two trailing spaces
or a backslash), and any blank line. A segment is reflowed only when one of its lines is longer than --limit
(default 100), so text already wrapped at 75-100 columns keeps its lines and its blame. Words and short inline-code
spans are never split, a word that would start a line as a list item, heading, quotation, rule or fence stays on the
previous line, and the first words of an entry ("Pre-edit state: commit `x`.") stay on one line.

--check prints the counts and exits 1 when something would be reflowed.
--write rewrites the file only after four proofs: the text with every run of white space collapsed is identical; the
headings and fenced blocks are unchanged; the number of blank lines, list-marker lines and table rows is unchanged; a
second pass changes nothing.
"""
import argparse
import re
import sys
from pathlib import Path

_SPECIAL = re.compile(r"^(?:#{1,6}(?:[ \t]|$)|\||>|<|[-*+][ \t]|\d+[.)][ \t]| {4}|\t)")
_ITEM = re.compile(r"^( {0,3})([-*+]|\d{1,9}[.)])([ \t]+)(?=\S)")
_TOKEN = re.compile(r"(?:`[^`\n]{0,60}`|\S)+")
# a word that would turn into a list item, heading, quotation, table row, rule or fence at the start of a line
_RISKY = re.compile(r"^(?:[-+*]|-{2,}|={2,}|>.*|#{1,6}|\d+[.)]|\|.*|<.*|```.*|~~~.*)$")
_OPEN = re.compile(r"^ {0,3}(`{3,}[^`]*|~{3,}.*)$")      # an opening fence: a backtick fence's info string has no backtick
_CLOSE = re.compile(r"^ {0,3}(`{3,}|~{3,})[ \t]*$")
_GLUE = "\x00"


def _fence(line, fenced):
    """Return the marker that is open after this line (None when closed), given the marker open before it."""
    if fenced:
        found = _CLOSE.match(line)
        return None if found and found[1][0] == fenced[0] and len(found[1]) >= len(fenced) else fenced
    return re.match(r"`{3,}|~{3,}", line.lstrip())[0] if _OPEN.match(line) else None


def _plain(line):
    """Ordinary paragraph text: not indented as code, not a marker line of any kind, no hard break."""
    text = line.lstrip()
    indent = line[:len(line) - len(text)]
    return bool(text) and "\t" not in indent and len(indent) < 4 and not _SPECIAL.match(text) \
        and not line.endswith(("  ", "\\"))


def _tokens(text):
    """Words (a short inline-code span is one word). Spacing inside a long code span is kept as it was."""
    found = list(_TOKEN.finditer(text))
    tokens = []
    for index, token in enumerate(found):
        gap = text[found[index - 1].end():token.start()] if index else ""
        if index and gap != " " and text.count("`", 0, token.start()) % 2:
            tokens[-1] += gap + token[0]
        else:
            tokens.append(token[0])
    return tokens


def _wrap(texts, width, first, rest):
    """Reflow the text lines to `width` columns; the first line starts with `first`, the others with `rest`."""
    tokens = _tokens(" ".join(line.strip() for line in texts))
    if tokens[:2] == ["Pre-edit", "state:"] and len(tokens) > 3:      # keep "Pre-edit state: commit `x`." together
        tokens[:4] = [_GLUE.join(tokens[:4])]
    lines, current, prefix = [], "", first
    for token in tokens:
        flat = token.replace(_GLUE, " ")
        if current and len(prefix) + len(current) + 1 + len(flat) > width and not _RISKY.match(token):
            lines.append(prefix + current)
            current, prefix = token, rest
        else:
            current = f"{current} {token}" if current else token
    lines.append(prefix + current)
    return [line.replace(_GLUE, " ") for line in lines]


def _segments(block):
    """Split a blank-line-delimited block into ('para'|'item'|'raw', lines, marker width) segments."""
    i, found = 0, []
    while i < len(block):
        line = block[i]
        item = _ITEM.match(line)
        if item:
            width = len(item[1]) + len(item[2]) + (len(item[3]) if len(item[3]) <= 4 else 1)
            j = i + 1
            while j < len(block) and block[j].startswith(" " * width):
                j += 1
            found.append(("item", block[i:j], width))
            i = j
        elif _plain(line):
            j = i + 1
            while j < len(block) and _plain(block[j]):
                j += 1
            found.append(("para", block[i:j], 0))
            i = j
        else:
            found.append(("raw", [line], 0))
            i += 1
    return found


def _reflow(kind, lines, marker, width, limit):
    """Return the reflowed lines, or None when the segment stays as it is."""
    if not any(len(line) > limit for line in lines):
        return None
    if kind == "para":
        return _wrap(lines, width, "", "")
    if kind != "item":
        return None
    head = lines[0]
    body = [head[marker:]] + [line.lstrip() for line in lines[1:]]
    if any(line.endswith(("  ", "\\")) for line in lines):
        return None
    if any(_SPECIAL.match(line) or _ITEM.match(line) for line in body[1:]) or _SPECIAL.match(body[0]):
        return None                                        # a nested list, code, table or quote inside the item
    return _wrap(body, width, head[:marker], " " * marker)


def rewrap(text, width, limit):
    """Return (new text, number of segments reflowed, number of long lines left as they were)."""
    out, block, fenced, changed, left = [], [], None, 0, 0

    def flush():
        nonlocal changed, left
        for kind, lines, marker in _segments(block):
            new = _reflow(kind, lines, marker, width, limit)
            if new is not None and new != lines:
                out.extend(new)
                changed += 1
            else:
                out.extend(lines)
                left += sum(len(line) > limit for line in lines)
        block.clear()

    for line in text.split("\n"):
        before = fenced
        fenced = _fence(line, fenced)
        if before or fenced:
            if not before:
                flush()
            out.append(line)
        elif line.strip():
            block.append(line)
        else:
            flush()
            out.append(line)
    flush()
    return "\n".join(out), changed, left


def _skeleton(text):
    """What must not change: every heading line and every fenced block, in order."""
    keep, fenced = [], None
    for line in text.split("\n"):
        before = fenced
        fenced = _fence(line, fenced)
        if before or fenced or line.startswith("#"):
            keep.append(line)
    return keep


def _shape(text):
    """Counts that must not change: blank lines, list-marker lines, table rows."""
    lines = text.split("\n")
    return (sum(not line.strip() for line in lines), sum(bool(_ITEM.match(line.lstrip())) for line in lines),
            sum(line.startswith("|") for line in lines))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("file", nargs="?", default=str(Path(__file__).resolve().parent.parent / "CHANGELOG.md"))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="report only (the default)")
    mode.add_argument("--write", action="store_true", help="rewrite the file after the proofs")
    parser.add_argument("--width", type=int, default=90)
    parser.add_argument("--limit", type=int, default=100)
    args = parser.parse_args(argv)
    path = Path(args.file)
    old = path.read_text(encoding="utf-8")
    new, changed, left = rewrap(old, args.width, args.limit)
    print(f"{path.name}: {changed} segment(s) to reflow at {args.width} columns; "
          f"{left} line(s) over {args.limit} stay (headings, tables, nested lists, code, hard breaks, one long word)")
    if args.write:
        if " ".join(old.split()) != " ".join(new.split()):
            sys.exit("PROOF FAILED: the words differ after the wrap; nothing written")
        if _skeleton(old) != _skeleton(new):
            sys.exit("PROOF FAILED: a heading or fenced block changed; nothing written")
        if _shape(old) != _shape(new):
            sys.exit(f"PROOF FAILED: blank lines, list markers or table rows changed {_shape(old)} -> {_shape(new)}")
        if rewrap(new, args.width, args.limit)[0] != new:
            sys.exit("PROOF FAILED: a second pass changes the result; nothing written")
        path.write_text(new, encoding="utf-8")
        print("written; proofs passed (same words, headings, code blocks and structure; a second pass changes nothing)")
        return 0
    return 1 if changed else 0


if __name__ == "__main__":
    sys.exit(main())
