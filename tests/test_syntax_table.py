"""The syntax table (gui/web/syntax/syntaxes.json, v3.32.44, entry 3do): written once, read by the page's editor (engine.js) and the Mac
app's (Highlighter.swift). This file keeps the table honest: every pattern uses the subset of regular expressions the three engines agree on,
every role it names exists, and the colours the engines give to cases.json are the expected ones -- through a Python copy of the engine
here and through the page's own engine.js under node (skipped without node). The Mac app runs the same file with `pdfmdedit --smoke-syntax`."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

SYNTAX = Path(__file__).resolve().parent.parent / "gui" / "web" / "syntax"
TABLE = json.loads((SYNTAX / "syntaxes.json").read_text(encoding="utf-8"))
CASES = json.loads((SYNTAX / "cases.json").read_text(encoding="utf-8"))["cases"]
NODE = shutil.which("node")

# what the engines read differently: shorthand classes are Unicode in ICU and Python and ASCII in JavaScript; named groups, flags and
# \p{..} are not shared; a lookbehind needs a fixed width
FORBIDDEN = [(re.compile(r"(?<!\\)(?:\\\\)*\\[wWdDsSbBpPhHRXzZAG]"), "a shorthand class (use an explicit [..])"),
             (re.compile(r"\(\?(?:P?<[A-Za-z]|[a-zA-Z]+[:)]|#|>|\|)"), "a named group, an inline flag or a group kind the engines do not share")]


def rules_of(syntax: dict):
    return [(re.compile(rule["match"], re.MULTILINE), rule.get("role"), rule.get("groups", {})) for rule in syntax["rules"]]


def language_of(syntax: dict, opening_line: str) -> str | None:
    """The syntax that colours a fenced block: the one whose `languages` has the word the opening line names."""
    found = re.search(syntax["fences"]["language"], opening_line) if syntax.get("fences", {}).get("language") else None
    if not found:
        return None
    word = found.group(1).lower()
    return next((name for name, other in TABLE["syntaxes"].items() if word in other.get("languages", [])), None)


def utf16(text: str, index: int) -> int:
    return len(text[:index].encode("utf-16-le")) // 2


def reference_runs(name: str, text: str) -> list[list]:
    """The Python copy of the engine: the rules of syntaxes.json's header, applied to `text`; runs [from, to, role] in UTF-16 units."""
    syntax = TABLE["syntaxes"][name]
    owner: list[str | None] = [None] * len(text)

    def paint(syntax_name: str, start: int, end: int) -> None:
        segment = text[start:end]
        for pattern, role, groups in rules_of(TABLE["syntaxes"][syntax_name]):
            for match in pattern.finditer(segment):
                if match.end() == match.start():
                    continue
                if role:
                    owner[start + match.start():start + match.end()] = [role] * (match.end() - match.start())
                for number, group_role in groups.items():
                    a, b = match.span(int(number))
                    if b > a:
                        owner[start + a:start + b] = [group_role] * (b - a)

    front = 0
    fm = syntax.get("frontMatter")
    top = re.match(r"(?:[ \t\u00a0]*\r?\n)*", text).end()
    if fm and text.startswith(fm["open"], top) and re.match(r"[ \t]*\r?\n(?![ \t]*\r?(?:\n|\Z))", text[top + len(fm["open"]):]):
        limit = min(len(text), len(fm["open"]) + fm["scan"])
        hits = [i for closer in fm["close"] if (i := text[:limit].find("\n" + closer, top + len(fm["open"]))) >= 0]
        if hits:
            newline = text.find("\n", min(hits) + 1)
            front = len(text) if newline < 0 else newline + 1
            paint(fm["syntax"], 0, front)
    cursor, in_code = front, False
    fences = syntax.get("fences")

    def fill(start: int, end: int) -> None:
        owner[start:end] = [fences["role"]] * (end - start)

    opener = 0

    def code(start: int, end: int) -> None:
        if end <= start:
            return
        newline = text.find("\n", opener)
        language = language_of(syntax, text[opener:len(text) if newline < 0 else newline])
        paint(language, start, end) if language else fill(start, end)

    def body(start: int, end: int) -> None:
        if end > start:
            paint(name, start, end)

    if fences:
        fence = re.compile("^ {0,3}(?:" + "|".join(re.escape(m) for m in fences["markers"]) + ")")
        position = front
        starts = []
        while position < len(text):
            newline = text.find("\n", position)
            end = len(text) if newline < 0 else newline
            if fence.match(text[position:end]):
                starts.append(position)
            position = end + 1
        for start in starts:
            (code if in_code else body)(cursor, start)
            newline = text.find("\n", start)
            end = len(text) if newline < 0 else newline + 1
            fill(start, end)
            if not in_code:
                opener = start
            in_code, cursor = not in_code, end
    (code if in_code else body)(cursor, len(text))
    runs: list[list] = []
    at = 0
    while at < len(text):
        role, end = owner[at], at + 1
        while end < len(text) and owner[end] == role:
            end += 1
        if role is not None:
            runs.append([utf16(text, at), utf16(text, end), role])
        at = end
    return runs


