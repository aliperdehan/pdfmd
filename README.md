<h1>
  <img alt="" src="https://raw.githubusercontent.com/aliperdehan/pdfmd/main/docs/brand/logo.gif" width="96" height="96" align="middle">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/aliperdehan/pdfmd/main/docs/brand/letters-dark.svg">
    <img alt="pdfmd" src="https://raw.githubusercontent.com/aliperdehan/pdfmd/main/docs/brand/letters.svg" height="64" align="middle">
  </picture>
</h1>

[![Test and publish](https://github.com/aliperdehan/pdfmd/actions/workflows/publish.yml/badge.svg)](https://github.com/aliperdehan/pdfmd/actions/workflows/publish.yml) [![PyPI](https://img.shields.io/pypi/v/pdfmd-cli)](https://pypi.org/project/pdfmd-cli/)

**One command from Markdown to a good-looking PDF.** `pdfmd` wraps [Pandoc](https://pandoc.org) and supplies the
defaults you would otherwise repeat on every build: Unicode-ready engines with fallback, clean margins and fonts, the
right Markdown dialect per file, project source/metadata/preamble/filter discovery, and matching output routes for Word,
OpenDocument, HTML, Typst and slides. It also ships an inline calculator, CSV/Excel table embedding, reusable kits,
and PDFs that carry their own restorable source. It comes with [Colophon](#colophon), an editor that shows the
live view or the finished PDF beside your text, and is fully compatible with
[MDZip](https://github.com/mdzip-project/mdzip-spec).

<!-- contents -->
**Contents:** [Quick start](#quick-start) · [What sets pdfmd apart](#what-sets-pdfmd-apart) · [Common commands](#common-commands) · [Colophon](#colophon) · [Documentation](#documentation) · [Contributing](#contributing) · [License](#license)

<details>
<summary>All the sections</summary>

- [Quick start](#quick-start)
- [What sets pdfmd apart](#what-sets-pdfmd-apart)
- [Common commands](#common-commands)
- [Colophon](#colophon)
- [Documentation](#documentation)
- [Contributing](#contributing)
- [License](#license)

</details>
<!-- /contents -->

## Quick start

Install the CLI (Python 3.9+, MIT OR Apache-2.0):

```sh
pip install pdfmd-cli
```

On macOS you can also use Homebrew (`brew install aliperdehan/tap/pdfmd`). No Pandoc or TeX yet? Run
`pdfmd --install full` to fetch Pandoc, Typst and core fonts (53 to 77 MB), or `pdfmd --install` to inspect every
optional download first — see the [install catalogue](docs/generated/install.md) and the full
[install guide](docs/reference.md#install).

Then build a document:

```console
$ pdfmd lecture
FOUND     metadata: metadata.yaml + preamble.tex
DEFAULTS  margin 1in, font STIX Two Text, code in Monaspace Neon, title from heading
AUTO: READER. Use --verbose to see in full
OK    lecture.md > lecture.pdf  (lualatex)
```

In a folder with one Markdown file, bare `pdfmd` builds it. Run `pdfmd --doctor` to check installed engines, fonts
and tools, or `pdfmd --setup` to set your own defaults. Without Pandoc or a PDF engine, `pdfmd` falls back to its
built-in renderer ([details](docs/reference.md#no-pandoc-the-built-in-fallback)).

<p align="center">
  <img src="https://raw.githubusercontent.com/aliperdehan/pdfmd/main/docs/lecture.png" width="560" alt="lecture.md rendered to PDF">
</p>

That PDF came from [`examples/lecture.md`](https://github.com/aliperdehan/pdfmd/blob/main/examples/lecture.md), plain
Markdown with no front matter and no configuration.

## What sets pdfmd apart

- **Per-document defaults and project discovery.** Files without front matter are read as GitHub-flavoured Markdown;
  files with front matter, citations, raw LaTeX or grid tables are read as Pandoc Markdown. `pdfmd` picks up local
  `metadata.yaml`, `preamble.tex`, `<name>.lua`, `.bib`, `.csl` and CSS files automatically, with `--no-auto` and
  `pdfmd-options:` to override any piece ([reference](docs/reference.md#what-it-does-automatically)).
- **Inline calculator and `\md{}`.** Evaluate inline calculations (`2026 - 2006` `{=}`) and multi-line `::: calc`
  blocks with units, rounding, named constants, substitution steps and typeset maths, right inside Markdown
  ([reference](docs/reference.md#calculations-inside-the-text--ans-and--calc)).
- **Routes across formats.** Build the same document to PDF (LuaLaTeX, XeLaTeX, Tectonic, pdfLaTeX, Typst,
  WeasyPrint, Chrome), Word (`.docx`), OpenDocument (`.odt`), HTML, Beamer/Typst slides, GFM, plain text, ANSI
  terminal output or ASCII — keeping page setup, fonts and LaTeX where supported
  ([reference](docs/reference.md#word-and-opendocument-output)).
- **Tables straight from data.** Embed CSV and Excel sheets with `::: {.csv}` / `{.tsv}` divs, repair broken pipe
  tables, pin column widths and row heights, or extract existing tables back to CSV
  ([reference](docs/reference.md#tables-straight-from-a-csv-file)).
- **Reusable kits.** Bundle house styles, templates, preambles, Lua filters, fonts and engine cards as shareable kits
  (`--kit`, `--kits`, `--install kit:SOURCE`) ([reference](docs/reference.md#kits)).
- **The whole project in one file.** Pack the text, pictures, settings and build history into an `.mdz`, and build
  straight from it. It is an ordinary ZIP, and [MDZip](https://github.com/mdzip-project/mdzip-spec) files open too
  ([reference](docs/reference.md#mdzip)). A PDF can carry its own source as well (`--attach-source`, `--restore`)
  ([reference](docs/reference.md#the-pdf-carries-its-own-source)).
- **Multi-file books, checks and history.** Build a whole folder (`-b`, `-r`), split long documents into parts
  (`report#methods`), run pre-flight checks (`--check`, `--check-fonts`, `--check-docx`), and keep automatic backups
  and versioned build notes ([reference](docs/reference.md#project-files)).

## Common commands

| Task | Command |
| --- | --- |
| Build a PDF, and open it when it is done | `pdfmd` · `pdfmd report.md` · `pdfmd report.mdz` · `pdfmd report --open` |
| Watch and rebuild on every save | `pdfmd report -w` |
| Build a Word or HTML file | `pdfmd report --to docx` · `--to html` |
| Build slides: Beamer PDF, PowerPoint, web page | `pdfmd talk -p` · `--to pptx` · `--to revealjs -o talk.html` |
| Build one section or part | `pdfmd thesis#methods` · `pdfmd thesis@methods` · `pdfmd @methods`|
| Build every document in a folder, or join them | `pdfmd notes -b` · `pdfmd chapters -r -o book.pdf` |
| Check links, citations, figures and syntax | `pdfmd report --check` |
| Inspect dependencies and effective settings | `pdfmd --doctor` · `pdfmd report --verbose` |
| Embed source inside the PDF, then restore it | `pdfmd report --attach-source` · `pdfmd --restore report.pdf` |
| Convert a PDF back to Markdown | `pdfmd paper.pdf --to md` |
| Open the studio in the browser / ask the JSON API | `pdfmd --serve` · `pdfmd --api GET /api/project` |
| Read this version's manual offline | `pdfmd --doc` · `pdfmd --doc search PDFMD_NO_PROMPT` |

For worked examples of these tasks, see [`docs/recipes.md`](docs/recipes.md). For unattended automation and the
`--json` build receipt, see [`docs/agents.md`](docs/agents.md) and `pdfmd --help agent`.

## Colophon

Colophon is the companion editor and live PDF reader built on top of `pdfmd`'s server core (`lib/pdfmd_serve/`).
You write on one side; the other shows the live view as you type, or the PDF that `pdfmd` built.

<p align="center">
  <img src="https://raw.githubusercontent.com/aliperdehan/pdfmd/main/docs/colophon-mac.png" width="760" alt="Colophon on the Mac: Markdown on the left, the PDF built from it on the right">
</p>

- **[macOS app (`gui/mac/README.md`)](gui/mac/README.md)** — a native AppKit editor with the live view, an equation popup,
  and a PDF reader that also annotates.
- **[Windows shell (`gui/win/README.md`)](gui/win/README.md)** — a native Windows desktop shell hosting the shared
  web UI over WebView2.
- **[Web UI (`gui/web/README.md`)](gui/web/README.md)** — the studio: the same editor in your browser, served locally by
  `pdfmd --serve` (CodeMirror 6 and pdf.js):

<p align="center">
  <img src="https://raw.githubusercontent.com/aliperdehan/pdfmd/main/docs/colophon-web.png" width="760" alt="Colophon in the browser: the project's files, the text and the live view">
</p>

## Documentation

The offline documentation ships with every wheel and zipapp (`pdfmd --doc`):

| Document | What is inside |
| --- | --- |
| [`docs/recipes.md`](docs/recipes.md) | Fifteen task-by-task chapters ("how do I…") with runnable commands |
| [`docs/reference.md`](docs/reference.md) | Full manual and edge-case reference (everything previously in this README plus format/API specs) |
| [`docs/agents.md`](docs/agents.md) | Short guide for programs and AI assistants running `pdfmd` |
| [`docs/windows.md`](docs/windows.md) | Troubleshooting Windows environment, fonts, paths and shells |
| [`docs/templates.md`](docs/templates.md) | Sharing and installing Pandoc templates and CSL styles |
| [`docs/generated/`](docs/generated/README.md) | Auto-generated inventories: [options](docs/generated/options.md), [settings & keys](docs/generated/settings.md), [help topics](docs/generated/help-topics.md), [diagnostic IDs](docs/generated/diagnostics.md), [install catalogue](docs/generated/install.md), [coverage gaps](docs/generated/gaps.md) |
| [`CHANGELOG.md`](CHANGELOG.md) | Release and commit history |

Short CLI help is built in too: `pdfmd --help` (one screen), `pdfmd --help TOPIC` (for example `tables`, `output`,
`source`, `agent`, `setup`), and `pdfmd --help all`.

## Contributing

Fixes, features and kits are welcome: [`CONTRIBUTING.md`](https://github.com/aliperdehan/pdfmd/blob/main/CONTRIBUTING.md) says how.

## License

pdfmd is available under your choice of the [MIT License](LICENSE-MIT) or the [Apache License 2.0](LICENSE-APACHE).
Vendored components, including inkmd and PyYAML, carry their own licence files.

`lib/pdfmd_mhchem/` is a Python port of Martin Hensel's
[mhchemParser](https://github.com/mhchem/mhchemParser) (the parser of mhchem's `\ce` and `\pu` that MathJax and KaTeX
use) and keeps its [Apache License 2.0](https://github.com/aliperdehan/pdfmd/blob/main/lib/pdfmd_mhchem/LICENSE).
