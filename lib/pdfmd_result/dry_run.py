"""`--dry-run` without `--json`: the plan of a build in words. The plan is the one of `--json --dry-run` (plan.py), so nothing is written.

A command that would write and has no preview of its own refuses the option: an ignored `--dry-run` writes what the person wanted to see first.
Reads display_path through core.
"""

from __future__ import annotations

import os
from pathlib import Path

from pdfmd_base import UsageError, core
from pdfmd_log import emit

# With a preview of their own, or nothing to preview: they read the option themselves, or write nothing.
OWN = ("install", "user_path", "add_to_path", "remove_from_path", "show_user_path", "extract_tables", "expand_tables", "extract_inline_csv", "fix_tables",
       "history_restore", "history_to_file", "history_to_notes")
WRITES = ("upgrade", "restore", "init_reference", "clear_cache", "init", "init_backups", "merge_history", "init_vscode", "init_config",
          "unpack", "split", "uninstall", "watch", "trust", "untrust", "trust_file", "trust_lua", "edit", "serve_new")


def wanted(args, parser) -> bool:
    """A build to be previewed in words. Raises for a command that would go on and write."""
    from . import _NON_BUILD

    if not args.dry_run or args.json or args.excerpts is not None:
        return False
    given = [name for name in _NON_BUILD if getattr(args, name, None) != parser.get_default(name)]
    if any(name in OWN for name in given):
        return False
    for name in given:
        if name in WRITES:
            raise UsageError(f"--dry-run has no preview for --{name.replace('_', '-')}: run it without --dry-run")
    if given or args.doctor or args.show_config or args.check:
        return False
    if not args.path:
        raise UsageError("--dry-run needs the name of a document; `pdfmd --which` says what a bare pdfmd builds")
    if args.batch or (not args.report and len(args.path) > 1):
        raise UsageError("--dry-run previews one document, or one report with -r; run it for each document of a batch")
    if args.out is not None and str(args.out) == "-":
        raise UsageError("--dry-run needs a file destination, not -o -")
    return True


def in_words(plan: dict) -> None:
    if not plan.get("dry_run") or plan["exit_code"]:
        return                                            # what went wrong was said on stderr already
    def show(path):
        return core.display_path(Path(path))

    lines = ["DRY RUN  nothing is written", "  reads     " + ", ".join(map(show, plan["inputs"]))]
    for output in plan["outputs"]:
        there = os.path.lexists(output["path"])
        lines.append(f"  writes    {show(output['path'])}" + ("  (is there already and would be replaced)" if there else ""))
    if plan["engine"].get("chosen"):
        lines.append(f"  engine    {plan['engine']['chosen']}  (the first one to be tried)")
    lines += [f"  found     {item['kind']}: {show(item['path'])}" for item in plan["found"] if item.get("path")]      # not the number of parts
    for item in plan["defaults"]:
        lines.append(f"  default   {item['name']}: {item['value']}")
    emit("result", "dry-run", "\n".join(lines))


def run(argv, build) -> None:
    from . import run as with_result

    argv = ["--json", *argv]
    with_result(lambda: build(argv, None), argv, write=in_words)
