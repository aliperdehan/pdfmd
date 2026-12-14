# Outline: the pdfmd knowledge base

Areas are folders under `docs/site/parts/`, numbered in steps of 10. Pages inside each area are numbered in steps of 10 (except `00-about-this-book.md`, which already exists as a draft). Each page lists its title, type (`reference`, `guide`, or `recipe`), permanent `#id`, the old document sections that feed it (using `SOURCES.tsv` line ranges at commit `b4cb9602c3e1`), and the code packages to read.

## `00-start/` — Getting started

1. `00-about-this-book.md` — **About this book** (`guide`, `#start-about`) — *already exists (draft)*
   - Old: `README.md:126-155` (Why), `docs/design/docs-and-4.0.md:1-70`
   - Code: `pdfmd.py`, `lib/pdfmd_docs/`
2. `10-why-and-first-build.md` — **Why pdfmd and your first build** (`guide`, `#start-first-build`)
   - Old: `README.md:126-155` (Why), `README.md:671-710` (One document), `docs/recipes.md:30-40` (1.1), `docs/reference.md:11-29` (Examples)
   - Code: `pdfmd.py`, `lib/pdfmd_run/`, `lib/pdfmd_build/`

## `10-install/` — Installing and updating

Flat files, one family per page. The guide is the short path; each `reference` page owns fetching, listing and removing one family of `--install` kinds (`covers: install:KIND`) and links the feature page that owns its use.

1. `10-install.md` — **Install pdfmd and its tools** (`guide`, `#install-guide`) — the short path; links every family page
   - Old: `README.md:156-545`, `README.md:576-596`, `docs/reference.md:180-193`, `docs/reference.md:616-721`, `docs/reference.md:2762-2777`, `docs/recipes.md:1021-1034`, `docs/design/install.md:1-101`, `docs/design/install.md:107-128`
   - Code: `lib/pdfmd_install/`, `lib/pdfmd_doctor/`, `lib/pdfmd_compat/`
2. `20-no-pandoc-native.md` — **Built-in fallback without Pandoc** (`reference`, `#install-native`)
   - Old: `README.md:597-666`, `docs/reference.md:595-615`, `docs/reference.md:1560-1969`
   - Code: `lib/pdfmd_native/`, `lib/pdfmd_engines/native.py`, `lib/pdfmd_inkmd/`
3. `30-docs-and-completion.md` — **Built-in docs and tab completion** (`reference`, `#install-docs-completion`)
   - Old: `README.md:546-575`, `docs/recipes.md:1015-1020`
   - Code: `lib/pdfmd_docs/`, `lib/pdfmd_help/`, `lib/pdfmd_args/`
4. `40-install-engines.md` — **Pandoc, Typst, Tectonic and the PDF engines** (`reference`, `#install-engines`): pandoc, typst, tectonic, core, core:typst, core:tex, cortex, full; TeX Live, MiKTeX
5. `50-install-fonts-emoji.md` — **Font packs and emoji** (`reference`, `#install-fonts`)
6. `60-install-diagrams.md` — **Diagram renderers** (`reference`, `#install-diagrams`): diagram, d2, dot, resvg, all
7. `70-install-math.md` — **Math renderers** (`reference`, `#install-math`): math, katex, mathjax
8. `80-install-pdf-tools.md` — **PDF tools** (`reference`, `#install-pdf-tools`): pikepdf, qpdf, mutool, mupdf, poppler, ghostscript
9. `90-install-calibre.md` — **Calibre** (`reference`, `#install-calibre`)
10. `100-install-ocr.md` — **OCR languages and batchocr** (`reference`, `#install-ocr`)
11. `110-install-templates-csl-kits.md` — **Installing templates, CSL styles, kits and Eisvogel** (`reference`, `#install-templates-csl-kits`)
12. `120-install-tui-translit.md` — **The interactive setup and transliteration extras** (`reference`, `#install-tui-translit`)
13. `130-install-folders.md` — **Install folders, checksums, dry runs, removal and updates** (`reference`, `#install-folders`)
   - Old (items 4-13): `README.md:156-545`, `docs/design/install.md:1-128`, `docs/reference.md:616-721`; code `lib/pdfmd_install/`, `lib/pdfmd_config/destinations.py`

## `20-basics/` — Everyday building and document discovery

