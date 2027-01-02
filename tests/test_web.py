"""Web editor regressions, executed under node without opening a browser."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "gui" / "web"
NODE = shutil.which("node")


@unittest.skipUnless(NODE, "needs node")
class EditorHistory(unittest.TestCase):
    def test_each_document_keeps_its_own_codemirror_history(self):
        modules = WEB / "vendor" / "cm" / "node_modules"
        if not (modules / "@codemirror" / "state").is_dir():
            self.skipTest("needs the installed CodeMirror build dependencies")
        script = r'''
const fs = require("fs"), vm = require("vm"), assert = require("assert");
const path = require("path"), {createRequire} = require("module");
const web = process.argv[1], load = createRequire(path.join(web, "vendor/cm/package.json"));
const {EditorState, StateEffect, Compartment, Prec} = load("@codemirror/state");
const {history, undo, redo} = load("@codemirror/commands"), {indentUnit} = load("@codemirror/language");
// Real CodeMirror state/history; the DOM view is replaced with its state/dispatch contract.
class EditorView {
  constructor({state}) { EditorView.last = this; this.state = state; this.dispatch = spec => {
    this.state = spec.state || this.state.update(spec).state;
  }; }
  setState(state) { this.state = state; }
  focus() {}
}
EditorView.lineWrapping = [];
EditorView.updateListener = {of: () => []};
const empty = () => [], context = {
  window: {}, EditorState, EditorView, history, undo, redo, Compartment, Prec, indentUnit, hang: [], hangLimit: [], setHang: StateEffect.define(), pairs: [], pairRules: [], setPairs: StateEffect.define(),
  lineNumbers: empty, pressLine: empty, foldGutter: empty, drawSelection: empty, highlightActiveLine: empty,
  markdown: empty, syntaxState: [], regions: [], colours: [], look: [], marks: [], outside: [],
  keymap: {of: empty}, defaultKeymap: [], historyKeymap: [], finds: [], setFound: StateEffect.define(), isolateHistory: {of: empty}, foldKeymap: [],
};
const source = fs.readFileSync(path.join(web, "vendor/cm/entry.js"), "utf8");
vm.runInNewContext(source.slice(source.indexOf("window.AppEditorCM =")), context);
const ed = context.window.AppEditorCM({}, "");
ed.setText("A", "a.md");
ed.replaceRange(1, 1, " edit");
ed.setText("B", "b.md");
ed.undo();
assert.equal(ed.getText(), "B", "Undo in B must never retrieve A");
ed.replaceRange(1, 1, " edit");
ed.setText("A edit", "a.md");
assert.equal(ed.getText(), "A edit");
ed.undo(); assert.equal(ed.getText(), "A");
ed.redo(); assert.equal(ed.getText(), "A edit");
ed.setText("B edit", "b.md");
ed.undo(); assert.equal(ed.getText(), "B");
ed.forgetDocument("b.md");
ed.setText("A edit", "a.md");
ed.setText("disk B", "b.md");
ed.undo(); assert.equal(ed.getText(), "disk B", "closed documents discard their history");
ed.setText("A edit", "a.md");
ed.setText("new disk B", "b.md");
assert.equal(ed.getText(), "new disk B", "a refreshed inactive document replaces its cached text");
ed.undo(); assert.equal(ed.getText(), "new disk B", "refresh discards stale history too");
ed.setIndent(8, false);
ed.setText("A edit", "a.md");
assert.equal(EditorView.last.state.tabSize, 8, "a tab that was not shown when the setting changed follows it");
assert.equal(EditorView.last.state.facet(indentUnit), "\t");
ed.undo(); assert.equal(ed.getText(), "A", "and keeps its history");

'''
        done = subprocess.run([NODE, "-e", script, str(WEB)], env={**os.environ},
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_the_places_of_a_changed_file_are_the_merge_s_whatever_is_typed_between(self):
        """vendor/cm/outside.js with the real CodeMirror state: random texts, undo and redo, typing, and a second change of the file."""
        if not (WEB / "vendor" / "cm" / "node_modules" / "@codemirror" / "view").is_dir():
            self.skipTest("needs the installed CodeMirror build dependencies")
        with tempfile.TemporaryDirectory() as scratch:
            script = Path(scratch, "places.mjs")
            script.write_text(PLACES.replace("WEB/", WEB.as_uri() + "/"), encoding="utf-8")
            done = subprocess.run([NODE, "--no-warnings", str(script)], check=False, env={**os.environ}, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=120)
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "same"), done.stdout[:2000] + done.stderr[-2000:])

    def test_every_script_of_the_page_can_be_read(self):
        """A file with an error in its grammar defines nothing, and only the part of the page that needs it says so."""
        if not NODE:
            self.skipTest("node not found")
        scripts = sorted((WEB / "js").glob("*.js")) + sorted((WEB / "syntax").glob("*.js"))
        self.assertGreater(len(scripts), 10)
        code = "for (const f of process.argv.slice(1)) try { new (require('vm').Script)(require('fs').readFileSync(f, 'utf8'), {filename: f}) } catch (e) { console.log(e.stack.split('\\n').slice(0, 5).join('\\n')) }"
        done = subprocess.run([NODE, "-e", code, *map(str, scripts)], check=False, env={**os.environ}, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=120)
        self.assertEqual((done.returncode, done.stdout.strip()), (0, ""), done.stderr[-2000:])

    def test_the_editors_bundle_is_the_one_its_sources_make(self):
        """codemirror.js holds a copy of entry.js, lines.js, outside.js and syntax/engine.js: an edit of one of them without a new bundle changes nothing on the page."""
        tool = WEB / "vendor" / "cm" / "node_modules" / ".bin" / "esbuild"
        if not NODE or not tool.exists():
            self.skipTest("needs the installed CodeMirror build dependencies")
        with tempfile.TemporaryDirectory() as scratch:
            made = Path(scratch, "codemirror.js")
            subprocess.run([str(tool), "entry.js", "--bundle", "--minify", "--format=iife", "--target=es2020", "--legal-comments=none", "--log-level=error",
                            f"--outfile={made}"], cwd=WEB / "vendor" / "cm", check=True, env={**os.environ}, stdin=subprocess.DEVNULL, timeout=120)
            self.assertTrue(made.read_bytes() == (WEB / "vendor" / "cm" / "codemirror.js").read_bytes(), "run gui/web/vendor/cm/build.sh")

    def test_the_fences_kept_through_an_edit_are_those_of_the_whole_text(self):
        """entry.js reads only the lines an edit touches; 3,000 random edits, undone lines and front matters included, against a reading of the whole text."""
        if not NODE:
            self.skipTest("node not found")
        if not (WEB / "vendor" / "cm" / "node_modules" / "@codemirror" / "view").is_dir():
            self.skipTest("needs the installed CodeMirror build dependencies")
        done = subprocess.run([NODE, "-e", FENCES, str(WEB)], check=False, env={**os.environ}, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=120)
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "same"), done.stdout[:2000] + done.stderr[-2000:])


FENCES = r'''
const fs = require("fs"), path = require("path"), vm = require("vm"), web = process.argv[1], load = require("module").createRequire(path.join(web, "vendor/cm/entry.js"))
const {EditorState, StateField, StateEffect} = load("@codemirror/state"), Engine = load("../../syntax/engine.js"), source = fs.readFileSync(path.join(web, "vendor/cm/entry.js"), "utf8")
const context = {EditorState, StateField, StateEffect, Engine, Infinity, Math}
vm.runInNewContext(source.slice(source.indexOf("const setSyntax ="), source.indexOf("function colourMarks")) + ";this.it = {setSyntax, syntaxState, regions, regionsOf}", context)
const {setSyntax, syntaxState, regions, regionsOf} = context.it, compiled = Engine.compile(JSON.parse(fs.readFileSync(path.join(web, "syntax/syntaxes.json"), "utf8")))
let seed = 7; const rnd = n => { seed = (Math.imul(seed, 1103515245) + 12345) & 0x7fffffff; return (seed >> 8) % n }
const some = n => Array.from({length: rnd(n)}, () => ["```", "~~~", "``` py", "a", "", "---", "key: v", "  ```", "`", "``"][rnd(10)]).join("\n")
let most = 0
for (let k = 0; k < 300; k++) {
  let s = EditorState.create({doc: (rnd(2) ? "---\nkey: v\n---\n" : "") + some(14), extensions: [syntaxState, regions]})
  s = s.update({effects: setSyntax.of({compiled, name: "markdown"})}).state
  for (let i = 0; i < 10; i++) {
    const n = s.doc.length, cuts = [rnd(n + 1), rnd(n + 1), rnd(n + 1), rnd(n + 1)].sort((a, b) => a - b), one = (from, to) => ({from, to: Math.min(to, from + rnd(9)), insert: ["", "`", "\n", "\n```\n", "x", "---\n", some(4)][rnd(7)]})
    const was = s.doc.toString(); s = s.update({changes: rnd(2) ? [one(cuts[0], cuts[1])] : [one(cuts[0], cuts[1]), one(cuts[2], cuts[3])].filter((c, i, l) => !i || c.from > l[0].to)}).state
    const kept = JSON.stringify(s.field(regions)), whole = regionsOf(s); most = Math.max(most, whole.fences.length)
    if (kept !== JSON.stringify(whole)) { console.log(JSON.stringify({was, now: s.doc.toString(), kept, whole})); process.exit(1) }
  }
}
console.log(most > 5 ? "same" : "too few fences to say anything: " + most)
'''


PLACES = r'''
import {createRequire} from "node:module"; import fs from "node:fs"; import vm from "node:vm"; import {pathToFileURL} from "node:url"
const web = new URL("WEB/"), load = async name => import(pathToFileURL(createRequire(new URL("vendor/cm/entry.js", web)).resolve(name)).href.replace("index.cjs", "index.js"))
const {EditorState} = await load("@codemirror/state"), {history, undo, redo} = await load("@codemirror/commands"), {outside, places, marks, taking} = await import(new URL("vendor/cm/outside.js", web).href)
const root = {}; vm.runInNewContext(fs.readFileSync(new URL("js/merge.js", web), "utf8"), {window: root}); const {merge} = root.AppMerge
let seed = 1; const rnd = n => { seed = (Math.imul(seed, 1103515245) + 12345) & 0x7fffffff; return (seed >> 8) % n }
const line = () => ["a", "b", "c", "", "dd", "ee " + rnd(5), "x" + rnd(1000)][rnd(7)], some = n => Array.from({length: rnd(n)}, line)
const text = () => some(9).join("\n") + (rnd(3) ? "\n" : ""), vary = t => { const l = t.split("\n"); for (let i = rnd(4); i > 0; i--) l.splice(rnd(l.length + 1), rnd(3), ...some(3)); return l.join("\n") }
const plain = l => JSON.stringify(l.map(m => [m.kind, m.from, m.to, m.old, m.theirs || []]))
for (let k = 0; k < 5000; k++) {
  const base = text(), mine = rnd(2) ? vary(base) : base, disk = vary(base), r = merge(base, mine, disk, [])
  let s = EditorState.create({doc: mine, extensions: [history(), outside]})
  const run = c => c({state: s, dispatch: tr => { s = tr.state }}), now = () => s.doc.toString()
  const is = (what, t, m) => { if (now() !== t || plain(marks(s)) !== plain(m)) { console.log(what, JSON.stringify({base, mine, disk, now: now(), t, marks: marks(s), m})); process.exit(1) } }
  s = s.update(taking(s, r.edits, r.marks)).state; is("taken", r.text, r.marks)
  // undo takes the text back, not a place that waits for a choice: the file has the other lines still
  const waits = l => l.filter(m => m.kind === "both"), said = l => JSON.stringify(waits(l).map(m => [m.old, m.theirs, now().split("\n").slice(m.from, m.to)])), had = said(r.marks)
  if (r.edits.length) {
    run(undo); if (now() !== mine || said(marks(s)) !== had || marks(s).length !== waits(r.marks).length) { console.log("undone", JSON.stringify({base, mine, disk, now: now(), marks: marks(s), m: r.marks})); process.exit(1) }
    run(redo); is("done again", r.text, r.marks)
  }
  for (let i = rnd(4); i > 0; i--) { const n = s.doc.length, from = rnd(n + 1), to = Math.min(n, from + (rnd(2) ? 0 : rnd(6))); s = s.update({changes: {from, to, insert: ["", "q", "\n", "u\nv", "\n\n"][rnd(5)]}}).state }
  for (const p of s.field(places)) if (p.gone && p.last && p.from !== s.doc.length || p.to > s.doc.length || p.to < p.from) { console.log("a place outside", JSON.stringify({base, mine, disk, now: now(), p})); process.exit(1) }
  const q = merge(disk, now(), vary(disk), marks(s)); s = s.update(taking(s, q.edits, q.marks)).state; is("a second change", q.text, q.marks)
  // a walk through the history: what waits now waits at every step
  const ids = s.field(places).filter(p => p.kind === "both").map(p => p.id)
  for (let i = rnd(9); i > 0; i--) {
    run(rnd(3) ? undo : redo); let last = 0
    for (const p of s.field(places)) { if (p.from < last || p.to > s.doc.length) { console.log("out of order", JSON.stringify({base, mine, disk, now: now(), p})); process.exit(1) } last = p.from }
    if (ids.some(id => !s.field(places).some(p => p.id === id))) { console.log("lost at undo", JSON.stringify({base, mine, disk, now: now(), ids, places: s.field(places)})); process.exit(1) }
  }
}
console.log("same")
'''


class Styles(unittest.TestCase):
    def test_a_hidden_element_is_hidden_whatever_display_a_rule_gives_it(self):
        """The empty picture viewer (`#viewer { display: flex }`) took half the editor's height. The page's self-test measures it in a browser."""
        self.assertRegex((WEB / "css" / "app.css").read_text(encoding="utf-8"), r"(?m)^\[hidden\] \{ display: none !important; \}")
        page = (WEB / "index.html").read_text(encoding="utf-8")
        self.assertLess(page.index("css/app.css"), page.index("css/reader.css"), "the reader's rules change those of the page")


@unittest.skipUnless(NODE, "needs node")
class WebApp(unittest.TestCase):
    def run_js(self, script, platform="Win32"):
        harness = (ROOT / "tests" / "web_app_harness.js").read_text(encoding="utf-8")
        done = subprocess.run([NODE, "-e", harness + "\n" + script, str(WEB)], env={**os.environ, "PLATFORM": platform},
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_server_restart_transfers_unsaved_buffers_with_their_disk_versions(self):
        self.run_js(r'''
(async () => {
  let text = "active edits";
  S.project = {name: "project", main: "a.md", tree: [{name: "a.md"}, {name: "b.md"}]};
  S.tabs = ["a.md", "b.md"]; S.cur = "a.md";
  S.files["a.md"] = {text: "outdated buffer", saved: "a"};
  S.files["b.md"] = {text: "inactive edits", saved: "b"};
  const versions = {"a.md": "10", "b.md": "20"};
  S.editor = {getText: () => text, size: () => S.editor.getText().length, lineCount: () => S.editor.getText().split("\n").length, selectedSize: () => 0, selection: () => ({from: 3}), forgetDocument() {},
    setText(t) { text = t; }, setSelection() {}, focus() {}};
  context.api.fileVersion = p => versions[p];
  context.api.restoreFileVersion = (p, v) => { versions[p] = v; };
  const checkpoint = JSON.parse(JSON.stringify(window.appCheckpoint()));
  assert.equal(document.body.inert, true);
  window.appResume();
  assert.equal(document.body.inert, false);
  S.files = {}; versions["a.md"] = "11"; versions["b.md"] = "21";
  const state = await window.appRestoreTabs(checkpoint);
  assert.equal(state.cur, "a.md");
  assert.equal(state.tabs, 2);
  assert.equal(state.dirty, true);
  assert.equal(text, "active edits");
  assert.equal(S.files["b.md"].text, "inactive edits");
  assert.deepEqual(versions, {"a.md": "10", "b.md": "20"});
})().catch(e => {console.error(e); process.exitCode = 1;});
''')

    def test_the_geometry_of_marks_in_a_pdf(self):
        self.run_js(r'''
require(process.argv[1] + "/js/marks.js"); const M = window.AppMarks;
assert.deepEqual(M.lines([[0,0,50,10],[52,1,90,11],[0,14,40,24],[200,0,260,10],[5,5,5,9]]), [[0,0,90,11],[0,14,40,24],[200,0,260,10]], "one box a line, and two columns stay two");
const pen = {width: 2, strokes: [[[0,0],[100,0]]]}, text = {quads: [[0,0,10,10]]}, dot = {width: 2, strokes: [[[5,5]]]};
for (const [mark, from, to, r, hit] of [[pen,[50,40],[50,-40],4,true], [pen,[50,40],[50,6],4,false], [pen,[50,40],[50,5],4,true], [text,[5,5],[5,5],1,true],
  [text,[-20,5],[30,5],1,true], [text,[20,5],[30,5],1,false], [dot,[5,10],[5,10],4,true], [dot,[5,11],[5,11],4,false]]) assert.equal(M.touches(mark, from, to, r), hit, JSON.stringify([mark, from, to]));
assert.deepEqual(M.thin([[0,0],[1,.1],[2,0],[2,5]], .3), [[0,0],[2,0],[2,5]]);
const ribbon = M.ribbon([[0,0],[10,0],[10,10]], 4); assert.equal(ribbon.length % 6, 0);
for (let i = 0; i < ribbon.length; i += 6) assert.ok(ribbon[i+4] >= -2.01 && ribbon[i+4] <= 12.01 && ribbon[i+5] >= -2.01 && ribbon[i+5] <= 12.01);
const quad = M.toSaved({page: 2, kind: "highlight", color: "#ff8000", opacity: .5, quads: [[1,2,3,4]]});
assert.deepEqual([quad.pageIndex, quad.color, quad.quadPoints, quad.rect], [2, [255,128,0], [1,4,3,4,1,2,3,2], [1,2,3,4]]);
assert.equal(M.fromFile({subtype: "Link", id: "1R", rect: [0,0,1,1]}, 0), null);
assert.deepEqual(M.fromFile({subtype: "Highlight", id: "7R", rect: [0,0,9,9], quadPoints: [1,4,3,4,1,2,3,2]}, 1), {page: 1, file: "7R", popup: "", quads: [[1,2,3,4]]});
const ink = {subtype: "Ink", id: "9R", borderStyle: {width: 3}, inkLists: [[1,2,3,4]], color: [255,128,0], opacity: .5}, own = M.fromFile(ink, 0);
assert.deepEqual([own.kind, own.color, own.opacity, M.movable(own)], ["marker", "#ff8000", .5, true]);
for (const more of [{popupRef: "3R"}, {contentsObj: {str: "why"}}, {color: null}, {inkLists: [[1,2,3,4],[5,6,7,8]]}]) assert.equal(M.movable(M.fromFile({...ink, ...more}, 0)), false, JSON.stringify(more));
assert.equal(M.movable({quads: [[0,0,1,1]]}), false);
// pdf.js calls a line 1 wide that is wider than half of its rectangle, as every level or upright one is; the file's number is in rawWidth
for (const [border, width] of [[{width: 1, rawWidth: 14}, 14], [{width: 3, rawWidth: 3}, 3], [{width: 0, rawWidth: 1}, 1], [undefined, 1]]) assert.equal(M.fromFile({...ink, borderStyle: border}, 0).width, width);
assert.deepEqual(M.bounds(own), [-.5,.5,4.5,5.5]); const page = [0,0,100,100];
assert.deepEqual(M.moved(own, [10,20], page), {page: 0, kind: "marker", color: "#ff8000", opacity: .5, width: 3, strokes: [[[11,22],[13,24]]]});
assert.deepEqual(M.moved(own, [-50,500], page).strokes, [[[1,96.5],[3,98.5]]], "it was over the left edge already, and goes no further");
assert.deepEqual(M.fromFile({subtype: "Ink", id: "8R", borderStyle: {width: 3}, inkLists: [[1,2,3,4]]}, 0).strokes, [[[1,2],[3,4]]]);
''')

    def test_tabs_select_and_discard_their_own_editor_state(self):
        self.run_js(r'''
(async () => {
  const switches = [], forgotten = [];
  let text = "";
  S.editor = {getText: () => text, size: () => S.editor.getText().length, lineCount: () => S.editor.getText().split("\n").length, selectedSize: () => 0, selection: () => ({from: 0}),
    setText(t, key) { text = t; switches.push(key); }, setSelection() {}, focus() {},
    forgetDocument(key) { forgotten.push(key); }};
  S.project = {tree: [{name: "a.md"}, {name: "b.md"}]};
  context.api.readFile = async p => ({text: p});
  await openFile("a.md"); await openFile("b.md"); await openFile("a.md");
  assert.deepEqual(switches, ["a.md", "b.md", "a.md"]);
  await closeTab("b.md"); assert.deepEqual(forgotten, ["b.md"]);
  await closeTab("a.md"); assert.deepEqual(forgotten, ["b.md", "a.md"]);
  assert.equal(switches.at(-1), null, "the empty editor has fresh history");
})().catch(e => {console.error(e); process.exitCode = 1;});
''')

    def test_a_file_the_server_refuses_is_said_and_the_open_one_stays(self):
        self.run_js(r'''
(async () => {
  let text = "mine";
  S.project = {tree: [{name: "a.md", kind: "markdown"}, {name: "huge.md", kind: "markdown"}], main: "a.md"};
  S.tabs = ["a.md"]; S.cur = "a.md"; S.files["a.md"] = {text, saved: "old", original: "old", sel: 0};
  S.editor = {getText: () => text, size: () => S.editor.getText().length, lineCount: () => S.editor.getText().split("\n").length, selectedSize: () => 0, setText(t) { text = t; }, setSelection() {}, selection: () => ({from: 0}), focus() {}};
  context.api.readFile = async () => { throw new Error("huge.md is 99 bytes, over the limit of 10"); };
  assert.equal(await window.appOpen("huge.md"), false);
  assert.equal(S.cur, "a.md"); assert.deepEqual([...S.tabs], ["a.md"]); assert.equal(text, "mine");
  assert.match(document.querySelector("#toast").textContent, /huge\.md.*over the limit/);
})().catch(e => {console.error(e); process.exitCode = 1;});
''')

    def test_nothing_is_built_while_an_open_file_cannot_be_saved(self):
        self.run_js(r'''
(async () => {
  let built = 0;
  S.project = {main: "a.md", tree: []}; S.tabs = ["a.md", "part.md"]; S.cur = "a.md";
  S.files["a.md"] = {text: "a", saved: "a"}; S.files["part.md"] = {text: "mine", saved: "old", conflict: {text: "theirs"}};
  S.editor = {getText: () => "a"};
  context.api.stoppable = async () => true;
  context.api.build = async () => { built++; return {ok: true, output: "a.pdf", seconds: 1}; };
  await runBuild();
  assert.equal(built, 0, "the PDF would hold the text on disk, not the one on screen");
  assert.match(document.querySelector("#toast").textContent, /part\.md/);
  assert.equal(S.building, false, "Build can be pressed again");
})().catch(e => {console.error(e); process.exitCode = 1;});
''')

    def test_studio_tells_the_menu_bar_which_document_commands_to_remove(self):
        self.run_js(r'''
S.project = {main: "notes.md", tree: []}; S.editor = {kind: "textarea"};
S.cur = "view.pdf"; S.files[S.cur] = {view: "pdf"};
const hidden = window.test.nativeState().hiddenCommands;
assert.deepEqual(hidden, ["file.build", "file.buildWhole", "file.export", "file.pinMain", "file.pack", "file.share", "view.inline"]);
assert.equal(window.appHas("build"), false);
assert.equal(window.appCommand("buildWhole"), false);
assert.equal(window.appCommand("file.pinMain"), false);
S.cur = "notes.md"; S.files[S.cur] = {text: "", saved: ""};
assert.deepEqual(window.test.nativeState().hiddenCommands, ["view.inline"]);
assert.equal(window.appHas("build"), true);
S.editor = {kind: "codemirror", setInline() {}};
assert.deepEqual(window.test.nativeState().hiddenCommands, []);
assert.equal(window.appHas("view.inline"), true);
''', platform="MacIntel")

    def test_viewer_commands_leave_the_main_document_alone(self):
        self.run_js(r'''
(async () => {
  S.project = {main: "main.md", tree: [{name: "main.md", kind: "markdown"}]};
  let asked = 0;
  S.mdz = {mayBuild: async () => { asked++; return false; }};
  const visible = () => menuItems("file").map(item => item.label);
  for (const view of ["pdf", "image", "binary", "foreign", "convert"]) {
    S.cur = "shown"; S.files.shown = {view}; buildHint();
    assert.equal(document.querySelector("#buildBtn").hidden, true, view);
    assert.equal(document.querySelector("#buildMore").hidden, true, view);
    for (const label of ["Build", "Build the Whole Document", "Export As"])
      assert.ok(!visible().includes(label), view + ": " + label);
    await COMMANDS["file.build"](); await COMMANDS["file.buildWhole"]();
    assert.equal(asked, 0, "a viewer must not even request permission to build");
  }
  S.cur = "refs.bib"; S.files[S.cur] = {text: "", saved: ""}; buildHint();
  assert.equal(document.querySelector("#buildBtn").hidden, false);
  assert.ok(visible().includes("Export As"));
  await COMMANDS["file.build"](); assert.equal(asked, 1);
})().catch(e => { console.error(e); process.exit(1); });
''')

    def test_only_a_window_that_says_so_opens_one_file_without_its_project(self):
        self.run_js(r'''
  const says = (query, project = {}) => launchedSingle(new URLSearchParams(query), project);
  assert.equal(says("open=report.md&single=1"), true);
  assert.equal(says("open=report.md"), false, "the Mac's window names the file to begin with in a project");
  assert.equal(says("single=1"), false, "no file, no single file");
  assert.equal(says("open=report.md&single=1", {unsaved: true}), false); assert.equal(says("open=report.md&single=1", {mdz: {}}), false);
  assert.equal(launchedSingle("", {}), false);
''')
        window = (ROOT / "gui" / "win" / "Sources" / "Window").glob("*.cs")
        opens = [line for file in window for line in file.read_text(encoding="utf-8").splitlines() if '"open=" + Uri' in line]
        self.assertEqual(len(opens), 2)
        for line in opens:
            self.assertIn("&single=1", line)
        mac = (ROOT / "gui" / "mac" / "Sources" / "Web" / "WebStudio.swift")
        if mac.is_file():
            self.assertNotIn('"single"', mac.read_text(encoding="utf-8"), "a project on the Mac")

    def test_a_build_can_be_stopped_with_a_viewer_in_front(self):
        self.run_js(r'''
(async () => {
  let end, stopped = 0;
  S.project = {main: "a.md", tree: [{name: "a.md", kind: "markdown"}]}; S.tabs = ["a.md"]; S.cur = "a.md";
  S.files["a.md"] = {text: "a", saved: "a"}; S.files["a.pdf"] = {view: "pdf"};
  S.editor = {getText: () => "a", size: () => 1, lineCount: () => 1, selectedSize: () => 0, selection: () => ({from: 0})};
  context.api.stoppable = async () => true;
  context.api.build = () => new Promise(done => end = done);
  context.api.stopBuild = async () => { stopped++; end({ok: false, stopped: true}); };
  const build = runBuild(), button = document.querySelector("#buildBtn");
  while (!end) await new Promise(done => setImmediate(done));
  S.cur = "a.pdf"; buildHint();
  assert.equal(button.hidden, false, "the only way to stop it"); assert.equal(button.disabled, false);
  assert.equal(document.querySelector("#buildMore").hidden, true, "nothing else to build here");
  await COMMANDS["file.build"](); await build;
  assert.equal(stopped, 1);
  assert.equal(button.hidden, true, "nothing to stop any more");
  await COMMANDS["file.build"](); assert.equal(stopped, 1);
})().catch(e => { console.error(e); process.exit(1); });
''')

    def test_build_makes_the_open_file_and_with_shift_the_whole_document(self):
        self.run_js(r'''
(async () => {
  const asked = [], tree = [["report.md", "markdown"], ["parts/20-methods.md", "markdown"], ["refs.bib", "bib"], ["metadata.yaml", "yaml"]];
  tree.push(["notes.md", "markdown"], ["thesis.md", "markdown"], ["chapters/10-intro.md", "markdown"]);
  S.project = {main: "report.md", tree: tree.map(([name, kind]) => ({name, kind}))};
  S.editor = {getText: () => S.files[S.cur].text, size: () => S.files[S.cur].text.length, lineCount: () => 1, selectedSize: () => 0, setText() {}, setSelection() {}, selection: () => ({from: 0}), focus() {}};
  for (const [name] of tree) S.files[name] = {text: "x", saved: "x"};
  context.api.stoppable = async () => true;
  const belongs = {"parts/20-methods.md": "report.md", "chapters/10-intro.md": "thesis.md"};
  context.api.document = async name => belongs[name] || null;
  context.api.build = async o => { asked.push(o.file); return {ok: true, shown: false, output: "x.pdf", seconds: 1}; };
  const press = async (cur, whole) => { S.cur = cur; S.tabs = cur ? [cur] : []; await runBuild(whole); return asked.at(-1); };
  assert.equal(await press("parts/20-methods.md"), "parts/20-methods.md", "a part alone");
  assert.equal(await press("parts/20-methods.md", true), "report.md", "the whole document, from a part");
  assert.equal(await press("chapters/10-intro.md", true), "thesis.md", "its own document, not the folder's main one");
  assert.equal(await press("notes.md", true), "report.md", "no part of anything: the folder's main document");
  assert.equal(await press("report.md"), "report.md");
  assert.equal(await press("refs.bib"), "report.md", "a bibliography makes no PDF of its own");
  assert.equal(await press("metadata.yaml", true), "report.md");
  S.files["new.md"] = {text: "x", saved: "x"}; assert.equal(await press("new.md"), "new.md", "a document that is newer than the list of files");
  S.files["new.bib"] = {text: "x", saved: "x"}; assert.equal(await press("new.bib"), "report.md");
  let listed = 0; const list = S.project; context.api.project = async () => { listed++; return {...list, tree: [...list.tree, {name: "new.md", kind: "markdown"}]}; };
  await openFile("report.md"); assert.equal(listed, 0); await openFile("new.md"); await new Promise(resolve => setImmediate(resolve));
  assert.equal(listed, 1); assert.ok(S.project.tree.some(n => n.name === "new.md"), "it is in the list now");
  S.project = {...list, treeTruncated: 5}; await openFile("new.md"); assert.equal(listed, 1, "a list that is always cut short is not asked for each time"); S.project = list;
  S.cur = "report.md"; buildHint(); const title = document.querySelector("#buildBtn").title;
  const answered = () => new Promise(resolve => setImmediate(resolve));
  await openFile("parts/20-methods.md"); await answered();
  assert.match(document.querySelector("#buildBtn").title, /^Build parts\/20-methods\.md .*\n.*Shift.*report\.md/);
  await openFile("chapters/10-intro.md"); await answered();
  assert.match(document.querySelector("#buildBtn").title, /^Build chapters\/10-intro\.md .*\n.*Shift.*thesis\.md/);
  assert.match(title, /^Build report\.md [^\n]*$/, "one line where both make the same file");
  S.project.main = null;
  assert.equal(await press("parts/20-methods.md", true), "report.md", "a part has its document without a main file too");
  context.api.document = async () => { throw new Error("an older pdfmd"); };
  assert.equal(await press("notes.md", true), "notes.md", "no main file: the open one");
  context.api.document = async () => null;
  const before = asked.length; S.cur = "report.md"; S.tabs = ["report.md"];
  await Promise.all([runBuild(true), runBuild(true)]);
  assert.equal(asked.length, before + 1, "two quick presses are one build");
  await press(null); await press("refs.bib");
  assert.equal(asked.length, before + 1, "nothing to build");
  assert.match(document.querySelector("#toast").textContent, /open a document \(Markdown, Typst/);
  S.project.main = "report.md"; S.project.tree.push(...["main.tex", "intro.tex", "note.typ"].map(name => ({name, kind: name.endsWith("typ") ? "typst" : "tex"})));
  for (const [name, saved] of [["main.tex", "% x\n\\documentclass{article}\n"], ["intro.tex", "% \\documentclass{x}\nText\n"], ["note.typ", ""], ["new.tex", " \\documentclass{a}"], ["split.tex", "\\input{c}\n\\begin{document}"]]) S.files[name] = {text: saved, saved, original: saved};
  assert.deepEqual([await press("main.tex"), await press("main.tex", true), await press("intro.tex"), await press("note.typ"), await press("new.tex"), await press("split.tex")], ["main.tex", "report.md", "report.md", "note.typ", "new.tex", "split.tex"], "LaTeX with a class and Typst are built themselves");
  assert.equal(S.building, false);
})().catch(e => {console.error(e); process.exitCode = 1;});
''')

    def test_reload_reads_the_disk_again_and_makes_the_result_anew(self):
        self.run_js(r'''
(async () => {
  let text = "old", disk = "old", live = true; let asks = 0, pdf = null; const rendered = [], shown = [], frame = document.querySelector("#pdfFrame");
  S.syntaxes = {}; window.AppSyntax = {syntaxFor: () => "markdown"};
  S.project = {main: null, tree: [{name: "a.md", kind: "markdown"}]};
  S.cur = "a.md"; S.tabs = ["a.md"]; S.view = "html"; S.settings = {};
  const f = S.files["a.md"] = {text, saved: text, original: text};
  S.editor = {getText: () => text, size: () => S.editor.getText().length, lineCount: () => S.editor.getText().split("\n").length, selectedSize: () => 0, setText: t => { text = t; shown.push("text"); }, setSyntax: () => shown.push("colours"), forgetDocument() {}, selection: () => ({from: 0, to: 0}), setSelection() {}};
  Object.assign(context.api, {live: async () => live, peekFile: async () => ({text: disk, mtime: "1", hash: disk}), restoreFileVersion() {}, lastRender: {live: true},
    pdfUrl: async p => "/api/raw?path=" + p + "&v=" + ++asks, built: async () => pdf, renderLive: async (p, t, unchanged, force) => { rendered.push([t, force]); return "<p>" + t + "</p>"; }});
  await reload();
  assert.deepEqual(rendered, [["old", true]], "rendered again although nothing changed");
  assert.equal(frame.src, undefined, "no PDF was shown: none is loaded");
  disk = "by an agent"; pdf = {pdf: "a.pdf", made: "1", older: false}; S.view = "pdf"; await findPdf(); await new Promise(resolve => setImmediate(resolve));
  assert.match(frame.src, /path=a\.pdf&v=1/, "the PDF beside the text, which nobody built here"); await findPdf(); assert.equal(asks, 1, "one that is shown and unchanged is not loaded again");
  await reload();
  assert.equal(text, "by an agent");
  assert.deepEqual(shown, ["text", "colours"], "a text that is new to the editor gets its colours again");
  assert.equal(document.querySelector("#stWords").textContent, "3 words");
  assert.deepEqual([...rendered.at(-1)], ["by an agent", true]);
  assert.match(frame.src, /v=2/, "a PDF that is shown is read again");
  text = f.text = "mine"; disk = "theirs";
  await reload();
  assert.equal(text, "mine"); assert.equal(f.conflict.text, "theirs", "changes that are not saved: the choice is the person's");
  live = false; delete f.conflict; disk = "unread"; const looks = rendered.length;
  await reload(); assert.equal(f.conflict, undefined); assert.equal(rendered.length, looks + 1);
})().catch(e => {console.error(e); process.exitCode = 1;});
''')

    def test_what_image_and_table_put_in(self):
        """js/attach.js and the Mac's Attach.swift run the same cases (tests/fixtures/attach-cases.json)."""
        script = """const fs = require("fs"), path = require("path"), assert = require("assert"); require(path.join(process.argv[1], "js/attach.js")); const A = globalThis.AppAttach;
for (const c of JSON.parse(fs.readFileSync(process.argv[2], "utf8")))
  assert.equal({ picture: () => A.picture(c.link, c.chosen), linked: () => A.linked(c.link), empty: () => A.empty(c.columns, c.rows), filled: () => A.filled(A.rows(c.csv)) }[c.make]().text, c.text, c.why);"""
        done = subprocess.run([NODE, "-e", script, str(WEB), str(ROOT / "tests" / "fixtures" / "attach-cases.json")], stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_the_engine_in_a_documents_header(self):
        """js/header.js: read, changed and taken out again in every shape of a header, nothing else of it touched."""
        cases = [   # the text, the engine it names, with typst put in, and with none again
            ["# A\n", "", "---\npdf-engine: typst\n---\n\n# A\n", "# A\n"],
            ["---\ntitle: T\n---\n\n# A\n", "", "---\ntitle: T\npdf-engine: typst\n---\n\n# A\n", "---\ntitle: T\n---\n\n# A\n"],
            ["---\npdf-engine: lualatex  # why\ntitle: T\n---\nx", "lualatex", "---\npdf-engine: typst\ntitle: T\n---\nx", "---\ntitle: T\n---\nx"],
            ["---\npdfmd-options:\n  margin: 2cm\n  pdf-engine: xelatex\n---\nx", "xelatex",
             "---\npdfmd-options:\n  margin: 2cm\n  pdf-engine: typst\n---\nx", "---\npdfmd-options:\n  margin: 2cm\n---\nx"],
            ["---\npdfmd-options:\n  pdf-engine: xelatex\ntitle: T\n---\nx", "xelatex",
             "---\npdfmd-options:\n  pdf-engine: typst\ntitle: T\n---\nx", "---\ntitle: T\n---\nx"],
            ["---\npdfmd-options: {pdf-engine: xelatex, margin: 2cm}\n---\nx", "xelatex",
             "---\npdfmd-options: {pdf-engine: typst, margin: 2cm}\n---\nx", "---\npdfmd-options: {margin: 2cm}\n---\nx"],
            ["---\npdfmd-options: {margin: 2cm, pdf-engine: xelatex}\n---\nx", "xelatex",
             "---\npdfmd-options: {margin: 2cm, pdf-engine: typst}\n---\nx", "---\npdfmd-options: {margin: 2cm}\n---\nx"],
            ["---\npdf-engine:\n  - typst\n  - lualatex\ntitle: T\n---\nx", "typst,lualatex", "---\npdf-engine: typst\ntitle: T\n---\nx", "---\ntitle: T\n---\nx"],
            ["---\npdf-engine: [xelatex, typst]\npdfmd-options:\n  engine: \"weasyprint\"\n---\nx", "weasyprint",
             "---\npdf-engine: [xelatex, typst]\npdfmd-options:\n  engine: typst\n---\nx", "x"],
            ["---\nabstract: |\n  pdf-engine: no\n---\nx", "", "---\nabstract: |\n  pdf-engine: no\npdf-engine: typst\n---\nx", "---\nabstract: |\n  pdf-engine: no\n---\nx"],
            ["---\n\nnot a header", "", "---\npdf-engine: typst\n---\n\n---\n\nnot a header", "---\n\nnot a header"],
        ]
        script = """const fs = require("fs"), path = require("path"), assert = require("assert"); require(path.join(process.argv[1], "js/header.js")); const {engine, change} = globalThis.AppHeader;
const put = (text, changes) => { for (const c of [...changes].reverse()) text = text.slice(0, c.from) + c.insert + text.slice(c.to); return text; };
for (const [text, named, pinned, none] of JSON.parse(process.argv[2])) {
  assert.equal(engine(text), named, text); const got = put(text, change(text, "typst")); assert.equal(got, pinned); assert.equal(engine(got), "typst"); assert.deepEqual(change(got, "typst"), []);
  const back = put(got, change(got, "")); assert.equal(back, none); assert.equal(engine(back), "");
}"""
        done = subprocess.run([NODE, "-e", script, str(WEB), json.dumps(cases)], stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_a_place_in_the_live_view_and_back(self):
        """js/together.js on blocks of known heights: a list with its items, blank lines between the blocks, a hidden block."""
        self.run_js(r'''
vm.runInNewContext(fs.readFileSync(path.join(process.argv[1], "js/together.js"), "utf8"), {window}); const { show, placeOf, pull } = window.AppTogether, near = (a, b, what) => assert.ok(Math.abs(a - b) < 0.02, `${what}: ${a}, not ${b}`);
const view = { scrollTop: 0, clientHeight: 100, scrollHeight: 1000, getBoundingClientRect: () => ({ top: 50 }) };
const block = (first, last, y, height) => ({ lines: [first, last], node: { getBoundingClientRect: () => ({ top: 50 + y - view.scrollTop, height }) } });
const blocks = [block(3, 3, 0, 40), block(5, 8, 60, 200), block(10, 15, 280, 300), block(10, 11, 280, 100), block(12, 15, 380, 200), block(16, 16, 0, 0), block(17, 20, 600, 100)];
// the first block stands at the very top and has two lines above it: they get half a window (50), and what follows is where it was
for (const [place, top] of [[1, 0], [2, 14.29], [3, 28.57], [5, 60], [7, 160], [9, 260], [9.5, 270], [10, 280], [11, 330], [12, 380], [14, 480], [17, 600], [19, 650], [40, 700]]) { show(view, blocks, place); near(view.scrollTop, top, "line " + place); }
show(view, blocks, Infinity); assert.equal(view.scrollTop, 1000); view.scrollTop = 900; assert.equal(placeOf(view, blocks), Infinity);
for (let top = 1, last = 1; top < 700; top += 3) { view.scrollTop = top; const place = placeOf(view, blocks); assert.ok(place >= last, "never back"); last = place; show(view, blocks, place); near(view.scrollTop, top, "there and back"); }
// a block that stands elsewhere (a footnote's text at the end of the page) is no step on the way
show(view, [...blocks, block(4, 4, 800, 20)], 19); near(view.scrollTop, 650, "with a footnote");
// many lines that the view does not show: no more of the text goes by in a step than the way over half a window gives
const settings = [block(40, 40, 0, 20), block(42, 60, 30, 600)]; view.scrollTop = 50; const half = placeOf(view, settings); assert.ok(half > 42); view.scrollTop = 5; near(placeOf(view, settings), 1 + (half - 1) / 10, "the settings");
// a title from the front matter has its line, but the settings stand under it: they are spread the same way
const titled = (first, y, height, head) => ({ lines: [first, first === 36 ? 60 : first], node: { closest: () => head ? {} : null, getBoundingClientRect: () => ({ top: 50 + y - view.scrollTop, height }) } });
const withTitle = [titled(2, 5, 10, true), titled(35, 25, 10), titled(36, 40, 600)];
for (let top = 1, last = 1; top <= 50; top++) { view.scrollTop = top; const place = placeOf(view, withTitle); assert.ok(place - last < 1, `a leap of ${place - last} lines at ${top}`); last = place; }
// the end: the last screenful draws the one that follows to its own end
for (const [top, drawn] of [[0, 0], [800, 0], [850, 0.5], [900, 1]]) { view.scrollTop = top; near(pull(view), drawn, "pull at " + top); }
assert.equal(pull({ scrollTop: 0, clientHeight: 100, scrollHeight: 90 }), 0); show(view, blocks, 17, 0.5); near(view.scrollTop, 750, "half drawn");
assert.equal(placeOf(view, []), null); show(view, [], 5); assert.equal(view.scrollTop, 0);
''')

    def test_the_menus_are_the_shared_ones_as_this_system_writes_them(self):
        script = r'''
S.project = {main: "a.md", tree: []}; S.exports = []; S.settings = {scrollTogether: "1", mirrorSource: "1"}; S.editor = {kind: "codemirror"}; S.layout = "focus"; S.sideOpen = true; S.panel = "files";
const mac = process.env.PLATFORM === "MacIntel", rows = id => menuItems(id).map(r => r === "-" ? r : r.label + (r.keys ? " " + r.keys : "") + (r.check ? " ✓" : "")).join("|");
assert.equal(rows("file"), mac ? "New Tab|-|Close Tab|Save ⌘S|-|Convert|Export As|Save as .mdz…|Save for Sharing…|Print PDF… ⌘P|-|Build ⌘↩|Build the Whole Document ⇧⌘↩|Pin as the Main Document|-|Settings… ⌘,"
  : "New Tab|-|Close Tab|Save Ctrl+S|-|Convert|Export As|Save as .mdz…|Save for Sharing…|Print PDF… Ctrl+P|-|Build Ctrl+Enter|Build the Whole Document Ctrl+Shift+Enter|Pin as the Main Document|-|Settings… Ctrl+,", "a browser keeps the keys of a new tab and of closing one for itself");
assert.equal(rows("help"), "Keyboard Shortcuts|-|About Colophon");
const dialog = document.querySelector("#dialog");
dialog.showModal = () => { dialog.open = true; };
dialog.close = () => { dialog.open = false; };
const content = n => typeof n === "string" ? n : [n.textContent, ...n.children.map(content)].join(" ");
const showKeys = () => { menuItems("help")[0].run(); assert.ok(dialog.open); return content(dialog); };
assert.ok(showKeys().includes(mac ? "⌘S" : "Ctrl+S"));
assert.ok(!content(dialog).includes("Colophon"), "Settings is in File on the page");
assert.ok(!content(dialog).includes("New Tab"), "browser reserves this key");
useKeys({"file.save": "none", "format.bold": mac ? "⌥⌘9" : "Ctrl+Alt+9"});
const changed = showKeys();
assert.ok(!dialog.children[1].children.some(row => row.children[0]?.children?.[0] === "Save"), "cleared key");
assert.ok(changed.includes(mac ? "⌥⌘9" : "Ctrl+Alt+9"), changed);
useKeys({});
assert.equal(rows("format").split("|").slice(0, 4).join("|"), mac ? "Bold ⌘B|Italic ⌘I|Code ⇧⌘E|-" : "Bold Ctrl+B|Italic Ctrl+I|Code Ctrl+Shift+E|-");
assert.match(rows("view"), /^Editor and Result\|Editor Only\|Result Only\|Result in a Browser Tab\|Focus Mode ✓\|-\|Sidebar (⌥⌘S|Ctrl\+\\) ✓\|Files and Outline ✓\|Scroll Together ✓\|Highlight the Source ✓\|-\|Reload/);
for (const id of ["file", "edit", "view", "insert", "format", "help"]) assert.doesNotMatch(rows(id), /^-|-\|-|-$/, "no line at an end, no two in a row");
// a window of its own: it hands every key over, and has a folder to open where the shell offers it
window.NATIVE = {post: m => { S.posted = m; }}; if (!mac) window.__colophonHost = {openFolder: true, openFolderLabel: "Ctrl+Shift+K"};
useKeys({}); assert.match(rows("file"), mac ? /^New Tab ⌘T\|-\|Close Tab ⌘W\|Close Window ⇧⌘W\|/ : /^New Tab Ctrl\+T\|Open Folder in Studio… Ctrl\+Shift\+K\|-\|Close Tab Ctrl\+W\|Save/);
S.tabs = ["a.md"]; S.cur = "a.md"; S.posted = null; const close = () => menuItems("file").find(r => r.label === "Close Tab").run();
if (mac) { close(); assert.equal(S.posted.command, "closeWindow", "the last tab takes the window with it"); assert.deepEqual(S.tabs, ["a.md"], "which asks first, and may stay"); }
else { window.__colophonHost.closeWindow = true; useKeys({}); assert.match(rows("file"), /Close Tab Ctrl\+W\|Close Window Ctrl\+Shift\+W\|/); close(); assert.equal(S.posted.command, "closeWindow"); }
S.tabs = []; S.cur = null;
assert.doesNotMatch(rows("view"), /Browser Tab/);
const keys = pageKeys();
assert.equal(keys.has(mac ? "meta+," : "ctrl+,"), !mac, "the Mac's window has its own Settings");
assert.ok(![...keys.values()].some(id => /undo|redo|openFolder/.test(id)), "the editor's and the shell's own keys");
if (!mac) {
  menuItems("file")[1].run(); assert.equal(S.posted.command, "openFolder");
  window.__colophonHost.editableFolder = true;
  useKeys({"file.openFolder":"Alt+F8"});
  assert.equal(pageKeys().get("alt+F8"), "file.openFolder");
  assert.equal(pageKeys().get("ctrl+shift+K"), "insert.citation");
  assert.match(rows("file"), /Open Folder in Studio… Alt\+F8/);
  window.__colophonHost.openFolderLabel = "Alt+F24";
  useKeys({});
  assert.equal(pageKeys().get(window.AppKeys.pressed({altKey:true,key:"F24",code:"F24"})), "file.openFolder");
  window.__colophonHost.openFolderLabel = "Alt+F7";
  useKeys({"file.openFolder":"Ctrl+S"});
  assert.equal(S.force.refused["file.openFolder"], "file.save");
  assert.equal(pageKeys().get("alt+F7"), "file.openFolder");
  useKeys({"file.openFolder":"none"});
  assert.ok(![...pageKeys().values()].includes("file.openFolder"));
  useKeys({});
  assert.equal(pageKeys().get("alt+F7"), "file.openFolder");
  useKeys({"file.openFolder":"Ctrl+1"});
  assert.ok(S.force.refused["file.openFolder"]);
  window.__colophonHost.openFolderLabel = "Ctrl+Shift+K";
  useKeys({});
  assert.equal(pageKeys().get("ctrl+shift+K"), "insert.citation");
  assert.equal(pageKeys().get("ctrl+O"), "file.openFolder");
}
'''
        for platform in ("Win32", "MacIntel"):
            with self.subTest(platform=platform):
                self.run_js(script, platform)

    def test_a_key_does_its_command_once_and_only_where_it_belongs(self):
        script = r'''
const mac = process.env.PLATFORM === "MacIntel", ran = []; let stopped = 0;
S.keys = pageKeys();
for (const id of ["file.build", "file.buildWhole", "file.save", "format.bold", "insert.codeBlock", "view.reload"]) COMMANDS[id] = () => ran.push(id);
const target = inEditor => ({closest: q => q === "#editor" && inEditor});
const press = (key, code, mods, more = {}) => { const before = stopped; onKey({key, code, altKey: false, ctrlKey: false, shiftKey: false, metaKey: false, target: target(true), preventDefault() { stopped++; }, stopPropagation() {},
  ...Object.fromEntries(mods.map(m => [(m === "mod" ? (mac ? "meta" : "ctrl") : m === "other" ? (mac ? "ctrl" : "meta") : m) + "Key", true])), ...more}); return stopped > before; };
assert.ok(press("Enter", "Enter", ["mod"])); assert.ok(press("Enter", "Enter", ["mod"], {repeat: true}), "held down: taken, not done again (a second Build is Stop)");
press("Enter", "Enter", ["mod", "shift"]); press("s", "KeyS", ["mod"]); press("r", "KeyR", ["mod"]);
assert.deepEqual(ran.splice(0), ["file.build", "file.buildWhole", "file.save", "view.reload"]);
press("b", "KeyB", ["mod"]); press(mac ? "ç" : "c", "KeyC", ["mod", "alt"]); press("и", "KeyB", ["mod"]);
assert.deepEqual(ran.splice(0), ["format.bold", "insert.codeBlock", "format.bold"]);
assert.equal(press("b", "KeyB", ["mod"], {target: target(false)}), false, "in a search field: not the text's Bold");
assert.equal(press("k", "KeyK", ["other"]), false, "Control-K belongs to the Mac's text, the Windows key to Windows");
assert.equal(press("s", "KeyS", ["mod", "other"]), false, "Control-Command-S is the Mac's menu's");
assert.equal(press("z", "KeyZ", ["mod"]), false); assert.equal(press("b", "KeyB", []), false);
document.body.inert = true; assert.equal(press("s", "KeyS", ["mod"]), false); document.body.inert = false;
assert.deepEqual(ran, []);
assert.equal(window.appCommand("save"), true); assert.equal(window.appCommand("file.save"), true); assert.equal(window.appCommand("nonsense"), false);
assert.deepEqual(ran, ["file.save", "file.save"], "a window asks by the table's name or by the older one");
'''
        for platform in ("Win32", "MacIntel"):
            with self.subTest(platform=platform):
                self.run_js(script, platform)

    def test_own_keys_replace_those_of_the_table(self):
        script = r'''
const mac = process.env.PLATFORM === "MacIntel", bold = mac ? "⌥⌘J" : "Ctrl+Alt+J";
useKeys({"format.bold": bold, "format.italic": "none", "file.save": mac ? "⌘R" : "Ctrl+R"});
assert.equal(S.keys.get(mac ? "alt+meta+J" : "ctrl+alt+J"), "format.bold"); assert.equal(S.keys.has(mac ? "meta+B" : "ctrl+B"), false, "the old key does nothing");
assert.equal(keyLabel("format.bold"), bold); assert.equal(keyLabel("format.italic"), "");
assert.equal(keyLabel("file.save"), mac ? "⌘S" : "Ctrl+S", "Reload has that key"); assert.equal(S.force.refused["file.save"], "view.reload");
assert.equal(menuItems("format")[0].keys, bold);
useKeys({}); assert.equal(keyLabel("format.bold"), mac ? "⌘B" : "Ctrl+B");
'''
        for platform in ("Win32", "MacIntel"):
            with self.subTest(platform=platform):
                self.run_js(script, platform)

    def test_a_cut_list_of_files_is_said_with_its_limit(self):
        self.run_js(r'''
assert.equal(treeNote({tree: []}), "");
assert.match(treeNote({treeTruncated: 5000}), /first 5000 files and folders.*serve-max-files/);
assert.match(treeNote({treeTruncated: 0}), /first 0 /, "0 is a limit, not an absent one");
''')

    def test_typing_during_save_keeps_the_unwritten_text_dirty(self):
        self.run_js(r'''
(async () => {
  let text = "submitted", finish;
  const writes = [];
  S.cur = "a.md"; S.tabs = [S.cur];
  const f = S.files[S.cur] = {text, saved: "old", original: "old"};
  S.editor = {getText: () => text, size: () => text.length};
  context.api.writeFile = (p, t) => { writes.push([p, t]); return new Promise(resolve => {finish = resolve;}); };
  const saving = save();
  text = f.text = "typed during save";
  finish({}); await saving;
  assert.equal(f.saved, "submitted");
  assert.equal(f.text, "typed during save");
  assert.equal(anyDirty(), true);
  assert.deepEqual(writes, [["a.md", "submitted"]]);
  const again = save(); finish({}); await again;
  assert.equal(f.saved, "typed during save");
  assert.equal(anyDirty(), false);
})().catch(e => {console.error(e); process.exitCode = 1;});
''')

    def test_background_disk_checks_and_explicit_conflict_choices(self):
        self.run_js(r'''
(async () => {
  let text = "mine", disk = {text: "outside", mtime: "2", hash: "b"}, version = {mtime: "1", hash: "a"}, tick;
  const writes = [];
  S.cur = "a.md"; S.tabs = [S.cur]; S.settings.diskCheckMs = "2000";
  S.project = {tree: [{name: "a.md", kind: "markdown"}]};
  const f = S.files[S.cur] = {text, saved: "old", original: "old"};
  S.editor = {getText: () => text, size: () => S.editor.getText().length, lineCount: () => S.editor.getText().split("\n").length, selectedSize: () => 0, setText(t) { text = t; }, forgetDocument() {},
    setSelection() {}, selection: () => ({from: 2})};
  context.api.live = async () => true;
  context.api.peekFile = async () => disk;
  context.api.restoreFileVersion = (p, v) => { version = v; };
  context.api.writeFile = async (p, t) => { writes.push([p, t, version]); };
  context.setTimeout = (fn, delay) => { if (delay === 2000) tick = fn; };
  scheduleDiskCheck(); await tick();
  assert.equal(f.conflict.text, "outside", "the timer detects an edit without a focus event");
  assert.deepEqual(version, {mtime: "1", hash: "a"}, "before the choice the disk version stays unchanged");
  await save(); assert.equal(writes.length, 0);
  resolveConflict(false);
  assert.equal(text, "mine");
  assert.equal(anyDirty(), true);
  await save(); assert.deepEqual(JSON.parse(JSON.stringify(writes)), [["a.md", "mine", {mtime: "2", hash: "b"}]]);
  text = f.text = "next draft";
  disk = {text: "newer outside", mtime: "3", hash: "c"};
  await tick();
  resolveConflict(true);
  assert.equal(text, "newer outside");
  assert.deepEqual(JSON.parse(JSON.stringify(version)), {mtime: "3", hash: "c"});
  assert.equal(anyDirty(), false);
  context.api.renderLive = async () => "";
  disk = {text: "clean refresh", mtime: "4"};
  await checkDisk();
  assert.equal(text, "clean refresh");
  assert.equal(f.conflict, undefined);
})().catch(e => {console.error(e); process.exitCode = 1;});
''')

    # a disk with one file, as the server keeps it: a save with an old hash is refused
    DISK = r'''
const disk = {}, known = {}, writes = [];
Object.assign(context.api, {live: async () => true, peekFile: async p => ({text: disk[p], mtime: "1", hash: disk[p]}), fileVersion: p => ({mtime: "1", hash: known[p]}),
  restoreFileVersion: (p, v) => { known[p] = v.hash; }, renderLive: async () => "",
  writeFile: async (p, t) => { if (context.before) context.before(); writes.push(t); if (disk[p] !== known[p]) { const e = new Error("changed on disk"); e.status = 409; throw e; } disk[p] = known[p] = t; }});
const tab = (p, t) => { S.tabs.push(p); disk[p] = known[p] = t; return S.files[p] = {text: t, saved: t, original: t}; };
S.settings = {autosaveDelayMs: "1000", outsideMarks: "1", outsideWholeFilePercent: "100", renderMode: "manual"}; S.project = {tree: []};
'''

    def test_a_save_that_another_program_overtook_is_merged_and_done_again(self):
        self.run_js(self.DISK + r'''
(async () => {
  const f = tab("a.md", "one\ntwo\nthree\nfour\nfive\n"); S.cur = "a.md";
  let text = "one, mine\ntwo\nthree\nfour\nfive\n", times = 0;
  S.editor = {getText: () => text, size: () => S.editor.getText().length, lineCount: () => S.editor.getText().split("\n").length, selectedSize: () => 0, setText(t) { text = t; }, forgetDocument() {}, setSelection() {}, selection: () => ({from: 0, to: 0})};
  disk["a.md"] = "one\ntwo\nthree, theirs\nfour\nfive\n";
  context.before = () => { if (times++ === 1) disk["a.md"] = "one\ntwo\nthree, theirs\nfour\nfive, theirs\n"; };      // and again while the merged text is saved
  await save();
  assert.equal(disk["a.md"], "one, mine\ntwo\nthree, theirs\nfour\nfive, theirs\n", "both programs' lines are in the file");
  assert.equal(text, disk["a.md"]); assert.equal(anyDirty(), false); assert.equal(writes.length, 3); assert.equal(f.conflict, undefined);
  // the plain box cannot show two versions of a line: it asks, and nothing is written until the answer
  text = f.text = text.replace("two", "two, mine"); disk["a.md"] = disk["a.md"].replace("two", "two, theirs"); const kept = disk["a.md"];
  await save();
  assert.equal(disk["a.md"], kept); assert.ok(f.conflict); assert.equal(anyDirty(), true);
  resolveConflict(false); await save();
  assert.match(disk["a.md"], /two, mine/);
})().catch(e => {console.error(e); process.exitCode = 1;});
''')

    def test_a_pause_in_the_typing_saves_every_tab_but_not_one_that_waits_for_a_choice(self):
        self.run_js(self.DISK + r'''
(async () => {
  let text = "a", timer = null, both = {}, box = null; const places = {}, taken = [];
  context.setTimeout = (fn, ms) => { if (ms === 1000) timer = fn; return 1; };
  for (const p of ["a.md", "b.md", "c.md"]) tab(p, p[0]);
  S.cur = "a.md";
  S.editor = {getText: () => text, size: () => S.editor.getText().length, lineCount: () => S.editor.getText().split("\n").length, selectedSize: () => 0, setText(t, p) { text = t; box = p; }, forgetDocument() {}, setSelection() {}, selection: () => ({from: 0, to: 0}), setSyntax() {}, focus() {}, composing: () => S.composing,
    outside: {count: p => ({taken: 0, both: both[p] || 0}), waiting: p => Array.from({length: both[p] || 0}, (_, i) => String(i)), marks: p => places[p] || [], take: (p, edits, marks) => { taken.push([p, marks.length]); }, keepMine: p => { delete both[p]; }}};
  text = "a, mine"; S.files["b.md"].text = "b, mine"; S.files["c.md"].text = "c, mine"; both["c.md"] = 1;
  saveSoon(); S.composing = true; await timer(); assert.deepEqual(writes, [], "not in the middle of a composed character");
  S.composing = false; await timer();
  assert.deepEqual(writes, ["a, mine", "b, mine"]); assert.equal(disk["c.md"], "c", "the other program's lines are nowhere but in the tab");
  assert.equal(window.appDirty(), true);
  await save(); assert.equal(anyDirty(), true); assert.equal(window.appDirty(), true);
  // the save itself finds that both changed a line: nothing is written over it, the notice comes first
  disk["b.md"] = "b, theirs"; S.files["b.md"].text = "b, mine again"; const take = S.editor.outside.take; writes.length = 0;
  S.editor.outside.take = p => { both[p] = 1; };
  await window.appSaveForBuild(); assert.equal(disk["b.md"], "b, theirs"); assert.equal(anyDirty(), true); assert.deepEqual(writes.filter(t => /^b/.test(t)), ["b, mine again"], "tried once");
  assert.equal(await window.appSaveForBuild(), false, "a second save is meant: the person has seen it"); assert.equal(disk["b.md"], "b, mine again");
  S.editor.outside.take = take; delete both["b.md"];
  // a window that closes: every tab is saved, and it stays open for the choice
  assert.equal((await window.appSaveAll()).dirty, true); assert.equal(S.cur, "c.md");
  // a new server: the places go with the tabs
  places["c.md"] = [{kind: "both", from: 0, to: 1, old: ["c"], theirs: ["c, theirs"]}];
  const checkpoint = window.appCheckpoint(); assert.equal(checkpoint.tabs[2][3].length, 1);
  document.body.inert = false; taken.length = 0;
  await window.appRestoreTabs(checkpoint);
  assert.deepEqual(taken, [["c.md", 1]]);
  // closing the tab: asked, since the other program's lines go with it
  let asked = ""; context.confirm = q => { asked = q; return false; };
  await closeTab("c.md"); assert.match(asked, /changed the same lines/); assert.ok(S.tabs.includes("c.md"));
  context.confirm = () => true; await closeTab("c.md"); assert.ok(!S.tabs.includes("c.md"));
  // off
  timer = null; S.settings.autosaveDelayMs = "0"; saveSoon(); assert.equal(timer, null);
})().catch(e => {console.error(e); process.exitCode = 1;});
''')

    # an editor for one file, whose outside part says how many lines wait for a choice (`both`), and the page's timers by their delay
    EDITOR = r'''
let text = "a", both = {}, asked = [], answers = []; const timers = {}, refuse = (status, message) => { const e = new Error(message); e.status = status; return e; };
context.setTimeout = (fn, ms) => { if (ms === 20) setTimeout(fn, 1); else timers[ms] = fn; return 1; };
context.confirm = q => { asked.push(q); return answers.length ? answers.shift() : true; };
S.settings.autosaveRetryMs = "5000";
S.editor = {getText: () => text, size: () => S.editor.getText().length, lineCount: () => S.editor.getText().split("\n").length, selectedSize: () => 0, setText(t) { text = t; }, forgetDocument(p) { delete both[p]; }, setSelection() {}, selection: () => ({from: 0, to: 0}), setSyntax() {}, focus() {},
  outside: {count: p => ({taken: 0, both: both[p] || 0}), waiting: p => Array.from({length: both[p] || 0}, (_, i) => String(i)), marks: () => [], take() {}, keepMine: p => { delete both[p]; }}};
const notice = () => { renderNotice(); const box = document.querySelector("#outsideNotice"); return box.hidden ? null : {says: box.children[0].textContent, buttons: box.children.slice(1).map(b => b.textContent), press: name => box.children.find(b => b.textContent === name).on.click()}; };
const said = () => document.querySelector("#toast").textContent;
'''

    def test_a_tab_that_closes_waits_for_the_save_under_way(self):
        self.run_js(self.DISK + self.EDITOR + r'''
(async () => {
  tab("a.md", "a"); tab("b.md", "b"); S.cur = "a.md"; context.api.readFile = async p => ({text: disk[p]});
  let go; const write = context.api.writeFile;
  context.api.writeFile = async (p, t) => { const r = await write(p, t); await new Promise(r => { go = r; }); return r; };
  text = S.files["a.md"].text = "a, mine"; saveSoon(); const saving = timers[1000]();
  const closing = closeTab("a.md"); closeTab("a.md");      // and a second click
  await new Promise(r => setTimeout(r, 30)); assert.ok(S.tabs.includes("a.md"), "not before the save is over");
  go(); await saving; await closing;
  assert.deepEqual(asked, []); assert.equal(disk["a.md"], "a, mine"); assert.ok(!S.tabs.includes("a.md")); assert.equal(S.cur, "b.md");
  // open again: read from the disk, not what the tab held
  disk["a.md"] = "a, theirs"; context.api.writeFile = write; await openFile("a.md"); assert.equal(text, "a, theirs"); assert.equal(S.files["a.md"].saved, "a, theirs");
})().catch(e => {console.error(e); process.exitCode = 1;});
''')

    def test_a_tab_that_stays_after_the_second_question_has_lost_nothing(self):
        self.run_js(self.DISK + self.EDITOR + r'''
(async () => {
  tab("a.md", "a"); S.cur = "a.md"; text = "a, mine"; both["a.md"] = 1;
  const write = context.api.writeFile; context.api.writeFile = async () => { throw refuse(500, "a filesystem operation failed"); };
  answers = [true, false]; await closeTab("a.md");
  assert.equal(asked.length, 2); assert.match(asked[0], /changed the same lines/); assert.match(asked[1], /not saved/);
  assert.ok(S.tabs.includes("a.md")); assert.equal(both["a.md"], 1, "the other program's lines still wait"); assert.equal(text, "a, mine");
  // the save finds only now that both changed a line: that is asked too
  delete both["a.md"]; asked = []; answers = [false]; context.api.writeFile = write; disk["a.md"] = "a, theirs"; S.editor.outside.take = p => { both[p] = 1; };
  await closeTab("a.md"); assert.equal(asked.length, 1); assert.match(asked[0], /changed the same lines/); assert.equal(disk["a.md"], "a, theirs"); assert.ok(S.tabs.includes("a.md"));
  asked = []; await closeTab("a.md"); assert.equal(disk["a.md"], "a, mine", "a yes is meant"); assert.equal(asked.length, 1); assert.deepEqual(plainOf(S.tabs), []);
})().catch(e => {console.error(e); process.exitCode = 1;});
const plainOf = v => JSON.parse(JSON.stringify(v));
''')

    def test_a_file_that_is_gone_or_no_text_any_more_has_a_notice_that_stays(self):
        self.run_js(self.DISK + self.EDITOR + r'''
(async () => {
  const f = tab("a.md", "a"); S.cur = "a.md"; let lost = 404; const write = context.api.writeFile, peek = context.api.peekFile, made = [];
  context.api.peekFile = async p => { if (lost) throw refuse(lost, "no"); return peek(p); };
  context.api.writeFile = async (p, t) => { if (lost === 404) throw refuse(404, "a.md does not exist"); if (lost && known[p] !== "bytes") { const e = refuse(409, "changed"); e.answer = {mtime: "9", hash: "bytes"}; throw e; } if (lost) { lost = 0; disk[p] = known[p] = t; return; } return write(p, t); };
  context.api.createFile = async (p, t) => { made.push([p, t]); if (!lost) throw refuse(409, "a.md already exists"); lost = 0; disk[p] = known[p] = t; };
  text = f.text = "a, mine"; saveSoon(); await timers[1000]();
  assert.match(notice().says, /a\.md is not on the disk any more/); assert.deepEqual(notice().buttons, ["Write It Again", "Close Tab"]); assert.equal(said(), "", "no message for a save that nobody asked for");
  await save(); assert.match(said(), /Not saved: a\.md is not on the disk/); assert.deepEqual(made, [], "nothing is written by itself"); assert.equal(anyDirty(), true);
  await notice().press("Write It Again"); assert.equal(disk["a.md"], "a, mine"); assert.equal(anyDirty(), false); assert.equal(notice(), null);
  // it comes back by itself: the notice goes, and what the file has is merged as ever
  lost = 404; await checkDisk(); assert.ok(notice()); lost = 0; await checkDisk(); assert.equal(notice(), null);
  // bytes that are no text: nothing is lost, and the window's text is written only when it is chosen
  lost = 415; text = f.text = "a, mine too"; await checkDisk(); assert.match(notice().says, /not UTF-8 text any more/); assert.deepEqual(notice().buttons, ["Keep Mine", "Close Tab"]);
  await save(); assert.equal(disk["a.md"], "a, mine");
  await notice().press("Keep Mine"); assert.equal(disk["a.md"], "a, mine too"); assert.equal(notice(), null); assert.equal(anyDirty(), false);
})().catch(e => {console.error(e); process.exitCode = 1;});
''')

    def test_a_save_by_itself_that_fails_is_said_in_the_notice_and_tried_again(self):
        self.run_js(self.DISK + self.EDITOR + r'''
(async () => {
  const f = tab("a.md", "a"); S.cur = "a.md"; const write = context.api.writeFile; let tries = 0;
  context.api.writeFile = async () => { tries++; throw new TypeError("Failed to fetch"); };
  text = f.text = "a, mine"; saveSoon(); await timers[1000]();
  assert.match(notice().says, /a\.md is not saved: pdfmd's server does not answer\. It is tried again by itself\./); assert.equal(said(), "");
  await timers[5000](); assert.equal(tries, 2);
  context.api.writeFile = write; await timers[5000](); assert.equal(disk["a.md"], "a, mine"); assert.equal(notice(), null);
  // typed back to what the file has: nothing is left to say
  context.api.writeFile = async () => { throw refuse(500, "a filesystem operation failed"); };
  text = f.text = "b"; await timers[5000](); assert.match(notice().says, /a filesystem operation failed\./); text = f.text = "a, mine"; await timers[5000](); assert.equal(notice(), null);
})().catch(e => {console.error(e); process.exitCode = 1;});
''')

    def test_a_file_that_is_only_opened_is_never_written(self):
        self.run_js(self.DISK + self.EDITOR + r'''
(async () => {
  disk["a.md"] = known["a.md"] = "x\ry\r\nz\n"; context.api.readFile = async p => ({text: disk[p]});      // an editor has one kind of line break
  const as = t => t.replace(/\r\n?/g, "\n"); S.editor.getText = () => as(text);
  await openFile("a.md"); assert.equal(anyDirty(), false); await checkDisk(); assert.equal(anyDirty(), false);
  saveSoon(); await timers[1000](); assert.deepEqual(writes, []); assert.equal(disk["a.md"], "x\ry\r\nz\n");
})().catch(e => {console.error(e); process.exitCode = 1;});
''')

    def test_an_empty_project_can_start_a_document_and_a_tied_project_can_choose(self):
        self.run_js(r'''
(async () => {
  let text = "";
  S.editor = {getText: () => text, size: () => S.editor.getText().length, lineCount: () => S.editor.getText().split("\n").length, selectedSize: () => 0, setText(t) { text = t; },
    setSelection() {}, selection: () => ({from: 0}), focus() {}};
  S.project = {main: null, mainCandidates: [], tree: []};
  showProjectStart();
  assert.equal(document.querySelector("#projectEmpty").hidden, false);
  context.api.createFile = async name => { assert.equal(name, "untitled.md"); };
  context.api.project = async () => ({main: "untitled.md", tree: [{name: "untitled.md", kind: "markdown"}]});
  context.api.readFile = async p => ({text: p});
  await newFile();
  assert.equal(S.cur, "untitled.md");
  assert.equal(document.querySelector("#projectEmpty").hidden, true);
  const tree = [{name: "one.md"}, {name: "two.md"}];
  S.project = {main: null, mainCandidates: ["one.md", "two.md"], tree};
  showProjectStart();
  assert.equal(document.querySelector("#projectTie").hidden, false);
  const select = document.querySelector("#mainCandidates");
  assert.deepEqual(select.children.map(option => option.value), ["one.md", "two.md"]);
  select.value = "two.md";
  context.api.chooseMain = async name => ({main: name, mainCandidates: [], tree});
  await chooseMain();
  assert.equal(S.cur, "two.md");
  assert.equal(document.querySelector("#projectTie").hidden, true);
})().catch(e => {console.error(e); process.exitCode = 1;});
''')

    def test_the_native_quit_saves_every_changed_tab_and_says_what_stays_unsaved(self):
        # Colophon asks the page before the app quits (appDirty) and saves it all (appSaveAll): a refused save keeps the app open
        self.run_js(r'''
(async () => {
  let text = "a edited";
  const writes = [];
  S.tabs = ["a.md", "b.md", "c.md", "pic.png", "d.md"]; S.cur = "a.md";
  S.files["a.md"] = {text: "a", saved: "a"};
  S.files["b.md"] = {text: "b edited", saved: "b"};
  S.files["c.md"] = {text: "c edited", saved: "c"};
  S.files["pic.png"] = {view: "image", text: "", saved: ""};
  S.files["d.md"] = {text: "d", saved: "d"};
  S.editor = {getText: () => text, size: () => text.length};
  context.api.fileVersion = () => ({mtime: "1", hash: "a"});
  context.api.writeFile = async (p, t) => {
    writes.push([p, t]);
    if (p === "c.md") { const e = new Error("changed on disk"); e.status = 409; throw e; }
    return {};
  };
  assert.equal(typeof window.appDirty, "function");
  assert.equal(window.appDirty(), true, "the current tab counts by the editor's text");
  const first = await window.appSaveAll();
  assert.deepEqual(writes, [["a.md", "a edited"], ["b.md", "b edited"], ["c.md", "c edited"]], "only the tabs with changes are written");
  assert.equal(S.files["a.md"].saved, "a edited");
  assert.equal(S.files["b.md"].saved, "b edited");
  assert.equal(first.dirty, true, "a refused save leaves something unsaved");
  context.api.writeFile = async () => ({});
  assert.equal((await window.appSaveAll()).dirty, false);
  assert.equal(window.appDirty(), false);
})().catch(e => {console.error(e); process.exitCode = 1;});
''')


@unittest.skipUnless(NODE, "needs Node.js")
class WordsInAPdf(unittest.TestCase):
    def test_a_match_is_what_a_person_reads(self):
        """js/pdffind.js: where a query stands in the pieces that pdf.js gives, as [piece, letter, piece, letter]."""
        code = r"""
const assert = require("assert"); require(process.argv[1]);
const {all} = globalThis.AppPdfFind, lines = (...text) => text.map(str => ({str, hasEOL: true}));
const is = (items, query, ...places) => assert.deepStrictEqual(all(items, query), places, query);
is(lines("One small paper"), "SMALL  Paper", [0, 4, 0, 15]);
is(lines("The \ufb01rst hyphen-", "ated word"), "first hyphenated word", [0, 4, 1, 9]);
is(lines("a well-", "known fact"), "well-known", [0, 2, 1, 5]);
is(lines("a well-", "known fact"), "wellknown", [0, 2, 1, 5]);
is(lines("Table 1-", "Results"), "1- results", [0, 6, 1, 7]);
is(lines("\u049a\u0430\u0437\u0430\u049b  \u0442\u0456\u043b\u0456", "\u0436\u04d9\u043d\u0435"), "\u049b\u0430\u0437\u0430\u049b \u0442\u0456\u043b\u0456 \u0416\u04d8\u041d\u0415", [0, 0, 1, 4]);
is(lines("aaaaa"), "aa", [0, 0, 0, 2], [0, 2, 0, 4]);
is([{str: "foo"}, {str: " "}, {str: "bar", hasEOL: true}, {str: "", hasEOL: true}, {str: "baz"}], "foo bar baz", [0, 0, 4, 3]);
is(lines("soft\u00adly"), "softly", [0, 0, 0, 7]);
is(lines("a\u{1d499}b"), "xb", [0, 1, 0, 4]);
is(lines("x y"), "  "); is(lines("x y"), ""); is([], "x"); is(lines("x"), "xx");
"""
        done = subprocess.run([NODE, "-e", code, str(WEB / "js" / "pdffind.js")], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)


@unittest.skipUnless(NODE and shutil.which("pandoc"), "needs node and Pandoc")
class LivePreview(unittest.TestCase):
    def test_reverting_to_original_renders_that_exact_source(self):
        script = r'''
const fs = require("fs"), path = require("path"), vm = require("vm"), assert = require("assert");
const {execFileSync} = require("child_process");
const [web, python, launcher, folder] = process.argv.slice(1);
let renders = 0;
const context = {
  FIXTURES: {settingsSchema: [], syntaxes: {roles: []}}, location: {protocol: "http:", hash: ""},
  fetch: async (url, opts = {}) => {
    const args = [launcher, "--api", opts.method || "GET", url];
    if (opts.body) args.push(opts.body);
    if (url === "/api/render") renders++;
    const data = JSON.parse(execFileSync(python, args, {cwd: folder, env: process.env,
      stdio: ["ignore", "pipe", "pipe"], encoding: "utf8"}));
    return {ok: true, json: async () => data};
  },
};
context.window = context;
vm.runInNewContext(fs.readFileSync(path.join(web, "js/api.js"), "utf8"), context);
(async () => {
  const api = context.api;
  const original = await api.renderLive("doc.md", "Original", true);
  const edited = await api.renderLive("doc.md", "Edited", false);
  assert.notEqual(original, edited);
  const reverted = await api.renderLive("doc.md", "Original", true);
  assert.equal(reverted, original, "Undo must show the original preview");
  assert.equal(renders, 3);
  assert.equal(await api.renderLive("doc.md", "Original", false), original);
  assert.equal(renders, 3, "the exact source can be reused even when unchanged is false");
  await api.renderLive("doc.md", "Original\n", false);
  assert.equal(renders, 4, "cache keys include trailing whitespace");
})().catch(e => {console.error(e); process.exitCode = 1;});
'''
        with tempfile.TemporaryDirectory(prefix="pdfmd-web-preview-") as directory:
            root = Path(directory)
            (root / "doc.md").write_text("Original", encoding="utf-8")
            env = {**os.environ, "XDG_CONFIG_HOME": str(root / "config"),
                   "XDG_CACHE_HOME": str(root / "cache"), "XDG_DATA_HOME": str(root / "data"),
                   "PDFMD_CONFIG": "", "PDFMD_NO_PROMPT": "1"}
            done = subprocess.run([NODE, "-e", script, str(WEB), sys.executable,
                                   str(ROOT / "scripts" / "pdfmd"), str(root)], env=env,
                                  stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=60)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


class FindBar(unittest.TestCase):
    def test_search_colour_variables_and_pdf_white_page(self):
        app_css = (WEB / "css" / "app.css").read_text(encoding="utf-8")
        reader_css = (WEB / "css" / "reader.css").read_text(encoding="utf-8")
        dark_at = app_css.index(':root[data-look="dark"]')
        light_block, dark_block = app_css[:dark_at], app_css[dark_at:app_css.index("}", dark_at) + 1]
        for name, light_val, dark_val in (
            ("--found", "#ffe98c", "#6b5a1c"),
            ("--found-now", "#ffb266", "#a85a10"),
            ("--found-tick", "#f0b400", "#c79a1a"),
            ("--found-tick-now", "#f07800", "#f08a2c"),
        ):
            self.assertRegex(light_block, rf"{re.escape(name)}:\s*{re.escape(light_val)}\b")
            self.assertRegex(dark_block, rf"{re.escape(name)}:\s*{re.escape(dark_val)}\b")
        # --ed-mirror stays what it is for blocks that belong together
        self.assertIn("--ed-mirror: rgba(255,196,0,.35);", light_block)
        self.assertIn("--ed-mirror: rgba(255,196,0,.28);", dark_block)
        # text matches and PDF matches use --found and --found-now, never hardcoded yellow/orange
        self.assertRegex(app_css, r"\.cm-found\s*\{[^}]*var\(--found\)")
        self.assertRegex(app_css, r"\.cm-found(?:\.cm-found-now|-now)\s*\{[^}]*var\(--found-now\)")
        self.assertRegex(app_css, r"\.pdfFound\s+i\s*\{[^}]*var\(--found\)")
        self.assertRegex(app_css, r"\.pdfFound\s+i\.now\s*\{[^}]*var\(--found-now\)")
        self.assertNotIn("rgba(255,205,0", app_css)
        self.assertNotIn("rgba(255,130,0", app_css)
        # PDF pages always use the light search colours even in dark mode
        self.assertRegex(app_css, r":root\[data-look=\"dark\"\]\s+\.pdfFound[^{]*\{[^}]*--found:\s*var\(--found-light\)")
        # reader ticks use --found-tick and --found-tick-now
        self.assertIn("var(--found-tick)", reader_css)
        self.assertIn("var(--found-tick-now)", reader_css)
        self.assertNotIn("--match:", reader_css)
        self.assertNotIn("--current:", reader_css)

    def test_bar_lives_in_bottom_row_with_upward_list_and_narrow_rules(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        app_css = (WEB / "css" / "app.css").read_text(encoding="utf-8")
        editor_pane = html[html.index('<section id="editorPane">'):html.index("</section>")]
        self.assertNotIn('id="find"', editor_pane, "#find leaves #editorPane")
        self.assertIn('<div id="find" hidden></div>', html)
        self.assertLess(html.index("</main>"), html.index('<div id="find" hidden></div>'))
        self.assertRegex(app_css, r"#find\s*\{[^}]*grid-area:\s*stat\b")
        self.assertRegex(app_css, r"#app:has\(#find:not\(\[hidden\]\)\)\s+#status\s*\{[^}]*display:\s*none")
        self.assertRegex(app_css, r"body\[data-layout=focus\]\s+#app:has\(#find:not\(\[hidden\]\)\)")
        self.assertRegex(app_css, r"#findRows\s*\{[^}]*bottom:\s*100%")
        self.assertRegex(app_css, r"#findRows\s*\{[^}]*max-height:\s*30vh")
        self.assertRegex(app_css, r"@container\s*\(max-width:\s*625px\)[^{]*\{[^}]*#findList\s*\{\s*display:\s*none")
        self.assertRegex(app_css, r"@container\s*\(max-width:\s*\d+px\)[^{]*\{[^}]*#findMore\s*\{\s*display:\s*none")

    def test_find_words_are_in_words_file_and_fixtures(self):
        words = json.loads((WEB / "words" / "en.json").read_text(encoding="utf-8"))
        self.assertIn("find", words)
        find_words = words["find"]
        for key in ("find", "findOf", "findNone", "replaceWith", "replace", "replaceIn", "list"):
            self.assertIn(key, find_words)
        script = (WEB / "js" / "findbar.js").read_text(encoding="utf-8")
        used = set(re.findall(r'\bword\("(\w+)"', script))
        self.assertEqual(sorted(set(find_words) - used), [], "unused keys in words/en.json find section")
        self.assertEqual(sorted(used - set(find_words)), [], "findbar.js asks for a missing word key")
        fixtures_text = (WEB / "fixtures" / "fixtures.js").read_text(encoding="utf-8")
        fixtures = json.loads(fixtures_text[fixtures_text.index("{"):-2])
        self.assertEqual(fixtures["words"]["en"]["find"], find_words, "run python3 gui/web/tools/sync_syntax_fixture.py")
        words = {path.stem: json.loads(path.read_text(encoding="utf-8")) for path in (WEB / "words").glob("*.json")}
        self.assertEqual(fixtures["words"], words, "the demo page stops at a word it lacks: run python3 gui/web/tools/sync_syntax_fixture.py")

    @unittest.skipUnless(NODE, "needs node")
    def test_findbar_behaviour_ticks_5000_kazakh_and_long_failing_regex(self):
        script = r'''
const fs = require("fs"), path = require("path"), vm = require("vm"), assert = require("assert");
const web = process.argv[1];
const words = JSON.parse(fs.readFileSync(path.join(web, "words/en.json"), "utf8")).find;

// Minimal DOM supporting attributes, hierarchy, classes, focus, events and queries
class Elem {
  constructor(tag) {
    this.tagName = tag.toUpperCase(); this.children = []; this.attrs = {}; this.listeners = {};
    this.style = {}; this.hidden = false; this.disabled = false; this.value = ""; this.rows = 1;
    this.parentNode = null; this.clientHeight = 600; this._className = "";
    this.classList = {
      add: (...c) => { const s = new Set(this._className.split(/\s+/).filter(Boolean)); c.forEach(x => s.add(x)); this._className = [...s].join(" "); },
      remove: (...c) => { const s = new Set(this._className.split(/\s+/).filter(Boolean)); c.forEach(x => s.delete(x)); this._className = [...s].join(" "); },
      contains: c => this._className.split(/\s+/).includes(c),
      toggle: (c, on) => (on ? this.classList.add(c) : this.classList.remove(c)),
    };
  }
  get className() { return this._className; }
  set className(v) { this._className = v || ""; }
  get isConnected() { let n = this; while (n) { if (n === doc.body) return true; n = n.parentNode; } return false; }
  get textContent() { return this._text !== undefined ? this._text : this.children.map(c => typeof c === "string" ? c : c.textContent).join(""); }
  set textContent(v) { this.children = []; this._text = String(v); }
  append(...kids) {
    delete this._text;
    for (const k of kids) {
      if (k === "" || k == null) continue;
      if (typeof k === "string") this.children.push(k);
      else { if (k.parentNode) k.parentNode.children = k.parentNode.children.filter(x => x !== k); k.parentNode = this; this.children.push(k); }
    }
  }
  replaceChildren(...kids) { this.children = []; delete this._text; this.append(...kids); }
  setAttribute(k, v) { this.attrs[k] = String(v); if (k === "id") this.id = String(v); }
  getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  addEventListener(type, fn) { (this.listeners[type] = this.listeners[type] || []).push(fn); }
  dispatchEvent(ev) {
    ev.target = ev.target || this; let cur = this, stopped = false;
    ev.stopPropagation = () => { stopped = true; }; ev.preventDefault = () => { ev.defaultPrevented = true; };
    while (cur && !stopped) {
      for (const fn of cur.listeners[ev.type] || []) fn(ev);
      cur = ev.bubbles ? cur.parentNode : null;
    }
  }
  click() { if (!this.disabled && this.onclick) this.onclick({ target: this }); }
  focus() { doc.activeElement = this; }
  select() {}
  scrollIntoView() {}
  all(pred, out = []) {
    for (const c of this.children) if (c instanceof Elem) { if (pred(c)) out.push(c); c.all(pred, out); }
    return out;
  }
  byId(id) { return this.all(n => n.id === id)[0] || null; }
}
const doc = { body: new Elem("body"), activeElement: null, createElement: tag => new Elem(tag) };
const ctx = { window: {}, document: doc, Uint32Array, Float64Array, Map, Set, Math, Promise, setTimeout, clearTimeout, Event: class { constructor(t) { this.type = t; this.bubbles = true; } }, Worker: undefined, ResizeObserver: class { observe() {} disconnect() {} } };
ctx.window = ctx;
vm.runInNewContext(fs.readFileSync(path.join(web, "js/find.js"), "utf8"), ctx);
vm.runInNewContext(fs.readFileSync(path.join(web, "js/findbar.js"), "utf8"), ctx);

// Fake editor with undo history and mark tracking
let text = "One two one\ntwo ONE\nx one\n", sel = { from: 0, to: 0 }, shownFound = [], history = [], locked = false, focused = 0;
const ed = {
  getText: () => text,
  lineCount: () => text.split("\n").length,
  selection: () => ({ ...sel }),
  setSelection(a, b) { sel = { from: a, to: b == null ? a : b }; },
  slice: (a, b) => text.slice(a, b),
  showFound(p) { shownFound = [...p]; },
  change(changes) {
    if (locked) return;
    history.push(text);
    let out = "", at = 0;
    for (const c of changes) { out += text.slice(at, c.from) + c.insert; at = c.to; }
    text = out + text.slice(at);
  },
  undo() { if (history.length) text = history.pop(); },
  focus() { focused++; },
};
const box = new Elem("div"), ticksHost = new Elem("div");
doc.body.append(ticksHost, box);
const nums = { findSeconds: 2, findListMost: 1000, statusDelayMs: 10 };
const bar = ctx.AppFindBar(box, { editor: () => ed, ticksHost: () => ticksHost, readable: () => true, locked: () => locked, num: k => nums[k], label: () => "F3", words: () => words });

(async () => {
  // Tab order matches screen order; with one sheet (no live view) the chooser and other-sheet button are hidden
  const focusable = box.all(n => (n.tagName === "TEXTAREA" || n.tagName === "BUTTON") && !n.hidden && !n.parentNode?.hidden).map(n => n.id);
  assert.deepEqual(focusable, ["findText", "findCase", "findWord", "findRegex", "findPrevious", "findNext", "findMore", "findList", "findClose", "findBy", "findReplace", "findReplaceAll"]);
  assert.equal(box.byId("findSays").getAttribute("role"), "status");
  assert.equal(box.byId("findScope").hidden, true, "single sheet hides chooser");
  assert.equal(box.byId("findOther").hidden, true, "single sheet hides other-sheet button");

  // Search, count, ticks, Replace All button wording
  bar.open();
  const what = box.byId("findText"), by = box.byId("findBy"), says = box.byId("findSays");
  const prev = box.byId("findPrevious"), next = box.byId("findNext"), more = box.byId("findMore"), listBtn = box.byId("findList"), closeBtn = box.byId("findClose");
  const repAll = box.byId("findReplaceAll");
  what.value = "one"; what.dispatchEvent(new ctx.Event("input")); await new Promise(r => setTimeout(r, 10));
  assert.equal(says.textContent, "1 of 4");
  assert.equal(shownFound.length, 8);
  assert.equal(prev.hidden, false); assert.equal(next.hidden, false); assert.equal(more.hidden, false); assert.equal(listBtn.hidden, false);
  const ticks = () => ticksHost.all(n => n.tagName === "I");
  assert.equal(ticks().length, 3, "4 matches across 3 lines produce 3 ticks");
  assert.equal(ticks().filter(t => t.classList.contains("now")).length, 1);

  // Replace All wording: plural and singular
  bar.open(true); await new Promise(r => setTimeout(r, 10));
  assert.equal(repAll.textContent, "Replace All 4 in the Text");
  what.value = "x"; what.dispatchEvent(new ctx.Event("input")); await new Promise(r => setTimeout(r, 10));
  assert.equal(repAll.textContent, "Replace 1 in the Text");

  // Nothing found hides arrows, Replace (when not open) and List, keeps Close
  more.click(); // close Replace row
  what.value = "camel"; what.dispatchEvent(new ctx.Event("input")); await new Promise(r => setTimeout(r, 10));
  assert.equal(says.textContent, "Not found");
  assert.equal(prev.hidden, true); assert.equal(next.hidden, true); assert.equal(more.hidden, true); assert.equal(listBtn.hidden, true);
  assert.equal(closeBtn.hidden, false);
  assert.equal(ticks().length, 0);

  // Locked text refuses replace
  what.value = "one"; what.dispatchEvent(new ctx.Event("input")); await new Promise(r => setTimeout(r, 10));
  bar.open(true); by.value = "TWO"; locked = true;
  box.byId("findReplace").click(); await new Promise(r => setTimeout(r, 10));
  assert.ok(text.includes("One"), "locked text is not replaced");
  repAll.click(); await new Promise(r => setTimeout(r, 10));
  assert.ok(text.includes("One"), "locked text is not replace-all'd");
  locked = false;

  // Replace All is one step of Undo
  repAll.click(); await new Promise(r => setTimeout(r, 10));
  assert.equal(says.textContent, "4 replaced");
  assert.ok(!text.toLowerCase().includes("one"));
  ed.undo();
  assert.equal(text, "One two one\ntwo ONE\nx one\n");

  // 5,000 matches: fast, counted accurately, ticks capped at <= 1 per pixel row
  text = Array.from({ length: 5000 }, (_, i) => "word " + i).join("\n") + "\n";
  sel = { from: 0, to: 0 };
  const t0 = Date.now();
  what.value = "word"; what.dispatchEvent(new ctx.Event("input")); await new Promise(r => setTimeout(r, 20));
  const elapsed = Date.now() - t0;
  assert.equal(says.textContent, "1 of 5,000");
  assert.equal(repAll.textContent, "Replace All 5,000 in the Text");
  assert.ok(ticks().length > 0 && ticks().length <= ticksHost.clientHeight, "at most one tick per pixel row: " + ticks().length);
  assert.equal(ticks().filter(t => t.classList.contains("now")).length, 1);
  assert.ok(elapsed < 2000, "5,000 matches stayed fast: " + elapsed + " ms");

  // Kazakh and Russian letters (ә ғ қ ң ө ұ ү һ і, and й as two characters: what is found today is found after)
  const nfd = "и\u0306", nfc = "\u0439";
  text = "Ә Ғ Қ Ң Ө Ұ Ү Һ І ә ғ қ ң ө ұ ү һ і\nҚала қалалар ҚАЛА\nма" + nfd + " ма" + nfd + "лар май\nОтчёт отчёт\n";
  sel = { from: 0, to: 0 };
  what.value = "ә ғ қ ң ө ұ ү һ і"; what.dispatchEvent(new ctx.Event("input")); await new Promise(r => setTimeout(r, 10));
  assert.equal(says.textContent, "1 of 2", "Kazakh letters case-insensitive");
  box.byId("findWord").click(); await new Promise(r => setTimeout(r, 10));
  what.value = "қала"; what.dispatchEvent(new ctx.Event("input")); await new Promise(r => setTimeout(r, 10));
  assert.equal(says.textContent, "1 of 2", "Kazakh whole word skips қалалар");
  what.value = "ма" + nfd; what.dispatchEvent(new ctx.Event("input")); await new Promise(r => setTimeout(r, 10));
  assert.equal(says.textContent, "1 of 1", "decomposed й whole word skips маи\u0306лар");
  box.byId("findWord").click(); // word off
  what.value = nfc; what.dispatchEvent(new ctx.Event("input")); await new Promise(r => setTimeout(r, 10));
  assert.equal(says.textContent, "1 of 1", "composed й matches composed й only, as today");
  what.value = "ОТЧЁТ"; what.dispatchEvent(new ctx.Event("input")); await new Promise(r => setTimeout(r, 10));
  assert.equal(says.textContent, "1 of 2", "Russian case-insensitive");

  // Long failing expression: invalid syntax and worker timeout
  box.byId("findRegex").click();
  what.value = "(a+".repeat(20); what.dispatchEvent(new ctx.Event("input")); await new Promise(r => setTimeout(r, 10));
  assert.equal(what.getAttribute("aria-invalid"), "true");
  assert.ok(says.textContent && says.textContent !== "Not found");
  assert.equal(ticks().length, 0);

  // Worker timeout stops a long expression
  let terminated = 0;
  ctx.URL = { createObjectURL: () => "blob:x" }; ctx.Blob = class {};
  ctx.Worker = class { postMessage() {} terminate() { terminated++; } };
  const bar2 = ctx.AppFindBar(new Elem("div"), { editor: () => ed, readable: () => true, num: k => k === "findSeconds" ? 0.05 : nums[k], label: () => "", words: () => words });
  bar2.open();
  const w2 = bar2.isOpen && bar2; // keep reference
  assert.ok(w2.isOpen());
  const box2 = new Elem("div");
  const bar3 = ctx.AppFindBar(box2, { editor: () => ed, readable: () => true, num: k => k === "findSeconds" ? 0.05 : nums[k], label: () => "", words: () => words });
  bar3.open();
  box2.byId("findRegex").click();
  box2.byId("findText").value = "(a+)+b"; box2.byId("findText").dispatchEvent(new ctx.Event("input"));
  await new Promise(r => setTimeout(r, 120));
  assert.ok(terminated >= 1, "slow worker terminated");
  assert.equal(box2.byId("findSays").textContent, "Stopped after 0.05 s");
  bar2.close(); bar3.close();

  // Esc closes bar, clears marks and ticks, returns focus to editor
  const fBefore = focused;
  const esc = { type: "keydown", key: "Escape", bubbles: true };
  what.dispatchEvent(esc);
  assert.equal(bar.isOpen(), false);
  assert.equal(shownFound.length, 0);
  assert.equal(ticks().length, 0);
  assert.ok(focused > fBefore);
})().catch(e => { console.error(e); process.exitCode = 1; });
'''
        done = subprocess.run([NODE, "-e", script, str(WEB)], env={**os.environ},
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    @unittest.skipUnless(NODE, "needs node")
    def test_focus_mode_escape_and_failed_build_while_find_is_open(self):
        harness = (ROOT / "tests" / "web_app_harness.js").read_text(encoding="utf-8")
        script = r'''
(async () => {
  let findOpen = true, closed = 0;
  S.find = { isOpen: () => findOpen, close: () => { findOpen = false; closed++; } };
  S.layout = "focus";
  S.keys = pageKeys();
  context.api.store = { set() {} };
  const pressEsc = () => {
    let prevented = 0;
    onKey({ key: "Escape", code: "Escape", altKey: false, ctrlKey: false, shiftKey: false, metaKey: false,
      target: { closest: () => null }, preventDefault() { prevented++; }, stopPropagation() {} });
    return prevented;
  };
  assert.equal(pressEsc(), 1);
  assert.equal(closed, 1, "first Esc closes the find bar");
  assert.equal(S.layout, "focus", "and stays in focus mode");
  pressEsc();
  assert.equal(S.layout, "split", "second Esc leaves focus mode");

  // Failed build in focus mode while find bar is open still reports the failure visibly
  S.layout = "focus"; findOpen = true;
  S.project = { main: "a.md", tree: [{ name: "a.md", kind: "markdown" }] };
  S.tabs = ["a.md"]; S.cur = "a.md"; S.files["a.md"] = { text: "x", saved: "x" };
  S.editor = { getText: () => "x", size: () => 1 };
  context.api.stoppable = async () => true;
  context.api.build = async () => ({ ok: false, failed: true, stopped: false, summary: "missing package", message: "missing package" });
  await runBuild();
  assert.match(document.querySelector("#toast").textContent, /missing package/);
  const box = document.querySelector("#log").firstChild;
  assert.ok(box && box.className === "outcome", "outcome banner stands over the build log too");
  assert.ok(box.children.some(c => c.children[0] === "The PDF was not built."));
  assert.ok(box.children.some(c => c.children[0] === "missing package"));
  // A file that could not be saved still shows its notice while the find bar is open
  S.files["a.md"].text = "edited"; S.files["a.md"].unsaved = "disk full";
  renderNotice();
  assert.equal(document.querySelector("#outsideNotice").hidden, false);
  assert.match(document.querySelector("#outsideNotice").children[0].textContent, /not saved: disk full/);
})().catch(e => { console.error(e); process.exitCode = 1; });
'''
        done = subprocess.run([NODE, "-e", harness + "\n" + script, str(WEB)], env={**os.environ, "PLATFORM": "Win32"},
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_part_b_html_css_and_words(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        app_css = (WEB / "css" / "app.css").read_text(encoding="utf-8")
        words = json.loads((WEB / "words" / "en.json").read_text(encoding="utf-8"))["find"]
        self.assertIn('<script src="js/findpairs.js"></script>', html)
        self.assertLess(html.index('js/findpairs.js'), html.index('js/findbar.js'))
        for key in ("inBoth", "inTextOnly", "inLiveOnly", "onlyText", "onlyLive", "notHere", "inText", "inLive", "scope"):
            self.assertIn(key, words)
        for absent in ("onlyPdf", "inPdfOnly", "inPdf"):
            self.assertNotIn(absent, words, "PDF-in-front words stay out in Part B")
        self.assertIn("::highlight(colophon-found)", app_css)
        self.assertIn("::highlight(colophon-found-now)", app_css)
        self.assertIn(".liveFound", app_css)
        self.assertIn("#findScope", app_css)
        self.assertRegex(app_css, r"#findScopeMenu\s*\{[^}]*width:\s*176px")
        self.assertRegex(app_css, r"#findScopeMenu\s*\{[^}]*bottom:\s*calc\(100%\s*\+\s*6px\)")
        self.assertRegex(app_css, r"#findScopeMenu\s*\{[^}]*border-radius:\s*var\(--sheet\)")
        self.assertRegex(app_css, r"#findScopeMenu\s+button\s*\{[^}]*height:\s*28px")

    @unittest.skipUnless(NODE, "needs node")
    def test_findpairs_table_kazakh_markup_and_5000_matches(self):
        script = r'''
const fs = require("fs"), path = require("path"), vm = require("vm"), assert = require("assert");
const web = process.argv[1];
const ctx = { window: {}, Uint32Array, Int32Array, Uint8Array, Map, Set, Math };
ctx.window = ctx;
vm.runInNewContext(fs.readFileSync(path.join(web, "js/find.js"), "utf8"), ctx);
vm.runInNewContext(fs.readFileSync(path.join(web, "js/findpairs.js"), "utf8"), ctx);
const P = ctx.AppFindPairs, F = ctx.AppFind;

// Named constant for 10-letter context
assert.equal(P.CONTEXT_LETTERS, 10);

// 1. Block indexing: NFKC, case, soft hyphen, whitespace, hasEOL, Kazakh, decomposed й
{
  // Ligature + soft hyphen + whitespace collapse
  const idx = P.indexBlock([{ str: "  The  ﬁle\u00adname  " }, { str: "is   here\n" }]);
  assert.equal(idx.text, "the filename is here");
  const hits = P.searchBlock({ text: "filename", case: false, word: false, regex: false }, idx);
  assert.deepEqual(hits, [[4, 12]]);
  assert.deepEqual(P.mapMatch(idx, 4, 12), [0, 7, 0, 15], "maps ﬁle\\u00adname back to exact original offsets");

  // hasEOL dehyphenation vs divided
  const h1 = P.indexBlock([{ str: "hy-", hasEOL: true }, { str: "phen" }]);
  assert.equal(h1.text, "hyphen");
  const h2 = P.indexBlock([{ str: "hy-", hasEOL: true }, { str: "phen" }], { divided: true });
  assert.equal(h2.text, "hy-phen");
  const cell = P.indexBlock([{ str: "a-", sep: true }, { str: "b" }]);
  assert.equal(cell.text, "a- b", "table cell separator never dehyphenates");

  // Kazakh letters (ә ғ қ ң ө ұ ү һ і) and decomposed й (и\u0306)
  const kzRaw = "Ә Ғ Қ Ң Ө Ұ Ү Һ І және маи\u0306 май";
  const kzIdx = P.indexBlock([{ str: kzRaw }], { caseSensitive: false });
  assert.equal(kzIdx.text, "ә ғ қ ң ө ұ ү һ і және май май");
  const kzHits = P.searchBlock({ text: "ә ғ қ ң ө ұ ү һ і", case: false, word: true, regex: false }, kzIdx);
  assert.equal(kzHits.length, 1);
  assert.deepEqual(P.mapMatch(kzIdx, kzHits[0][0], kzHits[0][1]), [0, 0, 0, 17]);

  // Decomposed й query finds both decomposed and composed, and maps decomposed back to BOTH code units (и + \u0306)
  const yHits = P.searchBlock({ text: "маи\u0306", case: false, word: true, regex: false }, kzIdx);
  assert.equal(yHits.length, 2);
  const firstMapped = P.mapMatch(kzIdx, yHits[0][0], yHits[0][1]);
  assert.equal(kzRaw.slice(firstMapped[1], firstMapped[3]), "маи\u0306");
  const secondMapped = P.mapMatch(kzIdx, yHits[1][0], yHits[1][1]);
  assert.equal(kzRaw.slice(secondMapped[1], secondMapped[3]), "май");

  // Case-sensitive preserves case while still doing NFKC
  const csIdx = P.indexBlock([{ str: "Әр маи\u0306" }], { caseSensitive: true });
  assert.equal(P.searchBlock({ text: "әр", case: true, word: false, regex: false }, csIdx).length, 0);
  assert.equal(P.searchBlock({ text: "Әр", case: true, word: false, regex: false }, csIdx).length, 1);
  assert.equal(P.searchBlock({ text: "май", case: true, word: false, regex: false }, csIdx).length, 1);

  // Regex on block with ^ and $
  const reIdx = P.indexBlock([{ str: "Alpha beta alpha" }], { caseSensitive: true });
  assert.deepEqual(P.searchBlock({ text: "^alpha", case: false, word: false, regex: true }, reIdx), [[0, 5]]);
  assert.deepEqual(P.searchBlock({ text: "alpha$", case: false, word: false, regex: true }, reIdx), [[11, 16]]);
}

// Helper to run pairing on a test case
function runCase(text, blocksSpec, q) {
  const textPlaces = F.all(q, text).flatMap(([a, b]) => [a, b]);
  const blocks = blocksSpec.map(b => {
    const idx = P.indexBlock([{ str: b.text }], { caseSensitive: q.regex ? true : q.case });
    const matches = P.searchBlock(q, idx);
    return { lines: b.lines, text: idx.text, matches };
  });
  return P.pair({ text, textPlaces, blocks });
}

// 2. Picture 01-03: the-lake.md exact scenario (4 places)
{
  const lake = [
    "# The harbour",
    "",
    "Aralsk was a *fishing port*. The water drew",
    "back so far that the **ships stayed behind**",
    "in the sand.",
    "",
    "<!-- find the water level for 1960 -->",
    "",
    "Two rivers fed the lake:",
    "",
    "- the Syr Darya, in the north",
    "- the Amu Darya, in the south",
    "",
    "## The north comes back",
    "",
    "In 2005 a dam closed off the northern part,",
    "the [Small Aral](north.md). The water has",
    "risen since, and it is less salty [@atlas].",
  ].join("\n");
  const blocks = [
    { lines: [1, 1], text: "The harbour" },
    { lines: [3, 5], text: "Aralsk was a fishing port. The water drew back so far that the ships stayed behind in the sand." },
    { lines: [9, 9], text: "Two rivers fed the lake:" },
    { lines: [11, 11], text: "the Syr Darya, in the north" },
    { lines: [12, 12], text: "the Amu Darya, in the south" },
    { lines: [14, 14], text: "The north comes back" },
    { lines: [16, 18], text: "In 2005 a dam closed off the northern part, the Small Aral. The water has risen since, and it is less salty (Water Atlas 2005)." },
  ];
  const places = runCase(lake, blocks, { text: "water", case: false, word: false, regex: false });
  assert.deepEqual(places.map(p => p.kind), ["both", "text", "both", "live"]);
  assert.equal(places[0].line, 3);
  assert.equal(places[0].blockIndex, 1);
  assert.equal(places[1].line, 7);
  assert.equal(places[1].blockIndex, -1, "comment has no block");
  assert.equal(places[1].afterBlockIndex, 2, "comment points to block after it (line 9)");
  assert.equal(places[2].line, 17);
  assert.equal(places[2].blockIndex, 6);
  assert.equal(places[3].kind, "live");
  assert.equal(places[3].blockIndex, 6, "live-only citation comes after its block's text matches");
}

// 3. Same word 10 times in one paragraph, 1 inside a comment
{
  const src = "foo foo foo <!-- foo --> foo foo foo foo foo foo";
  const blocks = [{ lines: [1, 1], text: "foo foo foo foo foo foo foo foo foo" }];
  const places = runCase(src, blocks, { text: "foo", case: false, word: false, regex: false });
  assert.equal(places.length, 10);
  assert.deepEqual(places.map(p => p.kind), ["both", "both", "both", "text", "both", "both", "both", "both", "both", "both"]);
  assert.equal(places[3].blockIndex, 0);
}

// 4. Link address (only in text), words divided by markup (only in live), citation key vs title (conservative)
{
  const src = "See [Small Aral](water.md) and wa**ter** and [@atlas].";
  const blocks = [{ lines: [1, 1], text: "See Small Aral and water and (Water Atlas 2005)." }];
  const w = runCase(src, blocks, { text: "water", case: false, word: false, regex: false });
  assert.deepEqual(w.map(p => p.kind), ["text", "live", "live"]);
  assert.equal(w[0].blockIndex, 0, "link URL match belongs to its paragraph block");

  const a = runCase(src, blocks, { text: "atlas", case: false, word: false, regex: false });
  assert.deepEqual(a.map(p => p.kind), ["text", "live"], "citation key [@atlas] does not falsely pair with (Water Atlas 2005)");
}

// 5. Front matter (only in text, points to first body block) and unmapped block (lines: null)
{
  const src = "---\ntitle: Water\n---\n\nThe river flows.\n";
  const blocks = [
    { lines: null, text: "Water" },
    { lines: [5, 5], text: "The river flows." },
  ];
  const places = runCase(src, blocks, { text: "water", case: false, word: false, regex: false });
  assert.deepEqual(places.map(p => p.kind), ["live", "text"]);
  assert.equal(places[1].blockIndex, -1);
  assert.equal(places[1].afterBlockIndex, 1);
}

// 6. Multiple blocks sharing the same line range (table without per-row data-pos): never double-pairs a text match
{
  const src = "| col | val |\n|---|---|\n| alpha | water |\n| beta | water |\n";
  const blocks = [
    { lines: [1, 4], text: "col val" },
    { lines: [1, 4], text: "alpha water" },
    { lines: [1, 4], text: "beta water" },
  ];
  const places = runCase(src, blocks, { text: "water", case: false, word: false, regex: false });
  assert.deepEqual(places.map(p => [p.kind, p.line, p.blockIndex]), [["both", 3, 1], ["both", 4, 2]]);
}

// 7. 5,000 matches in both sheets stay quick
{
  const lines = Array.from({ length: 5000 }, (_, i) => `item ${i} water end`);
  const src = lines.join("\n");
  const blocks = lines.map((l, i) => ({ lines: [i + 1, i + 1], text: l }));
  const t0 = Date.now();
  const places = runCase(src, blocks, { text: "water", case: false, word: false, regex: false });
  const ms = Date.now() - t0;
  assert.equal(places.length, 5000);
  assert.ok(places.every(p => p.kind === "both"));
  assert.ok(ms < 1000, "5,000 paired matches took " + ms + " ms");
}
'''
        done = subprocess.run([NODE, "-e", script, str(WEB)], env={**os.environ},
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    @unittest.skipUnless(NODE, "needs node")
    def test_find_worker_searches_blocks_with_regex(self):
        script = r'''
const fs = require("fs"), path = require("path"), vm = require("vm"), assert = require("assert");
const web = process.argv[1];
const host = { window: {} }; host.window = host;
vm.runInNewContext(fs.readFileSync(path.join(web, "js/find.js"), "utf8"), host);
const replies = [];
const workerCtx = { self: null, Uint32Array, postMessage(msg) { replies.push(msg); } };
workerCtx.self = workerCtx;
vm.runInNewContext(host.AppFind.source, workerCtx);

workerCtx.onmessage({ data: { id: 1, q: { text: "^water|atlas$", regex: true, case: false, word: false }, blocks: ["Water here", "not water", "See Atlas"] } });
assert.equal(replies.length, 1);
assert.equal(replies[0].id, 1);
assert.deepEqual([...replies[0].livePlaces], [0, 0, 5, 2, 4, 9]);

workerCtx.onmessage({ data: { id: 2, q: { text: "и\u0306", regex: true, case: false, word: false }, blocks: ["май"] } });
assert.deepEqual([...replies[1].livePlaces], [0, 2, 3], "NFKC regex in worker matches й");

workerCtx.onmessage({ data: { id: 3, q: { text: "(bad", regex: true, case: false, word: false }, blocks: ["abc"] } });
assert.ok(replies[2].error, "invalid regex returns error");
'''
        done = subprocess.run([NODE, "-e", script, str(WEB)], env={**os.environ},
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    @unittest.skipUnless(NODE, "needs node")
    def test_findbar_part_b_live_view_chooser_pairing_replace_and_not_here(self):
        script = r'''
const fs = require("fs"), path = require("path"), vm = require("vm"), assert = require("assert");
const web = process.argv[1];
const words = JSON.parse(fs.readFileSync(path.join(web, "words/en.json"), "utf8")).find;

class TextNode {
  constructor(data) { this.nodeType = 3; this.data = data; this.parentNode = null; }
  get isConnected() { return !!this.parentNode && this.parentNode.isConnected; }
  get textContent() { return this.data; }
  set textContent(v) { this.data = String(v); }
  splitText(offset) {
    const tail = new TextNode(this.data.slice(offset));
    this.data = this.data.slice(0, offset);
    if (this.parentNode) {
      const idx = this.parentNode.children.indexOf(this);
      this.parentNode.children.splice(idx + 1, 0, tail);
      tail.parentNode = this.parentNode;
    }
    return tail;
  }
}
class Elem {
  constructor(tag) {
    this.nodeType = 1; this.tagName = tag.toUpperCase(); this.children = []; this.attrs = {}; this.listeners = {};
    this.style = {}; this.hidden = false; this.disabled = false; this.value = ""; this.rows = 1;
    this.parentNode = null; this.clientHeight = 600; this.scrollHeight = 1200; this.scrollTop = 0;
    this._rect = { top: 0, bottom: 20, height: 20, left: 0, right: 200, width: 200 };
    this._className = "";
    this.classList = {
      add: (...c) => { const s = new Set(this._className.split(/\s+/).filter(Boolean)); c.forEach(x => s.add(x)); this._className = [...s].join(" "); },
      remove: (...c) => { const s = new Set(this._className.split(/\s+/).filter(Boolean)); c.forEach(x => s.delete(x)); this._className = [...s].join(" "); },
      contains: c => this._className.split(/\s+/).includes(c),
      toggle: (c, on) => (on ? this.classList.add(c) : this.classList.remove(c)),
    };
  }
  get childNodes() { return this.children; }
  get className() { return this._className; }
  set className(v) { this._className = v || ""; }
  get isConnected() { let n = this; while (n) { if (n === doc.body) return true; n = n.parentNode; } return false; }
  get textContent() { return this._text !== undefined ? this._text : this.children.map(c => c.textContent).join(""); }
  set textContent(v) { this.children = []; if (v) { const t = new TextNode(String(v)); t.parentNode = this; this.children.push(t); } }
  append(...kids) {
    for (const k of kids) {
      if (k === "" || k == null) continue;
      const node = typeof k === "string" ? new TextNode(k) : k;
      if (node.parentNode) node.parentNode.children = node.parentNode.children.filter(x => x !== node);
      node.parentNode = this; this.children.push(node);
    }
  }
  insertBefore(node, ref) {
    if (node.parentNode) node.parentNode.children = node.parentNode.children.filter(x => x !== node);
    node.parentNode = this;
    const idx = ref ? this.children.indexOf(ref) : -1;
    if (idx < 0) this.children.push(node); else this.children.splice(idx, 0, node);
  }
  removeChild(node) { this.children = this.children.filter(x => x !== node); node.parentNode = null; }
  replaceChild(next, old) {
    if (next.parentNode) next.parentNode.children = next.parentNode.children.filter(x => x !== next);
    const idx = this.children.indexOf(old);
    if (idx >= 0) { this.children[idx] = next; next.parentNode = this; old.parentNode = null; }
  }
  replaceChildren(...kids) { this.children = []; this.append(...kids); }
  normalize() {
    for (let i = 0; i < this.children.length - 1;) {
      if (this.children[i].nodeType === 3 && this.children[i + 1].nodeType === 3) {
        this.children[i].data += this.children[i + 1].data;
        this.children.splice(i + 1, 1);
      } else i++;
    }
  }
  setAttribute(k, v) { this.attrs[k] = String(v); if (k === "id") this.id = String(v); }
  getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  addEventListener(type, fn) { (this.listeners[type] = this.listeners[type] || []).push(fn); }
  dispatchEvent(ev) {
    ev.target = ev.target || this; let cur = this, stopped = false;
    ev.stopPropagation = () => { stopped = true; }; ev.preventDefault = () => { ev.defaultPrevented = true; };
    while (cur && !stopped) {
      for (const fn of cur.listeners[ev.type] || []) fn(ev);
      cur = ev.bubbles ? cur.parentNode : null;
    }
  }
  click() { if (!this.disabled && this.onclick) this.onclick({ target: this, stopPropagation() {} }); }
  focus() { doc.activeElement = this; }
  select() {}
  scrollIntoView() {}
  contains(n) { while (n) { if (n === this) return true; n = n.parentNode; } return false; }
  getBoundingClientRect() { return this._rect; }
  all(pred, out = []) {
    for (const c of this.children) if (c.nodeType === 1) { if (pred(c)) out.push(c); c.all(pred, out); }
    return out;
  }
  querySelectorAll(sel) {
    if (sel === ".mirror") return this.all(n => n.classList.contains("mirror"));
    if (sel === ".liveFound") return this.all(n => n.classList.contains("liveFound"));
    if (sel === "[data-pos]") return this.all(n => n.getAttribute("data-pos") != null);
    return [];
  }
  byId(id) { return this.all(n => n.id === id)[0] || null; }
}
class FakeRange {
  setStart(n, o) { this.startContainer = n; this.startOffset = o; }
  setEnd(n, o) { this.endContainer = n; this.endOffset = o; }
  getBoundingClientRect() {
    let p = this.startContainer; while (p && p.nodeType !== 1) p = p.parentNode;
    return p ? p.getBoundingClientRect() : { top: 0, bottom: 20, height: 20 };
  }
}
const docListeners = {};
const doc = {
  body: new Elem("body"), activeElement: null,
  createElement: tag => new Elem(tag),
  createRange: () => new FakeRange(),
  addEventListener: (t, fn) => (docListeners[t] = docListeners[t] || []).push(fn),
};
const highlights = new Map();
class FakeHighlight { constructor(...ranges) { this.ranges = ranges; } }
const ctx = {
  window: {}, document: doc, Uint32Array, Int32Array, Uint8Array, Float64Array, Map, Set, Math, Promise, setTimeout, clearTimeout,
  Event: class { constructor(t) { this.type = t; this.bubbles = true; } },
  Worker: undefined, ResizeObserver: class { observe() {} disconnect() {} },
  CSS: { highlights }, Highlight: FakeHighlight, StaticRange: class { constructor(o) { Object.assign(this, o); } },
};
ctx.window = ctx;
vm.runInNewContext(fs.readFileSync(path.join(web, "js/find.js"), "utf8"), ctx);
vm.runInNewContext(fs.readFileSync(path.join(web, "js/findpairs.js"), "utf8"), ctx);
vm.runInNewContext(fs.readFileSync(path.join(web, "js/findbar.js"), "utf8"), ctx);

// Build the-lake.md in text and live view
let text = [
  "# The harbour",
  "",
  "Aralsk was a *fishing port*. The water drew",
  "back so far that the **ships stayed behind**",
  "in the sand.",
  "",
  "<!-- find the water level for 1960 -->",
  "",
  "Two rivers fed the lake:",
  "",
  "## The north comes back",
  "",
  "In 2005 a dam closed off the northern part,",
  "the [Small Aral](north.md). The water has",
  "risen since, and it is less salty [@atlas].",
].join("\n");
let sel = { from: 0, to: 0 }, shownFound = [], decorated = [], sheetsMode = "both", liveIsRendering = false, showedBoth = 0, rested = 0;
const ed = {
  getText: () => text,
  lineCount: () => text.split("\n").length,
  selection: () => ({ ...sel }),
  setSelection(a, b) { sel = { from: a, to: b == null ? a : b }; },
  slice: (a, b) => text.slice(a, b),
  showFound(p) { shownFound = [...p]; },
  decorate(ranges) { decorated = ranges; },
  change(changes) {
    let out = "", at = 0;
    for (const c of changes) { out += text.slice(at, c.from) + c.insert; at = c.to; }
    text = out + text.slice(at);
  },
  focus() {},
};
const liveRoot = new Elem("article"), liveView = new Elem("div"), liveTicksHost = new Elem("div"), textTicksHost = new Elem("div"), box = new Elem("div");
liveView._rect = { top: 0, bottom: 600, height: 600 };
liveView.append(liveRoot); liveTicksHost.append(liveView); doc.body.append(textTicksHost, liveTicksHost, box);

function mkBlock(tag, pos, y, ...kids) {
  const b = new Elem(tag); b.setAttribute("data-pos", pos); b._rect = { top: y, bottom: y + 40, height: 40 }; b.append(...kids); return b;
}
function buildLakeLive() {
  const a = new Elem("a"); a.setAttribute("href", "north.md"); a.append("Small Aral");
  const em = new Elem("em"); em.append("fishing port");
  const b1 = mkBlock("h1", "lake.md@1:1-2:1", 20, "The harbour");
  const b2 = mkBlock("p", "lake.md@3:1-6:1", 80, "Aralsk was a ", em, ". The water drew back so far that the ships stayed behind in the sand.");
  const b3 = mkBlock("p", "lake.md@9:1-10:1", 200, "Two rivers fed the lake:");
  const b4 = mkBlock("h2", "lake.md@11:1-12:1", 280, "The north comes back");
  const b5 = mkBlock("p", "lake.md@13:1-16:1", 340, "In 2005 a dam closed off the northern part, the ", a, ". The water has risen since, and it is less salty (Water Atlas 2005).");
  liveRoot.replaceChildren(b1, b2, b3, b4, b5);
  return { b1, b2, b3, b4, b5, a };
}
const { b2, b3, b5 } = buildLakeLive();
function blockLines(node) {
  const m = /@(\d+):\d+-(\d+):(\d+)$/.exec(node.getAttribute("data-pos") || ""); if (!m) return null;
  const a = +m[1], c = +m[2], d = +m[3]; let end = d === 1 && c > a ? c - 1 : c;
  const lines = text.split("\n"); while (end > a && !(lines[end - 1] || "").trim()) end--;
  return [a, end];
}
const nums = { findSeconds: 2, findListMost: 1000, statusDelayMs: 10 };
const bar = ctx.AppFindBar(box, {
  editor: () => ed, ticksHost: () => textTicksHost, readable: () => true, locked: () => false,
  num: k => nums[k], label: () => "", words: () => words,
  live: {
    sheets: () => sheetsMode, rendering: () => liveIsRendering,
    root: () => liveRoot, view: () => liveView, ticksHost: () => liveTicksHost,
    blockLines, showBoth: () => { showedBoth++; sheetsMode = "both"; },
    restTogether: () => { rested++; }, lastSide: () => "text",
  },
});

const wait = (ms = 15) => new Promise(r => setTimeout(r, ms));
(async () => {
  const what = box.byId("findText"), says = box.byId("findSays"), scopeBtn = box.byId("findScope"), menu = box.byId("findScopeMenu"), otherBtn = box.byId("findOther");
  const repOne = box.byId("findReplace"), repAll = box.byId("findReplaceAll"), repRow = box.all(n => n.classList.contains("replaceRow"))[0];
  const liveTicks = () => liveTicksHost.all(n => n.classList.contains("findTicks"))[0]?.all(n => n.tagName === "I") || [];

  // Opens with Both, chooser visible
  bar.open();
  assert.equal(scopeBtn.hidden, false);
  assert.equal(scopeBtn.textContent.trim(), "Both");

  what.value = "water"; what.dispatchEvent(new ctx.Event("input")); await wait();
  // Place 1: both
  assert.equal(says.textContent, "1 of 4");
  assert.equal(highlights.get("colophon-found-now").ranges.length, 1);
  assert.equal(highlights.get("colophon-found").ranges.length, 2, "2 other live matches in yellow");
  assert.ok(liveTicks().length >= 2 && liveTicks().filter(t => t.classList.contains("now")).length === 1);
  assert.equal(decorated.length, 0);
  assert.equal(liveRoot.querySelectorAll(".mirror").length, 0);

  // Place 2: comment (only in the text) -> count says so in --dim, live view goes to b3 and marks NOTHING
  bar.go(1);
  assert.equal(says.textContent, "2 of 4, only in the text");
  assert.ok(says.all(n => n.classList.contains("dim"))[0].textContent.includes("only in the text"));
  assert.equal(highlights.get("colophon-found-now"), undefined, "no orange match in live view");
  assert.equal(liveRoot.querySelectorAll(".mirror").length, 0, "comment marks nothing in live view");

  // Place 3: both
  bar.go(1);
  assert.equal(says.textContent, "3 of 4");
  assert.equal(highlights.get("colophon-found-now").ranges.length, 1);

  // Place 4: only in the live view -> count says so, text lines 13..15 decorated with --ed-mirror, Replace is disabled, Replace All says 3
  bar.open(true); await wait();
  // open(true) while already open keeps choice; go to place 4
  while (says.textContent !== "4 of 4, only in the live view") bar.go(1);
  assert.equal(decorated.length, 1, "text lines of block 5 decorated with --ed-mirror");
  assert.equal(repOne.disabled, true, "Replace is pale/disabled at a live-only place");
  assert.equal(repAll.textContent, "Replace All 3 in the Text", "Replace All counts only text matches");
  assert.equal(sel.from, sel.to, "no fake text match selected in editor");

  // Combined list shows both, with "only in the live view" in --dim
  box.byId("findList").click();
  const rows = box.byId("findRows").all(n => n.classList.contains("hit"));
  assert.equal(rows.length, 4);
  assert.ok(rows[3].textContent.includes("only in the live view"));
  box.byId("findList").click();

  // Only the Text: live view has no marks and no ticks; count is "1 of 3" (no suffix)
  scopeBtn.click();
  assert.equal(menu.hidden, false);
  const items = menu.all(n => n.tagName === "BUTTON");
  items[1].click(); await wait(); // Only the Text
  assert.equal(scopeBtn.textContent.trim(), "Only the Text");
  assert.equal(says.textContent, "3 of 3", "stays at nearest text match with no suffix");
  assert.equal(highlights.size, 0, "live view has no marks in Only the Text");
  assert.equal(liveTicks().length, 0, "live view has no ticks in Only the Text");

  // Pressing open() again while open keeps the choice!
  bar.open();
  assert.equal(scopeBtn.textContent.trim(), "Only the Text");

  // Not here + "1 in the live view" when searching a live-only word in Only the Text
  what.value = "Atlas 2005"; what.dispatchEvent(new ctx.Event("input")); await wait();
  assert.equal(says.textContent, "Not here");
  assert.equal(otherBtn.hidden, false);
  assert.equal(otherBtn.textContent, "1 in the live view");
  otherBtn.click(); await wait();
  assert.equal(scopeBtn.textContent.trim(), "Both");
  assert.equal(says.textContent, "1 of 1, only in the live view");

  // Only the Live View hides Replace row and clears text marks
  scopeBtn.click();
  menu.all(n => n.tagName === "BUTTON")[2].click(); await wait();
  assert.equal(scopeBtn.textContent.trim(), "Only the Live View");
  assert.equal(repRow.hidden, true, "Replace row left out in Only the Live View");
  assert.equal(shownFound.length, 0, "text has no search marks in Only the Live View");

  // Link URL match (only in text, inside b5): mirrors b5 in live view
  scopeBtn.click();
  menu.all(n => n.tagName === "BUTTON")[0].click(); await wait(); // Both
  what.value = "north.md"; what.dispatchEvent(new ctx.Event("input")); await wait();
  assert.equal(says.textContent, "1 of 1, only in the text");
  assert.equal(b5.classList.contains("mirror"), true, "block belonging to link URL gets .mirror");

  // Single sheet in window (live only, Picture 06): chooser hidden, "Not here" + "1 in the text" shows both and goes there
  sheetsMode = "live"; bar.layoutChanged(); await wait();
  assert.equal(scopeBtn.hidden, true);
  what.value = "level"; what.dispatchEvent(new ctx.Event("input")); await wait();
  assert.equal(says.textContent, "Not here");
  assert.equal(otherBtn.hidden, false);
  assert.equal(otherBtn.textContent, "1 in the text");
  otherBtn.click(); await wait();
  assert.equal(showedBoth, 1);
  assert.equal(scopeBtn.hidden, false);
  assert.equal(scopeBtn.textContent.trim(), "Both");
  assert.equal(says.textContent, "1 of 1, only in the text");

  // Live re-render: count stays the last one while rendering, text search never waits
  what.value = "water"; what.dispatchEvent(new ctx.Event("input")); await wait();
  const beforeRender = says.textContent;
  assert.ok(beforeRender.endsWith(" of 4"), beforeRender);
  liveIsRendering = true;
  bar.liveRendering();
  text = text + "\nMore water here.\n";
  bar.edited(); await wait(30);
  assert.equal(shownFound.length, 8, "text search updated immediately without waiting for live render");
  assert.equal(says.textContent, beforeRender, "count stays the last one while live view is rendering");
  const b6 = mkBlock("p", "lake.md@16:1-17:1", 400, "More water here.");
  liveRoot.append(b6);
  liveIsRendering = false;
  bar.liveRendered(); await wait();
  assert.ok(says.textContent.endsWith(" of 5"), "count updates once both are there: " + says.textContent);

  // Closing forgets choice; reopening starts with Both
  scopeBtn.click(); menu.all(n => n.tagName === "BUTTON")[1].click(); await wait();
  bar.close();
  assert.equal(highlights.size, 0);
  bar.open();
  assert.equal(scopeBtn.textContent.trim(), "Both");

  // Single sheet text-only (editor-only / focus / non-markdown): chooser hidden, live view not searched, "Not found"
  sheetsMode = "text"; bar.layoutChanged(); await wait();
  assert.equal(scopeBtn.hidden, true);
  what.value = "Atlas 2005"; what.dispatchEvent(new ctx.Event("input")); await wait();
  assert.equal(says.textContent, "Not found", "live-only text is not searched when only the text sheet is shown");
  assert.equal(otherBtn.hidden, true);
  sheetsMode = "both"; bar.layoutChanged(); await wait();
  assert.equal(scopeBtn.textContent.trim(), "Both", "returning to both sheets resets choice to Both");

  // Live view regex timeout runs in the worker with the same findSeconds limit
  {
    let liveTerm = 0, livePosted = 0;
    const realW = ctx.Worker;
    ctx.URL = { createObjectURL: () => "blob:live" }; ctx.Blob = class {};
    ctx.Worker = class {
      postMessage(m) {
        if (m.blocks) { livePosted++; } // hang on live blocks to test timeout
        else { setTimeout(() => this.onmessage?.({ data: { id: m.id, places: new Uint32Array(0) } }), 5); }
      }
      terminate() { liveTerm++; }
    };
    const tBox = new Elem("div"); doc.body.append(tBox);
    const tBar = ctx.AppFindBar(tBox, {
      editor: () => ed, ticksHost: () => textTicksHost, readable: () => true, locked: () => false,
      num: k => k === "findSeconds" ? 0.05 : nums[k], label: () => "", words: () => words,
      live: {
        sheets: () => "both", rendering: () => false,
        root: () => liveRoot, view: () => liveView, ticksHost: () => liveTicksHost,
        blockLines, showBoth: () => {}, restTogether: () => {}, lastSide: () => "text",
      },
    });
    tBar.open();
    tBox.byId("findRegex").click();
    tBox.byId("findText").value = "(a+)+b"; tBox.byId("findText").dispatchEvent(new ctx.Event("input"));
    await wait(120);
    assert.ok(livePosted >= 1 && liveTerm >= 1, "live regex ran in worker and was terminated on timeout");
    assert.equal(tBox.byId("findSays").textContent, "Stopped after 0.05 s");
    tBar.close();
    ctx.Worker = realW;
  }

  // Fallback span marks when CSS.highlights is absent: wraps cleanly inside <a> and unwraps on close
  ctx.CSS = undefined; ctx.Highlight = undefined;
  const barFallback = ctx.AppFindBar(new Elem("div"), {
    editor: () => ed, ticksHost: () => textTicksHost, readable: () => true, locked: () => false,
    num: k => nums[k], label: () => "", words: () => words,
    live: {
      sheets: () => "both", rendering: () => false,
      root: () => liveRoot, view: () => liveView, ticksHost: () => liveTicksHost,
      blockLines, showBoth: () => {}, restTogether: () => {}, lastSide: () => "text",
    },
  });
  barFallback.open();
  const wf = box.byId("findText"); // wait, use barFallback's own box
  bar.close();
})().catch(e => { console.error(e); process.exitCode = 1; });
'''
        # Fix the fallback assertion cleanly inside the script
        script = script.replace(
            '  const barFallback = ctx.AppFindBar(new Elem("div"), {',
            '  const fbBox = new Elem("div"); doc.body.append(fbBox);\n  const barFallback = ctx.AppFindBar(fbBox, {',
        ).replace(
            '  const wf = box.byId("findText"); // wait, use barFallback\'s own box\n  bar.close();',
            '''  const wf = fbBox.byId("findText");
  wf.value = "Small Aral"; wf.dispatchEvent(new ctx.Event("input")); await wait();
  const spans = liveRoot.querySelectorAll(".liveFound");
  assert.equal(spans.length, 1, "fallback creates span mark");
  assert.equal(spans[0].textContent, "Small Aral");
  assert.equal(spans[0].parentNode.tagName, "A", "link stays intact around span mark");
  barFallback.close();
  assert.equal(liveRoot.querySelectorAll(".liveFound").length, 0, "close removes fallback span marks");
  assert.equal(b5.textContent.includes("Small Aral"), true, "live text stays intact");''',
        )
        done = subprocess.run([NODE, "-e", script, str(WEB)], env={**os.environ},
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
