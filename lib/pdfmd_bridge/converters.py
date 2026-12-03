"""Non-PDF writer lists. The seam is option discovery, card registration, bridge runners and build recording."""
from __future__ import annotations

import re
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

from pdfmd_base import UsageError, core
from pdfmd_log import emit

from . import goals

ALIASES = {**goals.CALIBRE_TARGET_ALIASES, "html4": "html", "html5": "html"}
PANDOC_TARGETS = {"html", "odt", *goals.CALIBRE_SHARED_FORMATS, *goals.SOFFICE_SHARED_FORMATS}
INTERMEDIATES = PANDOC_TARGETS | {"markdown", "gfm", "pptx", "epub2", "epub3", "html4", "html5", "plain"}
NAME = re.compile(r"[a-z0-9_+][a-z0-9_.+-]*")


def output_name(name):
    name = name.strip().casefold()
    return ALIASES.get(name, name)


def builtins():
    """Writers known for each output. The ordinary route is first."""
    outputs = {name: ["pandoc"] for name in PANDOC_TARGETS}
    outputs["odt"] = ["soffice", "pandoc"]
    for name in goals.SOFFICE_SHARED_FORMATS:
        if name != "odt":
            outputs[name].append("soffice")
    for name in goals.CALIBRE_SHARED_FORMATS:
        outputs[name].append("calibre")
    outputs.update((name, ["soffice"]) for name in goals.SOFFICE_ONLY_FORMATS)
    outputs.update((name, ["calibre"]) for name in core.CALIBRE_ONLY_FORMATS)
    return outputs


def _words(value, label):
    words = value.split(",") if isinstance(value, str) else value
    if not isinstance(words, list) or not words or any(
            not isinstance(word, str) or not NAME.fullmatch(word.strip().casefold()) for word in words):
        raise UsageError(f"{label}: give a non-empty list of converter names")
    unique = {}
    for word in words:
        name = word.strip().casefold()
        unique.setdefault(core.ENGINE_ALIASES.get(name, name), None)
    return list(unique)


def cli_options(values):
    options = {}
    for entry in values:
        name, equals, value = entry.partition("=")
        target = output_name(name)
        if not equals or target not in builtins():
            raise UsageError("--converter expects FORMAT=NAME[,NAME...] for a supported non-PDF output")
        options[target] = _words(value, f"--converter {target}")
    return options


def _settings(document, metadata):
    value = (core.first_pdfmd_option(document, metadata, "converters") if document is not None
             else core.config_options().get("converters"))
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise UsageError("converters: give a mapping from output formats to lists of names")
    settings = {}
    for key, names in value.items():
        target = output_name(key) if isinstance(key, str) else ""
        if target not in builtins():
            raise UsageError(f"converters: unknown output {key!r}; use pdf-engine for PDF")
        settings[target] = _words(names, f"converters.{target}")
    return settings


def configured(document, metadata, target):
    if target not in builtins():
        return None
    if target in core.CONVERTER_CLI:
        return core.CONVERTER_CLI[target]
    if target == "odt" and (core.ENGINE_CLI or "").strip().casefold() == "pandoc":
        return None
    if core.calibre_asked_first(core.ENGINE_CLI) or core.soffice_asked_first(core.ENGINE_CLI):
        return None  # the existing explicit bridge spelling retains precedence
    return _settings(document, metadata).get(target)


def supplied_input(card):
    return next((name for name in card.takes if name in INTERMEDIATES), None)


def named_cards(document, metadata):
    """Cards already named in a configured or current per-output list."""
    targets = builtins()
    lists = list(_settings(None, []).values())
    if document is not None:
        lists.extend(_settings(document, metadata).values())
    lists.extend(names for target, names in core.CONVERTER_CLI.items() if target in targets)
    return {name for names in lists for name in names}


def listings(document, metadata, cards):
    ordered = core.load_package("pdfmd_kits.engine").ordered_cards(cards)
    for target, default in sorted(builtins().items()):
        selected = configured(document, metadata, target)
        if selected is None:
            if target == "odt" and document is not None:
                from . import odt

                route = odt.engine(document, metadata)
                if route != "auto":
                    selected = [route]
            requested = core.ENGINE_ALIASES.get((core.ENGINE_CLI or "").split(",")[0].strip().casefold())
            if requested in default:
                selected = [requested]
        if selected is None:
            entries = [name if index == 0 or target == "odt" else f"{name} (name to select)"
                       for index, name in enumerate(default)]
        else:
            entries = list(selected)
        for name, kit in ordered:
            card = kit.engine
            if target not in map(output_name, card.gives) or name in (selected or default):
                continue
            reason = "opt-in" if supplied_input(card) else f"needs {', '.join(card.takes)} input"
            entries.append(f"{name} ({reason})")
        yield target, f"Converters for {target}: {', '.join(entries)}"


