"""Every command-line flag and every `pdfmd-options` key, and where each one is set (v3.27.0).

Each flag or key is either a `--setup` row (the value here is the row's key) or left out of `--setup` on purpose (the
value is an `Omitted` with its reason). The numbered list shows the left-out ones with `o`, the full-screen one with
`o` too. tests/test_setup.py checks this table against pdfmd's argument parser, its option readers and the registry,
both ways: a new flag or key that is in neither, or a row that names nothing, fails the suite. A new flag or a new
`pdfmd-options` key therefore needs a line here.

Flags are named by their argparse `dest` (`--no-stamp` is `no_stamp`); keys by their dotted path under `pdfmd-options`
(`stamp.mode`). A key whose value is a mapping is listed by its fields; the mapping itself is not a key of its own.
"""

from __future__ import annotations

from dataclasses import dataclass

from pdfmd_base import spelling
from pdfmd_config.destinations import SETTINGS as INSTALL_DIRS
from pdfmd_config.limits import PERMISSIONS, permission


@dataclass(frozen=True)
class Omitted:
    reason: str      # a key of REASONS
    note: str = ""   # what the reason alone does not say


REASONS = {
    "command": "Commands: they do something once, so there is nothing to make a default of.",
    "run": "About one run: which files, where the result goes, what to print.",
    "document": "About one document or project: its front matter, or its folder's metadata.yaml.",
    "trust": "Trust is given to one file or folder, never to every document at once.",
    "internal": "Written by pdfmd itself into the files it makes, or used between its own parts.",
    "inert": "Accepted for symmetry, but changes nothing.",
}

CMD = Omitted("command")
RUN = Omitted("run")
DOC = Omitted("document")
BUILTIN = Omitted("run", "the built-in renderer's switches, kept for the mdpdf and inkmd commands")
PDF_INFO = Omitted("document", "the document's own title:, subject:, author: and keywords:")
WORD_ONLY = Omitted("document", "a Word/ODT-only override of the metadata rows; per document or house style")

