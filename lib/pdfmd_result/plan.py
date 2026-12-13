"""Collect read-only build decisions after normal target and engine resolution.

Reads is_native_engine, auto_disabled, discovery_disabled, find_lua_filters,
frontmatter_extra_lua_filters, has_geometry and DEFAULT_MARGIN through core.
No writer, filter or post-processor runs.
"""

from pdfmd_base import core, result_event


def preview(files, output, target, export, engines, *, job=None, options=None):
    choices = list(engines) if target == "pdf" else []
    if job:
        target, choices = job["goal"], [job["tool"]]
    outputs = [(output, target)] if export is None or export.keep_pdf else []
    if export:
        outputs.extend((path, kind) for kind, path in export.destinations(output).items())

    if options is not None:
        metadata, preambles, variables, no_auto = options
        source = files[0]
        if len(files) > 1:
            result_event("discovery", "parts", len(files) - 1)
        native = choices and core.is_native_engine(choices[0])
        if not native and not core.auto_disabled(no_auto, "lua"):
            if not core.discovery_disabled(no_auto, "lua"):
                for path in core.find_lua_filters(source, metadata, no_auto):
                    result_event("discovery", "filter", path)
            for path in core.frontmatter_extra_lua_filters(source, metadata, no_auto=no_auto):
                result_event("discovery", "filter", path)
        if (not native and target in {"pdf", "latex"} and not core.auto_disabled(no_auto, "margin")
                and not core.has_geometry(source, variables, metadata, preambles)):
            result_event("default", "margin", core.DEFAULT_MARGIN)
    result_event("preview", files, outputs, choices)
