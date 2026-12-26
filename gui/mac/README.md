# Colophon (alpha, `gui/mac/`)

**Colophon, the pdfmd workbench** (named on 2026-11-04; a colophon is the note at the end of a book about how it was made): a native macOS
text editor for Markdown and other plain-text sources, and a PDF viewer, the first piece of the planned pdfmd GUI. Its executable, the
SwiftPM target and the bundle id keep the older name `pdfmdedit` (so settings, file associations and window positions stay).
The About box names the pdfmd it works with: the newest one the login shell knows (the terminal's alias and every `pdfmd` on its PATH)
unless the setting `pdfmdCommand` names one. Discovery reads the marked portion of the
login shell’s output, including the alias’s original quoting. About reports a newer
Colophon when the selected pdfmd launches from a checkout with a readable app
version in its sources.
It is a separate program in this repository, written in Swift with AppKit; **nothing in it ships in the PyPI
package** (`pip install pdfmd-cli` is unchanged), and it contains no pdfmd logic. Needs only the Command Line
Tools (no Xcode), macOS 13 or newer.

Goal of this alpha: typing, pasting and scrolling that stay instant on very large files, to decide whether the
GUI is worth pursuing. The same app opens PDFs in a viewer window of their own, builds the document with ⌘↩ and has a preview
pane beside the text (all below). There is no Quick Look extension yet.

## Build and try

    cd gui/mac
    ./build.sh              # swift build + build.noindex/Colophon.app (ad-hoc signed); nothing is launched
    ./build.sh --install    # also copies the app to ~/Applications
    build.noindex/Colophon.app/Contents/MacOS/pdfmdedit FILE.md   # blocks until its windows are closed

`pdfmd --editor` should be able to point at that last command (the process lives until its windows close);
this is **not tested yet** in this alpha.

## What it does

- Opens any file (the Open panel is not limited to known types) as UTF-8; a file that is not UTF-8 (Latin-1, UTF-16, Shift-JIS) is
  shown read-only, read as UTF-16 when it starts as such a file does, else as Latin-1, with a message and "read-only" in the status bar. A click there reads it
  in another encoding or converts it to UTF-8; it is not saved otherwise. A UTF-8 BOM survives saving and reverting. Opening a symlink opens
  its target, and a save keeps the link. Both text engines treat CRLF as one unit for
  navigation, selection and edits; Return and pasted lines get the line ends the file has. A reload of a file changed on disk that fails says why. Tested without a window: real saves of `.tex`, `.hst`,
  `.yaml.bak` and a file without extension; a Latin-1 and a UTF-16 file refused. It is an `NSDocument` app, so autosave in place, versions, Revert, and Open Recent
  come with it, but those were **not exercised** by a person yet.
- Colours Markdown (headings, lists, quotes, emphasis, links, code spans and fences, `$math$`, comments) and a
  YAML front matter. The colours cover the visible lines plus a margin and are kept out of the text storage,
  so colouring never delays a key press.
- A status bar like CotEditor's (Lines, Characters, Words, Location, Line, Column, in brackets how many are selected; file size, encoding, line ending), every element a setting. A character is what one sees as one, a word a run without a space that has a letter or a digit (`Counts.swift`). A click on the line opens Go to Line, one on the line ending a menu that gives all lines another one. The encoding's menu adds or removes a BOM; a file that is not UTF-8 is read-only, and the menu reads it in another encoding (setting `encodings`) or converts it to UTF-8. The
  counts of a big text are made in slices between key presses (a 50 MB file: nothing waits), the caret's line from an anchor that
  typing does not invalidate. "Characters" counts UTF-16 units (an emoji is two); the encoding and line ending are shown, not yet
  changeable.
- Every line has the same height, 1.3 times the font's own, with the letters in its middle (setting `lineHeight`; 0 = as high as its letters).
- Tab puts in spaces up to the next stop (`tabWidth` 4, `tabSpaces`; Option-Tab: a tab character), or moves the selected lines; Shift-Tab, Shift Right (⌘]) and Shift Left (⌘[)
  move them too; Backspace among the spaces that start a line goes back one stop; Return starts the new line as far in as the old one. The page has the same keys (Ctrl+] and Ctrl+[).
- Go to Line (⌘L): a line's number, `120:5` for its fifth character, `-1` for the last line.
- A long line that is wrapped goes on as far in as it starts, by at most half the width (`wrapIndent`, per cent; 0 = at the left edge). Not with the older text engine.
- Line numbers in the margin (View > Hide/Show Line Numbers, ⌥⌘N; setting `lineNumbers`): only the visible lines are numbered, a wrapped line once,
  the caret's line at full strength. The number of the first visible line is counted from an anchor kept between draws, so
  scrolling and typing never count from the top again. CRLF and stray CR each advance
  the ruler by one line. Width, size, opacity, padding, a line beside them and
  their colour are settings (`lineNumber*`, `color.lineNumbers`). A press on a number selects its line, a
  drag goes on over the lines, a press with Shift takes the selection on to that line.
- The bracket beside the caret and its partner are marked, and so are the other places of a selected word on the screen (settings `markBrackets`,
  `markSameWords`, `pairMarkOpacity`, `bracketScanChars`).

- A PDF viewer (0.2.0), opened by File > Open, by `pdfmdedit FILE.pdf` and by Open With (the app is only an "Alternate" handler of
  PDFs, so Preview keeps its place): PDFKit, pages one below the other (View > Page Layout has four more: one beside the other, one at a time, two side by side with and without scrolling), a sidebar (⌥⌘T shows or hides it) with the page thumbnails (⌥⌘2) or the table of contents (⌥⌘3, the PDF's outline as a tree that follows the page being read; a segmented control at its top does the same), a divider that is easy to catch (`pdfDividerGrabPt`), that resizes the thumbnails with it and that a double click (or View > Reset Sidebar Width) sets back to the default width, a file that changes on disk is shown again by itself (View > Reload Automatically turns that off: the window then says "file changed" and View > Reload, ⌘R, does it), zoom (⌘= ⌘- ⌘0, ⌘9 fit page,
  ⌥⌘9 fit width), Go to Page (⌥⌘G), Back and Forward after a link (⌘[ and ⌘]), Print PDF… (⌘P; in a text's window it prints the PDF of the last build), Find (⌘F, ⌘G, ⇧⌘G; Enter in the field runs the search, Enter again goes to the next match;
  matches are marked in the pages), the page and zoom in the window's subtitle. **A changed file is shown again by itself**
  (a build, a copy, an atomic replacement): after the file has stayed unchanged for `pdfReloadDebounceMs`, and only when it ends
  with `%%EOF` (a half-written file is skipped and looked at again), on the same page, at the same place and zoom; the old pages stay
  on screen (a second PDFView, a second thumbnail view) until the new ones have drawn themselves, because a PDFView that is given
  a new document blinks. Read-only: no notes yet (marker, pen, eraser, text blocks are the next step). Settings: the PDF tab.

- **The equation popup** (0.2.12; it was the separate app eqpop, absorbed): a floating window that renders a LaTeX snippet (display or
  inline math, chemistry with `mhchem`, text) or a Markdown snippet (through pdfmd) to a tightly cropped vector PDF, shows it, and
  copies it as PDF and PNG with ⌘↩ (or drag it out, or Save as PDF, PNG or SVG). Window > Equation Popup (⌥⌘E) opens it. The preamble
  is a plain file (`~/Library/Application Support/pdfmdedit/popup/preamble.tex`, copied once from eqpop's folder if there is one, never
  overwritten; the pane saves it as it is typed, and asks first when another program changed it since the pane read it); a failed run shows a table of every error (double-click jumps to the line) and a Log. `pdflatex` renders from a cached,
  compiled preamble. With the setting **`popMenuBar`** on, Colophon keeps running in the menu bar (an `f(x)` icon, a global shortcut,
  `popHotkey`, ⌥⇧T by default; **quit a still-running eqpop first**: it holds the same shortcut, and macOS lets both apps register it, so neither tells you about the clash) and stays alive when its last window is closed; with
  it off, which is the default, there is no icon and no shortcut. Every choice is a setting on the Popup tab (and so a
  `colophon settings set` away), including the delays, time limits and the crop numbers that eqpop had written into its code.
  `colophon eq SNIPPET OUT.pdf [--inline|--text] [--engine E] [--png F] [--svg F]` renders without a window.

- **Tabs** (0.2.15): File > New Tab (⌘T) opens a new empty document as a tab of the window you are in; ⌘N is still a new window and nothing becomes a tab by itself
  (macOS's "Prefer tabs when opening documents" still applies). The Window menu has Show Tab Bar, Merge All Windows, Move Tab to New Window and the tab switchers. Command-1 to command-8 select tab 1 to 8 (Window > Select Tab; in the web studio window, the page's tabs). Command-9 is one menu item that changes its name with the window: Zoom to Fit in a PDF window, Last Tab in the others (AppKit gives a key to the first item that has it and does nothing when that one is off, so two items could not share it). Control-command-S (Window > Switch to Studio / Switch to Plain Text; the key is the setting `keySwitchMode`, General) REPLACES the window: an editor with a saved file is saved and becomes the studio of its project (the folder of the file, the folder above it for a file of `parts/`). The editor closes only after the Studio page confirms it opened that file; an unsaved new file hands its text over as a new tab of the studio's project (its window closes once the studio has the text, and stays open, unsaved, when something was typed in it meanwhile); from the studio the page saves its file, which opens in an editor window while the studio closes. A new document is called `Untitled` and saved as `Untitled.md` (the save panel selects the name, not the extension); both are settings (Editor: `newFileName`, `newFileExtension`). An editor window also follows a file that another program rewrites (`reloadOnDiskChange`), edited or not: see "Changes made by another program".
  Sidebar and result belong to the window: a tab that comes to the front, or a new one, shows what the tab before it showed, equally wide.
  The watcher compares the file with the bytes the editor last read or successfully saved. An in-place autosave or a timestamp-only touch keeps any newer edits.
- **Changes made by another program** (`Merge.swift`, `OutsideChanges.swift`, `ChangeCard.swift`): the file's new text is merged with the window's, line by line, against the text as it was
  last read or saved. Lines that only the file changed are taken, as one undo step, and marked at their left edge; a click on the mark opens the old lines under them, with Put Back
  and Keep. Lines that only you changed stay. Where both changed the same lines, yours stay in the text and the other ones stand under them with Use This and Keep Mine; until you
  choose, the document is not saved by itself, Save writes your lines, and closing or quitting asks. The caret and the place on the screen stay. Edit > Next Change from Outside, Keep
  All and Put All Back do the same from the menu and from the count in the status bar. When more than `outsideWholeFilePercent` (60) of the lines changed, no line is marked: the
  strip says so and offers Compare and Put Back until something is typed. Undo never takes a place that waits for your choice. A save that finds a line that both changed writes nothing and shows the two versions first. `outsideMarks` 0 takes the lines without a mark; `outsideMarkOpacity`, `outsideCardLines`, `color.outside` and `color.bothChanged`
  ("#RRGGBB", or "#LIGHT,#DARK") change the look. Every save compares the file first and merges what it finds. A file that is gone (deleted, or
  renamed by a program that the system does not hear of) is not written again by itself: the strip says so and offers Write It Again, Save does that too, and closing or quitting asks. Only a file that is no UTF-8 text any more still asks, when the window has
  changes: keep them, or load the file.
- **Web studio window** (File ▸ Open Folder in Studio…, ⇧⌘O; Window ▸ Switch to Studio; File ▸ New Studio Demo Window, ⇧⌘N, and `--web` at launch run the demo on fixtures): the page of `../web/` (the Overleaf-like window, behind two contracts: data and editor; see `../web/README.md`) in a WKWebView. The page's one row at the top is the window's title bar. For a folder the app starts `pdfmd --serve FOLDER` (the pdfmd that builds use, found the same way; `studioServerTimeout` is how long it waits) and loads the page from it, so the studio works on the real files through pdfmd's JSON core; a text that has no place yet opens there too (Window ▸ Switch to Studio on an unsaved window): `pdfmd --serve-new` keeps it in a folder of its own, the first ⌘S asks where it belongs, and the same window goes on in that folder (`Web/Unsaved.swift`; the open ones are remembered, so a crash loses none); closing the window or quitting stops the server, and a server whose app crashed stops by itself (the app passes its own process id as `PDFMD_SERVE_PARENT`, which pdfmd 3.33.185 and newer watch). The page's own preferences (layout, render mode) are kept per address, and the port changes every time, so they start fresh. The Mac owns the menu bar, which has the studio's own commands too while its window is in front (Insert, Format, the layouts), so the page shows no menus of its own here: ⌘R reads the open files and the result again (the page itself is not reloaded), ⌘↩ builds, ⌘T makes a new tab of the project, ⌘S saves by the page's logic, ⇧⌘F searches, ⌘W closes the window and asks first when something is unsaved, and so does quitting (Save writes every tab with changes, Don't Save, Cancel; a save that is refused keeps the app open); the title and the unsaved dot follow the page. A link in the live view to a file of the project opens that file in a tab (tried beside the file the page is on, then from the folder's top); the window never leaves the page by a link, and a script that would leave it asks first while something is unsaved. `--smoke-web` tests it in real WebKit (a real folder through `pdfmd --serve`, and the page's own self-test), `--web-screenshot PATH [--dark]` draws it to a PNG without showing a window.
  The folder picker accepts any folder. An empty project offers to create its first
  Markdown file. If pdfmd’s ranking leaves a tie, choose the main file for this
  Studio server session.
  Studio accepts server announcements over HTTP on loopback only. If the server
  exits after readiness, the window allows `studioRestartLimit` restarts (default 1)
  in a rolling `studioRestartWindowSeconds` window (default 60 seconds). Open
  tabs and their unsaved edits carry over when the replacement page is ready.
  A studio window that closes, and an app that quits, lets the page save first and waits
  `studioSaveTimeout` (15 seconds) for it; it asks only about what is left.
  Each login-shell tool discovery or version check has a separate
  `toolDiscoveryTimeout` (default 8 seconds).
  The old page stays available if recovery fails. Studio saves preserve mixed LF and CRLF
  separators. Inserted lines use the nearest existing separator. Colophon checks use
  isolated settings. The Web Studio preview uses the build’s title, author and date
  precedence. A document without a title starts directly with its body. Studio checks
  for outside edits in the background. A changed dirty tab
  offers Keep Mine or Load from Disk.
- **Export As** (0.2.14): File > Export As writes the document in another format through pdfmd: **Markdown (standalone)** (`--merge`: the parts, the
  metadata, the preamble, the pictures in one file that builds anywhere), **PDF** (Auto, or an engine: LaTeX > lualatex, xelatex, pdflatex, latexmk,
  tectonic; Typst; HTML > WeasyPrint, wkhtmltopdf, Paged.js, Prince, Chrome, Chromium, Edge, Brave; Others > LibreOffice, Calibre, ConTeXt,
  groff, the built-in inkmd, md2pdf), **Word**, **HTML**, **Cropped** (PDF, SVG, PNG: every page cut to its ink), and **Others** (documents, slides, e-books, web, plain text and Markdown, markup, XML and
  data, pictures: every format pdfmd writes). An engine that `pdfmd --check-dependencies` reports missing is greyed. The document is saved first (pdfmd
  needs its folder), a Save panel asks where, the window's subtitle says how it went, a failure opens the build log. Your "pdfmd options for a build"
  are used too, except a `-t` or `-o` of yours. An export never lands in the preview pane and never opens a viewer. `colophon export FILE FORMAT
  [--engine E] [-o OUT]` does the same without the window, `colophon export --list [--json]` shows the table (`lib/pdfmd_serve/formats.json`,
  the same file as the server's and the page's; the app carries a copy); setting `exportReveal` shows the new
  file in Finder.

## Source layout

`gui/mac/Sources/` is one SwiftPM target (`pdfmdedit`), grouped by area: `App/` (main, menus), `Editor/` (the editor window, its bar and panes in
`EditorFrame.swift`, colouring, line numbers, status bar), `PDF/` (the viewer), `Settings/` (the settings table, the Settings window, themes and palette),
`Pop/` (the equation popup), `Checks/` (the benchmark and the smoke tests).

## Settings

**The preview at the space bar.** Select a Markdown or YAML file in Finder and press the space bar: Markdown is shown as it will look, with a switch to its source in the editor's
colours; YAML is shown coloured. It works without pdfmd and Pandoc and shows headings, lists, tables, code, footnotes, everyday math, `\ce{}` and the metadata; what it cannot show (pictures,
TeX, grid tables, blocks that pdfmd fills in) is named. Settings > Space Bar has the first view, font, size, the window's size, background and more. It is an extension inside the app
(`Preview/`, built by `preview.sh`; the page is `../web/preview`). If another app's preview comes up for `.md` (Obsidian has one), turn that one off in System Settings, General, Login Items &
Extensions, Quick Look.

**The command line, `colophon`.** The app's own program started without a window; `build.sh --install` prints the one line that links it
into a folder on the PATH (`ln -s ~/Applications/Colophon.app/Contents/Resources/colophon ~/.local/bin/colophon`). In the manner of `quarto VERB`:
`colophon render ARGS` is `pdfmd ARGS`, `restore ARGS` is `pdfmd --restore ARGS`, `install WHAT` is `pdfmd --install WHAT`, `pandoc ARGS` is
the pandoc the preview uses (all hand the arguments over unchanged, in the terminal's own environment, and exit with the tool's status; the pdfmd is
the newest found, or the `pdfmdCommand` setting, remembered for `toolCacheSeconds` in a file so that a new process does not ask the shell
again); `check [--json]` lists the versions and places of Colophon, pdfmd, pandoc, the TeX engines and typst; `open [-w] FILE...` (also plain
`colophon FILE`); `help`, `version`. **Everything the Settings window sets can be set from here**, for scripts and for an agent that is told
"set my font to Courier": `colophon settings list [TAB|WORD] [--json]`, `get KEY`, `set KEY VALUE [KEY VALUE ...]` (all or nothing; values are
checked, a font or a theme is accepted in any case and stored by its real name, a wrong name suggests the right one), `reset KEY... | --all`, `fonts`,
`themes`. A running Colophon applies the change at once. `COLOPHON_DOMAIN` points the command at another settings domain (the tests).
All menu shortcuts are fixed in the code for now (65 rows in `App.swift`); user-set shortcuts and presets are planned.

**HTML files** (`.html`, `.htm`, `.xhtml`) open as the page, in a window of their own (WebKit), and are watched like a PDF: a rewritten file
is loaded again on the same place of the page, once (View > Reload Automatically, `htmlAutoReload`, turns that off: the window says "file
changed" and ⌘R loads it), with the old picture of the page kept on screen until the new one is there. The toolbar has zoom, Show Source
(⌥⌘U: the same file as text, in an editor window; an `.svg` file opens here too, drawn by WebKit, with scripts off) and a search field (⌘F, ⌘G, ⇧⌘G). A link to another file opens it in Colophon, a web link
in the browser. `htmlOpenAs` = 1 opens `.html` as text instead.

**The bar** has the button for the sidebar, the file's name with its folder under it (or what a build says), Insert (the plus), Build and the button for the result. Build names the
file it will make when the pointer rests on it, is Stop while a build runs, and its arrow opens Build the Whole Document, Show Build Log and
Export As.

**The sidebar** (the bar's left button, View > Sidebar, ⌥⌘S) lists the files of the document's folder and under them the headings of the text. The files
come from pdfmd (`pdfmd --serve`, one per folder, started when the first sidebar opens, ended with the last); without pdfmd it says so and the outline
works all the same. A click on a file goes to its tab or opens one, a click on a heading goes there, and the heading the caret is under is marked. A
file has the mark of its type (`../web/fileicons.json`; setting `fileIcons`: `colour`, `plain`, `page` or `simple`; colours `color.fileText`, `color.fileData`, `color.fileStyle`, `color.fileResult`). The
settings `sidebarShown`, `sidebarWidth`, `sidebarFilesPercent` (and `studioPaneWidth` for the result) follow what you do; `sidebarMinWidth` and `outlineDelayMs` are yours to set.

**Insert and Format** (their menus, their keys, the bar's plus) work in the text as in the studio: bold, italic, code, links, citations, maths and comments go
around the selection and come off again; a table, a calculation, a div or a page break gets lines of its own; a list mark goes before every selected line.
The same command again at once takes out what it put in, and one Undo takes a command back.
A table's file from outside the project is copied beside the text, after a question. Link the Original (Not Recommended) in that question lets this document read the file
where it is (`pdfmd --trust-file FILE DOCUMENT`, 3.35.220 or newer); `pdfmd --untrust FILE` takes that back and `pdfmd --show-config` lists what is allowed.

**The result beside the text.** The bar's right button or View > Show Result (⌥⌘P) puts a pane beside the text of an editor window. A switch at its
top chooses *Live* or *PDF* (View > Result as Live View / PDF).

*Live* is the studio's live view (the page of `../web`, drawn by one `pdfmd --serve` per folder, which the sidebar shares and which ends with the last pane): the text in the window,
saved or not, drawn after the typing has paused (`studioPreviewDelayMs`; about 0.2 s for a page, 1.2 s for 2,400 lines, only what changed is made again).
- What belongs together is marked on both sides: a selection marks its block in the view, the pointer over a block marks its lines in the text (`mirrorOpacity`, 0 = not), and a
  double click on a block puts the caret at its first line. While newer text waits to be drawn nothing is marked, because the lines are others.
- The text and the live view scroll together, whichever is moved (`studioFollow`; View > Scroll Together). A link to a file of the folder opens it in a tab, a web address opens in the browser.
- It takes the window's light or dark look. Scripts in the text do not run.
- It reads CommonMark with Pandoc's extensions, because only that reader knows the lines. Citations, `: caption` lines and `\cref` therefore stay as typed; a build has them.
- A text without a file, one that is neither Markdown nor CSV, and a Mac where pdfmd cannot start get pandoc's own page instead (`htmlPreviewArguments` adds pandoc words,
  `htmlPreviewCSS` a style sheet), which has the colours of the text's theme and follows by the fraction of its height. View > Reload tries pdfmd again.

*PDF* shows the last build: ⌘↩ builds, and while the pane is open the PDF appears in it instead of a window of its own. The line at the top says when the PDF is older than the text.

`startupWindow` = 1 (Settings > Result) opens every new editor window with the result. Each window's temporary files are removed when it closes, also while a page is being made.

**Build (⌘↩ in an editor window and in the studio).** File > Build saves the file (an untitled one asks where) and runs pdfmd on it: a file of
`parts/` alone, or, with Shift (⇧⌘↩, Build the Whole Document), all of the document it belongs to (`pdfmd --whole`, 3.35.105 or newer). It runs the newest pdfmd
that the login shell knows (or the `pdfmdCommand` setting), in the file's folder and in a login shell, so pandoc and the TeX tools are found
from a Dock launch too. The result is in the window's subtitle ("Building…", "Built a.pdf in 18.7 s", "Build failed"); a failure shows a strip under
the text with what went wrong in one sentence, Go to Line where pdfmd knows the line (also in another file, such as one of `parts/`) and Show Log
(View > Show Build Log, ⌥⌘R, also holds the output of the last build). A build that made its PDF with
another engine because the first one failed shows it too, in orange: the bad formula can stand in that PDF as raw code. It goes with the next build or its ✕. All of it comes from the record of
`pdfmd --json`; a pdfmd before 3.34.207 has none, and then the PDF is found from its `OK  a.md > a.pdf` line. An open
window of it is shown again once, otherwise it is opened (`buildOpensPDF`) and the keyboard stays in the editor. ⌘↩ during a build queues one
more build. When a `pdfmd --watch` is already rebuilding the file on every save (`pdfmd -w`, or the one `pdfmd --edit --editor` starts), ⌘↩ only saves
(`buildWhenWatched` builds anyway; ⇧⌘↩ always builds, because the watcher may be of a part). A build is stopped, with everything it started, after `buildTimeout` seconds.

**Reload (⌘R, in every window).** View > Reload shows again what is on disk: the text in an editor window (merged with
changes that are not saved, whatever `reloadOnDiskChange` says) and the preview beside it, a PDF or an HTML file in its window, the open files and
the result in the studio. It is needed only where the automatic reload is off, or to make a preview anew: windows follow the disk by themselves.

**The Settings window (⌘,)** has its pages in a list at the left: General, Editor, Colours, Shortcuts, Status Bar, Build, Result (the pane beside the text), PDF,
HTML, Space Bar and Equations (the popup). The search field over the list looks through all of them, by a setting's name, its sentence or its key. A setting that is a number
stands behind Advanced, except the size of the text, the line height and the tab width. The window keeps its size on every page and nothing in it moves when a control
appears. It is generated: the settings come from the tables in `Settings.swift`, `Shortcuts.swift` and `Palette.swift`, what the window says about them from `SettingsWords.swift`
(the command line keeps the table's own words), so it cannot drift from the shell. A change is stored at once and applied to the open windows (all but the text engine), and
every setting stays a `defaults write` command for scripts and agents. Restore Defaults clears one page's keys. A new setting needs a row in the table; without a sentence of its
own it takes the table's help, and `--smoke-prefs` fails when that still speaks in numbers ("1 = ..."). `--smoke-prefs FILE --png DIR` draws every page into pictures without showing a window.


Every number that changes behaviour is a setting (UserDefaults), none is a constant in the code:

    pdfmdedit --settings
    defaults write io.github.aliperdehan.pdfmdedit highlightMarginLines -int 300

They are app settings, not `pdfmd --setup` rows yet. `textKit` chooses the text engine (2 = system default,
1 = older); `wrapLines`, `fontSize`, `spellCheck`, the colouring delays and margin are the others.
⌘=, ⌘- and ⌘0 change the size of the text in one window by `fontSizeStep` points and leave `fontSize` as it is.

## Colours and themes

The studio's page draws its text in the same colours (Settings are the Mac's in this app; elsewhere the page's own Colours tab).
Themes are CotEditor's `.cottheme` files (plain JSON): the editor reads them as they are, so CotEditor's themes and any
theme made for it work here, in the colours CotEditor shows (it reads the numbers as calibrated RGB, not sRGB: `parseThemeHex`). `../web/themes/` holds copies of CotEditor's thirteen built-in themes (Apache 2.0, see
`NOTICE.txt` there); the editor also looks in `~/Library/Application Support/pdfmdedit/Themes`, in CotEditor's own
folder and in CotEditor.app, so nothing needs CotEditor installed. `pdfmdedit --themes` lists them.

    defaults write io.github.aliperdehan.pdfmdedit theme -string Dendrobates
    defaults write io.github.aliperdehan.pdfmdedit themeDark -string "Dendrobates (Dark)"

`theme` is used in a light appearance, `themeDark` in a dark one (default Anura and Anura (Dark)). A theme also sets the
text, background, caret and selection colours (`themeCanvas` = 0 keeps the system's), and the window around the text is dark
with a dark theme and light with a light one, whatever the system has (`themeWindow` = 0 leaves the window with the system).

A theme colours ten categories; the editor's colouring works in named ROLES, and each role takes the colour of one
category, listed by `pdfmdedit --settings` (the choice follows CotEditor's own Markdown and YAML syntaxes: headings
`types`, bold `commands`, list markers and quotes `keywords`, link text `values`, link targets `characters`, code
`strings`). **Math has no CotEditor colour; here it takes `numbers`.** Change one role without touching the theme:

    defaults write io.github.aliperdehan.pdfmdedit category.math -string text      # `text` = no colour for math
    defaults write io.github.aliperdehan.pdfmdedit color.heading -string "#3B5F99,#8AA9D6"

`"#RRGGBB"` alone is used in both appearances; a wrong value is ignored. Read at start-up. With no theme file found
the soft built-in colours are used. `--set key=value` on the command line applies to that run only.

`pdfmdedit --smoke-prefs FILE [--png DIR]` builds the window without showing it (asserted), drives every kind of control
through its action in a scratch settings domain and checks what was stored and what the open editor did. It captures
the numeric validation message without showing an alert and checks that the previous value is kept. `--png` also
draws each tab into DIR. Smoke checks and benchmarks print progress one line at a time, even through a pipe.

## Benchmark and smoke test (no window is ever shown: the smoke tests assert it)

    .build/release/pdfmdedit --bench --mb 50 --paste-mb 20 [--tk 1|2] [--no-highlight]
    build.noindex/Colophon.app/Contents/MacOS/pdfmdedit --smoke FILE.md [--set textKit=1]

`--bench` prints open, jump, typing, paste and scrolling times for a generated (or `--file`) document. "Paint"
means `cacheDisplay` into a bitmap; typing repaints the caret line only, like a screen refresh after a key press.
The numbers compare variants with each other and are not a measurement of any other editor. `--smoke` opens the
file through the real document path, edits and scrolls it and checks the bytes and that the colours stay on
screen; `--smoke-save DIR` saves several file kinds and checks that the editor keeps edits through an in-place
autosave, a timestamp-only touch and a failed reload; `--smoke-outside [--png DIR]` changes open files from outside, in both text engines (marks, cards, undo, saving at the same moment, closing); `--smoke-unsaved` takes a text without a place through its first save, closing, quitting and a crash, against a real `pdfmd --serve-new`; `--smoke-find ../../tests/fixtures/find-cases.json [DIR]` runs the find bar's cases and the bar itself; `--smoke-typing [--png DIR]` checks how the lines stand, in both text engines too. `--gen MB PATH` writes the
benchmark's document so that it can be opened by hand. `--menus [text|pdf|html|studio]` prints the menu bar of a kind of window as text, or of each (it is made from
`../web/commands.json`), so that two versions can be compared. `--smoke-build FILE.md [--real]` runs Build in an editor window against a stand-in for pdfmd (save first, a file name with quotes, the PDF found and shown once, a queued second build, the whole document, the strip of a failed build, and of one that another engine had to make, and its way to the line, the drawing of the strip and the status bar in both appearances, a timeout that kills the whole tree, a running `pdfmd --watch`); `--png DIR` saves those drawings; `--real` also builds with the installed pdfmd (run it under `env -i HOME=$HOME PATH=/usr/bin:/bin` to see what a Dock launch has). `--smoke-cli` runs the command line as a program on a scratch settings domain (settings list/get/set/reset and their checks, a running app told at once, render/restore/install/pandoc handing over unchanged, check). `--smoke-studio` drives the preview pane against the real pandoc (unsaved text, a burst of typing, math, a picture, an anchor, a script that must not run, an error, the PDF, following the scroll, the startup setting); `--live-studio FILE.md [FILE.pdf]` does it in a real window and saves screenshots (`PDFLIVE_SHOT=PREFIX`). `--smoke-syntax` runs `gui/web/syntax/cases.json` (the cases the Python test and the page run too) through the editor's own colouring pass. `--smoke-html` opens an HTML file through the real path and checks the load, the reload on the same place (once), the manual mode, find, zoom, anchors and Show Source. `--smoke-pdf FILE.pdf` (at least 3 pages) opens a copy of the PDF through the real
document path without a window and checks zoom and its limits, the same place after the file is rewritten in place, replaced atomically and
caught half-written, search, and the PDF settings; `--smoke-preview` checks the preview at the space bar without Finder (`--smoke-preview FILE --png DIR` draws a file); `--smoke-tabs` checks that ⌘T makes a tab and not a window; `--smoke-insert ../../tests/fixtures/insert-cases.json` runs the Insert and Format cases shared with the page and tries them in a window; `--smoke-sidebar ../../tests/fixtures/outline-cases.json` checks the outline and, against a real `pdfmd --serve`, the sidebar; `--smoke-merge ../../tests/fixtures/merge-cases.json` runs the cases of a file that another program changed, shared with the page; `--smoke-live ../../scripts/pdfmd` checks the live view against a real `pdfmd --serve` and pandoc (unsaved typing, the marks both ways, the double click, scrolling, links, the age of the PDF, a server that does not start); `--smoke-keys ../../tests/fixtures/shortcut-cases.json` checks your own shortcuts (the setting `shortcut.<id>`, by the cases that the page reads too); `--smoke-export` checks the Export As table and menu (every row reachable; every Pandoc writer offered or named with the reason it is not), the words of your own options that must not reach an export, an editor window exporting against a stand-in for pdfmd, and `colophon export` with the pdfmd that is installed; `--smoke-pop` checks the equation popup headless (the wrapper and error parser, the shortcut words, the settings, the copy from an eqpop folder, real pdflatex and pdfmd renders, the window built and never shown, the keys, a private pasteboard, `colophon eq` as a subprocess); `--pop-screenshot OUT.png [--source TEXT] [--appearance light|dark] [--below] [--preamble]` draws the popup **off screen** (use this, not a live window, to look at it). `--bench-pdf FILE.pdf` times PDFKit's open and a page rendered at 1x, 4x and 16x and
prints the resident memory. `--live-pdf FILE [thumb|scroll|zoom|hide|contents|all]` does what a hand does (thumbnail clicks, wheel flicks, zooms, the
sidebar toggle) in a real window that never takes focus and prints the page and the longest main-thread stall per step. With `PDFLIVE_SHOT=PATH` the `hide` step also saves a screenshot of the window (for what no view dump shows). `PDFMDEDIT_TRACE=1`
(environment) writes a timestamped trace of place changes, file-change notifications and main-thread stalls to `/tmp/pdfmdedit-trace.log`; start the
app with `open -n --env PDFMDEDIT_TRACE=1 -a "$PWD/build.noindex/Colophon.app" FILE`. A silent fall back from TextKit 2 to TextKit 1 is reported
on stderr and at the end of `--bench`.

## Known limits

- A code fence is closed by the next fence line of either kind (parity), not by a matching one.
- Inline colour rules work within one line. The colour pass runs on the main thread, bounded by the margin.
- Opening or pasting a very large text scans it once for fence lines (about half a second per 50 MB).
