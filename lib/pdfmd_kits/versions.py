"""Version announcements used to compare and describe kit package files."""

from __future__ import annotations

import re
from dataclasses import dataclass


_PROVIDES = re.compile(r"\\ProvidesPackage\s*\{([^{}]+)\}\s*\[([^\]]*)\]")
_DATE = re.compile(r"\b[0-9]{4}/[0-9]{2}/[0-9]{2}\b")
_VERSION = re.compile(r"\bv([0-9]+(?:\.[0-9]+)*[a-zA-Z]*)\b")


@dataclass(frozen=True)
class PackageVersion:
    date: str = ""
    version: str = ""

    def describe(self):
        return " ".join(part for part in (self.date, f"v{self.version}" if self.version else "") if part)

    def rank(self):
        """Compare dates first, then version components numerically within a date."""
        match = re.fullmatch(r"([0-9.]+)([a-zA-Z]*)", self.version)
        if not match:
            return self.date, (), ""
        digits = tuple(component.lstrip("0") or "0" for component in match[1].split("."))
        return self.date, tuple((len(component), component) for component in digits), match[2].casefold()


def package_version(path, budget):
    """Read the date and version from the file's own TeX declaration, if present."""
    if path.suffix.casefold() != ".sty":
        return PackageVersion()
    try:
        data = budget.read(path, refusal_detail="The style's version is unknown. "
                           "If selected as a dependency, TeX searches its ordinary paths and the selected kit directories. ")
    except (OSError, RuntimeError):
        return PackageVersion()
    if data is None:
        return PackageVersion()
    text = data.decode("utf-8-sig", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"(?m)(?<!\\)%.*$", "", text)
    announcement = next((match[2] for match in _PROVIDES.finditer(text) if match[1] == path.stem), "")
    date, version = _DATE.search(announcement), _VERSION.search(announcement)
    return PackageVersion(date[0] if date else "", version[1] if version else "")
