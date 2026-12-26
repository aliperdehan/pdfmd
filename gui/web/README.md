# The web UI (`gui/web/`)

A prototype of the window that `pdfmd --serve` will show in any browser and that the Mac app will frame with native panels (queue entry 3do, Colophon 0.3.0).
It is **UI only**: every piece of data comes through `js/api.js`, and every editor through `js/editor.js`, so the core (S1-S3) and the native editor can be put
behind them later without touching the page. The page holds no pdfmd logic: what you can do here is a pdfmd command (the Export dialog shows it).

Open `index.html` in a browser, or `python3 -m http.server -d gui/web` and go to the URL it prints. No build step, no network, no node to use it.

**Two sources of data, chosen once by `js/api.js`.** Served by `pdfmd --serve FOLDER` (open the printed URL) the page works on the real folder: the
project tree, the files (a save sends the `hash` of the content it read and is refused with 409 when the content on disk is another; a client that sends only the `mtime` is judged by the time), the outline and the live view
through `/api/...`. The cookie is named for the local port. The HTTP server checks authentication
before reading a request body. Saves preserve UTF-8 BOMs and existing LF and CRLF separators.
Inserted lines use the nearest existing ending, preferring the preceding line on a tie.
The live page checks open files every `diskCheckMs` (2,000 ms by default, 0 for focus
checks only). What another program changed is merged into the tab (`js/merge.js`): its lines
are taken and marked at their edge, a click on the bar shows what stood there with Put Back
and Keep, and one undo takes them all back; a place that waits for your choice stays through
undo. Where both changed the same lines, yours stay and
the other ones stand under them, with Use This and Keep Mine. The status bar counts the
places; its menu and Edit go to the next one, keep all or put all back. The plain text box
has no marks: it takes the lines, and asks (Keep Mine, Load from Disk) where both changed the
same ones. Settings: `outsideMarks`, `outsideWholeFilePercent`, `outsideMarkOpacity`,
`outsideCardLines`. The status bar counts lines, words and characters, and how
many of them are selected (`js/counts.js`); a click on the line ending gives every line of the
file another one, a click on the encoding adds or removes a BOM. A file that is not UTF-8 is
shown, not edited: one picks the encoding it is read in (setting `encodings`) and converts it.
A press on a line number selects its line; a drag, or a press with Shift, goes on from there.
The bracket beside the caret and its partner are marked, and so are the other places of a
selected word on the screen (`js/pairs.js`; settings `markBrackets`, `markSameWords`,
`pairMarkOpacity`, `bracketScanChars`).
Find (Ctrl+F) and Find and Replace (Ctrl+H) open a bar over the text: case, whole words,
regular expressions (`$1` in the replacement is the first group), a list of every match, and
Replace All as one step for Undo. Alt+Enter puts a line end into a field (`js/find.js` has the
rules, `js/findbar.js` the bar; settings `findSeconds`, `findListMost`).
Go to Line (Ctrl+L, or a click on the place in the status bar) takes a line's number, `120:5` for its fifth character or `-1` for the last line (`js/places.js`). Ctrl+=, Ctrl+-
and Ctrl+0 with the cursor in the text change the size of its letters by `fontSizeStep` pixels
until the page is closed (`fontSize` is the size it starts with); elsewhere they are the browser's.