1. `10-finding-documents.md` — **Finding documents and priority** (`reference`, `#basics-finding`)
   - Old: `README.md:711-807`, `docs/reference.md:722-778`, `docs/recipes.md:41-52`, `docs/recipes.md:943-950`
   - Code: `lib/pdfmd_lookup/`, `lib/pdfmd_ranking/`, `lib/pdfmd_direct/`
2. `20-output-names-and-rewrite.md` — **Output filenames and `--no-rewrite`** (`reference`, `#basics-output-names`)
   - Old: `README.md:808-827`, `docs/reference.md:510-520`
   - Code: `lib/pdfmd_output/`, `lib/pdfmd_restore/`
3. `30-check-and-stop-at.md` — **Pre-flight checks (`--check`) and stopping early (`--stop-at`)** (`reference`, `#basics-check-stop`)
   - Old: `README.md:828-883`, `README.md:1743-1855`, `docs/reference.md:1162-1559`, `docs/recipes.md:426-439`
   - Code: `lib/pdfmd_check/`, `lib/pdfmd_chain/`, `lib/pdfmd_assemble/`
4. `40-sections-and-templates.md` — **Building one section and starting from a template** (`reference`, `#basics-sections-templates`)
   - Old: `README.md:1035-1070`, `docs/reference.md:2449-2488`, `docs/recipes.md:91-102`, `docs/recipes.md:113-124`
   - Code: `lib/pdfmd_assemble/`, `lib/pdfmd_templates/`
5. `50-parallel-watch-and-cache.md` — **Whole folders, watching and caching** (`reference`, `#basics-batch-watch-cache`)
   - Old: `README.md:2234-2269`, `docs/reference.md:2927-3338`, `docs/recipes.md:84-90`, `docs/recipes.md:970-995`
   - Code: `lib/pdfmd_batch/`, `lib/pdfmd_watch/`, `lib/pdfmd_cache/`

## `30-flavours/` — Markdown flavours and pdfmd syntax

1. `10-flavours-and-readers.md` — **Flavours and reader selection** (`reference`, `#flavours-readers`)
   - Old: `README.md:3440-3611`, `docs/reference.md:30-179`, `docs/reference.md:1970-2241`, `docs/design/flavour.md:1-90`, `docs/design/flavour.md:189-267`
   - Code: `lib/pdfmd_flavours/`, `lib/pdfmd_reader/`, `lib/pdfmd_rst/`
2. `20-obsidian-and-hidden.md` — **Obsidian syntax, comments and hidden content** (`reference`, `#flavours-obsidian`)
   - Old: `docs/reference.md:390-422`, `docs/design/flavour.md:91-184`
   - Code: `lib/pdfmd_obsidian/`, `lib/pdfmd_comments/`
3. `30-raw-blocks-and-spans.md` — **Raw HTML/LaTeX/Typst/Word, named spans and `\md{}`** (`reference`, `#flavours-raw-spans`)
   - Old: `README.md:3033-3439`, `docs/reference.md:307-343`, `docs/recipes.md:649-684`, `docs/design/calc.md:32-39`
   - Code: `lib/pdfmd_raw/`, `lib/pdfmd_lua/md_macro.lua`
4. `40-layout-typography.md` — **Page breaks, paragraph spacing, indents, bylines and properties** (`reference`, `#flavours-layout`)
   - Old: `docs/reference.md:344-351`, `docs/reference.md:360-389`, `docs/reference.md:423-484`, `docs/reference.md:521-559`, `docs/recipes.md:125-174`, `docs/recipes.md:440-469`
   - Code: `lib/pdfmd_paragraph/`, `lib/pdfmd_page/`, `lib/pdfmd_labels/`, `lib/pdfmd_metadata/`
5. `50-scripts-and-fonts.md` — **Non-Latin scripts, fonts, emoji and transliteration** (`reference`, `#flavours-scripts-fonts`)
   - Old: `docs/reference.md:960-1106`, `docs/recipes.md:905-942`
   - Code: `lib/pdfmd_unicode/`, `lib/pdfmd_tex/`

## `40-tables/` — Tables

1. `10-markdown-tables-and-widths.md` — **Markdown tables, column widths and keeping tables together** (`reference`, `#tables-widths`)
   - Old: `docs/reference.md:499-509`, `docs/reference.md:3339-3414`, `docs/reference.md:3515-3680`, `docs/recipes.md:533-590`, `docs/design/tables.md:1-188`, `docs/design/tables.md:336-397`
   - Code: `lib/pdfmd_tables/`, `lib/pdfmd_lua/table_width.lua`, `lib/pdfmd_lua/table_measure.lua`