class Table(unittest.TestCase):
    def test_every_rule_names_a_role_of_the_table_and_every_role_is_complete(self):
        roles = {role["key"] for role in TABLE["roles"]}
        for role in TABLE["roles"]:
            self.assertTrue(re.fullmatch(r"#[0-9A-Fa-f]{6}", role["light"]) and re.fullmatch(r"#[0-9A-Fa-f]{6}", role["dark"]), role["key"])
            self.assertTrue(role["category"] and role["help"], role["key"])
            self.assertTrue(set(role.get("style", "").split()) <= {"bold", "italic"}, f'{role["key"]}: a style is bold, italic or both')
        for name, syntax in TABLE["syntaxes"].items():
            used = {rule["role"] for rule in syntax["rules"] if "role" in rule} | {role for rule in syntax["rules"] for role in rule.get("groups", {}).values()} \
                | ({syntax["fences"]["role"]} if syntax.get("fences") else set())
            self.assertLessEqual(used, roles, f"{name}: a role the table does not define")
            if syntax.get("frontMatter"):
                self.assertIn(syntax["frontMatter"]["syntax"], TABLE["syntaxes"], name)
            for rule in syntax["rules"]:
                self.assertTrue("role" in rule or rule.get("groups"), f"{name}: a rule that colours nothing: {rule['match']}")
                pattern = re.compile(rule["match"])
                for number in rule.get("groups", {}):
                    self.assertLessEqual(int(number), pattern.groups, f"{name}: a group the pattern does not have: {rule['match']}")

    def test_an_extension_belongs_to_one_syntax_and_a_language_word_too(self):
        extensions = [ext for syntax in TABLE["syntaxes"].values() for ext in syntax.get("extensions", [])]
        words = [word for syntax in TABLE["syntaxes"].values() for word in syntax.get("languages", [])]
        self.assertEqual(len(extensions), len(set(extensions)))
        self.assertEqual(len(words), len(set(words)))

    def test_every_pattern_uses_the_subset_the_engines_share(self):
        for name, syntax in TABLE["syntaxes"].items():
            for rule in syntax["rules"]:
                with self.subTest(syntax=name, pattern=rule["match"]):
                    re.compile(rule["match"])
                    for forbidden, why in FORBIDDEN:
                        self.assertIsNone(forbidden.search(rule["match"]), why)
                    for sample in ("a\nb\n", "\n\n", "x  \n  y"):
                        for match in re.finditer(rule["match"], sample, re.MULTILINE):
                            self.assertNotIn("\n", match.group(0), "a rule must not match a line break")

    def test_the_header_names_what_the_clients_must_do(self):
        text = " ".join(TABLE["about"])
        for needle in ("LATER rule wins", "UTF-16", "frontMatter.scan", "ANY fence line"):
            self.assertIn(needle, text)


class Fixtures(unittest.TestCase):
    def test_the_page_opened_from_disk_carries_the_current_table(self):
        text = (SYNTAX.parent / "fixtures" / "fixtures.js").read_text(encoding="utf-8")
        head = "// generated by tools/make_fixtures.py: do not edit\nwindow.FIXTURES = "
        self.assertTrue(text.startswith(head))
        carried = json.loads(text[len(head):-2]).get("syntaxes")
        self.assertEqual(carried, TABLE, "fixtures.js holds an old table: run python3 gui/web/tools/sync_syntax_fixture.py")


