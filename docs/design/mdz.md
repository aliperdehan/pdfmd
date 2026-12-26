# Design: `.mdz`, a whole project in one file (draft 1, public-safe body)
Investigated against pdfmd 3.35.224 and MDZip's specification 1.2.2 (27 December 2026). Nothing of it is built.

## 1. Current truth (one screen)
- `pdfmd x.mdz` is refused with a message that it is a ZIP archive and no text; Colophon does not claim the type.
- MDZip (github.com/mdzip-project/mdzip-spec, CC BY 4.0) is a ZIP with Markdown files, what they use, and an optional `manifest.json`. It fixes the container, which file opens first, how links
  resolve and what a program that saves must keep. It does not fix the Markdown dialect, a reading order or any way to include one file in another.
- The parts of pdfmd that can be used again: finding the files a build uses, the path checks of `--restore`, the replacing of a file in one step, the folder of a text without a place.
- New: reading and checking the container, the manifest, the choice of the first file, saving back.
- Before Colophon opens a file from somebody else, one thing of [security.md](security.md) has to exist: code that came with it does not run unasked (section 6).

## 2. Decided by the author
- pdfmd's `.mdz` is a superset of MDZip's: MDZip files open normally in Colophon, with pdfmd's extras on top. The other direction need not be complete.
- One container, an ordinary `.mdz`; no `.mdx` (that is Markdown with JSX) and no other compressed variant.
- It carries a whole project, as a `.docx` does: the text, its parts, pictures, settings and history, to be mailed or kept in cloud storage, which copes badly with many small files and with `.git/`.
- Colophon opens and saves it like a document. While it is open it is unpacked into a folder on this computer, outside the cloud, so that git works there; the folder stays until the packed file is
  safely written.
- Also a format to export to and to import from, once the converter exists.
- Old PDF builds go into a `.tar.xz` inside, stored and not deflated again. Measured with 40 PDFs that Typst made from 40 versions of one file: 6.98 MB as they are, 1.14 MB as `.tar.xz`, 0.19 MB
  when their streams are unpacked first. An unpacked copy is not byte for byte the PDF that was sent out, so builds that must stay exact keep their bytes.
- On hold: `.kitz`, a whole kit in one file. Its icons are drawn; opening one must ask before it runs any code.

## 3. Reading

### Reading MDZip files as they are
Not built. What "superset" asks for, by the specification's own rules:

| Matter | Rule | pdfmd today, tried on folders of the same shape |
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
- Dialect: MDZip's tools read CommonMark with Pandoc's extensions. A file that pdfmd did not write is read by the flavour nearest to that, a list right after a paragraph being a list; one with a
  `pdfmd` field by its project's own settings.
- The extension is shared: at least one other format has a ZIP with `index.md` and `manifest.json`, others are 7z. Only a ZIP is MDZip; in doubt it is opened as MDZip.
- Python's `zipfile` leaves four things to do by hand (tried on 3.14): a UTF-8 name without its flag comes out garbled (`caf├⌐.md`; encode as cp437, decode as UTF-8); a name written twice gives the
  last one and says nothing; a name that differs between the directory and the file's own header is an error, where the specification takes the directory's; and `json` turns `1e400` into
  `Infinity`, which is no JSON when the manifest is written again.

### Tests that can be taken over
Not built. `fixtures/` of the specification (a released tag, with its checksums, and the credit CC BY 4.0 asks for) has the archives and JSON tables for the first file, manifests, names, links,
links as files, limits, project mode, hostile content and keeping what is unknown over two saves. The five samples show the same by eye; `mdzip-test-files` (CC0) has files by other programs. pdfmd
refuses names that Windows cannot hold (`CON.md`, a trailing dot), which the specification allows: such a file is reported by name and kept in the archive.

## 4. Writing

### How a pdfmd project is stored
Not built; a proposal. Files stay what and where they are, so that unzipping gives the project back:

```
report.mdz
├── manifest.json      # MDZip's fields, `pandoc` for its other tools, `pdfmd` for us
├── index.md           # a page of contents, made by pdfmd; see below
├── report.md  metadata.yaml  report.bib
├── parts/  images/  data/
└── pdfmd/             # not part of the project's folder: tex/ (a house style), history.bundle, builds.tar.xz
```

