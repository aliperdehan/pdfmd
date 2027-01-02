"""An opened `.mdz` on Colophon's page (`gui/web/js/mdz.js`), executed under node without a browser. The server's half is tests/test_serve_mdz.py."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "gui" / "web"
NODE = shutil.which("node")

# `state(...)` is what GET /api/mdz gives; `m` the part of the page that is tested, with an api that answers from `state` and notes what it was sent.
START = r'''
const refusal = (status, code, message, more = {}) => Object.assign(new Error(message), {status, code, answer: {code, error: message, ...more}});
const state = more => ({file: "report.mdz", place: "~/Documents", protected: false, why: "", code: {state: "none", files: []}, changed: "", outside: false, gone: false, recovered: false, links: [], ...more});
const FILES = [{kind: "auto-run", path: "latexmkrc", preview: "system('x');"}, {kind: "lua", path: "report.lua", preview: "-- code"}];
let there, sent = [], toasts = [], answers = [], asked = [], drawn = 0, allowed = [], textsSaved = true;
const api = {
  mdz: async () => ({...there}),
  allowMdz: async what => { sent.push(["PUT", what]); if (what.editing) there.protected = false; if (what.code) there.code = {...there.code, state: what.code}; return {...there}; },
  saveMdz: async links => { sent.push(["POST", links]); there.changed = ""; return {...there, saved: there.file, conflict: null}; },
  closeMdz: async discard => { sent.push(["DELETE", discard]); return {closed: true}; },
};
const make = more => { there = state(more); return window.AppMdz.start({state: {...there}, api, toast: t => toasts.push(t), draw: () => { drawn++; }, allowed: what => allowed.push(what), saveTexts: async () => textsSaved,
  files: list => list.map(f => f.path).join(", "), ask: async (title, text, buttons) => { asked.push([title, text, buttons]); return answers.shift() || ""; }}); };
const press = async (m, label) => { const b = m.bar().buttons.find(b => b[0] === label); assert.ok(b, label + " is not in " + JSON.stringify(m.bar())); await b[1](); };
const run = f => f().catch(e => {console.error(e); process.exitCode = 1;});
'''


@unittest.skipUnless(NODE, "needs node")
class OpenedArchive(unittest.TestCase):
    def run_js(self, script: str) -> None:
        harness = (ROOT / "tests" / "web_app_harness.js").read_text(encoding="utf-8")
        done = subprocess.run([NODE, "-e", harness + "\n" + START + script, str(WEB)], env={**os.environ, "PLATFORM": "Win32"},
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_a_protected_archive_says_why_and_offers_editing(self):
        self.run_js(r'''run(async () => {
  let m = make({protected: true, why: "not-saved-here", code: {state: "held", files: FILES}});
  assert.equal(m.readOnly(), true); assert.match(m.bar().says, /report\.mdz/); assert.match(m.bar().says, /not saved .*on this computer/); assert.equal(m.bar().kind, "protected");
  assert.equal(m.refuse(), true); assert.match(toasts.pop(), /Enable Editing/);
  there.changed = "text"; await m.refresh(); assert.equal(m.dirty(), true, "another program wrote into its folder"); there.changed = ""; await m.refresh(); assert.equal(m.dirty(), false);
  there.gone = true; await m.refresh(); assert.equal(m.dirty(), false); there.gone = false; await m.refresh();
  assert.equal(await m.save(), false); assert.equal(await m.mayBuild(), false); assert.deepEqual(sent, [], "neither saved nor asked about its code");
  await press(m, "Enable Editing");
  assert.deepEqual(sent, [["PUT", {editing: true}]]); assert.deepEqual(allowed, ["editing"]); assert.equal(m.readOnly(), false); assert.equal(m.refuse(), false);
  assert.match(make({protected: true, why: "quarantine"}).bar().says, /came from the internet/);
  assert.equal(make({}).bar(), null, "an own archive has no line");
});''')

    def test_the_code_is_asked_about_when_a_build_needs_it(self):
        self.run_js(r'''run(async () => {
  let m = make({code: {state: "held", files: FILES, shown: "d1"}});
  assert.match(m.bar().says, /latexmkrc, report\.lua/); assert.equal(asked.length, 0, "not at once");
  assert.equal(await m.mayBuild(), false, "closed without an answer"); assert.equal(asked[0][2][0][0], "without", "the usual answer runs nothing"); assert.match(asked[0][1], /latexmkrc/);
  answers = ["without"]; assert.equal(await m.mayBuild(), true); assert.equal(await m.mayBuild(), true); assert.equal(asked.length, 2, "asked once"); assert.deepEqual(sent, []);
  answers = ["always"]; await press(m, "Decide…"); assert.deepEqual(sent, [["PUT", {code: "always", shown: "d1"}]]); assert.deepEqual(allowed, ["code"]); assert.equal(m.bar(), null);
  for (const s of ["none", "own", "once", "always"]) { asked = []; m = make({code: {state: s, files: []}}); assert.equal(await m.mayBuild(), true); assert.equal(asked.length, 0); }
});''')

    def test_code_that_changed_while_the_question_stood_is_asked_about_again(self):
        self.run_js(r'''run(async () => {
  const m = make({code: {state: "held", files: FILES, shown: "d1"}}), real = api.allowMdz;
  api.allowMdz = async what => { if (what.shown !== there.code.shown) { sent.push(what.shown); throw refusal(409, "code_changed", "the code changed"); } return real(what); };
  there.code = {state: "held", files: [FILES[0], {kind: "lua", path: "new.txt", preview: "x"}], shown: "d2"};
  answers = ["once", "without"]; assert.equal(await m.mayBuild(), true);
  assert.equal(asked.length, 2); assert.match(asked[1][1], /new\.txt/, "the second question names what is there now"); assert.deepEqual(sent, ["d1"], "the first answer allowed nothing");
});''')

    def test_a_save_writes_the_archive_after_the_texts(self):
        self.run_js(r'''run(async () => {
  const m = make({changed: "text"}); assert.equal(m.dirty(), true);
  textsSaved = false; assert.equal(await m.save(), false); assert.deepEqual(sent, [], "a text that could not be written holds the archive back");
  textsSaved = true; const both = await Promise.all([m.save(), m.save()]); assert.deepEqual(both, [true, true]); assert.equal(sent.length, 1, "one save for two presses");
  assert.equal(m.dirty(), false); assert.match(toasts.pop(), /Saved report\.mdz/);
  await m.save(); assert.equal(sent.length, 1, "nothing new, nothing written"); assert.match(toasts.pop(), /Saved report\.mdz/);
  there.changed = "results"; await m.save(); assert.equal(sent.length, 2, "a new PDF goes in too"); assert.doesNotMatch(toasts.pop(), /packed/);
  there.changed = "text"; api.saveMdz = async () => { there.changed = ""; return {...there, saved: there.file, conflict: null, repacked: ["a.md", "b.md", "c.md", "d.md"]}; };
  await m.save(); assert.match(toasts.pop(), /Saved report\.mdz, and repaired how it packed a\.md, b\.md, c\.md and 1 more/);
});''')

    def test_what_was_typed_is_known_before_the_server_is_asked(self):
        self.run_js(r'''run(async () => {
  const m = make({}); let go; const look = api.mdz; api.mdz = () => new Promise(r => { const was = {...there}; go = () => r(was); });
  const looking = m.refresh(); m.touched(); assert.equal(m.dirty(), true); go(); await looking; assert.equal(m.dirty(), true, "an answer from before the write says nothing about it");
  api.mdz = look; await m.refresh(); assert.equal(m.dirty(), false, "the text is as it was again");
  api.mdz = async () => { throw new Error("no answer"); }; await m.refresh(); assert.equal(m.dirty(), false);
});''')

    def test_an_old_answer_that_comes_late_does_not_undo_a_save_or_a_permission(self):
        self.run_js(r'''run(async () => {
  const held = [], look = api.mdz, late = () => { api.mdz = () => new Promise(r => { const was = {...there}; held.push(() => r(was)); }); }, now = () => { api.mdz = look; };
  const come = async asking => { held.splice(0).forEach(go => go()); await asking; };
  let m = make({changed: "text"}); late(); let asking = m.refresh(); now();
  assert.equal(await m.save(), true); await come(asking); assert.equal(m.dirty(), false, "asked before the save, answered after it");
  m = make({changed: "text"}); const save = api.saveMdz; let written;
  api.saveMdz = links => new Promise(r => { written = async () => r(await save(links)); });
  const saving = m.save(); while (!written) await 0; late(); asking = m.refresh(); now();
  await written(); assert.equal(await saving, true); await come(asking); assert.equal(m.dirty(), false, "asked while it was written");
  api.saveMdz = save; there.changed = "text"; await m.refresh(); assert.equal(m.dirty(), true, "a later question counts again");
  m = make({protected: true, why: "quarantine"}); late(); asking = m.refresh(); now();
  await press(m, "Enable Editing"); await come(asking); assert.equal(m.readOnly(), false, "editing stays allowed");
});''')

    def test_a_copy_beside_a_changed_archive_is_told_until_it_is_read(self):
        self.run_js(r'''run(async () => {
  const m = make({changed: "text", outside: true}); assert.match(m.bar().says, /Another program changed report\.mdz/);
  api.saveMdz = async () => { there = state({file: "report (from this Mac, 15.42).mdz"}); return {...there, saved: there.file, conflict: "report.mdz"}; };
  assert.equal(await m.save(), true); assert.match(m.bar().says, /report\.mdz.*left alone/); assert.match(m.bar().says, /from this Mac, 15\.42/);
  await m.refresh(); assert.match(m.bar().says, /left alone/); await press(m, "Got It"); assert.equal(m.bar(), null);
});''')

    def test_an_unchanged_text_makes_no_copy(self):
        self.run_js(r'''run(async () => { const m = make({outside: true}); await m.save(); assert.deepEqual(sent, []); assert.match(toasts.pop(), /nothing to save/i); });''')

    def test_links_are_asked_about_and_the_answer_is_sent(self):
        self.run_js(r'''run(async () => {
  const m = make({changed: "text", links: ["short.md"]}), save = api.saveMdz;
  api.saveMdz = async links => { if (!links) throw refusal(409, "links", "holds links", {links: ["short.md"]}); return save(links); };
  assert.equal(await m.save(), false, "closed without an answer: nothing is saved"); assert.match(asked[0][1], /short\.md/); assert.equal(m.dirty(), true);
  answers = ["remove"]; assert.equal(await m.save(), true); assert.deepEqual(sent, [["POST", "remove"]]);
});''')

    def test_a_save_without_a_first_file_asks_which_one(self):
        self.run_js(r'''run(async () => {
  const m = make({changed: "text"}), save = api.saveMdz;
  api.saveMdz = async (links, main) => { if (!main) throw refusal(409, "first", "report.mdz does not say which of its files is the first", {candidates: ["a.md", "b/c.md"]}); sent.push(main); return save(links); };
  assert.equal(await m.save(), false, "closed without an answer: nothing is saved"); assert.match(asked[0][1][0], /does not say which/); assert.deepEqual(asked[0][1][1].children.map(c => c.value), ["a.md", "b/c.md"]);
  assert.equal(m.dirty(), true); assert.equal(m.bar(), null); assert.deepEqual(allowed, []);
  const create = document.createElement; document.createElement = tag => Object.assign(create(tag), tag === "select" ? {value: "b/c.md"} : {});
  answers = ["save"]; assert.equal(await m.save(), true); document.createElement = create; assert.equal(sent[0], "b/c.md"); assert.deepEqual(allowed, ["first"], "the window asks for the project again");
});''')

    def test_a_link_goes_where_the_server_says(self):
        self.run_js(r'''run(async () => {
  context.URL = URL; const opened = [], toast = document.querySelector("#toast"), click = href => followLink({target: {closest: () => ({getAttribute: () => href})}, button: 0, preventDefault() {}});
  S.cur = "chapters/one.md"; S.editor = {openFile: async p => { opened.push(p); }, setReadOnly() {}}; S.project = {tree: [{name: "notes.md"}, {name: "chapters/one.md"}]};
  context.api.linkMdz = async (from, to) => { sent.push([from, to]); return to === "../notes.md" ? {path: "notes.md", place: ""} : {path: null, why: "Not in report.mdz: " + to}; };
  there = state({}); openArchive({...there}); await click("../notes.md"); assert.deepEqual(opened, ["notes.md"]); await click("notes.md");
  assert.deepEqual(opened, ["notes.md"], "never a file of the same name elsewhere"); assert.equal(toast.textContent, "Not in report.mdz: notes.md"); assert.deepEqual(sent[1], ["chapters/one.md", "notes.md"]);
  openArchive(null); S.mdz = null; context.api.project = async () => S.project; await click("notes.md"); assert.deepEqual(opened, ["notes.md", "notes.md"], "a folder is as it was: its parts are read from the top"); assert.equal(sent.length, 2);
});''')

    def test_outside_link_asks_and_opens_read_only_tab(self):
        self.run_js(r'''run(async () => {
  const d = document.querySelector("#dialog"), toast = document.querySelector("#toast");
  let modalOpen = false, dialogs = [], nextChoice = "", locked = null, scrolled = 0, editorText = "# Hi", syntax = "";
  const collectText = node => typeof node === "string" ? node : (node.textContent || "") + (node.children || []).map(collectText).join(" ");
  const findButtons = node => {
    if (!node || typeof node === "string") return [];
    let out = node.onclick ? [node] : [];
    for (const c of node.children || []) out = out.concat(findButtons(c));
    return out;
  };
  Object.defineProperty(d, "open", {get: () => modalOpen});
  d.removeEventListener = () => {};
  d.querySelector = () => ({focus() {}});
  d.close = () => { modalOpen = false; d.children = []; d.on?.close?.(); };
  d.showModal = () => {
    modalOpen = true;
    const btns = findButtons(d);
    dialogs.push({text: collectText(d), buttons: btns.map(b => b.textContent)});
    const pick = btns.find(b => b.textContent === (nextChoice || "Cancel"));
    if (pick) pick.onclick(); else d.close();
  };
  let keptTabs = null, posted = [];
  Object.assign(context.api, api, {
    fileVersion: () => ({}),
    linkFileUrl: id => "/api/link?id=" + encodeURIComponent(id),
    keepTabs: async (open, front) => { keptTabs = {open, front}; },
    linkMdz: async (from, to) => {
      if (to === "../Notes.md#heading") return {path: null, why: to + " leads out of report.mdz, and is not followed", target: "/vault/Notes.md", allowed: posted.includes("/vault/Notes.md")};
      if (to === "../photo.png") return {path: null, why: to + " leads out of report.mdz, and is not followed", target: "/vault/photo.png", allowed: false};
      if (to === "../Missing.md") return {path: null, why: to + " leads out of report.mdz, and is not followed", target: "/vault/Missing.md", allowed: false};
      if (to === "../Swapped.md") return {path: null, why: to + " leads out of report.mdz, and is not followed", target: "/vault/Old.md", allowed: false};
      if (to === "../run.sh") return {path: null, why: "run.sh cannot be opened from outside report.mdz: only Markdown, plain text, pictures and PDFs are opened"};
      return {path: null, why: "Not in report.mdz: " + to};
    },
    openLinkMdz: async (from, to, target) => {
      posted.push(target);
      if (target === "/vault/Missing.md") throw refusal(404, "no_file", "Missing.md is not there");
      if (target === "/vault/Old.md") throw refusal(409, "target_changed", "../Swapped.md now points to another file: look at it again");
      if (target === "/vault/photo.png") return {kind: "image", name: "photo.png", target, place: "", id: "tok1", readOnly: true};
      return {kind: "markdown", name: "Notes.md", target, place: "heading", text: "# Top\n\n## Heading\n\nHi\n", readOnly: true};
    },
  });
  S.settings = {}; S.project = {name: "report", tree: [{name: "index.md", kind: "markdown"}], main: "index.md"};
  S.tabs = ["index.md"]; S.cur = "index.md"; S.files["index.md"] = {text: "# Hi", saved: "# Hi", original: "# Hi"};
  S.editor = {
    getText: () => editorText, size: () => editorText.length, lineCount: () => 4, selectedSize: () => 0,
    selection: () => ({from: 0, to: 0}), setText(t) { editorText = t; }, setReadOnly(on) { locked = on; },
    forgetDocument() {}, setSelection() {}, focus() {}, scrollTo(line) { scrolled = line; }, setSyntax(_t, s) { syntax = s; },
  };
  const click = href => followLink({target: {closest: () => ({getAttribute: () => href})}, button: 0, preventDefault() {}});

  there = state({protected: true, why: "not-saved-here"}); openArchive({...there});
  // Cancel opens nothing and never calls POST /api/link
  nextChoice = "Cancel"; await click("../Notes.md#heading");
  assert.equal(dialogs.length, 1); assert.deepEqual(dialogs[0].buttons, ["Cancel", "Open Anyway"]);
  assert.match(dialogs[0].text, /\/vault\/Notes\.md/); assert.deepEqual(posted, []); assert.equal(S.cur, "index.md");

  // Open Anyway opens the outside Markdown file read-only and jumps to #heading
  nextChoice = "Open Anyway"; await click("../Notes.md#heading");
  assert.deepEqual(posted, ["/vault/Notes.md"]);
  assert.equal(S.cur, "/outside:/vault/Notes.md"); assert.equal(S.files[S.cur].outside, true);
  assert.equal(locked, true); assert.equal(scrolled, 3); assert.equal(window.appDirty(), false);
  renderNotice(); assert.match(document.querySelector("#outsideNotice").children[0].textContent, /\/vault\/Notes\.md/);
  // Enabling editing on the .mdz keeps the outside tab read-only
  there.protected = false; openArchive({...there}); assert.equal(locked, true);
  // Links from inside an outside file are not followed
  await click("../other.md"); assert.match(toast.textContent, /outside the \.mdz/);
  // Disallowed file (.sh) refuses with a toast and asks no question
  await openFile("index.md"); assert.equal(locked, false, "editable archive tab is unlocked");
  const beforeDialogs = dialogs.length; await click("../run.sh");
  assert.equal(dialogs.length, beforeDialogs); assert.match(toast.textContent, /only Markdown, plain text, pictures and PDFs/);
  // Missing file shows the exact same question, and reports missing only after Open Anyway
  nextChoice = "Open Anyway"; await click("../Missing.md");
  assert.equal(dialogs.length, beforeDialogs + 1); assert.match(dialogs[dialogs.length - 1].text, /\/vault\/Missing\.md/);
  assert.match(toast.textContent, /not there/); assert.equal(S.cur, "index.md");
  // Target changed between question and yes: refused with toast, nothing opened
  nextChoice = "Open Anyway"; await click("../Swapped.md");
  assert.match(toast.textContent, /another file/); assert.equal(S.cur, "index.md");
  // Picture opens in read-only viewer tab with /api/link?id=TOKEN
  nextChoice = "Open Anyway"; await click("../photo.png");
  assert.equal(S.cur, "/outside:/vault/photo.png"); assert.equal(S.files[S.cur].view, "image");
  assert.equal(S.files[S.cur].outsideUrl, "/api/link?id=tok1");
  // Second click on already-allowed target skips the dialog
  await openFile("index.md"); const beforeSecond = dialogs.length; await click("../Notes.md#heading");
  assert.equal(dialogs.length, beforeSecond, "already allowed during this opening");
  assert.equal(S.cur, "/outside:/vault/Notes.md"); assert.equal(locked, true, "outside tab stays read-only");
  // Outside tabs are excluded from appCheckpoint and never dirty
  const cp = window.appCheckpoint(); assert.deepEqual(cp.tabs.map(t => t[0]), ["index.md"]);
  assert.equal(window.appDirty(), false);
});''')

    def test_the_window_says_why_no_file_is_open_and_offers_the_texts(self):
        self.run_js(r'''run(async () => {
  const tree = [{name: "a.md", kind: "markdown"}, {name: "b.md", kind: "markdown"}], why = document.querySelector("#mainWhy"), box = document.querySelector("#projectTie");
  S.project = {name: "report", main: null, mainWhy: "report.mdz does not say which of its files is the first", mainCandidates: ["a.md", "b.md"], tree, mdz: state({})}; S.cur = null;
  showProjectStart(); assert.equal(box.hidden, false); assert.equal(why.hidden, false); assert.equal(why.textContent, "report.mdz does not say which of its files is the first.");
  S.cur = "b.md"; showProjectStart(); assert.equal(box.hidden, true, "a file that the person opened can be read");
  S.project = {...S.project, mdz: null}; S.cur = null; showProjectStart(); assert.equal(why.hidden, true, "a folder is as it was"); assert.equal(box.hidden, false);
});''')

    def test_a_save_that_failed_stays_on_the_line(self):
        self.run_js(r'''run(async () => {
  const m = make({changed: "text"}), save = api.saveMdz;
  api.saveMdz = async () => { throw refusal(500, "save", "report.mdz was not saved: No space left on device"); };
  assert.equal(await m.save(), false); assert.match(m.bar().says, /No space left/); assert.equal(m.dirty(), true);
  api.saveMdz = async () => { throw new TypeError("Failed to fetch"); }; await press(m, "Try Again"); assert.match(m.bar().says, /server does not answer/);
  api.saveMdz = save; await press(m, "Try Again"); assert.equal(m.bar(), null);
});''')

    def test_an_archive_that_is_gone_is_written_again(self):
        self.run_js(r'''run(async () => {
  const m = make({gone: true}); assert.match(m.bar().says, /moved, renamed or deleted/); assert.equal(m.dirty(), true, "its text may be nowhere else");
  api.saveMdz = async () => { sent.push("saved"); there.gone = false; return {...there, saved: "report.mdz", conflict: null}; };
  await press(m, "Write It Again"); assert.deepEqual(sent, ["saved"]); assert.equal(m.bar(), null);
});''')

    def test_text_from_before_a_crash_is_offered(self):
        self.run_js(r'''run(async () => {
  const m = make({recovered: true, changed: "text"}); assert.match(m.bar().says, /not in report\.mdz yet/); await press(m, "Save Now"); assert.equal(sent.length, 1);
  const again = make({recovered: true, changed: "text"}); await press(again, "Got It"); assert.equal(again.bar(), null); assert.equal(again.dirty(), true);
});''')

    def test_the_page_saves_builds_and_closes_through_it(self):
        self.run_js(r'''run(async () => {
  const disk = {"a.md": "a"}; let text = "a, mine", locked = null;
  Object.assign(context.api, api, {live: async () => true, project: async () => ({name: "report", tree: [{name: "a.md"}], mdz: {...there}}), fileVersion: () => ({}), restoreFileVersion() {}, writeFile: async (p, t) => { disk[p] = t; there.changed = "text"; }, renderLive: async () => "", stoppable: async () => true});
  S.settings = {autosaveDelayMs: "1000", renderMode: "manual"}; S.project = {name: "report", tree: [{name: "a.md"}], main: "a.md"}; S.tabs = ["a.md"]; S.cur = "a.md"; S.files["a.md"] = {text: "a", saved: "a", original: "a"};
  S.editor = {getText: () => text, size: () => text.length, lineCount: () => 1, selectedSize: () => 0, selection: () => ({from: 0, to: 0}), setText(t) { text = t; }, setReadOnly(on) { locked = on; }, forgetDocument() {}, setSelection() {}};
  there = state({}); openArchive({...there});
  assert.equal(locked, false); await save(); assert.equal(disk["a.md"], "a, mine"); assert.deepEqual(sent, [["POST", undefined]]); assert.equal(window.appDirty(), false);
  text = "a, again"; assert.equal(await window.appSettle(), true, "in the folder, not in the archive"); assert.equal(disk["a.md"], "a, again");
  assert.equal((await window.appSaveAll()).dirty, false); assert.equal(sent.length, 2); assert.deepEqual(JSON.parse(JSON.stringify(await window.appCloseArchive(true))), {closed: true});
  text = "typed after the last look"; sent = []; const late = JSON.parse(JSON.stringify(await window.appCloseArchive(false))); assert.equal(late.code, "changed"); assert.deepEqual(sent, []); assert.equal(document.body.inert, false);
  await save(); assert.equal((await window.appCloseArchive(false)).closed, true); assert.equal(document.body.inert, true, "nothing is typed into a closed one"); document.body.inert = false; sent = [1, 2, 3];
  // protected: no command that changes something does anything
  there = state({protected: true, why: "not-saved-here"}); openArchive({...there}); assert.equal(locked, true);
  const toast = document.querySelector("#toast"); toast.textContent = ""; assert.equal((await window.appSaveAll()).dirty, false); assert.equal(toast.textContent, "", "nothing to save, nothing to say");
  there.changed = "text"; await window.appSettle(); assert.equal((await window.appSaveAll()).dirty, true, "another program wrote into its folder");
  assert.match(toast.textContent, /Enable Editing/); assert.equal(sent.length, 3); there.changed = ""; await window.appSettle();
  let made = 0; context.api.createFile = async () => { made++; }; context.api.build = async () => { made++; return {ok: true}; }; S.editor.replaceSelection = () => { made++; };
  S.editor.undo = S.editor.redo = () => { made++; };
  for (const id of ["file.newTab", "file.build", "file.buildWhole", "file.save", "edit.undo", "edit.redo", "edit.replace", "format.bold", "insert.comment", "insert.image"]) { assert.ok(COMMANDS[id], id); await COMMANDS[id](); }
  assert.equal(made, 0); assert.equal(sent.length, 3); await runBuild(); assert.equal(made, 0);
  let posted = []; window.NATIVE = {post: m => posted.push(m.type)}; openInItsApp("letter.docx"); assert.deepEqual(posted.filter(t => t === "openFile"), [], "another program could write into it");
  there = state({}); openArchive({...there}); openInItsApp("letter.docx"); assert.deepEqual(posted.filter(t => t === "openFile"), ["openFile"]); delete window.NATIVE;
});''')


if __name__ == "__main__":
    unittest.main()
