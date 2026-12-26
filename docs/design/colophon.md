# Design: Colophon, the GUI, its API and what is planned around it (draft 1, public-safe body)
True as of pdfmd 3.35.212 and Colophon 0.5.94 (2026-12-26: read as a whole against the work since 3.35.92; the parts nobody touched since were not tried again).
Marks: [exists] found in the checkout; [docs] documented (gui/mac/README.md, gui/web/README.md, gui/win/README.md, docs/reference.md).
The name "Colophon" is probably going to be given up: another well-maintained project holds it, and the author would leave
it to them. The app, the command (`colophon`) and the bundle id keep their names until a new one is chosen (Decisions
pending).

## 1. Current truth (one screen)
History shares the backup folder with source and PDF snapshots. Project backup
destinations follow the containment and trust rules in [security.md](security.md).
- Colophon is the pdfmd workbench: a native macOS app in `gui/mac/` (Swift, AppKit, SwiftPM, no Xcode needed), a thin
  Windows shell in `gui/win/`, a web studio page (`gui/web`) and a JSON core in Python (`lib/pdfmd_serve`). pdfmd's
  logic stays in pdfmd, never in the GUI, except the equation popup (`Pop/`, once eqpop), which renders LaTeX itself
  because bypassing pdfmd is much faster. It is early alpha (0.5.123; one version for the Mac app, the Windows shell and
  the page, see AGENTS.md). The author has worked in it since 2026-12-26; what they find comes first. [docs]
- Four parts: (1) the PLAIN EDITOR (TextKit 2, CotEditor-fast: a 50 MB file types in about 4 ms; themes imported from
  CotEditor `.cottheme` files, Anura default; line numbers; status bar; a Settings window generated from one settings
  table; Cmd+Enter builds with pdfmd and shows the PDF; an Export As submenu with about 108 rows; native tabs; a sidebar with the folder's
  files and the outline; a result pane beside the text (the page's live view, or the last PDF); syntax colours from ONE JSON table shared with the web page and Swift
  (`gui/web/syntax/syntaxes.json`)); (2) the PDF VIEWER (PDFKit, sidebar pages/contents, auto-reload, as smooth as
  Skim on a 3,993-page file); (3) the HTML/SVG viewer; (4) the WEB STUDIO (WKWebView around `gui/web`, a project view
  with file tree, outline, tabs, live preview, backed by `pdfmd --serve`). Also the equation popup (menu-bar item and
  global hotkey are settings, off by default) and a `colophon` command line (render, restore, install, pandoc, check,
  open, export, settings with `--json`, and `eq`, which renders a snippet without a window). [exists]
- The local server: `pdfmd --serve [FOLDER]` (127.0.0.1, port 0, one printed JSON line with url/port/token/root, token
  cookie named for the port, authentication and Host plus Origin checks before processing bodies, paths contained in the
  project, CSP, a request-size cap; it stops when the process named in `PDFMD_SERVE_PARENT` ends) and
  `pdfmd --api METHOD PATH [JSON]` (the same dispatch for scripts and tests). Endpoints (prefix `/api/`; JSON responses
  carry `api: 1`, the raw-file route returns bytes): project (get, choose the main file), file (get, put with a
  modification-time check, create), outline, render (pandoc `commonmark_x` with source positions; pdfmd's document filters
  run through ONE function, so a new pdfmd syntax shows up by itself), raw (pictures, PDFs), excerpts and source (see
  [citations.md](citations.md)). [exists; docs]
  - The preview uses the build's metadata order for its title block (D207 #29) and has no block without a title. A writer
    variable satisfies Pandoc 3.1.3's page-title requirement without changing the title metadata.
  - The API preview marks authored heading IDs on the draft with the build's per-render token. The hide filter keeps those
    IDs and their links while removing hidden text from automatic IDs.
  - Live excerpt resolution and bibliography discovery and merging check the project boundary before they open a file.
  - The HTTP layer can buffer request bytes or send `100 Continue` while handling headers. The Origin check requires a
    parseable URL, the HTTP scheme and the expected local authority; a failed check returns `origin` (403). A request
    target that cannot be parsed returns `request-target` (400) through the HTTP handler or the direct API.
  - What another program changes in an open file is merged and marked ("Changes made by another program"). An empty folder offers to create its
    first file. When the ranking leaves a tie, Studio offers to choose the main file, which pins it (D207 #32). The ranking reads only canonical, in-project, regular UTF-8 files outside the API's private
    folders, and takes the front matter, the generated-file check and the modification time from one checked read.
- The one-shot CLI accepts `--api POST /api/build` with a project file and an optional engine and wraps the JSON build
  receipt. Over HTTP the same request starts a job, and the studio's Build and Export As use it (3.35.98, 3.35.201): the lines come live, a failure
  offers the line, Stop ends the build. So in every window, the Windows one too.
- The Mac shell accepts loopback HTTP from the server's readiness announcement. The settings table controls the rolling
  restart budget (one per 60 seconds by default) and the separate 8-second shell tool discovery timeout.
- Source and PDF history pruning reports `backup-retention-pruned` when a smaller global retention count removes a copy a
  larger configured count would keep.

## 2. Standing rules and directions
- The GUI is never obligatory; every function stays reachable from the shell (for agents). Every setting can be listed,
  read and changed from the command line (`colophon settings`), so an agent can be told to change a font.
- Every number is a setting. Known constants: the syntax table's front-matter scan of 20,000 characters
  (`gui/web/syntax/syntaxes.json`), the server's 60-second render timeout (kept on purpose: no sensible knob), the 2 seconds a stopped build may tidy up
  (`STOP_GRACE_SECONDS` in `lib/pdfmd_serve/jobs.py`: whoever pressed Stop waits for it) and
  the 36 pt margin of the thumbnail view in `PDFViewer.swift`.
- Colophon is not meant for pdfmd documents only: an editor for whatever the user writes, with Markdown as the default
  preset, and a familiar offline editor for TeX and Typst users as well as the way into pdfmd.
- Keep every new feature behind the seams that allow a later port: the settings table as data with the command line as its
  API, pdfmd and Pandoc run as commands, HTML as the preview format, themes and presets as files. Nothing should be
  Swift-only except the window code.
- Everything in `gui/` is Colophon and raises only Colophon's number, the page `gui/web` included, although the wheel carries
  it as the package `pdfmd_web`. The server behind it, `lib/pdfmd_serve`, is pdfmd's (it also answers `--api`) and raises
  pdfmd's number.
- One web UI served by pdfmd plus thin native wrappers per platform (Swift with WKWebView, .NET with WebView2, a browser
  elsewhere). A wrapper holds no UI and no logic: only the window, server start and stop, file dialogs, menus and "open
  with". The Mac app also has native parts (editor, PDF viewer, popup); it is native, its content is web, with seams kept
  so a later port is possible. Colophon should in time be cross-platform (no date).
- No heavy shell of the Electron kind: pdfmd is to stay light and to ship light. The author is mainly against Electron
  (a bundled Chromium) but it can be built later if cheap. Tauri is POSTPONED until a Linux shell is wanted. CodeMirror 6 and pdf.js
  are fine. Node is never needed to use the page.
- The server is reached by a flag, not a bare word: `pdfmd serve` would build `serve.md`.
- A headless check must assert that no window is visible, and no window is opened while the author types. The windows
  that do appear come from `--live-pdf` and `--live-studio` (and `--smoke-web`, `--smoke-tabs`).
- Testing traps: a hidden WKWebView throttles timers; `loadFileURL` crashes on a relative bundle URL with a fragment;
  synthetic input cannot reproduce some viewer faults (an inactive app gets no thumbnail clicks), so have a traced build
  (`PDFMDEDIT_TRACE=1`) tried by hand early; test that nothing happens when nothing changed (count reloads with ==).
- The editor contract (`setText`, `getText`, `onChange`, `selection`, `scrollTo`, `decorate`, `focus`) hides which editor
  runs (setting `editorKind`: CodeMirror 6 or a plain text box). Keep new editor work behind it.
- In the Mac app, web and native parts are PANELS of one split view, never a native view laid over the page (rejected as
  extremely fragile: menus cannot draw over it, focus splits, it lags the splitter). One toolbar, one theme through CSS
  variables written from the settings, native dividers, and the native side owns every shortcut.
- WebKit is the look that counts for the Mac app: fix what differs from Chromium and ask which parts look worse.
- Design principles (D159): intent over imitation (every UI element must be needed in THIS app; no pattern is copied
  because a reference app has it); Tesler's law (the system absorbs the complexity: a date picker with typed input, not
  three selects; no multi-slide tour; onboarding asks two or three questions and says the answers can be changed);
  interconnected information (entities are links with hover previews); before any screen answer four questions: trigger,
  usage, next step, omission. Also keyboard-first and accessibility checks. These go into both GUI READMEs and every
  Colophon brief when its design starts.
- JSON API parity (D155), the in-app Claude panel (N157) and the local assistant (D158) are described in
  [agents.md](agents.md): "JSON API parity for Colophon", "In-app Claude panel", "Local assistant".
- Kits, themes, tiers and contribution policy (D161/D162): see [kits.md](kits.md) and [container.md](container.md)
  ("GUI kits", "Data-only themes"). Themes are data; kits that change the layout are code. "New project from a kit" is in
  [kits.md](kits.md).

## 3. The Windows shell
`gui/win/` holds a thin shell (WPF and WebView2, .NET 10, from PR #38, landed by cherry-pick with the contributor's
authorship, 3.35.66 to 3.35.70; the last two commits were written by Beam 1.0 and their trailers say so, D119). It is a
thin layer around `pdfmd --serve`, not a port of the Swift app: under the title bar the window is the page.
Build, the log and the PDF are the page's own, and the server runs the build as in a browser (Colophon 0.5.65). The tabs stand in the
title bar, which the shell draws in the page's colours; the page owns their list. The key that opens a folder is a setting of the shell. Every layout of the page has a way back without a native
menu (3.35.81): the button of the open panel, or View, Sidebar, closes the sidebar, and focus mode says that Esc
leaves it (setting `focusHint`, on) and can show a Leave button in the corner (setting `focusLeaveButton`, off, so nothing
is drawn over the text). The shell is not in the wheel. It
has its own README and checks (`colophon-win.exe --selftest` and `--smoke`). The page's own settings (layout, side panel,
its settings rows) are kept between runs by the shell, because the page keeps them in browser storage and the storage
belongs to the server's port, which is random at every start: the shell copies every change of an `app.` key into
`page-settings.json` in its data folder and puts the missing keys back before the page starts (setting `KeepPageSettings`,
on). The shell's settings are its own file, not yet rows of the shared settings table.

