# Design: Colophon as one app: Convert beside the text, single files, PDF tools, Android (draft 1, public-safe body)
True as of pdfmd 3.36.175 and Colophon 0.7.62 (2027-01-02, compared with the code after pull requests 54 to 80; not tried by a person on the Mac or on Windows).
Pictures, words and measures are the maintainer's; what counts for the code is here. "Decided" is the author's, "proposed" is not confirmed. Handed out for contributors since 2026-12-31 (issue 53): what section 4 marks with "issue 53". No other step begins without the author's word.

## 1. Current truth (one screen)
- The parts exist (editor, live view, Convert, PDF reader) and are hard to find from one another. Convert is reached by the File menu, the file list's right-click menu and, on Windows, the Explorer.
- The web toolbar, shortcuts and File menu leave out document builds and exports while a viewer is in front. The Windows window uses that menu. The Mac menu bar follows the main Studio window and removes the corresponding keys. A viewer takes the full work area until a text comes back to the front. A Word file offers Edit as Text, formats for saving and a way into Convert.
- On Windows a drop and Open With share a choice of reader, Studio or Convert. Several PDFs opened together go to the PDF table in Convert, other and mixed files to its list of files.
- Convert can start alone. A browser asks before adding a copy of one document to an ordinary folder. The server takes a name and bytes with `POST /api/outside?copy=1&name=NAME` and creates the first free name.
- On Windows a single file starts with the sidebar closed. Folder reveals its neighbours. Opening the folder itself still restores its own tabs. The window says that it opened one file with `single=1` in the page's address; `open` alone names the file that a project begins with, which the Mac's Studio uses.
- Results from files of the project lie beside the original. On Windows, Convert saves files from the desktop beside their originals by default. A browser downloads them and the Mac asks for the place.
- PDFs are merged, split and arranged on the PDF table in Convert, which the reader's page list opens too. pdfmd's `--merge` and `--split` are about Markdown files, so the PDF tools have other names in the code (`trays`).

## 2. Decided (2026-12-30 and 31)
- **Left is what one works on, right is how it looks.** The right side belongs to the file in front, and nothing on the screen acts on another file unseen.
- **Results go beside the original**, without a project too, under the next free name; Save To changes the place. A browser downloads, as today. This replaces the save panel in colophon.md, "Convert: files from outside the project".
- **Convert and the PDF tools also work alone:** drop a file, get the result, no project.
- **Edit as Text** makes a plain `.md` with its pictures in `media/` beside the Word file. No `.mdz` from a single Word file for now.
- **The PDF tools** stand in Convert, behind a button called PDF, and in the reader's page list.
- **Android** is a real app (APK) that reads Markdown with Colophon's own small reader. Pandoc comes later.
- All files as pages comes later, as the starting screen; a card on the file's name perhaps.
- Names have hyphens and no spaces; words in English first; no colour, word or number stands in the code; nothing costs money; nothing new needs `pdfmd_inkmd`.

