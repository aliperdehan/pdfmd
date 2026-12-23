"""Data-only engine cards. The seam uses core.configured_kits, core.config_path, core.config_options,
core.first_pdfmd_option, core.option_flag_number, core.log_cmd, core.config_root and core.reserved_engine_word."""

from __future__ import annotations

import math
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from pdfmd_base import UsageError, core
from pdfmd_base.process import engine_card_path, run_process_tree
from pdfmd_log import emit

DEFAULT_TIMEOUT = 300
DEFAULT_ERROR_SCAN_KIB = 64
PROGRAM_NAME = re.compile(r"[A-Za-z0-9_+][A-Za-z0-9_.+-]*")
FORMAT_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_+-]*")
PLACEHOLDER = re.compile(r"\{(?:in|out)\}")


@dataclass(frozen=True)
class ErrorRule:
    action: str
    exit_status: int | None = None
    stderr: re.Pattern | None = None
    message: str = ""

    def matches(self, status: int, excerpts: tuple[str, ...]) -> bool:
        if self.exit_status is not None:
            return status == self.exit_status
        return any(self.stderr.search(excerpt) for excerpt in excerpts)


@dataclass(frozen=True)
class EngineCard:
    program: str
    command: tuple[str, ...]
    takes: tuple[str, ...]
    gives: tuple[str, ...]
    rank: float
    after: str = ""
    timeout: float | None = None
    version_probe: tuple[str, ...] = ()
    version_regex: re.Pattern | None = None
    errors: tuple[ErrorRule, ...] = ()
    retryable: tuple[int, ...] = ()


def _mapping(value, key, fields):
    if not isinstance(value, dict):
        raise ValueError(f"`{key}` must be a mapping")
    for field in value:
        if field not in fields:
            raise ValueError(f"unknown key `{key}.{field}`")
    return value


def _arguments(value, key):
    if not isinstance(value, list) or not all(isinstance(arg, str) and "\0" not in arg for arg in value):
        raise ValueError(f"`{key}` must be a list of string arguments")
    return tuple(value)


def _pattern(value, key):
    if not isinstance(value, str) or not value:
        raise ValueError(f"`{key}` must be a non-empty regular expression")
    try:
        return re.compile(value)
    except (re.error, OverflowError) as error:
        raise ValueError(f"`{key}` is not a valid regular expression ({error})") from None


def _formats(value, key):
    values = _arguments([value] if isinstance(value, str) else value, key)
    if not values or not all(FORMAT_NAME.fullmatch(word) for word in values):
        raise ValueError(f"`{key}` must name at least one format (for example, docx)")
    return tuple(word.casefold() for word in values)


def _finite(value):
    try:
        return math.isfinite(value)
    except (TypeError, OverflowError, ValueError):
        return False


def _error_rules(value):
    if not isinstance(value, list):
        raise ValueError("`engine.errors` must be a list of rules")
    rules = []
    for index, rule in enumerate(value, 1):
        key = f"engine.errors[{index}]"
        rule = _mapping(rule, key, ("exit", "stderr", "action", "message"))
        if rule.get("action") not in ("stop", "next") or ("exit" in rule) == ("stderr" in rule):
            raise ValueError(f"`{key}` must give an action (stop or next) and one of exit or stderr")
        message = rule.get("message", "")
        if not isinstance(message, str) or ("message" in rule and not message.strip()) or len(message.splitlines()) > 1:
            raise ValueError(f"`{key}.message` must be a non-empty line of text")
        if "exit" in rule:
            if type(rule["exit"]) is not int or rule["exit"] == 0:
                raise ValueError(f"`{key}.exit` must be a non-zero integer exit status")
            rules.append(ErrorRule(rule["action"], exit_status=rule["exit"], message=message))
        else:
            rules.append(ErrorRule(rule["action"], stderr=_pattern(rule["stderr"], f"{key}.stderr"), message=message))
    return tuple(rules)


