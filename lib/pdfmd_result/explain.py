"""Causes and remedies for diagnostic IDs. Related sites share advice."""

from __future__ import annotations

import difflib
import sys

from pdfmd_base import emit_json_report
from pdfmd_log import emit


def catalogue():
    from pdfmd_check.lint import CODES, CODE_ALIASES

    items = {}

    def add(names, cause, fix):
        for name in names.split():
            if name in items:
                raise ValueError(f"Duplicate explanation for {name}")
            items[name] = cause, fix

    add("doctor-fix-refused",
        "The suggested command is outside the built-in doctor installers.",
        "Review the advice in --doctor and decide whether to follow it manually.")
    add("doctor-fix-failed",
        "A built-in installer failed during --doctor --fix.",
        "Check the installer output and rerun --doctor to see what is still missing.")
    add("agent-profile-usage",
        "The request breaks an agent profile restriction.",
        "Name one Markdown file and a single PDF engine, or select --profile off.")
    add("alias-key-conflict alias-target-missing citation-alias-mapping citation-alias-warning",
        "A citation alias conflicts with a real key or cannot resolve its target.",
        "Give each alias its own name and point it at a key in the loaded bibliography.")
    add("ansi-builtin-reader ansi-raw-skipped",
        "The terminal reader cannot reproduce all source formatting.",
        "Use Pandoc and export to the format the raw markup targets.")
    add("appendix-unsupported centre-unsupported comments-unsupported cover-unsupported "
        "highlight-unsupported keep-unsupported landscape-unsupported indent-unsupported",
        "The chosen writer cannot apply this layout feature.",
        "Select a writer that supports it, or remove the directive for this output.")
    add("ascii-helper ascii-unmapped",
        "The ASCII conversion lacks a working helper or a character mapping.",
        "Check the pdfmd installation and replace the character or choose UTF-8 output.")
    add("assemble-filter-failed assemble-lua-missing report-filter",
        "An assembly filter could not run.",
        "Check the reported Lua file and retry the assembly with --verbose.")
    add("assemble-leading-title title-missing",
        "The title depends on the first heading or missing title metadata.",
        "Set title explicitly in the document metadata.")
    add("math-not-converted",
        "A formula could not be converted for this output and prints as text.",
        "Correct the formula, or choose a LaTeX engine or a writer that supports it.")
    add("asset-large",
        "An asset exceeds the configured size budget.",
        "Compress the file or adjust --max-asset-mb.")
    add("asset-skipped",
        "A requested asset was left out of the output.",
        "Check the named file, its location and read permissions.")
    add("attach-source-failed step-failed:attach-source hybrid-attachment",
        "The output could not carry the requested source attachment.",
        "Check the output format and file permissions before rebuilding with --attach-source.")
    add("attach-source-pypdf hybrid-pypdf edit-pypdf stamp-pypdf",
        "PDF processing needs the pypdf module.",
        "Install pypdf in the Python environment that runs pdfmd.")
    add("attachment-outside bundle-link-outside embed-outside spreadsheet-path-refused "
        "csv-path-refused budget-image-path-refused live-citation-outside "
        "rst-image-outside-resources rst-defaults-outside",
        "A resource resolves outside the permitted folders.",
        "Copy the resource inside the project and use a local relative path.")
    add("attachment-pictures",
        "The attached source would come back without these pictures, or with one under another's name.",
        "Store the files with --bundle referenced, or keep the project's folder beside the PDF.")
    add("auxiliary-read-limit context-free-read-cap global-metadata-read-cap",
        "An auxiliary input reached a read limit.",
        "Reduce the file size or set the appropriate --read-cap.")
    add("backup-path-ignored",
        "The backup destination cannot be taken from this settings layer.",
        "Choose a backup folder in the user configuration.")
    add("backup-failed backup-pdf-failed backup-source-failed step-failed:backups "
        "history-file-backup history-merge-backup history-note-backup restore-backup-failed",
        "The backup could not be saved.",
        "Check free space and write access to the backup folder before retrying.")
    add("backup-retention-pruned",
        "The configured retention limit removed older snapshots.",
        "Increase the retention setting before the next backup.")
    add("output-kept",
        "No build record says that pdfmd wrote the file that this output replaced, so a copy of it was kept.",
        "Nothing is lost: the message names the copy. Choose another name with -o to leave such a file alone.")
    add("output-pdf-marked",
        "The PDF being replaced has marks (annotations other than links or form fields), Skim notes, or could not be read to check for marks, so a copy was kept.",
        "Nothing is lost: the message names the copy (with Skim notes preserved on macOS). Set keep-marked-pdf: false to turn this off, or pass -o to write elsewhere.")
    add("config-duplicate",
        "A settings file gives one key twice, and the last one counts.",
        "Remove one of the two lines.")
    add("batch-ignored",
        "-i names these files, so the batch does not build them.",
        "Drop the name from -i to build the file.")
    add("batch-generated-skipped batch-output-skipped",
        "Batch selection excluded a generated file or output.",
        "Pass the intended source by name and keep outputs in a separate folder.")
    add("input-written",
        "The document that a bare pdfmd picked is itself an output of pdfmd, made from a file elsewhere.",
        "Copy or rename it before editing, or the next conversion to that name may overwrite it.")
    add("batch-open-ignored",
        "The open request does not apply to this batch.",
        "Use --bopen to select the batch results to open.")
    add("batch-output-collision",
        "Two batch inputs would write the same file.",
        "Choose distinct names or separate output folders.")
    add("batchocr-licence",
        "The PDF reader has its own licence terms.",
        "Review the batchocr licence before using that reader.")
    add("bibliography-source-warning bibliography-tool-failed",
        "A bibliography source or its processor reported a problem.",
        "Check the bibliography path and format, then inspect the tool output with --verbose.")
    add("bibliography-spacing-ignored",
        "This citation route does not apply the requested spacing.",
        "Choose a compatible bibliography processor or set spacing in the citation style.")
    add("body-class-ignored box-carrier-ignored calibre-engine-ignored markdown-engine-ignored "
        "md2pdf-ignored mdpdf-ignored quarto-options-ignored soffice-engine-ignored "
        "writer-engine-ignored",
        "The selected conversion route does not use this option.",
        "Remove the option or choose a writer that implements it.")
    add("book-unnumbered report-unnumbered report-chapter-unnumbered",
        "The report found parts without sequence numbers.",
        "Number the chapter filenames to make their order explicit.")
    add("build-log-cache-path build-log-invalid build-record-location last-build-location run-record "
        "report-log report-record",
        "The build record depends on the selected log mode and cache location.",
        "Check --build-log and choose a writable --cache-location.")
    add("build-outcome build-report run-result report-outcome report-result report-note "
        "report-route-note",
        "A build step returned information about its output.",
        "Read the step message and use --verbose to see the exact command.")
    add("writer-warning",
        "Pandoc, a filter or another build tool printed a warning that pdfmd passed on.",
        "Read the tool's message, run with --verbose to see the command, or mute writer-warning.")
    add("unknown",
        "A diagnostic reached the result record without a single recognised ID.",
        "Read the message text and inspect the build with --verbose.")
    add("build-failed report-failed run-error edit-build edit-rebuild office-build-error",
        "The requested build did not finish successfully.",
        "Inspect the first error in --last-build FILE --failed or rerun with --verbose.")
    add("input-not-text",
        "A file that pdfmd reads as text is another kind of file, or text in an encoding other than UTF-8.",
        "Give an Office file, a PDF or an EPUB its own extension, and save a text file as UTF-8.")
    add("report-file-unusable",
        "A path given to -r, or a file found in its folder, cannot be a chapter: it is missing, cannot be opened or is no Markdown file.",
        "Correct the path or the file's permissions, or leave the file out on purpose with -i FILE.")
    add("report-folder-empty",
        "A folder given to -r has no Markdown file, so nothing of it is in the report; --strict then writes nothing.",
        "Correct the path, add --recursive when the chapters are in folders below it, or leave the folder out with -i FOLDER.")
    add("report-folder-closed",
        "With -r and --recursive, a folder below a given one cannot be opened, so its chapters are missing; --strict then writes nothing.",
        "Correct the folder's permissions, or leave it out on purpose with -i FOLDER.")
    add("report-strict-unread",
        "A report would lack a file that cannot be used, and --strict does not let a report drop one.",
        "Repair the file or its path, leave it out on purpose with -i FILE, or run without --strict.")
    add("front-matter-left-out",
        "A part, a chapter or an embedded note begins with a block between two rules whose YAML does not parse, so the block is in no output.",
        "Correct the YAML at the line named, or put a blank line after the first --- to print the block as text.")
    add("check-strict",
        "--check found warnings only, and --strict counts a warning as a failure.",
        "Fix the warnings listed in findings, leave one out with --check-ignore CODE, or run without --strict.")
    add("bundle-size embed-size-warning keep-source-large polish-attachment-large "
        "restore-bundle-size",
        "Including source files affects the size of the document or archive.",
        "Reduce large inputs or omit unneeded attachments before building.")
    add("cache-mode-invalid cache-setting-invalid",
        "The cache setting is not recognised.",
        "Check --help cache and correct the cache settings in the active configuration.")
    add("cache-remove-incomplete",
        "Some cache entries could not be removed.",
        "Close users of the cache and check ownership of the remaining files.")
    add("calc-aggregate",
        "An aggregate substitution also shows how the result was calculated.",
        "The previous substitution is retained. Use {exp} to request the working explicitly.")
    add("calc-answer-format calc-typeset",
        "The requested calculation display could not be applied.",
        "Check the answer format and calc-typeset options for this writer.")
    add("calc-block calc-inline calc-line calc-names calc-source calc-table calc-summary",
        "The calculator could not process part of the expression or data.",
        "Check the named inputs, operators and definitions on the reported line.")
    add("calc-redefine",
        "A calculation line gave a name a new value after an earlier definition.",
        "A use sees the nearest definition above it. Rename one of the two, or mute calc-redefine if reusing the name is meant.")
    add("calc-greek-style",
        "A style list or marker names a Greek piece, which cannot be set upright or italic.",
        "Greek names keep the writer's default style (a technical limit); remove the Greek piece from the list or marker.")
    add("calc-each",
        "A CSV template could not be expanded as written or has missing data.",
        "Use --expand-calc FILE to check attributes, placeholders and the rows selected by where and skip.")
    add("calc-export-failed calc-export-partial",
        "Some calculation results could not be exported.",
        "Check the expressions and write access to the calc-export destination.")
    add("calc-hidden-rich calc-marker-split",
        "Formatting interrupts a calculation marker or hidden expression.",
        "Keep the complete calculation together as plain source text.")
    add("calibre-author",
        "The converter could not remove the placeholder author from the Calibre output.",
        "Set author explicitly in the front matter.")
    add("calibre-bridge calibre-detach hybrid-conversion soffice-bridge",
        "The conversion uses an intermediate document or a separate conversion program.",
        "Check the intermediate format and converter availability with --doctor.")
    add("caption-candidate table-caption-colon-words-truncated",
        "A line near a table looks like a caption.",
        "Write the caption explicitly and separate unrelated prose from the table.")
    add("cell-tag-length cell-tags",
        "Cell formatting tags could not be applied as written.",
        "Check tag spelling, lengths and the columns they refer to.")
    add("chatter-invalid",
        "The requested message level is unknown.",
        "Use a level listed by --help debug, such as --chatter result.")
    add("check-analysis check-calc-read check-document check-source-read",
        "The checker could not analyse a source file.",
        "Check the path, encoding and read access, then rerun --check.")
    add("check-calc-no-pandoc check-figure-no-pandoc docs-no-pandoc",
        "This analysis requires Pandoc, which was unavailable.",
        "Run --doctor and make Pandoc available on PATH.")
    add("check-figure-build check-figure-engine",
        "The figure check needs a working PDF build.",
        "Choose a working engine and inspect the build with --verbose.")
    add("check-options",
        "The requested check options cannot be applied together.",
        "Review --help debug and run --check separately.")
    add("chem-client chem-expression chem-helper office-chem-client",
        "A chemistry expression could not be converted by the helper.",
        "Check the formula syntax and availability of the chemistry helper.")
    add("citation-engine-unsupported",
        "The selected engine cannot process this citation mode.",
        "Choose a supported engine or use Pandoc citeproc.")
    add("citation-style-override csl-cached csl-default csl-pandoc-copy",
        "Citation style selection used an override, default or cached copy.",
        "Select the intended CSL file explicitly and check discovery with --verbose.")
    add("column-measure-failed column-measure-unsupported",
        "Column widths could not be measured on this route.",
        "Supply explicit column widths or select a writer with measurement support.")
    add("comment-block-unclosed obsidian-comment-unclosed",
        "A block comment has no matching end marker.",
        "Close the comment before the next visible paragraph.")
    add("config-not-mapping folder-config-not-mapping config-read-failed folder-config-read-failed "
        "metadata-read retained-global-metadata-invalid-yaml retained-global-metadata-unreadable",
        "A settings or metadata file could not be read as a mapping.",
        "Check read access and use a YAML mapping with correctly indented keys.")
    add("config-setting-unknown option-at-top-level metadata-alias",
        "A setting has an unexpected name or location.",
        "Check the key and its nesting against --doc generated/settings.")
    add("control-characters",
        "The input contains control characters.",
        "Remove unintended non-printing characters from the source.")
    add("converter-missing converter-passed-over engine-try-next engine-fallback "
        "fallback-engine-generated fallback-engine-unusable",
        "A conversion candidate was unavailable or failed and pdfmd considered another route.",
        "Use --doctor to check the requested tools and select a working engine or converter.")
    add("cover-missing css-missing header-file-unreadable eisvogel-local-unreadable",
        "A requested style or header resource could not be read.",
        "Correct the file path and check permissions.")
    add("crop-already-pdf crop-written picture-pages",
        "The export selected an existing PDF or wrote cropped pages.",
        "Check the selected pages and destination with --help crop.")
    add("crop-empty-page crop-pages-blank",
        "No visible page content was found for cropping.",
        "Select a page with content or turn cropping off.")
    add("crop-failed crop-input-missing",
        "The requested crop could not be made.",
        "Check the source PDF, page range and available PDF tools.")
    add("crossref-unavailable crossref-version",
        "The cross-reference filter is missing or incompatible with Pandoc.",
        "Check the versions of Pandoc and pandoc-crossref together.")
    add("csv-delimiter",
        "The records suggest a different field separator.",
        "Specify the delimiter used consistently throughout the file.")
    add("csv-empty csv-open csv-sheet-open csv-sheet-unconverted spreadsheet-unreadable",
        "The table has no readable data source.",
        "Provide inline CSV or a readable file and check the spreadsheet converter.")
    add("csv-note-mode",
        "The CSV note setting is unknown.",
        "Choose short, off or full.")
    add("csv-preview",
        "The CSV table exceeds the preview limits.",
        "Adjust --csv-rows or --csv-cols to include the required data.")
    add("csv-widths",
        "The supplied widths do not match the CSV columns.",
        "Give one width for each column in the header.")
    add("csv-widths-unread",
        "widths= on a .csv block is a list of numbers or percentages, and the value is something else.",
        "Write widths=\"3,2,1\" or widths=\"30%,*\", or put a mode such as {widths=keep} at the end of the caption.")
    add("diagram-cache-outside",
        "The diagram cache falls outside the live project.",
        "Choose a cache directory inside the project.")
    add("diagram-disabled",
        "A zero diagram timeout leaves diagrams as code.",
        "Set diagram-timeout to a positive duration to draw them.")
    add("diagram-draw diagram-failed",
        "The diagram renderer could not draw the block.",
        "Check the diagram syntax and the named renderer with --doctor.")
    add("diagram-tool-missing graphviz-node graphviz-package katex-node mathjax-node",
        "A drawing or maths tool lacks a required program or package.",
        "Check the named dependency with --doctor and make it available on PATH.")
    add("diagram-timeout diagram-timeout-skip diagram-timeout-unavailable",
        "The diagram renderer exceeded its time budget or could not be timed.",
        "Simplify the diagram and check the diagram-timeout setting.")
    add("direct-html-engine direct-mathml direct-retry direct-script code-not-run",
        "The direct conversion route has limited support for the source or its scripts.",
        "Check the selected engine and pre-render content that depends on scripts.")
    add("direct-typst-failed direct-typst-missing",
        "Typst could not compile the source.",
        "Check Typst with --doctor and inspect the reported source location.")
    add("disabled-invalid",
        "The disabled feature list contains an unknown entry.",
        "Use the feature names in --setup.")
    add("document-tool-path document-user-setting folder-auto-code-ignored "
        "folder-config-machine-setting profile-ignored-in-document",
        "A project tried to set a machine or user preference.",
        "Move the intended setting to the user configuration after reviewing it.")
    add("document-limit-clamped document-limit-invalid document-limit-permission "
        "trusted-read-cap-raised",
        "A document limit is invalid or subject to a user-level cap.",
        "Review the effective limit and configure the cap in the user settings.")
    add("ebook-math-text weasyprint-formula weasyprint-katex-failed weasyprint-katex-fallback "
        "weasyprint-math-text weasyprint-mathjax-failed weasyprint-mathjax-text",
        "The chosen route could not typeset some maths as requested.",
        "Check the formula and maths renderer or choose a TeX engine.")
    add("edit-attachment-loss edit-source-loss",
        "Rebuilding from an edited source may discard attached material.",
        "Keep the original PDF and restore its sources to a separate folder first.")
    add("edit-chapters edit-empty-folder edit-file-count edit-report edit-target",
        "The editing command needs a suitable document or chapter selection.",
        "Choose an existing source and check the chapter filenames.")
    add("edit-editor-missing",
        "The editor or terminal interface is unavailable.",
        "Select an installed editor with --editor.")
    add("edit-filter edit-package edit-pdf-package history-command-package history-package "
        "keep-source-package last-build-package obsidian-comment-support-missing tables-package "
        "toml-unavailable",
        "A required pdfmd component or optional library is missing.",
        "Check the running installation with --version and restore the named component.")
    add("edit-pdf-read edit-read edit-source-missing",
        "The editor could not read the document or recover its source.",
        "Check file access and use the original Markdown if the PDF has no source.")
    add("edit-pdf-readonly edit-deliver-failed",
        "The target PDF or destination folder could not be written.",
        "Check permissions and free disk space, or restore the PDF to a writable folder.")
    add("edit-sibling-kept",
        "A file above the document's folder and its block in the edited source were both changed, or the block could not hold the change.",
        "Take the text you want from the kept folder, put it into the block in the document and edit the PDF again.")
    add("edit-kept",
        "The edited source was kept because the PDF was not replaced.",
        "Continue editing in the named folder and rebuild from there.")
    add("edit-tasks-exist",
        "An editor task file already exists.",
        "Review the existing tasks before changing the editor configuration.")
    add("embed-external embed-image-ambiguous embed-unavailable embed-failed picture-embed-missing "
        "image-map-unavailable",
        "An image or embedded resource could not be selected reliably.",
        "Give a unique local path and check the file is readable.")
    add("embed-lua-untrusted lua-refused lua-skipped lua-trust-failed lua-trust-missing",
        "A Lua filter is unavailable or lacks the required trust.",
        "Inspect the named script and its path before deciding whether to trust it.")
    add("embed-macro-data embed-option-invalid embed-px-to-pt-invalid",
        "An embedding option or macro value could not be applied.",
        "Check the recorded setting and use the documented type and units.")
    add("emoji-font-missing main-font-missing mono-font-missing preferred-font-missing "
        "font-substituted glyph-undrawn font-retry script-font-retry",
        "A selected font or glyph is unavailable and text may use a substitute or be missing.",
        "Run --check-fonts and choose an installed font covering the affected characters.")
    add("mono-font-fallback",
        "Monaspace Neon (the default code font) is not installed; JetBrains Mono is used instead.",
        "Run `pdfmd --install fonts:neon` to install Monaspace Neon, set monofont:, or pass --mute mono-font-fallback.")
    add("excerpt-id-absent excerpt-key-absent excerpt-key-conflict excerpt-marker-key "
        "excerpt-markers-unresolved excerpt-remark-removed excerpts-newer excerpts-resolution",
        "An excerpt marker, key or stored record needs reconciliation.",
        "Run --excerpts check and match the marker to the current record and source key.")
    add("fallback-mode-invalid",
        "The fallback setting is unknown.",
        "Choose an engine-fallback mode from --help output.")
    add("figure-fit",
        "The figure needs fitting to the available page area.",
        "Reduce the image dimensions or shorten its caption.")
    add("filters-disabled",
        "The bundled Lua filters are unavailable.",
        "Check that the pdfmd_lua package and its filter files are installed.")
    add("fix-tables-conflict fix-tables-input table-command-conflict table-command-error "
        "table-command-notice table-input table-names-multiple",
        "The table command needs a compatible input and operation.",
        "Check --help tables and run one operation on a named Markdown file.")
    add("raw-latex-left-out",
        "HTML, Typst, slides and EPUB have no place for raw LaTeX that is not maths, so the output lacks it.",
        "Build with --raw to have it converted or drawn, write it as Markdown, or choose a LaTeX engine.")
    add("flat-raw flat-rich-table",
        "The target Markdown cannot represent all the original formatting.",
        "Simplify the raw content or table, or choose a richer writer.")
    add("flavour-override-invalid flavour-preset-invalid flavour-preset-scope",
        "The requested Markdown flavour setting cannot be applied here.",
        "Choose a recognised flavour and check where the override is set.")
    add("folder-config-owner-mismatch",
        "The folder settings have an unexpected owner.",
        "Verify ownership and use your own configuration for trusted settings.")
    add("font-download",
        "A font download was requested or failed.",
        "Check the named font locally and select an installed alternative.")
    add("fullcite-block-missing fullcite-inline-missing",
        "The full citation key has no matching reference.",
        "Correct the key or add its entry to the bibliography.")
    add("global-lua-reader-relative",
        "A global Lua reader uses a relative path.",
        "Give its absolute path in the user configuration.")
    add("hidden-attached hidden-calculator hidden-label",
        "Hidden content still affects attachments, calculations or references.",
        "Check the hidden block and remove references to material you intend to exclude.")
    add("history-ambiguous history-input-missing history-target history-version-missing",
        "The requested history entry or document could not be selected uniquely.",
        "List the document history and specify the exact file and version.")
    add("history-document-read history-read history-version-read history-write history-restore "
        "history-rollback",
        "The history store or document could not be read, written or restored.",
        "Check the history path, permissions and available backup before retrying.")
    add("indent-div-invalid",
        "A class resembles an indent directive but does not match its syntax.",
        "Write ::: {indent=3in} or ::: noindent.")
    add("indent-invalid",
        "The indent value is neither a recognised switch nor a length.",
        "Use indent=false, indent=true or a length such as indent=2em.")
    add("install-d2-checksum install-git-checksum install-pandoc-checksum install-qpdf-checksum install-typst-checksum node-checksum",
        "The downloaded program matched the SHA-256 checksum listed for its release.",
        "No action is needed; the checksum was verified before unpacking.")
    add("git-install-confirm",
        "Apple's Command Line Tools installer for git was declined or could not prompt in this non-interactive run.",
        "Run `pdfmd --install git` in a terminal and confirm, pass `--yes`, or install git with Homebrew.")
    add("install-no-checksum",
        "No SHA-256 checksum was available for the requested program download (offline, GitHub's hourly rate limit, or the release lists none).",
        "pdfmd never downloads a program without a checksum. Try again later, set GITHUB_TOKEN, or install the program yourself.")
    add("install-pinned-release",
        "GitHub's release list could not be read or listed no checksum, so pdfmd fell back to its pinned release and SHA-256.",
        "No action is needed; the downloaded archive is still verified against the pinned SHA-256.")
    add("install-dir-fallback",
        "A requested asset was found in its original folder after the install destination changed.",
        "Keep that copy in place or install it again in the new folder.")
    add("install-dir-untrusted-source",
        "A document, metadata file or folder tried to choose an install folder.",
        "Set it in the user or per-install config, the environment or on the command line.")
    add("install-dir-unwritable",
        "pdfmd could not create or write to an install folder.",
        "Check the named setting, free space and folder permissions, then retry the install.")
    add("install-managed-python",
        "The Python installation is externally managed.",
        "Use a virtual environment for Python packages.")
    add("pdf-tool-install",
        "A PDF tool installer was unavailable, failed or could not verify the Windows Ghostscript download.",
        "Check the command with --dry-run and the package source. For Ghostscript use a release with a SHA-256 digest.")
    add("pdf-tool-confirm",
        "A system PDF tool installation was not approved.",
        "Review the command with --dry-run. Confirm in a terminal or add --yes to approve it.")
    add("install-number-invalid",
        "An installation setting is not a valid number.",
        "Correct the reported setting or remove it to restore its default.")
    add("internal-key-ignored",
        "Document metadata contains a private pdfmd control key.",
        "Remove that key and use the public option for the feature.")
    add("keep-source-failed",
        "The writer tried to package the original source with the export.",
        "Check the recorded outcome and keep the source separately if packing failed.")
    add("kit-aliases-invalid kit-invalid kit-manifest-invalid kit-manifest-warning kit-path-invalid "
        "kit-check kit-markup",
        "A kit declaration needs attention.",
        "Check the .kit manifest, resource names and paths against --doc kits.")
    add("kit-code kit-helper-path",
        "The kit uses executable code or a helper path.",
        "Review the kit and its helper before enabling it.")
    add("kit-config-disabled kit-uninstall-disabled user-config-disabled",
        "The current configuration prevents a persistent settings change.",
        "Check PDFMD_CONFIG and choose a writable user configuration.")
    add("kit-dependency-pin-missing kit-dependency-unreadable kit-folder-missing kit-load-failed "
        "kit-list-warning kit-selected-warning",
        "A kit or a pinned dependency could not be loaded as requested.",
        "Run --kits and check the selected kit folder and dependency versions.")
    add("kit-install-error kit-install-warning kit-uninstall-error kit-event",
        "A kit management operation reported a change or failure.",
        "Inspect --kits and check the source and destination before repeating the operation.")
    add("kit-metadata-write",
        "Generated kit metadata could not be written.",
        "Check temporary storage and write permissions.")
    add("kit-resource-file kit-resource-folder kit-resource-hidden kit-resource-scan",
        "A kit resource could not be discovered or read.",
        "Check the resource declaration, visibility and read permissions.")
    add("kit-resource-shadow kit-resource-shadowed kit-shadowed",
        "Several kits or resources have the same name.",
        "Rename the conflicting resource or change kit precedence.")
    add("partial-references-cached partial-references-counted "
        "partial-references-missing partial-references-scanned section-references-cached "
        "section-references-estimated section-references-missing section-references-scanned",
        "A partial build relies on labels or references from outside the selected text.",
        "Run a full build to refresh cross-references before exporting the section.")
    add("linebreak-unknown pagebreak-unknown markup-kind-unknown raw-invalid",
        "The requested markup kind is unknown.",
        "Choose a supported kind from --help raw.")
    add("lookup-fuzzy",
        "An approximate filename match selected the input.",
        "Use the exact filename or disable automatic lookup with --no-auto lookup.")
    add("math-digit",
        "A digit immediately after the closing dollar prevents inline maths recognition.",
        "Insert a space after the closing dollar or move the digit inside the formula.")
    add("md-macro md-macro-defined",
        "Markdown expansion encountered a macro definition or use.",
        "Check the macro name, definition and arguments at the reported location.")
    add("ms-template-link-outside project-template-symlink",
        "A template link resolves outside the project.",
        "Use a local template copy or a reviewed installed template.")
    add("template-finished-page template-without-body",
        "A file named like a template has no $body$, the place where Pandoc puts the text, so it was not used as one.",
        "Leave a finished page as it is; in a template write $body$ where the text goes, or name the file with --template.")
    add("native-info native-selected native-warning feature-lost",
        "The built-in renderer handles only a subset of document features.",
        "Check the named feature and choose a compatible Pandoc engine if needed.")
    add("native-paper-invalid native-paper-unsupported",
        "The built-in renderer cannot use the requested paper size.",
        "Select a supported paper size with --paper.")
    add("newest-ignored priority-duplicate priority-never ranking-choice ranking-generated "
        "ranking-invalid ranking-scope ranking-selection",
        "File ranking or an explicit selection affected which input was chosen.",
        "Use --which to review the candidates and name the intended source explicitly.")
    add("note-embed-selector-unverified note-embed-unresolved wikilink-heading-missing "
        "wikilink-note-ambiguous wikilink-note-missing wikilink-note-unread",
        "An embedded note or its selected section could not be resolved reliably.",
        "Check the note path and the exact heading or block identifier.")
    add("note-embed-total-limit wikilink-embed-depth wikilink-target-embed-depth",
        "Nested note expansion reached a size or depth limit.",
        "Break recursive links and reduce the number of nested embeds.")
    add("numbered-reference-list",
        "A numbered list was considered for reference conversion.",
        "Check the source list and choose --numbered-references on or off explicitly.")
    add("obsidian-attachment-folder-outside obsidian-vault-image-outside "
        "obsidian-vault-settings-outside wikilink-metadata-discovery-outside "
        "wikilink-metadata-outside",
        "A vault resource resolves outside its allowed location.",
        "Move the resource inside the vault and use a vault-relative link.")
    add("ocr-pin ocr-tools-extract ocr-tools-install ocr-tools-missing",
        "The requested OCR tools are unavailable or could not be prepared.",
        "Use --doctor to check the OCR programs, paths and language files.")
    add("odt-reference-writer odt-soffice-missing office-writer-missing",
        "The selected Office conversion needs a compatible writer.",
        "Use --doctor to check the available Office writers and select one explicitly.")
    add("office-collect-missing office-media office-pictures office-drawing-failed "
        "office-drawing-tool",
        "An Office graphic needs a readable source and a working drawing tool.",
        "Check the named media file and available image converters.")
    add("office-defaults-timeout",
        "Preparing Office defaults exceeded the time limit.",
        "Check the Office converter and its timeout setting.")
    add("office-look-lost",
        "Pandoc wrote an office file out of another one, so fonts, colours and page layout are gone.",
        "Install LibreOffice, or leave out the option that the message names; --converter odt=pandoc asks for Pandoc without this warning.")
    add("office-links-left-out",
        "The office file only links to a picture or another file on a disk or in the web, and does not hold it.",
        "--include-linked takes it in, for a file that you trust; or put the picture into the file in the word processor.")
    add("outside-left-out",
        "Convert took the file from outside the project, so it counts as a stranger's: it reads no other file and nothing from the web, and runs no code.",
        "Drop the missing pictures onto Convert too. For everything else put the file into a project of yours and convert it there.")
    add("office-linked-missing",
        "--include-linked was asked for, but a picture that the office file links to is not there or is no picture.",
        "Put the picture where the file looks for it, or into the file in the word processor.")
    add("office-input-pictures",
        "The pictures of a Word, OpenDocument or Rich Text file could not be saved beside the output, where a file has the name media.",
        "Choose another output folder with -o, or --self-contained for a web page.")
    add("office-input",
        "A Word, OpenDocument or Rich Text input was read and cleaned by Pandoc for a non-PDF target.",
        "Use default PDF output for direct LibreOffice conversion, or --mute office-input to silence this line.")
    add("office-comments-left-out",
        "The Word input carried margin comments, which Pandoc omits when converting to another format.",
        "Use PDF or an Office target through LibreOffice to keep comments, `pdfmd --import FILE` to open the file as a project with comments kept, or --mute office-comments-left-out to silence this note.")
    add("office-import",
        "An Office document was unpacked into a new pdfmd project folder by `pdfmd --import`.",
        "Edit the extracted Markdown file in that folder and rebuild with pdfmd, or --mute office-import to silence this line.")
    add("option-ignored-by-writer",
        "One or more command-line formatting options have no effect on the selected output format or PDF engine.",
        "Drop the named option, choose an output format or engine that honours it, or --mute option-ignored-by-writer to silence this note.")
    add("office-kit-preamble-changed office-kit-preamble-invalid-utf8 "
        "office-kit-preamble-mode-conflict office-kit-preamble-unsettled office-latex-preamble",
        "An Office preamble could not be used consistently.",
        "Check UTF-8 encoding, preamble selection and conflicting kit settings.")
    add("office-latex-engine office-latex-unsupported",
        "The Office writer cannot render this LaTeX with the current engine.",
        "Choose a compatible TeX engine or simplify the LaTeX fragment.")
    add("office-markup office-page-numbers office-properties office-reference "
        "office-reference-numbers office-styles office-table-centring office-template-text "
        "table-style-office",
        "Office formatting depends on the reference document and writer capabilities.",
        "Check the reference document, named styles and --help office.")
    add("office-profile-command office-profile-hook office-profile-message",
        "An Office profile command or hook returned a message.",
        "Review the profile code and the arguments of the reported command.")
    add("office-profile-refused office-profile-unusable office-profile-used",
        "Office profile selection depends on availability and trust.",
        "Check the selected profile and choose a reviewed user profile.")
    add("open-command-failed open-windows-failed opener-missing",
        "The system could not open the generated file.",
        "Check the file association or open the output manually.")
    add("output-large",
        "The generated file exceeds the output size budget.",
        "Reduce embedded resources or adjust --max-output-mb.")
    add("dry-run",
        "The plan of a build that was asked for with --dry-run; nothing was written.",
        "Run the same command without --dry-run to build.")
    add("output-locked",
        "The file to be written is there already and another program holds it, or it is write-protected.",
        "Close the file in the other program, or remove its write protection, and build again.")
    add("output-preserved output-stale stale-output",
        "An earlier output remains on disk and may predate this build.",
        "Check the exit code and rebuild successfully before using that file.")
    add("bibliography-cache-conflict",
        "A bibliography cache entry could not be verified against the selected entries.",
        "Check the named file and its permissions. Move any conflicting entry aside and rebuild.")
    add("bibliography-changed",
        "The bibliography could not be opened as the file admitted by the project check.",
        "Check the path and its links, then rebuild with a stable local file.")
    add("typst-bibliography-snapshot",
        "Under refusal Typst uses a checked copy so a later substitution cannot change the bibliography.",
        "Keep the content-named copy beside a standalone export.")
    add("bibliography-lookup",
        "The resource search missed a bibliography that exists in the invocation folder.",
        "Place it beside the document or give its full path.")
    add("outside-bibliography-raw-tex outside-bibliography-refused",
        "A bibliography outside the project was restricted by the resource or raw TeX policy.",
        "Review its contents and use a local data-only bibliography.")
    add("data-image",
        "The cache compiles a .tex, and LaTeX cannot read this type of embedded picture from it.",
        "Embed a PNG, JPEG, PDF or SVG picture, or build once with --no-cache.")
    add("svg-inner-picture",
        "An SVG links to a picture file that its converter does not find or does not open.",
        "Put the file into the SVG's folder or below it, or embed it in the SVG.")
    add("pagebreak-slides",
        "The slide writer handles page boundaries differently.",
        "Use slide headings or slide separators.")
    add("pagecite-ambiguous pagecite-no-locator pagecite-orphan",
        "A page citation lacks an unambiguous source or locator.",
        "Give the citation key and page locator together.")
    add("pandoc-defaults-suffix",
        "Pandoc defaults resolution depends on the filename suffix.",
        "Name the exact defaults file including its extension.")
    add("pandoc-old",
        "The installed Pandoc predates the supported versions.",
        "Select a supported Pandoc version and check it with --doctor.")
    add("partial-marker-missing partial-numbered section-numbered section-part-numbering",
        "Partial output depends on the source markers and section numbering.",
        "Check the requested section and the order of the parts.")
    add("pdf-image-tool raw-svg-tool svg-conversion",
        "The writer needs another image format and conversion is unavailable.",
        "Check the image tools with --doctor or provide a pre-converted image.")
    add("pdf-source-present pdf-source-restore source-bundle-details source-bundle-notice "
        "source-detail source-images-linked",
        "The PDF source package may include attachments or links to external files.",
        "Inspect --check-source before restoring and keep any linked assets available.")
    add("polish-error polish-failed polish-rotated step-failed:polish",
        "The PDF finishing step could not apply all requested changes.",
        "Inspect the original pages, rotation and reported PDF error before retrying.")
    add("preambles-multiple",
        "Several preamble files are candidates.",
        "Keep the intended preamble in the discovery folder and move the others.")
    add("profile-active",
        "A CLI, environment or user setting selected a run profile.",
        "Use --profile off for one ordinary run.")
    add("raw-block-image raw-inline-image raw-text",
        "The writer cannot preserve this raw fragment directly.",
        "Supply an equivalent native block, image or text for the selected format.")
    add("raw-latex-cache raw-typst-cache raw-latex-failed raw-typst-failed",
        "A raw fragment needs a working compiler and a usable cache.",
        "Check the fragment syntax, compiler and cache permissions.")
    add("remote-image-failed remote-images-off",
        "A remote image is unavailable or remote loading is disabled.",
        "Use a local copy with a relative path.")
    add("restore-edited restore-settings-exist",
        "Restoration found existing settings or local edits.",
        "Compare the existing files and restore to a separate destination.")
    add("restore-file-hash restore-manifest-invalid restore-picture-invalid restore-resource-data "
        "restore-source-hash",
        "An embedded resource or manifest failed validation.",
        "Use a verified copy of the original export and compare its source files.")
    add("restore-excerpts restore-filter restore-global-metadata restore-metadata restore-report "
        "restore-style",
        "Restoring the document also involves companion files or settings.",
        "Review the listed resources and restore missing originals alongside the source.")
    add("restore-input restore-path restore-pdf-read restore-picture-missing",
        "A restore input, attachment or destination is unavailable.",
        "Check the input with --check-source and use a writable destination.")
    add("rewrite-name-invalid",
        "The replacement output name is invalid.",
        "Choose a valid filename with -o.")
    add("rst-code-options rst-empty-directive rst-unresolved-roles",
        "The reStructuredText reader cannot apply this directive, role or option.",
        "Check indentation, directive content and role definitions.")
    add("parts-skipped",
        "A document in the parts folder is not a Markdown file and was left out.",
        "Save it as .md to include it, or start its name with _ to leave it out on purpose.")
    add("scaffold-neighbour scaffold-skipped",
        "Scaffold discovery found another candidate or skipped an input.",
        "Check neighbouring filenames and name the intended scaffold explicitly.")
    add("serve-parent-invalid",
        "The server parent process setting is invalid.",
        "Supply a valid parent process ID or unset PDFMD_SERVE_PARENT.")
    add("setup-comments",
        "Saving configuration may affect YAML comments.",
        "Keep a copy or edit the configuration as text to preserve comments.")
    add("shrink-invalid step-failed:shrink",
        "PDF compression settings or the shrinker prevented the requested reduction.",
        "Check --shrink and the available shrinkers with --doctor.")
    add("single-newline-mode-invalid unclosed-comment-mode-invalid",
        "The selected text handling mode is invalid.",
        "Correct the named option or remove it to use the flavour default.")
    add("skim-archive",
        "The Skim notes archive could not be read.",
        "Check read access and export the Skim notes again.")
    add("smiles-draw smiles-file smiles-helper",
        "A molecular drawing could not be produced from the SMILES input.",
        "Check the molecule syntax, file path and drawing helper.")
    add("split-roundtrip",
        "The split files did not reproduce the source as expected.",
        "Compare the reconstructed document with the original before using the parts.")
    add("stamp-info stamp-version stamp-warning stamp-write step-failed:stamp",
        "Version stamping depends on the selected history and writable metadata.",
        "Check --help history and the version field, or use --no-stamp.")
    add("style-install-error",
        "The requested style could not be installed.",
        "Check the style source and write access to the destination.")
    add("typst-template-cache-conflict",
        "A cached Typst template or partial is not a regular file with the generated contents.",
        "Check the named entry, move any conflicting file or link aside and rebuild.")
    add("typst-resource-type",
        "A Typst resource candidate is not a regular file. Opening a named pipe can block the build.",
        "Supply a regular file in the resource search path.")
    add("typst-resource-copy",
        "pdfmd could not admit or copy a resource for the Typst project.",
        "Put a readable copy beside the document or export. Check the named refusal setting "
        "or raise --max-asset-mb if the file exceeds the budget.")
    add("typst-drive-separators",
        "Repeated separators after a Windows drive letter could change the Typst project path.",
        "Use a single slash after the drive letter in resource names.")
    add("typst-export-embedded",
        "The Typst export uses a resource extracted temporarily from an assembled document.",
        "Keep the content-named copy beside the exported source.")
    add("typst-csl-old-pandoc",
        "Pandoc before 3.1.10 writes no style for a native Typst bibliography (--no-citeproc), so the CSL style is dropped.",
        "Upgrade Pandoc, or use citeproc (drop --no-citeproc) or the LaTeX route.")
    add("typst-export-picture",
        "A relative name beside the Typst export would miss the selected picture or open a different file.",
        "Compile the export with --root=/ or keep the export beside its pictures.")
    add("typst-report-fonts",
        "The patch report route now includes fonts installed through pdfmd in Typst's search.",
        "Check the selected families and pin the desired main font if the layout changes.")
    add("typst-font-fallback",
        "Typst cannot see the preferred font family, so pdfmd chose Typst's bundled Libertinus Serif.",
        "Set TYPST_FONT_PATHS or --font-path to a folder that holds the font, or run pdfmd --install fonts.")
    add("tex-bin-no-engine",
        "PDFMD_TEX_BIN names a folder without lualatex, xelatex, pdflatex or latexmk, so pdfmd looks for TeX elsewhere.",
        "Name the folder that holds the programs themselves (for example /usr/local/texlive/2026/bin/x86_64-linux), or unset it.")
    add("mdz-refused",
        "The .mdz is not opened: it is no ZIP, is damaged or over a limit, has a name that is not allowed, or does not say which file is first.",
        "Follow the line itself: --entry NAME, --mdz-lenient, or a limit (mdz-max-...) in your own config.")
    add("mdz-read",
        "The system could not read the .mdz or write its scratch copy.",
        "Check the file's permissions and the free space in the temporary folder.")
    add("mdz-irregular",
        "Something in the .mdz is not as MDZip's specification asks, or two of its names differ only in upper and lower case.",
        "Tell whoever made the archive. pdfmd reads it as the line says.")
    add("mdz-left-out",
        "A name in the .mdz is not allowed, and --mdz-lenient left that file out.",
        "Have the file renamed in the archive if it is needed.")
    add("mdz-not-unpacked",
        "This system cannot hold a file of the .mdz under its name, so it stays inside.",
        "Rename it in the archive on a system that can hold it.")
    add("mdz-code-outside",
        "A document in somebody else's .mdz names a Lua filter or reader that lies outside the archive.",
        "Read the file first. To use it, name it in your own config, or unpack the archive and build the folder.")
    add("mdz-code-held",
        "Code that came in the .mdz (a filter, or a file that a tool runs by itself) was not run.",
        "Read it with pdfmd --unpack FILE.mdz, then add --trust-embedded to run it.")
    add("mdz-latex-held",
        "LaTeX that came in somebody else's .mdz was left out, since LaTeX can read any file of the computer that builds it. Formulas, and commands that are known to read nothing, are not affected.",
        "Read it with pdfmd --unpack FILE.mdz. Then allow it: answer y or a at the question, choose it in Colophon, or add --trust-embedded.")
    add("mdz-trust-remembered",
        "Code in the .mdz ran because its exact code hash was previously trusted for this file.",
        "Remove its entry from trusted-mdz.json in your pdfmd config folder to prompt again.")
    add("mdz-trust-declined",
        "You declined to run code inside the .mdz at the trust prompt.",
        "Run again and answer y or a, or add --trust-embedded after inspecting with --unpack.")
    add("mdz-project",
        "The .mdz holds separate documents, and a build makes one of them.",
        "Name another one with --entry; --list shows them.")
    add("mdz-pictures-stay",
        "The output names its pictures, which lie in the .mdz and not beside it.",
        "Unpack the archive with --unpack and build in that folder.")
    add("mdz-unpack-exists",
        "The folder that --unpack would write is there already and holds something.",
        "Name another folder with -o.")
    add("mdz-limit-invalid",
        "A limit for .mdz files in your config is not a number of 0 or more, so the default is used.",
        "Correct the mdz-max-... option; 0 is no limit.")
    add("mdz-dead-link",
        "A symbolic link inside the project points to a missing or unreadable target, so it was skipped while writing the .mdz.",
        "Fix or remove the broken symlink and write the .mdz again if the file is needed.")
    add("mdz-link-loop",
        "A folder in the project is a symbolic link to a folder that it lies in, so it was left out of the .mdz: its files would go in without end.",
        "Nothing, if the files are in the .mdz by their own names; else put a copy of the folder in place of the link.")
    add("mdz-not-utf8",
        "A Markdown file in the new .mdz is not UTF-8 text. It went in as it is, but the format asks for UTF-8 and other programs may show wrong letters.",
        "Save the file as UTF-8 in your editor and write the .mdz again.")
    add("mdz-write-error",
        "Writing or read-back verifying the .mdz failed; any existing archive was left untouched.",
        "Check free space, permissions, path limits and mdz-max-... settings, then try again.")
    add("mdz-share-used-excluded",
        "A file that the document references or that the last build opened is excluded from the shared .mdz.",
        "Include the file with --share-with NAME (or --share-with pictures=all), or expect the isolated build check to fail.")
    add("mdz-share-settings-unreadable",
        "A settings file in the project could not be read (invalid YAML, not UTF-8, not a mapping, or unreadable), so it was left out of the shared .mdz.",
        "Correct or remove the named settings file and run --share again if the copy needs its settings.")
    add("mdz-share-code",
        "The shared .mdz holds files that a build runs: Lua filters, a Quarto document, or settings that a tool runs by itself.",
        "Whoever opens the copy is asked before they run. Leave them out with --share-without NAME if the copy is to be read only.")
    add("mdz-share-kit",
        "The kit that the document uses went into the shared .mdz with its licence files, so a reader without it gets the same pages.",
        "Nothing. --share-without kit:NAME leaves it out, for readers who have it.")
    add("mdz-share-kit-state",
        "The kit in the shared .mdz is not as it was published (changes that are not committed, files left out), or a file of it names a folder of your computer.",
        "Commit or undo the changes, or correct the named file, and share again. --share-without kit:NAME leaves the kit out.")
    add("mdz-kit-own",
        "The .mdz brought a kit that you have installed in another state. Yours was used, so pages may look different from the sender's.",
        "Add --mdz-kits packed to use the one that came, or set mdz-kits: packed in the options of your config.")
    add("mdz-kits-invalid",
        "The option mdz-kits says neither own nor packed, so your own kit is used where you have one.",
        "Write mdz-kits: own or mdz-kits: packed in the options of your config.")
    add("mdz-share-not-kept",
        "--share-keep could not write the choices into .pdfmd/config.yaml: it is read-only, cannot be read, or cannot be changed without touching other lines. It is unchanged.",
        "Correct the file at the line that is named, or write the `share:` block by hand, then share again with --share-keep. The copy itself is made.")
    add("mdz-share-check-failed",
        "The isolated build of the written shared .mdz failed, lacked something that the document's own build has, or gave another PDF.",
        "The copy is written all the same. Look at the place that the line names: a file or package that the copy lacks can be put in (--share-with), "
        "and a setting that only your computer has belongs into the document. Then run --share again.")
    add("mdz-share-check-skipped",
        "Neither pypdf nor pdftotext is available, so the isolated build check could not compare PDF page count and text.",
        "Install pypdf or poppler (pdftotext) to verify shared .mdz builds automatically.")
    add("mdz-save-conflict",
        "The .mdz archive changed on disk since it was opened for editing, so the save was written to a sibling conflict copy.",
        "Compare the original archive and the conflict copy, then merge the edits or pass overwrite_conflict when saving intentionally.")
    add("mdz-save-quarantine",
        "Saving the .mdz could not restore its macOS download mark (com.apple.quarantine).",
        "Treat the saved archive as downloaded from outside and check its permissions or extended attributes.")
    add("mdz-git-kept",
        "The folder in which an .mdz was edited holds a git repository, which does not travel in the archive yet, so the folder was not removed.",
        "Copy the repository out of the folder if you need it; the archive itself is complete without it.")
    add("mdz-outside-file",
        "An .mdz that was not saved on this computer names a file that is not in it. A build of such an archive uses its own files only, so the named one was left out.",
        "Ask the sender to put the file into the .mdz. If you trust the archive, build it with --trust-embedded.")
    add("mdz-save-repacked",
        "The opened .mdz held files packed by a method that the format doesn't allow (bzip2, LZMA). The save packed them again, so that every program for .mdz files opens it.",
        "Nothing: what is in the files is the same.")
    add("mdz-save-symlinks",
        "Saving back into the .mdz kept existing symbolic link entries from the original archive without following them or adding new ones.",
        "Save with symlink_policy='remove' or symlink_policy='regular' to repair the archive with the user's agreement.")
    add("tool-path-unusable",
        "A PATH entry for a tool exists but cannot be run (for example a link without .exe on Windows).",
        "Remove or rename the entry, or name the real tool with the tool-path setting or flag.")
    add("table-ascii table-ascii-mixed-box table-box-limit",
        "A text grid resembles a table but needs consistent borders and column boundaries.",
        "Align the borders or use a pipe table with an explicit header separator.")
    add("table-backup table-roundtrip",
        "The table operation needs a backup or a successful round trip.",
        "Keep the original and compare the converted table before replacing it.")
    add("table-height-mode-invalid table-height-shrink-invalid table-numbers-invalid "
        "table-option-invalid table-options-scalar",
        "A table option has an unsupported value or structure.",
        "Check the table options against --help tables and supply a mapping.")
    add("table-height-overflow table-height-pin-unavailable table-height-shrink-unavailable "
        "table-measure-shape",
        "The table cannot be fitted or measured reliably for the page.",
        "Split long rows or reduce cell content and check the selected writer.")
    add("table-mismatch",
        "A row or separator has a different number of cells from the header.",
        "Give each row one cell per header column and escape literal pipes.")
    add("table-repair table-separator table-unparsed",
        "The reader needs a consistent table structure and header separator.",
        "Align the columns and put one dashed separator cell below each heading.")
    add("table-tabularray-unavailable",
        "The requested table route needs the tabularray TeX package.",
        "Check the TeX installation or choose another table style.")
    add("tex-aux-kept tex-bibliography-cache-copy tex-cache-child-fallback tex-cache-directory",
        "The TeX build retained auxiliary files or changed its working cache.",
        "Check the reported folder, its permissions and the cache location.")
    add("tex-error-cause tex-error-location tex-exhausted tex-retry tex-stopped tex-repair-invalid "
        "tex-repair-packages tex-repaired",
        "TeX reported a compilation problem or a repair attempt.",
        "Inspect the first TeX error with --verbose and correct the source or missing package.")
    add("typst-error-location",
        "Typst reported an error in a generated file that pdfmd matched to a unique line in the sources.",
        "Check the named source file and line, and inspect the full build record for Typst's original message.")
    add("tex-input-shadow",
        "A local TeX file shadows another file on the search path.",
        "Rename the unintended local file and check TeX input directories.")
    add("text-markdown-kept",
        "Converted Markdown was retained after input processing.",
        "Check the recorded path and the text-to-markdown selection.")
    add("toml-disabled",
        "TOML metadata processing is disabled.",
        "Use YAML metadata or enable the TOML reader.")
    add("tool-pin-missing",
        "The selected tool path does not resolve to an executable.",
        "Correct the pinned path or remove it to use normal discovery.")
    add("translit-invalid",
        "The requested transliteration is unknown.",
        "Choose a supported value from --translit list.")
    add("typst-anchor-missing typst-label-duplicate",
        "A Typst reference needs a unique, existing label.",
        "Define the target once and update references to match.")
    add("usage-error",
        "The command or document settings are invalid.",
        "Check the reported argument with --help all and correct its value.")
    add("wordcraft-alpha",
        "The selected Wordcraft route is experimental.",
        "Check the output carefully or select a stable converter.")
    add("explain-unknown",
        "The requested name is not in the diagnostic catalogue.",
        "Check the spelling against --doc generated/diagnostics or --help debug.")

    add("backup-folder",
        "The backup location was selected for this document.",
        "Check --backup-folder and the backup settings to change it.")

    add("backup-config-disabled",
        "The config file is disabled or YAML support is unavailable.",
        "Check PDFMD_CONFIG and the installed YAML support.")

    add("native-author",
        "An author entry has no name and was left out.",
        "Set a name for each author in the document metadata.")

    add("edit-tui",
        "The editing interface needs prompt_toolkit.",
        "Use pdfmd --install tui to make the interface available.")

    add("tex-resources-path",
        "A tex-resources entry is not a usable folder name or leaves the folder of the file that names it.",
        "Name a folder inside the project, or use the tool-paths permission or a trusted folder.")
    add("tex-resources-missing",
        "A tex-resources folder does not exist, so it was left out of TeX's search path.",
        "Correct the folder name (relative entries start beside the file that names them).")

    add("document-header-path",
        "The header path is invalid or leads outside the document folder.",
        "Use a local header file without parent segments or outside links.")

    add("labels-skipped",
        "The partial build cannot number a label after an unfamiliar caption.",
        "Use --seed-labels draft for exact counts.")

    add("parts-disabled",
        "Parts mode is switched off for this document.",
        "Set pdfmd-options.parts to auto to restore parts discovery.")

    add("keep-source-packed",
        "The readable source would introduce Unicode into an ASCII export.",
        "Use a Unicode output format for readable embedded source.")

    add("slim-default-folder",
        "The unpacked folder is outside normal discovery.",
        "Place it beside the document under the default name shown.")

    def lint(names, fix):
        for name in names.split():
            description = CODES[name][1]
            add(name, description[0].upper() + description[1:] + ".", fix)

    lint("front-matter front-matter-duplicate",
         "Close the YAML block and keep a single value for each key.")
    lint("fence-open",
         "Close the block with a matching fence on its own line.")
    lint("comment-open",
         "End the comment with --> before the next visible text.")
    lint("div-open div-stray",
         "Pair each opening fenced div with a closing ::: line.")
    lint("attr-stray",
         "Attach the attributes to the intended element.")
    lint("emphasis-empty",
         "Place text inside the delimiters or escape the literal markers.")
    lint("math-open",
         "Pair each opening $$ with a closing $$.")
    lint("image-missing file-missing link-missing bibliography-missing",
         "Check the spelling and resolve the path relative to the source file.")
    lint("figure-too-tall",
         "Reduce the figure height or shorten its caption.")
    lint("anchor-missing id-duplicate crossref-missing ref-missing",
         "Define a unique target and match its identifier exactly in the reference.")
    lint("cite-missing cite-no-bibliography bib-uncited",
         "Check the bibliography selection and match citation keys to its entries.")
    lint("numbered-references-off",
         "Use --numbered-references on to convert the list.")
    lint("footnote-missing footnote-unused",
         "Match each footnote reference to one definition with the same label.")
    lint("heading-jump",
         "Use consecutive heading levels for nested sections.")
    lint("heading-space",
         "Insert a space after the heading markers.")
    lint("heading-empty duplicate-heading heading-only",
         "Give each section a distinct heading and add its body text.")
    lint("calc-undefined calc-redefined",
         "Define the name once before using it or choose a distinct variable name.")
    lint("excerpt-unknown excerpt-key-mismatch excerpt-file excerpt-bib excerpt-locator-differs "
         "excerpt-remark-narrative excerpt-unused",
         "Compare the marker, source key and locator with --excerpts list.")
    lint("excerpt-quote excerpt-overlap",
         "Check the original wording and mark direct quotations explicitly.")
    lint("excerpt-source-missing excerpt-source-changed excerpt-box",
         "Verify the source PDF version, then check the page and selection coordinates.")
    for alias, name in CODE_ALIASES.items():
        items[alias] = items[name]
    return items


def explain(code, as_json):
    items = catalogue()
    name = code.strip().casefold()
    if name in items:
        cause, fix = items[name]
        if as_json:
            emit_json_report({"id": name, "cause": cause, "fix": fix})
        else:
            print(f"{name}\n{cause}\n{fix}")
        return 0
    suggestions = difflib.get_close_matches(name, items)
    message = f"Unknown diagnostic {name!r}."
    if suggestions:
        message += " Try " + ", ".join(suggestions) + "."
    emit("error", "explain-unknown", message, file=sys.stderr)
    if as_json:
        emit_json_report({"id": name, "error": "explain-unknown", "suggestions": suggestions})
    return 1