# argparse dest -> the row that sets the same thing for every document, or why there is none
FLAGS: dict[str, str | Omitted] = {
    "excerpts": CMD,
    "pagecite": "options.pagecite",
    "help": CMD, "version": CMD, "upgrade": CMD, "path": RUN,
    "presentation": "options.presentation",
    "slide_level": Omitted("document", "the document's own slide-level:"),
    "newest": RUN, "include_never": RUN, "which": CMD,
    "serve": CMD, "serve_new": CMD, "api": CMD,
    "batch": RUN, "report": RUN, "report_in_order": RUN, "recursive": RUN, "out": RUN,
    "quiet": "options.chatter",
    "log": "options.log",
    "summary": "options.summary",
    "chatter": "options.chatter", "mute": "options.mute", "strict": "options.strict", "exit_degraded": "options.exit-degraded", "build_time": "options.build-time", "build_log": "options.build-log", "last_build": CMD, "failed": RUN, "time_format": "options.time-format", "max_asset_mb": "options.max-asset-mb", "max_output_mb": "options.max-output-mb",
    "stop_at": RUN, "assemble_only": RUN, "merge": RUN,
    "embed_metadata": Omitted("document", "per document: pdfmd-options.embed"),
    "no_embed_metadata": RUN,
    "lua_mode": Omitted("document", "per document: pdfmd-options.embed.lua"),
    "strip_comments": "options.strip-comments",
    "strip_comments_in": Omitted("run", "narrows the row \"Drop <!-- comments -->\" to some kinds for one run"),
    "keep_comments_in": Omitted("run", "narrows the row \"Drop <!-- comments -->\" to some kinds for one run"),
    "attach_template": "options.attach-template",
    "attach_bibliography": "options.attach-bibliography", "attach_csl": "options.attach-csl", "attach_source": "options.attach-source",
    "keep_source": "options.keep-source", "bundle": "options.bundle", "bundle_packages": "options.bundle-packages",
    "bookmarks": "options.bookmarks", "header": "options.header", "footer": "options.footer",
    "attach_links": "options.attach-links", "paper": "papersize", "paragraph_spacing": "options.paragraph-spacing", "fullcite_list": "options.fullcite-list", "bibliography_indent": "options.bibliography-indent",
    "pandoc_bibliography": Omitted("run", "Pandoc's own --bibliography, passed to it as written"),
    "pandoc_template": Omitted("run", "Pandoc's own --template, passed to it as written"),
    "pandoc_csl": Omitted("run", "Pandoc's own --csl, passed to it as written"),
    "pandoc_read": Omitted("run", "Pandoc's own --read, passed to it as written"),
    "css": "options.css", "css_scope": "options.css-scope",
    # Other personas' long aliases share the existing destinations. Orientation is part of papersize.
    "persona_orientation": "papersize",
    "family": BUILTIN, "no_autolinks": BUILTIN, "no_html": BUILTIN, "allow_unsafe_urls": BUILTIN,
    "allow_remote_images": BUILTIN, "emoji_fallback": BUILTIN,
    "document_title": DOC, "body_class": DOC,
    "pdf_title": PDF_INFO, "pdf_subject": PDF_INFO, "pdf_author": PDF_INFO, "pdf_keywords": PDF_INFO,
    "extract": CMD, "restore": CMD, "list_only": CMD,
    "self_contained": "options.html.self-contained", "include_linked": "options.include-linked",
    "unpack": CMD, "slim": RUN, "entry": RUN, "mdz_lenient": RUN, "mdz_kits": RUN,
    "share": CMD, "share_list": CMD, "share_with": RUN, "share_without": RUN, "share_whole": RUN, "share_keep": RUN,
    "trust_embedded": Omitted("trust", "the filters embedded in one file, for one run"),
    "allow_document_limits": Omitted("run", "permits selected limit increases for this invocation only"),
    "read_cap": Omitted("run", "overrides an optional read cap for this invocation only. The corresponding setup rows persist values"),
    "trust": Omitted("trust", "adds a folder to the user trust list"),
    "untrust": Omitted("trust", "removes a folder from the user trust lists"),
    "trust_file": Omitted("trust", "lets one document read one table file outside its folder"),
    "trust_lua": Omitted("trust", "alias for --trust for folders that also accepts Lua files"),
    "destination_cwd": RUN,
    "font": Omitted("run", "a fallback font for one run; the font rows and `pdfmd --install fonts` cover every document"),
    "converter": Omitted("run", "set per-output lists in options.converters in the config"),
    "engine": "options.pdf-engine", "engine_fallback": "options.engine-fallback", "to": "options.default-output", "from_format": "options.flavour",
    "install": CMD, "kits": "kits", "kit": "options.kit", "kit_stack": "options.kit-stack", "translit": "translit", "fallback": "options.fallback", "missing": "options.missing",
    "check_fonts": CMD, "show_config": CMD, "json": CMD, "json_paths": "options.json-paths", "text_to_markdown": "options.text-to-markdown",
    "profile": Omitted("run", "selects a run profile; set profile: at the top level of the user config for every run"),
    "agent_defaults_max_kib": Omitted("run", "caller-supplied cap for an isolated agent run"),
    "setup": CMD, "disabled": Omitted("run", "uses switched-off features for one run"), "init_config": CMD, "uninstall": CMD, "init_reference": CMD, "import_file": CMD, "completion": CMD, "init": CMD,
    "user_path": "user-path", "add_to_path": "user-path", "remove_from_path": "user-path", "show_user_path": "user-path",
    "yes": Omitted("run", "approves the current --user-path or --install request"),
    "check": CMD, "explain": CMD, "check_source": CMD, "check_ignore": "options.check-ignore", "check_docx": CMD, "edit": CMD,
    "crop": "options.crop", "crop_pad": "options.crop-pad", "crop_ignore_bottom": "options.crop-ignore-bottom", "crop_page": "options.crop-page",
    "image_dpi": "options.image-dpi",
    "image_quality": "options.image-quality",
    "image_background": "options.image-background",
    "page_numbers": "options.page-numbers",
    "page_folder": "options.page-folder",
    "raw": "options.raw", "no_raw": "options.raw",
    "pagebreak": "options.pagebreak", "no_pagebreak": "options.pagebreak",
    "pagebreak_marker": "options.pagebreak-marker",
    "linebreak": "options.linebreak", "no_linebreak": "options.linebreak",
    "markup": "options.markup", "no_markup": "options.markup",
    "show_hidden": "options.show-hidden",
    "show_comments": "options.show-comments",
    "flavour": "options.flavour",
    "wikilink_embed_depth": "options.wikilink-embed-depth",
    "rst_constructs": "options.rst-constructs",
    "numbered_references": "options.numbered-references",
    "unclosed_comment": "options.unclosed-comment",
    "calc": "options.calc.enabled", "calc_digits": "options.calc.digits", "calc_round": "options.calc.round", "calc_subs": "options.calc.subs", "calc_typeset": "options.calc.typeset", "calc_typeset_upright": "options.calc.typeset-upright", "calc_typeset_italic": "options.calc.typeset-italic", "calc_noindent": "options.calc.noindent", "calc_space": "options.calc.space", "calc_align": "options.calc.align", "calc_constants": "options.calc.constants", "calc_export": "options.calc.export",
    "raw_for": Omitted("document", "per output family: pdfmd-options.raw as a mapping"),
    "gfm_scripts": "options.gfm.scripts", "gfm_math": "options.gfm.math", "ascii_missing": "options.ascii.missing",
    "ascii_stdio": Omitted("internal", "pdfmd's own ASCII filter calls it"),
    "init_vscode": CMD, "extract_tables": CMD, "extract_inline_csv": CMD, "expand_tables": CMD, "expand_calc": CMD, "fix_tables": CMD,
    "csv": "options.csv.enabled", "csv_rows": "options.csv.rows", "csv_cols": "options.csv.cols", "csv_note": "options.csv.note", "table_keep": "options.table-keep", "table_repair": "options.table-repair",
    "rewrite": "options.rewrite",
    "allow_overwrite": Omitted("run", "gives up one file of the project for one run"),
    "view": CMD, "pager": "options.pager", "color": Omitted("run", "auto is right: on for a file and --view, off in a pipe"),
    "width": Omitted("run", "the window's own width; a number only for output that is not read in a window"),
    "table_numbers": RUN, "table_names": RUN, "tables_dir": RUN, "tables_inline": RUN,
    "dry_run": Omitted("run", "preview a command's changes for one run, including excerpt imports"),
    "line_numbers": "options.line-numbers", "no_code_wrap": "options.code-wrap",
    "apply_defaults": "options.apply-defaults", "hybrid": "options.hybrid", "shrink": "options.shrink",
    "doctor": CMD, "fix": CMD, "deep": CMD, "check_dependencies": CMD, "doc": CMD, "doc_print": CMD, "doc_path": CMD,
    **{key.replace("-", "_"): f"options.{key}" for key in INSTALL_DIRS},
    "pandoc_path": "options.pandoc-path", "git_path": "options.git-path", "typst_path": "options.typst-path",
    "tectonic_path": "options.tectonic-path", "chrome_path": "options.chrome-path",
    "tesseract_path": "options.tesseract-path", "soffice_path": "options.soffice-path", "dot_path": "options.dot-path",
    "mmdc_path": "options.mmdc-path", "poppler_path": "options.poppler-path",
    "ghostscript_path": "options.ghostscript-path", "mutool_path": "options.mutool-path",
    "jobs": RUN, "variable": RUN, "metadata_file": RUN, "ignore": RUN, "exclude_unnumbered": RUN, "section": RUN, "whole": RUN,
    "cache": "options.cache.aux", "cache_location": "options.cache.location", "cache_plots": "options.cache.plots",
    "seed_labels": "options.seed-labels", "seed_calc": "options.seed-calc", "clear_cache": CMD, "cache_info": CMD,
    "metadata_precedence": "options.metadata-precedence",
    "preset": "options.preset", "global_metadata": "options.global-metadata", "presets": CMD,
    "editor": "options.editor",
    "split": RUN, "split_depth": RUN, "list_parts": CMD,
    "no_auto": "options.no-auto",
    "verbose": RUN, "no_citeproc": RUN, "full_paths": RUN, "path_style": "options.path-style", "path_up": "options.path-up", "debug": RUN, "open": RUN, "bopen": RUN, "keep_aux": RUN, "watch": RUN,
    "stamp": "options.stamp.enabled", "no_stamp": "options.stamp.enabled", "stamp_mode": "options.stamp.mode",
    "stamp_store": "options.stamp.store",
    "stamp_partial": "options.stamp.partial", "no_stamp_partial": "options.stamp.partial",
    "history_to_file": CMD, "history_to_notes": CMD, "history": CMD, "history_all": CMD, "history_diff": CMD,
    "history_restore": CMD, "no_restored_note": "options.stamp.restored-note",
    "init_backups": CMD, "backup_folder": "options.backup.dir",
    "global_": Omitted("run", "makes --init-backups write the config instead of one document"),
    "merge_history": CMD,
    "stamp_packages": "options.stamp.packages", "stamp_scope": "options.stamp.scope",
    "stamp_output": "options.stamp.include-output", "no_stamp_output": "options.stamp.include-output",
    "stamp_pdf_metadata": "options.stamp.pdf-metadata", "no_stamp_pdf_metadata": "options.stamp.pdf-metadata",
    "backup": "options.backup.enabled", "backup_format": "options.backup.format",
}