class Cases(unittest.TestCase):
    def test_a_theme_colour_is_the_one_coteditor_shows(self):
        sys.path.insert(0, str(SYNTAX.parent / "tools"))
        try:
            import sync_syntax_fixture
        finally:
            sys.path.pop(0)
        # right: what macOS makes of the number in its calibrated RGB space (NSColor(calibratedRed:green:blue:alpha:) asked for sRGB)
        for written, seen in (("#000000", "#000000"), ("#ffffff", "#ffffff"), ("#1f1f1f", "#292929"), ("#E5E5E5", "#eaeaea"), ("#0000ff", "#0433ff"), ("#d4a046", "#ddaf57"), ("#333333b3", "#424242")):
            got = sync_syntax_fixture.shown(written)
            steps = [abs(int(got[i:i + 2], 16) - int(seen[i:i + 2], 16)) for i in (1, 3, 5)]
            self.assertLessEqual(max(steps), 1, f"{written} gives {got}, macOS {seen}")

    def test_the_demo_carries_the_themes(self):
        sys.path.insert(0, str(SYNTAX.parent / "tools"))
        try:
            import sync_syntax_fixture
        finally:
            sys.path.pop(0)
        text = (SYNTAX.parent / "fixtures" / "fixtures.js").read_text(encoding="utf-8")
        carried = json.loads(text.split("window.FIXTURES = ", 1)[1].rstrip().rstrip(";"))["themes"]
        self.assertEqual(carried, sync_syntax_fixture.themes(), "fixtures.js holds old themes: run python3 gui/web/tools/sync_syntax_fixture.py")
        self.assertGreater(len(carried), 10)
        for name, theme in carried.items():
            self.assertLessEqual({"text", "background", *sync_syntax_fixture.CATEGORIES}, set(theme), name)
            for colour in theme.values():
                self.assertRegex(colour, "^#[0-9a-f]{6}$", name)
        self.assertLessEqual({role["category"] for role in TABLE["roles"]}, set(sync_syntax_fixture.CATEGORIES))

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_a_role_takes_its_own_colour_then_the_theme_then_the_table(self):
        script = r"""
require(process.argv[1] + '/js/colours.js'); const {resolve, css} = globalThis.AppColours, assert = require('assert'), fs = require('fs');
const table = require(process.argv[1] + '/syntax/syntaxes.json');
const themes = {Day: {text: "#111111", background: "#fafafa", types: "#aa0000", numbers: "#00aa00", insertionPoint: "#ff00ff"}, Night: {text: "#eeeeee", background: "#101010", types: "#ff8888", selection: "#333333"}};
const of = (own, dark) => resolve(table, themes, key => ({theme: "Day", themeDark: "Night", themeCanvas: "1", ...own})[key], dark);
let day = of({}, false), night = of({}, true);
assert.deepEqual([day.roles.heading, day.roles.math, day.roles.link, day.text, day.background, day.caret, day.selection], ["#aa0000", "#00aa00", "#111111", "#111111", "#fafafa", "#ff00ff", null], "a category the theme lacks is its plain text");
assert.deepEqual([night.roles.heading, night.text, night.caret, night.selection], ["#ff8888", "#eeeeee", null, "#333333"]);
assert.equal(of({"color.heading": "#123456"}, true).roles.heading, "#123456"); assert.equal(of({"color.heading": "#123456,#abcdef"}, true).roles.heading, "#abcdef");
assert.equal(of({"color.heading": "red"}, false).roles.heading, "#aa0000", "no colour: as if it were not there");
assert.equal(of({"category.heading": "numbers"}, false).roles.heading, "#00aa00"); assert.equal(of({"category.heading": "text"}, false).roles.heading, "#111111");
assert.deepEqual([day.dark, night.dark], [false, true]); assert.equal(of({theme: "Night"}, false).dark, true, "a dark theme in the light appearance: a dark window"); assert.equal(of({themeDark: "Day"}, true).dark, false);
assert.equal(of({theme: "Night", themeWindow: "0"}, false).dark, false, "the window stays with the system"); assert.equal(of({theme: "Night", themeCanvas: "0"}, false).dark, false, "no canvas of the theme, no look of the theme");
const bare = of({themeCanvas: "0"}, false); assert.deepEqual([bare.roles.heading, bare.text, bare.background, bare.caret], ["#aa0000", null, null, null]);
const none = resolve(table, themes, () => undefined, true), role = table.roles.find(r => r.key === "heading");
assert.equal(none.roles.heading, role.dark); assert.equal(none.text, null);
assert.equal(of({themeDark: "gone"}, true).roles.heading, "#aa0000", "no such dark theme: the light one, as on the Mac");
const sheet = css(table, {light: day, dark: none});
assert.match(sheet, /--syn-heading: #aa0000;.*--ed-fg: #111111; --ed-bg: #fafafa; --ed-caret: #ff00ff; --ed-dim: #[0-9a-f]{6};/); assert.match(sheet, /\.syn-heading \{ color: var\(--syn-heading\); font-weight: 700; \}/);
assert.doesNotMatch(sheet.split("@media")[1].split("} }")[0], /--ed-bg/);
"""
        done = subprocess.run(["node", "-e", script, str(SYNTAX.parent)], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_the_python_copy_of_the_engine_gives_the_expected_colours(self):
        for case in CASES:
            with self.subTest(case["name"]):
                self.assertEqual(reference_runs(case["syntax"], case["text"]), case["runs"])

    @unittest.skipUnless(NODE, "needs node")
    def test_the_pages_engine_gives_the_same_colours(self):
        script = (
            "const E=require(process.argv[1]+'/engine.js');const t=require(process.argv[1]+'/syntaxes.json');"
            "const cases=require(process.argv[1]+'/cases.json').cases;const c=E.compile(t);"
            "console.log(JSON.stringify(cases.map(k=>E.runs(c,k.syntax,k.text))));")
        done = subprocess.run([NODE, "-e", script, str(SYNTAX)], capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        for case, got in zip(CASES, json.loads(done.stdout)):
            with self.subTest(case["name"]):
                self.assertEqual(got, case["runs"])


if __name__ == "__main__":
    unittest.main()