The page saves by itself after a pause of `autosaveDelayMs` in the typing (1,000 ms; 0 = only
when you save), and when its window loses the focus. Not a tab with lines that wait for your
choice, since the other version of them is only there. A save that finds the file changed
merges first and then writes; where it finds that both changed a line it writes nothing and
shows the two versions. A closed tab or window is saved first and asks only about what is
left. A save by itself that fails is said in the notice over the text and tried again after
`autosaveRetryMs` (5,000 ms; 0 = at the next change). A file that is gone, or no UTF-8 text any
more, is never written by itself: the notice offers Write It Again or Keep Mine, and Close Tab,
and closing its tab otherwise asks, for the text is nowhere else. When the file is back, it is
saved by itself again. A save, or a look at a file, that pdfmd's server has not answered after
`serverAnswerMs` (5,000 ms; 0 = no limit) counts as failed and is tried again.
A file with old Mac line ends (a lone CR) is not touched by opening it; the first edit gives it
line feeds. Opened from disk, in the Mac app's window, or with `#selftest` in the URL, it runs on `fixtures/fixtures.js` (the demo project).
Build runs pdfmd on the file in front (with Shift: on the whole document) as a job of the server: every open file is saved first, the lines appear in the Log as they come, Build becomes
Stop, a failure starts with "Go to line N" when pdfmd knows the place, and the PDF is shown when it is inside the project.
Export As is such a job too: the dialog asks for the file's name, and a file that is there is replaced only after a second press.
Everything else (history, checks, settings values) is still fixtures in either mode: those endpoints come in later slices.
In Colophon’s native editor, opening a symlink opens its target, a UTF-8 BOM survives
saves and reverts, and caret movement and edits keep CRLF pairs together. Studio saves
use the file endpoint above. The native editor’s separate preview pane stores each
window’s HTML in a temporary directory that closes with the window.

The Mac shell waits for the page to acknowledge a requested file before closing its
editor window. If the local server exits unexpectedly, the shell allows one restart
per rolling 60-second window by default. The shell accepts loopback HTTP origins. The
page transfers open buffers and their disk versions to the replacement, so later saves
still detect changes made on disk during the restart. About in the Mac shell compares
the running app with the selected pdfmd tool’s checkout when its app version is known.

A project is listed up to `serve-max-files` files and folders; `GET /api/project` then carries
`treeTruncated` with the limit, and the files panel says so. An empty folder offers to create a Markdown file. When the ranking leaves a tie,
`GET /api/project` supplies the eligible names in `mainCandidates`. Ranking reads
only in-project UTF-8 files outside the API's private folders. The chooser
sends `PUT /api/project` with `{"main":"name.md"}`, as the pin in the files list and "Pin as the Main Document" do:
any readable Markdown file of the project is taken and remembered for the folder in pdfmd's data folder (`studio/main/`); null takes the
pin away. Without a pin the main document stays the one the folder was opened with (setting `mainDocument`).
Insert Image and Insert Table (`js/attach.js`) take a file from the system's panel; `POST /api/attach` links or copies it.
A folder opens with the tabs it had (setting `reopenTabs`; `GET` and `PUT /api/tabs`, kept by the server in pdfmd's data folder).
A text without a place (`pdfmd --serve-new`; `unsaved: true` in `GET /api/project`) counts as not saved, whatever is written to its folder. Save posts
`place` to the native window, which has the panel; `appPlace` gives it the proposed name, `appMoved` takes the tabs over in the folder it was
saved to, `DELETE /api/unsaved` takes the first folder away. In a bare browser, which has no such panel, Save says where the text is kept.
A line above the text explains what is not obvious once to each person (`HINTS` in `js/app.js`); `GET` and `PUT /api/hints` remember which
were read, in `studio/hints.json` of the same folder. Bare pdfmd uses its ranking as usual.

The placeholder `APP` stands for the product name (undecided).

## What is in it
- **Overleaf's layout, free**: one row with the menus, Build (its menu has the engines, the log and Export As, the table
  `lib/pdfmd_serve/formats.json`) and a button each for the sidebar and the result; the sidebar (Files and outline, Search, Settings; the icons of the files come from `fileicons.json`, which the Mac app reads too, setting `fileIcons`); tabs of open files, as wide as their names (setting
  `tabNameMin` for when they do not fit), and + for a new one; the result (Live, PDF, Log), whose views are tabs of its sheet; five layouts in View (both, editor only, result only, in a browser tab, focus), a resizable splitter, light and dark from the system.
  The menus work by the keys too. Up to 700 px of width the result stands under the text.