2. `20-cell-tags.md` — **Cell tags, row heights and shrinking cells** (`reference`, `#tables-cell-tags`)
   - Old: `docs/reference.md:3415-3514`, `docs/design/tables.md:189-335`
   - Code: `lib/pdfmd_tables/celltags.py`, `lib/pdfmd_lua/cellalign.lua`
3. `30-csv-tables.md` — **CSV/TSV tables and exporting tables** (`reference`, `#tables-csv`)
   - Old: `README.md:2449-2852`, `docs/reference.md:2242-2356`, `docs/reference.md:2373-2391`, `docs/recipes.md:472-532`
   - Code: `lib/pdfmd_tables/`

## `50-calc-and-code/` — Calculations, code blocks and chemistry

1. `10-inline-calc.md` — **Inline calculator (`{=}`, `{ans}`, `{subs}` and `::: calc`)** (`reference`, `#calc-inline`)
   - Old: `README.md:1169-1531`, `docs/reference.md:225-306`, `docs/recipes.md:192-251`, `docs/design/calc.md:1-31`, `docs/design/calc.md:40-64`
   - Code: `lib/pdfmd_calc/`
2. `20-code-blocks.md` — **Code blocks and inline code** (`reference`, `#calc-code-blocks`)
   - Old: `README.md:2937-2955`, `docs/reference.md:2357-2372`, `docs/recipes.md:593-604`
   - Code: `lib/pdfmd_lua/code.lua`
3. `30-chemistry-smiles.md` — **Chemistry, mhchem and SMILES** (`reference`, `#calc-chemistry`)
   - Old: `docs/design/container.md:1-58`, `docs/generated/gaps.md:72-80`
   - Code: `lib/pdfmd_chem/`, `lib/pdfmd_mhchem/`, `lib/pdfmd_smiles/`

## `60-images-and-diagrams/` — Images, diagrams and PDF finishing

1. `10-images-and-svg.md` — **Images, SVG, remote images and figures that fit** (`reference`, `#images-svg`)
   - Old: `README.md:2956-2973`, `docs/reference.md:566-594`, `docs/recipes.md:605-620`, `docs/design/routes.md:182-203`
   - Code: `lib/pdfmd_images/`, `lib/pdfmd_pdfimages/`
2. `20-diagrams.md` — **Diagrams written as code** (`reference`, `#images-diagrams`)
   - Old: `README.md:2974-3017`, `docs/recipes.md:635-648`
   - Code: `lib/pdfmd_filters/`, `lib/pdfmd_engines/`
3. `30-crop-shrink-polish.md` — **Cropping, shrinking, bookmarks and PDF finishing** (`reference`, `#images-pdf-finishing`)
   - Old: `README.md:884-942`, `README.md:987-1034`, `README.md:2054-2071`, `docs/recipes.md:621-634`, `docs/recipes.md:951-967`
   - Code: `lib/pdfmd_crop/`, `lib/pdfmd_shrink/`, `lib/pdfmd_polish/`, `lib/pdfmd_attach/`

## `70-citations/` — Citations, bibliographies and excerpts

1. `10-bibliographies-and-csl.md` — **Bibliographies, CSL styles and outside-project files** (`reference`, `#citations-bib`)
   - Old: `README.md:2853-2882`, `docs/reference.md:2597-2617`, `docs/recipes.md:333-344`, `docs/design/citations.md:1-80`, `docs/design/citations.md:102-125`
   - Code: `lib/pdfmd_bibliography/`, `lib/pdfmd_cite/`, `lib/pdfmd_fullcite/`
2. `20-excerpts.md` — **Excerpts** (`reference`, `#citations-excerpts`)
   - Old: `README.md:1856-1871`, `docs/design/citations.md:81-101`
   - Code: `lib/pdfmd_excerpts/`

## `80-routes-and-outputs/` — Output routes and engines

1. `10-pdf-engines-and-fallback.md` — **PDF engines, fallback chain and math in WeasyPrint** (`reference`, `#routes-pdf-engines`)
   - Old: `docs/reference.md:485-498`, `docs/reference.md:560-565`, `docs/reference.md:779-959`, `docs/recipes.md:69-83`, `docs/design/routes.md:1-136`, `docs/design/routes.md:208-244`, `docs/design/container.md:59-136`
   - Code: `lib/pdfmd_engines/`, `lib/pdfmd_routing/`