# pdfmd-options key (dotted for a mapping's field) -> the row, or why there is none. Old spellings point at the row
# of the current one. A key that takes a value or a mapping (`metadata: x.yaml` / `metadata: {yaml: ...}`) is listed
# both ways.
OPTIONS: dict[str, str | Omitted] = {
    "version-check": "options.version-check", "version-check-cache-hours": "options.version-check-cache-hours",
    "exit-degraded": "options.exit-degraded",
    "profile": Omitted("run", "only the user config's top-level profile: can select a profile"),
    "alias": Omitted("document", "other names one document answers to (pdfmd NAME)"),
    "priority": Omitted("document", "one document's rank when bare pdfmd must choose: a number or a word (draft, final, never)"),
    "presentation": "options.presentation",
    "ranking.by": "options.ranking.by", "ranking.names": "options.ranking.names",
    "ranking.ladder": Omitted("document", "the order of the classes of priority words: a ranking.yaml or a `ranking:` mapping"),
    "ranking.classes": Omitted("document", "the classes of priority words (fruit: [cherry, banana]): a ranking.yaml or a `ranking:` mapping"),
    "aliases": Omitted("document", "other names one document answers to (pdfmd NAME)"),
    "apply-defaults": "options.apply-defaults",
    "ascii.missing": "options.ascii.missing",
    "attach-bibliography": "options.attach-bibliography", "attach-bib": "options.attach-bibliography",
    "attach-csl": "options.attach-csl", "attach-template": "options.attach-template",
    "template": "options.template",
    "project-template-symlink": "options.project-template-symlink",
    "css": "options.css", "css-scope": "options.css-scope",
    "typst-line-spacing": "options.typst-line-spacing",
    "figure-fit": "options.figure-fit",
    "outside-project-bibliography": "options.outside-project-bibliography",
    "bibliography-line-spacing": "options.bibliography-line-spacing",
    "csl": Omitted("document", "a per-document CSL file or a mapping with a bibliography-line-spacing alias"),
    "csl.file": Omitted("document", "a per-document CSL file"),
    "csl.spacing": Omitted("document", "a per-document alias for bibliography-line-spacing"),
    "indent": "options.indent",
    "excerpts": Omitted("document", "the project's record file path, relative to its naming layer; off disables discovery"),
    "excerpt-prefix": "options.excerpt-prefix", "excerpt-page-terms": "options.excerpt-page-terms",
    "excerpt-repeat": "options.excerpt-repeat",
    "excerpt-quote-min-words": "options.excerpt-quote-min-words", "excerpt-overlap-words": "options.excerpt-overlap-words",
    "pagecite": "options.pagecite", "pagecite-terms": "options.pagecite-terms",
    "paragraph-spacing": "options.paragraph-spacing", "fullcite-list": "options.fullcite-list", "bibliography-indent": "options.bibliography-indent",
    "cover": Omitted("document", "per document: a title page, or a picture for the first page / an EPUB's cover"),
    "attach-links": "options.attach-links",
    "attach-source": "options.attach-source", "embed-source": "options.attach-source",
    "backup.enabled": "options.backup.enabled", "backup.dir": "options.backup.dir",
    "backup.format": "options.backup.format", "backup.keep": "options.backup.keep", "backup.pdfs": "options.backup.pdfs",
    "bookmarks": "options.bookmarks",
    **{permission(name): f"options.{permission(name)}" for name in PERMISSIONS},
    "bundle": "options.bundle", "bundle-max-mb": "options.bundle-max-mb", "bundle-packages": "options.bundle-packages",
    "cache.aux": "options.cache.aux", "cache.plots": "options.cache.plots", "cache.location": "options.cache.location",
    "cache.max-mb": "options.cache.max-mb",
    "tex-safe-cache-dir": "options.tex-safe-cache-dir",
    "cache-location": "options.cache.location",
    "check-ignore": "options.check-ignore", "kit": "options.kit", "kit-stack": "options.kit-stack",
    "citation-engine": "options.citation-engine",
    "numbered-references": "options.numbered-references",
    "citation-aliases": "options.citation-aliases",
    "csl-fallback": "options.csl-fallback",
    "code-wrap": "options.code-wrap", "line-numbers": "options.line-numbers",
    "line-number-step": "options.line-number-step",
    "csv": "options.csv.enabled", "csv.enabled": "options.csv.enabled",
    "csv.rows": "options.csv.rows", "csv.cols": "options.csv.cols", "table-keep": "options.table-keep",
    "table-ascii": "options.table-ascii", "cell-align": "options.cell-align", "table-tag-brackets": "options.table-tag-brackets", "table-align": "options.table-align", "table-valign": "options.table-valign", "table-height-mode": "options.table-height-mode", "md-macro": "options.md-macro", "slide-notes": "options.slide-notes", "linebreak": "options.linebreak", "table-captions": "options.table-captions", "table-caption-label": "options.table-caption-label",
    "table-height-shrink": "options.table-height-shrink", "table-height-shrink-min": "options.table-height-shrink-min",
    "table-caption-need-label": "options.table-caption-need-label", "table-caption-colon-words": "options.table-caption-colon-words", "table-caption-words": "options.table-caption-words",
    "pager": "options.pager", "pager_command": "options.pager_command", "pager-command": "options.pager_command",
    "csv.cut": "options.csv.cut", "csv.note": "options.csv.note", "csv.delimiter": "options.csv.delimiter",
    "csv.header": Omitted("document", "the shape of a project's data: per table (header=), or a folder's metadata.yaml"),
    "csv.reader": Omitted("document", "the shape of a project's data: per table (reader=), or a folder's metadata.yaml"),
    "properties.show": "options.properties.show",
    "properties.hide": "options.properties.hide",
    "properties.labels": "options.properties.labels",
    "properties.place": "options.properties.place",
    "properties.style": "options.properties.style",
    "default-output": "options.default-output",
    "embed": Omitted("document", "what one assembled file (--stop-at markdown) carries"),
    "embedded": Omitted("internal", "an assembled file's record of what it carries"),
    "origin": Omitted("internal", "an assembled file's record of where its pieces came from"),
    "applied-lua": Omitted("internal", "an assembled file's record of the filters already run"),
    "engine": "options.pdf-engine", "pdf-engine": "options.pdf-engine", "engine-fallback": "options.engine-fallback",
    "tex-repair": "options.tex-repair", "pandoc-memory": "options.pandoc-memory",
    "fallback": "options.fallback", "missing": "options.missing",
    "header": "options.header", "footer": "options.footer",
    "smiles.engine": "options.smiles.engine", "smiles.format": "options.smiles.format", "smiles.office-format": "options.smiles.office-format", "smiles.palette": "options.smiles.palette",
    "smiles.cell-width": "options.smiles.cell-width", "smiles.cell-height": "options.smiles.cell-height", "smiles.per-row": "options.smiles.per-row",
    "smiles.bond-length": "options.smiles.bond-length", "smiles.dpi": "options.smiles.dpi",
    "gfm.scripts": "options.gfm.scripts", "gfm.math": "options.gfm.math", "gfm.title": "options.gfm.title",
    "txt.scripts": "options.txt.scripts", "txt.title": "options.txt.title",
    "txt.math": Omitted("inert", "text has no math markup"),
    "html.self-contained": "options.html.self-contained", "html.standalone": "options.html.standalone",
    "html.math": "options.html.math", "html.css": "options.html.css",
    "converters": Omitted("document", "a mapping of output formats to converter lists, also accepted in the config"),
    "odt.engine": "options.odt.engine",
    "hybrid": "options.hybrid",
    "shrink": "options.shrink", "shrink-timeout": "options.shrink-timeout",
    "keep-source": "options.keep-source",
    "lua-filter": "options.lua-filter",
    "lua-filter-before-citeproc": "options.lua-filter-before-citeproc",
    "preamble": "options.preamble",
    "tex-resources": "options.tex-resources",
    "yaml": Omitted("document", "the metadata files one document names"),
    "metadata": Omitted("document", "the files one document names, grouped: metadata files, preambles, filters"),
    "metadata.yaml": Omitted("document", "the files one document names, grouped: metadata files, preambles, filters"),
    "metadata.metadata": Omitted("document", "the files one document names, grouped: metadata files, preambles, filters"),
    "metadata.preamble": "options.preamble",
    "metadata.lua-filter": "options.lua-filter",
    "metadata.lua-filter-before-citeproc": "options.lua-filter-before-citeproc",
    "metadata.lua": "options.lua-filter",
    "parts": Omitted("document", "a document in parts (the folder setup will hold it per project)"),
    "max-asset-mb": "options.max-asset-mb", "max-output-mb": "options.max-output-mb", "soffice-timeout": "options.soffice-timeout", "diagram-timeout": "options.diagram-timeout",
    "serve-max-request-mb": "options.serve-max-request-mb",
    "serve-max-files": "options.serve-max-files", "serve-max-file-mb": "options.serve-max-file-mb",
    "serve-settings-seconds": "options.serve-settings-seconds",
    "serve-picture-mb": "options.serve-picture-mb", "serve-picture-seconds": "options.serve-picture-seconds",
    "serve-history-page": "options.serve-history-page", "serve-results": "options.serve-results", "serve-results-warn-percent": "options.serve-results-warn-percent",
    "serve-outside-files": "options.serve-outside-files", "serve-outside-mb": "options.serve-outside-mb", "serve-outside-seconds": "options.serve-outside-seconds", "history-git-timeout": "options.history-git-timeout",
    "history-minutes": "options.history-minutes", "history-before-build": "options.history-before-build",
    "history-keep": "options.history-keep", "history-keep-failed": "options.history-keep-failed",
    "history-lock-seconds": "options.history-lock-seconds",
    "history-warn-percent": "options.history-warn-percent",
    "history-git": "options.history-git", "history-picture-mb": "options.history-picture-mb",
    "engine-card-timeout": "options.engine-card-timeout",
    "engine-error-scan-kib": "options.engine-error-scan-kib",
    "mdz-max-files": "options.mdz-max-files",
    "mdz-max-file-mb": "options.mdz-max-file-mb",
    "mdz-max-total-mb": "options.mdz-max-total-mb",
    "mdz-max-ratio": "options.mdz-max-ratio",
    "mdz-ratio-from-mb": "options.mdz-ratio-from-mb",
    "mdz-max-manifest-mb": "options.mdz-max-manifest-mb",
    "mdz-share-exclude": "options.mdz-share-exclude",
    "mdz-kits": "options.mdz-kits",
    "share": Omitted("document", "persisted .mdz share choice deltas in .pdfmd/config.yaml"),
    "pandoc-defaults-attribution-max-files": "options.pandoc-defaults-attribution-max-files",
    "pandoc-defaults-attribution-max-bytes": "options.pandoc-defaults-attribution-max-bytes",
    "rst-defaults-max-files": "options.rst-defaults-max-files",
    "rst-defaults-max-bytes": "options.rst-defaults-max-bytes",
    "eisvogel-template-max-bytes": "options.eisvogel-template-max-bytes",
    "kit-style-max-bytes": "options.kit-style-max-bytes",
    "wikilink-heading-max-files": "options.wikilink-heading-max-files",
    "wikilink-heading-max-bytes": "options.wikilink-heading-max-bytes",
    "obsidian-vault-max-files": "options.obsidian-vault-max-files",
    "obsidian-vault-max-bytes": "options.obsidian-vault-max-bytes",
    "retained-global-metadata-max-bytes": "options.retained-global-metadata-max-bytes",
    "download-retries": "options.download-retries",
    "download-tls-fallback": "options.download-tls-fallback",
    "install-max-mb": "options.install-max-mb",
    "install-tree-max-mb": "options.install-tree-max-mb",
    "install-tree-max-files": "options.install-tree-max-files",
    "install-probe-timeout": "options.install-probe-timeout",
    "install-part-days": "options.install-part-days",
    "install-chunk-kib": "options.install-chunk-kib",
    "install-read-timeout": "options.install-read-timeout",
    "no-auto": "options.no-auto",
    "auto": "options.auto.explicit-only", "auto.explicit-only": "options.auto.explicit-only", "auto.on": "options.auto.on",
    "office.latex": "options.office.latex", "office.labels": "options.office.labels",
    "office.reference-doc": "options.office.reference-doc",
    "office-profile-fallback": "options.office-profile-fallback", "include-linked": "options.include-linked",
    "office.profile": Omitted("document", "a house style's Word profile, named by the style's own metadata"),
    "office.fonts": WORD_ONLY, "office.style": WORD_ONLY, "office.styles": WORD_ONLY, "office.replace": WORD_ONLY,
    "office.title-page": WORD_ONLY, "office.media": WORD_ONLY, "office.papersize": WORD_ONLY,
    "office.geometry": WORD_ONLY, "office.margin": WORD_ONLY, "office.fontsize": WORD_ONLY,
    "office.mainfont": WORD_ONLY, "office.sansfont": WORD_ONLY, "office.monofont": WORD_ONLY,
    "office.CJKmainfont": WORD_ONLY, "office.linestretch": WORD_ONLY, "office.lang": WORD_ONLY,
    "office.indent": WORD_ONLY,
    "raw": "options.raw",
    "pagebreak-marker": "options.pagebreak-marker",
    "pagebreak": "options.pagebreak", "markup": "options.markup", "show-comments": "options.show-comments", "show-hidden": "options.show-hidden", "calc.enabled": "options.calc.enabled", "calc.digits": "options.calc.digits", "calc.round": "options.calc.round", "calc.subs": "options.calc.subs", "calc.exp": "options.calc.exp", "calc.shorten": "options.calc.shorten", "calc.arrow": "options.calc.arrow", "calc.typeset": "options.calc.typeset", "calc.typeset-upright": "options.calc.typeset-upright", "calc.typeset-italic": "options.calc.typeset-italic", "calc.noindent": "options.calc.noindent", "calc.space": "options.calc.space", "calc.align": "options.calc.align", "calc.constants": "options.calc.constants", "calc.export": "options.calc.export",
    "calc": "options.calc.enabled",
    "dialect-detect": "options.dialect-detect",
    "reader": "options.flavour",
    **dict.fromkeys(spelling.spellings("flavour"), "options.flavour"),
    "flavour-overrides": "options.flavour-overrides",
    "flavour-presets": Omitted("document", "define named presets at the top level of the user config; select one with the Flavour row"),
    "comment-blocks": "options.comment-blocks",
    "rst-constructs": "options.rst-constructs",
    **dict.fromkeys(("flavour-overrides.reader", "flavour-overrides.comments", "flavour-overrides.embeds",
                     "flavour-overrides.wikilinks", "flavour-overrides.gfm-extensions",
                     "flavour-overrides.markdown-extensions"), "options.flavour-overrides"),
    "unclosed-comment": "options.unclosed-comment",
    "single-newline": "options.single-newline",
    "embed-px-to-pt": "options.embed-px-to-pt", "embed-fit": "options.embed-fit", "embed-search": "options.embed-search",
    "embed-depth": "options.embed-depth", "embed-max-bytes": "options.embed-max-bytes",
    "embed-max-total-bytes": "options.embed-max-total-bytes",
    "wikilink-embed-depth": "options.wikilink-embed-depth",
    "header-max-kib": "options.header-max-kib",
    "seed-labels": "options.seed-labels", "seed-calc": "options.seed-calc",
    "metadata-precedence": "options.metadata-precedence",
    "metadata-append": "options.metadata-append",
    "metadata-parents": "options.metadata-parents",
    "path-style": "options.path-style", "path-up": "options.path-up",
    "json-paths": "options.json-paths", "found-style": "options.found-style", "ok-delimiter": "options.ok-delimiter",
    "rewrite": "options.rewrite", "rewrite-name": "options.rewrite-name", "rewrite_name": "options.rewrite-name",
    "keep-marked-pdf": "options.keep-marked-pdf",
    "preset": "options.preset", "global-metadata": "options.global-metadata",
    "editor": "options.editor",
    "stamp.enabled": "options.stamp.enabled", "stamp.mode": "options.stamp.mode", "stamp.store": "options.stamp.store",
    "stamp.partial": "options.stamp.partial", "stamp.restored-note": "options.stamp.restored-note", "stamp.restored_note": "options.stamp.restored-note",
    "stamp.packages": "options.stamp.packages", "stamp.scope": "options.stamp.scope",
    "stamp.include-output": "options.stamp.include-output", "stamp.include_output": "options.stamp.include-output",
    "stamp.pdf-metadata": "options.stamp.pdf-metadata", "stamp.pdf_metadata": "options.stamp.pdf-metadata",
    "chatter": "options.chatter", "mute": "options.mute", "log": "options.log", "summary": "options.summary",
    "strict": "options.strict", "build-time": "options.build-time", "time-format": "options.time-format",
    "page-numbers": "options.page-numbers",
    "image-dpi": "options.image-dpi", "page-folder": "options.page-folder", "crop": "options.crop",
    "crop-pad": "options.crop-pad", "crop-ignore-bottom": "options.crop-ignore-bottom", "crop-page": "options.crop-page",
    "image-quality": "options.image-quality", "image-background": "options.image-background",
    "report-build": "options.report-build", "report-titles": "options.report-titles",
    "build-log": "options.build-log", "build-log-keep": "options.build-log-keep", "build-log-max-size": "options.build-log-max-size",
    "strip-comments": "options.strip-comments",
    "column-estimate": "options.column-estimate", "column-widths": "options.column-widths", "table-widths": "options.column-widths",
    "table-chars": "options.table-chars",
    # One enum key for off, spaced, zebra and rules.
    "table-style": "options.table-style", "table-row-spacing": "options.table-row-spacing",
    "column-word-floor": "options.column-word-floor", "table-word-floor": "options.column-word-floor",
    "column-word-floor-limit": "options.column-word-floor-limit",
    "column-word-ceil": "options.column-word-ceil", "column-ceil-margin": "options.column-ceil-margin",
    "table-colons": "options.table-colons",
    "table-repair": "options.table-repair",
    "table-box-max-bytes": "options.table-box-max-bytes",
    "column-outlier": "options.column-outlier", "column-outlier-rows": "options.column-outlier-rows",
    "column-outlier-length": "options.column-outlier-length", "column-count-raw-tex": "options.column-count-raw-tex",
    "text-to-markdown": "options.text-to-markdown",
    "unicode": "options.unicode",
    "tesseract-path": "options.tesseract-path", "soffice-path": "options.soffice-path", "dot-path": "options.dot-path",
    "mmdc-path": "options.mmdc-path", "poppler-path": "options.poppler-path",
    "ghostscript-path": "options.ghostscript-path", "mutool-path": "options.mutool-path",
    **{key: f"options.{key}" for key in INSTALL_DIRS},
    "pandoc-path": "options.pandoc-path", "git-path": "options.git-path", "typst-path": "options.typst-path",
    "tectonic-path": "options.tectonic-path", "chrome-path": "options.chrome-path",
}


