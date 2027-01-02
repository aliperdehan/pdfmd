"""Built-in writers for Convert. Only names from the command's own tables can reach a build."""

from __future__ import annotations

import shutil

from pdfmd_base import bound
from pdfmd_bridge import converters
from pdfmd_bridge.goals import OFFICE_INPUT_EXTENSIONS
from pdfmd_engines import LATEX_ENGINES, builtin_engine_order, native
from pdfmd_routing.capabilities import format_options, supported_options

from .core import PAGE_PICTURES, ApiError, export_formats


def available(studio, name):
    if name == "inkmd":
        return native.inkmd_vendored()
    if name == "md2pdf":
        return native.md2pdf_available()
    if studio.which is not shutil.which or bound() is None:
        return bool(studio.which(name))
    return bool(bound().engine_executable(name))


def catalogue(studio, rows):
    tables = converters.builtins()
    titles = {r["id"][4:]: r["title"] for r in rows if r["id"].startswith("pdf:")}
    titles["pandoc"] = "Pandoc"
    pdf = list(dict.fromkeys((*builtin_engine_order(), *native.NATIVE_ENGINES)))
    known = {}

    def entry(name):
        if name not in known:
            known[name] = {"name": name, "title": titles.get(name, name), "found": available(studio, name)}
        return known[name]

    def names(row):
        words = row["pdfmd"]
        if words[0] != "-t":
            return ()
        if words[1] == "pdf":
            if "-e" in words:
                return ()
            return [n for n in pdf if "-p" not in words or n in LATEX_ENGINES]
        if words[1] in PAGE_PICTURES:       # drawn from the pages of a PDF
            return ()
        return tables.get(converters.output_name(words[1]), ("pandoc",))        # the tables list only where there is a choice

    made = []
    for row in rows:
        words = row["pdfmd"]
        target = words[1] if len(words) >= 2 and words[0] == "-t" else ""
        programs = [
            {**entry(n), "options": list(supported_options(target, n) or ())}
            for n in names(row)
        ]
        row = {**row, "options": list(format_options(words)), "programs": programs}
        if row["programs"] and target == "pdf":
            row["office"] = [p for p in row["programs"] if p["name"] == "soffice"]      # pdfmd makes a PDF of an office file with nothing else
        made.append(row)
    return made


def choose(studio, row, name, source):
    listed = next(r for r in catalogue(studio, export_formats()) if r["id"] == row["id"])
    choices = listed["programs"]
    if "office" in listed and source.suffix.lower() in OFFICE_INPUT_EXTENSIONS:
        choices = listed["office"]
    chosen = next((p for p in choices if p["name"] == name), None)
    if chosen is None:
        raise ApiError(400, "program", "Choose one of the programs listed for this format.")
    if not chosen["found"]:
        raise ApiError(409, "converter-missing", f"{chosen['title']} is not available. Choose another program.")
    target = row["pdfmd"][1]
    if target == "pdf":
        extra = ["-e", name]
    elif converters.output_name(target) in converters.builtins():
        extra = ["--converter", f"{converters.output_name(target)}={name}"]
    else:
        extra = []          # the only program there is, and `--converter` knows no choice for it
    return {**row, "pdfmd": [*row["pdfmd"], *extra]}