2. `20-html-and-css.md` — **HTML output, CSS and covers** (`reference`, `#routes-html-css`)
   - Old: `README.md:2883-2936`, `docs/reference.md:1107-1147`, `docs/recipes.md:754-765`
   - Code: `lib/pdfmd_html/`, `lib/pdfmd_css/`
3. `30-slides-and-ebooks.md` — **Slides (Beamer, Typst, Reveal.js) and e-books** (`reference`, `#routes-slides-ebooks`)
   - Old: `README.md:2197-2233`, `docs/reference.md:1148-1161`, `docs/recipes.md:766-779`, `docs/design/routes.md:137-181`
   - Code: `lib/pdfmd_engines/`
4. `40-office-and-hybrid.md` — **Word, OpenDocument, editable PDFs and PDF-to-Markdown** (`reference`, `#routes-office-hybrid`)
   - Old: `README.md:1611-1742`, `README.md:1872-2053`, `README.md:3018-3032`, `docs/reference.md:3903-3917`, `docs/recipes.md:701-753`, `docs/recipes.md:812-849`
   - Code: `lib/pdfmd_office/`, `lib/pdfmd_hybrid/`, `lib/pdfmd_attach/`
5. `50-plain-and-terminal.md` — **Plain Markdown (`gfm`), plain text, ANSI and ASCII** (`reference`, `#routes-plain-terminal`)
   - Old: `README.md:1071-1168`, `README.md:1532-1610`, `docs/recipes.md:53-68`, `docs/recipes.md:175-191`, `docs/recipes.md:780-811`
   - Code: `lib/pdfmd_flat/`, `lib/pdfmd_ansi/`, `lib/pdfmd_view/`

## `90-parts-and-projects/` — Multi-file documents and project structure

1. `10-parts-and-folders.md` — **Parts books and folders of chapters** (`reference`, `#projects-parts`)
   - Old: `README.md:2270-2448`, `docs/reference.md:2392-2448`, `docs/recipes.md:354-425`
   - Code: `lib/pdfmd_parts/`, `lib/pdfmd_assemble/`
2. `20-project-files-and-headers.md` — **Project files, header includes and LaTeX packages** (`reference`, `#projects-files-headers`)
   - Old: `README.md:4053-4209`, `docs/reference.md:194-224`, `docs/recipes.md:252-305`, `docs/recipes.md:345-353`
   - Code: `lib/pdfmd_metadata/`, `lib/pdfmd_tex/`

## `100-kits-and-templates/` — Kits and Pandoc templates

1. `10-kits.md` — **Kits and engine cards** (`reference`, `#kits-overview`)
   - Old: `README.md:4210-4420`, `docs/reference.md:4100-4342`, `docs/design/kits.md:1-71`, `docs/design/kits.md:95-153`, `docs/design/container.md:1-58`
   - Code: `lib/pdfmd_kits/`, `lib/pdfmd_kitset/`
2. `20-templates.md` — **Pandoc templates and Eisvogel** (`reference`, `#kits-templates`)
   - Old: `docs/reference.md:3681-3790`, `docs/templates.md:1-64`, `docs/design/kits.md:72-94`
   - Code: `lib/pdfmd_templates/`

## `110-config-and-security/` — Options, configuration and security

1. `10-options-and-defaults.md` — **Front-matter `pdfmd-options`, Pandoc pass-through and disabling defaults** (`reference`, `#config-options`)
   - Old: `README.md:3612-3950`, `docs/reference.md:352-359`, `docs/reference.md:3791-3902`, `docs/recipes.md:103-112`, `docs/recipes.md:306-332`, `docs/recipes.md:1102-1127`
   - Code: `lib/pdfmd_setup/`, `lib/pdfmd_args/`, `lib/pdfmd_metadata/`
2. `20-global-config.md` — **Global config file and `--setup`** (`reference`, `#config-global`)
   - Old: `README.md:3951-4052`, `docs/reference.md:2489-2512`, `docs/recipes.md:1035-1048`
   - Code: `lib/pdfmd_config/`, `lib/pdfmd_setup/`
3. `30-trust-and-limits.md` — **Trusted folders, Lua trust and document resource limits** (`reference`, `#config-security`)
   - Old: `docs/reference.md:2581-2596`, `docs/reference.md:2618-2761`, `docs/design/security.md:1-97`, `docs/design/security.md:515-541`
   - Code: `lib/pdfmd_config/`, `lib/pdfmd_filters/`