- **A PDF from the files takes marks** (`js/pdfview.js`; its numbers in `js/marks.js`, what its search finds in `js/pdffind.js`): a highlighter that follows the letters where it starts on text and
  paints elsewhere, a pen, an eraser that takes every mark it is dragged across, Undo. They are standard annotations, added after the PDF's own bytes,
  which never change, and are saved after a pause like a text. So a mark that was in the file when it was opened is hidden by the eraser, not removed: its data
  stays in the file and can be got back. Marks made and erased while the PDF is open are gone with the next save. The PDF a document of the folder makes offers Mark Up a Copy instead. Find, Go to Line
  (a page's number) and Print PDF… work on it; Ctrl+[ and Ctrl+] go back to where a link was, and on again; a click with the arrow chooses
  a mark, to drag it elsewhere or to delete it. Not yet: text notes. The PDF in the result pane is still the browser's viewer.
- **The live view** (setting `renderMode`: auto, instant, watch or manual; their numbers are settings): headings, text, lists and tables render while you type, and an
  unfinished `**bold` is closed for display (dimmed). A selection in the source marks its block in the preview; a block under the pointer marks its lines in the source.
  On a served project Pandoc uses the build’s metadata order for the title, authors and
  date, with a title block only when a title exists. Its metadata sources stay inside
  the project. Pandoc 3.1.3’s internal page-title fallback stays out of the preview.
  The demo uses a stand-in renderer for edits (`api.js`).
- **Settings** drawn from the schema (126 rows from the Mac app's table, plus the live view's), validated by a schema-driven validator; rows whose `platforms`
  lack `browser` are hidden (the stored value is kept). **History**: two lanes (git edits with a coloured diff, builds). **Checks**: sample.
- **Toggles, not repeats**: a template pressed again takes itself out (B, I, code, link, comment, math, footnote, citation, code block wrap and unwrap the selection; a table,
  div, calc block or image inserted twice at one place is inserted once). Symbol… in the Insert menu inserts the LaTeX equivalent (`$\alpha$`, plain ASCII, the default) or the Unicode
  character: a switch in the picker and the setting `symbolInsert`.
- **A render costs what changed**: the live view keeps every block that an edit did not touch (pandoc's own HTML, found again by the source text of the block) and renders
  only the edited ones; an unfinished `**bold`, `*italic`, `` `code ``, `$math` or `<!-- comment` is closed for display.
- **The editor is switchable**: CodeMirror 6 (vendored, MIT, `vendor/cm/`, 539 KB, 188 KB gzipped) or a plain text box, behind one contract.
- **One syntax table** (`syntax/syntaxes.json`, v3.32.44; more rules, languages and file types in 3.32.45; italic and a role's `style` in 3.32.47): what is coloured (rules: a pattern and a role) and the roles with their colours, written once and read by this editor (`syntax/engine.js`, inside `codemirror.js`) and by the Mac app's. `syntax/cases.json` holds the expected colours; `tests/test_syntax_table.py` (a Python copy of the engine, and `engine.js` under node) and `pdfmdedit --smoke-syntax` run them, so the three engines (ICU, JavaScript, Python) cannot drift. The file's header lists the common subset of regular expressions.

## What is real and what is a stand-in
Real: the export table, the settings schema, the pandoc render of the demo, `fixtures/report.pdf` (made by pdfmd). Stand-in (marked "sample"): the demo's build run and exports, the history,
the checks, the live render of an edited text. Not here: files on disk, git, click in the PDF to the source (later), math and citations in the live view of an edited text.

## Files
- `index.html`, `css/app.css` (one theme from CSS variables, hairlines drawn once), `css/icons.css` (the icons, drawn for the page), `commands.json` (the menus and keys of every Colophon window; after an edit run `python3 gui/web/tools/sync_syntax_fixture.py`), `themes/` (CotEditor's colour themes, Apache 2.0; the same script after a change), `js/colours.js` (the text's colours from a theme, as the Mac's `Palette.swift` works them out), `js/insert.js` (what an Insert or Format command does to the text; cases in `tests/fixtures/insert-cases.json`), `js/settings.js` (what the Settings panel says about each setting: its name, a sentence, names for the choices, the groups, what stands behind Advanced; the rows themselves are in `js/api.js`, the colours follow the syntax table), `js/outline.js` (the headings of a text; cases in `tests/fixtures/outline-cases.json`), `js/look.js` (whether the window is light or dark: with the theme), `js/keys.js` (how a key is written, shown and recognised on each system), `js/app.js` (`COMMANDS`: what each command does here), `js/api.js`, `js/editor.js`
- `demo/`: the demo project (nobody's own documents). `tools/make_fixtures.py` writes `fixtures/fixtures.js` from it and from `colophon` and `pandoc`
  (`python3 tools/make_fixtures.py`); `fixtures/report.pdf` is `pdfmd report.md -t pdf -e typst -o ../fixtures/report.pdf` run in `demo/`.
- `preview/`: the page that Finder shows at the space bar (`../mac/Preview` hands it the file): `markdown.js` and `math.js` are strings in, strings out, `preview.js` is the page, `defaults.json` its settings. Nothing here is used by the studio; `tests/test_preview.py` runs it under node.
- `syntax/`: the table, its engine and its cases (see above); after editing the table run `python3 tools/sync_syntax_fixture.py` (a page opened from disk reads the table from `fixtures.js`, and a test fails until it is current). `vendor/pdfjs/`: Mozilla's pdf.js 5.4.54 (Apache-2.0; 1.4 MB, 430 KB gzipped, and a decoder for JPEG 2000 scans that is loaded only for one), `entry.js`, `worker-entry.js` and `build.sh`, loaded when a PDF is opened. `vendor/cm/`: `entry.js` (the CodeMirror implementation of the editor contract), `outside.js` (the marks and cards of what another program changed), `package.json` (exact versions), `build.sh` (needs node, only to rebuild
  `codemirror.js`), `LICENSES.txt`.
- The Windows shell (`gui/win/`) sets `window.__colophonHost` before the page loads: `{openFolder, keys, openFolderLabel, tabs, closeWindow, openFiles}`. `closeWindow: true` says that it closes at `{type: "command", command: "closeWindow"}`; `openFiles: true` that it takes `{type: "openFile", path}` (a file of the project for its own app; what could be a program is only shown in its folder). `tabs: true` says that the window draws the tabs: the page hides its own row, its state message also carries `open: [{path, dirty, conflict}]` in the order of the tabs and `look: {dark, back, text, dim, line, accent}`, and the window calls `appOpen(path)`, `appCloseTab(path)` and `appMoveTab(path, index)`. With `openFolder`, File gets an Open Folder entry. Builds are the server's in every window (`POST /api/build`). A window that draws its own title bar calls `appCloseMenus()` on a press there. Without `__colophonHost` the page behaves as before.
- A window without a title bar of its own (the Mac's) sets `window.__colophonFrame = {left or right, height}`, the room its buttons take, and calls `appFrame(room)` when that changes (`null` in a full screen). The page's bar is then the title bar: a press on an empty place of it sends `{type: "bar", twice}`, and the window moves or zooms. `appSay(message, stays)` shows what such a window has to say.
- A window whose browser store does not last (the Mac's) sets `window.__colophonKept = {name: value}` before the page loads and gets `{type: "keep", key, value}` (`value` is JSON, null = back to the default) for each change of a setting (`set.KEY`), `layout` and `side`.
- `js/selftest.js`: open `index.html#selftest`; it drives the page like a person and writes `ok` / `FAIL` lines into `#selftest`. Headless:
  `Edge --headless=new --window-size=1400,900 --remote-debugging-port=0 'file://.../index.html#selftest'`, read through the port: the PDF part needs the real clock, so not with `--virtual-time-budget`.

## Findings that the core (S1) must answer
- Pandoc's source positions exist only for the `commonmark` and `gfm` readers, **not** for pdfmd's own `markdown` reader, and then without citations: the live view
  of a document with `[@key]` shows the key as typed. Blocks only: a list item has no position, and a list's end position runs on to the next block.
- `pdfmd --check-dependencies` does not list browsers (they look available when they are not).