## 3. Where the design does not fit the code yet
- **Fetching qpdf inside the installed Windows app** is built (3.36.184): `qpdf` now carries pinned Windows portable ZIPs (`qpdf/qpdf`, SHA-256 checked, no `pip` or `winget`) in `programs.json`, fetched into `TOOLS/qpdf/bin/` through `fetch_program("qpdf")`, `--install qpdf` and `POST /api/programs`. `managed_tool_directories()` adds `TOOLS/qpdf/bin` to `PATH`.
- **Page numbers on a PDF** can use `lib/pdfmd_pdffont/` (decoupled from `pdfmd_inkmd` in 3.36.182; `colophon.md`, "Standalone PDF reader").
- **Beside the original** needs the file's place, and the page never gets one. The app has to keep it with the file's id and do the writing. The server gets no address that takes a path.
- **The page of a Word file** cannot use `/api/build` as it is: builds run one at a time, and each result takes one of the kept places (`serve-results`). It needs a lane and a store of its own.
- **Edit as Text** and `pdfmd --import` (colophon.md, "Opening a Word file as a project") are two things: the first makes one text beside the file, the second a folder with comments and settings. Both stay.
- **The start** meets Colophon's first window (programs) and its Start Writing: one leads to the other, never two in a row.
- **Settings:** new ones (`drawOfficePages`, the store's size, the start, Save To) are rows of the page's schema until there is one table (colophon.md, "One settings schema and values file").

## 4. The way there
Handed out in issue 53, in lanes that do not wait for one another: "Actions follow the file in front", "Single files without a project" without the start, "Results beside the original", "Convert beside the text", both parts of the PDF tools
except saving pictures, and of "Left of the earlier designs" the colour picker with the box of options and the pens, and several texts into one file.
Kept: the start, the menu of the icon, fetching qpdf, a format's options, settings exported, the Kits page, all files as pages, Android.

Proposed order; the author changes it at will. The two faults have nothing to do with looks (issue 53 too): kits.md, "A bare address in a template's `\url`" and "A missing file that no TeX package has".

### Actions follow the file in front
Built, with the Convert tab beside Live and PDF. A build under way keeps its Stop, whatever file is in front.
- With a PDF, a picture or a Word file in front the right side closes, and Build, its key and Export As go, in the menus of both apps too. Save as `.mdz` and Save for Sharing mean the project and have to say so or go.
- A Word file gets Edit as Text, Save as PDF and More Formats. Edit as Text uses the format `markdown`: `md` writes each picture as a block of letters into the text. Undo of a saved preview takes back this run's unchanged pictures too, except those used by another saved preview.
- A PDF that a text made offers Open the Text.
- The server marks known unsupported formats as external and Word inputs as word. The list dims external files and any other binary identified on opening. Unknown suffixes can still contain text.
- The trial has no tests, a word of its own in the HTML and a list of endings in the script: a sketch, not a start for the code.

### Single files without a project
Built in the page and on Windows, without the start. On the Mac a file opens in its text window as before.
- A drop anywhere in the window opens one text, one PDF or one Word file. Several files go to Convert.
- Open With and a double click do the same. The window has no sidebar and never says "project"; the sidebar's button shows the folder.
- Proposed: a start with Write a Text, Read a PDF, Convert Files, Merge and Split PDFs, and what was opened lately. Its look is **to be asked**: the tidy rows were found too sparse on the tablet. Whoever only writes can switch it off.

### Results beside the original
Windows: built for the Files row of Convert, for selections the window receives from Explorer, the file picker or a drop of individual files. A browser and a folder dropped as a tree keep downloads. The Mac still has its save panel.
- Windows keeps the upload id with its original path. It asks for the result by both ids, never a destination path. The page sees the names, not the paths. Save To lives in the window's private settings because another folder can be a private path.
- Ask Each Time asks once per run. Several files with different parents keep their own folders. Show in Folder refers to the last saved result, and Undo to the batch. As for Download, results with companion files travel together in a zip.
- The line on top names the folder, with Show in Folder, Undo and Save To (Downloads, another folder, ask each time; remembered).
- Never over a file. A folder that cannot be written: save to Downloads and say so. Undo keeps today's rules.
- The Mac may ask once for access to Desktop, Documents or Downloads.

### Convert beside the text
Built for Markdown in Studio. A receipt for a single result lasts for the server session. A new session or a folder of page pictures uses the next free name. The Word thumbnail is still the approximation from the text.
- The third tab on the right, with the row of formats and the result's page above it. PDF there does what Build does, so there is one PDF and not two under two names.
- The text was changed since: the page fades, and Make It Again writes over the file only when Colophon made it and nobody has changed it.
- Convert as a tab of its own stays for several files, All Formats, the Map and the PDF tools.

### A Word file and its page
Built. A separate cancellable renderer takes no build or result slot. Show the Page starts it. The server can keep private previews by document content and LibreOffice version. Live view settings offer automatic display after a pause (off by default), a size limit and Clear Word previews. Archives always require an explicit choice.
- Left what can be done with it, right its page, drawn by LibreOffice; a setting turns that off. First with Show the Page only, then the store, then by itself.
- The store: by the SHA-256 of the file and LibreOffice's version, private to the person as the results are, with a limit as a setting, and a way to clear it. It holds other people's documents.
- A stranger's `.mdz` draws nothing by itself. Outside pictures stay left out. Walking through the list starts nothing, leaving a file cancels.
- Without LibreOffice: the text only, and it says so. docx-preview (Apache-2.0) was read about, not tried.

### From outside: the icon's menu and Merge
Built on Windows. The taskbar menu offers New Text, Read a PDF, Convert Files and Merge and Split PDFs. The optional Explorer command Merge with Colophon gathers PDF selections in the PDF table. A normal double-click still opens the reader. The Dock menu is pending on Mac. The Mac's right-click entries are in colophon.md, "Convert with Colophon in the right-click menu".

### PDF tools: merge, split and arrange
The tray writer is in `pdfmd_trays`. The table is in Convert. The reader opens the table from a page thumbnail. Right-click or Shift+F10 offers the page actions. Drag or Alt with Up or Down prepares a move. Save makes a separate download. A file opened with a password stays out of the table, and pending marks must be saved first.
- A project selection saves beside the PDFs. A batch with browser uploads returns downloads and leaves the folder alone. On Windows an upload from the shell can instead be saved through the window's existing destination and receipt handling. Save is explicit. A single PDF dropped directly on the table belongs to the table.
- Shift selects a range, Ctrl or Command adds individual pages. Alt with arrows moves them. Split and merge buttons take focus from the keyboard.
- Studio: `POST /api/pdf-trays` takes `{"trays": [[["chapter.pdf", 0, 90]]]}`. Each triple names a project PDF, a zero-based page and a clockwise turn in degrees. It returns `warnings` and `checked` without writing. Show the warnings about lost tags and invalid signatures before Save. Send the same request with `save: true` and that `checked` value. A changed selection or file requires a new check.
- `outputs` are project names. `undo` holds the receipts where a bin is available. A partial write reports both lists for the PDFs already saved. Neither a destination path nor an overwrite flag comes from the page.
- Pens at the side is off by default. It moves the existing controls and uses the supplied light and dark pen drawings. The side tools share the options box and retract during a stroke.
- The reader opens a 128-pixel options box with the tool. The sliders button expands it to 272 pixels. Expansion is shared. Each tool keeps three editable quick sizes. The first half of the width slider spans 1 to 10 points and the second 10 to 60. Text is 10 to 36 points. Transparency is 100 minus the stored opacity. Alt with Left or Right moves a swatch.
- In the reader, the pipette uses the topmost mark before opacity, then the PDF canvas before any darkening. The magnifier shows 11 by 11 pixels. Whole screen is offered only where the EyeDropper API is available.
- Theme colour wells in Settings and the Studio PDF toolbar open the same picker. Each theme keeps its own colour. Reset restores the pair.
- The shared picker in colour.js takes its words, colour library and storage from the caller. CMYK values are estimates. The stored colours and PDF marks remain RGB.
- Watermark draws text or a picture above the page. Letterhead renders the first page of a PDF below it. Opacity starts at 25% and 100% respectively. Each dialog offers the image resolution (default long edge 1024 pixels). Opaque art on the original page can cover a letterhead.
- Same Size centres selected pages on A4 or Letter. Pages with annotations cannot be resized yet. Crop Margins finds white edges at up to pdfCropPixels on the long edge (default 1024, at most 72 dpi). Coordinates are fractions from the unrotated top left. Review the result before saving. The crop is reversible and does not redact anything.
- Attachments reads embedded files through PDF.js. New files travel with the first page of each affected tray. Save sends their names and base64 bytes in options, subject to the request limit.
- Page Labels sets a Roman opening sequence followed by decimal numbers with an optional prefix. Hidden Details can omit the document information dictionary. It does not remove comments, page text or attachments. Both apply to selected trays, or all if no page is selected.
- Blank Page inserts one sheet after the last selected page of each affected tray. The page number in a triple can be {"blank": 0} to use page zero for dimensions and rotation alone.
- More offers Copy, Reverse and Fronts and Backs. Two scanner batches interleave with the backs reversed by default. The line above the trays switches to forward order.
- Split applies to selected trays or all trays. Ranges such as 1-3, 4, 5-8 must cover each tray in order. Chapter names are titles only. The server derives safe numbered names and chooses a fresh folder for project files.
- The table folds trays longer than pdfFoldAfter (default 12, zero disables it). The fold opens with Enter or a click. Only nearby thumbnails render.
- Every page of the dropped PDFs is available; one tray is one PDF. A button between two trays merges them, scissors between two pages split there, pages can be dragged. Turn, Take Out, New PDF, Save and Undo.
- Nothing is written before Save, the originals are never changed, results lie beside them. The reader's page list has the small part of it, with the same calls.
- pypdf does this part, which pdfmd brings already. Known traps, each a test:
  - `remove_page` and `add_page` leave a page that was taken out inside the file. Append the wanted pages only, and check that the text is gone.
  - Appending alone is not enough: an action, a popup or a form field on a kept page can lead to one left out, and pypdf follows it. Empty the pages left out in the reader's memory before the writer copies.
  - Layers that are switched off show up when `/OCProperties` stays behind.
  - Two pages can share one content stream: put new streams around it, never write into it.
  - A file appended in two pieces loses the links between them; two forms with a field of one name share its value; bookmarks follow the order of the files.
  - Title, attachments and page labels are carried over by hand. Tags for screen readers get lost, and a signature no longer holds: say both before Save.
- **Could lose somebody's text**, so a second reader looks at it before it lands.

### PDF tools: the rest
Built; 25 tools in all. Built on the table: split at chapters, fronts and backs, blank pages, labels, attachments, hidden details, watermark, letterhead, same size, margins, and Page Numbers (draws searchable numbers with the bundled Unicode font).
- In More, Page Numbers applies to the trays containing selected pages, or all trays without a selection. Each output starts afresh in its final page order. A skipped cover does not count. The total is the last printed number. Choose a prefix, one of six positions, size and margin in points. Unlike Page Labels, numbers appear on the sheet. Remove numbers clears the pending setting.
- Six whole-file actions use the qpdf executable from More, even before a damaged or locked PDF can be opened: Compress, Repair, Fast Web View, Add Password, Remove Password, Flatten Notes. Without it they are pale and say what they need (section 3).
- Each takes one original, never pending tray edits. The copy goes beside the project original or to the usual download for an outside file. Adding protection takes distinct reading and owner passwords. Only the owner password removes it. Flatten Notes refuses comments and forms it might lose.
- A password goes in the body of the request, never on a command line, into a log, the history or the settings. An author's lock against changes is respected.
- Blacking out words is not offered until it really removes them.

### Left of the earlier designs
Not built, from the designs of 28 and 29 December (looked up in the code on 2026-12-31). What is not in this list has a place of its own: strips and colours as variables, search in PDFs, History, the installer, the print window and the reader's words stand
in colophon.md and colophon-setup.md, the question before a kit starts a program in kits.md, "Always allow in this folder" in mdz.md.
- **One colour picker** for all of Colophon (wheel, grid, exact values, saved colours, pipette): built, with the box of options for the reader's toolbar and its pens at the side.
- **Convert: the options of a format** (paper, margins, font, contents ...), for this file, the text or every document. pdfmd's own capability table (`lib/pdfmd_routing/capabilities.py`, exposed as `options` per format and per program in `GET /api/formats`) and its `option-ignored-by-writer` `NOTE` are built (3.36.187); the Convert UI controls remain open.
- **Convert:** several project `.md` texts into one ordered file is built (3.36.175, Colophon 0.7.62, pull request 77: `--report-in-order` and Convert's `All in one file` mode with numbered drag/Alt+arrow reordering). Uploads and mixed Markdown selections use the same controls and the outside-file checks. Still open are switching programs on and off and programs from kits.
- **All settings exported and imported**, after the one table of settings (colophon.md, "One settings schema and values file").
- **The Kits page:** templates and extensions from a checked list and from GitHub, part by part, none forced, checked versions first, the newest on request. Its list needs kits.md, "A kit that carries a Pandoc template". Of 41 templates looked at, 11 have built without losing words and 13 more look repairable.

### All files as pages
Not built; **later**. The lower row of the start grows into all files of the folder, with the pictures from the store of Word pages. The card on the name may come beside it.

### Android
Not built; **the author says when**. A project of its own.
- One window with a WebView in Kotlin around the page of `gui/web`, with one more stylesheet for touch. `js/api.js` stays the only file that knows where data comes from.
- First, and useful without any app: telling pen and finger apart, and pinching, in the page. Then an APK that only reads and marks PDFs, which answers what is unknown (pen, palm, saving, speed); then single texts, folders, `.mdz`.
- Not in the first version: Build, Convert, the PDF tools. What cannot work is not shown.
- The signing key is kept for good, with a copy: without it no update can be installed.

## 5. Rules not to re-ask
- No second app and no mode to choose: a window without a project is the same window with less in it.
- A Word editor from the web is "we'll see", perhaps as a kit. One of the candidates is under the AGPL: a question of its own before anybody is offered it.
- pandoc.wasm stays out of the package (colophon.md, "Convert view").
