"""`pdfmd -r` / `--report` / `--book`: the files of a folder built into one document (book.pdf, book.docx ...).

Moved out of `pdfmd.py`'s `run_main()` unchanged (v3.32.13); the report is built from this one function. `core` is the
`pdfmd` module itself (the file may be running as `__main__`, so it is passed in, never imported: a second import would be
a second copy with its own state). Every helper is called through the names bound at the top of `run`."""

from __future__ import annotations

import contextlib
import os
import re
import sys
from pathlib import Path

from pdfmd_base import UsageError, locked_output, result_event

from pdfmd_report import route, titles

from pdfmd_base import pandoc_run
from pdfmd_log import emit, emit_outcome, select_chatter, summary, transcript
from pdfmd_cite.aliases import apply as apply_citation_aliases
from pdfmd_build import managed_typst_fonts, page_numbers, repair_warnings, typst_project
from pdfmd_engines.memory import scoped


@scoped
def run(core, **options) -> None:
    unread = []
    try:
        with contextlib.ExitStack() as records:
            _run(core, records=records, unread=unread, **options)
    except SystemExit as error:
        if not missing(unread) or error.code != core.load_package("pdfmd_profile.degraded").EXIT_CODE:
            raise                                                      # else written, though degraded: the missing file weighs more
    for file, _ in missing(unread):
        emit("error", "run-result", f"FAIL  {core.display_path(file)}  (not in the report)", counted=False)
    if missing(unread):
        raise SystemExit(1)


def missing(unread) -> list:
    """The files the report should have had, each with its error or the reason in words: not one left out with -i, whose error is None."""
    return [(file, error) for file, error in unread if error is not None]


