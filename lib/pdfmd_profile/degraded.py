"""The opt-in degraded-success status, using the engine and font decisions of a build.

The core seam reads EXIT_DEGRADED_CLI, first_pdfmd_option, config_options and option_flag.
"""

from contextlib import contextmanager
from contextvars import ContextVar

from pdfmd_base import core, result_event

from . import MARKDOWN_SUFFIXES

EXIT_CODE = 3
CURRENT = ContextVar("exit_degraded_build", default=None)


class BuildStatus:
    def __init__(self):
        self.substituted_font = False

    def __call__(self, built, engines=()):
        if not built[1]:
            return False
        engine = built.engine
        skipped = engine and any(engine not in earlier for earlier in getattr(engines, "earlier_at_missing", ()))
        return bool(self.substituted_font or built.failed or skipped)


@contextmanager
def observe(source, metadata):
    override = core.EXIT_DEGRADED_CLI
    if override is None:
        value = (core.first_pdfmd_option(source, metadata, "exit-degraded")
                 if source.suffix.lower() in MARKDOWN_SUFFIXES | {".qmd"}
                 else core.config_options(source).get("exit-degraded"))
        override = core.option_flag(value)
    status = BuildStatus() if override else None
    token = CURRENT.set(status)
    try:
        yield status
    finally:
        CURRENT.reset(token)


def font_substituted():
    status = CURRENT.get()
    if status is not None:
        status.substituted_font = True
        result_event("font_substitution")
