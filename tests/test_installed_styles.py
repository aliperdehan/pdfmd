"""Installation and reuse of pinned styles with HTTP replaced by fixtures."""
from __future__ import annotations

import base64
import contextlib
import hashlib
import io
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pdfmd  # noqa: E402

TEMPLATE = b"<!-- SPDX-License-Identifier: MIT -->\n<main>Fixture $body$</main>\n"
CSL = ('<style xmlns="http://purl.org/net/xbiblio/csl" version="1.0" class="in-text">'
       '<info><title>Fixture</title><id>https://example.invalid/sample</id>'
       '<rights license="https://creativecommons.org/licenses/by-sa/3.0/">CC BY-SA</rights></info>'
       '<citation><layout prefix="FIXTURE "><text variable="title"/></layout></citation>'
       '<bibliography><layout><text variable="title"/></layout></bibliography></style>')
REPO = "example/templates"
REVISION = "a" * 40
TREE = "b" * 40


class InstalledStyles(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        config, cache = self.root / "config", self.root / "cache"
        self.environment = {**os.environ, "XDG_CONFIG_HOME": str(config), "XDG_CACHE_HOME": str(cache),
                            "APPDATA": str(config), "LOCALAPPDATA": str(cache), "PDFMD_NO_PROMPT": "1"}
        env = mock.patch.dict(os.environ, self.environment)
        env.start()
        self.addCleanup(env.stop)
        network = mock.patch.object(pdfmd, "open_url", side_effect=AssertionError("unexpected HTTP request"))
        network.start()
        self.addCleanup(network.stop)

    def install(self, source, assume_yes=True):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            result = pdfmd.install_extra(source, assume_yes)
        return result, out.getvalue()

    def build(self, text, *options):
        document, output = self.root / "sample.md", self.root / "result.html"
        document.write_text(text, encoding="utf-8")
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), str(document),
                               "--to", "html", "-o", str(output), "--no-stamp", "--no-backup", *options],
                              cwd=self.root, env=self.environment, capture_output=True, encoding="utf-8", timeout=120)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return output.read_text(encoding="utf-8"), done.stderr

    def test_eisvogel_pin_is_an_offline_copy_with_notices(self):
        from pdfmd_config.installed_styles import directory, pinned_style
        from pdfmd_install.catalogue import table

        bundle = ROOT / "lib" / "pdfmd_config" / "templates"
        self.assertEqual(pdfmd.install_kind("eisvogel"), "eisvogel")
        for settings, expected in (({}, pdfmd.config_root() / "templates"),
                                   ({"data-dir": self.root}, self.root / "templates"),
                                   ({"data-dir": self.root, "templates-dir": self.root / "my templates"},
                                    self.root / "my templates")):
            with self.subTest(expected=expected), mock.patch.object(pdfmd, "INSTALL_DIRS_CLI", settings):
                plan = table("eisvogel")
                self.assertFalse(expected.exists())
                ok, message = self.install("eisvogel", assume_yes=False)
                self.assertTrue(ok, message)
                path = pinned_style("template", "eisvogel")
                self.assertIn(expected / "installed", path.parents)
                self.assertIn(str(path), message)
                self.assertIn(str(path.parent), plan)
                for name in ("eisvogel.latex", "EISVOGEL-LICENSE", "EISVOGEL-PROVENANCE.txt"):
                    self.assertIn(name, plan)
                    self.assertEqual((path.parent / name).read_bytes(), (bundle / name).read_bytes())
                record = directory("template", "eisvogel") / "asset.json"
                info = json.loads(record.read_text(encoding="utf-8"))
                self.assertEqual(info["revision"], "v3.5.1")
                self.assertEqual(info["licence"], "BSD-3-Clause")

    def test_install_arguments_are_explicit(self):
        self.assertEqual(pdfmd.install_kind("template:fixture"), "template:fixture")
        self.assertEqual(pdfmd.install_kind("csl:fixture"), "csl:fixture")

    def test_repository_requires_an_asset_path_and_records_its_commit(self):
        from pdfmd_install import styles

        api = f"{styles.GITHUB_API}/{REPO}"
        tree_url = f"{api}/git/trees/{TREE}?recursive=1"
        raw = f"{styles.GITHUB_RAW}/{REPO}/{REVISION}/assets/example.html5"
        entries = {
            styles.TEMPLATE_INDEX: {"content": base64.b64encode(json.dumps(
                [{"id": "fixture", "github_repository": f"https://github.com/{REPO}"}]).encode()).decode()},
            api: {"default_branch": "main", "license": {"spdx_id": "MIT"}},
            f"{api}/commits/main": {"sha": REVISION, "commit": {"tree": {"sha": TREE}}},
            tree_url: {"tree": [{"type": "blob", "path": "assets/example.html5"},
                                {"type": "blob", "path": "assets/example.latex"}]},
        }
        responses = {url: json.dumps(data).encode() for url, data in entries.items()} | {raw: TEMPLATE}
        with mock.patch.object(styles, "download", side_effect=responses.__getitem__) as fetch:
            good, log = self.install("template:fixture")
            self.assertFalse(good)
            self.assertIn("several assets match; specify #ASSET-PATH", log)
            self.assertNotIn(mock.call(raw), fetch.call_args_list)
            good, log = self.install("template:fixture#assets/example.html5", assume_yes=False)
            self.assertFalse(good)
            self.assertIn("Licence: MIT", log)
            self.assertIn("add --yes", log)
            self.assertFalse(list(self.root.rglob("asset.json")))
            good, log = self.install("template:fixture#assets/example.html5")
        self.assertTrue(good, log)
        self.assertIn(f"Source: {raw}", log)
        self.assertIn(f"Revision: {REVISION}", log)
        self.assertIn("Licence: MIT", log)
        [record] = self.root.rglob("asset.json")
        saved = json.loads(record.read_text(encoding="utf-8"))
        self.assertEqual(saved["sha256"], hashlib.sha256(TEMPLATE).hexdigest())

    def test_interrupted_download_reports_an_error(self):
        from http.client import IncompleteRead

        response = mock.MagicMock()
        response.__enter__.return_value.read.side_effect = IncompleteRead(b"partial", 10)
        with mock.patch.object(pdfmd, "open_url", return_value=response):
            good, log = self.install("template:https://example.invalid/template.html5")
        self.assertFalse(good)
        self.assertIn("ERROR  --install template:", log)
        self.assertIn("IncompleteRead", log)
        self.assertFalse(list(self.root.rglob("asset.json")))

    def test_direct_template_requires_a_licence_and_records_the_digest(self):
        from pdfmd_install import styles

        source = "template:https://example.invalid/template.html5"
        with mock.patch.object(styles, "download", return_value=b"$body$"):
            good, log = self.install(source)
        self.assertFalse(good)
        self.assertIn("cannot identify the licence", log)
        self.assertFalse(list(self.root.rglob("asset.json")))
        with mock.patch.object(styles, "download", return_value=TEMPLATE):
            good, log = self.install(source)
        self.assertTrue(good, log)
        self.assertIn("Revision: sha256:" + hashlib.sha256(TEMPLATE).hexdigest(), log)

    def test_raw_github_links_keep_the_revision_and_asset_path(self):
        from urllib.parse import quote

        from pdfmd_install import styles

        api = f"{styles.GITHUB_API}/{REPO}"
        tree = f"{api}/git/trees/{TREE}?recursive=1"
        raw = f"{styles.GITHUB_RAW}/{REPO}/{REVISION}/assets/house.html5"
        for url_ref, ref in (("main", "main"), ("refs/heads/main", "refs/heads/main"),
                             ("refs/tags/edition", "refs/tags/edition"),
                             ("refs/heads/topic%2Fnew", "refs/heads/topic/new")):
            with self.subTest(url_ref=url_ref):
                commit = f"{api}/commits/{quote(ref, safe='')}"
                entries = {api: {"default_branch": "main"},
                           commit: {"sha": REVISION, "commit": {"tree": {"sha": TREE}}},
                           tree: {"tree": [{"type": "blob", "path": "assets/house.html5"}]}}
                replies = {url: json.dumps(item).encode() for url, item in entries.items()} | {raw: TEMPLATE}
                source = f"{styles.GITHUB_RAW}/{REPO}/{url_ref}/assets/house.html5"
                with mock.patch.object(styles, "download", side_effect=replies.__getitem__) as download:
                    success, log = self.install(f"template:{source}")
                self.assertTrue(success, log)
                self.assertEqual(download.call_args_list, [mock.call(url) for url in (api, commit, tree, raw)])
                self.assertIn(f"Source: {raw}", log)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_pinned_template_lookup_and_explicit_refresh(self):
        from pdfmd_install import styles

        name = "example/templates#assets/example.html5"
        with mock.patch.object(styles, "from_repository", return_value=styles.Asset(
                "example.html5", "https://example.invalid/template.html5", REVISION, "MIT", TEMPLATE)):
            self.assertTrue(self.install(f"template:{name}")[0])
        self.assertIn("<main>Fixture", self.build("Text.\n", f"--template={name}")[0])
        self.assertIn("<main>Fixture", self.build(f"---\npdfmd-options: {{template: {name}}}\n---\nText.\n")[0])
        with mock.patch.object(styles, "from_repository", return_value=styles.Asset(
                "example.html5", "https://example.invalid/template.html5", TREE, "MIT", TEMPLATE.replace(b"Fixture", b"Refreshed"))):
            self.assertTrue(self.install(f"template:{name}")[0])
        self.assertIn("<main>Refreshed", self.build("Text.\n", "--template", name)[0])
        with mock.patch.object(styles, "from_repository", side_effect=OSError("offline")):
            self.assertFalse(self.install(f"template:{name}")[0])
        self.assertIn("<main>Refreshed", self.build("Text.\n", "--template", name)[0])

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_malformed_template_refresh_keeps_the_working_pin(self):
        from pdfmd_install import styles

        url = "https://example.invalid/template.html5"
        with mock.patch.object(styles, "download", return_value=TEMPLATE):
            self.assertTrue(self.install(f"template:{url}")[0])
        [record] = self.root.rglob("asset.json")
        original = record.read_bytes()
        with mock.patch.object(styles, "download", return_value=TEMPLATE + b"$if(title)$\n"):
            good, log = self.install(f"template:{url}")
        self.assertFalse(good, log)
        self.assertIn("Error compiling template", log)
        self.assertEqual(record.read_bytes(), original)
        self.assertIn("<main>Fixture", self.build("Text.\n", "--template", url)[0])

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_office_reference_doc_resolves_the_installed_selector(self):
        from pdfmd_install import styles

        document = self.root / "sample.md"
        document.write_text("Fixture body.\n", encoding="utf-8")
        for writer, member in (("docx", "word/document.xml"), ("odt", "content.xml"),
                               ("pptx", "ppt/slides/slide1.xml")):
            with self.subTest(writer=writer):
                name = f"reference.{writer}"
                pin = f"example/templates#assets/{name}"
                data = subprocess.check_output([shutil.which("pandoc"), f"--print-default-data-file={name}"])
                with mock.patch.object(styles, "from_repository", return_value=styles.Asset(
                        name, f"https://example.invalid/{name}", REVISION, "MIT", data)):
                    self.assertTrue(self.install(f"template:{pin}")[0])
                output = self.root / f"result.{writer}"
                flag = ("--reference-doc", pin) if writer == "docx" else (f"--reference-doc={pin}",)
                done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), str(document),
                                       "--to", writer, "-o", str(output), "--no-backup", "--no-stamp", *flag],
                                      cwd=self.root, env=self.environment, capture_output=True, encoding="utf-8", timeout=120)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                with zipfile.ZipFile(output) as archive:
                    self.assertIn(b"Fixture body.", archive.read(member))

    def test_template_with_a_separately_supplied_partial_can_be_installed(self):
        from pdfmd_install import styles

        url = "https://example.invalid/template.html5"
        with mock.patch.object(styles, "download", return_value=TEMPLATE + b"$fixture-partial()$\n"):
            good, log = self.install(f"template:{url}")
        self.assertTrue(good, log)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_pinned_csl_uses_the_cache_without_rolling_refresh(self):
        from pdfmd_config.installed_styles import pinned_style

        from pdfmd_install import styles

        name = "https://example.invalid/fixture"
        with mock.patch.object(pdfmd, "fetch_csl", return_value=(CSL, "")) as fetch:
            self.assertTrue(self.install(f"csl:{name}")[0])
            fetch.assert_called_once_with(name)
        local = pinned_style("csl", name)
        self.assertIsNotNone(local)
        old = time.time() - 60 * 86400
        os.utime(local, (old, old))
        with mock.patch.object(pdfmd, "fetch_csl", side_effect=AssertionError("pinned CSL was fetched")):
            self.assertEqual(pdfmd.remote_csl(name, self.root / "sample.md", []), local)
        api = f"{styles.GITHUB_API}/{styles.CSL_REPOSITORY}"
        tree = f"{api}/git/trees/{TREE}?recursive=1"
        entries = {api: {"default_branch": "master"},
                   f"{api}/commits/master": {"sha": REVISION, "commit": {"tree": {"sha": TREE}}},
                   tree: {"tree": [{"type": "blob", "path": "other.csl"},
                                   {"type": "blob", "path": "dependent/fixture.csl"}]}}
        with (mock.patch.object(styles, "json_response", side_effect=entries.__getitem__),
              mock.patch.object(pdfmd, "fetch_csl", return_value=(CSL, "")) as fetch):
            self.assertTrue(self.install("csl:fixture")[0])
            fetch.assert_called_once_with(
                f"{styles.GITHUB_RAW}/{styles.CSL_REPOSITORY}/{REVISION}/dependent/fixture.csl")
        name = "fixture"
        document = "---\nreferences:\n- {id: book, type: book, title: A Book}\n"
        output, _ = self.build(document + f"csl: {name}\n---\n\nSee [@book].\n")
        self.assertIn("FIXTURE A Book", " ".join(output.split()))
        (self.root / "csl.csl").write_text(CSL.replace("FIXTURE", "DISCOVERED"), encoding="utf-8")
        for options in ((f"--csl={name}",), ("--csl", name)):
            with self.subTest(options=options):
                output, log = self.build(document + "---\n\nSee [@book].\n", "--verbose", *options)
                [command] = [line for line in log.splitlines() if line.startswith("CMD  ")]
                arguments = shlex.split(command.rsplit("  (cwd=", 1)[0])
                csl_options = [arg for arg in arguments if arg == "--csl" or arg.startswith("--csl=")]
                self.assertEqual(len(csl_options), 1, command)
                self.assertIn("FIXTURE A Book", " ".join(output.split()))
        (self.root / "fixture.csl").write_text(CSL.replace("FIXTURE", "LOCAL"), encoding="utf-8")
        output, _ = self.build(document + "---\n\nSee [@book].\n", f"--csl={name}")
        self.assertIn("LOCAL A Book", " ".join(output.split()))

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_defaults_csl_takes_precedence_over_a_configured_pin(self):
        selector = "https://example.invalid/style"
        with mock.patch.object(pdfmd, "fetch_csl", return_value=(CSL, "")):
            self.assertTrue(self.install(f"csl:{selector}")[0])
        config = self.root / "pdfmd.yaml"
        config.write_text(f"options: {{csl: {selector}}}\n", encoding="utf-8")
        self.environment["PDFMD_CONFIG"] = str(config)
        (self.root / "chosen.csl").write_text(CSL.replace("FIXTURE", "CHOSEN"), encoding="utf-8")
        local = self.root / "explicit style (local).csl"
        local.write_text(CSL.replace("FIXTURE", "LOCAL"), encoding="utf-8")
        defaults = self.root / "defaults.yaml"
        document = "---\nreferences:\n- {id: book, type: book, title: A Book}\n---\n\nSee [@book].\n"
        self.assertIn("FIXTURE A Book", " ".join(self.build(document)[0].split()))
        for settings in ("csl: chosen.csl\n", "metadata: {csl: chosen.csl}\n"):
            with self.subTest(settings=settings):
                defaults.write_text(settings, encoding="utf-8")
                output, _ = self.build(document, "--defaults", defaults.name)
                self.assertIn("CHOSEN A Book", " ".join(output.split()))
                output, _ = self.build(document, f"--defaults={defaults.name}", f"--csl={selector}")
                self.assertIn("FIXTURE A Book", " ".join(output.split()))
                output, _ = self.build(document, "-d", defaults.name, "--csl", local.name, "--citeproc")
                self.assertIn("LOCAL A Book", " ".join(output.split()))
