---
title: "Diagram renderers: D2, Graphviz and resvg"
type: reference
summary: How to install the tools that draw ```d2 and ```dot blocks (D2, Graphviz as WebAssembly, resvg), where they go, and how to remove them.
covers:
  - install:diagram
  - install:diagram:d2
  - install:diagram:dot
  - install:diagram:resvg
  - install:diagram:all
status: draft
code:
  - lib/pdfmd_install/catalogue.py:58-101@17a50ee5f4cf
  - lib/pdfmd_install/__init__.py:204-275@2ea71887cbe0
  - lib/pdfmd_install/__init__.py:496-524@2ea71887cbe0
  - lib/pdfmd_install/__init__.py:538-722@2ea71887cbe0
  - lib/pdfmd_install/__init__.py:1037-1060@2ea71887cbe0
  - lib/pdfmd_install/__init__.py:1222-1262@2ea71887cbe0
  - lib/pdfmd_install/destinations.py:47-71@2ea71887cbe0
  - lib/pdfmd_config/destinations.py:14-28@2ea71887cbe0
  - lib/pdfmd_config/destinations.py:84-99@2ea71887cbe0
  - lib/pdfmd_engines/native.py:24-38@2ea71887cbe0
  - lib/pdfmd_engines/tools.py:507-537@2ea71887cbe0
  - lib/pdfmd_lua/diagram.lua:33-41@17a50ee5f4cf
  - lib/pdfmd_lua/diagram.lua:160-228@2ea71887cbe0
  - lib/pdfmd_lua/graphviz.cjs:1-58@2ea71887cbe0
  - lib/pdfmd_images/svg.py:17-18@2ea71887cbe0
  - lib/pdfmd_images/svg.py:185-222@2ea71887cbe0
  - lib/pdfmd_filters/__init__.py:840-857@2ea71887cbe0
  - lib/pdfmd_doctor/__init__.py:340-360@2ea71887cbe0
---
# Diagram renderers: D2, Graphviz and resvg {#install-diagrams}

