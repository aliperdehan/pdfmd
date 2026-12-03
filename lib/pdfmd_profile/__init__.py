"""Opt-in CLI profiles. The diagnostic seam reads core.MUTE_CLI."""

import os
import sys
from pathlib import Path

from pdfmd_base import core
from pdfmd_log import CHATTER, chatter_scope, emit

PROFILES = {"agent": "The agent profile"}
IGNORED_ID = "profile-ignored-in-document"
_ignored_sources = set()


def select(cli, user):
    """Return the selected profile and its source, or (None, None)."""
    environment = os.environ.get("PDFMD_PROFILE")
    for value, origin in ((cli, "--profile"), (environment or None, "PDFMD_PROFILE"), (user, "user config")):
        if value is None:
            continue
        if value is False or (isinstance(value, str) and value.strip().casefold() == "off"):
            return None, None
        name = str(value).strip().casefold()
        if name not in PROFILES:
            raise ValueError(f"{origin}: unknown profile {value!r}. Known profiles: {', '.join(PROFILES)}. "
                             "Use --profile off to leave the profile.")
        return name, origin
    return None, None


def ignore(source):
    path = Path(source).resolve()
    if path in _ignored_sources:
        return
    _ignored_sources.add(path)
    with chatter_scope(CHATTER.get(), core.MUTE_CLI):
        emit("warning", IGNORED_ID, f"WARN  [{IGNORED_ID}] {source}: profile is selected only by --profile, "
             "PDFMD_PROFILE or the user config; ignoring it here.", file=sys.stderr, source=path)