def _candidate(name, target, cards):
    if name in builtins()[target]:
        if name == "pandoc":
            return None, None, "" if core.which("pandoc") else core.PANDOC_MISSING
        if name == "soffice":
            return "docx", None, ("" if core.resolve_soffice() else
                                  "LibreOffice was not found. Install LibreOffice and enable soffice in pdfmd.")
        return "epub", None, ("" if core.resolve_calibre() else
                              "Calibre's ebook-convert was not found. Install it with `pdfmd --install calibre`.")
    if name in {"pandoc", "soffice", "calibre"}:
        raise UsageError(f"{name} cannot write {target}. Run `pdfmd --doctor` for converter lists.")
    adapter = core.load_package("pdfmd_kits.engine")
    kit = cards.get(name) or next(adapter.engine_cards(name), None)
    if kit is None:
        return None, None, "converter is not registered. Check `pdfmd --kits` or register the card in your config."
    if target not in map(output_name, kit.engine.gives):
        raise UsageError(f"{kit.name} converts {adapter.route_label(kit.engine)} and cannot write {target}")
    intermediate = supplied_input(kit.engine)
    if not intermediate:
        raise UsageError(f"{kit.name} needs {', '.join(kit.engine.takes)} input, which pdfmd cannot supply")
    return intermediate, kit, adapter.missing_program(kit)


@contextmanager
def _intermediate_options(name, target, options):
    if name != "calibre":
        yield options
        return
    previous = dict(goals.EBOOK_MATH)
    try:
        yield goals.calibre_math_options(target, list(options))
    finally:
        goals.EBOOK_MATH.clear()
        goals.EBOOK_MATH.update(previous)


def convert(build, document, *args, **kwargs):
    """Run a named choice through the ordinary document writer and the existing converter adapter."""
    given = core.inspect.signature(build).bind(document, *args, **kwargs)
    given.apply_defaults()
    args = given.arguments
    target = output_name(args["target_format"])
    files = args["metadata_file"]
    metadata = files if isinstance(files, list) else [files] if files else []
    selected = configured(document, metadata, target)
    if selected is None:
        if target == "odt":
            from . import odt

            return odt.convert(build, **args)
        return build(**args)
    output = args["output_file"] or core.load_package("pdfmd_routing.output").planned(
        document, args["out_dir"], args["target_format"])
    if output.exists() and any(path.exists() and output.samefile(path)
                               for path in (document, *(args["extra_inputs"] or []))):
        raise UsageError(f"{core.display_path(output)} is a source file. Give another output name with -o.")
    cards = core.registered_cards()
    failed = []
    for position, name in enumerate(selected, 1):
        more = position < len(selected)
        intermediate, kit, missing = _candidate(name, target, cards)
        if missing:
            if not more:
                emit("error", "converter-missing", f"ERROR  {target}: {name}: {missing}", file=sys.stderr)
                return document, False, ""
            _pass_over(target, name, missing)
            continue
        if name == "pandoc":
            result = build(**args)
            core.record_engine(name, failed)
            return result
        success, message, retryable, result = _run(
            build, args, name, kit, intermediate, output, document, metadata, target)
        core.BUILD["output"] = output
        if success:
            core.record_engine(name, failed)
            core.stamp_build(args["partial"], args["skip_stamp"], document, metadata, args["preamble_files"] or [],
                             args["stamp_overrides"] or {}, output, args["verbose"])
            return result
        if not retryable or not more:
            core.record_engine(name, failed)
            return document, False, message
        failed.append(name)
        _pass_over(target, name, message)


def _pass_over(target, name, message):
    detail = " | ".join(message.splitlines())
    emit("note", "converter-passed-over", f"NOTE  {target}: passing over {name}: {detail}", file=sys.stderr)


def _run(build, args, name, kit, intermediate, output, document, metadata, target):
    """Build the card's or bridge's input, then run the converter with its declared failure policy."""
    with tempfile.TemporaryDirectory(prefix="pdfmd-converter-") as scratch:
        source = Path(scratch) / ("document" + core.output_extension_for(intermediate))
        with _intermediate_options(name, target, args["pandoc_options"]) as options:
            result = build(**{**args, "output_file": source, "target_format": intermediate, "skip_stamp": True,
                              "pandoc_options": options})
        if not result[1]:
            return False, result[2], False, result
        if not source.is_file():
            return False, f"Pandoc did not produce the {intermediate} input for {name}", False, result
        if kit is not None:
            done = core.load_package("pdfmd_kits.engine").run_card(
                kit.engine, source, output, args["verbose"], document=document, metadata=metadata)
            return done.returncode == 0, done.stderr, done.action == "next", result
        if name == "soffice":
            success, message = core.run_soffice_convert(source, output, args["verbose"], target)
        else:
            done = core.run_calibre_convert(source, output, args["verbose"])
            success, message = done.returncode == 0, done.stderr
        return success, message or f"{name} failed to write {target}", False, result