# The feature (pdfmd_help topic) of the rows no flag sets, by key prefix; a row's flags give the rest. A row whose
# features are all switched off (`disabled:`) leaves the setup screen.
ROW_TOPICS = {
    "options.pagecite": "output", "options.figure-fit": "output", "options.keep-marked-pdf": "output",
    "options.pandoc-defaults-attribution-max-": "debug",
    "options.rst-defaults-max-": "debug",
    "options.wikilink-heading-max-": "markdown", "options.obsidian-vault-max-": "markdown",
    "options.retained-global-metadata-max-bytes": "debug",
    "options.office-profile-fallback": "office", "options.include-linked": "office", "options.office.": "office", "options.gfm.": "markdown", "options.txt.": "markdown", "options.ascii.": "markdown",
    "options.csv.": "tables", "options.table-keep": "tables", "options.table-caption": "tables", "options.calc.": "markdown", "options.smiles.": "markdown", "options.pager": "view", "options.stamp.": "history", "options.backup.": "history", "options.line-number-step": "code",
    "options.mdz-": "source", "options.bundle-max-mb": "source", "options.cache.": "cache", "options.unicode": "fonts",
}


def row_topics(flag_topics: dict[str, set[str]], keys) -> dict[str, set[str]]:
    """setting key -> the features it belongs to: the topics of the flags that set it (`flag_topics`: dest -> topics,
    from pdfmd's parser), else ROW_TOPICS."""
    found: dict[str, set[str]] = {}
    for dest, where in FLAGS.items():
        if isinstance(where, str):
            found.setdefault(where, set()).update(flag_topics.get(dest, set()))
    for key in keys:
        if not found.get(key):
            found[key] = {topic for prefix, topic in ROW_TOPICS.items() if key.startswith(prefix)}
    return found