- **The page of contents answers the empty look.** The specification has no inclusion, so a report whose text sits in `parts/` opens nearly empty elsewhere. `index.md` with the title and a link to each
  part in order is readable in every MDZip program, and by its documentation mdzip-pandoc's `+combine` then builds the whole text in the right order (not tried). No text is stored twice.
- It is also needed for another reason: `entryPoint` must be a `.md` or `.markdown` file, so a project whose main file is `.tex`, `.typ` or `.qmd` has none without it.
- A document in one Markdown file needs no such page and is the entry point itself. Where `index.md` is taken, the page is `contents.md`. It is not unpacked into the project, and it is written anew
  only while its recorded hash still fits: if somebody edited it, it is theirs.
- **`pdfmd` in the manifest** holds what files cannot say: the layout's version, the main file, the generated files with their hashes, and the versions of pdfmd and the engine. Settings stay in the
  front matter and the metadata files; the settings of this computer that took part are copied only when the person wants the same result elsewhere, since they may name folders of this computer.
- The specification has an open proposal for declaring extensions (`profiles`, its issue 25). Until it is accepted a field of our own is the way, as `pandoc` is; then a line there as well.
- A report that uses `../schemes/x.tex` cannot stay as it is with the document at the top, since no name may contain `..`, and links may not be rewritten unasked. The archive's top is then the
  folder that holds both, two folders up at most, as `--bundle` counts already, and the main file is `report/report.md`.
- A symbolic link is never stored as one: its content is, when it lies inside the project, with a note.

### What goes in
Not built; proposals, each held against the specification and the code:

| Proposal | Result |
|---|---|
| What the build uses, "whole folder" as the second choice | Fits: the specification asks for used files only, so that nothing private travels by accident. `bundle_files()` finds them. Its known hole stays: a name that a macro puts together (`data\i.csv` in a loop); the list of files is shown before it is written |
| The person's own LaTeX package when a report uses it | `--bundle-packages` finds it. Under `pdfmd/tex/` and on TeX's search path, not beside the document, or it is packed as the project's own file the next time. Its licence is the person's to know: said once |
| A joined copy for other programs only when sending | Mostly unnecessary with the page of contents; as an option it is the text of `--assemble-only` |
| History and old PDFs later, with room left | Room is `pdfmd/history.bundle` (one file of `git bundle`) and `pdfmd/builds.tar.xz`. A history holds deleted text and the names and addresses of who wrote it: never in a copy to send unless asked |

`assembled.md` and the source attached to a PDF stay as they are. Old versions shrink only in one solid archive (`xz`, `zstd --long`): gzip looks back 32 KB, and a small edit changes a PDF's
compressed streams as a whole.

The author's address goes into the manifest only when asked. Comments and hidden text follow the rules of `--attach-source`.

## 5. Saving

### Saving back into the file
Not built. Keeping everything unknown (specification 14.1, 6.3) goes well with an unpacked folder, if a record beside the folder, never in it, says what the archive held: each name with its hash, what
was not unpacked and why, and the archive's own hash.
- A save takes every file of the record that is still there, the new ones, and from the old archive what could not be unpacked. `.DS_Store`, build results, backups and `.git/` are new and known, so
  they stay out; another new file goes in. A file that is gone was deleted by the person.
- The manifest is changed as JSON, unknown fields at every depth included; line ends stay as they are in files nobody edited.
- Written beside the old file, read again and checked, then put in its place in one step. 100 MB of pictures and text: 0.08 s to write with pictures stored, 1.9 s with everything deflated, 0.02 s to
  check. So a save can wait for it, and pictures are stored, not deflated.
- **Command-S writes into the `.mdz`** (proposal): fits. Saving by itself after a pause goes on in the folder only, or a cloud would send the whole file at every pause. Until the next
  Command-S the window counts as not saved; closing asks, as everywhere. After a crash the folder is still there and is offered, as with a text that has no place.
- **Changed since it was opened** (proposal): fits; by its hash, not its time, which clouds change. The second copy is `report (from this Mac, 14.30).mdz` beside it, and Colophon says so. Two
  histories inside allow a merge later.
- An archive without a manifest gets one at its first save, naming the file that opened before.

### What `--attach-source` and `--restore` give
Not built. They solve a neighbouring task, a source inside a finished PDF, and make one Markdown text of it.

