"""Packaging is in pyproject.toml. This file only has the build copy the documents into the `pdfmd_docs` package, so that an
installed pdfmd has the README, recipes, agent guide, changelog and reference of its own version (`pdfmd --doc`)."""

import shutil
from pathlib import Path

from setuptools import setup
from setuptools.command.build_py import build_py

DOCUMENTS = (("README.md", "README.md"), ("CHANGELOG.md", "CHANGELOG.md"), ("docs/recipes.md", "recipes.md"),
             ("docs/agents.md", "agents.md"), ("docs/reference.md", "reference.md"), ("docs/templates.md", "templates.md"),
             ("docs/windows.md", "windows.md"), ("docs/generated/README.md", "generated/README.md"),
             ("docs/generated/options.md", "generated/options.md"), ("docs/generated/settings.md", "generated/settings.md"),
             ("docs/generated/help-topics.md", "generated/help-topics.md"),
             ("docs/generated/diagnostics.md", "generated/diagnostics.md"), ("docs/generated/gaps.md", "generated/gaps.md"))


class BuildPy(build_py):
    def run(self):
        super().run()
        root = Path(__file__).resolve().parent
        target = Path(self.build_lib) / "pdfmd_docs"
        for source, name in DOCUMENTS:
            if (root / source).is_file():
                destination = target / name
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(root / source, destination)


setup(cmdclass={"build_py": BuildPy})
