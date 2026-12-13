# Sharing Pandoc templates

Use the same template across projects by keeping it in a template kit or by
installing a pinned copy. pdfmd selects the writer's template for LaTeX,
Beamer, Typst, HTML, ConTeXt, ms and the other Pandoc text writers. Word,
OpenDocument and PowerPoint use reference documents.

## Use bundled Eisvogel

For a bundled LaTeX layout, run `pdfmd report.md --template eisvogel -e pdflatex`.
The pinned Eisvogel template also works with XeLaTeX and LuaLaTeX. See the
[template reference](reference.md#project-templates-csl-and-css) for package requirements.

Run `pdfmd --install eisvogel` for an offline copy with its licence and provenance.
Select that copy by passing the printed path to `--template`. The short name
continues to select the bundle unless a local file takes precedence.

## Keep a template in a kit

Put the template and any partials together in your shared template kit. For
example, if the kit is in `../shared-layout` and contains `report.latex`, name
the kit and the template when building from your document's folder.

```sh
pdfmd report.md --kit ../shared-layout --template ../shared-layout/report.latex -e pdflatex
```

Use the writer's corresponding template for another output, such as
`report.html5` for `--to html`. The kit can supply settings shared by reports.

## Install a pinned template

Use a template index ID, a GitHub repository selector or a direct HTTPS link.
Replace `SOURCE` below with the same selector in both commands.

```sh
pdfmd --install template:SOURCE
pdfmd report.md --template SOURCE -e pdflatex
```

pdfmd records the revision and stores the template under the user configuration.
For a project that should always use this template, set
`pdfmd-options: {template: SOURCE}`. Keep any additional partials the writer
needs with the template or on Pandoc's template search path.

## Control project template links

By default, a template in a project may be a symbolic link to a file outside
the document directory. To refuse those links for every writer, use this in
your user configuration or select the corresponding row in `pdfmd --setup`.

```yaml
options:
  project-template-symlink: refuse
```

pdfmd reports a skipped link and continues automatic discovery. An explicitly
selected link that leaves the project stops the build. This also applies to
Office reference documents and to Pandoc template partials for every writer.
An unresolvable link is refused. Use a kit, an installed
copy, or set `project-template-symlink: allow` to permit the link.

See [Project templates, CSL and CSS](reference.md#project-templates-csl-and-css)
for lookup order.