`pdfmd` draws ` ```d2 ` and ` ```dot ` blocks with external tools: D2 for `d2` blocks, Graphviz for `dot` and
`graphviz` blocks. This page covers every diagram-related `pdfmd --install` kind, where the files go, how to remove
them, and the node requirement for the WebAssembly Graphviz. How the tools are used when building a document is
described on the [diagram blocks page](#images-diagrams) (not written yet; see the notes at the end of this page).

The tools are downloaded, not pip-installed. `pdfmd` puts them in its own data folders and appends those folders
behind your `PATH`, so a `d2`, `dot` or `resvg` you installed yourself always wins.

## `diagram` (bare): the list, nothing installed

- **What it is:** A listing, not an install. `pdfmd --install diagram` prints the diagram kinds with their size,
  source, target folder and removal note, then the line `Install all: pdfmd --install diagram:all`. It fetches
  nothing.
- **When to use it:** To see what the diagram tools are and what they would cost before installing any of them.
- **What it needs:** Nothing.
- **What it changes:** Nothing.
- **Removal:** Not applicable.
- **Platform differences:** None; the list is the same everywhere.
- **Failure notes:** None.

```text
$ python3 scripts/pdfmd --install diagram
Diagram tools (nothing installed):
Kind | Size | Fetch / source | Target | Removal
diagram:resvg | about 3 MB download | download: linebender/resvg GitHub release | $S/data/pdfmd/bin | delete resvg in tools folder
diagram:d2 | about 17 MB download | download: terrastruct/d2 GitHub release | $S/data/pdfmd/bin | delete d2 in tools folder
diagram:dot | about 2 MB, plus node if needed | download: @hpcc-js/wasm-graphviz (npm); nodejs.org if needed | $S/data/pdfmd/graphviz + $S/data/pdfmd/bin | delete graphviz folder and its launchers (shared node may be kept)
diagram:all | about 22 MB, plus node if needed | download: D2/resvg GitHub releases, Graphviz npm; nodejs.org if needed | $S/data/pdfmd/graphviz + $S/data/pdfmd/bin | delete graphviz folder and its launchers, d2 and resvg in tools folder
Install all: pdfmd --install diagram:all
```

In the example outputs on this page, `$S` is a scratch folder used as `XDG_DATA_HOME`. By default pdfmd's data root is
`~/.local/share/pdfmd` on Linux and macOS (`$XDG_DATA_HOME/pdfmd` if that variable is set) and `%LOCALAPPDATA%\pdfmd` on
Windows. The `bin` part is the tools folder (`--tools-dir` or `--diagram-dir` override it; see
[Install folders](#install-folders) below).
## `diagram:d2`: the D2 diagram tool

- **What it is:** Downloads the latest D2 release binary from `github.com/terrastruct/d2`. D2 draws diagrams from
  the `d2` language; `pdfmd` uses it for ` ```d2 ` blocks.
- **When to use it:** When you write ` ```d2 ` blocks and have no D2 on `PATH`.
- **What it needs:** Network access to GitHub, and a platform D2 publishes: Linux, macOS or Windows on `x86_64` or
  `aarch64`.
- **What it installs and where:** About 17 MB download (`d2-<tag>-<target>.tar.gz`). `pdfmd` checks the file
  against the SHA-256 digest GitHub lists for the release (if GitHub lists no digest, it continues unchecked and
  emits `NOTE  no checksum was available for this download, so it could not be verified`), extracts `d2` (or
  `d2.exe`) from the archive's `bin` folder into the diagram tools folder (`--diagram-dir` if set, otherwise
  `--tools-dir`, otherwise `bin` under the data root), and runs `d2 --version` to confirm it works.
- **Removal:** Delete the `d2` (or `d2.exe`) file from the tools folder. There is no `--uninstall` for it.
- **Platform differences:** The asset name follows your OS and architecture (`d2-<tag>-linux-amd64.tar.gz`,
  `d2-<tag>-macos-arm64.tar.gz`, `d2-<tag>-windows-amd64.tar.gz` and so on; all are `.tar.gz`). A release with no
  asset for your platform is reported as an error.
- **Failure notes:** If GitHub's release list cannot be read, `pdfmd` prints `Could not read D2's release list
  (...). Install it yourself: https://d2lang.com/tour/install`. If no release matches your platform it prints
  `No D2 release is listed for <system> <machine>`. A failed download or extraction prints `Could not install D2
  (...)`. If `d2 --version` fails, it prints `D2 was downloaded to <target> but does not run here: <problem>`. On
  success it prints `Installed D2 ... in <folder> (used when no other d2 is on PATH; delete the file to remove it).
  A PDF or Word diagram is converted from D2's SVG by the shared SVG chain (including Typst and resvg).`

D2 writes SVG. For a PDF or Word document, `pdfmd` converts that SVG with the shared SVG converter chain
(`rsvg-convert`, `inkscape`, `cairosvg`, `svglib`, LibreOffice, Typst, `resvg`, in that order); see
[SVG conversion](#images-svg).

```text
$ python3 scripts/pdfmd --install diagram:d2 --dry-run
Optional pieces (bare group names list choices; nothing is fetched by this table):

Kind | Size | Fetch / source | Target | Removal
diagram:d2 | about 17 MB download | download: terrastruct/d2 GitHub release | $S/data/pdfmd/bin | delete d2 in tools folder

Install: pdfmd --install KIND. Use the Python running pdfmd for pip removal (python -m pip).
Downloaded tools have no general --uninstall; delete only the named tool or folder. Shared node can stay.
```

## `diagram:dot`: Graphviz as WebAssembly

- **What it is:** Downloads `@hpcc-js/wasm-graphviz` from the npm registry: Graphviz compiled to WebAssembly, one
  about 2 MB script, pinned to version 1.29.2 with a fixed SHA-256 in `pdfmd`. `pdfmd` unpacks `dist/index.js`,
  `package.json` and `LICENSE` into a `1.29.2` folder under the Graphviz folder (`--graphviz-dir` if set,
  otherwise `graphviz` under the data root), copies its own runner script `graphviz.cjs` there, and writes
  launchers for the eight layout commands (`dot`, `neato`, `fdp`, `sfdp`, `circo`, `twopi`, `osage`, `patchwork`)
  into the tools folder. Each launcher runs `node graphviz.cjs --lib <folder> --engine <name>`.
- **When to use it:** When you write ` ```dot ` or ` ```graphviz ` blocks and have no Graphviz on `PATH`. This is
  the Graphviz `pdfmd` can install without admin rights on macOS and Linux, where no native Graphviz download is
  offered.
- **What it needs:** Node.js on `PATH`. If node is missing, `pdfmd` fetches it (see the node notes below).
- **What it installs and where:** About 2 MB for the WebAssembly package, plus about 30 MB download and 120 MB on
  disk for node if node is not already on `PATH`. The package goes to the Graphviz folder; the launchers go to the
  diagram tools folder (`--diagram-dir`, otherwise `--tools-dir`, otherwise `bin` under the data root). After
  installing, `pdfmd` tests the launchers by drawing `digraph { a -> b }` with `-Tsvg` (60 second limit).
- **Removal:** Delete the launchers and the Graphviz folder. Node can stay: it is shared with other `pdfmd` tools.
- **Platform differences:** Launchers are `.cmd` files on Windows and `sh` scripts on macOS and Linux. The
  WebAssembly package is the same everywhere.
- **Failure notes:** If the `pdfmd_lua` package is missing, `pdfmd` prints an error: `--install diagram:dot needs
  the pdfmd_lua package (a full install of pdfmd-cli)`. A failed download or extraction prints `Could not install
  Graphviz (...). Install it yourself: brew install graphviz | apt install graphviz`. If no node release matches
  your platform, it prints `No node release is listed for <system> <machine>. Install node yourself: <hint>` (the
  hint is `brew install node`, `winget install OpenJS.NodeJS.LTS` or `sudo apt install nodejs (or your package
  manager)`). If the test drawing fails, it prints `Graphviz was installed in <target> but did not draw a graph here:
  <problem>`. On success it prints `Installed Graphviz 1.29.2 in <target>: \`dot\`, \`neato\` and the other layout
  commands are in <diagram folder> (used when no other is on PATH; delete them and the folder to remove). They write
  SVG; a PDF or Word diagram is converted from it by the shared SVG chain (including Typst and resvg).`

This Graphviz writes SVG only, not PDF or PNG directly. `pdfmd` asks it for SVG and converts that for PDF and Word
(see [SVG conversion](#images-svg)). Label boxes are sized with Graphviz's own font estimate rather than the
fonts installed on your machine, so a box can differ by a couple of percent from the real Graphviz tool.

```text
$ python3 scripts/pdfmd --install diagram:dot --dry-run
Optional pieces (bare group names list choices; nothing is fetched by this table):

Kind | Size | Fetch / source | Target | Removal
diagram:dot | about 2 MB, plus node if needed | download: @hpcc-js/wasm-graphviz (npm); nodejs.org if needed | $S/data/pdfmd/graphviz + $S/data/pdfmd/bin | delete graphviz folder and its launchers (shared node may be kept)

Install: pdfmd --install KIND. Use the Python running pdfmd for pip removal (python -m pip).
Downloaded tools have no general --uninstall; delete only the named tool or folder. Shared node can stay.
```
## `diagram:resvg`: SVG to PNG conversion

- **What it is:** Downloads the latest `resvg` release binary from `github.com/linebender/resvg`. `resvg` converts
  SVG to PNG; `pdfmd` uses it as the last converter in the SVG chain.
- **When to use it:** When you need SVG-to-PNG conversion and have no other converter on `PATH`. The install note
  says it converts SVG to PNG without Homebrew, so it is the easy option on macOS.
- **What it needs:** Network access to GitHub, and a release asset for your OS and architecture that carries a
  SHA-256 digest. `pdfmd` refuses to download when GitHub lists no such file or no digest.
- **What it installs and where:** About 3 MB download (`resvg-macos-aarch64.zip`, `resvg-linux-x86_64.tar.gz`,
  `resvg-win-x86_64.zip` and similar; source archives are never chosen). `pdfmd` verifies the SHA-256 GitHub lists,
  extracts `resvg` (or `resvg.exe`) into the diagram tools folder (`--diagram-dir`, otherwise `--tools-dir`,
  otherwise `bin` under the data root), and runs `resvg --version`.
- **Removal:** Delete the `resvg` (or `resvg.exe`) file from the tools folder. There is no `--uninstall` for it.
- **Platform differences:** The asset name follows your OS and architecture; only `x86_64` and `aarch64` are
  covered. Linux assets are `.tar.gz`, macOS and Windows assets are `.zip`.
- **Failure notes:** If no matching release asset with a SHA-256 is listed, `pdfmd` prints `No resvg release with a
  SHA-256 is listed for this OS/architecture; see https://github.com/linebender/resvg/releases`. A failed download
  or extraction prints `Could not install resvg (...)`. If `resvg --version` fails, it prints `resvg was downloaded
  to <target> but does not run here`. On success it prints `Installed <version> in <diagram folder> (used when no
  other resvg is on PATH; delete the file to remove it). Converts SVG to PNG without Homebrew.`

`resvg` always writes PNG. When `pdfmd` needs a PDF from an SVG, `resvg` produces a PNG as a fallback.

```text
$ python3 scripts/pdfmd --install diagram:resvg --dry-run
Optional pieces (bare group names list choices; nothing is fetched by this table):

Kind | Size | Fetch / source | Target | Removal
diagram:resvg | about 3 MB download | download: linebender/resvg GitHub release | $S/data/pdfmd/bin | delete resvg in tools folder

Install: pdfmd --install KIND. Use the Python running pdfmd for pip removal (python -m pip).
Downloaded tools have no general --uninstall; delete only the named tool or folder. Shared node can stay.
```

## `diagram:all`: all three at once

- **What it is:** Installs D2, Graphviz (WebAssembly) and `resvg` in that order. (Bare `diagram` only lists them
  and installs nothing.)
- **When to use it:** On a fresh machine when you want every diagram tool in one command.
- **What it needs:** The requirements of each tool: GitHub access, and node for the Graphviz part (fetched if
  missing).
- **What it installs and where:** About 22 MB total (D2 about 17 MB, Graphviz about 2 MB, `resvg` about 3 MB), plus
  node if node is not on `PATH`. Each piece goes to its own target: D2, `resvg` and the Graphviz launchers to the
  diagram tools folder, and the Graphviz package to the Graphviz folder.
- **Removal:** Delete the Graphviz folder, `d2`, `resvg` and the eight Graphviz launchers (`dot`, `neato`, `fdp`,
  `sfdp`, `circo`, `twopi`, `osage`, `patchwork`) in the tools folder. Node can stay.
- **Platform differences:** Follows each tool's platform rules.
- **Failure notes:** Runs all three installers even if an earlier one fails; returns failure if any of them failed.

```text
$ python3 scripts/pdfmd --install diagram:all --dry-run
Optional pieces (bare group names list choices; nothing is fetched by this table):

Kind | Size | Fetch / source | Target | Removal
diagram:all | about 22 MB, plus node if needed | download: D2/resvg GitHub releases, Graphviz npm; nodejs.org if needed | $S/data/pdfmd/graphviz + $S/data/pdfmd/bin | delete graphviz folder and its launchers, d2 and resvg in tools folder

Install: pdfmd --install KIND. Use the Python running pdfmd for pip removal (python -m pip).
Downloaded tools have no general --uninstall; delete only the named tool or folder. Shared node can stay.
```

## node

- **What it is:** Node.js, fetched from `nodejs.org` when a tool that needs it is not already on `PATH`. Among the
  diagram tools, only `diagram:dot` (and `diagram:all`) needs node, because the WebAssembly Graphviz runs with
  node (`math:katex` and `math:mathjax` also use it). D2 and `resvg` are standalone binaries and do not need node.
- **When to use it:** Automatically, when `pdfmd --install diagram:dot` (or `diagram:all`) finds no node on
  `PATH`. You can also install node yourself with your package manager; `pdfmd` then leaves it alone.
- **What it needs:** Network access to `nodejs.org`, and a platform node publishes (`x86_64` or `aarch64` on
  Linux, macOS and Windows).
- **What it installs and where:** The newest LTS release, about 30 MB download and 120 MB on disk
  (`node-<version>-<target>.tar.xz`, or `.zip` on Windows), checked against the SHA-256 in `SHASUMS256.txt` (if
  no checksum is listed for the file, it continues unchecked with a `NOTE`). It goes into the tools folder, shared
  with Typst, Tectonic and the math renderers' node calls. `pdfmd` runs `node --version` to confirm it works.
- **Removal:** Delete the `node` (or `node.exe`) file from the tools folder. Other `pdfmd` tools that need node
  will fetch it again.
- **Platform differences:** The hint `pdfmd` prints when node cannot be fetched is `brew install node` on macOS,
  `winget install OpenJS.NodeJS.LTS` on Windows, and `sudo apt install nodejs (or your package manager)` on Linux.
- **Failure notes:** If the release list cannot be read, `pdfmd` prints `Could not read node's release list (...)`.
  If no release matches your platform, it prints `No node release is listed for <system> <machine>. Install node
  yourself: <hint>`. On success it prints `Installed node <version> in <tools folder> (used when no other node is on
  PATH; delete the file to remove it).`

```text
$ python3 scripts/pdfmd --install diagram:dot --dry-run
Optional pieces (bare group names list choices; nothing is fetched by this table):

Kind | Size | Fetch / source | Target | Removal
diagram:dot | about 2 MB, plus node if needed | download: @hpcc-js/wasm-graphviz (npm); nodejs.org if needed | $S/data/pdfmd/graphviz + $S/data/pdfmd/bin | delete graphviz folder and its launchers (shared node may be kept)

Install: pdfmd --install KIND. Use the Python running pdfmd for pip removal (python -m pip).
Downloaded tools have no general --uninstall; delete only the named tool or folder. Shared node can stay.
```

## Install folders

The diagram tools go to these folders by default. Each can be overridden with a command-line flag or an
environment variable; none of them is a `pdfmd --setup` option.

| Folder | Default | Flag | Environment variable | What goes there |
|---|---|---|---|---|
| Tools folder | `bin` under the data root | `--tools-dir` or `--diagram-dir` | `PDFMD_TOOLS_DIR` or `PDFMD_DIAGRAM_DIR` | `d2`, `resvg`, the Graphviz launchers, node |
| Graphviz folder | `graphviz` under the data root | `--graphviz-dir` | `PDFMD_GRAPHVIZ_DIR` | the `@hpcc-js/wasm-graphviz` package and `graphviz.cjs` |
| Data root | `~/.local/share/pdfmd` (or `$XDG_DATA_HOME/pdfmd`); `%LOCALAPPDATA%\pdfmd` on Windows | `--data-dir` | `PDFMD_DATA_DIR` | the parent of the folders above |

`--diagram-dir` overrides `--tools-dir` for the diagram executables. The managed tool folders are appended behind
your `PATH`, so a `d2`, `dot` or `resvg` you installed yourself always runs instead of the managed copy.

Before installing, `pdfmd` checks that each target folder is writable. If a folder cannot be created or written, it
prints an `install-dir-unwritable` error and stops.

## SVG conversion

D2 and the WebAssembly Graphviz write SVG only. For a PDF or Word document, `pdfmd` converts that SVG with the
shared converter chain, in this order: `rsvg-convert`, `inkscape`, `cairosvg`, `svglib`, LibreOffice (`soffice`),
Typst, `resvg`. The first converter found is used. `resvg` always writes PNG; for a PDF target it is stored as a
PNG fallback.

When no converter is found, `pdfmd` leaves the diagram as code and prints a warning naming the missing tools:
`no SVG-to-<format> converter found (install rsvg-convert, inkscape, cairosvg, svglib, LibreOffice, Typst or resvg
(pdfmd --install typst or diagram:resvg); see --doctor)`. Run `pdfmd --doctor` to see which converters are
available.

The `image-dpi` setting controls the resolution of raster conversion and of Graphviz PNGs (default 192, maximum
2400). The `diagram-timeout` setting limits one diagram tool run (default 120 seconds; `0` means no diagram is
drawn; a negative number means no limit). A tool that times out is not retried in the build.

## Pitfalls

- A bare `pdfmd --install diagram` installs nothing; it only lists the tools. Use `diagram:all` to install all
  three.
- An unknown suffix such as `diagram:bad` is rejected with an argparse error listing the valid choices.
- The WebAssembly Graphviz writes SVG only. If you need PDF or PNG directly from Graphviz, install the real
  Graphviz with your package manager (`brew install graphviz` or `apt install graphviz`); `pdfmd` will use it
  because it is on `PATH`.
- Node is fetched only for `diagram:dot` and `diagram:all`. If you install node yourself, `pdfmd` does not touch
  it.
- There is no `--uninstall` for any diagram tool. Delete the file or folder named in the listing.

## Related

- [Install pdfmd and its tools](#install-guide)
- [Installing Pandoc, Typst, Tectonic and TeX engines](#install-engines)
- [Font packs and emoji](#install-fonts) (not written yet)
