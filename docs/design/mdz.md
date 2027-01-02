# Design: `.mdz`, a whole project in one file (draft 2, public-safe body)
Investigated against pdfmd 3.35.224 and MDZip's specification 1.2.2, and on 65 real documents (27 December 2026). Step 1 (reading) is built in 3.36.0 (`lib/pdfmd_mdz`, `tests/test_mdz.py`) with the v1.2.2 fixtures vendored in 3.36.6 (`tests/fixtures/vendor/mdzip-spec/`, `tests/test_mdz_spec.py`); step 3a (writing and sidecar round-trip) is built in 3.36.7 (`lib/pdfmd_mdz/writer.py`, `tests/test_mdz_write.py`); step 3b (save for sharing and isolated build check) is built in 3.36.8 (`lib/pdfmd_mdz/share.py`, `tests/test_mdz_share.py`); step 2 (first-use trust prompt & trust memory) is built in 3.36.9 (`lib/pdfmd_mdz/trust.py`, `tests/test_mdz_trust.py`); step 5 core save-back backend is built in 3.36.10 (`lib/pdfmd_mdz/save.py`, `tests/test_mdz_save.py`); link resolution (`lib/pdfmd_mdz/links.py`, `T-011`), save-filter globs (`lib/pdfmd_mdz/filters.py`, `create-filter-cases.json`) and real LaTeX `.sty` smoke tests (`tests/test_mdz_latex.py`) are built in 3.36.11; checked against 3.36.11.

## 1. Current truth (one screen)
- `pdfmd x.mdz` builds the first file (or `pdfmd.main`), `--list`, `--check` and `--unpack` show, check and unpack it, and code in a foreign archive does not run without trust (3.36.0, first-use prompt and trust memory in 3.36.9). `pdfmd report.md -o report.mdz` / `--to mdz` writes one atomically with read-back verification, `pdfmd/above/`, `pdfmd/used/`, `pdfmd/tex/`, symlink recording, `bundle_reach` lifting and generated TOCs (3.36.7), recording its SHA-256 locally in `mdz-saved.txt` (3.36.9). `pdfmd report.md --share [shared.mdz]` writes a shared copy using the choice table, `options.mdz-share-exclude`, delta persistence under `share:` (stripped from the archived `.pdfmd/config.yaml`) and mandatory isolated post-write build check (3.36.8). `lib/pdfmd_mdz/save.py` provides the save-back backend (`open_for_editing`, `load_record`, `has_external_change`, `conflict_path`, `save_back`, `close_editing`) with sibling record and preserved-entries ZIP, hash-based conflict copies, recursive manifest preservation, symlink repair policies and MDZip producer conformance `P-001`–`P-008` (3.36.10). Colophon open/save UI is not built yet.
- Without a name (3.36.121, `lib/pdfmd_mdz/found.py`): a bare `pdfmd` builds the `.mdz` of a folder that has no Markdown file, and `pdfmd report` takes report.mdz when no Markdown file has exactly that name. Markdown
  comes first, `-b` and `-r` do not look for archives, and the question about foreign code is the same. The README calls Colophon fully compatible with MDZip: before that is said of a new version of the specification, its fixtures have to pass.
- MDZip (github.com/mdzip-project/mdzip-spec, CC BY 4.0) is a ZIP with Markdown files, what they use, and an optional `manifest.json`. It fixes the container, which file opens first, how links
  resolve and what a program that saves must keep. It does not fix the Markdown dialect, a reading order or any way to include one file in another.
- An `.mdz` is the project's folder as an ordinary ZIP, with what the build takes from outside the folder beside it, found as `--attach-source` finds it. The path checks of `--restore`,
  the replacing of a file in one step and the folder of a text without a place are used again as well.
- `pdfmd --serve report.mdz` opens one in the studio, to read only when somebody else made it, and saves it back (3.36.18, 3.36.19). Save for Sharing… there makes a checked copy for other people (3.36.22). The Mac app has a window for it (Colophon 0.6.19). Open: the Windows app's own window.

## 2. Decided by the author
- pdfmd's `.mdz` is a superset of MDZip's: MDZip files open normally in Colophon, with pdfmd's extras on top. The other direction need not be complete.
- Colophon is to be a superset of the whole MDZip project, not of the file format alone: what its programs can do is looked at and taken over where it is worth it ("What MDZip's programs can do and Colophon cannot" below).
- Two names: people see such a file as "Colophon Document" (Finder, Colophon 0.6.23); the format's own name is Colophon Markdown Zip Container.
- One container, an ordinary `.mdz`; no `.mdx` (that is Markdown with JSX) and no other compressed variant.
- It carries a whole project, as a `.docx` does: the text, its parts, pictures, settings and history, to be mailed or kept in cloud storage, which copes badly with many small files and with `.git/`.
- Colophon opens and saves it like a document. While it is open it is unpacked into a folder on this computer, outside the cloud, so that git works there; the folder stays until the packed file is
  safely written.
- Also a format to export to and to import from, once the converter exists.
- Old PDF builds go into a `.tar.xz` inside, stored and not deflated again. Measured with 40 PDFs that Typst made from 40 versions of one file: 6.98 MB as they are, 1.14 MB as `.tar.xz`, 0.19 MB
  when their streams are unpacked first. An unpacked copy is not byte for byte the PDF that was sent out, so builds that must stay exact keep their bytes.
- **It is a plain ZIP of the project's folder.** Unzipping it gives the folder back.
- **Everything stays inside by default**, the history too. A separate command, "Save .mdz for sharing", makes the same ZIP of the folder without
  the history and what goes with it; it is not a selection of the files a document uses. The person's own packages go in when they are named, never all that the document loads.