def read_card(value) -> EngineCard:
    """Read the engine mapping. ValueError messages identify the invalid key."""
    data = _mapping(value, "engine", ("program", "command", "takes", "gives", "errors", "retryable", "timeout", "rank", "after"))
    program = data.get("program")
    program = {"name": program} if isinstance(program, str) else program
    program = _mapping(program, "engine.program", ("name", "version-probe", "version-regex"))
    name = program.get("name")
    if not isinstance(name, str) or not PROGRAM_NAME.fullmatch(name):
        raise ValueError("`engine.program.name` must be an executable name on PATH")
    probe, version_regex = (), None
    if "version-probe" in program or "version-regex" in program:
        probe = _arguments(program.get("version-probe"), "engine.program.version-probe")
        version_regex = _pattern(program.get("version-regex"), "engine.program.version-regex")

    command = _arguments(data.get("command"), "engine.command")
    placeholders = {mark for arg in command for mark in PLACEHOLDER.findall(arg)}
    if placeholders != {"{in}", "{out}"} or any(re.search(r"[{}]", PLACEHOLDER.sub("", arg)) for arg in command):
        raise ValueError("`engine.command` needs {in} and {out} placeholders; those are the only placeholders")

    rank = data.get("rank")
    if type(rank) not in (int, float) or not _finite(rank):
        raise ValueError("`engine.rank` must be a finite number")
    after = data.get("after", "")
    if "after" in data and (not isinstance(after, str) or not PROGRAM_NAME.fullmatch(after)):
        raise ValueError("`engine.after` must be an engine name")
    timeout = data.get("timeout")
    if "timeout" in data and (type(timeout) not in (int, float) or not _finite(timeout) or timeout <= 0):
        raise ValueError("`engine.timeout` must be a positive number of seconds")
    retryable = data.get("retryable", [])
    if not isinstance(retryable, list) or any(type(status) is not int or status == 0 for status in retryable):
        raise ValueError("`engine.retryable` must be a list of non-zero integer exit statuses")
    return EngineCard(name, command, _formats(data.get("takes"), "engine.takes"),
                      _formats(data.get("gives"), "engine.gives"), rank, after, timeout,
                      probe, version_regex, _error_rules(data.get("errors", [])), tuple(retryable))


def card_locations():
    """Only the bundled manifests and the global config's kit locations can register engines."""
    from .discovery import Location, bundled_card_location

    places = [Location("kits: in the config", path, aliases) for path, aliases in core.configured_kits()]
    from pdfmd_config.destinations import kit_folders
    places.extend(Location(label, path) for label, path in kit_folders())
    places.append(bundled_card_location())
    return places


def engine_cards(requested=None):
    """Yield the configured cards, or look up one engine word with its manifest error if invalid."""
    from .discovery import list_kits
    from .kitfile import KitError, _yaml, load_kit

    if requested is not None and core.reserved_engine_word(requested):
        return
    for found in list_kits(card_locations(), contained=True):
        try:
            data = _yaml(found.path)
        except KitError:
            continue
        if not isinstance(data, dict) or data.get("kind", "template") == "template":
            continue
        name = str(data.get("name", found.folder.name)).casefold()
        if requested is not None and name != requested.casefold():
            continue
        try:
            kit = load_kit(found.path, found.aliases)
        except KitError as error:
            if requested is not None:
                raise UsageError(str(error)) from None
            continue
        if kit.engine is not None:
            from pdfmd_config.destinations import kit_hit
            kit_hit(found)
            yield kit


def automatic_pdf_card(kit):
    """Preserve the bundled pilot's established place. A configured copy is opt-in."""
    from .discovery import bundled_card_location

    return (kit.name.casefold() == "wordcraft-cli"
            and kit.folder.resolve() == (bundled_card_location().folder / "wordcraft-cli").resolve())