def omitted_lines(flag_names: dict[str, str] | None = None, width: int = 110) -> list[str]:
    """What `--setup` leaves out, by reason, as the screens print it. `flag_names` maps a flag's dest to how it is
    written (`no_stamp` -> `--no-stamp`; pdfmd builds it from its parser)."""
    names = flag_names or {}
    lines: list[str] = []
    for reason, meaning in REASONS.items():
        # (note, flags, keys) in the order they first appear
        groups: dict[str, tuple[list[str], list[str]]] = {}
        for dest, where in FLAGS.items():
            if isinstance(where, Omitted) and where.reason == reason:
                groups.setdefault(where.note, ([], []))[0].append(names.get(dest, "--" + dest.replace("_", "-")))
        for key, where in OPTIONS.items():
            if isinstance(where, Omitted) and where.reason == reason:
                groups.setdefault(where.note, ([], []))[1].append(key)
        if not groups:
            continue
        lines += ["", meaning]
        for note, (flags, keys) in sorted(groups.items(), key=lambda item: item[0] != ""):
            words = [f"{flag}," for flag in flags]
            if keys:
                words += ["pdfmd-options"] + [f"{key}," for key in keys]
            words[-1] = words[-1].rstrip(",") + (":" if note else "")
            words += note.split()
            line = " "
            for word in words:
                if len(line) + len(word) + 1 > width and line.strip():
                    lines.append(line)
                    line = "   "
                line += " " + word
            lines.append(line)
    return lines