- Before a shared copy is written, what goes in is shown with a choice already made, and what the person changes is kept for the next time ("The choice for a shared copy" below).
- All of this is pdfmd's work: whatever Colophon offers can be done by a command too, and Colophon only shows it.
- What lies outside the folder is found as `--attach-source` does it; no package is named in pdfmd's code.
- Other MDZip programs get a page of contents as the first file of a report in parts.
- A file from somebody else opens protected, as Word does it: to read. Editing it and running its code are steps the person takes, never automatic.
- Only Command-S and closing write the `.mdz`; saving by itself stays in the unpacked folder.
- The preview shows the newest PDF inside; without one, a PDF put together for the purpose.
- `.mdz` opens pdfmd 3.36 and Colophon 0.6.
- On hold: `.kitz`, a whole kit in one file. Its icons are drawn; opening one must ask before it runs any code.
- The shared copy (`--share`, step 3b) is always built once from itself (with personal `TEXMFHOME`, kits and Pandoc data dir cut off, keeping system TeX Live) and compared before being handed over (decided 2026-12-28).
- Host/global settings that participated in a build travel in `pdfmd/above/global.yaml` (plain YAML, outside the project's `.pdfmd/`) and apply as the lowest layer when opened elsewhere (decided 2026-12-28; built in 3.36.7).
- Personal packages in `pdfmd/tex/` stay plain deflated entries (not `.tar.xz`, which is reserved for `pdfmd/builds.tar.xz` of old PDFs); only named packages are bundled (decided 2026-12-28; built in 3.36.7 via list/comma/boolean `pdfmd-options.bundle-packages`).

## 3. Reading

### Reading MDZip files as they are
Partly built (3.36.0, 3.36.11): the container, the manifest, the first file by the specification's rules with its names for the reasons (`ERR_...`), MDZip v1.2.2 §9.3–§9.6 link resolution (`links.py`, `T-011`) and save-filter globs (`filters.py`, `create-filter-cases.json`). Not built: the join of linked files. `container.py`, `manifest.py`, `links.py` and `filters.py` of the package know nothing of pdfmd (`links.FilesystemHost` lazily uses `container` and `manifest`), `route.py` is the seam. What "superset" asks for, and what pdfmd did before:

| Matter | Rule | Before 3.36, tried on folders of the same shape; what is still open |
|---|---|---|
| First file | `entryPoint` of the manifest; else `index.md` at the top; else the only Markdown file there, `README`, `AGENTS`, `LICENSE`, `CHANGELOG`, `CONTRIBUTING` set aside; else ask | a bare `pdfmd` takes the newest: `decisions.md` before `index.md` in one folder; right by chance in another. An `.mdz` needs the rule of its own, never the ranking |
| `entryPoint` names nothing | an error, or another file with a visible warning; never silently | new |
| No manifest | valid; a folder zipped by hand opens without a complaint | new |
| `mode: document` (default) | one publication; linked files are links, not chapters. Joining them is allowed, not implied | builds the first file, as it should |
| `mode: project` | separate documents, never made into one; a collection where each stays apart is allowed | Colophon: a folder with several documents; a build is of the file that is open |
| Another `mode` | refuse, or offer to open it as a document | new |
| `spec.version` 2 or later | refuse. A way past it is the person's own step, as with every restriction of pdfmd | new |
| Links | relative to the file they stand in, `%20` decoded once, names compared exactly after NFC, upper and lower case differ; `..` above the top leads nowhere | the computer's own rules, which forgive a wrong case on a Mac and on Windows |
| Unknown fields, unknown files | ignored in reading, kept in saving | new |

- A join of the linked files is offered, not done by itself (mdzip-pandoc's `+combine`: the first file, then each linked one in the order of the links; for a project each stays a section of its own).
- `pandoc` in the manifest is mdzip-pandoc's own field, not the specification's: `bibliography`, `csl`, `referenceDoc`, paths from the top of the archive. pdfmd reads them as its lowest layer of
  metadata, under the front matter, as mdzip-pandoc does; `title`, `author`, `language`, `description` and `keywords` likewise.
- Dialect: MDZip's tools read CommonMark with Pandoc's extensions. A file that pdfmd did not write is read by the flavour `mdzip`, a list right after a paragraph being a list; one with a
  `pdfmd` field by its project's own settings. The reader is Pandoc's Markdown with those habits: Pandoc's CommonMark readers know no citations.
- What the manifest says is written into a `.pdfmd/` folder above the unpacked one, so the project's own settings lie over it, and the search for settings ends there.
- `--mdz-lenient` is the way past a manifest that cannot be read and names that are not allowed; the limits are the person's settings (0 for none). An encrypted or damaged archive is not opened.
- **The first file is the archive's word, in the window too** (`Workspace.first()`; `Core._main()` asks it in place of the ranking for folders). Without one, nothing is opened: the window says why and offers the
  Markdown files. The person's choice becomes the `entryPoint` with the next save, and a save that would leave no first file asks (409 `first`). A save by itself never changes which file opens first: a new `index.md` beside
  an unnamed first file makes the save name that one. In pdfmd's own archives `pdfmd.main` counts while `entryPoint` is that document or its page of contents (`pdfmd.contents`, `generated`); another `entryPoint` was set by another
  program and wins. Only a Markdown file can be first; a LaTeX or Typst document that is pinned is the main one for that opening.
- **Links and pictures in the window** go by `links.py` on the files that lie in the folder (`inside.py`, `GET /api/link`, `Core._pictures()`), for an opened archive alone: names exactly as they are written (the computer's own rules take
  another case on a Mac and on Windows), `..` above the top leads nowhere, and nothing else is opened or shown in place of what is missing. In a folder a link is still tried from the top as well, since Pandoc reads the parts of a
  document from there; so are those of a part in an archive that pdfmd wrote, where the build does the same.
- Other packing methods that Python reads (bzip2, LZMA) are accepted in reading; the specification asks only for stored and deflated files.
- The extension is shared: at least one other format has a ZIP with `index.md` and `manifest.json`, others are 7z. Only a ZIP is MDZip; in doubt it is opened as MDZip.
- Python's `zipfile` leaves four things to do by hand (tried on 3.14): a UTF-8 name without its flag comes out garbled (`caf├⌐.md`; encode as cp437, decode as UTF-8); a name written twice gives the
  last one and says nothing; a name that differs between the directory and the file's own header is an error there, where the specification takes the directory's (so does pdfmd since 3.36.121, `container.Listed`); and `json` turns `1e400` into
  `Infinity`, which is no JSON when the manifest is written again.

### Tests that can be taken over
Built (3.36.6, updated 3.36.10, 3.36.11). `fixtures/` of the specification (`v1.2.2`, vendored under `tests/fixtures/vendor/mdzip-spec/` with `LICENSE`, `PROVENANCE.txt` SHA-256 checksums, and `linguist-vendored` in `.gitattributes`) are exercised by `tests/test_mdz_spec.py` (and `tests/test_mdz_links.py`): first file, manifests, names, limits, project mode, link resolution (`T-011`), save filtering (`create-filter-cases.json`), hostile content, the read baseline and repeated save/mutation round-trip flows (`P-004`/`P-005`). Producer checks `P-001`–`P-003` and `P-006`–`P-008` are covered by `tests/test_mdz_save.py`. Only live browser/HTTP checks (`T-016`) remain skipped. pdfmd refuses names that Windows cannot hold (`CON.md`, a trailing dot), which the specification allows: such a file is reported by name and kept in the archive.

## 4. Writing

### How a pdfmd project is stored
Built (3.36.7) in `lib/pdfmd_mdz/writer.py` (with round-trip read in `route.py` and `manifest.dump()`/`merge_manifest()`; `pdfmd/history.bundle` and `pdfmd/builds.tar.xz` remain later). The folder as it is, and one folder of ours beside it for what does not lie in the project:

```
report.mdz
├── manifest.json      # MDZip's fields, `pandoc` for its other tools, `pdfmd` for us
├── index.md           # a page of contents, made by pdfmd; only for a text in parts
├── report.md  metadata.yaml  report.bib  report.pdf
├── parts/  images/  data/  .pdfmd/  .backups/report.hst
└── pdfmd/             # not part of the project's folder: above/, used/, tex/, history.bundle, builds.tar.xz
```

- **Files are stored byte for byte**, hidden ones too: `.pdfmd/` holds settings, `.backups/report.hst` the build history. Left out: `.DS_Store`, what LaTeX leaves behind, `node_modules` and the like,
  and `.git/`, which travels as `pdfmd/history.bundle`.
- **A link is stored as what it points to**, under the link's own name, wherever the target lies: nearly all links of real reports led out of the project, and the build needs them. `layout_path()` does this
  for the source in a PDF. A dead link is named and the rest is saved: a save that refuses loses work. The link itself is remembered in the manifest, so that on the same computer it can be put back.
- **`pdfmd/above/`: settings from folders above the project** (`.pdfmd/` of a course, say), which some reports have as their only settings. They are read as the lowest folder layer when the file is open
  elsewhere.
- **`pdfmd/used/`: the citation style and the bibliography** when they were found on this computer (Pandoc's data folder) or on the net. Without them hardly any report builds elsewhere.
- **`pdfmd/tex/`: the person's own packages**, only those that are named (`bundle-packages` knows only yes, for all of them, and no today; a list of names is new). On TeX's search path after the project, never beside the document: a packed file must not win against the project's own of
  the same name.
- **`pdfmd/kits/` and `pdfmd/licences/`: the document's kit**, in a copy for sharing only ("A kit goes along").
- **The manifest's `pdfmd` field** says what files cannot: the layout's version, the main document and the other documents of the folder, the generated files with their hashes, the versions of pdfmd and
  the engine, the names of fonts, packages and kits, and which settings of this computer took part.
- **The main document is always written down** (`entryPoint`): one folder in four had more than one document (a pre-lab, a short version, a statement).
- **The page of contents**: the specification has no inclusion, so a report whose text sits in `parts/` opens nearly empty elsewhere. `index.md` has the title and a link to each part in order; where that name
  is taken, `contents.md`. It is also needed where the main file is `.tex`, `.typ` or `.qmd`, since `entryPoint` must be Markdown. A document in one file has none. It is not unpacked into the project, and
  is written anew only while its recorded hash still fits: if somebody edited it, it is theirs.
- **A document that reads a sibling folder** (`../schemes/x.tex`) cannot stay at the top, since no name may contain `..`. The archive's top is then the folder that holds both, two up at most (`bundle_reach`),
  with only what the document uses from outside its own folder: the folder above can hold a whole course.
- The specification has an open proposal for declaring extensions (`profiles`, its issue 25). Until it is accepted a field of our own is the way, as `pandoc` is.

### What goes in
Built (3.36.8) in `lib/pdfmd_mdz/share.py` (tests in `tests/test_mdz_share.py`). Two commands, one way of writing: both store the folder, the second leaves some of it out.

| | Save | Save for sharing |
|---|---|---|
| Files | the whole folder | the whole folder, without the names on the list below |
| Pictures, data | as they are, those of a sibling folder that are used too | the same |
| History, old builds, backups | inside | outside |
| Newest PDF | inside | inside |
| Own packages | the named ones | the named ones; their licence is the person's to know, said once |
| The kit | named in the manifest | inside, with its licence files and the packages that it needs |
| Before writing | nothing asked | what goes in, already chosen, to be changed ("The choice for a shared copy") |
| After writing | read again and compared | also built once from the copy, away from the project, and compared with the original |

- Because the folder is stored and not a selection, a figure that a macro places cannot be lost: it lies in the folder. Only files outside the folder have to be found. For those the finder in the text is not enough
  (section 5), and TeX's own list of files read (`-recorder`, used today for plots) is: in three small documents that lose a figure or a table with `--attach-source` it named every file, the ones
  outside the folder included (LuaLaTeX, 27 December). Built for `--attach-source` in 3.35.226
  (`pdfmd_attach.opened`), for LaTeX, Tectonic and Typst. Not in the list: what Lua reads with `io.lines`, and the HTML engines.
- Names that stay out of a shared copy unless put back by hand are a setting. Its default holds the history, backups, old builds and folders of an assistant. Marked work, similarity reports and other people's
  files have no fixed names, so the list before writing is where they are seen.
- A lab report with its photographs was 35 to 250 MB, a tenth of it or less without them. By default they stay, as everything does; a setting names folders that a save leaves out, and the size is shown.
- Old versions shrink only in one solid archive (`xz`, `zstd --long`): gzip looks back 32 KB, and a small edit changes a PDF's compressed streams as a whole. So old builds go into `pdfmd/builds.tar.xz`.
- The author's address goes into the manifest only when asked. Comments and hidden text in a shared copy follow the rules of `--attach-source`.

- **A copy of one's own** is `--share-whole` (3.36.54): the same rows, but everything is in until the person leaves it out, the remembered choices for others do not count, and nothing is built as a check. Without a choice it holds byte
  for byte what `-o FILE.mdz` writes. **Save as .mdz…** in the File menu uses it (Colophon 0.6.42): in the studio with all rows (`gui/web/js/share.js`, `whole`), in the Mac's own window in the system's Save panel, with the pictures and the old versions to leave out (`gui/mac/Sources/Editor/Pack.swift`).

### The choice for a shared copy
Built (3.36.8) in `lib/pdfmd_mdz/share.py`. The rows, what is chosen without a word from the person, and what each can be:

| Row | Chosen at first | Can be |
|---|---|---|
| Pictures | all | all; only those the document uses; none |
| Each folder of the project; `.backups/` is shown under History and Backups | in; out for an assistant's folders | in, out; opened up, each file in it too |
| Files beside the document (`./`), those with a row of their own set aside | in, save those of an assistant | in, out; opened up, each file. The document itself always goes in |
| Files outside the folder that the build reads | in | in, out, one by one |
| The person's own packages | the named ones, and those that came in the opened archive | each package that the build loaded, with its licence line where it has one |
| The kit of the document, when it lies outside the folder (3.36.161) | in | in, out; its files are listed |
| History | out | out, in |
| Backups and old builds | out | out, in |
| Newest PDF | in | in, out |
| Parts | as they are | as they are; joined into one text |
| Comments and hidden text | as `--attach-source` has them | in, out |

- **A kit goes along** (3.36.161, decided by the author on 1 January 2027; `lib/pdfmd_mdz/kits.py`, `tests/test_mdz_kits.py`). Without its kit a document stops, so a copy for others has it; an ordinary save, which is the
  person's own, only names it. Nothing in the code knows a kit by its name.
  - **What of it travels**: the kit's own published files. In a git repository these are the tracked ones without those marked `export-ignore`, as a download from GitHub has them; of a kit that `--install` fetched, all of
    its folder; of a folder that neither vouches for, only what the `.kit` file names and what that names in turn, since anything may lie beside it. Changes that are not committed go in and are named, files that git
    does not know stay out and are named, and so is a file with the home folder written in it. What a repository or an assistant keeps for itself, what a program starts by itself and links out of the kit stay out.
  - **Licences**: a kit is often one folder of a repository whose licence lies above it, and what a notice says of one file (a logo that is not free) is only said there. So the licence and notice files of the folders above
    go to `pdfmd/licences/NAME/`, those of a package that the kit loads too, and `--install` copies them beside a kit that it fetches. A kit has no word of its own for "this file must not travel": `export-ignore` is the one
    there is, and it takes the file out of installs as well.
  - **What it needs from others**: the packages in its `dependencies:` and those that its styles load from the person's TeX tree go to `pdfmd/tex/`, as rows of their own. What belongs to TeX Live does not travel.
  - **The reader who has the kit** gets their own: it is trusted already, and the packed one is neither asked about nor unpacked. A note names both versions when it is not the same kit (`mdz-kit-own`). `--mdz-kits packed`, or
    `mdz-kits: packed` in the options of the user config, takes the one that came. Which it is, is settled when the archive is opened. Looked at and left: the newer version wins (a newer kit can look different just as well,
    and a stranger's file would decide which code runs).
  - **The reader without it** gets the packed one, whose settings count at once, as those of the document do, while its filters and its LaTeX wait for the question about code like any other that came. Until then the run and
    the window say that tables and other parts may look different without the kit's filters.
  - A kit that the document names by a path is found by that path (`packedKits` in the manifest); a copy that is made of an opened archive keeps the kit that came.
- "Only those the document uses" is what the engine opened in the last build (`pdfmd_attach.opened`) and what the text names. For an engine that gives no list it is the text alone, and the row says so.
- Each row shows its size, and the whole its sum, so a folder of photographs is seen before it is sent. A file that the build used and that is left out is named: the check of the copy would fail on it.
- **What is kept.** Only what differs from the first choice is written, so a better first choice in a later version reaches old projects too. A new folder is chosen by the rules, not left out because it was not
  there the last time; a kept name that is gone is passed over. The place is the project's own settings (`.pdfmd/`, key `share`), so it travels with the project and a second computer has it. It stays out of
  the shared copy itself, since it tells what was left out. Only that block of the file is changed (`lib/pdfmd_mdz/yaml_block.py`, 3.36.24): comments, order and every other line stay, and a file that
  cannot be read or not be changed safely is left alone, which is said.
- **Names** (3.36.25). A folder or file that is called like a choice (`pictures`, `outside:x`, `pictures=used`) is named with a slash behind it or `./` before it, and the rows show it so. `=value` counts for
  `pictures` and `parts` only, and only with a value that they have.
- **What the check says is true** (3.36.23, 3.36.26, `tests/test_mdz_share_check.py`). The copy is built without the person's settings, packages and TeX search paths, and compared with a build of the same bytes in a
  scratch folder, where the project is laid out as it went into the copy; the project itself is only read, and nothing that the check runs is remembered as known. The PDF beside the document counts only when it is newer
  than every file of the copy and no code goes in. The check never runs code that is not allowed to run: a file of code runs in the copy only where the document's build ran the same bytes just before, which the build
  record says (`code`), not the absence of a warning. That build holds what is held for the document, in the whole scratch folder, and a trusted folder or a known filter counts there as in its real place
  (`PDFMD_MDZ_CHECKED`, read by `checking()` and `really()` in `lib/pdfmd_mdz`). Any other code of the copy is named as not part of the check. latexmk's settings count as run where latexmk made the PDF. A copy that lacks
  something the document's build found, a picture without a caption for one, fails, with its name; so does one without a file that the collection missed, when a build says that it is not there and it lies beside the real document (3.36.29). A file outside the project whose absence no build mentions (`\IfFileExists`) is not seen, since both builds are made without it.
  Tools that settings name by their path need the person's own permission, or a trusted folder that holds every settings file of the copy: one untrusted folder above the project takes it away from all. A copy with code says so, and that whoever
  opens it is asked first.
- **Commands** (names are a proposal): `pdfmd report.md --share report.mdz` writes the copy by the kept choice; `--share-list` shows the rows, with `--json` for a program, and is what Colophon's window reads;
  `--share-with NAME` and `--share-without NAME` change the choice, for this time or, with `--share-keep`, for later ones. Colophon's window hands its answers over in the same words.
- **The window** is built for the page (3.36.22, Colophon 0.6.14; 3.36.25, Colophon 0.6.15; 3.36.28, Colophon 0.6.16): Save for Sharing… in the File menu, for a folder and an `.mdz` alike. A folder that is ticked or unticked is meant as a whole: what was remembered of single files in it is over (3.36.28). The server (`lib/pdfmd_serve/share.py`, `tests/test_serve_share.py`) runs the
  command as a job, keeps the copy in its data folder (`studio/shared/`) and never in the project, and hands it over by `GET /api/share`; the page (`gui/web/js/share.js`, `tests/test_web_share.py`) shows the
  rows, asks for the plan again after each change, and gives out a copy that did not build by itself only after "Save It Anyway". What else there is to say (nothing could compare the PDFs, the choices could not be
  remembered) is said before the copy is handed over, so every window says it. A document in a folder below makes a copy of that folder, named after it, and the dialog says which. Each server keeps a lock in its
  folder in `studio/shared/`; one whose server was killed goes at the next share, with its lock held until it is gone, and a server whose folder was deleted makes a new one (3.36.28). On Windows a file that some program has open for a moment is tried again for 0.75 s in all (`HELD` in `share.py`; 3.36.133), then it goes at the next share. A browser downloads it; a native window is told `shared` and has the
  panel (the windows' side is not built). A package goes in with all of its files or not at all, as in the command.

## 5. Saving

### Saving back into the file
Partly built (3.36.10): the core save-back backend lives in `lib/pdfmd_mdz/save.py` (`tests/test_mdz_save.py`, `test_round_trip_save_flows` in `tests/test_mdz_spec.py`). The page does the asking (3.36.19, "Colophon and the archive"). The Mac's window opens, closes and offers what a crash left (Colophon 0.6.19). The Windows window does the same since Colophon 0.6.37. Keeping everything unknown (specification 14.1, 6.3) goes well with an unpacked folder, with two sibling sidecar files beside the folder (never in it): `.<name>.mdz-record.json` (each entry's SHA-256, unpack status, what was not unpacked and why, and the archive's own SHA-256) and `.<name>.mdz-preserved.zip` (caching original `manifest.json`, un-unpacked entries and original symlink `ZipInfo`/target bytes so save-back stays self-contained even if the archive moves or changes while open).
- A save takes every file of the record that is still there, the new ones, and from the old archive what could not be unpacked. What a new `.mdz` leaves out
  (`.DS_Store`, LaTeX's leftovers, `node_modules`, `.git/`) stays out here too; every other new file goes in, the build history and backups included, since
  everything stays inside by default (3.36.15). A file that is gone was deleted by the person.
- Until `pdfmd/history.bundle` is built, a working folder with a git repository that is not in the archive stays when the file is closed, with its record, and `mdz-git-kept` names it.
- The manifest is changed as JSON, unknown fields at every depth included; line ends stay as they are in files nobody edited.
- Written beside the old file, read again and checked, then put in its place in one step. 100 MB of pictures and text: 0.08 s to write with pictures stored, 1.9 s with everything deflated, 0.02 s to
  check. So a save can wait for it, and pictures are stored, not deflated.
- **Command-S writes into the `.mdz`.** Saving by itself after a pause goes on in the folder only, or a cloud would send the whole file at every pause. Until the next
  Command-S the window counts as not saved; closing asks, as everywhere. After a crash the folder is still there and is offered, as with a text that has no place.
- **Changed since it was opened** (proposal): seen by its hash, not its time, which clouds change. The second copy is `report (from this Mac, 14.30).mdz` beside it, and Colophon says so. Two
  histories inside allow a merge later.
- An archive without a manifest gets one at its first save, naming the file that opened before.

### The working folder
Built (3.36.17) in `lib/pdfmd_mdz/workspace.py` (`tests/test_mdz_workspace.py`). An archive that Colophon opens has a folder of its own in pdfmd's data folder, `studio/mdz/`, never beside the file (a cloud would
send it) and never shared by two archives.
- **The same surroundings as `pdfmd x.mdz` gives a build**: the manifest and `pdfmd/above/` as settings above the project, `used/` and `tex/` beside it (`route.unpack_build_layout()` makes both). `Workspace.enter()`
  tells the process and its runs where TeX finds the packed packages.
- **A file that a program runs by itself is not in the folder** while the code is held: it is listed in the question, kept by every save, and comes into the folder when its code may run (`save.release()`). A file that
  the person writes under such a name, or under that of the generated page of contents, takes its place in the archive.
- `PDFMD_MDZ_HELD` names everything that was unpacked, `used/` and `tex/` included, while the code is held (until 3.36.20 the project alone, so a packed Lua file ran when a document named it by its path), `PDFMD_MDZ_FOREIGN` as long as the archive is somebody else's: what a run packs out of it (`--to mdz`, `--share`) is not the person's own either. A Quarto file
  of a held folder is not run.
- **pdfmd's own working files are no part of a project** (`writer.is_working_file()`): the live view puts a copy of a text that is not saved yet beside the document while Pandoc runs. Such a file is neither a change
  nor packed, by a save, by `--to mdz` or by `--share`.
- **What a save would write** (`Workspace.changed()`) is told in three words: nothing, `results` (a PDF or another result beside a document of its name that a build record knows and nobody changed since, the build history, backups) or `text`: also a PDF with somebody's marks. Closing asks only for
  `text`; mere results are saved without a question, unless another program changed the archive meanwhile. In a protected folder nothing builds, so any change is `text`.
- **An archive that is gone** (moved, renamed, deleted) leaves its folder as what may be the last copy: closing asks, nothing is written at the old place unasked, and the folder waits for the next start.
- **Closing takes the folder away**, after it ended a build and the live view's Pandoc (`Core.end_views()`): Windows removes no folder that a program works in. One that stays all the same is marked `closed`, is
  never offered as work, and goes with the next opening of any archive.
- **A lock of the system's** says that a program has the folder open; it ends with the program. A folder without one that holds something unsaved was left by a crash and is offered (`left_over()`, `resume()`); one
  without changes is taken away. `look()` also names the archives still in use, so a window that starts again does not take "in use" for "nothing left".

### Colophon and the archive
The server is built (3.36.18) in `lib/pdfmd_serve/archive.py` (`tests/test_serve_mdz.py`): `pdfmd --serve FILE.mdz` serves the working folder, `/api/mdz` tells the state and takes the answers. All windows share it.
- **The server keeps a protected archive from being written or built, not the page.** While it is protected only a GET and the routes of `WHILE_PROTECTED` answer, so a new endpoint is refused until somebody
  decides otherwise (a test holds the list).
- **No request names a path.** `POST /api/mdz` writes the archive that the server was started on, or its copy beside it.
- When the server ends without a word from its window, unsaved text stays for the next start, mere results are saved, and a folder with neither is taken away.
- The live view runs no filter of the document's own, for any project, so a protected text is shown as it always would be.

The page is built (3.36.19, Colophon 0.6.12) in `gui/web/js/mdz.js` (`tests/test_web_mdz.py`, and `tests/test_mdz_browser.py` in a browser without a window). One line at the top of the text's sheet (of the result's, where that is alone; Colophon 0.6.41) says one thing at a time, in
this order: a save that failed; a second copy that was made; open to read only, with Enable Editing; the file is gone; text from before a crash; another program changed the file; code that is not run, with Decide.
- **Read only** is kept three times: the server refuses, the editor takes no key, and every command that would change something says why it does not.
- **The question about code** comes with the first build, names each file and shows its beginning; its usual answer runs nothing. "Leave It Out" counts as long as the window is open.
- **Saved by itself** means in the folder. The status bar says "Not in report.mdz yet" until Save has written the file; a click there saves it.
- Nothing new since the last save writes nothing, so a file that another program changed gets no second copy for nothing.
- **A document's own HTML** is cleaned before it is shown, for every project: a redirect (`<meta http-equiv>`) took the whole window to another address, which the server's policy does not stop. The styles of a foreign
  archive are left out too, and nothing in the live view can lie over the window's controls: either could hide the line that says whose file it is. This passes T-016 of the specification, the recommendations included.
- **Save on a protected archive** whose folder another program changed writes nothing and says that editing has to be enabled first (Colophon 0.6.22); before, it did nothing in silence.
- **No other program gets a file of a protected archive**: "Open in Its Own App" says that editing has to be enabled first, since what the program saved would be lost with the folder.
- For the native windows: `appDirty` counts the archive, `appSaveAll` writes it, `appCloseArchive(discard)` ends the opening. It takes no typing from its call on and refuses (`code: "changed"`) when something was typed
  after the last save.

The Mac's window is built (Colophon 0.6.19) in `gui/mac/Sources/Web/Archive.swift` (`pdfmdedit --smoke-mdz`). One place decides that an `.mdz` is a studio window and no document (`DocController.openDocument`), so
every way to open a file leads there. The window goes by the file: its name, its icon and Open Recent, also after a save that made a second copy; the working folder is never shown as a place of the person's, and the
switch to a plain window is off. Closing and quitting ask as for any text. Since 0.6.20:
- **Two steps**: every window decides first, then the archives close, so a Cancel while quitting leaves every window as it was. pdfmd or the page can still refuse at the second step (`changed`, `gone`): the usual
  question comes again, and for a file that is gone its Save is called Write It Again. So the archives where nothing is unsaved close first, and no Don't Save is carried out before every archive's answer is final
  (0.6.21). A Cancel at such a late question can find windows closed whose text was in their file, never one whose text was given up. A text without a place is outside this: its Save and Don't Save come before
  the archives close, and at once.
- **A window that is still starting** has nothing typed in it and closes without a question; when it has become ready before its turn, it is asked like any other (0.6.21).
- **A page that does not answer** is closed without a question only when it last said that nothing was unsaved. Else the person chooses, and is told that only what has reached pdfmd is kept.
- **A save has no limit** (the page may ask about links), but it never holds the app: after `studioSaveTimeout` a second Close, or a quit by itself, offers Close Anyway. A server that is being started again is waited for, also when it
  died while the question was on the screen; each wait counts from its own beginning (0.6.21).
  A second Close or a Quit that comes too early for that question says why nothing happens. A closed window is let go although its page never answered (0.6.22).
- **Don't Save** is done by pdfmd alone: through the page, else the window's own server, else one that is started for this. If that fails, the person is told that the text is still there.
- **The next start** opens only what this app remembers. An archive is forgotten when pdfmd names it neither under `left` nor under `open`. `open` came with 3.36.20, so that is
  the oldest pdfmd the window takes (0.6.22).
- **A file of the archive for another app** is refused while the archive is protected (the server is asked, not the page). It carries the archive's download mark (`com.apple.quarantine`), so that Word opens it protected;
  one that cannot be marked, or that can hold macros, is only shown in Finder. Without an answer of the server nothing is handed over. Since 3.36.58 a save keeps the archive's extended attributes on the Mac (`com.apple.quarantine` and Finder tags included).

 A copy for sharing is fetched from the window's own server and put into
the place that the panel gave, never over a file that is open, with the permissions of the file it replaces.

The Windows window (Colophon 0.6.37, `gui/win/Sources/Window/MainWindow.Archive.cs`, `--smoke-mdz`) follows the same rules, with these differences. One window holds one project, so opening another file
leaves the archive first, with the same question. The server is ended by force there and tidies nothing up by itself, so every way out tells pdfmd first; without a page the window asks
`DELETE /api/mdz` itself, which pdfmd refuses while there is unsaved text. The download mark is the stream `Zone.Identifier`; every file that is handed over gets it, and one that cannot be marked is not even shown. A server that stops is not started again by itself. Signing out of Windows
is not handled: the text that has reached pdfmd waits for the next start.

### What `--attach-source` and `--restore` give
Tried on scratch copies of eight real projects, five of which built; "elsewhere" is the same Mac without the personal TeX folder, the kits and Pandoc's data folder. Equal means the same number of
pages and the same words.

| | Attached, restored, built here | Folder zipped, unpacked, built here | The zip built elsewhere |
|---|---|---|---|
| Report with settings files of its own | a page more, one table differs | equal | no: citation style |
| Report with settings in the folder above | does not build | equal but for two line breaks | no: citation style |
| Notes whose figures a macro places | all figures missing, no error | equal | equal |
| Text that reads a sibling folder | a figure missing, no error | a figure missing, no error | the same |
| Report with a kit | labels of one figure missing, no error | equal | no: the kit |

- So a save is the zip of the folder, and the zip alone does not travel: `above/`, `used/` and `tex/` are what the last column lacks.
- `--attach-source` keeps one joined Markdown text, settings, preamble, filters, a pruned bibliography and the data files; it does not keep photographs (drawn pictures are cut out of the PDF again). With
  `bundle-packages` also the person's own `.sty` files and logos. By `--bundle referenced` it stores the pictures as well and puts a sibling folder back in its place (tried).
- Its faults, listed in [routes.md](routes.md), are faults of the source inside a PDF. The shared copy is not built on that selection, so `.mdz` does not wait for their repair; the search for files outside the folder is shared.
- Old layouts travel as they are: nothing is converted to a newer form of a package or a kit on the way.

| Used again | New |
|---|---|
| finding files (`source_attachments`, `bundle_files`, `bundle_reach`, `tex_tree_dependencies`, `kit_carried_files`), the folder settings above (`folder_walk`), names of linked files (`layout_path`), safe names and places (`check_portable_parts`, `confined_destination`), the size setting, the folder and the crash offer of `pdfmd_serve/unsaved.py`, replacing a ZIP in one step (`pdfmd_office/archive.py`) | reading and checking the container, the manifest, the first file, the record, saving back, the page of contents, the check of a shared copy |

mdzip-core-python (Apache-2.0, no dependencies, about 60 KB with links and writing) covers the container, but needs Python 3.10 where pdfmd promises 3.9, and rebuilds rather than works with a
folder. Recommended: a small package of our own, `pdfmd_mdz`, held to their fixtures.

### Follow-ups agreed on 2026-12-29
Partly built.
- Built (3.36.57, refined 3.36.63): a settings file that cannot be read (invalid YAML, invalid UTF-8, not a mapping, or unreadable; for metadata files, also duplicate keys, undefined aliases and syntax errors that Pandoc refuses, while keeping unknown tags like `!expr` and multiple YAML documents that Pandoc accepts) is left out of a shared copy, with `mdz-share-settings-unreadable`, instead of stopping the copy (`plan_share()` in `lib/pdfmd_mdz/share.py`, and `_collect_above()` in `lib/pdfmd_mdz/writer.py`). `--share-with` overrides the exclusion, and `verify_shared_build()` names any file left out of both builds. Impossible YAML dates (such as `2026-13-45`) stay text in `safe_load_settings()` instead of raising `ValueError` (3.36.64), and when front matter names an unreadable metadata file via `pdfmd-options: yaml:`, the check explains that it cannot be read and was left out instead of reporting `Metadata file not found`.
- Built (3.36.58, refined 3.36.65): a save keeps the extended attributes of the old file on the Mac: Finder's tags and the mark of a download (`pdfmd_base.xattr`, called by `write_mdz()` and `save_back()`). `save_back()` writes attributes before restoring file mode (so read-only archives keep them), emits `mdz-save-quarantine` if `com.apple.quarantine` cannot be written, and uses the opened archive's recorded attributes (`OpenRecord.xattrs`) for conflict copies.
- Known, small: `save_back()` with `overwrite_conflict` or `output=` takes the marks of the file it replaces (nothing calls it so). A filter from
  outside that was refused although the person's own config names it gets the advice to name it there. A reader named in the person's config had
  no effect for a foreign archive (cause unknown).
- "Always allow in this folder": the archives in a folder that the person chose are not asked about, on each computer by itself. Never offered for a folder that the person did not choose.
- Built (3.36.59): the check of a shared copy compares two builds. Where both lost the same (degraded entries such as an engine fallback, missing files, `*-unsupported` warnings, or `raw-latex-left-out`), the check line names what both lost (`_losses()` and `verify_shared_build()` in `lib/pdfmd_mdz/share.py`). A default font of pdfmd's that the computer lacks is not named there (3.36.73): nobody chose it, and the copy lacks nothing. A copy that alone falls back to it still fails.

### A trusted archive in the Mac's own window
Not built, agreed on 2026-12-29 as something for later; the design below is a proposal. An archive from somebody else stays in the studio's window, whose page has the line, the questions and the protected state.
- **What makes it possible:** the Mac's own window runs a `pdfmd --serve` for its live view already, and `--serve FILE.mdz` answers with the working folder, whose files that window can open like any others.
- **What makes it the most expensive of these items:** closing, quitting and saving without losing text. That logic (`gui/mac/Sources/Web/Archive.swift`) belongs to the studio's window and asks its page by JavaScript.
  The own window needs the same rules a second time, for documents of AppKit that save by themselves, and a reviewer for them. Title, Open Recent and tabs have to name the archive, not a file of the working folder.
- **Order:** first the rules leave the studio's window for a part that both windows use; then the own window opens an archive that this computer saved; anything else goes on to the studio's window.

### Pictures from the web kept in the file
Not built, agreed on 2026-12-29 as something for later. The live view gets them for one window (3.36.55, `lib/pdfmd_serve/web_picture.py`, with its rule about the person's own network) and keeps nothing.
- Proposal: the strip above the live view gets a second button that puts the pictures into the project's picture folder and changes their addresses in the text, as one step that Undo takes back. It works in a folder as well as in an
  `.mdz`, and not in a protected one.

### What MDZip's programs can do and Colophon cannot
Partly built. Compared on 2026-12-29 with MDZip Studio 1.11.0 (Apache-2.0; Electron), its guide and its code, against the sources of Colophon 0.6.38. The order is a proposal, nothing in it is agreed one by one.
1. **Small and useful at once:** the space-bar preview of an `.mdz` on the Mac, built ([colophon.md](colophon.md), "Quick Look extension"). For later: pictures from the web kept in the file (above), search in the live view ([colophon.md](colophon.md), "Search in the live view").
2. **Middle:** a place in Colophon that shows which helper programs are missing (Mermaid and others) and installs them, together with the kits (until then the live view names the command, 0.6.39); a preview of recent files at the start; `.mmd` files with the drawing beside them; a video in a document; size and side of a picture asked for when it is put in; the manifest as a form; a note that a new version is out.
3. **Large, with designs of their own:** import of Word and others ([colophon.md](colophon.md), "Opening a Word file as a project"), the preview pane of Windows, an MCP server ([agents.md](agents.md), "Tool schema and MCP front-end"), a window for Linux.
   The last two come later (agreed on 2026-12-29): an assistant can run pdfmd itself or use the JSON of `--serve` and `--api`, and on Linux Colophon runs in the browser.
- **Already there:** a file inside the archive opened in another program, with its saves coming back. "Open in Its Own App" (Mac and Windows) gives the program the file of the working folder, so what it saves is in the project at
  once, and the archive counts as changed (tried on 2026-12-29 through the server). Only kinds on a list of documents are opened, everything else is shown in its folder. Left: the page offers it for files that are no text only, and
  there is no choice of the program (Open With…).
- **What was tried:** pdfmd converts four archives of theirs without an error; an archive of pdfmd's, changed by one word in MDZip Studio, passes `--check` and keeps the manifest's `pdfmd` field and `pdfmd/above/`.
  Not tried: `pdfmd/used/`, `pdfmd/tex/`, project mode.
- MDZip Studio exports the type `org.mdzip.mdz` as its owner. With both programs on a Mac its words and its icon are likely to win in Finder over "Colophon Document"; not tried.

## 6. Files from somebody else

### Opening a foreign file safely
Partly built (3.36.0, 3.36.9). For CLI builds, `lib/pdfmd_mdz/trust.py` checks OS download marks (`com.apple.quarantine` on macOS, `Zone.Identifier` with `ZoneId >= 3` on Windows) and the local saved-archive registry (`mdz-saved.txt`, written by `write_mdz()` and never trusting `manifest.json`); a quarantine mark always overrides `mdz-saved.txt`. When a foreign archive carries code (`.qmd` entry, `runs_by_itself()` files, `.lua` files, or a file of any name that a text, a settings file or a kit names as a filter or Word profile, `named.py`), pdfmd checks per-file + code-hash trust memory (`trusted-mdz.json`) and, on an interactive TTY without `PDFMD_NO_PROMPT`, prompts `[y] once / [a] always for this file / [n] no`. Non-interactive runs hold the code without prompting and name `--trust-embedded`. Permissions that were given for good (`allow-document-tool-paths`, a trusted folder) do not reach a foreign archive. Processes that the run starts are told by an environment variable. Names, sizes and the lone folder below are built. In Colophon the read-only view, Enable Editing and the question about code are built for the page (3.36.19).

An `.mdz` is made to be passed on, and Colophon builds for its live view as soon as a text is open. So opening is what a double click on a Word file with macros is, and
it goes as there, in two steps that are kept apart:
- **Protected at first.** The text shows, to read; one line at the top says so, with a button Enable Editing. Nothing is built and nothing runs. **Running its code is a second question**, when a build needs it.
  Both answers are remembered for this file; nothing is trusted by itself.
- **Which files are foreign**: those with the system's mark (`com.apple.quarantine` on a Mac, the mark of the web on Windows). A file that came through a shared cloud folder has no mark, so a file that this
  computer has never saved counts as foreign too. One exception: an empty document (one Markdown text without a byte, and exactly pdfmd's own manifest) without a mark is the
  person's own, since the Explorer's New has just made it; the rule looks at the content alone, never at the name or the place (`is_blank()`, 3.36.124).
- **Filters.** A Lua filter named like the document runs today with a NOTE; `--strict` leaves out a new one, but the build then counts as failed, and after one ordinary run the filter is no longer new. For
  a foreign archive no code runs until the person allows it, for this file and this code (its hash): filters, code-running kits, `.qmd` chunks. The text shows without them, with one line that says so and a
  button. That is the first-use prompt of [security.md](security.md), which this makes urgent.
- **What is listed is what is held, and an answer is for these bytes** (3.36.39, 3.36.43). The question finds a filter by what names it: `lua-filter`, `lua-filter-before-citeproc`, `lua` and `office: profile` at any
  depth, in every front matter, every YAML file and `.kit`, and the files that `yaml`, `metadata` and `defaults` name. Reading names can miss a way to write one, so it is not what keeps code from running:
  the answer leaves the SHA-256 of what was shown in the unpacked folder (`allowed-code.json`), and `holds()` keeps back every other file that came in the archive. In Colophon the page sends back which
  code it showed (`shown`; 409 `code_changed` when it is another by now), a file that the person writes or changes is their own, and one of the archive's that a text names later is a new question. "Always"
  keeps the hashes of all that was shown. Known limit: a file that an allowed filter loads itself (`dofile`) is not listed, so "always" lasts when only that file changes.
  A yes is no permission for tool paths (`granted(…, code_file=True)` in `pdfmd_config/limits.py` is for the shown filter, reader or Word profile alone). A `.qmd` can start what
  `_quarto.yml` names, so its "always" is for the very same archive. Signs that steer a terminal are written out in the question (`trust.visible()`).
  Every `.qmd` is listed, since a window builds any file. `--to html,docx` asks once for each format (known, a nuisance only).
- **Code outside the archive** never runs for it, whatever was answered, unless it is the person's own: named by their settings, or in their configuration, kits folders or TeX tree
  (`pdfmd_mdz.strange()`, asked by `check_lua_filters()` and for Word profiles, 3.36.44). An archive could otherwise name a file that came beside it.
- **`keep-marked-pdf: false` inside an `.mdz` is ignored** (3.36.67, `keep_marked_pdf_wanted()` in `lib/pdfmd_output/keep.py`): an archive cannot disable marked-PDF backup protection; only the user's own config/metadata and command-line metadata outside the archive count.
- **A filter of the person's own in an archive that came without code** is held and called the stranger's until the question is answered (seen 29 December 2026). Not built: such an archive should
  start with an empty list of allowed code instead of "held".
- **A packed `.git/`**: its `config` and hooks name programs that git starts by itself, for a mere `git status` too. They count as code, and pdfmd asks git nothing in a stranger's archive, also after a yes to other code
  (3.36.16, 3.36.43): a `.git` file, a bare repository or an included file name programs too.
- What this computer saved is known by a list kept here, never by what the file says of itself.
- **Editing and running are two permissions, kept in two lists** (3.36.14). A foreign archive that was edited and saved here goes into `mdz-edited.txt` (`trust.may_edit()`), not into `mdz-saved.txt`: it opens
  for editing again, and its code is still asked about. Code that was allowed for good stays allowed when the person changes it here (`OpenRecord.foreign`, `OpenRecord.code_trusted`).
- **A foreign archive is built from its own files** (`lib/pdfmd_mdz/confine.py`, `lib/pdfmd_lua/own_files.lua`). Pictures, style sheets, tables, settings, raw HTML and raw LaTeX that name a file
  which did not come in the archive are left out, and the run names each one (`mdz-outside-file`). The same rule stands in Python, for what pdfmd reads itself and for the renderers without Pandoc, and in a
  filter that runs first, last and after each filter that reads text of its own. What the person's own settings name stays theirs to use; `--trust-embedded` or unpacking the archive ends the rule, and an archive
  that was saved here never had it.
- **LaTeX from somebody else** waits for the same yes as the filters (3.36.166, decided 2027-01-01; `lib/pdfmd_mdz/latex.py`, `lib/pdfmd_lua/held_tex.lua`), and so do Typst and groff. No reading of
  a text finds every file that its commands may open, and TeX's own setting for that (`openin_any=p`) is kept as a second line for `pdflatex` and `xelatex` only (TeX Live 2025's `luaotfload-multiscript.lua` opens `ScriptExtensions.txt` by its absolute path with `io.open`, which fails under `openin_any=p`, and TeX Live 2026 made `openin_any` a no-op). What was weighed: a sandbox around TeX (none that is there on a Mac, on Windows and on
  Linux alike), and no LaTeX at all (formulas are LaTeX). So:
  - **A list of what is allowed, not of what is not.** `checked()` reads a piece sign by sign as TeX does and lets it through when every command is one that reads no file, runs nothing and changes what no sign means: the formula names
    that the live view has (`pdfmd_routing/formula_names.py`) and `TEXT`. Names that take a file or a package (`\includegraphics`, `\usepackage`) have a rule of their own. The list stands once, in Python, and is handed to the filter in a file;
    the rule stands twice, and `tests/test_mdz_hold.py` holds the two together.
  - **The document's own macros** count when they are made of known commands. They go on under a name of their own (`\mdzown…`), since `\providecommand{\input}{x}` defines nothing.
  - **Every way in.** Text, formulas, attributes, captions and bibliography; settings of any name, since templates put them into LaTeX as they stand, or into Lua (`mainfontfallback`) or Typst; preambles, templates, kit lines. The filter looks
    first of all, and again after each filter that brings in more. What pdfmd's own filters write is never taken for the archive's (`held_tex_note.lua`).
  - **Files that TeX takes by itself.** TeX finds no class, package or Lua file of the archive: `TEXMFDOTDIR` and the search folders point to a folder that holds only the archive's pictures. Tectonic and MiKTeX can't be told,
    so they do not start when such a file lies there.
  - **What is seen.** "[LaTeX left out]" in the place, a warning for each (`mdz-latex-held`), and well-known packages or stand-ins (`held_standins.tex`) for what the left-out preamble would have loaded, so that the rest still builds.
  - **One question**, with the filters. The answer hangs on what is held (`digest()`), so other words in the text ask nothing anew. Of 199 texts from three projects, 49 would be asked about: for the commands of a kit, TikZ, `\input` and packages of their own.
  - **After a yes** LaTeX can read files of this computer again; the question says so. Files that a text names plainly are still held to the archive.
- **Paths.** Absolute names, `..`, reserved characters, equal names after NFC, a file that is also a folder: refused as a whole, with the name. On a Mac and on Windows also names that differ only in case:
  reported, not overwritten. A symbolic link is never made.
- **Links out of the archive** lead nowhere by default. An unpacked folder has neighbours, though: a bibliography at `../outside.bib` was read when tried. So each archive lies alone, deeper than the two folders
  that pdfmd looks up, the outside check applies as for a project without trust, and a foreign archive is held to its own files (above).
  - **"Open Anyway" on a click** (built in 3.36.188, Colophon 0.7.64; MDZip §9.4–§9.6): clicking a relative link that climbs out of an opened `.mdz`
    resolves against the archive's own folder (`archive.archive.parent`, never the unpacked working folder) via `links.resolve_link()` with
    `FilesystemHost` and `LinkContext(into_archive_links=False, trust_root=None)`. `GET /api/link` keeps `path: null` and adds the symlink-resolved
    `target` to ask about (identical for missing and existing files so an untrusted archive learns nothing about what exists); folders, links into
    another `.mdz`, absolute paths, unsupported file types and links when the `.mdz` has moved are refused without a question. On **Open Anyway**,
    `POST /api/link` (in `WHILE_PROTECTED`, so it works while the `.mdz` is open to read only) re-resolves `{from, to, target}` on the server,
    refuses if the target changed (409 `target_changed`), and opens Markdown, plain text, pictures and PDFs in a read-only tab (pictures and PDFs via
    session-only `GET /api/link?id=TOKEN`). Allowances live in server memory for that opening alone, nothing is stored, outside tabs are excluded from
    saves and tab persistence, and pictures, includes, CSS and builds continue using `inside.py` (`CLOSED`) and never load outside files even after a
    yes.
- **Size.** Settings with the specification's values as defaults: 1 GiB for one file, 4 GiB in all, 100,000 files, 1000:1 above 1 MiB. What comes out is counted, since a declared size can lie.
- Pages from the web and remote pictures: not loaded by themselves. HTML scripts are off in the preview, as they are.
- `AGENTS.md` in a foreign archive is content, no instruction to an assistant.

## 7. Steps and their size

### Order of the work
Partly built: step 1 (with the v1.2.2 fixtures in 3.36.6), step 2 (CLI trust prompt & memory in 3.36.9), step 3a (writing and sidecar round-trip in 3.36.7), step 3b (save for sharing and isolated build check in 3.36.8) and step 5 core backend (`lib/pdfmd_mdz/save.py` in 3.36.10). By size against each other, not in days:

| Step | Size | Holds |
|---|---|---|
| 1. pdfmd reads | built (3.36.0, fixtures 3.36.6) | the package with container, manifest, first file, limits and the fixtures; `pdfmd x.mdz -o x.pdf`; `--list`, `--unpack x.mdz`; `--check` says what is not as the specification asks |
| 2. No unasked code | built for CLI (3.36.9) | first-use prompt (`[y]/[a]/[n]`), OS marks (`com.apple.quarantine`, `Zone.Identifier`), `mdz-saved.txt` local save registry, and `trusted-mdz.json` code-hash trust memory in `lib/pdfmd_mdz/trust.py`; GUI prompt belongs to step 4 |
| 3. pdfmd writes | built (3a 3.36.7, 3b 3.36.8) | 3a: `pdfmd report.md -o report.mdz`, `above/`, `used/` and `tex/`, the page of contents, atomic write and verification. 3b: `--share`, `--share-list`, `--share-with`/`--share-without`, `--share-keep` and isolated build check |
| 4. Colophon opens | server and page built (3.36.18, 3.36.19), the Mac's window too (Colophon 0.6.19); the Windows app left (step 6) | unpacking, the window's name, the type, the crash offer. The type is MDZip's `org.mdzip.mdz`, imported and not declared as ours |
| 5. Colophon saves back | built (3.36.18, 3.36.19; the Mac's window in Colophon 0.6.19 and 0.6.20) | `lib/pdfmd_mdz/save.py`: sibling record and preserved-entries ZIP, hash-based conflict copies, manifest merging, symlink policies and atomic verified writes (`P-001`–`P-008`) |
| 6. Windows shell | small after 4 and 5 | the type and its icon, open and save; the rest is in the server and the page. Long paths need a look |
| 7. Later | | history and builds inside, merging two copies, import and export; the preview at the space bar is built on the Mac |

Steps 1 and 3 are of use without Colophon.

## 8. Decisions pending
All eight decisions are answered (section 2). On 2026-12-28 the author confirmed:
1. The shared copy (step 3b) is always built once from itself (personal `TEXMFHOME`, kits and Pandoc data dir cut off; system TeX Live kept) and compared before being handed over.
2. Host/global settings that took part in a build travel as `pdfmd/above/global.yaml` (not inside the project's `.pdfmd/`) and apply as the lowest layer when opened elsewhere; `pdfmd/tex/` stays plain deflated entries rather than `.tar.xz`.