def ordered_cards(cards):
    return sorted(cards.items(), key=lambda pair: (pair[1].engine.rank, pair[0]))


def pdf_names(requested, cards):
    """Words in a PDF list, with the same executable shorthand as selection."""
    words = (word.strip().casefold() for word in (requested or "").split(","))
    return [name[:-4] if name.endswith(".exe") and name not in cards else name for name in words if name]


def opt_in_pdf_cards(cards, requested):
    names = pdf_names(requested, cards)
    return [name for name, kit in ordered_cards(cards)
            if "pdf" in kit.engine.gives and not automatic_pdf_card(kit) and name not in names]


def first_card_notice(kit):
    """Claim this card's notice in the same config-root state as the other first-run notes."""
    if core.config_path() is None:
        return False
    path = core.config_root() / f"notice-engine-card-{kit.name.casefold()}"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8") as marker:
            marker.write("shown\n")
    except OSError:
        return False
    return True


def route_label(card):
    return f"{', '.join(card.takes)} to {', '.join(card.gives)}"


def run_bridge(kit, document, metadata):
    """Bind the registered card to the shared DOCX bridge's converter callback."""
    def convert(source, output, verbose):
        result = run_card(kit.engine, source, output, verbose, document=document, metadata=metadata)
        if result.returncode == 0 and kit.name.casefold() == "wordcraft-cli":
            emit("note", "wordcraft-alpha", "NOTE  PDF built with wordcraft-cli, an alpha engine.", file=sys.stderr)
        return result

    return convert


def unavailable(kit):
    """Why the Markdown-to-PDF route cannot use this card, or an empty string."""
    card = kit.engine
    if "pdf" not in card.gives:
        return f"{kit.name} converts {route_label(card)}; it is not a PDF engine"
    if "docx" not in card.takes:
        return f"{kit.name} needs {', '.join(card.takes)} input; pdfmd's engine-card bridge supplies DOCX"
    return f"{kit.name}: {reason}" if (reason := missing_program(kit)) else ""


def missing_program(kit):
    if find_program(kit.engine):
        return ""
    program = kit.engine.program
    fix = kit.install.get("hint")
    return f"{program} is not installed. " + (
        fix if isinstance(fix, str) and fix.strip() else f"Install {program} and put it on PATH.")


def find_program(card: EngineCard) -> str | None:
    """Resolve the declared name on PATH. Windows batch files require a shell."""
    search_path = engine_card_path()
    if os.name == "nt":
        suffixes = (".exe", ".com")
        names = ((card.program,) if Path(card.program).suffix.casefold() in suffixes
                 else tuple(card.program + suffix for suffix in suffixes))
        for directory in filter(None, search_path.split(os.pathsep)):
            for name in names:
                # Older Windows shutil.which needs the extension with a qualified path.
                program = shutil.which(str(Path(directory).absolute() / name))
                if program and Path(program).suffix.casefold() in suffixes:
                    return program
        return None
    program = shutil.which(card.program, path=search_path)
    return str(Path(program).absolute()) if program else None


def shown_command(card: EngineCard, arguments: tuple[str, ...]) -> str:
    """The program with ``arguments`` as a shell line to read, whole. Characters that do not print are escaped, so a card
    cannot hide a part of its command behind a carriage return, an ANSI sequence or a change of writing direction."""
    line = shlex.join([card.program, *arguments])
    return "".join(char if char.isprintable() else char.encode("unicode_escape").decode("ascii") for char in line)


def probe_version(card: EngineCard, program: str) -> str | None:
    """Read a version when the optional probe answers; PATH alone determines availability."""
    if card.version_regex is None:
        return None
    try:
        with tempfile.TemporaryDirectory(prefix="pdfmd-card-probe-") as scratch:
            result = run_process_tree([program, *card.version_probe], core.PROBE_TIMEOUT,
                                      cwd=scratch, stdin=subprocess.DEVNULL,
                                      env={**os.environ, "PATH": engine_card_path()})
    except (OSError, subprocess.TimeoutExpired):
        return None
    match = card.version_regex.search(result.stdout + "\n" + result.stderr) if result.returncode == 0 else None
    return (match.group(1) if match.lastindex else match.group()) if match else None