## `120-history-and-stamps/` — Backups, history and build stamps

1. `10-backups-and-history.md` — **Automatic backups and version history** (`reference`, `#history-backups`)
   - Old: `README.md:4421-4498`, `docs/reference.md:3918-3940`, `docs/reference.md:4033-4099`, `docs/recipes.md:850-885`
   - Code: `lib/pdfmd_history/`
2. `20-stamps.md` — **Build-provenance stamping (`--stamp`)** (`reference`, `#history-stamps`)
   - Old: `docs/reference.md:3941-4032`, `docs/recipes.md:886-904`
   - Code: `lib/pdfmd_stamp/`, `lib/pdfmd_buildinfo/`

## `130-agents-and-api/` — Agents, JSON, Python API and local server

1. `10-agents-guide.md` — **Using pdfmd from an AI agent** (`guide`, `#agents-guide`)
   - Old: `docs/agents.md:1-450`, `docs/reference.md:2513-2580`, `docs/design/agents.md:1-53`, `docs/design/agents.md:119-124`, `docs/design/agents.md:153-224`
   - Code: `lib/pdfmd_profile/`, `lib/pdfmd_result/`, `lib/pdfmd_report/`
2. `20-json-and-reports.md` — **JSON build results and reports** (`reference`, `#agents-json`)
   - Old: `docs/reference.md:2778-2926`, `docs/design/agents.md:125-152`
   - Code: `lib/pdfmd_result/`, `lib/pdfmd_report/`
3. `30-python-api.md` — **Python API** (`reference`, `#agents-python-api`)
   - Old: `README.md:2072-2090`, `docs/recipes.md:1049-1063`
   - Code: `pdfmd.py`
4. `40-serve-and-web-ui.md` — **Local server (`--serve`), `--api` and the web UI** (`reference`, `#agents-serve-api`)
   - Old: `README.md:2091-2139`, `docs/design/agents.md:54-94`, `docs/design/colophon.md:1-93`
   - Code: `lib/pdfmd_serve/`, `lib/pdfmd_web/`

## `140-tools-and-troubleshooting/` — Other tools, Windows and troubleshooting

1. `10-other-commands-and-editors.md` — **Other command names, terminal editor and VS Code** (`reference`, `#tools-commands-editors`)
   - Old: `README.md:943-986`, `README.md:2140-2196`, `docs/recipes.md:996-1014`
   - Code: `lib/pdfmd_edit/`, `lib/pdfmd_bridge/`
2. `20-windows.md` — **Windows environment problems and fixes** (`guide`, `#tools-windows`)
   - Old: `docs/windows.md:1-198`
   - Code: `lib/pdfmd_compat/`, `lib/pdfmd_doctor/`
3. `30-troubleshooting-and-doctor.md` — **Troubleshooting and `--doctor`** (`guide`, `#tools-troubleshooting`)
   - Old: `docs/recipes.md:1064-1101`
   - Code: `lib/pdfmd_doctor/`, `lib/pdfmd_log/`
4. `40-uncovered-cli-options.md` — **Tool-path overrides and remaining CLI flags** (`reference`, `#tools-uncovered-flags`)
   - Old: `docs/generated/gaps.md:89-103` (`--add-to-path`, `--ascii-stdio`, `--chrome-path`, `--dot-path`, `--ghostscript-path`, `--mmdc-path`, `--mutool-path`, `--no-attach-csl`, `--no-stamp-output`, `--poppler-path`, `--remove-from-path`, `--show-user-path`, `--soffice-path`, `--stamp-pdf-metadata`, `--typst-path`)
   - Code: `lib/pdfmd_args/`, `lib/pdfmd_setup/`

## Items with no home in feature pages

- **Licence and bundled third-party notices** (`README.md:4508-4515`, `docs/reference.md:4343-4352`): administrative notices that stay in `README.md` and `LICENSE*`.
- **Unbuilt design proposals**: `docs/design/security.md:98-514` (`--security basic|default|strict`), `docs/design/install.md:102-106` (lean install), `docs/design/routes.md:204-207` (Quarto beyond whole-file), `docs/design/flavour.md:185-188` (proposed dialects), `docs/design/colophon.md:54-84` (unbuilt GUI plans), and `docs/design/docs-and-4.0.md:46-55` (4.0 gate list). Per `GEMINI.md`, unbuilt proposals are omitted from feature pages.