| Used again | Not usable | New |
|---|---|---|
| finding files (`bundle_files`, `bundle_reach`, `tex_tree_dependencies`), refusing links that lead outside, the size setting, safe names and places (`check_portable_parts`, `confined_destination`), the folder and the crash offer of `pdfmd_serve/unsaved.py`, replacing a ZIP in one step (`pdfmd_office/archive.py`) | the assembled text, front matter that may be written anew, a pruned bibliography, pictures taken out of a PDF: an `.mdz` keeps the files byte for byte | reading and checking the container, the manifest, the first file, the record, saving back, the page of contents |

mdzip-core-python (Apache-2.0, no dependencies, about 60 KB with links and writing) covers the container, but needs Python 3.10 where pdfmd promises 3.9, and rebuilds rather than works with a
folder. Recommended: a small package of our own, `pdfmd_mdz`, held to their fixtures.

## 6. Files from somebody else

### Opening a foreign file safely
Not built. An `.mdz` is made to be passed on, and Colophon builds for its live view as soon as a text is open. So opening is what a double click on a Word file with macros is.
- **Filters.** A Lua filter named like the document runs today with a NOTE; `--strict` leaves out a new one, but the build then counts as failed, and after one ordinary run the filter is no longer new. For
  a foreign archive no code runs until the person allows it, for this file and this code (its hash): filters, code-running kits, `.qmd` chunks. The text shows without them, with one line that says so and a
  button. That is the first-use prompt of [security.md](security.md), which this makes urgent.
- An archive saved by this computer is known by a list kept here, never by what the file says of itself.
- **Raw TeX** can read files of the computer. The page (HTML) view comes first for a foreign file; a PDF is built when asked.
- **Paths.** Absolute names, `..`, reserved characters, equal names after NFC, a file that is also a folder: refused as a whole, with the name. On a Mac and on Windows also names that differ only in case:
  reported, not overwritten. A symbolic link is never made.
- **Links out of the archive** lead nowhere by default. An unpacked folder has neighbours, though: a bibliography at `../outside.bib` was read when tried. So each archive lies alone, deeper than the two folders
  that pdfmd looks up, and the outside check applies as for a project without trust.
- **Size.** Settings with the specification's values as defaults: 1 GiB for one file, 4 GiB in all, 100,000 files, 1000:1 above 1 MiB. What comes out is counted, since a declared size can lie.
- Pages from the web and remote pictures: not loaded by themselves. HTML scripts are off in the preview, as they are.
- `AGENTS.md` in a foreign archive is content, no instruction to an assistant.

## 7. Steps and their size

### Order of the work
Not built. By size against each other, not in days:

| Step | Size | Holds |
|---|---|---|
| 1. pdfmd reads | medium | the package with container, manifest, first file, limits and the fixtures; `pdfmd x.mdz -o x.pdf`; `--list`, `--unpack x.mdz`; `--check` says what is not as the specification asks |
| 2. No unasked code | medium | the first-use prompt of security.md, at least for archives. Before step 4 |
| 3. pdfmd writes | medium | `pdfmd report.md -o report.mdz`, the page of contents, the list before writing, the package |
| 4. Colophon opens | medium | unpacking, the window's name, the type, the crash offer. The type is MDZip's `org.mdzip.mdz`, imported and not declared as ours |
| 5. Colophon saves back | large | the record, the comparison, the second copy, closing. Here a fault loses work, so it comes after 1 and 3 are tested |
| 6. Windows shell | small after 4 and 5 | the type and its icon, open and save; the rest is in the server and the page. Long paths need a look |
| 7. Later | | history and builds inside, merging two copies, the preview at the space bar, import and export |

Steps 1 and 3 are of use without Colophon.

## 8. Decisions pending
Each with a recommendation; only the author can answer.
1. What do other programs show first for a report in parts: the page of contents (recommended), or the nearly empty main file?
2. Does a foreign file show its text at once with its code held back (recommended), or ask before anything is shown?
3. Does saving by itself also write the `.mdz`, or only Command-S and closing (recommended)?
4. Does a copy to send leave history and old PDFs out unless asked (recommended)?
5. Is the person's own LaTeX package packed by itself, with a line that says so (recommended), or only when asked?
6. Does `.mdz` open pdfmd 3.36 and Colophon 0.6? The author's guess, not a decision.
