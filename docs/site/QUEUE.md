# Work queue

Rules are in `GEMINI.md`. "start" or "continue" means: take the first row that is not `done`, do that one unit, commit,
stop. A row has a status (`todo`, `doing`, `done`), an id, a unit and what to deliver. Add rows below the last one; never
reorder rows that are `done`.

| Status | Id | Unit | Deliverable |
|---|---|---|---|
| done | U1 | Outline | Read `SOURCES.tsv` (every heading of the old documents with its line range) and `docs/design/INDEX.md`. Write `docs/site/OUTLINE.md`: the areas (folders under `parts/`, numbered in steps of 10), the pages in each (title, type, the permanent id, which old sections feed it by file and line range, which code to read), and the order. Cover every feature the old documents describe; say where something has no home. No page prose in this unit. Then append one row per page to this queue (U2 onward), uncovered options and the least understood areas last. |
| done | U2 | Pilot page | The first page of the outline that you consider simplest and most used (probably install), end to end: read its sources, run its commands in the scratch environment, read the code it describes, write the page from the template with pins, add the examples it needs, file findings. This row exists to prove the template and the commit flow. STOP after it: the author reads the page before the next unit. |
| todo | U2b | Deepen install | The author found the install page thin: `pdfmd --install` is covered by one-line bullets. First back-fill `reviewed.tsv` (every code range you pinned) and file any findings. Then follow the new "Completeness" rules in GEMINI.md: write `docs/site/parts/10-install/15-install-kinds.md` (`#install-kinds`, type `reference`), one section per kind in the program's own `--install` listing (pandoc, typst, tectonic and the `core` forms, fonts and emoji, the diagram, math and calibre kinds, ocr, batchocr, pikepdf and the PDF tools, templates, csl, kits, tui, translit, eisvogel), each with what it is, size and source, target folder, how to remove it, which feature needs it, platform differences, the failure notes the program gives, and one command you ran. Also cover TeX Live, MiKTeX and Tectonic as PDF engines (what to install, how pdfmd finds them), offline and proxy use if the code supports them, and checksum checks. Shrink the guide `10-install.md` to the short path and link the new page; reconcile with README.md lines 156-545 and docs/design/install.md and report anything the code contradicts. |
| todo | U3 | Page: start-about | Verify `docs/site/parts/00-start/00-about-this-book.md` against `pdfmd.py` and `lib/pdfmd_docs/`, add pins and `status: verified`. |
| todo | U4 | Page: start-first-build | Write `docs/site/parts/00-start/10-why-and-first-build.md` (`#start-first-build`) from its sources and code, with pins and examples. |
| todo | U5 | Page: install-docs-completion | Write `docs/site/parts/10-install/30-docs-and-completion.md` (`#install-docs-completion`) from its sources and code, with pins and examples. |
| todo | U6 | Page: install-native | Write `docs/site/parts/10-install/20-no-pandoc-native.md` (`#install-native`) from its sources and code, with pins and examples. |
| todo | U7 | Page: basics-finding | Write `docs/site/parts/20-basics/10-finding-documents.md` (`#basics-finding`) from its sources and code, with pins and examples. |
| todo | U8 | Page: basics-output-names | Write `docs/site/parts/20-basics/20-output-names-and-rewrite.md` (`#basics-output-names`) from its sources and code, with pins and examples. |
| todo | U9 | Page: basics-check-stop | Write `docs/site/parts/20-basics/30-check-and-stop-at.md` (`#basics-check-stop`) from its sources and code, with pins and examples. |
| todo | U10 | Page: basics-sections-templates | Write `docs/site/parts/20-basics/40-sections-and-templates.md` (`#basics-sections-templates`) from its sources and code, with pins and examples. |
| todo | U11 | Page: basics-batch-watch-cache | Write `docs/site/parts/20-basics/50-parallel-watch-and-cache.md` (`#basics-batch-watch-cache`) from its sources and code, with pins and examples. |
| todo | U12 | Page: flavours-readers | Write `docs/site/parts/30-flavours/10-flavours-and-readers.md` (`#flavours-readers`) from its sources and code, with pins and examples. |
| todo | U13 | Page: flavours-obsidian | Write `docs/site/parts/30-flavours/20-obsidian-and-hidden.md` (`#flavours-obsidian`) from its sources and code, with pins and examples. |
| todo | U14 | Page: flavours-raw-spans | Write `docs/site/parts/30-flavours/30-raw-blocks-and-spans.md` (`#flavours-raw-spans`) from its sources and code, with pins and examples. |
| todo | U15 | Page: flavours-layout | Write `docs/site/parts/30-flavours/40-layout-typography.md` (`#flavours-layout`) from its sources and code, with pins and examples. |
| todo | U16 | Page: flavours-scripts-fonts | Write `docs/site/parts/30-flavours/50-scripts-and-fonts.md` (`#flavours-scripts-fonts`) from its sources and code, with pins and examples. |
| todo | U17 | Page: tables-widths | Write `docs/site/parts/40-tables/10-markdown-tables-and-widths.md` (`#tables-widths`) from its sources and code, with pins and examples. |
| todo | U18 | Page: tables-cell-tags | Write `docs/site/parts/40-tables/20-cell-tags.md` (`#tables-cell-tags`) from its sources and code, with pins and examples. |
| todo | U19 | Page: tables-csv | Write `docs/site/parts/40-tables/30-csv-tables.md` (`#tables-csv`) from its sources and code, with pins and examples. |
| todo | U20 | Page: calc-inline | Write `docs/site/parts/50-calc-and-code/10-inline-calc.md` (`#calc-inline`) from its sources and code, with pins and examples. |
| todo | U21 | Page: calc-code-blocks | Write `docs/site/parts/50-calc-and-code/20-code-blocks.md` (`#calc-code-blocks`) from its sources and code, with pins and examples. |
| todo | U22 | Page: images-svg | Write `docs/site/parts/60-images-and-diagrams/10-images-and-svg.md` (`#images-svg`) from its sources and code, with pins and examples. |
| todo | U23 | Page: images-diagrams | Write `docs/site/parts/60-images-and-diagrams/20-diagrams.md` (`#images-diagrams`) from its sources and code, with pins and examples. |
| todo | U24 | Page: images-pdf-finishing | Write `docs/site/parts/60-images-and-diagrams/30-crop-shrink-polish.md` (`#images-pdf-finishing`) from its sources and code, with pins and examples. |
| todo | U25 | Page: citations-bib | Write `docs/site/parts/70-citations/10-bibliographies-and-csl.md` (`#citations-bib`) from its sources and code, with pins and examples. |
| todo | U26 | Page: citations-excerpts | Write `docs/site/parts/70-citations/20-excerpts.md` (`#citations-excerpts`) from its sources and code, with pins and examples. |
| todo | U27 | Page: routes-pdf-engines | Write `docs/site/parts/80-routes-and-outputs/10-pdf-engines-and-fallback.md` (`#routes-pdf-engines`) from its sources and code, with pins and examples. |
| todo | U28 | Page: routes-html-css | Write `docs/site/parts/80-routes-and-outputs/20-html-and-css.md` (`#routes-html-css`) from its sources and code, with pins and examples. |
| todo | U29 | Page: routes-slides-ebooks | Write `docs/site/parts/80-routes-and-outputs/30-slides-and-ebooks.md` (`#routes-slides-ebooks`) from its sources and code, with pins and examples. |
| todo | U30 | Page: routes-office-hybrid | Write `docs/site/parts/80-routes-and-outputs/40-office-and-hybrid.md` (`#routes-office-hybrid`) from its sources and code, with pins and examples. |
| todo | U31 | Page: routes-plain-terminal | Write `docs/site/parts/80-routes-and-outputs/50-plain-and-terminal.md` (`#routes-plain-terminal`) from its sources and code, with pins and examples. |
| todo | U32 | Page: projects-parts | Write `docs/site/parts/90-parts-and-projects/10-parts-and-folders.md` (`#projects-parts`) from its sources and code, with pins and examples. |
| todo | U33 | Page: projects-files-headers | Write `docs/site/parts/90-parts-and-projects/20-project-files-and-headers.md` (`#projects-files-headers`) from its sources and code, with pins and examples. |
| todo | U34 | Page: kits-templates | Write `docs/site/parts/100-kits-and-templates/20-templates.md` (`#kits-templates`) from its sources and code, with pins and examples. |
| todo | U35 | Page: config-options | Write `docs/site/parts/110-config-and-security/10-options-and-defaults.md` (`#config-options`) from its sources and code, with pins and examples. |
| todo | U36 | Page: config-global | Write `docs/site/parts/110-config-and-security/20-global-config.md` (`#config-global`) from its sources and code, with pins and examples. |
| todo | U37 | Page: history-backups | Write `docs/site/parts/120-history-and-stamps/10-backups-and-history.md` (`#history-backups`) from its sources and code, with pins and examples. |
| todo | U38 | Page: history-stamps | Write `docs/site/parts/120-history-and-stamps/20-stamps.md` (`#history-stamps`) from its sources and code, with pins and examples. |
| todo | U39 | Page: agents-guide | Write `docs/site/parts/130-agents-and-api/10-agents-guide.md` (`#agents-guide`) from its sources and code, with pins and examples. |
| todo | U40 | Page: agents-json | Write `docs/site/parts/130-agents-and-api/20-json-and-reports.md` (`#agents-json`) from its sources and code, with pins and examples. |
| todo | U41 | Page: agents-python-api | Write `docs/site/parts/130-agents-and-api/30-python-api.md` (`#agents-python-api`) from its sources and code, with pins and examples. |
| todo | U42 | Page: tools-commands-editors | Write `docs/site/parts/140-tools-and-troubleshooting/10-other-commands-and-editors.md` (`#tools-commands-editors`) from its sources and code, with pins and examples. |
| todo | U43 | Page: tools-windows | Write `docs/site/parts/140-tools-and-troubleshooting/20-windows.md` (`#tools-windows`) from its sources and code, with pins and examples. |
| todo | U44 | Page: tools-troubleshooting | Write `docs/site/parts/140-tools-and-troubleshooting/30-troubleshooting-and-doctor.md` (`#tools-troubleshooting`) from its sources and code, with pins and examples. |
| todo | U45 | Page: kits-overview | Write `docs/site/parts/100-kits-and-templates/10-kits.md` (`#kits-overview`) from its sources and code, with pins and examples. |
| todo | U46 | Page: config-security | Write `docs/site/parts/110-config-and-security/30-trust-and-limits.md` (`#config-security`) from its sources and code, with pins and examples. |
| todo | U47 | Page: agents-serve-api | Write `docs/site/parts/130-agents-and-api/40-serve-and-web-ui.md` (`#agents-serve-api`) from its sources and code, with pins and examples. |
| todo | U48 | Page: calc-chemistry | Write `docs/site/parts/50-calc-and-code/30-chemistry-smiles.md` (`#calc-chemistry`) from its sources and code, with pins and examples. |
| todo | U49 | Page: tools-uncovered-flags | Write `docs/site/parts/140-tools-and-troubleshooting/40-uncovered-cli-options.md` (`#tools-uncovered-flags`) from `docs/generated/gaps.md` and code, with pins and examples. |