class CardResult(subprocess.CompletedProcess):
    """The DOCX bridge's result shape with its card's failure action."""

    def __init__(self, args, returncode, stdout="", stderr="", *, action="stop", reason=""):
        super().__init__(args, returncode, stdout, stderr)
        self.action = action
        self.reason = reason


def _timeout(card, document, metadata):
    if card.timeout is not None:
        return card.timeout, "engine.timeout"
    key = "engine-card-timeout"
    number = core.option_flag_number(core.config_options().get(key))
    limit = number if _finite(number) and number > 0 else DEFAULT_TIMEOUT
    if document is not None:
        value = core.first_pdfmd_option(document, metadata, key, with_config=False)
        if value is None:
            value = core.config_options(document).get(key)
        number = core.option_flag_number(value)
        if _finite(number) and 0 < number < limit:
            limit = number
    return limit, key


def _stderr_excerpts(stderr: str) -> tuple[str, ...]:
    value = core.config_options().get("engine-error-scan-kib")
    try:
        kib = int(str(value))
    except ValueError:
        kib = DEFAULT_ERROR_SCAN_KIB
    limit = (kib if kib > 0 else DEFAULT_ERROR_SCAN_KIB) * 1024
    encoded = stderr.encode("utf-8")
    if len(encoded) <= 2 * limit:
        return (stderr,)
    return tuple(part.decode("utf-8", errors="ignore") for part in (encoded[:limit], encoded[-limit:]))


def run_card(card: EngineCard, source: Path, output: Path, verbose: bool = False, *,
             document: Path | None = None, metadata=()) -> CardResult:
    """Run the declared command with two path substitutions and publish only a completed output."""
    program = find_program(card)
    if not program:
        return CardResult([card.program], 1, stderr=f"{card.program} is not installed", action="next")
    limit, setting = _timeout(card, document, metadata)
    output = output.resolve()
    args = [program]
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="pdfmd-card-", dir=output.parent) as scratch:
            produced = Path(scratch) / output.name
            paths = {"{in}": str(source.absolute()), "{out}": str(produced)}
            args += [PLACEHOLDER.sub(lambda match: paths[match.group()], arg) for arg in card.command]
            core.log_cmd(args, Path(scratch), verbose)
            result = run_process_tree(args, limit, cwd=scratch, stdin=subprocess.DEVNULL,
                                      env={**os.environ, "PATH": engine_card_path()})
            if result.returncode:
                excerpts = _stderr_excerpts(result.stderr) if any(rule.stderr is not None for rule in card.errors) else ()
                rule = next((rule for rule in card.errors if rule.matches(result.returncode, excerpts)), None)
                detail = result.stderr.strip() or result.stdout.strip()
                headline = f"{card.program} exited with status {result.returncode}"
                if rule and rule.message:
                    headline += f": {rule.message}"
                reason = headline if rule and rule.message else ""
                if detail:
                    headline += ("\n" if reason else ": ") + detail
                action = "next" if result.returncode in card.retryable else "stop"
                return CardResult(args, result.returncode, result.stdout, headline,
                                  action=rule.action if rule else action, reason=reason)
            if not produced.is_file() or produced.stat().st_size == 0:
                return CardResult(args, 1, stderr=f"{card.program} did not produce {output.name}")
            os.replace(produced, output)
            return CardResult(args, 0, result.stdout, result.stderr)
    except subprocess.TimeoutExpired:
        return CardResult(args, 124, stderr=f"{card.program} did not finish in {limit:g} s and was stopped (`{setting}`)")
    except OSError as error:
        return CardResult(args, 1, stderr=f"{card.program}: {error}")