def _run(core, *, records, unread,
        args, default_target, embed_request, engines,
        pandoc_options, paths, stamp_overrides,
        target_format, variables) -> None:
    from pdfmd_config.project_styles import input_scope
    from pdfmd_tables.settings import writer_width_filter_args

    # the helpers of pdfmd.py this function calls, bound here so the body reads as it did in run_main()
    ASSEMBLED_FORMAT, AUTO_LOG = core.ASSEMBLED_FORMAT, core.AUTO_LOG
    AUTO_METADATA_DISABLED, BROWSER_ENGINES, BUILD = core.AUTO_METADATA_DISABLED, core.BROWSER_ENGINES, core.BUILD
    Built, DEFAULT_MARGIN, ENGINE_FAMILY = core.Built, core.DEFAULT_MARGIN, core.ENGINE_FAMILY
    ENGINE_GROUPS, EmbedPlan, HTML_TARGETS = core.ENGINE_GROUPS, core.EmbedPlan, core.HTML_TARGETS
    LATEX_ENGINES, TEX_STANDALONE_FORMATS = core.LATEX_ENGINES, core.TEX_STANDALONE_FORMATS
    announce_preambles, attach_source_after_success = core.announce_preambles, core.attach_source_after_success
    attach_time, auto_disabled, backup_after_success = core.attach_time, core.auto_disabled, core.backup_after_success
    begin_timer, browser_page_css = core.begin_timer, core.browser_page_css
    calibre_page_options, cellalign_args = core.calibre_page_options, core.cellalign_args
    check_asset_budget, check_output_budget = core.check_asset_budget, core.check_output_budget
    chem_filter_args, code_filter_args = core.chem_filter_args, core.code_filter_args
    contains_citations, document_filter_args = core.contains_citations, core.document_filter_args
    cover_header_args = core.cover_header_args
    csl_args, css_additions, css_heading_args = core.csl_args, core.css_additions, core.css_heading_args
    csv_table_filter = core.csv_table_filter
    default_monofont = core.default_monofont
    discovery_disabled, display_path = core.discovery_disabled, core.display_path
    document_font_args, document_font_setting = core.document_font_args, core.document_font_setting
    document_header_file, document_preambles = core.document_header_file, core.document_preambles
    effective_no_auto, engine_label, find_metadata = core.effective_no_auto, core.engine_label, core.find_metadata
    find_preambles, font_args = core.find_preambles, core.font_args
    frontmatter_margin_geometry_options = core.frontmatter_margin_geometry_options
    frontmatter_pdfmd_options, frontmatter_value = core.frontmatter_pdfmd_options, core.frontmatter_value
    gather_stamp_texts, has_chapter_field = core.gather_stamp_texts, core.has_chapter_field
    has_code_spans, has_embedded_preamble = core.has_code_spans, core.has_embedded_preamble
    has_geometry, has_mainfont, has_monofont = core.has_geometry, core.has_mainfont, core.has_monofont
    has_standalone_option, hoist_code_header = core.has_standalone_option, core.hoist_code_header
    html_pandoc_args, image_filter_args = core.html_pandoc_args, core.image_filter_args
    keep_header_includes, kit_no_auto_kinds = core.keep_header_includes, core.kit_no_auto_kinds
    log_cmd, mainfont_choice = core.log_cmd, core.mainfont_choice
    managed_fonts_css = core.managed_fonts_css
    markup_header_args, mathfont_args = core.markup_header_args, core.mathfont_args
    metadata_cwd = core.metadata_cwd
    office_fallback_wanted, office_finish = core.office_fallback_wanted, core.office_finish
    office_reference, open_file, option_names = core.office_reference, core.open_file, core.option_names
    pandoc_metadata_order, pandoc_working_directory = core.pandoc_metadata_order, core.pandoc_working_directory
    paper_kind, paper_variables = core.paper_kind, core.paper_variables
    pdf_metadata_header_file, pdf_metadata_snippet = core.pdf_metadata_header_file, core.pdf_metadata_snippet
    polish_pdf, prepared_latex_inputs = core.polish_pdf, core.prepared_latex_inputs
    record_engine = core.record_engine
    report_common_folder = core.report_common_folder
    report_sources, resolve_attach, resolve_embed = core.report_sources, core.resolve_attach, core.resolve_embed
    resolve_engines, resolve_from_format = core.resolve_engines, core.resolve_from_format
    resolve_stamp_options, resolve_strict = core.resolve_stamp_options, core.resolve_strict
    resolve_strip_comments, resource_path_option = core.resolve_strip_comments, core.resource_path_option
    run_engine_command, run_office_pandoc = core.run_engine_command, core.run_office_pandoc
    script_fallback, stamp_after_success = core.script_fallback, core.stamp_after_success
    stamp_scope_matches, strict_message = core.stamp_scope_matches, core.strict_message
    table_width_filter = core.table_width_filter
    tex_package_args, tex_search_env, time_breakdown = core.tex_package_args, core.tex_search_env, core.time_breakdown
    time_label, typst_filter_args = core.time_label, core.typst_filter_args
    warning_capture, weasyprint_math_args = core.warning_capture, core.weasyprint_math_args
    width_filter_args, write_assembled_markdown = core.width_filter_args, core.write_assembled_markdown

    if args.json:
        for path in paths:
            if not path.exists():
                raise UsageError(f"{path}: no such file or directory")
    from pdfmd_routing import outside

    empty, closed = [], []
    files, excluded = report_sources(paths, args.ignore, args.exclude_unnumbered, args.recursive, args.include_never,
                                     unread, empty, closed)
    if getattr(args, "report_in_order", False):
        ordered = [path.resolve() for path in paths]
        if len(ordered) != len(files) or set(ordered) != set(files):
            raise UsageError("The report needs every selected Markdown chapter. Check for missing, repeated or excluded texts.")
        files = ordered
        if outside.wanted() and len(files) > 1:
            # The outside route reads one checked JSON tree. Never append raw Markdown parts.
            outside.join_checked(files)
            files = files[:1]
    if target_format == ASSEMBLED_FORMAT:
        from pdfmd_assemble.embed import left_assembled

        files = left_assembled(files)
    if not files and missing(unread):
        route.name_missing(core, missing(unread))
        raise SystemExit(1)
    if not files:
        route.name_closed(core, closed)
        raise UsageError("No Markdown files found for the report")
    # Not to be written over. What -i leaves out may be replaced under its own name, unless nobody can read it.
    unread_files = [file for file, error in unread if (error is not None or route.is_chapter_name(file)) and os.path.exists(file)]
    left_out = [*excluded, *(file for file, error in unread if error is None and not route.is_chapter_name(file))]
    records.enter_context(input_scope([*files, *filter(route.is_chapter_name, unread_files)]))
    # --no-auto and its pdfmd-options counterpart are decided from
    # files[0] only, same as the reader/documentclass/pdf-engine
    # front matter below -- a report can't mix per-chapter overrides
    # in one Pandoc invocation.
    report_no_auto = effective_no_auto(files[0], args.no_auto)

    def report_note(kind: str, detail: str) -> None:
        AUTO_LOG.record(kind, detail, args.verbose)

    try:
        document_class = (frontmatter_value(files[0], "documentclass")
                          or frontmatter_value(files[0], "class"))
        metadata_directory = paths[0] if len(paths) == 1 and paths[0].is_dir() else files[0].parent
        # An explicit -y/--metadata-file always wins over --no-auto
        # metadata; only auto-discovery (args.metadata_file is None) is
        # what --no-auto metadata/yaml suppresses.
        metadata_request = ([] if args.metadata_file is None and auto_disabled(report_no_auto, "metadata")
                            else args.metadata_file)
        if metadata_request is None:
            metadata_request = option_names(frontmatter_pdfmd_options(files[0]), "yaml") or None
        metadata = find_metadata(metadata_directory.resolve(), metadata_request, report=True,
                                 document_class=document_class, document_stem=files[0].stem, document=files[0],
                                 discover=not (metadata_request is None and discovery_disabled(report_no_auto, "metadata")),
                                 no_auto=report_no_auto)
    except (FileNotFoundError, ValueError) as error:
        raise UsageError(str(error))
    metadata_files = ([] if metadata is AUTO_METADATA_DISABLED else
                      (metadata if isinstance(metadata, list) else ([metadata] if metadata else [])))
    result_event("source", files[0], metadata_files)
    from pdfmd_config.limits import read_document
    from pdfmd_engines.tools import tool_paths

    records.enter_context(read_document(files[0], metadata_files))
    records.enter_context(tool_paths(files[0], metadata_files))
    args.verbose = select_chatter(files[0], metadata_files)
    summary.select(args.summary, files[0], metadata_files)
    core.deferred("pdfmd_engines.memory", "set_limit")(files[0], metadata_files)
    records.callback(setattr, core, "SOFFICE_TIMEOUT_NOW", core.SOFFICE_TIMEOUT_NOW)
    core.set_soffice_limit(files[0], metadata_files)
    report_kit_kinds = kit_no_auto_kinds(files[0], metadata_files, report_no_auto)
    if report_kit_kinds:
        report_no_auto = effective_no_auto(files[0], args.no_auto, report_kit_kinds)
    from pdfmd_crop import CropError
    from pdfmd_crop.build import CROPPED_OFFICE, build_target, crop_requested, pdf_formats
    from pdfmd_crop.targets import writer_targets
    chosen = default_target(files[0], metadata_files)
    formats = chosen.split(",")
    cropped = bool(set(formats) & set(CROPPED_OFFICE)) and crop_requested(files[0], metadata_files)
    if len(formats) > 1 and any(name not in pdf_formats(cropped) for name in formats):
        from pdfmd_crop.targets import multi_target_command
        raise SystemExit(multi_target_command(args, formats=formats, cropped=cropped))
    target_format, export = build_target(chosen, cropped=cropped)
    if target_format in ("docx", "odt", "pptx"):
        from pdfmd_config.pandoc_defaults import office_defaults_preflights

        records.enter_context(office_defaults_preflights(files[0]))
    place, output = route.output_paths(core, args, target_format, export)
    report_build = "route" if outside.wanted() else route.resolve_build(core, files[0], metadata_files)
    numbered = report_build == "route" and target_format != ASSEMBLED_FORMAT and (export is None or export.keep_pdf)
    planned = route.destinations(core, place, export, target_format, writer_targets())
    own_folders = route.output_folders(planned, args.out, files[0], metadata_files)
    empty = [folder for folder in empty if not any(route.same_place(folder.absolute(), own) for own in own_folders)]
    if args.out is None or place.parent == args.out:                            # pdfmd chose the file name (book.EXT)
        own = [path for _, path in route.with_pages(core, planned, files[0], metadata_files)]
        if numbered:
            own += route.numbered_names(core, planned, [file for file, _ in unread], files[0], metadata_files)
    else:
        own = []
    log = transcript.destination(args.log, files[0], metadata_files)
    if log is not None and transcript.is_log(log):
        own.append(log)
    listed = [file for file, _ in unread if not route.is_chapter_name(file) and any(route.same_place(file, path) for path in own)]
    unread[:] = [(file, error) for file, error in unread if file not in listed]
    unread_files = [file for file in unread_files if file not in listed]
    records.enter_context(input_scope(unread_files))
    route.name_missing(core, missing(unread))
    lacking = [*(file for file, _ in missing(unread)), *route.name_empty(core, empty), *route.name_closed(core, closed)]
    result_event("route", f"report-{report_build}")
    if report_build == "patch" and target_format != "pdf":
        converters = core.load_package("pdfmd_bridge.converters")
        if converters.configured(files[0], metadata_files, converters.output_name(target_format)):
            raise UsageError("Converter lists use report-build: route. Select it to use the named converter.")
    if numbered:                                           # `rewrite: false`: the next free name
        output = core.load_package("pdfmd_routing.output").protected(
            files[0], output, target_format, metadata_files, export=export)
    from pdfmd_output import stale

    preview = args.json and args.dry_run
    if not preview:
        stale.remember_build(output, export, sources=[*files, *unread_files])
        if (export is None or export.keep_pdf) and (problem := locked_output(output, [*files, *unread_files, *left_out])):
            emit("error", "output-locked", f"ERROR  {problem}", file=sys.stderr)
            raise SystemExit(1)
        if unread_files or left_out:
            writes = route.with_pages(core, route.destinations(core, output, export, target_format), files[0], metadata_files)
            names = [path for _, path in route.destinations(core, place, export, target_format)]
            left_out = [file for file in left_out if not any(route.same_place(file, name) for name in names)]
            route.keep_unread(core, [*unread_files, *left_out], writes)
    if lacking and resolve_strict(files[0], metadata_files):
        emit("error", "report-strict-unread", f"FAIL  REPORT  {display_path(output)}: --strict stopped it, because it would lack "
             f"{', '.join(map(display_path, lacking))}; nothing was written", file=sys.stderr)
        raise SystemExit(1)
    if not core.which("pandoc"):
        raise SystemExit(core.PANDOC_MISSING)
    log_path = None if preview else log
    if target_format == "pdf":
        engines = core.select_engines(args.engine, args.presentation)
    engines = resolve_engines(files[0], args.engine, engines, args.presentation, target_format, metadata_files, args.verbose)
    if preview:
        if args.metadata_file is None:
            for path in metadata_files:
                AUTO_LOG.record_file("YAML", path, args.verbose)
        preambles = []
        if target_format in {"pdf", *TEX_STANDALONE_FORMATS}:
            preambles = document_preambles(files[0], pandoc_options, report_no_auto, metadata_files)
            announce_preambles(preambles)
        return core.load_package("pdfmd_result.plan").preview(
            files, output, target_format, export, engines,
            options=(metadata_files, preambles, variables, report_no_auto))
    report_chapters, title_notes = titles.plan(core, files, metadata_files, titles.resolve_policy(core, files[0], metadata_files))
    if target_format in {"pdf", *TEX_STANDALONE_FORMATS}:
        class_variables, class_options, class_note = titles.chapter_arguments(core, files, metadata_files, list(variables))
        variables = [*variables, *class_variables]
        pandoc_options = [*pandoc_options, *class_options]
        title_notes = [*title_notes, *([class_note] if class_note else [])]
    for note in (title_notes if report_build == "patch" else []):
        emit("note", "report-note", f"NOTE  {note}")
    companions = export.destinations(output).values() if export else ()
    transcript.CURRENT.get().start(log_path, files[0], output, metadata_files, companions=companions)
    if report_build == "route" and target_format != ASSEMBLED_FORMAT:
        route.build(core, args=args, files=files, excluded=excluded, metadata=metadata, metadata_files=metadata_files,
                    target_format=target_format, engines=engines, variables=variables, pandoc_options=pandoc_options,
                    stamp_overrides=stamp_overrides, embed_request=embed_request, no_auto=report_no_auto,
                    chapters=report_chapters, notes=title_notes, output=output, export=export)
        return
    from pdfmd_config.project_styles import bundled_template_options, pdf_writer, template_args

    engines, pandoc_options = bundled_template_options(files[0], metadata_files, target_format, engines,
                                                       False, pandoc_options)

    degraded_module = core.load_package("pdfmd_profile.degraded")
    degraded = records.enter_context(degraded_module.observe(files[0], metadata_files))
    if target_format == "pdf":
        result_event("candidates", engines)
    requested_engines = engines
    BUILD.update(engine=None, failed=[], tried=[], chain=None, repaired=[], output=None)
    core.load_package("pdfmd_attach.opened").begin(target_format == "pdf" and resolve_attach(files[0], metadata_files))
    BUILD.pop("project-template", None)
    history_record = core.load_package("pdfmd_history.record")
    history_record.begin_history()
    begin_timer()
    from pdfmd_buildinfo.build import build_record
    recorder = records.enter_context(build_record(files[0], metadata_files))
    core.load_package("pdfmd_output.keep").guard(
        [*([output] if export is None or export.keep_pdf else []), *(export.destinations(output).values() if export else ())],
        files[0], target_format, metadata_files=metadata_files, sources=files[1:], pandoc_options=pandoc_options, variables=variables)
    report_capture = warning_capture()
    report_seen = report_capture.__enter__()       # --strict: the warnings of this build (closed before the OK lines)
    rst_parts = [file for file in files[1:] if core.rst_enabled(file, metadata_files, args.from_format)]
    report_from, report_reader_reason = (
        (args.from_format, None) if auto_disabled(report_no_auto, "reader")
        else resolve_from_format(files[0], args.from_format, metadata_files, parts=rst_parts)
    )
    if report_reader_reason:
        report_note("READER", report_reader_reason)
    destination = output
    output = export.output(records, destination) if export else destination
    if export and not export.keep_pdf:
        stamp_overrides = {**stamp_overrides, "enabled": False}
    if target_format == ASSEMBLED_FORMAT:
        # --stop-at markdown: the chapters, as one Markdown text, in the
        # order Pandoc would read them. Nothing else of the build runs.
        report_plan = None
        report_embed = resolve_embed(files[0], metadata_files, embed_request)
        if report_embed is not None:
            kinds, lua_mode = report_embed
            report_plan = EmbedPlan(
                kinds, lua_mode, list(metadata_files),
                ([] if "preamble" not in kinds else document_preambles(files[0], pandoc_options, report_no_auto, metadata_files)),
                [], no_auto=report_no_auto)  # a report build applies no discovered Lua filter
            if "lua" in kinds:
                emit("note", "report-filter", "NOTE  a report/book build applies no discovered Lua filter, so none is embedded")
        ok, reason = write_assembled_markdown(files, output, False, report_plan,
                                              strip_comments=resolve_strip_comments(files[0], metadata_files),
                                              metadata_files=metadata_files, no_auto=report_no_auto,
                                              named_reader=args.from_format)
        if not ok:
            raise UsageError(reason)
        if recorder:
            recorder.finish(attach_time(Built((files[0], True, ""), output=output), files[0], metadata_files))
        result_event("written", output, target_format)
        for file in files:
            if not has_chapter_field(file):
                emit("warning", "report-unnumbered", f"[WARNING] unnumbered Markdown included: {display_path(file)}")
            emit("normal", None, f"OK    {display_path(file)}")
        for file in excluded:
            emit("normal", None, f"SKIP  {display_path(file)}")
        emit("result", None, f"OK    REPORT  {display_path(output)}")
        if args.open:
            open_file(output)
        return
    core.deferred("pdfmd_kitset", "note_resource_shadows")(files[0], metadata_files, report_no_auto, args.verbose)
    pandoc_cwd = pandoc_working_directory(metadata_cwd(metadata_files, files[0].parent))
    report_resource_path = resource_path_option(files[0].parent, pandoc_cwd, metadata_files, document=files[0],
                                                no_auto=report_no_auto)

    measurement_state = {}
    from pdfmd_cite import numbered
    from pdfmd_filters import document_filter_scope
    from pdfmd_filters.properties import arguments as properties_arguments
    from pdfmd_filters.properties import prepare_headers as properties_headers
    from pdfmd_obsidian.links import linked_inputs
    from pdfmd_rst import image_resources

    records.enter_context(image_resources(files[0], metadata_files, pandoc_options, report_no_auto))
    any_citations = core.deferred("pdfmd_excerpts.resolution", "citation_use")(
        files, metadata_files, pandoc_options, report_no_auto, args.from_format)
    if any_citations is None:
        any_citations = any(contains_citations(file, metadata_files, files[0]) for file in files)
    from pdfmd_filters.lua import pre_citeproc_args
    before_citeproc = pre_citeproc_args(files[0], metadata_files, report_no_auto)
    references = numbered.prepare(files, metadata_files, pandoc_options, args.from_format, no_auto=report_no_auto)
    numbered_citations = references is not None and not references.separate
    numbered_source = numbered_citations and target_format == "markdown"
    transform = references.rewrite if references else None
    if numbered_citations:
        numbered_reader = numbered.reader_for(report_from)
        if numbered_reader != report_from:
            report_from = numbered_reader
            report_reader_reason = "numbered references select Pandoc's Markdown"
    any_citations = any_citations or bool(before_citeproc) or numbered_citations
    html_family = (target_format in HTML_TARGETS or target_format.startswith("epub")
                   or (target_format == "pdf" and any(item in ENGINE_GROUPS["html"] or item == "calibre"
                                                      or item in BROWSER_ENGINES for item in engines)))
    css_options, css_variables = css_additions(files[0], metadata_files, variables, report_no_auto,
                                                html_family, report_note, pandoc_options)
    if css_options or css_variables:
        pandoc_options = [*pandoc_options, *css_options]
        variables = [*variables, *css_variables]
    from pdfmd_crop.build import prepare as prepare_crop
    with (document_filter_scope(), table_width_filter() as width_filter, csv_table_filter() as csv_filter,
          titles.Hidden() as hidden,
          prepare_crop(files[0], output, metadata_files, target_format, args.verbose, variables=variables, report=True) as crop,
          contextlib.ExitStack() as link_scope):
        properties_args = properties_arguments(files[0], metadata_files, report_no_auto)
        reference_args = references.metadata_args(link_scope) if references else []
        if target_format != "pdf":
            # See convert_one's matching comment: a TEX_STANDALONE_FORMATS
            # writer here still gets --standalone plus the same
            # preamble/font/margin/header-includes treatment as the PDF
            # report path below (all decided from files[0] only, same as
            # report_no_auto/report_from/documentclass above), just
            # without an engine ever actually running.
            is_tex_target = target_format in TEX_STANDALONE_FORMATS
            report_preambles = ([] if not is_tex_target else document_preambles(files[0], pandoc_options, report_no_auto, metadata_files))
            if report_preambles:
                announce_preambles(report_preambles)
            stamp_preambles = report_preambles
            report_pdf_meta_options = resolve_stamp_options(files[0], metadata_files, stamp_overrides)
            report_pdf_meta_snippet_text = (
                pdf_metadata_snippet(report_pdf_meta_options,
                                     gather_stamp_texts(files[0], stamp_preambles), args.verbose)
                if (report_pdf_meta_options["pdf_metadata"] and is_tex_target
                    and stamp_scope_matches(report_pdf_meta_options, output)) else None
            )
            report_document_font = is_tex_target and has_mainfont(files[0], variables, metadata_files)
            report_mainfont_auto = is_tex_target and not auto_disabled(report_no_auto, "mainfont")
            report_standalone_auto = (is_tex_target and not auto_disabled(report_no_auto, "standalone")
                                      and not has_standalone_option(pandoc_options))
            report_geometry_needed = (is_tex_target and target_format != "beamer"
                                      and not auto_disabled(report_no_auto, "margin")
                                      and not has_geometry(files[0], variables, metadata_files, report_preambles))
            if report_geometry_needed:
                report_note("MARGIN", "REPORT: no geometry/margin set; "
                                     f"using geometry:margin={DEFAULT_MARGIN} on LaTeX-family targets")
            report_margin_options = (None if auto_disabled(report_no_auto, "margin")
                                     else frontmatter_margin_geometry_options(files[0], variables,
                                                                              metadata_files))
            if is_tex_target and report_margin_options:
                report_note("MARGIN", "REPORT: margin: isn't a Pandoc variable LaTeX-family "
                                     "targets read (geometry: is) -- using "
                                     f"geometry:{','.join(report_margin_options)}")
            report_has_code = any(has_code_spans(file.read_text(encoding="utf-8-sig")) for file in files)
            report_monofont_needed = (is_tex_target and not auto_disabled(report_no_auto, "monofont")
                                      and report_has_code
                                      and not has_monofont(files[0], variables, metadata_files))
            if report_monofont_needed:
                report_note("MONOFONT", "REPORT: has code but no monofont set; "
                                       f"using {default_monofont()} on LaTeX-family targets")
            report_tex_font = (None if not is_tex_target else
                               mainfont_choice(list(files), metadata_files, variables, args.font,
                                               report_document_font, report_mainfont_auto, report_no_auto,
                                               report_note))
            with typst_project(target_format, files[0], metadata_files, output) as project, \
                    prepared_latex_inputs([*files, *pandoc_metadata_order(metadata_files)], is_tex_target,
                                       typst_engine=(target_format == "typst"),
                                       doc_count=len(files), named_reader=args.from_format, effective_reader=report_from,
                                       drop_embedded_preamble=not is_tex_target) as prepared, \
                    document_header_file(files[0], (bool(report_preambles) or has_embedded_preamble(files[0]) or bool(report_pdf_meta_snippet_text)),
                                         metadata_files, report_no_auto,
                                         pandoc_options=pandoc_options, latex_target=is_tex_target) as report_header_file, \
                    pdf_metadata_header_file(report_pdf_meta_snippet_text) as report_pdf_meta_file, \
                    (script_fallback(list(files), metadata_files, variables, report_preambles,
                                     report_tex_font, None, report_no_auto, report_note)
                     if target_format in ("latex", "beamer") else contextlib.nullcontext((None, None))) \
                    as (report_fonts_header, report_fonts_filter), \
                    office_reference(files[0], metadata_files, variables, target_format, output,
                                     pandoc_options, report_no_auto, report_note) as report_office_arguments:
                prepared_files = hidden.copies(core, prepared[:len(files)], files, report_chapters, metadata_files, report_from, transform)
                prepared_files, linked_reader = link_scope.enter_context(
                    linked_inputs(prepared_files, files, report_from, metadata_files, target_format, output))
                prepared_metadata = prepared[len(files):]
                writer = numbered.writer_for(target_format) if numbered_citations else target_format
                cmd = ["pandoc", *map(str, prepared_files), "-o", str(output), "-t", writer]
                if numbered_source and not core.has_standalone_option(pandoc_options):
                    cmd.append("--standalone")
                if is_tex_target and report_standalone_auto:
                    report_note("STANDALONE", f"REPORT: --to {target_format} needs a complete, "
                                              "independently compilable document; adding --standalone")
                    cmd.append("--standalone")
                if linked_reader:
                    cmd += ["-f", linked_reader]
                history_record.set_reader(files[0], linked_reader, args.from_format, metadata_files,
                                          report_no_auto, report_reader_reason)
                if metadata is not AUTO_METADATA_DISABLED:
                    for metadata_file in prepared_metadata:
                        cmd += ["--metadata-file", str(metadata_file)]
                cmd += [*reference_args, *report_resource_path]
                from pdfmd_office.route import pinned_reference_options

                pandoc_options = pinned_reference_options(target_format, pandoc_options, pandoc_cwd)
                template = template_args(files[0], metadata_files, writer, output, pandoc_options,
                                         pandoc_cwd, report_no_auto, args.verbose)
                if is_tex_target:
                    # See convert_one's matching comment: no
                    # mainfontfallback here -- it's the Pandoc mechanism
                    # PREFERRED_FONT's own comment already documents as
                    # crashing lualatex outright in this environment.
                    report_first_font = report_tex_font
                    if report_first_font:
                        cmd += font_args("mainfont", report_first_font)
                        cmd += mathfont_args(report_first_font, files[0], metadata_files, variables, args.font or None,
                                             report_no_auto, None, report_note)
                    else:
                        cmd += document_font_args(list(files), metadata_files, variables, kinds=("mainfont", "sansfont"))
                    cmd += core.shaping_args(list(files), metadata_files, variables, report_first_font, None)
                    if report_geometry_needed:
                        cmd += ["-V", f"geometry:margin={DEFAULT_MARGIN}"]
                    elif report_margin_options:
                        for margin_option in report_margin_options:
                            cmd += ["-V", f"geometry:{margin_option}"]
                for variable in paper_variables(files[0], metadata_files, variables, None,
                                                paper_kind("tex" if target_format in ("latex", "beamer") else target_format,
                                                           report_no_auto))[0]:
                    cmd += ["-V", variable]
                if is_tex_target:
                    cmd += core.monofont_args(list(files), metadata_files, variables, report_no_auto, report_monofont_needed)
                if target_format == "typst":
                    cmd += core.typst_codefont_args(list(files), metadata_files, variables, report_no_auto, report_has_code)
                if report_preambles and is_tex_target:
                    for preamble in report_preambles:
                        cmd += ["--include-in-header", str(preamble)]
                if report_pdf_meta_file is not None:
                    cmd += ["--include-in-header", str(report_pdf_meta_file)]
                if report_fonts_header is not None:
                    cmd += ["--include-in-header", str(report_fonts_header)]
                # Last -- see convert_one's matching comment; report_header_file
                # is added whenever it exists, not only when report_preambles
                # is non-empty (report_pdf_meta_file alone can trigger the drop
                # this guards against).
                if report_header_file is not None:
                    cmd += ["--include-in-header", str(report_header_file)]
                if target_format in HTML_TARGETS:
                    cmd += html_pandoc_args(files[0], metadata_files, pandoc_options,
                                            args.self_contained, report_note)
                cmd += document_filter_args(files, files, metadata_files, report_no_auto, csv_filter, pandoc_options,
                                            label="REPORT", named_reader=args.from_format)
                cmd += before_citeproc
                if (any_citations and not numbered_source
                        and "--citeproc" not in pandoc_options
                        and not core.CITEPROC_DISABLED):
                    cmd.append("--citeproc")
                cmd += core.fullcite_post_args(list(files), metadata_files, cmd, pandoc_options)      # after citeproc
                cmd += core.bibliography_indent_args(list(files), metadata_files, cmd, pandoc_options, target_format)
                # pandoc_options after --citeproc: see convert_one's
                # matching comment.
                cmd += report_office_arguments
                cmd += csl_args(
                    list(files), metadata_files, pandoc_options, report_no_auto, command=cmd,
                    citeproc="--citeproc" in cmd or "--citeproc" in pandoc_options)
                cmd += template
                apply_citation_aliases(cmd, files[0], metadata_files)
                cmd += core.bibliography_spacing_args(files[0], metadata_files, cmd)
                if report_fonts_filter is not None:
                    cmd += ["--lua-filter", str(report_fonts_filter)]
                if not auto_disabled(report_no_auto, "tablewidth"):
                    if is_tex_target:
                        cmd += width_filter_args(width_filter, command=cmd, cwd=pandoc_cwd,
                                                 latex_sources=tuple(prepared_files), document=files[0],
                                                 metadata_files=metadata_files)
                    else:
                        cmd += writer_width_filter_args(width_filter, target_format, files[0], linked_reader,
                                                        metadata_files=metadata_files)
                cmd += cellalign_args(files, metadata_files, reader=linked_reader)
                if target_format in core.OFFICE_REFERENCE_EXTENSIONS:
                    cmd += image_filter_args(report_no_auto, list(files), metadata_files, format="png")
                if is_tex_target:
                    cmd += code_filter_args(report_no_auto, list(files), metadata_files) + image_filter_args(report_no_auto, list(files), metadata_files)
                    cmd += core.paragraph_spacing_latex_args(list(files), metadata_files)
                    cmd += markup_header_args(list(files), metadata_files, cmd)
                    cmd += page_numbers.arguments(target_format, files[0], metadata_files)
                    hoist_code_header(cmd)
                    keep_header_includes(cmd, list(files), metadata_files, pandoc_options, report_header_file, no_auto=report_no_auto)
                cmd += core.paragraph_spacing_typst_args(files[0], metadata_files, target_format)
                cmd += report_office_arguments.filter_arguments
                cmd += chem_filter_args(list(files), metadata_files,
                                        list(report_preambles or ([] if discovery_disabled(report_no_auto, "preamble")
                                                                  else find_preambles(files[0].parent, files[0].stem, []))),
                                        target_format, bool(report_office_arguments.filter_arguments),
                                        report_no_auto)
                cmd += core.deferred("pdfmd_filters.hidden", "finish_args")()
                if target_format == "typst":
                    cmd += page_numbers.arguments(target_format, files[0], metadata_files)
                cmd += typst_filter_args(target_format, cmd, pandoc_cwd, document=files[0],
                                         metadata_files=metadata_files, no_auto=report_no_auto)
                from pdfmd_filters.lua import figure_fit_module
                figure_fit = figure_fit_module()
                cmd += figure_fit.arguments(target_format, files[0], metadata_files)
                cmd += properties_args
                if not report_office_arguments.filter_arguments:      # that route names what it could not carry
                    cmd += core.deferred("pdfmd_filters.raw_left", "arguments")(list(files), target_format)
                cmd = properties_headers(cmd, target_format, pandoc_cwd, properties_args)
                from pdfmd_tables.measure import prepare
                cmd = prepare(cmd, target_format, list(files), metadata_files, pandoc_cwd, args.verbose,
                              enabled=not auto_disabled(report_no_auto, "tablewidth"), export=True, state=measurement_state)
                cmd = core.headers_as_metadata(cmd, extras_only=True)
                if report_office_arguments.filter_arguments or target_format in ("docx", "odt"):
                    result = run_office_pandoc(cmd, output, report_office_arguments, pandoc_cwd,
                                               args.verbose, args.debug)
                else:
                    log_cmd(cmd, pandoc_cwd, args.verbose)
                    from pdfmd_build.typst import environment
                    result = pandoc_run(cmd, capture_output=True, encoding="utf-8", errors="replace", cwd=pandoc_cwd,
                                        env=environment(export=output) if target_format == "typst" else None)
                office_finish(report_office_arguments, files[0], args.verbose, written=result.returncode == 0)
                if project and result.returncode == 0:
                    project.publish_export()
        else:
            preambles = document_preambles(files[0], pandoc_options, report_no_auto, metadata_files)
            announce_preambles(preambles)
            stamp_preambles = preambles
            report_pdf_meta_options = resolve_stamp_options(files[0], metadata_files, stamp_overrides)
            report_pdf_meta_snippet_text = (
                pdf_metadata_snippet(report_pdf_meta_options,
                                     gather_stamp_texts(files[0], stamp_preambles), args.verbose)
                if (report_pdf_meta_options["pdf_metadata"]
                    and stamp_scope_matches(report_pdf_meta_options, output)) else None
            )
            report_tablewidth_auto = not auto_disabled(report_no_auto, "tablewidth")
            geometry_needed = (not auto_disabled(report_no_auto, "margin")
                              and not has_geometry(files[0], variables, metadata_files, preambles))
            if geometry_needed:
                report_note("MARGIN", "REPORT: no geometry/margin set; "
                                     f"using geometry:margin={DEFAULT_MARGIN} on LaTeX-family engines")
            margin_options = (None if auto_disabled(report_no_auto, "margin")
                             else frontmatter_margin_geometry_options(files[0], variables, metadata_files))
            if margin_options:
                report_note("MARGIN", "REPORT: margin: isn't a Pandoc variable LaTeX-family "
                                     "engines read (geometry: is) -- using "
                                     f"geometry:{','.join(margin_options)}")
            report_pdf_has_code = any(has_code_spans(file.read_text(encoding="utf-8-sig")) for file in files)
            monofont_needed = (not auto_disabled(report_no_auto, "monofont")
                              and report_pdf_has_code
                              and not has_monofont(files[0], variables, metadata_files))
            if monofont_needed:
                report_note("MONOFONT", "REPORT: has code but no monofont set; "
                                       f"using {default_monofont()} on LaTeX-family engines")
            # the document font and the math font, chosen as for one document (v3.32.14; `report-build: route` gets the rest)
            pdf_font = mainfont_choice(list(files), metadata_files, variables, args.font,
                                       has_mainfont(files[0], variables, metadata_files),
                                       not auto_disabled(report_no_auto, "mainfont"), report_no_auto, report_note)
            # Reports need one Pandoc invocation, so retry each usable engine here.
            #
            # Like its is_tex_target sibling above, it adds document_header_file()
            # (v3.27.26): the first chapter's front-matter macro definitions
            # (document_latex_definitions: experiment: -> \LabExperiment) were
            # never made here, so a -r PDF printed N/A for them. The chapters'
            # own header-includes are kept since v3.27.18 (keep_header_includes).
            result = None
            failed_families: set[str] = set()
            failed_engines: list[str] = []
            last_failed_engine: str | None = None
            last_failure_sources: list[Path] = []
            engines = core.chain_plan_build(files[0], metadata_files, engines, output, args.verbose)   # engine-fallback
            for engine_index, engine in enumerate(engines):
                family = ENGINE_FAMILY.get(engine, engine)
                if family in failed_families:
                    emit("normal", None, f"SKIP  REPORT: {engine} shares the {family} engine with an earlier "
                          f"failure; skipping", file=sys.stderr)
                    continue
                with typst_project(engine, files[0], metadata_files) as project, \
                        prepared_latex_inputs([*files, *pandoc_metadata_order(metadata_files)], engine in LATEX_ENGINES,
                                           typst_engine=(engine == "typst"),
                                           doc_count=len(files), named_reader=args.from_format,
                                           effective_reader=report_from) as prepared, \
                        pdf_metadata_header_file(
                            report_pdf_meta_snippet_text if engine in LATEX_ENGINES else None
                        ) as report_pdf_meta_file, \
                        script_fallback(list(files), metadata_files, variables, preambles, pdf_font, engine,
                                        report_no_auto, report_note) as (report_fonts_header,
                                                                         report_fonts_filter), \
                        managed_fonts_css(engine) as report_fonts_css, \
                        document_header_file(files[0], (bool(preambles) or has_embedded_preamble(files[0])
                                                        or bool(report_pdf_meta_snippet_text)),
                                             metadata_files, report_no_auto, pandoc_options=pandoc_options,
                                             latex_target=engine in LATEX_ENGINES) as report_header_file:
                    prepared_files = hidden.copies(core, prepared[:len(files)], files, report_chapters, metadata_files, report_from, transform)
                    prepared_files, linked_reader = link_scope.enter_context(
                        linked_inputs(prepared_files, files, report_from, metadata_files, "pdf", output))
                    prepared_metadata = prepared[len(files):]
                    cmd = ["pandoc", *map(str, prepared_files), "-o", str(output), "--pdf-engine=" + engine]
                    if output.suffix.lower() != ".pdf":
                        cmd += ["-t", "pdf"]
                    managed = managed_typst_fonts(engine)
                    if managed:
                        cmd += managed
                        emit("warning", "typst-report-fonts",
                             "WARN  report-build: patch now searches pdfmd's managed Typst fonts. "
                             "Check the selected families if the layout changes.", file=sys.stderr)
                    if engine == "prince":                # it names only the page's first author (v3.33.66)
                        cmd += core.prince_author_options(files[0], metadata_files, variables)
                    if linked_reader:
                        cmd += ["-f", linked_reader]
                    history_record.set_reader(files[0], linked_reader, args.from_format, metadata_files,
                                              report_no_auto, report_reader_reason)
                    if metadata is not AUTO_METADATA_DISABLED:
                        for metadata_file in prepared_metadata:
                            cmd += ["--metadata-file", str(metadata_file)]
                    cmd += [*reference_args, *core.load_package("pdfmd_tex.inputs").with_graphics_path(
                        report_resource_path, engine, preambles, pandoc_cwd, files[0].parent)]
                    template = template_args(files[0], metadata_files, pdf_writer(engine, False), output,
                                             pandoc_options, pandoc_cwd, report_no_auto, args.verbose, engine=engine)
                    if geometry_needed and engine in LATEX_ENGINES:
                        cmd += ["-V", f"geometry:margin={DEFAULT_MARGIN}"]
                    elif margin_options and engine in LATEX_ENGINES:
                        for margin_option in margin_options:
                            cmd += ["-V", f"geometry:{margin_option}"]
                    if engine in LATEX_ENGINES:
                        if pdf_font:
                            cmd += font_args("mainfont", pdf_font)
                            cmd += mathfont_args(pdf_font, files[0], metadata_files, variables, args.font or None,
                                                 report_no_auto, None, report_note)
                        else:
                            cmd += document_font_args(list(files), metadata_files, variables, kinds=("mainfont", "sansfont"))
                    if engine == "lualatex":
                        cmd += core.shaping_args(list(files), metadata_files, variables, pdf_font, engine)
                    for variable in paper_variables(files[0], metadata_files, variables, None,
                                                    paper_kind(engine, report_no_auto))[0]:
                        cmd += ["-V", variable]
                    if engine in LATEX_ENGINES:
                        cmd += core.monofont_args(list(files), metadata_files, variables, report_no_auto, monofont_needed)
                    elif engine == "typst":
                        from pdfmd_unicode.fonts_choice import typst_families
                        report_typst_fonts = (typst_families(pandoc_options, pandoc_cwd)
                                              if not auto_disabled(report_no_auto, "monofont") and report_pdf_has_code else None)
                        cmd += core.typst_codefont_args(list(files), metadata_files, variables, report_no_auto,
                                                        report_pdf_has_code, typst_fonts=report_typst_fonts)
                    if preambles and engine in LATEX_ENGINES:
                        for preamble in preambles:
                            cmd += ["--include-in-header", str(preamble)]
                    if report_pdf_meta_file is not None:
                        cmd += ["--include-in-header", str(report_pdf_meta_file)]
                    if report_fonts_header or report_fonts_css:
                        cmd += ["--include-in-header", str(report_fonts_header or report_fonts_css)]
                    if report_header_file is not None:          # last, as in the branch above
                        cmd += ["--include-in-header", str(report_header_file)]
                    cmd += document_filter_args(files, files, metadata_files, report_no_auto, csv_filter, pandoc_options,
                                                label="REPORT", named_reader=args.from_format)
                    cmd += before_citeproc
                    if (any_citations
                            and "--citeproc" not in pandoc_options
                            and not core.CITEPROC_DISABLED):
                        cmd.append("--citeproc")
                    cmd += core.fullcite_post_args(list(files), metadata_files, cmd, pandoc_options)      # after citeproc
                    cmd += core.bibliography_indent_args(list(files), metadata_files, cmd, pandoc_options, engine)
                    # pandoc_options after --citeproc: see convert_one's
                    # matching comment.
                    cmd += csl_args(
                        list(files), metadata_files, pandoc_options, report_no_auto, command=cmd,
                        citeproc="--citeproc" in cmd or "--citeproc" in pandoc_options)
                    cmd += template
                    apply_citation_aliases(cmd, files[0], metadata_files)
                    cmd += core.bibliography_spacing_args(files[0], metadata_files, cmd)
                    if engine in LATEX_ENGINES:
                        cmd += tex_package_args(files, report_no_auto, report_note)
                        cmd += core.paragraph_spacing_latex_args(list(files), metadata_files)
                        cmd += css_heading_args(list(files), metadata_files, variables, report_no_auto, report_note, pandoc_options)
                        cmd += cover_header_args(list(files), metadata_files)
                        cmd += markup_header_args(list(files), metadata_files, cmd)
                    if report_fonts_filter is not None:
                        cmd += ["--lua-filter", str(report_fonts_filter)]
                    if report_tablewidth_auto:
                        if engine in LATEX_ENGINES:
                            cmd += width_filter_args(width_filter, command=cmd, cwd=pandoc_cwd,
                                                     latex_sources=tuple(prepared_files), document=files[0],
                                                     metadata_files=metadata_files)
                        else:
                            from pdfmd_tables.measure import requested

                            measure = engine == "typst" and requested(list(files), metadata_files)
                            cmd += writer_width_filter_args(width_filter, engine, files[0], linked_reader, measure=measure,
                                                            metadata_files=metadata_files)
                    cmd += cellalign_args(files, metadata_files, reader=linked_reader)
                    if engine in LATEX_ENGINES:
                        cmd += code_filter_args(report_no_auto, list(files), metadata_files) + image_filter_args(report_no_auto, list(files), metadata_files)
                        cmd += page_numbers.arguments(engine, files[0], metadata_files)
                        hoist_code_header(cmd)
                        keep_header_includes(cmd, list(files), metadata_files, pandoc_options, report_header_file, no_auto=report_no_auto)
                    # as for one document (v3.28.2): last, after the LaTeX filter (v3.28.11)
                    cmd += core.paragraph_spacing_typst_args(files[0], metadata_files, engine)
                    report_last = core.deferred("pdfmd_filters.hidden", "finish_args")()
                    if engine == "typst":
                        cmd += page_numbers.arguments(engine, files[0], metadata_files)
                    report_last += typst_filter_args(engine, cmd, pandoc_cwd, document=files[0],
                                                     metadata_files=metadata_files, no_auto=report_no_auto) + weasyprint_math_args(
                        engine, pandoc_options,
                        args.font or document_font_setting("mainfont", list(files), metadata_files, variables),
                        report_no_auto)
                    from pdfmd_filters.lua import figure_fit_module
                    figure_fit = figure_fit_module()
                    report_last += figure_fit.arguments(engine, files[0], metadata_files)
                    report_last += properties_args
                    cmd = properties_headers(cmd, engine, pandoc_cwd, properties_args)
                    if project:
                        project.command(cmd)

                    def measure_command(command):
                        from pdfmd_tables.measure import prepare
                        return prepare(command, engine, list(files), metadata_files, pandoc_cwd,
                                       args.verbose, enabled=report_tablewidth_auto, state=measurement_state)

                    tex_path_warnings: set = set()

                    def run_report_pandoc(command: list[str], target: Path):
                        from pdfmd_tex.references import pandoc_sources

                        sources = (pandoc_sources(command, files[0].parent, pandoc_cwd, tex_path_warnings,
                                                  kit_document=files[0], metadata=metadata_files, no_auto=report_no_auto)
                                   if engine in LATEX_ENGINES else contextlib.nullcontext(command))
                        with sources as prepared_command:
                            prepared_command = core.headers_as_metadata(prepared_command, extras_only=True)
                            log_cmd(prepared_command, pandoc_cwd, args.verbose)
                            env = tex_search_env(files[0].parent, pandoc_cwd, files[0])
                            return pandoc_run(prepared_command, capture_output=True, encoding="utf-8", errors="replace",
                                              cwd=pandoc_cwd, env=project.environment(env) if project else env)
                    report_page = lambda: (browser_page_css(files[0], metadata_files, variables) if engine in BROWSER_ENGINES
                                         else calibre_page_options(files[0], metadata_files, variables))
                    if engine == "calibre" or engine in BROWSER_ENGINES or (engine in ("typst", "weasyprint") and office_fallback_wanted(
                            files[0], metadata_files, failed_families, "typst" if engine == "typst" else "html",
                            list(files))):
                        # as for one document (LaTeX made native or drawn), without LaTeX's label numbers:
                        # those would be the first chapter's alone
                        with office_reference(files[0], metadata_files, variables,
                                              "typst" if engine == "typst" else "html", output, pandoc_options,
                                              report_no_auto, report_note, labels="off",
                                              force_filter=True) as office_arguments:
                            cmd += office_arguments.filter_arguments + report_last
                            if not office_arguments.filter_arguments:
                                cmd += core.deferred("pdfmd_filters.raw_left", "arguments")(list(files), engine)
                            runner = ((lambda command, target: run_office_pandoc(
                                          command, target, office_arguments, pandoc_cwd, args.verbose, prepare_command=measure_command))
                                      if office_arguments.filter_arguments else run_report_pandoc)
                            result = run_engine_command(cmd, engine, output, runner, report_page, args.verbose,
                                                        numbered=page_numbers.enabled(files[0], metadata_files),
                                                        prepare_command=None if office_arguments.filter_arguments else measure_command)
                            office_finish(office_arguments, files[0], args.verbose, written=result.returncode == 0)
                    else:
                        cmd += report_last + core.deferred("pdfmd_filters.raw_left", "arguments")(list(files), engine)
                        result = run_engine_command(cmd, engine, output, run_report_pandoc, report_page,
                                                    args.verbose, numbered=page_numbers.enabled(files[0], metadata_files),
                                                    prepare_command=measure_command)
                if result.returncode == 0:
                    figure_fit.diagnostics(result.stdout + "\n" + result.stderr, files[0])
                    result.stderr = figure_fit.without_diagnostics(result.stderr)
                    record_engine(engine, failed_engines)
                    break
                failed_families.add(family)
                failed_engines.append(engine)
                remaining = [e for e in engines[engine_index + 1:] if ENGINE_FAMILY.get(e, e) not in failed_families]
                last_failed_engine = engine
                if engine == "typst":
                    from pdfmd_tex.failure import typst_error_sources

                    failure_sources = typst_error_sources(list(files), metadata_files, pandoc_options, cwd=pandoc_cwd)
                else:
                    failure_sources = files
                last_failure_sources = failure_sources
                if core.chain_engine_failed("REPORT", engine, result, remaining, args.debug,
                                            sources=failure_sources, metadata=metadata_files):
                    break
        if result is not None and result.returncode == 0 and crop is not None:
            polish_pdf(output, list(files), args.verbose)
            if problem := crop():
                result.returncode = 1
                result.stderr += "\n" + problem
    assert result is not None
    if result.returncode == 0:
        check_asset_budget(list(files), files[0], metadata_files)
        check_output_budget(output, list(files), files[0], metadata_files)
    report_capture.__exit__(None, None, None)
    report_problems = [*report_seen, *repair_warnings()]
    for line in report_seen:
        result_event("writer", line)
    if result.returncode == 0 and result.stderr:
        result_event("writer", result.stderr)
        result.stderr = core.load_package("pdfmd_log.relayed").without_muted(result.stderr)
    summary.returned_diagnostics(result.stderr, report_problems)
    if result.returncode == 0:             # what Pandoc and its filters wrote (a filter's WARN lines too), once each
        known = {line.strip() for line in report_problems}
        report_problems += [line for line in re.findall(r"(?m)^(?:\[WARNING\]|WARN\b).*$", result.stderr or "")
                            if line.strip() not in known]
    report_strict_failed = bool(result.returncode == 0 and report_problems and resolve_strict(files[0], metadata_files))
    if result.returncode == 0:
        for file in files:
            stamp_after_success(file, metadata_files, stamp_preambles, stamp_overrides,
                                output, args.verbose, report_output=output)
            if not export or export.keep_pdf:
                backup_after_success(file, metadata_files, args.backup, args.verbose, args.backup_format)
        if target_format == "pdf" and crop is None:
            polish_pdf(output, list(files), args.verbose)
        if target_format == "pdf" and resolve_attach(files[0], metadata_files):
            attach_source_after_success(
                files[0], output, list(files[1:]), metadata_files, list(stamp_preambles), report_no_auto,
                args.verbose, report=True,
                base=report_common_folder(files), named_reader=args.from_format, pandoc_options=pandoc_options,
                template=BUILD.get("project-template"))
        if export:
            try:
                output = export.finish(output, destination, files[0], metadata_files, sources=files, recorder=recorder)
            except (CropError, OSError) as error:
                result.returncode = 1
                result.stderr += "\n" + str(error)
    report_problems.extend(history_record.reader_warnings())
    report_strict_failed = bool(result.returncode == 0 and report_problems and resolve_strict(files[0], metadata_files))
    history_record.finish_history(result.returncode == 0 and not report_strict_failed)
    for file in files:
        if not has_chapter_field(file):
            emit("warning", "book-unnumbered", f"[WARNING] unnumbered Markdown included: {display_path(file)}")
        emit("normal", None, f"OK    {display_path(file)}")
    for file in excluded:
        emit("normal", None, f"SKIP  {display_path(file)}")
    if metadata is not AUTO_METADATA_DISABLED:
        for metadata_file in metadata_files:
            if args.metadata_file is None:
                AUTO_LOG.record_file("YAML", metadata_file, args.verbose)
            else:
                emit("normal", None, f"YAML  {display_path(metadata_file)}")
    AUTO_LOG.flush(shown=not args.verbose)
    report_ok = result.returncode == 0 and not report_strict_failed
    shown_stderr = result.stderr
    original_error = None
    if result.returncode != 0 and target_format == "pdf" and last_failed_engine == "typst":
        from pdfmd_tex.failure import rewrite_typst_error

        rewritten, _ = rewrite_typst_error(result.stderr, "REPORT", sources=last_failure_sources)
        if rewritten != result.stderr:
            original_error = result.stderr[-3000:]
            shown_stderr = rewritten
    report_answer = strict_message(report_problems) if report_strict_failed else shown_stderr[-3000:]
    report_built = attach_time(Built((files[0], report_ok, report_answer), BUILD["engine"], BUILD["failed"],
                                    output if result.returncode == 0 else None), files[0], metadata_files)
    report_built.original_error = original_error
    report_built.stopped = core.chain_stopped()
    report_built.wrote_output = result.returncode == 0
    result_event("build", report_built, None if export else target_format)
    emit("result" if result.returncode == 0 and (not report_strict_failed) else "error", "report-outcome", f"{'OK  ' if result.returncode == 0 and not report_strict_failed else 'FAIL'}  REPORT  {display_path(output)}"
          + time_label(report_built) + engine_label(report_built))
    if args.verbose:
        for line in time_breakdown(report_built):
            emit("verbose", None, line)
    emit_outcome(shown_stderr[-3000:], result.returncode == 0)
    if report_strict_failed:
        emit("error", "report-failed", report_answer, counted=False)
    if recorder and (where := recorder.finish(report_built, wrote_output=result.returncode == 0)) and (args.verbose or not report_ok):
        emit("verbose" if report_ok else "error", "report-log",
             f"{'RECORD  ' if report_ok else '      full record: '}{core.under_home(where)}", counted=False)
    if result.returncode or report_strict_failed:
        raise SystemExit(1)
    if args.open:
        open_file(output)
    if degraded is not None and degraded(report_built, requested_engines):
        raise SystemExit(degraded_module.EXIT_CODE)
    return