## 4. What the reviews of the native editor found
Two reviews (3fu: the code and what a locked screen allowed; 3fw: CotEditor's history read against Colophon). Fixed since:
the false "changed by another program" question on the editor's own autosave (the DISK is compared with the digest and
size the document last read or wrote; a failed save keeps the old baseline),
the hanging `--smoke-prefs`, a UTF-8 BOM dropped at save, saving through a file symlink, the caret splitting a CRLF pair,
a second project's token cookie overwriting the first, mixed line endings turned into CRLF by a server save, preview files
never removed (they belong to the editor window and go at close, even if a render finishes later, D207 #31), checks
writing into the real settings, tool discovery reading rc-file noise, a server that died unnoticed, the editor closing
before the studio had opened its file, About not saying that a newer Colophon is in the checkout (D207 #28), and the
page noticing outside changes only on focus. The hosted `gui.yml` run has passed on the CI branch, `--smoke-prefs` and
`--smoke-save` included; it has not run on `main`.

Checked and NOT affected, so do not re-check: the asynchronous `super.save` hang at quit, the NSFileCoordinator deadlock
on iCloud, the last empty line's number, line numbers vanishing during input-method composition, colours vanishing on a
selection in dark mode, a finite container height, the counter crash on index conversion, scroll jumps with link
detection, colouring that edits the storage, the document's own revert racing the watcher, permissions and extended
attributes at save, wrong glyphs after a font update, the empty untitled document asking to be saved, a 50 MB autosave
(about 130 ms).

## 5. Product risks and audience (D150)
Open and free, no monetisation; no public debut before 4.0 (D142); an audience, if any, goes through a stable Colophon
Studio, so robustness comes before features. The author's personal wish is to replace CotEditor and Skim for their own
writing. Whether Colophon does that is not known: the author has seen pictures and a few minutes of it, and has written nothing in it.

## 6. Open work
The TODO lines of this file point at the headings below. What needs eyes on a screen is under "Checks by hand".

### The redesign
Partly built. Approved on 2026-12-24; of the steps under "Order of work" 1 to 9 are built, 8 without text notes, and 10 is settled. Paused on 2026-12-26
until the author has tried it: what they find comes before anything below that is not built.

**Why.** The author writes reports in CotEditor while an AI agent edits the same files, reads PDFs in Skim and marks them
in Edge, and has never written a report in Colophon. The redesign has to win that work. It must also stay useful to
somebody with only a browser, on any system.

**Goals.** Text first, the result one key away (agreed). Changes made by an agent are seen, kept or put back, and nobody's
text is lost. Build works in every window. One look, one set of commands and one theme in every client.
**Not goals.** Skim's notes and stickers, partial erasing, real-time collaboration, a terminal pane, a plugin system.
**It has failed if** the author keeps CotEditor open as the fast editor, if anything works only in a native window, or if
a control is on screen that does nothing.

#### Approaches
1. **Chosen: a web page as the base, native windows as optional faster versions of it** (agreed that both editors stay).
   The page (`gui/web`, CodeMirror) is complete and runs in a browser, on Windows, on Linux and on the Mac. The Mac
   window (TextKit, PDFKit) and later a Windows one put native text and native PDF into the same layout. The cost: the
   frame (sidebar, toolbar, panes) is drawn once per client.
2. The page as the only window. Least work; refused, because typing in a web view does not replace CotEditor.
3. A native frame around web panels for files and outline. Less is drawn twice, but keyboard focus and menus have to cross
   between native and web for every small panel.

Not the same as the rejected overlay: the native text and the web view stand side by side in a split view, as the
editor's preview pane already does. Nothing native is laid over the page.

#### Who does what
- **pdfmd** keeps the logic: files, outline, live render, build, checks. Clients speak JSON to it and never read its
  printed text.
- **The page** has every function first. A native window may lack one; the page may not.
- **A native window** starts one `pdfmd --serve` per folder, in the background, when the sidebar or the result is first
  opened, and its windows share it. Without pdfmd it stays a plain editor with today's Pandoc preview. Opening one file
  starts nothing.
- **The result pane** of a native window is the page in its `#result` form, so the live view and the marking of
  matching lines exist once. Built for the Mac (Colophon 0.5.15): the window hands over the text, the selection and its
  first line (`appResult` in `app.js`), the page says which lines are under the pointer, which line was double-clicked and
  which file a link names (`Studio/LiveView.swift`). Pandoc's own page stays as the fallback.
- **Three shared files**, read by every client as the syntax table is: `commands.json` (id, title, menu, keys per system,
  the window kinds it belongs to), the themes (`gui/web/themes`, with their Apache licence; Colophon 0.4.44), and the cases for
  merging described below. A key can be overridden by a setting `shortcut.<id>`. Built so far:
  `gui/web/commands.json`, from which the Mac makes its menu bar (`gui/mac/Sources/App/Commands.swift` holds what each
  command does there) and the page its menus, tooltips and keys (`COMMANDS` in `app.js`, `js/keys.js`; Colophon 0.4.36).
  The Windows key is the Mac's with Ctrl for Cmd, Alt for Option and Shift for Shift, unless the table says another. The
  Mac's menu bar shows the commands of the kind of window in front, the studio's too, so that its window has no menu row
  (Colophon 0.4.38). The setting is built (see "Shortcuts as settings").
- **The window goes with the text's theme** (Colophon 0.4.45): dark when the theme's background is darker than its text, so a
  dark theme chosen for the light appearance never sits in a white window; `themeWindow` = 0 leaves the window with the
  system. The rule is in `colours.js` and `Palette.swift`, compared by `--smoke-web`. A new window or panel that holds the
  text takes part through `WindowLook` on the Mac and `data-look` in the page.
- **A menu item that is disabled, or even hidden, still takes its key** (measured on macOS 26). A key that two kinds of window
  use for different commands is put on the item of the window in front only (`showCommands` in `App.swift`).
- **Icons**: one SVG set drawn for the page; the Mac window uses the system's own symbols, whose licence does not allow
  them in a web page.

#### The window
| Region | Holds | Shown |
|---|---|---|
| Bar | sidebar button, file name with the build state under it, Insert, Build, result button | always |
| Sidebar | files, then the outline with the current heading marked | on request, remembered |
| Text | line numbers, text, marks of outside changes | always |
| Result | Live or PDF, and whether the PDF is older than the text | on request, remembered |
| Strip under the text | outside changes, or the problems of a failed build | only when there are any |
| Status bar | lines, words, line; syntax, encoding, line ending | a setting |

- Built on the Mac (Colophon 0.5.0, `EditorFrame.swift`): the bar with the file's name, its folder or the build state
  under it, Build (Stop while it runs; its menu has the whole document, the log and the exports) and the result button;
  text and result in the system's split view (`NSSplitViewController`), where a pane keeps its width and the text takes the
  rest. The sidebar (Colophon 0.5.2, `Sidebar.swift`): the files as pdfmd lists them and under them the outline, each part with
  its own scrolling and a divider between; `FolderServer.swift` starts one `pdfmd --serve` per folder when the first sidebar
  opens and ends it with the last. The outline is worked out in the client, because it follows the typing; the rule and its
  cases are shared (`tests/fixtures/outline-cases.json`). A click on a file goes to its tab or opens one; what is neither
  text, PDF nor web page opens in its own app when it is a picture, a film or an office document, and is only shown in the
  Finder otherwise, so that a click never starts a program that came with a folder.
  Insert and Format (Colophon 0.5.3): what each command puts into the text stands in `commands.json`, what it does to the text
  in `gui/web/js/insert.js` and `Insert.swift`, with one file of cases for both (`tests/fixtures/insert-cases.json`). Chosen
  again at once, a command takes out what it put in; a selection is never lost (it is wrapped, taken into a div, or stays
  before a table); a block gets blank lines where the text around needs them.
  Tabs (Colophon 0.5.16, `TabPanes.swift`): every tab is a window of its own to macOS, with its own sidebar and result, so
  the tab that comes to the front takes over what the one before it showed: both panes, their widths, the place in the list
  of files. A tab nobody looks at makes no live view.
  A button appears with the thing it opens. The first bar costs about 50 ms when a window opens, later ones about 35 ms
  (measured on a busy machine; it is AppKit's own work).
- Formatting lives in the menus, the keys and the Insert button. The Log is reached from a failed build and from the menu.
- Search, Checks and History have no button until they work (agreed for Checks and History, which are hidden since
  Colophon 0.4.37; the page's Search works).
- **Mac**: no menu row in the window (agreed); the unified toolbar.
- **Tabs on the Mac** are the system's own window tabs. The tab bar appears with the second file. A click in the sidebar
  goes to the file's tab or opens one; Cmd-T, Cmd-1 to Cmd-8 and dragging a tab out work as they do today. The sidebar,
  the result and their widths belong to the window, so nothing jumps when the tab changes.
- **Windows**: tabs in the title bar and one row under it with the menus on the left and the buttons on the right, as in
  the system's own Notepad. The page stays the owner of the list of tabs: with `tabs: true` from the window it hides its own
  row and tells the window the tabs in their order, their marks and the colours of its top row; the window asks it to
  open, close and move one (built, Colophon 0.5.49 to 0.5.52; the row under the title bar 0.5.56). 4 px corners; a small bar beside the selected row. On Windows 10 the same without
  translucency.
- **A folder** opens in the native window where there is one; Window, Switch to Studio still opens the page.

#### The page redrawn
Built in Colophon 0.5.56, its Export As in 0.5.58.
- One row at the top: the sidebar button, the menus, the tabs, then Build with its menu and the result button. In the Mac's window, whose
  menus are in the menu bar, an Insert button stands before Build, and the row is the window's title bar. No title: the tabs name the file, the window the project.
- No formatting toolbar and no rail. Files, Search and Settings stand in the row, over the sidebar; Symbol... is a row of Insert.
- The result button shows or hides the result; the other layouts (result alone, focus, a browser tab) are in View. Up to
  700 px of width the result stands under the text, not beside it.
- The result has Live and PDF, and Log once there is one. "Older than the text" stands beside them when the PDF is. When the live
  view follows the text is the setting `renderMode`.
- A view with nothing to show says so (no PDF yet, nothing built yet, no file open, an empty folder), and says that something is
  being made while it is. Build is off where there is nothing to build.
- The menus work by the keys (arrows, Return, Esc) and close on a second press; `appCloseMenus()` closes them for a window that
  draws its own title bar.
- Export As asks for the file's name, in the project's folder, and shows the pdfmd command; the server runs it as a job, as it runs a
  build, also in the Windows window. A file that is there is replaced only after a second press (Replace). What was made is said at the
  bottom; the result beside the text stays. A failure or a stop is said above the log.
- One icon set, drawn for the page (`gui/web/css/icons.css`). The text and the result have one ground, the bars another.

#### The main document stays
Partly built (3.35.202, Colophon 0.5.59; the first-time line in 3.35.205, Colophon 0.5.61); a bare `pdfmd` does not follow the pin yet.
- Colophon keeps the main document it opened the folder with, until the person chooses another one. A new file or a save changes nothing.
  A bare `pdfmd` in a folder without a pin goes on taking the newest of equals. An empty file is to be passed over with a note (agreed; not built).
- The setting `mainDocument`: `keep` (default), or `newest` (pdfmd's rule is asked again each time, as before).
- Any readable document of the folder (Markdown, Typst, LaTeX with a `\documentclass`) can be pinned: with the pin at its row in Files, or "Pin as the Main Document" in File and beside Build
  for the open file. A second time takes the pin away, and pdfmd's rule chooses anew. The pin stands above the setting and is remembered
  after Colophon is closed, in pdfmd's data folder (`studio/main/`, one file for each folder), never in the folder itself. When the pinned file is
  gone, the page says so once and the next one holds; when it comes back, it is the main document again.
- `GET /api/project` says `mainPinned`, `mainByRule` (what pdfmd's rule takes now) and `mainPinLost`; `PUT` with `main` pins, with null it unpins.
- A bare `pdfmd` follows the pin too, by default and with a way to turn it off (agreed on 2026-12-26; not built, today the command does not know the pin).
  Its rank is the one it has in Colophon: after everything typed (`pdfmd NAME`, `--newest`, `--all`), before the whole ranking (`priority`, names, newest). It counts
  only in the very folder it was made for; the build and `--which` say "pinned in Colophon"; a pinned file that is gone is passed over with a note. Only a
  pin is shared: "the one the folder was opened with" ends with the window. The way out is `--no-pin` for one run (agreed); for good a key,
  proposed `follow-pin: false`. Naming the file (`pdfmd report`) stays the recommended way in any case.
- What is not obvious is explained once to each person, the first time it matters: one line above the text, with a button that changes it and
  Got It, no window over the work. It stays with its file until a button is pressed; a notice about changes from outside goes before it. The
  sentence names the key in force, the person's own when they changed it, and the menu when there is none. Each line is a row of `HINTS` in
  `app.js`. Built: `main-stays` (a saved file would have become the main document) and `part-only` (Build made a part alone). What was read is kept
  for the person, not for the folder, in pdfmd's data folder (`studio/hints.json`; `GET` and `PUT /api/hints`); Settings, Editor shows them all again.
  The Mac's native text window has no such line: it knows no main document of a folder.

#### Changes made by another program
Built in the Mac's text window (Colophon 0.5.18) and in the page (0.5.19). The page's plain text box has no marks: it takes
the lines, and asks for one of the versions where both changed the same lines.
- The base is the text as last loaded or saved. A change on disk is merged line by line against it: base, mine, disk.
- Lines only the other program changed are taken and marked; lines only the user changed are kept. The caret and the
  scroll place stay. The load is one undo step.
- Where both changed the same lines, the user's stay in the text and the other version is shown under them with Use This
  and Keep Mine. Nothing is dropped without a click.
- A mark opens the old lines in place, with Put Back and Keep. Put Back is an ordinary edit and can be undone. A mark
  also goes when its lines are edited or the window closes.
- Several saves in a row by the same program count as one change per place.
- When more than `outsideWholeFilePercent` of the lines changed, the strip says that the file was replaced and offers the
  comparison and Put Back, and no line is marked. The offer ends with the first edit in the window (Put Back would take that
  out too). What the program changes after that leaves the offer, and Put Back still brings the text before the first of
  them.
- Undo takes back what is in the text, never a place that waits for a choice: the file has the other program's lines still,
  and without the place the next save would write over them unseen. Only redo of Use This makes that choice again. A step
  of undo knows its exact edits, so such a place stands at its own lines afterwards (the Mac 0.5.21, the page 0.5.22; 500
  random walks in `--smoke-outside`, 5,000 random texts in tests/test_web.py).
- A save by itself that fails is said in the notice over the text and tried again (`autosaveRetryMs`; the page). A file that
  is gone or no UTF-8 text any more is never written by itself: whoever took it away may have meant it. The page's notice
  offers Write It Again (with the BOM and the line endings it had) or Keep Mine, and Close Tab; closing it otherwise asks,
  also without changes, because the text is nowhere else. A file that is back is saved again by itself. The Mac's window
  does the same (0.5.26): the strip offers Write It Again, closing or quitting asks whether to write it, to leave it or to
  stay. AppKit does not save a file that is gone, so the window writes it past `saveDocument`.
- The page waits `serverAnswerMs` for an answer to a save or a look at a file, then says that the server does not answer.
  Whether such a save arrived is not known: before the next one the page looks at the file, and a text of its own that it
  finds there is no change of another program (0.5.25).
- What was seen is told by the two versions of a place, not by the number of places: a save stops, and closing asks again,
  when one waits that was not there before, or whose other version is a new one. Keep Mine settles a place for good: undo
  past it does not ask again (the page 0.5.25, the Mac 0.5.26).
- Quitting the Mac's app asks about every document first and drops the other program's lines only when no answer, of a
  studio window either, keeps the app open (0.5.26).
- Saving compares the content on disk, not its time (built for the server and the page, 3.35.96). A difference is merged first and then saved, so autosave cannot
  overwrite an agent. A save that finds lines that both changed writes nothing and shows the two versions; the next one is
  meant. The page saves by itself `autosaveDelayMs` after the last key and when its window loses the focus; a tab or window
  that closes is saved first (`appSettle`) and asks only about what is left.
- The merge is editor behaviour, not pdfmd logic: the page (`gui/web/js/merge.js`) and the Mac window (`Merge.swift`) each
  implement it and run one shared file of cases, `tests/fixtures/merge-cases.json`. A mark is the difference between the window's text without the program's changes and the text now, so a change
  that the program takes back leaves none. A place that waits for the user's answer counts as changed in the window, also
  after a save: what the program writes there next is not taken without a word.
- Until the user has chosen, the document is not saved by itself (the other lines are nowhere but in the window), Save
  writes the user's lines, and closing or quitting asks. A window is edited when its text is another one than the file's:
  the texts are compared, edits are not counted, and they are compared again when the file changes and after Keep Mine.
- The cards are views, not text. On the Mac the paragraph above a card gets a margin (TextKit 2: a layout fragment with a
  bottom margin; TextKit 1: a higher last line), so the text, its undo stack, search and saving know nothing of them. In the
  page they are CodeMirror's block widgets (`vendor/cm/outside.js`); an undo that crosses the file's change brings the places back.
- Only a file that is no UTF-8 text any more still asks, when the window has changes: there is nothing to merge.

#### Build and its problems
- The result record gives the place of a TeX error in its fields: the warning `tex-error-location` carries `source` and
  `line` (built, 3.35.95). The line is the start of the text LaTeX stopped at, so it can be a line early in a paragraph.
- `error.summary` is the sentence every client shows (built, 3.35.101): pdfmd picks it from the message, no client does. An earlier output that could not be
  replaced is named with what to do (open in another program or write-protected; 3.35.203).
- A PDF that another engine made because the first one failed is a success with a strip: "Built with typst, because lualatex
  failed: ...", Go to Line, Show Log (built, 3.35.102: `notice` in the record; the Mac's strip in orange, the page above the
  PDF). Without it a formula that stands in the PDF as raw code passed as "Built".
- Pinning the engine in the studio: built (Colophon 0.5.102). When another engine had to step in, the strip offers "Always Use Typst Here"; the Build
  menu's engine list ends with "Always Use Typst for This Document". Both write `pdf-engine: typst` into the document's header (`js/header.js`; over an entry
  that is there, inside `pdfmd-options:` too), so the command line and other people's machines follow it. The list then says "Typst (this document's)" in the
  place of Auto, which would be the same, and offers the way back. A part has no engine of its own: the line goes into the document it belongs to, which
  comes to the front. An engine that a `metadata.yaml` names is not shown in the list.
- The same button in the strip of the Mac's text window: not built.
- Build is Cmd-Enter (Ctrl+Enter) in every window, with Shift the whole document; Cmd-R (Ctrl+R) reloads in every window
  (agreed; built on the Mac and in the page, Colophon 0.4.35). Every new key is chosen for both systems at once.
- Build makes the file that is open, in the studio as in the Mac's editor window. For a file of `parts/` that is the part alone, as `pdfmd parts/20-methods.md` does it:
  a document full of figures, spectra and structures builds much longer than one part, and a part with something risky in
  it is tried alone. The Build key with Shift, and an entry in the menu beside the button, make the whole document from
  any file, so nobody goes back to its main file for it: the document the part belongs to (`pdfmd --whole`, and
  `GET /api/document` for the page, 3.35.105 and 3.35.106; a folder can hold two), else the folder's main file. A file that is no document (a bibliography, `metadata.yaml`)
  makes the whole document with both. The button says "Build" and nothing more; its hover text names the file it will make.
- `GET /api/raw` (pictures and PDFs, no size limit, no ranges) and the excerpts' source PDF are sent in pieces
  (`FilePart` in lib/pdfmd_serve/stream.py, 3.35.126). A file that becomes shorter on the way ends the connection.
- `POST /api/build` over HTTP starts a job and returns its id; `GET /api/job/ID/events` streams the lines and ends with
  the record that `--json` prints; `DELETE` stops the process tree (built, 3.35.98, for the server and the page). One build
  at a time, no time limit: Stop ends it, and so does the end of the server. Stop interrupts pdfmd first, so that it
  removes its working files, and kills what is left, browsers in sessions of their own included. Every window
  builds this way, Windows since Colophon 0.5.65.
- The Mac window without a server runs `pdfmd --json FILE` and reads the record instead of searching for the `OK` line
  (built, Colophon 0.4.27; the line is still read where a pdfmd before 3.34.207 gives no record).
- A failed build lists its problems in the strip: a sentence, the line when pdfmd knows it, Go to Line, Show Log (built in
  the Mac's editor window, `NoticeStrip.swift`, Colophon 0.4.27; the page has it above the log). A
  suggestion appears only when the record has a `fix`.

#### PDF viewing and markup
"PDF annotations" below holds the file format and the traps; this adds the tools, after Edge's rather than Skim's
(agreed).
- Select, Highlight, Pen, Text, Eraser, colours, Undo. Each tool remembers its colour. The colours are the user's own: today the lists `pdfHighlightColors` and
  `pdfPenColors` in the settings, written as `#RRGGBB`; wanted beside them in the bar is a free choice of colour (agreed; not built).
- One highlighter: started on text it follows the letters, started anywhere else (a picture, a scan) it paints freely.
- The eraser is a disc (`pdfEraserSize`, 16 pt across) that takes every whole mark it touches, on a click or while it is
  dragged, however fast; one drag is one undo step, and no tool selects text by the way. A text note is typed in place, without a box or a dialogue.
- Marks are standard annotations inside the PDF. A PDF that pdfmd built opens without the tools, because the next build
  replaces it; Mark Up a Copy makes one that can be written on.
- One implementation for every system: pdf.js in the page, also shown by the native windows. Measured on 26 December 2026 with pdf.js
  5.4.54: highlights, pen strokes and a translucent marker that it writes look the same in Poppler, MuPDF and PDFKit, an erased mark is
  gone in all, and the old bytes of the file stay as they are (an incremental update). Its saving takes plain data, so the tools are
  Colophon's own. Its text notes are written in Helvetica with a Western encoding: Poppler leaves out Cyrillic letters, so a note needs an
  appearance with an embedded font, and the font that pdf.js brings has no Kazakh letters. PDFKit's own tools on the Mac stay optional.
- Built (3.35.207): saving. `PUT /api/pdf` takes only what follows the old bytes and puts it after them, if the file is still the one that was
  read, so the page can lose marks but never the document; `POST /api/pdf` makes the copy (`report-marked.pdf`); `madeFrom` in `GET /api/pdf`
  names the Markdown file whose build would replace the PDF (`lib/pdfmd_serve/marks.py`).
- Built (Colophon 0.5.67): the viewer and the tools of the page, `gui/web/js/pdfview.js`, for a PDF that is opened from the files; the numbers are in
  `js/marks.js`, pdf.js in `vendor/pdfjs/`. Pages near the window are drawn, the others only have their size (1000 pages open in a fraction of a
  second). A mark lies over the page as an SVG in the PDF's own units until the file is opened again; an erased mark of the file goes because pdf.js
  is told of the deletion before it draws. Marks are saved after the same pause as a text, always as one end after the bytes the file had when it was
  opened, so undoing all of them gives the old file back. A PDF that another program changed meanwhile is not written: the marks stay on the
  screen and the new version is offered. One that needs a password or is broken says so and offers the browser's viewer.
  What that costs: erasing (or moving) a mark the file already had only hides the old one, its data stays in the file and can be got back; what was made
  and erased since the file was opened is gone with the next save. The eraser is no way to take something private out of a PDF.
  Settings: `pdfHighlightColors`, `pdfPenColors`, `pdfHighlightWidth`, `pdfHighlightOpacity`, `pdfPenWidth`, `pdfEraserSize`.
- Built (Colophon 0.5.72): finding words (Find, Find Next and Previous and Use Selection for Find go to the PDF while one is in front; `js/pdffind.js` says what a match is:
  capitals and small letters alike, ligatures as their letters, a word divided at a line's end whole), and a page by its number (a click on the number, or Go to Line). A thousand
  pages are searched in about half a second.
- Built (Colophon 0.5.75): Print PDF… (⌘P, Ctrl+P) prints the PDF in front, its marks saved first; from a text it prints the PDF of the last build, and says so when
  there is none. A browser prints it in a frame; the Mac prints it with the system's panel (`PDFPrint.swift`: the studio's page, a PDF's window, a text's window).
- Built (Colophon 0.5.77): moving a mark. With the arrow a click on a mark chooses it (a frame), a drag of the frame moves it within its page, Delete takes it away; a drag
  that begins on text still selects text. A highlight can be chosen but not moved, it belongs to its words; neither can a mark of the file with a comment, or with several
  lines, which would lose them (`movable` in `js/marks.js`). The click reaches half as far as the eraser.
- Selecting text (Colophon 0.5.78): over blank paper the selection's end stays at the last word the pointer passed, by an empty box that follows it, as in pdf.js's own viewer;
  without it the browser jumps to the end of the page, and the highlighter would mark all of it.
- Built (Colophon 0.5.84): Back and Forward after a link or a page's number (⌘[ and ⌘], Ctrl+[ and Ctrl+]; the same keys are Shift Left and Right in a text). On the page
  "Back to Page 1" stands over the pages at the lower left, once there is a way back: in the bar it would break the bar into two lines and move the pages.
- Not built: text notes. Their font is embedded in the PDF: Noto Sans by default, fetched or shipped where it is missing, and a setting, as are size and colour (agreed,
  2026-12-26). Letters and signs the font lacks (it has Cyrillic with the Kazakh letters; signs such as ≠ and ≈ are to be checked) come from a second font, never as empty boxes.
- Not built, agreed on 2026-12-26: this viewer also takes the place of the browser's in the result pane, where the page shows the PDF of the last build. Search and Back work there,
  and the place on the page is kept after a build; the marking tools stay out, as the next build replaces that PDF.

#### A clean copy without the erased marks
Not built, agreed on 2026-12-26. File > Export a Clean Copy… writes the PDF anew without the marks that were erased, for giving it away; the
original stays as it is. The first time somebody erases a mark the file already had, one line says that it is hidden and not removed, and names this command.
Open: what writes the file (the server has no PDF library; the Mac has PDFKit, the page has pdf.js, which only adds).

#### Settings
The same table and keys. The window gets a sentence in plain words per row instead of the command line's "1 = ...", a
search field, and the numbers behind an Advanced disclosure in each tab. The command line keeps its text.

Built on the Mac (Colophon 0.5.68): the pages stand in a list at the left with the search field over it, in place of eleven tabs, so the window keeps its size; "Performance"
is gone, its numbers stand behind Advanced on the pages they belong to. `SettingsWords.swift` holds the sentences, the names in the menus, the groups and what counts as
advanced. The colours of the line numbers and of the lines that another program changed have rows. Seen on the real screen on 26 December 2026.

Built in the page (Colophon 0.5.70, for the browser, Windows and the Mac's studio window): the panel keeps its place at the side, where a change is seen at once in the text. It has
the same search, sentences, named choices and Advanced as the Mac's window (`gui/web/js/settings.js`), two colour wells per role in place of a text field, and Restore Defaults on a page where
something was changed.

New numbers, all settings: `autosaveDelayMs` 1000, `outsideWholeFilePercent` 60, `pdfHighlightWidth` 14 pt,
`pdfPenWidth` 1.8 pt, `pdfHighlightOpacity` 45 %, `pdfEraserSize` 16 pt, and for the server `serve-max-files` 5000 and `serve-max-file-mb` 50
(past a limit it says so and goes on without the rest).

#### Later, and what it needs from this
An assistant panel at the side, for Claude or another provider through its API and the user's own key (agreed as a later
step; [agents.md](agents.md), "In-app Claude panel"). Its edits arrive as changes by another program, so they are
reviewed the same way. An MCP server for outside assistants stands on the same JSON API.

#### What the first use showed
Partly built. The author's first hours in 0.5.94, 26 December 2026; what was liked stays as it is (the keys on a selection, building, how the project is found, pinning, the Mac's text window).
Small and clear, first:
- Built (Colophon 0.5.95): in the studio ⌘W (Ctrl+W) closes the tab, ⇧⌘W the window; the last tab takes the window with it. A shell that closes its window when the page asks says
  `closeWindow: true` in `__colophonHost` and handles the message `{type: "command", command: "closeWindow"}`; the Windows one does since Colophon 0.5.106. In a browser both keys are the browser's.
- Built (3.35.213, Colophon 0.5.96): the studio opens a folder with the tabs it had, the one in front too (setting `reopenTabs`). The server remembers them, for each folder
  a file in pdfmd's data folder (`studio/tabs/`; `GET` and `PUT /api/tabs`), because a page's own store belongs to an address that is another one each time.
- Built (3.35.215, Colophon 0.5.98): the studio's PDF view and Print PDF… take the PDF beside the text, whoever built it (`GET /api/built`): of the file that Build makes or of the
  whole document it belongs to, of two the one made last. "Older than the text" counts the document and its parts, not its bibliography, metadata or pictures. Print asks when the
  PDF is older and offers to build one where there is none; the live view is not printed, it has no pages. A PDF that `output` settings or `-o` put elsewhere is not found.
- Built (3.35.214, Colophon 0.5.97): a `.tex` or `.typ` that is open is built itself and can be pinned (`is_document` in `lib/pdfmd_serve/core.py`, the same rule in `app.js`). LaTeX
  without a `\documentclass` or a document environment is a chapter or a preamble: Build makes the main document then, so with `main.tex` pinned it does from every chapter.
- Built (Colophon 0.5.100): the right-click menu of the Mac's PDF window has the five layouts of View > Page Layout in the place of PDFKit's four.
- Built (Colophon 0.5.99): in the studio the text and the live view scroll together (`js/together.js`). The side that the wheel, a finger or a key moves leads, the text also while its
  caret moves (find, Go to Line); a double click in the view leaves the view where it is; while one types the view does not move. View > Scroll Together turns it off (`scrollTogether`).
- Built (Colophon 0.5.101): the same in the Mac's text window, both ways (`studioFollow`, the same line in View); pandoc's own page, without a server, still only follows the text.
- A PDF does not follow: the browser's viewer in the result cannot be told where to go. Later, with our viewer there.
Inserting:
- Built (3.35.216, Colophon 0.5.104), in the studio and in the Mac's text window (`Attach.swift`): Image opens the system's file panel, on every system. A page gets a file's name and bytes, never its place, so the server
  (`POST /api/attach`) looks for the same name and bytes in the project: there the picture is linked where it is, else it is copied to `images/notes-1.png` (settings `pictureFolder`,
  `pictureName`). Selected text becomes the caption. Cancelling leaves the text alone. For a part the folder and the link are those of the document it belongs to: pdfmd reads a
  part's pictures from there (tried: a link from the part's own folder is missing in the PDF).
- Built (the same version): Table opens a grid to pick rows and columns, as in Word, by the pointer or the arrow keys, with two numbers beside it for any size (Colophon 0.5.105: the
  boxes are only where it starts, there is no maximum; more than `tableAskCells` cells are asked about), and From a File… (CSV, TSV, Excel, `.ods`), which asks
  whether to link the file (`::: {.csv file="…"}`) or to put the table in as text; an Excel file is only linked.
- Built (3.35.217, Colophon 0.5.109): before a table's file from outside the project is copied, a question says that later changes to the original will not reach the document
  (Copy and Link, Put It In as Text, Cancel). `look: true` in `/api/attach` tells the window what would be done, without writing.
- Built (3.35.222): `::: {.tsv file="…"}` as a second name of `.csv` in a block.
- Built (3.35.221, Colophon 0.5.116; the Mac): beside it Link the Original (Not Recommended). pdfmd refuses a table's file outside the document's folder (`csv-path-refused`,
  so that a stranger's document cannot read one's files). The app runs `pdfmd --trust-file FILE DOCUMENT` first, which allows this one file for this one document (security.md), and only when
  that worked puts the link in, `../elsewhere/m.csv`. The studio's page has no such button: a page never learns where a chosen file lies, and its server has no address that takes one. There the
  command itself does it. Not built: the button in the Windows shell, whose panel knows the place too.
- Citation offers the entries of the document's bibliography while a key is typed, by key, author and title. Later.
Larger:
- Built (Colophon 0.5.123; its look may still change): one row at the top of the studio. It has the columns of what is under it: over the sidebar its button, Files, Search and Settings; over the text the menus (in
  a browser and on Windows) or Insert (on the Mac) and the tabs; over the result Live, PDF, Build and the result button. No pane has a head of its own.
  - A first try, the tabs moved up and the heads of the sidebar and the result left where they were, was refused: two rows of boxes in one colour. So were a flush box, curved feet a little way in from the edge, and a button as the shape of a tab: the empty piece before the first tab was what disturbed.
  - Look: the text and the result are two sheets with round corners (`--sheet`) and a gap (`--gap`) on one ground (`--bg2`), a tone darker than they are, in the dark deeper; the row, the sidebar and the status bar are that
    ground, without lines. Dragging the gap resizes. The tab in front is one piece with its sheet: the first one stands on the sheet's edge and runs straight down into it, any other runs out into it with
    round feet. Live and PDF are tabs of the result's sheet in the same shape. Where the row is not over that sheet (the result alone, or below the text in a narrow window) the chosen one is only tinted.
    Blue is for Build and the focus; what is chosen is grey. The live view's headings have no rules.
  - Tabs are as wide as their names, and + stands after the last one (New Tab). When they do not fit, the long names of those behind are cut first, down to about `tabNameMin` characters (10; 0 = never); then the row is
    scrolled. The tab in front keeps its whole name and is in sight, + and the buttons keep their places. A tab's tip has the full path.
  - Without the sidebar its button lies over the beginning of the text's part. A window up to 1100 px wide has one menu, Menu, with the menus in it; up to 700 px the tabs are shown only without the sidebar, which lists the files.
  - On the Mac the row is the window's title bar. The page draws it; the window only says how much room its three buttons take (`appFrame`), moves when an empty place of the row is dragged and
    zooms at a double press (`{type: "bar"}`). An empty compact toolbar makes the title bar as high as the row, so the buttons stand in its middle. In a full screen macOS lays a toolbar
    over the page, so it goes for that time. The window's title is kept for the Window menu and VoiceOver.
  - What stood in the title bar as words (the server started again, or could not) the page says as its own message (`appSay`). In focus mode a strip of the text's colour stays for the window's buttons.
  - The Windows shell draws the tabs in its own title bar with this row under it, as before.
- Partly built (3.35.223, Colophon 0.5.117): the studio opens without a folder, at once with the text, and the first save asks where it belongs. Before, an unsaved text led to a panel that asked for a folder.
  - pdfmd (`lib/pdfmd_serve/unsaved.py`): `--serve-new` serves a new text from a folder of its own in the data folder, never in a cloud, so the live view, a build and pasted pictures work at once.
    `--api POST /api/unsaved` copies the text and what was put in to its place; not over HTTP, since the page shows other people's text and must not write outside its folder. `DELETE /api/unsaved` takes the folder away.
  - The Mac (`Web/Unsaved.swift`): Save opens the system's panel with the title as the name. The same window then goes on in the folder there, by the way that a restarted server takes (the undo steps end there).
    Closing and quitting ask; Don't Save takes the folder away; a text that was open in a crash opens again at the next start. Back in a plain window the text is unsaved as before; with pictures it asks for its place first.
  - Not built: the same in the Windows shell. A bare browser has no such panel and always starts in a folder.
- The Mac's PDF window has no marking tools; they are in the studio's viewer. Agreed (26 December 2026): a switch in that window (Mark Up) between PDFKit, for reading, and our own viewer, which will grow more.
- Agreed (26 December 2026): another file in the result's place, such as a manual or a book beside the text: Open Beside the Text in the file list. Only there, not in the sidebar. After our viewer is in the result pane.

#### Strict builds
Not built (the author, 25 December 2026: at some point, not first). pdfmd's `--strict` as a choice beside Build: a build in
which a warning is an error, so nothing is left out unseen. Proposed place: the menu at the Build button, remembered for the
document; the strip under the text then names the warning that stopped it.

#### Order of work
Each step lands by itself, with its tests, and leaves every window usable.
1. pdfmd: the error's place in the record; the content check at saving; the limits of the folder listing; the build job.
2. Mac: Build reads the record; the strip for a failed build (built, Colophon 0.4.27).
3. The shared command table and themes; the Mac menus made from the table (these are built, 3.35.103).
4. Mac: the one window with sidebar, result and the new bar.
5. Changes made by another program: the cases, then the Mac window, then the page.
6. Mac: "Typing like CotEditor" and "Find and Replace" as designed below.
7. The page redrawn, with the Windows form and no dead controls (built, Colophon 0.5.56 to 0.5.58).
8. PDF markup, once for every system (built without text notes, Colophon 0.5.67).
9. The Settings window (built: the Mac's window in Colophon 0.5.68, the page's panel in 0.5.70).
10. Windows keeps CodeMirror as its editor: a native text control was measured (below) and is not built (the author's
    decision, 25 December 2026).

#### Checks for steps 7 and 9
The author's five checks for the page redrawn and for the Settings window (26 December 2026). Neither step is done before all five hold.
1. Screenshots before and after, at the same window size and with the same document.
2. Every state is looked at: loading, empty, error and disabled.
3. Selecting something or moving the pointer over it never moves the layout.
4. A last pass that only removes things.
5. An empty state is never shown while something is still loading.

#### Measured
- Step 4: the time from opening the sidebar to a filled one, with the server starting cold. Measured on 25 December 2026: 0.2 s
  to the server's address, 0.02 s to the list of files, 0.05 s for the login shell the app starts it in. So the server starts
  when the sidebar is first opened, not before.
- Step 8: measured, see "PDF viewing and markup"; pdf.js adds about 430 KB, compressed, to the wheel.
- Step 10: a text control for Windows, measured on 25 December 2026 (a throwaway WPF program, .NET 10, Windows 10, a slow
  two-core PC, one run each; the 50 MB file is Markdown with 261,242 lines). No wrap / wrap; "one key" is not the same work
  in all three, so it ranks nothing:

  | | AvalonEdit 6.3.1.120 | Scintilla5.NET 7.1.1 | RichEdit of Windows 10 |
  |---|---|---|---|
  | open 50 MB | 0.83 / 0.86 s | 0.59 / 0.75 s | not in 60 / 90 s |
  | one key, median | 3.6 / 2.6 ms | 1.6 / 2.0 ms | 1.5 ms (1 MB, wrap) |
  | jump to the middle | 0.35 s | 0.8 / 0.9 s | |
  | memory added | 0.5 GB | 0.4 GB | |
  | open 1 MB, wrap | 0.10 s | 0.15 s | 14.9 s |
  | one line of 1 MB | not in 35 s | not in 35 s | 5.2 s |
  | screen reader (UI Automation) | the text | nothing | the text |
  | licence, last release | MIT, April 2025 | MIT (the wrapper), October 2026 | part of Windows |

  CodeMirror itself, wrapping, in WebView2 on the same PC (typing: to the next frame): 1 MB opens in 31 ms and types in 17 ms;
  50 MB in 0.11 s and 38 ms; one line of 1 MB in 0.41 s and 125 ms, the only one of the four that is good at it. Its text can be
  read through UI Automation. The page around it was the slow part (50 MB: shown after 4.3 s, 809 ms a key); since
  Colophon 0.5.31 no key copies, counts or reads the whole text (on the Mac, Edge: 542 ms a key before, 1.8 ms after; not
  measured again on the PC). Of the native controls AvalonEdit is the best one; its work per key at 50 MB is smaller than CodeMirror's, but it cannot
  open a very long line and opens big files more slowly. Decided: CodeMirror stays. Not measured: input methods (AvalonEdit has an open report on Korean, #437) and a real screen reader (#173).

This replaces "Studio window of panels" and "Web studio polish" where they differ.

### Typing like CotEditor
Built, Colophon 0.5.23 to 0.5.48; the commands in the last point below are agreed by nobody. It is the parity seen every
second, and one of the main reasons the author has not left CotEditor.
- Built: every line has 1.3 times the font's own height (`lineHeight`; 0 = as high as its letters), the letters in its
  middle, in both text engines, the empty last line and lines with an emoji included. `LineLook.swift` answers what the
  layout asks when a paragraph comes near the screen, and nothing is stored in the text, so a big file costs nothing
  (measured: a million lines, 54 million points high, open in 32 ms with it and without). The other looks below go the
  same way. TextKit 2 puts all the room of a high line above its letters, and `baselineOffset` makes the line lower
  instead of moving them, so the paragraph draws itself higher. A text container is 10 million points high unless told
  otherwise, and a longer text stands still.
- Built, on the Mac and in the page: Tab puts in spaces up to the next stop, or a tab character (`tabSpaces` 0; a tab
  character in YAML front matter is a parse error), and moves the lines when more than one is selected; Shift-Tab moves
  them back; Backspace among the spaces that start a line goes to the stop before; Shift Right and Shift Left (Cmd-] and
  Cmd-[, Ctrl+] and Ctrl+[). A tab is `tabWidth` (4) characters wide, on the character grid. On the Mac Option-Tab puts in a
  tab character whatever the setting says; in the page Esc and then Tab leaves the text. Return starts the new line as far
  in as the old one, and leaves no space in a line that has nothing else; in the page it is CodeMirror's Return, which also
  goes on with a list. In the page's plain text box Tab stays the browser's. The rules are `insert.js` and `Insert.swift`,
  with `tests/fixtures/insert-cases.json` for both. No file is looked at for the kind of indent it has already.
- Built, on the Mac and in the page: a long line that is wrapped goes on as far in as it starts, by at most `wrapIndent`
  (50) per cent of the width; 0 = at the left edge. A list item goes on under its bullet, not under its words. On the Mac
  this needs TextKit 2: with the older engine, and in the page's plain text box, every row starts at the left edge. In the
  page a line that starts with a tab goes on at the tab stop, not at the spaces after it.
- Built, on the Mac and in the page: Go to Line (Cmd-L, Ctrl+L; in the page also a click on the place in the status bar). It
  takes a line's number, `120:5` (line and column, as pdfmd's messages write a place) or `-1` (the last line); a number past the
  end is the last line. CotEditor reads `120:5` as five lines from line 120. An emoji is one column. The rules are `places.js` and `Places.swift`, with `tests/fixtures/place-cases.json` for both.
- Built, on the Mac and in the page: Zoom In, Zoom Out and Actual Size (Cmd-=, Cmd-- and Cmd-0; Ctrl elsewhere; the + sign
  counts as =) change the size of the text by `fontSizeStep` (1), in the window in front (in the page: until it is closed); the
  setting `fontSize` stays. Beside the text the same keys belong to the result there, and in a browser to the browser.
  The caret's row, or the first one, stays where it is in the window, now after every changed setting.
- Built, on the Mac and in the page: the status bar counts lines, words and characters, and how many of them are selected; on
  the Mac also the column and the characters before the caret. A character is what one sees as one (an emoji, a letter with
  its accent, a line end); a word is a run without white space that has a letter or a digit, so `#` and `---` are none, and a
  Chinese sentence is one. The rules are `counts.js` and `Counts.swift`, with `tests/fixtures/count-cases.json` for both. A
  big text is counted after a pause and in steps; the caret's place near the last one follows every key.
- Built, on the Mac and in the page: the line ending in the status bar. A file with two kinds says so (`CRLF + LF`), and a
  choice from its menu gives every line the same end. On the Mac that is one undo step, and CR is offered too; the page saves
  it at once (`convertLineEnding` in `PUT /api/file`), as its text has no line ends of its own. On the Mac a click on the line
  or the column opens Go to Line, as one on the place does in the page.
- Built, on the Mac and in the page: the encoding in the status bar: UTF-8 with or without a BOM. A file that is not UTF-8
  is only shown, read as UTF-16 when it starts as such a file does, else as Latin-1 (in the page on Windows: in the PC's own
  code page, when every byte means something in it); one can read it in another encoding
  (the setting `encodings` lists them), and convert it to UTF-8, the only text pdfmd builds. Saving in any other encoding
  is not offered. On the Mac Undo of a conversion brings the file's own bytes back; the page has no such Undo, it shows
  the text as it will be before the button is pressed.
- Built, on the Mac and in the page: a press on a line number selects the whole line with its end, a drag goes on over the
  lines above or below (past the window's edge the text scrolls), and a press with Shift takes the selection on to that
  line from where it was begun. A folded place in the page counts as the one line it is shown as. Command-click for
  several separate lines, as in CotEditor, is left out.
- Built, on the Mac and in the page: the space beside the text (`textInset`), a thin line beside the line numbers
  (`lineNumberSeparator`, off) and a colour of their own for the numbers (`color.lineNumbers`, "#RRGGBB" or
  "#LIGHT,#DARK"; its row stands under Colours in the Settings). It is a setting and not a
  part of the theme files, whose format has no place for it.
- Built, on the Mac and in the page: with the caret beside a bracket, ( [ or {, it and its partner get a light ground
  (`markBrackets`); with a word selected, so do the other places on the screen where it stands as a whole word in the same
  case (`markSameWords`). The bracket before the caret goes first, each kind counts for itself, and a partner farther
  than `bracketScanChars` (100,000) is not looked for. The ground is the text's colour at `pairMarkOpacity`, so it fits
  every theme. The rules are `pairs.js` and `Pairs.swift`, with `tests/fixtures/pair-cases.json` for both; on the Mac
  `PairMarks.swift` draws them in a view over the text. A backslash before a bracket is not looked at, and a bracket
  without a partner gets no sign.
- Traps. CotEditor's editor is TextKit 1 with its own `NSLayoutManager` to this day (invisibles, rounded selection,
  current-line highlight, hanging indent and non-contiguous layout hang on it, by inference). In TextKit 2 the hanging
  indent is a `headIndent` per paragraph, given when the paragraph is laid out; AppKit's `firstRect(forCharacterRange:)`
  leaves it out, so `EditorTextView` corrects it (input methods and the emoji picker open their windows there). Rendering attributes do not refresh themselves when
  the text changes (Colophon recolours on edit and scroll; a live window resize is not covered). Where CotEditor used
  TextKit 2, in small fields, each use needed a workaround.
- The Mac editor paints colour only: the syntax table's `style` (bold headings, italic) is not drawn there, and whether
  TextKit rendering attributes can carry fonts is untested.
- Other CotEditor commands Colophon lacks, none agreed as a line of its own: toggle comment, surround the selection with,
  move, duplicate, delete, join and sort lines, trim trailing whitespace, case changes, select word or line, completion,
  substitutions, show invisibles, indent guides and page guide, syntax, encoding, line-ending and theme menus, a file
  sidebar, quick actions, Share, Show in Finder, Unicode normalisation (it matters for pdfmd's fonts and `--translit`),
  and export and import of the settings (easy: all are in UserDefaults).

### Find and Replace
Built: on the page in Colophon 0.5.54, in the Mac's own editor in 0.5.55 (`Editor/Find.swift`, `FindBar.swift`, `FindField.swift`,
`FindMarks.swift`). The Mac's bar starts with the last words of any Colophon window and leaves the system's find pasteboard alone.
- One bar over the text, on both sides. First row: the field with three signs in it (match case, whole words, regular expression),
  the count ("3 of 17"), previous, next, List, close. Second row, behind the small triangle or Find and Replace…: the replacement,
  Replace, Replace All. Nothing in the bar moves while it is used; in a narrow pane the buttons stand under their field.
- Return goes on, Shift+Return back, Alt+Return (Option on the Mac) puts a line end into the field, Esc closes. An empty field
  takes the selection; else it keeps the last words. Every match on the screen is marked, the selected one has a frame.
- Replace All is one step for Undo. In a regular expression `$1` to `$99`, `${name}`, `$0`, `\n` and `\t` work in the replacement.
- What a match is, is one rule for both (`gui/web/js/find.js`, on the Mac `Find.swift`) with shared cases,
  `tests/fixtures/find-cases.json`. The expressions themselves are the browser's on the page and the system's (ICU) on the Mac.
- A line end is one character for an expression, also in a file with Windows line ends, and a replacement gets the file's own.
- An expression can run for ever: the search runs beside the window and is stopped after `findSeconds`. WebKit gives such a search up
  by itself and says that there is no match.
- Not planned until asked for: several replacements at once, Use Selection for Replace, a search within the selection.

### Menus and Help
Partly built.
- Built (Colophon 0.5.85): a Help menu, which holds macOS's own search over all menu rows and nothing else yet; Services, Show All and Bring All to Front.
- Not built: the list of keys in Help, made from `commands.json` and the user's own changes, and pdfmd's own texts beside it, as `pdfmd --doc` and `--help` print
  them (agreed on 2026-12-26, until the documentation site exists).
- Built: each kind of window has its own menus (editor, PDF, HTML, studio; Colophon 0.4.38).

### PDF viewer: links, layouts and Print
Partly built: Print PDF… (Colophon 0.5.75), Back and Forward (0.5.84; both under "PDF viewing and markup"), and the page
layouts (0.5.89): View > Page Layout has the choices of the setting `pdfDisplayMode`, in its order and words; the page being
read stays. "One beside the other" (value 4) is PDFKit's scrolling mode with `displayDirection = .horizontal`; PDFKit does
not scroll there for "go to this page", so `PagesView` goes to the page's upper left corner.
- A title of the contents that is cut shows whole over its row under the pointer (0.5.92, macOS's expansion tooltip).
- Not built: a breadcrumb of the current section, and the sidebar mode remembered per file.

### PDF viewer: background, sidebar and horizontal scrolling
Built (D129): the pages beside each other, Colophon 0.5.89 (see the section above); the sidebar goes when it is dragged
to the edge, 0.5.90 (NSSplitView hides it below half its smallest width of 90 pt; `pdfThumbnails` is off then, and Show
Sidebar brings it back as wide as before the drag).
- Built (Colophon 0.5.91), the background: the system's `underPageBackgroundColor`, as in Skim. It is 10 % see-through in the
  light look and so came out as two greys; `Palette.desk` lays it on the window's colour once, and pages, thumbnails,
  contents, the divider and the result pane have that one. `color.pdfDesk` ("#LIGHT,#DARK"; Settings, Colours) replaces it.

### PDF annotations
Partly built: highlights, pen strokes, the marker and the eraser, in the page for every system ("PDF viewing and markup" above). What follows is
the older design for PDFKit on the Mac, from 2026-11-03; its facts about the format and the Mac's viewer still hold, its tools are optional now:
- Every note is a standard PDF annotation (Highlight, Ink, FreeText) saved with `PDFDocument.write(to:)`, so Preview,
  Skim, Edge and print show it; undo goes through the document.
- Tools: Select (move, edit, delete), Highlight (per line of the selected text), Marker (a wide translucent freehand
  stroke), Pen, Eraser (a whole stroke, by distance), Text (click and type in place; a font picker, default the editor's
  monospaced font). The live stroke is drawn in an overlay and becomes an annotation on mouse-up, so it does not lag when
  zoomed. Every number is a setting.
- Spike results: a FreeText annotation in JetBrains Mono embeds Kazakh, Cyrillic, Greek, arrows, emoji and CJK in the
  saved file; pdftoppm and mutool draw text, ink (path coordinates relative to the annotation's bounds) and a translucent
  marker (alpha 0.4) correctly. Trap: qpdf warns "object has offset 0" on PDFKit's output; check before saving in place.
- Not in the first cut: partial erasing, resize handles, outline sidebar, stickers, forms, dark page.
- Reload and notes: the viewer reloads a changed file by itself only while the PDF has no unsaved notes; with notes it
  behaves as with `pdfAutoReload` off (says "file changed") and a reload asks what to do with them: keep them (re-applied
  where the page still exists) or drop them.
- Facts about the viewer that matter to anyone who watches a PDF: `pdfmd file.md` writes its PDF twice about a second
  apart (an unfinished copy in place, then a rename over it); a PDFView given a new document blinks, so a second PDFView
  and thumbnail view under the old ones are removed after `pdfReloadCoverMs` (400); `cacheDisplay` of a PDFView comes out
  white; restore zoom, then place, then fit; `presentedItemDidChange` fires for in-place writes, atomic renames and `cp`,
  so no polling is needed; it ALSO fires for an access-time change, and a reload reads the file, so compare modification
  time, size and inode taken BEFORE the read or it reloads for ever; 868 pages, 46 MB: opening 9 ms, 26 to 70 MB
  resident, a middle page 482 ms at 1x, 194 ms at 4x, 944 ms at 16x.

### Studio connected to the core
Partly built: Build is a job of the server (3.35.98: a file and an engine, a PDF), and so is an export (3.35.201: a file, a format and an
output). The page's Checks, History and Settings values are fixtures.
- The export table is one file, `lib/pdfmd_serve/formats.json`, which `GET /api/formats` answers with. A request names a format, never pdfmd's
  words, so that a page cannot pass an option (a filter, a path of a program). The Mac app carries a copy of the
  file (`gui/mac/build.sh`) and makes its menu and `colophon export` from it (Colophon 0.5.62).
- Then `GET /api/checks` (line, column, kind, message from `pdfmd --check`, which drives squiggles and the outline),
  the engines that are there (browsers are
  not listed by `--check-dependencies`, so they look available when they are not), `/api/settings` and its schema,
  `/api/history`, `/api/search`, the last build record of a file (`/api/build/last`), and installs as jobs with a
  streamed log. A JSON form of `--check-dependencies` is needed first.
- One event stream for settings changed, a file changed on disk and job state.
- The page's "Stop on first error" and "Clear cache" build entries are samples. Also wished: opening a standalone
  Markdown file or a PDF with attached source as a project (unpacked into a folder), and a list of recent projects kept
  in the settings file.
- Every response carries `api: N`; only additions within a number; every endpoint also works through `--api` (D155: the
  full rules are in [agents.md](agents.md)).
- After that, further live CLI-backed workflows and more thin shells, when approved.

### Studio window of panels
Not built. Today the Mac studio window is one web view. The agreed form: a split view of web panels (files, outline,
preview, history) around the native editor, the editor switchable (`editorKind: native | web`; the page offers only
`codemirror | plain`), the web panels also usable without panelling in one web view.
- The text and the pane beside it can change sides, so that the text stands on the right (wanted by the author, 26 December 2026; in the studio and in the Mac's window).
- The position of every panel is a setting. The preview can sit in a side panel or a separate popup window, in both the
  notepad and the full mode, with a different default per mode.
- A small terminal panel comes last.

### One settings schema and values file
Not built. Today the table is in `Settings.swift`, the values are in UserDefaults, and the page has its own schema rows.
- ONE schema file (data: key, label, help, tab, kind, default, min/max, choices, `live`, `platforms:
  [macos|windows|linux|browser]`). A client hides rows that are not its own; a stored value for a hidden row is kept and
  is never an error.
- ONE values file in the platform's config folder, read by every client.
- Each client validates by itself with a small schema-driven validator (type, range, choices, platforms; no per-key code),
  because starting pdfmd costs about 1 s against 0.05 s for `colophon settings get`, so native clients must not call
  Python. Only hotkey, colour, font and theme need a parser per client. ONE shared file of test cases (key, input,
  expected result, expected stored text) is run by every client's tests, so they cannot drift. Python validates for the
  full studio; a plain native editor reads and writes the file itself.
- Cost, known: `defaults write` stops working for these keys, the distributed notification is replaced by watching the
  file or the server's events, about 300 lines of Swift validation are rewritten, and old values need a one-time import.
  Rejected: keeping UserDefaults and adding a second store for the web (two sources of truth).

### Shortcuts as settings
Partly built. The keys stand in one table, `gui/web/commands.json`, for the page and the Mac's menus (Colophon 0.4.36). On the
Mac the setting `shortcut.<id>` replaces one ("⌥⌘B", `option+cmd+b`, `F5`, `none`): in the Settings window (a row for each
command, with a field that takes the keys pressed), with `colophon settings set`, or with `defaults write` (Colophon 0.4.42).
The rule, the same in `Shortcuts.swift` and `keys.js` (`inForce`; cases in `tests/fixtures/shortcut-cases.json`): a key that
another command of the same kind of window has, or that picks a tab, is refused with that command's name and the table's key
stays; so is a change that would take the key from another own choice; two commands can change places in one `settings set`.
The studio's page gets the Mac's choices for its tooltips. In a browser and on Windows the page has the same rows in its
settings panel (Colophon 0.4.43), kept with the page's other settings: the Windows shell keeps those, a browser only as long as
the server has the same address. Undo, Redo and the shell's Open Folder have no row there. Not built: presets.
The page recognises a Latin
letter as it is written on the keyboard (Z on a German one too) and goes by the position (`e.code`) on a Russian or Greek
layout or where Option makes another character of the letter; AltGr is no shortcut. Shared by the Mac
app and the Windows shell, whose `OpenFolderKey` is already a setting; after that the Windows shell's `settings.json` rows
move into the shared table. Long work, postponed; nothing may stay hard-coded.
An earlier sketch: one table of action id to default shortcut, an override setting `shortcut.<id>`, presets (Colophon,
CotEditor, Xcode-like) as files like themes, `colophon shortcuts list|set|reset|preset`, menus rebuilt live and a
Shortcuts tab generated from the table.

### Markdown keys, commenting and inserts
Partly built: Bold, Italic, Comment, Insert and Format work in the page and on the Mac (Colophon 0.5.3), also on a selection. Image and Table ask first: "What the first use showed".
- Cmd-/ comments exactly the SELECTION when it lies inside one line, whole lines when it covers lines or is empty, and
  toggles off (CotEditor comments whole lines only, which was found frustrating). The syntax is a setting: `<!-- -->` or
  Obsidian's `%% %%` (pdfmd hides a pair; a lone opener hides to the end only in a vault, see [flavour.md](flavour.md);
  a `%%` block over several lines must be coloured).
- Cmd-B and Cmd-I toggle bold and italic as in MS Word; with no selection, insert the pair and put the caret inside. A
  first version may wrap and unwrap only exactly adjacent markers; full parsing (nested `***`, code spans, escapes,
  pdfmd's own markup) is later.
- Shortcuts for the most used of pdfmd's own syntax (comment, code, fence, `:::` div, image, link, calc block) in the
  plain editor too.

### Quick Look extension
Partly built (Colophon 0.5.120, the Mac; the author, 26 December 2026: this is what "preview" means). The window that Finder opens at the space bar shows a Markdown file as it will
look, with a switch to its source in the same place; side by side is refused there. A YAML file has its source only, coloured.
- **The page** is `gui/web/preview`, for every system: `markdown.js` (Pandoc's Markdown as far as a small window needs it), `math.js` (everyday LaTeX math and `\ce{}` as MathML),
  `preview.js` (the switch, the settings), with the colours of `js/colours.js` and the shared syntax table. pdfmd and Pandoc cannot run in the sandbox. What the page cannot show (a grid
  table, TeX, a formula with an unknown command, a block that pdfmd fills in, a picture) is named and stands as written: a formula is never shown half.
  Compared with Pandoc on the repository's own documents, the words are the same but for raw HTML, calculator spans and highlighted code.
- **The switch** is two small signs (a book, `</>`) in the right margin, which is wider than they are: they cover no text and have no strip of their own, and stand out when the pointer is on them.
  A switch with words in a row above the text was tried first and refused. An extension cannot put anything into the title bar of Finder's window.
- **The window** asks for 800 x 700 points with a margin of 50 and text of 15 px, about what Obsidian's preview has; Finder keeps it to the screen.
- **The extension** is `gui/mac/Preview`, built by `gui/mac/preview.sh` into `Contents/PlugIns/ColophonPreview.appex` without Xcode: `swiftc -application-extension -parse-as-library -Xlinker -e
  -Xlinker _NSExtensionMain`, signed ad hoc with the sandbox entitlement. macOS knows it once the app is registered (`lsregister -f`) and then the extension (`pluginkit -a`); either
  one alone was not enough. `build.sh --install` does both. Not checked: an app that is only copied into place and started.
  - It reads the file, Colophon's settings and the folders with one's own themes. A file beside the text cannot be read, so a picture is its name. An opening for that would let the
    extension read every file of the person: not taken.
  - A `WKWebView` inside stays empty without the entitlement `com.apple.security.network.client`, although nothing is loaded; the page's Content-Security-Policy refuses every address.
  - Nothing of a document becomes HTML: every character is escaped, only the page's own tags come out (`tests/test_preview.py` tries 4,000 random texts).
- **Settings** (the page Space Bar; `gui/web/preview/defaults.json` has the same defaults, and two checks compare them): what is shown first, font (the system's sans by default, as Obsidian
  does, since the window is small and is no picture of the paper; `serif` or any font), size, line height, width, the size of the window, background, the size of the source, the metadata, whether a single line
  break is kept (Pandoc's reading against Obsidian's), how much of a long file is read. Light and dark follow the system.
- **Other apps' previews** for `.md`: macOS asks one of them and does not say which. In a trial with Obsidian installed it asked Obsidian's, also after `pluginkit -e use` for ours. The person
  can turn one off in System Settings (General > Login Items & Extensions > Quick Look); Colophon does not touch another app's.
- **Checks**: `tests/test_preview.py` (node), `pdfmdedit --smoke-preview` (the page in the extension's web view, the bundle and its signature; `--smoke-preview FILE --png DIR` draws both views).
  A `QLPreviewView` in a window that is never shown loads the extension itself, which says in the system's log what it showed (`/usr/bin/log`; `log` alone is a zsh command).
- Not built: `.qmd`, `.tex`, `.typ`, `.csl`, `.bib`, `.kit` and the rest that pdfmd reads (some have no type of their own on macOS yet); Windows' preview pane with the same page.
  `.hst` and `.kit` are declared as plain text (Colophon 0.5.108), so macOS shows them already.

### Command line verbs
Not built. `colophon` has render, restore, install, pandoc, check, open, export, settings and `eq`. Wished, mirroring
Quarto's verbs: `preview FILE` (the studio on a file), `create` and `use` (kits and templates), `shortcuts`; `publish` is
not planned. The link into the PATH is printed by `build.sh --install`, on purpose not made.

### Installing and distribution
Not built. Settled: a source build now, a notarised cask later (D207). The wish: one install brings `pdfmd-cli` and the
GUI, by pip and by a Homebrew cask in the pdfmd repository (`Casks/`, beside the formula).
- An ad-hoc signed, not notarised app needs the user to remove the quarantine flag; notarising needs a paid Apple
  Developer account.
- A pip package cannot sensibly carry a `.app`: a thin command that depends on `pdfmd-cli` and fetches or opens the app,
  or points at the cask. The name `colophon` is taken on PyPI (Decisions pending).

### Web studio polish
Partly built: the page was redrawn in Colophon 0.5.56 (see "The page redrawn").
- Built (Colophon 0.5.71): the Mac's window keeps the page's settings, its layout and whether the side panel is open (`studioPage` in its
  settings store, given to the page as `window.__colophonKept`; the page tells of each change). Its shortcuts and colours are those of the Mac's
  Settings window. What belongs to one folder (which folders are unfolded) starts anew.
- Ideas for the native result pane: when there is no room, move the window left first, then split what there is; show a
  short PDF at the top, not in the middle.

### Format popup in Save As
Not built. The Save As panel gets an accessory "Format" popup (Markdown source, PDF, Word, HTML and so on); choosing
another format exports instead of saving the source, so that export is noticed. An Export panel (Cmd-Shift-E, a format
popup with the common formats first, an engine popup under PDF, the pdfmd command shown) stays proposed, not chosen.

### History panel
Not built. The author's wish of 26 December 2026, which goes before the older points below where they differ:
- A version is kept by itself: every so many minutes when something changed (1, 15, 30 or any number), and before every build. Each of these is a setting.
- The user can take a version, or a file, out of the history for good, and say what never enters it.
- The pictures the document uses go in (2026-12-26; they were to stay out at first), so that a deleted one comes back with its version. Git keeps bytes that are
  the same only once, whatever the names (tried: three copies of a picture, one object). A picture above a size stays out and is named once; the size is a setting. Other
  binaries stay out.
- Built PDFs do not go in with the texts: they are kept only from builds, the newest N, older ones packed together as `.tar.xz` (gzip saves hardly anything, measured below).
- The viewer is like the one in Google Docs: the versions by time at the side, the text with its changes marked, Restore This Version, names for the ones that matter.
- The versions live in a branch of the user's own repository (agreed; a separate store was refused as a nuisance), named `pdfmd/history` (agreed): beside the user's `main` and GitHub's `origin/main`. Git
  allows no branch of that name where one called `pdfmd` exists; another name is then taken and said. It takes every commit that
  pdfmd and Colophon make by themselves: every N minutes, before a build, before `-o` replaces a file, before anything that cannot be undone. The user commits to
  `main` when they want to; the two are never mixed. Without a repository `.backups/` is the fallback.
- How, so that nobody's work is disturbed: the commit is made with an index of its own (`GIT_INDEX_FILE`, `git commit-tree`, `git update-ref`), so the branch the
  user is on, their staging area and their files are not touched, their hooks do not run, and it works during a merge or a rebase.
- What goes in: the document, its parts and its settings files, not the whole folder; never what `.gitignore` names, nor binaries other than its pictures.
- To know: `git push --all` and `--mirror` send this branch along, an ordinary `git push` does not. Taking a version out for good means writing the branch anew and
  clearing git's leftovers; a copy that was pushed stays where it went. The viewer has to say so.
- What exists today: `backup:` in pdfmd (off by default; a copy of the source, and with `pdfs: N` of the PDF, after each good build). The page's History panel
  is hidden and holds sample data.

The older design:
- One panel, two lanes: EDITS from git when the folder is a repository (log, diff, restore); BUILDS from `.hst` and the
  build record (what was built, when, with which settings). The engines are not merged.
- A setting offers `git init` for a folder that is not a repository, with the choice to make a NEW folder as the
  repository; never silently. Start read-only (log and diff, `.hst` and records), then restore, then `git init`.
- The diff view is the most valuable part: build it properly.
- A PDF archive lane: the newest N PDFs loose, older ones in one solid archive per document. pdfmd has
  `backup: {pdfs: N, keep: N}` (negative = all, 0 = none; `pdfs` 0 by default; retention follows the user's ceiling).
- Measured on 8 rebuilt PDFs, 1,591,803 bytes: zip 1,577,298; tar.gz 1,580,712; tar.xz 398,788; tar.zst 396,496; 7z
  397,211; a git pack about 512 KB. So a solid xz or zstd archive saves 75 to 85 % (all three within 1 %), zip and gz 1 to
  7 %, and `7zz` is not worth a dependency. Successive builds of one document compress far better than unrelated parts.
- A second set (11 builds, 8.58 MB): gzip each 7.98 MB, a solid tar.xz 4.24, a git pack 5.24; 29 source versions of
  3.12 MB: xz 43 KB, git 184 KB. So the gain on PDFs depends on the document; on text git is very good.
- PDFs are KEPT, not rebuilt on restore: after pdfmd or nulabreport changes, an old source no longer gives the old PDF.
  PDFs never go into the text repository (history could not be pruned). The archive's format is a setting (zip, tar.gz,
  tar.xz, optional 7z); a solid archive is rewritten whole on each addition (0.7 s at 8 builds), so it needs a segment
  rule, also a setting. `.hst` holds only build history; its line may store the commit hash.
- Existing `.backups/` pairs need an import and prune path (a dry run first, nothing deleted without asking). Open: does
  `.backups/` stay for folders that are not repositories (a compressed store?) or is git required.
- Wished, like a word processor: an autosave commit ("AUTOSAVE: file"), periodically and on every render.
- An earlier proposal, replaced by the branch above: autosave to a hidden git ref (such as `refs/colophon/autosave`). A ref
  outside `refs/heads` is not listed by `git branch` or `git log`, survives gc and is not pushed unless named;
  `git commit-tree` on a temporary index (`GIT_INDEX_FILE`) leaves the user's staging alone.

### Live view and render modes
Not built (postponed). The live view reads CommonMark and a build reads Pandoc's Markdown, so citations, `: caption`
lines under pipe tables and `\cref` show as typed. Source positions exist only for Pandoc's `commonmark` and `gfm`
readers, for blocks only (a list item has none, and a list's end runs on to the next block).
- Route (a): a line-preserving text pre-pass (caption to bold, citation text by citeproc per cluster). Route (b): a second
  reader aligned with the first by block.
- Close what the author has not closed, for EVERY construct with a closer (`**`, `*`, `_`, backticks, fences, `$`, `$$`,
  comments, divs, links, footnotes, citations), done once in the core on the block that holds the cursor, by appending
  closers to a copy. Today the page closes only some inline marks and comments, for display.
- Render mode `auto` chosen by the MEASURED time of the last renders (instant while under a setting, else watch). Today it
  goes by line count (`renderAutoMaxLines`).
- The wished modes: auto, instant, watch (on save), manual; the live view and the build may use different engines (live:
  fast HTML; Cmd-Enter: a TeX build). The page already marks the block of a selection, and the lines of a pointed block;
  in a table that is one row and in a list one item (3.35.125; not for a list inside a quote or a callout, which is marked
  as a whole).
- The source and preview mirror is the live view's reason to exist: do not trade it for a reader without positions.
- Not built: a faithful `pdfmd -t html` engine for the Mac's result pane as a setting (about 3 s), and more than one result
  per window.
- Later, wanted since 2026-12-26 for people who come from Obsidian and Quarto: the text rendered where it is written, with the source shown only on the caret's line. A choice in
  View, never the default (the author keeps source and result apart). In the page first, where CodeMirror can draw over the text; it needs a design of its own.

### Previews for other text formats
Not built. The studio builds an open `.tex` or `.typ` (3.35.214); its live view says that Build shows it as a PDF. Wanted for them: the PDF built again after a save. Reader-aware previews for Pandoc's text formats (rst, Org, Textile, MediaWiki, AsciiDoc and so on), chosen by
file extension, by `--from` or by a YAML key. Pandoc reads a small rst file to HTML in 0.09 s, so the live view can
follow. Also a later note: `.tex`, `.typ` and HTML as editable kinds with a render. Today the page previews Markdown, CSV
and pictures or PDFs, and says "No preview" for the rest.
- Per format: a preset with its highlighter, build command and preview kind (`.tex` and `.typ` build by their own
  engines; YAML, CSV and BibTeX get a structural view instead of a PDF, for YAML perhaps a hierarchy diagram).

### Syntax table and syntax chooser
Not built. Today the ending of the name decides: Markdown, YAML, TeX, BibTeX, CSV and `.hst` have rules, and every other file is coloured as Markdown (`SyntaxTable.swift`), which
is is wrong for HTML, Python or a kit. CotEditor's own files are to come with the page, under their licence as the themes do (agreed): 47 of its 70 hold rules
that can be used; the other 23, among them HTML, CSS, JavaScript, Python, Lua, LaTeX and Shell, are coloured there by tree-sitter parsers and hold only comment and string signs, so for these
the table needs rules of its own. Wanted (2026-12-26): kit, HTML, Typst and the like of our own; a better TeX than CotEditor's; for what the table lacks, CotEditor's (it has no Typst); plain text when nothing fits. The chooser stands in the status bar, as the encoding does. Citations, footnotes, attributes, div fences, `{=}` and `{ans}` are coloured already.
- Agreed (26 December 2026): in a Markdown text each piece has the colours of its own language: the front matter as YAML, a fenced block as its language (Python as Python), calc blocks and
  raw LaTeX apart from the prose. Today YAML, TeX, BibTeX and CSV are done so.
- Still to add to the ONE table (`syntaxes.json`, with cases in `cases.json`): dedicated calculator and kit syntaxes
  (a `.calc` file's too, [calc.md](calc.md), "The `.calc` file kind"); a
  second colour for citation locators and suffixes; a role for cross-references (`\cref`, `\Cref`, `\ref`, `\eqref`,
  `{#fig:x}` keys), `{{calc}}` names, `<!-- pdfmd: -->` markers and `pdfmd-options:` keys. The rules stay within the
  common regex subset of Python, JavaScript and Swift (AGENTS.md).
- A syntax chooser button like CotEditor's (None, recently used, the alphabetical list, a tick on the current one) that
  reads the JSON table and CotEditor's syntax definitions (the user's own folder is safe to read; check the licence before
  shipping any copy). A syntax set by hand, by extension or by content.
- CotEditor's format: a folder `NAME.cotsyntax` with `Info.json` (file map: extensions; kind), `Edit.json` (comment and
  string delimiters) and `Regex/Highlights.json`, the colouring rules: an object keyed by the SAME ten categories as the
  themes (attributes, characters, commands, comments, keywords, numbers, strings, types, values, variables), each a list
  of rules `{begin, end?, regularExpression, ignoreCase?, description}`. `SyntaxMap.json` maps names to extensions,
  filenames and interpreters. Older CotEditor versions used YAML files. Importing needs a regex translation step.
- Fenced code takes the rules of its language only for languages the table has; more (Python shown as Python) are wanted,
  driven by the table, with a user folder for added syntaxes.
- Also open: `.csl` and XML syntaxes, raw HTML blocks inside Markdown coloured as HTML, a header-row rule for CSV (a
  rule cannot say "the first line"), the cost per line on very long lines.
- Trap: CotEditor's rules span lines (`(?:.|\R)*?`, `\A`), which the engine that colours only the visible range cannot
  do; its syntaxes cannot be promised "as they are" until multi-line rules are bounded like the fence list.
- A marker-greying role (dim the markup characters) and per-role overrides (colour, style, on or off) in both clients
  wait for the author's go and a decision on where overrides live.
- For reference, CotEditor's scheme: bold uses the `commands` colour, italic the `attributes` colour; math has no
  CotEditor colour and takes `numbers` here.

### Previews of `.hst` and kit files
Not built. `.hst` entry previews and kit previews; whether YAML needs a diagram preview is undecided.

### Inspector, syntax popup and split editor
Not built (CotEditor's, as wished).
- Inspector, a sidebar with three tabs: Document (created, modified, size, tags, permissions, owner, full path with a
  reveal arrow, encoding, line endings, mode, counts of lines, characters and words), Outline, and Warnings, whose source
  is pdfmd's checks.
- Syntax popup at the window's top right: recently used, then the alphabetical list.
- Split editor: several views on ONE text storage, each with its own caret and, in its header bar, its own outline popup
  with arrows to the previous and next heading (setext headings recognised), for working at several places of a text.

### Colophon's Source pane for excerpts
Not built. The full design (Source | Draft | Render, records, keys, settings) is in [citations.md](citations.md). Two
Colophon facts: at about 1440 pt wide three panes do not fit at the present least widths, so Source and Render share the
side slot; the PDF sidebar's keys are Preview's (Opt-Cmd-2 thumbnails, Opt-Cmd-3 contents), and the Excerpts mode takes
Opt-Cmd-4. The split must stay in place: today the editor window swaps its content view for a split view when the preview
is shown and swaps back.

### Source jump
Not built (later, and only if it can be made understandable). A click in the render opens the source line. The LaTeX
engines write SyncTeX; Typst's `typst-ide` crate has `jump_from_click` and `jump_from_cursor` (the `typst` CLI has no jump
command, so it needs tinymist or a helper that links the crate); HTML has Pandoc's `sourcepos` for the commonmark and gfm
readers; other engines have nothing, so pdfmd would need its own block map. PDFKit gives the click position on the Mac;
pdf.js would in a page.

### Language runners
Not built. Running R and Python from the editor: a settings-table extension of command and mode per extension (one-shot
`Rscript` or `python3`, or a file sent to a live session), after a terminal window, which is the expensive part. Plugins
only if the table is not enough.
- One shot: run in the file's folder in a login shell, show the output, open the plots or PDF it writes.
- Live session: a process on a pseudo-terminal keeps the workspace (R: `source("x.R", chdir=TRUE)`; Python:
  `runpy.run_path(path, run_name="__main__")` or IPython's `%run`, NOT `import`, which caches and skips the main guard),
  with a PNG plot device for previews.

### Equation popup
Not built.
- It calls `pdfmd --crop` when it can; its own AppKit crop stays as the fallback.
- Suggested: a self-test that compares the two crop boxes.
- A non-activating popup: showing it may lift every editor window (not observed by hand).
- A login launch with `popMenuBar` on is meant to open no untitled window (built: setting `popNoStartWindow`, or the
  login-item event); only a real login shows whether it does.
- Two apps can register one global shortcut and macOS reports no clash.

### Optional Chromium window
Not decided. For platforms without a native shell: the cheapest form downloads nothing (an installed Chrome, Edge or
Chromium with `--app=http://127.0.0.1:PORT`); a downloaded Chromium (about 150 to 300 MB, `--install chromium`) only when
none is installed; a setting such as `auto | native | chromium | browser` with a `--setup` toggle. A `pdfmd-gui` persona
is a naming possibility.

### Web studio on three engines
Partly built. `scripts/page_selftest.py BROWSER` runs the page's self-test in Firefox, Chrome, Edge or Safari over WebDriver,
against a real `pdfmd --serve`, and takes pictures; the job `page` of `test.yml` does it on Linux, Windows and macOS (not
gating). Left: judge layout and look in each engine by the pictures (D160).

### Convert view
Not built (decided: our own view, postponed with the Colophon work, N140). A "Convert" view in the web UI and Colophon,
modelled on the layout of pandoc.org's browser app but on the INSTALLED Pandoc through pdfmd's routes:
- a file list from several folders (drop or pick), paste text, From and To from the extensions, an output name, output
  beside each source or into one folder, extra files and folders for pictures and includes;
- option tabs (general, headings, media, citations, math, code, format-specific, template, metadata, filters, wrapping)
  mapped onto pdfmd's settings, each a `--setup` row, so the CLI and config get the same knobs;
- pdfmd's own features too, not only bare Pandoc options; PDF to Markdown through batchocr where installed; with no Pandoc
  it offers `--install core` or `core:tex`.
Rejected: vendoring pandoc.wasm and its app (GPL code in a permissive project, tens of MB in the wheel, a second Pandoc
to track, no batchocr or LaTeX routes). pandoc.wasm may come later as a compatibility path, fetched only when asked.

### Opening a Word file as a project
Not built; the core is agreed (2026-11-18). `pdfmd --import x.docx` makes a folder with `x.md`, `media/`, the comments
and tracked changes, and the original kept as the reference document; the preview is the DOCX build through LibreOffice.
Text boxes and floating shapes come later, perhaps drawn by LibreOffice and cropped to a PDF picture (lossy, but they
survive).
Until then the studio says that a Word file is no text (3.35.211; before, "Convert to UTF-8" destroyed it). Such a file has a card of its own with Open in Its Own App (Colophon 0.5.103; the Mac opens documents, pictures, sound and fonts, and only shows in the Finder what could be a program; the Windows shell needs `openFiles`). Next: Show as PDF (LibreOffice makes it).

### Pasting pictures and files
Not built; agreed (2026-11-18, the folder and the name on 2026-12-26).
- A paste writes `images/notes-1.png` beside the text and puts in `![](images/notes-1.png)`, which every program reads. Both are settings: the folder (`images`) and the
  name (`{document}-{number}`; a pattern with the time gives names like Obsidian's).
- In a folder that is an Obsidian vault: Obsidian's own attachment folder and `![[...]]`. With its settings untouched Obsidian writes
  `![[Pasted image 20260718230326.png]]` and puts the file into the vault's top folder; pdfmd builds that form too, most other programs show it as plain text.
- The same picture pasted twice gives two files, so that editing one leaves the other place as it was. On a Mac's disk the second is a clone, which takes no room until one of
  them is changed; the history keeps both as one. Using the first file again is a setting.
- By default a paste writes an attachment file. The inline form is a reference-style data URI: `![cap][img1]` in the
  text and `[img1]: data:...` with its attributes at the end of the file.
- Compression only when asked, for SVG, BMP and TIFF; SVG stays readable by default. BMP and TIFF become PNG on paste.
  Compressed SVG needs a pdfmd-only marker that is expanded before Pandoc.
- The paste mode is a key of its own (for example `paste: file | inline`), set in Colophon's settings and per document.
- Not Ctrl+V, which is taken on the Mac.

### MDZip bundle
The design of `.mdz`, a whole project in one file, is in [mdz.md](mdz.md): what MDZip's specification asks for, how a project is stored, saving back, files from somebody else, the
order of the work and the questions that are open.

### File icons and CotEditor compatibility
Partly built (Colophon 0.5.108, `.bak` in 0.5.110, `.qmd` in 0.5.111, six more in 0.5.112, `template` in 0.5.113): a mark of its own for each type of file, on the Mac. Twenty-eight drawings, final (the author, 26 December 2026); `gui/mac/Resources/filetypes/` holds them (`.icns`, and
the SVGs they come from, one for 64 pixels and up and one below), `scripts/build_file_icons.py` makes the SVGs.
- The rule: the sheet behind says what the file is for, the mark on the page what one sees in it. Blue: one writes it (md, tex, typ, qmd, whose lower half is the code that runs, and txt). Teal: data and pictures (bib, csv, tsv, json, svg). Rose: settings and
  styles (yaml, csl, lua, sty, cls, css, and `template` for `.latex`, `.typst` and `.html5`, the templates of Pandoc). Red: the result (pdf, html). None for js, which pdfmd has no use for, nor for png or jpg, where Finder shows the picture itself. Teal and rose: holds everything (mdz, hst). The pile itself: pdfmd's own (kit, and `.kitz` with a mark for template, engine, code, theme,
  app). The sheets turn in equal steps of 6.5 degrees. Turned down: a clock, a block, a nut, a zip, a paper band, a box, a book, a page red all over, a "PDF" label. `calc` waits for its own.
- Grey sheets behind the page mean an old copy: `bak` for any `.bak` (an arrow that goes back), and one for each type (`bak-md`, `bak-tex` ...), which the script makes from the normal icon.
  Finder reads the last ending only (measured: `.tar.gz` is a `.gz` to it), so today every backup shows `bak`; the others need the thumbnail extension below, and are here as SVG only.
- Finder takes the icon from the entry of the type in `gui/mac/Resources/Info.plist`, and only for a type whose default app is Colophon. All but `.hst` and `.kit`, which are ours, stay
  "Alternate", so nothing is taken over. A kit's file is mostly named `.kit` alone, hidden and without an ending, so it has no icon; `NAME.kit` has.
- Measured: an entry with system names (`LSItemContentTypes`) and endings (`CFBundleTypeExtensions`) has its endings ignored. So yaml, csl, qmd, hst and bak were never claimed before 0.5.108;
  tex, typ and bib only as plain text, by the names that TeXShop gives them. Each entry now has one of the two. macOS offers no app that lies in a temporary folder: a trial copy goes elsewhere.
- Not claimed: `.mdz` and `.kitz`, until Colophon opens them. Finder gives all files of a type one icon, so a mark for each kind of `.kitz`, and
  for a backup of each type, needs a thumbnail extension that reads its `kind` or the ending before `.bak`.
- Not built: the same icons on Windows (`.ico` files and the installer's file types).
- The file list has outline marks of its own, on the Mac and in the page (Colophon 0.5.114), since the coloured sheets stand out too much there. The setting `fileIcons` has four looks: `colour` (default, each mark
  in the soft colour of its group), `plain` (in the list's grey), `page` (small, on a sheet) and `simple` (the few icons it had before). `gui/web/fileicons.json` holds the drawings, the endings and the colours
  for both; `color.fileText`, `color.fileData`, `color.fileStyle` and `color.fileResult` replace the colours (Settings, Colours). A file is known by its last ending, not by the server's `kind`; folders, raster
  pictures and every other type keep the icon they had. On the Mac a row selected in a strong colour gives its mark the colour of the text; in the page a grey mark takes the text's colour on the selected row.
- CotEditor compatibility, two directions: publish our syntaxes as `.cotsyntax` files that users install (support for
  user-installed syntaxes not verified), or let Colophon read `.cotsyntax` bundles. A pull request for a niche type is
  unlikely to be taken upstream. Decide after syntax highlighting settles.
- macOS 26 takes app icons from an asset catalogue (`Assets.car`, `CFBundleIconName`); making one needs `actool`, which
  only a full Xcode has. The bundle has an `.icns` only.
- A trap already met: a bare Stage Manager tile was a stale system icon cache keyed by the bundle id
  (`/Library/Caches/com.apple.iconservices.store`, cleared with sudo), not a bug of the app.

### Encodings and line endings
Partly built: the pickers in the status bar ("Typing like CotEditor").
- Not built: finding out by itself which encoding a file is in, from a list of candidates, and remembering it per file.
- A file with mixed endings says so in the status bar only; CotEditor warns when it opens one.

### Robustness ideas, not decided
- Move the logic into a Swift package with an XCTest target (today one executable target, tests inside the binary).
- A crash trail: `os.Logger` to a file and an uncaught-exception log.
- A word count for reports with a word limit that leaves out front matter, comments and code.
- Should the studio's starting page work before the server answers? Editing could (the app reads the file and queues the
  saves); the file list, saves, renders and builds need the server; the risk is two writers on one file. Time the login
  shell's server start first.

### Windows shell: what is left
Partly verified by hand (the settings panel, search, printing and marks in a PDF, selecting text; 26 December 2026). Left to try on screen: open a folder, edit, save, the
close prompt, another program's changes, light and dark, a non-Latin layout. `gui-win.yml` has never run on GitHub: it can be started by hand only once it is on `main`.

### Untested edge cases in the Swift code
Not verified. Touching selection ranges in LF-only text, a failed preview-cache removal that is never retried, editing
with lone CRs, the handover between editor and studio, and the discovery and callback paths (D255).

### Known faults
Read from the code; not run unless said.
- Live view (seen on Windows, 26 December 2026): a picture wider than the pane is shown at full size, so the whole view scrolls sideways. With a file in front that is no text, the view
  goes on showing the last text, even when its tab is closed.
- One huge line: an 8 MB single line costs about 1 s per layout and per typed character in both text engines (measured;
  a framework limit), and `highlightMaxMB` is 0, so colouring has no size limit.
- Left on purpose for now (26 December 2026): the file's date and size are asked for on the main thread in several places, so a dead share would
  still hold the window, and the change sits in the code that keeps unsaved text safe. The editor reads the whole file on the main thread at every change notification, and the status bar asks the disk for
  the file's size at every refresh (a wait on a stalled share or a cloud file that is not downloaded).
- Every live render repeats pdfmd's metadata discovery (and the main-file ranking when no path is sent); cache it for a
  burst of requests.
- The line-number column of the Mac editor looks wider than CotEditor's: measure gutter, digit size and text start on the
  same file and font (today at least 3 digits, `lineNumberMinDigits`, and `lineNumberPadding` 8 on each side).
- The dark background looks about 10 grey levels lighter than CotEditor's (unexplained).

### Test cases from CotEditor's history
For features Colophon does not have yet (or has only from AppKit), these are the places where CotEditor had bugs:
- Syntax rules, outline, highlighting: zero-length matches at the end of the text, empty delimiters hanging the
  highlighter, misalignment after edits near a final line ending, input-method edits.
- Encodings: conversion crashes on combining marks and decomposed Hangul, BOM, reinterpret against convert.
- Line endings: Redo and Replace All changing endings outside the match, sorting that inserts blank lines in CRLF, copy
  always giving LF.
- Find and replace: whole word with symbols, `\R` across CRLF (a crash), combining marks (a crash or an endless loop),
  Replace All on Unicode-equivalent strings, Find All on very long lines.
- Indent, bracket pairing, comment toggle, sort, line commands, multiple cursors: undo range registration (undo of an edit
  that shortened the text crashed or froze), forward delete at the end, Control-T with emoji.
- Hanging indent, invisibles, current-line highlight, split editor, zoom, scroll-position restore.
- Printing, scripting, file browser and inspector, settings, themes and key bindings.

### Checks by hand
Everything here needs a real window. On 26 December 2026 the PDF window, the Settings window, the menus, Insert, a build, the live view and the studio were
clicked through (0.5.85); not seen in a window: 0.5.87 and later, the first-time line, an export, dark mode, merging, Print PDF… from a text. None of the lines below is ticked. Work on scratch copies, restore any permission changed, say which
build was tried. They are run with computer use when the author says. Nothing has to be installed for them: a copy of
`build.noindex/Colophon.app` with a bundle id of its own (signed again after the change) runs from any folder and keeps
its settings apart from the real ones. Add a line here whenever a batch leaves a hand check.
- Side by side on a real screen: the same file in Colophon and CotEditor at one window size, a picture of each state, and
  the PDF window beside Skim; with it the
  Settings tabs. (The gutter lines up in a real window, seen on 2026-12-24 with 0.4.25. The status bar's wrong colour after
  a switch of the appearance is found and fixed in 0.4.27, checked off screen.)
- The autosave and the conflict question with real typing. (Two spaces became ". " on a real screen; the app turns that off for
  itself since 0.5.8. Automatic text completion is left at the system's default, on.)
- `pdfmd --editor` pointed at the app's program: it should wait until the app's windows close (never tried).
- Cmd-Q with an unsaved Studio tab: Save, Don't Save, Cancel; Cancel keeps the app, Save writes the file. `--smoke-web`
  (it shows a window) covers the quit checks.
- A page that does not answer blocks quit: see how long and what the user sees.
- Studio: a reload with an unsaved tab must ask (and a `#anchor` link must not); a background tab changed on disk shows
  the new text when opened, and saving does not bring the old text back; a link to another project file opens it in a tab.
- Editor to Studio handover: edit while Studio is starting; the editor stays open with the edits.
- Editor: change lines of an open file with another program: marks, cards, Put Back, undo; the same lines in both: Use This,
  Keep Mine, closing asks. Delete the file: the strip says so, nothing writes it by itself, closing asks. `chmod 000` it: the
  text stays. A non-UTF-8 file opens read-only with a note.
- Popup: change the preamble file on disk, `chmod 000` it and edit in the pane: the write is refused and the file is
  unchanged. An outside change offers Keep Mine and Load from Disk, and both do what they say. Showing the popup must not
  lift the editor windows. A login launch opens no untitled window (needs a real login; only with the author's OK).
- The save panel of a new document proposes `Untitled.md` with only `Untitled` selected, and Save As of an existing
  `x.hst` or `x.tex` does not force `.txt` or `.md`.
- Windows of the editor (a second one steps aside since 0.5.5, seen on a real screen): a reload keeps
  the scroll place, not only the caret; no tofu after emoji tag sequences when a setting changes; Command-Down reaches the
  bottom (non-contiguous layout is on for every size in TextKit 1; CotEditor turns it on above 5 MB only, cascades its
  windows by hand and saves their place on a move).
- The result pane on a small screen (the window grows only to the right, and the pane was far narrower than
  `studioPaneWidth`: 324 pt of 520 in one measurement).
- Two plain-text windows as full-screen tiles: minimise or close the left one; the right one must not be left in a broken
  space (CotEditor has a bug there).
- Colours on screen after `--smoke` on a 1 MB file (two colour checks once failed locally).
- Run `gui.yml` from `main` once.

### Bounded ranking input
Not built. Choosing the main file reads each candidate whole. Stream or bound that read, as long as ranking and the
detection of assembled documents keep giving the same answers.

## 7. The three GUI plans that overlap
Colophon (this file), irspec's `irspec gui` (decided: the SAME pattern, Python serving a local web UI with thin native
shells, Swift on the Mac and .NET on Windows, a Python backend for analysis) and nulabreport's "spectroscopy package with
a GUI". Whether they share one server and UI codebase is open (repos.md).

## 8. Decisions pending
1. The NAME. PyPI `colophon` and `pdfmd` are taken (a PEP 541 claim needs 12 months of inactivity: check again on or after
   2027-04-10). The generic candidates offered earlier were rejected (D207 #24); the author thinks of names like "pdfmd
   Studio"; it must be original and checked on GitHub and PyPI. The distribution name need not equal the command.
   Recommendation: choose before writing the docs wiki.
2. The GUI default. Settled by the redesign: the page is the base, the native windows are optional; a source build now, a notarised cask later. An agent or
   CLI-only preset carries no GUI ([container.md](container.md), "GUI kits").
3. Settled (3.35.104): the page belongs to Colophon and lives in `gui/web`, the server `lib/pdfmd_serve` is core; both ship
   in the wheel.
4. Do the three GUI plans share a server and UI codebase (section 7)?
5. Is a project a plain folder with no database, shared with git, with no real-time collaboration or comments, and do
   the docs say so? (Proposed: yes to all; the server already treats a folder as the project.)

## 9. Rules not to re-ask
Never launch a window while the author types; off-screen renders for pictures; self-tests never write the real settings;
every new setting is a table row, so the shell and the Settings window cannot drift; the native side owns every shortcut;
panels, not overlays; the author's reports and similar report projects are never touched by tests.

## 10. Documentation coverage
gui/mac/README.md (Mac app), gui/win/README.md (Windows shell) and gui/web/README.md (page and API) are the GUI
manuals; the main README mentions Colophon only briefly.
