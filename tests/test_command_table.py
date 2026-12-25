"""The table of commands that every Colophon client reads (gui/web/commands.json), against the clients."""
import json
import re
import shutil
import subprocess
import sys
import unittest
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401

ROOT = Path(__file__).resolve().parents[1]
TABLE = json.loads((ROOT / "gui" / "web" / "commands.json").read_text(encoding="utf-8"))
WEB = ROOT / "gui" / "web"
PAGE = (WEB / "js" / "app.js").read_text(encoding="utf-8")
KINDS = ("text", "pdf", "html", "studio", "browser")
PUTS = {"text", "lines", "heading", "shift"}             # what an Insert or Format command puts into the text, see gui/web/js/insert.js
MAC = (ROOT / "gui" / "mac" / "Sources" / "App" / "Commands.swift").read_text(encoding="utf-8")


class CommandTable(unittest.TestCase):
    def test_every_command_stands_in_one_menu(self):
        placed = Counter(item for menu in TABLE["menus"] for item in menu["items"] if item != "-")
        self.assertEqual(set(placed), set(TABLE["commands"]))
        self.assertEqual([item for item, times in placed.items() if times > 1], [])
        for ident, command in TABLE["commands"].items():
            self.assertTrue(command["title"].strip(), ident)
            self.assertLessEqual(set(command), {"title", "mac", "win", "setting", "in", "text", "wraps", "block", "lines", "heading", "shift", "winNumbers"}, ident)
            self.assertTrue(set(command.get("in", KINDS)) <= set(KINDS) and command.get("in", KINDS), ident)
        self.assertLessEqual(set(TABLE["noAppMenu"]), set(next(menu["items"] for menu in TABLE["menus"] if menu["id"] == "app")))
        self.assertLessEqual(set(TABLE["noAppMenu"].values()), {menu["id"] for menu in TABLE["menus"]} - {"app"})

    def test_the_number_keys_of_the_windows_window_are_free(self):
        """`winNumbers`: Ctrl+1 to Ctrl+9 choose a tab there, and no command has one of them."""
        self.assertEqual({ident: command["winNumbers"] for ident, command in TABLE["commands"].items() if "winNumbers" in command}, {"window.tabs": "Ctrl"})
        keys = {ident: command.get("win", command.get("mac", "")) for ident, command in TABLE["commands"].items() if set(command.get("in", KINDS)) & {"studio", "browser"}}
        self.assertEqual([ident for ident, key in keys.items() if re.fullmatch(r"(?:⌘|Ctrl\+)[1-9]", key) and ident != "view.fitPage"], [])

    def test_the_mac_does_every_command(self):
        actions = re.findall(r'^        "([\w.]+)": \("\w+:?", \d+\),$', MAC, re.M)
        lists = re.findall(r'"([\w.]+)"', re.search(r"static let lists: Set = \[(.*)\]", MAC)[1])
        puts = [ident for ident, command in TABLE["commands"].items() if PUTS & set(command)]                  # one action, `insertTemplate:`
        self.assertEqual(sorted(actions + lists + puts), sorted(ident for ident, command in TABLE["commands"].items() if command.get("in") not in (["studio"], ["browser"])))      # the studio's go to its page

    def test_what_a_command_puts_in_is_said_once_and_whole(self):
        for ident, command in TABLE["commands"].items():
            with self.subTest(ident):
                self.assertEqual(bool(PUTS & set(command)), ident.startswith(("insert.", "format.")))
                self.assertLessEqual(len(PUTS & set(command)), 1)
                self.assertEqual(command.get("text", "¦").count("¦"), 1)
                self.assertFalse({"wraps", "block"} & set(command) and "text" not in command)

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_insert_and_format_in_the_page(self):
        """The Mac editor runs the same cases (`--smoke-insert`)."""
        script = """
        require(process.argv[1] + '/js/insert.js'); const assert = require('assert'), table = require(process.argv[1] + '/commands.json').commands;
        for (const c of require(process.argv[2])) { let shown = c.text, last = null;
          for (const want of c.after) {
            const text = shown.replace('«', '').replace('»', ''), at = [text, shown.indexOf('«'), shown.indexOf('»') - 1], indent = c.indent || { width: 4, spaces: true };
            const e = c.key ? AppInsert.key(c.key, ...at, indent) : AppInsert.edit(table[c.command], ...at, last, indent);
            if (want === null) { assert.equal(e, null, c.why); break; }
            const out = text.slice(0, e.from) + e.put + text.slice(e.to);
            shown = out.slice(0, e.selFrom) + '«' + out.slice(e.selFrom, e.selTo) + '»' + out.slice(e.selTo); last = e.last; assert.equal(shown, want, c.why); } }
        """
        done = subprocess.run(["node", "-e", script, str(WEB), str(ROOT / "tests" / "fixtures" / "insert-cases.json")], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_the_places_of_go_to_line_in_the_page(self):
        """The Mac editor runs the same cases (`--smoke-insert`)."""
        script = """
        require(process.argv[1] + '/js/places.js'); const assert = require('assert'), cases = require(process.argv[2]);
        for (const [text, lines, want] of cases.read) { const p = AppPlaces.read(text, lines); assert.deepEqual(p && [p.line, p.column], want, text); }
        for (const [column, line, want] of cases.offset) assert.equal(AppPlaces.offset(column, line), want, column + ' ' + line);
        """
        done = subprocess.run(["node", "-e", script, str(WEB), str(ROOT / "tests" / "fixtures" / "place-cases.json")], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_what_the_status_bar_counts_in_the_page(self):
        """The Mac editor runs the same cases (`--smoke-insert`): in one piece, in pieces of one unit, and without `Intl.Segmenter` those that an old browser gets right."""
        script = """
        if (process.argv[3] === 'old') Intl.Segmenter = undefined;
        require(process.argv[1] + '/js/counts.js'); const assert = require('assert'), { counts } = require(process.argv[2]);
        for (const [text, breaks, words, characters, why] of counts) {
            const whole = AppCounts.count(text), parts = AppCounts.counter(); let at = 0;
            while (at < text.length) at = parts.add(text, at, 1);
            for (const c of [whole, parts]) { assert.deepEqual([c.breaks, c.words], [breaks, words], why); if (process.argv[3] !== 'old') assert.equal(c.characters, characters, why); else assert.ok(Math.abs(c.characters - characters) <= 4, why); }
        }
        const lines = text => AppCounts.lines(AppCounts.count(text), text);
        assert.deepEqual(['', 'a', 'a\\n', 'a\\nb', '\\n'].map(lines), [0, 1, 1, 2, 1]);
        """.replace("\\\\", "\\")
        for browser in ("new", "old"):
            with self.subTest(browser=browser):
                done = subprocess.run(["node", "-e", script, str(WEB), str(ROOT / "tests" / "fixtures" / "count-cases.json"), browser], capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(done.returncode, 0, done.stderr)

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_what_the_page_marks_at_the_caret(self):
        """The Mac editor runs the same cases (`--smoke-insert`)."""
        script = """
        require(process.argv[1] + '/js/pairs.js'); const assert = require('assert'), { brackets, words } = require(process.argv[2]);
        for (const [given, limit, want, why] of brackets) {
            const caret = given.indexOf('|'), text = given.replace('|', ''), p = AppPairs.bracket((a, b) => text.slice(a, b), text.length, caret, limit);
            assert.equal(p && text.split('').map((c, i) => p.includes(i) ? 'X' : c).join(''), want, why);
        }
        for (const [given, want, why] of words) {
            const from = given.indexOf('⟦'), to = given.indexOf('⟧') - 1, text = given.replace(/[⟦⟧]/g, ''), slice = (a, b) => text.slice(a, b), word = AppPairs.word(slice, text.length, from, to);
            let said = word ? text : null;
            for (const at of word ? AppPairs.same(word, slice, text.length, 0, text.length, from).reverse() : []) said = said.slice(0, at) + '<' + word + '>' + said.slice(at + word.length);
            assert.equal(said, want, why);
        }
        """
        done = subprocess.run(["node", "-e", script, str(WEB), str(ROOT / "tests" / "fixtures" / "pair-cases.json")], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_find_and_replace_in_the_page(self):
        """The Mac editor runs the same cases (`--smoke-insert`)."""
        script = """
        require(process.argv[1] + '/js/find.js'); const assert = require('assert'), { cases } = require(process.argv[2]);
        for (const [text, words, flags, shown, by, after, why] of cases) {
            const q = { text: words, regex: flags.includes('r'), case: flags.includes('c'), word: flags.includes('w') };
            if (shown === null) { assert.ok(AppFind.compile(q).error, why); continue; }
            let said = text, made = text;
            for (const [a, b] of AppFind.all(q, text).reverse()) said = said.slice(0, a) + '⟦' + said.slice(a, b) + '⟧' + said.slice(b);
            assert.equal(said, shown, why);
            if (by === null) continue;
            for (const c of AppFind.changes(q, by, text).reverse()) made = made.slice(0, c.from) + c.insert + made.slice(c.to);
            assert.equal(made, after, why);
        }
        assert.deepEqual(AppFind.lines('a\\nb\\nc', [0, 2, 2, 4]), [1, 2, 2, 3]);
        """.replace("\\\\", "\\")
        done = subprocess.run(["node", "-e", script, str(WEB), str(ROOT / "tests" / "fixtures" / "find-cases.json")], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_the_mac_asks_every_window_about_its_menu_items(self):
        """AppKit calls `validateMenuItem` only of a class that says it has one: without the protocol's name it is dead code (no ticks, no titles)."""
        found = 0
        for path in sorted((ROOT / "gui" / "mac" / "Sources").rglob("*.swift")):
            text = path.read_text(encoding="utf-8")
            wanted = len(re.findall(r"func validateMenuItem\(", text))
            found += wanted
            self.assertEqual(len(re.findall(r"^(?:final )?class .*\bNSMenuItemValidation\b", text, re.M)), wanted, path.name)
        self.assertGreater(found, 3)

    def test_the_page_has_the_commands_of_the_studio(self):
        block = PAGE.split("  const COMMANDS = {", 1)[1].split("  };", 1)[0]
        page = re.findall(r'"([a-z]+\.\w+)": ', block) + ["file.export"]            # Export As opens a list
        page += [ident for ident, command in TABLE["commands"].items() if PUTS & set(command)]
        self.assertEqual([ident for ident, times in Counter(page).items() if times > 1], [])
        self.assertLessEqual({ident for ident, command in TABLE["commands"].items() if {"studio", "browser"} & set(command.get("in", ()))}, set(page))
        for ident in page:
            self.assertTrue({"studio", "browser"} & set(TABLE["commands"][ident].get("in", KINDS)), ident)
        used = set(re.findall(r'(?:keyLabel|titleOf|keyOf)\("([\w.]+)"\)', PAGE)) | set(re.findall(r'data-do="(\w+\.\w+)"', (WEB / "index.html").read_text(encoding="utf-8")))
        self.assertTrue(used)
        self.assertLessEqual(used, set(page))
        self.assertNotRegex(PAGE, r'"⌘|Ctrl\+', "a key written in the page instead of the table")

    def test_the_page_obeys_every_setting_it_shows(self):
        api = (WEB / "js" / "api.js").read_text(encoding="utf-8")
        own = re.search(r"const EXTRA = \[(.*?)\n  \];", api, re.S).group(1)
        rows = re.findall(r'^    \{ key: "(\w+)"', own, re.M)
        self.assertGreater(len(rows), 20)
        scripts = api.replace(own, "") + "".join(p.read_text(encoding="utf-8") for p in sorted((WEB / "js").glob("*.js")) if p.name not in ("api.js", "selftest.js"))
        self.assertEqual([key for key in rows if not re.search(rf"\b{key}\b", scripts)], [], "a row that no script reads is a switch that does nothing")

    def test_the_demo_carries_the_table(self):
        text = (WEB / "fixtures" / "fixtures.js").read_text(encoding="utf-8")
        carried = json.loads(text.split("window.FIXTURES = ", 1)[1].rstrip().rstrip(";"))["commands"]
        self.assertEqual(carried, TABLE, "fixtures.js holds an old table: run python3 gui/web/tools/sync_syntax_fixture.py")

    def test_mac_keys_are_written_one_way_and_used_once(self):
        keys = {ident: command["mac"] for ident, command in TABLE["commands"].items() if "mac" in command}
        for ident, key in keys.items():
            self.assertRegex(key, r"^⌃?⌥?⇧?⌘?(?:[^a-z\s⌃⌥⇧⌘]|Tab|Return|Space|Up|Down)$", ident)
            self.assertRegex(key, r"[⌃⌥⌘]", ident + ": a key without a modifier would be typed into the text")
        for kind in KINDS:                                             # one key, one command in a window; another kind of window may use it again
            here = Counter(key for ident, key in keys.items() if kind in TABLE["commands"][ident].get("in", KINDS))
            self.assertEqual([key for key, times in here.items() if times > 1], [], kind)
        # the system's own: the Dock, Spotlight and input, the lock screen, pictures of the screen, the look-up, the full screen
        self.assertEqual(set(keys.values()) & {"⌥⌘D", "⌘Space", "⌥⌘Space", "⌃⌘Space", "⌘Tab", "⌃⌘Q", "⇧⌘3", "⇧⌘4", "⇧⌘5", "⌃⌘D", "⌃⌘F"}, set())
        taken = {f"⌘{number}" for number in range(1, 9)}            # Tab 1 to Tab 8 (Window > Select Tab)
        self.assertEqual(taken & set(keys.values()), set())

    def run_js(self, script):
        node = shutil.which("node")
        if not node:
            self.skipTest("needs node")
        head = "require(process.argv[1] + '/js/keys.js'); const {parse, keyOf, label, pressed} = globalThis.AppKeys, assert = require('assert');\n"
        done = subprocess.run([node, "-e", head + script, str(WEB)], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def test_windows_and_linux_have_a_key_for_every_command_of_the_studio(self):
        found = json.loads(self.run_js("""
const t = require(process.argv[1] + '/commands.json').commands, out = {};
for (const id in t) if (!t[id].in || t[id].in.includes('studio')) out[id] = [keyOf(t[id], true), label(keyOf(t[id], true), true), keyOf(t[id], false), label(keyOf(t[id], false), false)];
console.log(JSON.stringify(out));"""))
        page = {ident: keys for ident, keys in found.items() if f'"{ident}": ' in PAGE or PUTS & set(TABLE["commands"][ident])}
        for ident, (mac, mac_shown, win, win_shown) in page.items():
            self.assertEqual(bool(mac), bool(win), ident)
            self.assertEqual(mac_shown, TABLE["commands"][ident].get("mac", "").replace("Return", "↩").replace("Tab", "⇥"), ident)
            self.assertNotRegex(win_shown, "[⌃⌥⇧⌘↩]", ident)
            self.assertNotRegex(win, r"meta|^alt\+(F4|Tab|Space)$|^ctrl\+alt\+(Up|Down)$", ident + ": a key of the system")
        self.assertEqual([key for key, times in Counter(keys[2] for keys in page.values() if keys[2]).items() if times > 1], [])
        self.assertEqual({ident: page[ident][3] for ident in ("file.build", "file.buildWhole", "edit.redo", "insert.codeBlock", "view.reload")},
                         {"file.build": "Ctrl+Enter", "file.buildWhole": "Ctrl+Shift+Enter", "edit.redo": "Ctrl+Y", "insert.codeBlock": "Ctrl+Alt+C", "view.reload": "Ctrl+R"})

    def test_keys_are_read_and_recognised(self):
        self.run_js(r"""
for (const [text, key] of [["⇧⌘S", "shift+meta+S"], ["Ctrl+Shift+S", "ctrl+shift+S"], ["ctrl+alt+shift+k", "ctrl+alt+shift+K"], ["⌘Return", "meta+Return"], ["⌘=", "meta+="], ["Ctrl++", "ctrl++"],
  ["⌘/", "meta+/"], ["", ""], [undefined, ""], ["⌘", ""], ["⌘Nonsense", ""]]) assert.equal(parse(text), key, text);
assert.equal(keyOf({mac: "⌥⌘T"}, false), "ctrl+alt+T"); assert.equal(keyOf({mac: "⌥⌘T"}, true), "alt+meta+T");
assert.equal(keyOf({mac: "⌃Tab"}, false), "", "⌃ has no other form unless it is written"); assert.equal(keyOf({mac: "⌃Tab", win: "Ctrl+Tab"}, false), "ctrl+Tab");
assert.equal(keyOf({mac: "⌘J", win: ""}, false), ""); assert.equal(keyOf({}, true), "");
assert.equal(label("alt+shift+meta+Up", true), "⌥⇧⌘↑"); assert.equal(label("", true), "");
const press = (key, code, ...mods) => pressed({key, code, ...Object.fromEntries(mods.map(m => [m + "Key", true]))});
assert.equal(press("s", "KeyS", "meta"), "meta+S"); assert.equal(press("S", "KeyS", "meta", "shift"), "shift+meta+S", "with Shift the letter comes as a capital");
assert.equal(press("ç", "KeyC", "alt", "meta"), "alt+meta+C", "⌥ makes another character of it");
assert.equal(press("z", "KeyY", "ctrl"), "ctrl+Z", "a German keyboard: the letter counts, not its place");
assert.equal(press("Enter", "NumpadEnter", "meta"), "meta+Return"); assert.equal(press(" ", "Space", "ctrl"), "ctrl+Space");
assert.equal(press("/", "Slash", "ctrl"), "ctrl+/"); assert.equal(press("-", "Slash", "ctrl"), "ctrl+-", "a German keyboard has - there: it stays Zoom Out");
assert.equal(press("и", "KeyB", "ctrl"), "ctrl+B", "a Russian keyboard: the place counts");
assert.equal(press(".", "Slash", "ctrl"), "ctrl+/", "and for the signs too");
assert.equal(press("a", "KeyA", "ctrl"), "ctrl+A"); assert.equal(press(".", "Slash", "ctrl"), "ctrl+.", "back on a Latin one");
assert.equal(press("Meta", "MetaLeft", "meta"), ""); assert.equal(press("Dead", "Backquote", "alt"), "alt+`");
assert.equal(pressed({key: "€", code: "KeyE", ctrlKey: true, altKey: true, getModifierState: m => m === "AltGraph"}), "", "AltGr types characters");
""")

    def test_own_keys_against_the_table(self):
        """The rule for `shortcut.ID`, by the cases that the Mac's `--smoke-keys` reads too."""
        self.run_js(r"""
const {inForce} = globalThis.AppKeys, {taken, commands: list, cases} = require(process.argv[1] + '/../../tests/fixtures/shortcut-cases.json');
const commands = Object.fromEntries(list.map(c => [c.id, c])), ids = list.map(c => c.id);
for (const c of cases) {
  const {keys, refused} = inForce(commands, ids, c.own, true, taken);
  assert.deepEqual(keys, Object.fromEntries(ids.map(id => [id, parse(id in c.changed ? c.changed[id] : commands[id].mac)])), c.what);
  assert.deepEqual(refused, c.refused, c.what);
}
assert.ok(cases.length > 12);
const win = inForce(commands, ids, {"format.bold": "Ctrl+Alt+B", "format.italic": "Ctrl+S"}, false);
assert.equal(win.keys["format.bold"], "ctrl+alt+B"); assert.equal(win.keys["format.italic"], "ctrl+I"); assert.deepEqual(win.refused, {"format.italic": "file.save"});
assert.equal(parse("F5"), "F5"); assert.equal(parse("Ctrl+F12"), "ctrl+F12"); assert.equal(parse("F13"), ""); assert.equal(pressed({key: "F5", code: "F5"}), "F5"); assert.equal(pressed({key: "F", code: "KeyF", metaKey: true}), "meta+F");
""")

    def test_the_wheel_carries_the_table(self):
        self.assertIn('"commands.json"', re.search(r"(?m)^pdfmd_web = \[.*$", (ROOT / "pyproject.toml").read_text(encoding="utf-8"))[0])


if __name__ == "__main__":
    unittest.main()
