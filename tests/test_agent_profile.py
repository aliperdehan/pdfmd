"""The opt-in command-line profile and settings that cannot select it."""

from __future__ import annotations

import hashlib
import json
from importlib.util import find_spec
import os
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401
from env_support import can_symlink  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CLI = ROOT / "scripts" / "pdfmd"

WRITER_PROBE = """
import sys
from unittest.mock import patch
sys.path.insert(0, sys.argv.pop(1))
import pdfmd

def convert(*args, **kwargs):
    print("writer reached: " + kwargs["target_format"])
    raise SystemExit(0)

ordinary_which = pdfmd.which

def which(name, *args, **kwargs):
    # The ODT planner checks that a Pandoc program is available before it
    # calls the stand-in writer.
    return sys.executable if name == "pandoc" else ordinary_which(name, *args, **kwargs)

with patch.object(pdfmd, "convert_one", side_effect=convert), \
     patch.object(pdfmd, "which", side_effect=which):
    pdfmd.main()
"""


class AgentProfile(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.config = self.root / "user" / "config.yaml"
        self.config.parent.mkdir()
        self.source = self.root / "article.md"
        self.source.write_text("# A document\n", encoding="utf-8")
        self.env = {**os.environ, "PDFMD_CONFIG": str(self.config), "PDFMD_NO_PROMPT": "1",
                    "PDFMD_NO_SOFFICE": "1", "PDFMD_PROFILE": ""}

    def call(self, *args, env=None, script=None, input=""):
        command = [str(CLI)] if script is None else ["-c", script, str(ROOT)]
        return subprocess.run(
            [sys.executable, *command, *map(str, args)], cwd=self.root,
            env={**self.env, **(env or {})}, input=input, capture_output=True,
            encoding="utf-8", errors="replace", timeout=30,
        )

    def assert_origin(self, done, origin):
        self.assertIn(f"Profile: agent ({origin})", done.stdout, done.stderr)

    def test_each_selection_layer(self):
        self.assert_origin(self.call("--profile", "agent", "--setup", "plain"), "--profile")
        self.assert_origin(self.call("--setup", "plain", env={"PDFMD_PROFILE": "agent"}), "PDFMD_PROFILE")
        self.config.write_text("profile: agent\n", encoding="utf-8")
        self.assert_origin(self.call("--setup", "plain"), "user config")

    def test_precedence_and_explicit_off(self):
        self.config.write_text("profile: unknown\n", encoding="utf-8")
        self.assert_origin(self.call("--setup", "plain", env={"PDFMD_PROFILE": "agent"}), "PDFMD_PROFILE")
        self.assert_origin(self.call("--profile=agent", "--setup", "plain", env={"PDFMD_PROFILE": "unknown"}),
                           "--profile")
        self.config.write_text("profile: agent\n", encoding="utf-8")
        self.assertNotIn("Profile: agent", self.call("--profile", "off", "--setup", "plain",
                                                    env={"PDFMD_PROFILE": "agent"}).stdout)

    def test_unknown_name_is_a_usage_error(self):
        cases = (("--profile", "wrong"), ())
        for args in cases:
            with self.subTest(args=args):
                done = self.call(*args, "--setup", "plain", env={"PDFMD_PROFILE": "wrong"} if not args else None)
                self.assertEqual(done.returncode, 2, done.stderr)
                self.assertIn("Known profiles: agent", done.stderr)
        self.config.write_text("profile: wrong\n", encoding="utf-8")
        self.assertEqual(self.call("--setup", "plain").returncode, 2)

    def test_doctor_names_the_source(self):
        self.assert_origin(self.call("--profile", "agent", "--doctor"), "--profile")

    def test_doctor_reads_the_document_engine_selection_under_the_profile(self):
        # `--doctor DOCUMENT` reports what the document asks for (docs/reference.md, Agent profile) even though
        # a profile build ignores the document's engine. The name is not installed anywhere.
        self.source.write_text("---\npdfmd-options: {pdf-engine: nosuchengine}\n---\nA document\n", encoding="utf-8")
        for args in (("--profile", "agent"), ()):
            with self.subTest(args=args):
                done = self.call(self.source, "--doctor", "--json", *args)
                checks = {check["id"]: check for check in json.loads(done.stdout)["checks"]}
                self.assertIn("pdf-engine-skip:1", checks, done.stdout)
                self.assertIn("nosuchengine", checks["pdf-engine-skip:1"]["message"])
        plain = self.root / "plain.md"
        plain.write_text("A document\n", encoding="utf-8")
        done = self.call(plain, "--doctor", "--json", "--profile", "agent")
        self.assertNotIn("pdf-engine-skip:1", {check["id"] for check in json.loads(done.stdout)["checks"]})

    def test_document_and_folder_cannot_select_profile(self):
        self.source.write_text("---\npdfmd-options: {profile: agent}\n---\nA document\n", encoding="utf-8")
        project = self.root / ".pdfmd"
        project.mkdir()
        (project / "config.yaml").write_text("profile: agent\noptions: {profile: agent}\n", encoding="utf-8")
        done = self.call(self.source, "--doctor")
        self.assertNotIn("Profile: agent", done.stdout)
        warnings = [line for line in done.stderr.splitlines() if "profile-ignored-in-document" in line]
        self.assertEqual(len(warnings), 2, done.stderr)
        self.assertTrue(any(self.source.name in line for line in warnings), warnings)
        self.assertTrue(any("config.yaml" in line for line in warnings), warnings)


    def test_profile_requires_one_named_markdown_file(self):
        qmd = self.source.with_suffix(".qmd")
        rst = self.source.with_suffix(".rst")
        pdf = self.source.with_suffix(".pdf")
        for path in (qmd, rst, pdf):
            path.write_text("Other input", encoding="utf-8")
        for args in ((), (self.root,), (self.source, self.source), (qmd,), (rst,), (pdf,), ("-",),
                     ("-b", self.source), ("--watch", self.source), ("-r", self.source),
                     (self.source, "--from", "rst")):
            with self.subTest(args=args):
                done = self.call("--profile", "agent", *args, "-e", "inkmd")
                self.assertEqual(done.returncode, 2, done.stderr)
                self.assertIn("--profile off", done.stderr)

    def test_pdf_requires_one_explicit_engine(self):
        for args in ((), ("-e",), ("-e", "inkmd", "--engine=inkmd"),
                     ("-e", "inkmd,typst"), ("-e", "native"), ("-e", "tex")):
            with self.subTest(args=args):
                done = self.call("--profile", "agent", self.source, *args)
                self.assertEqual(done.returncode, 2, done.stderr)
                self.assertIn("-e ENGINE", done.stderr)

    def test_document_default_output_does_not_change_the_profile_target(self):
        self.source.write_text("---\npdfmd-options: {default-output: odt}\n---\nText.\n", encoding="utf-8")
        args = ("--profile", "agent", self.source)
        rejected = self.call(*args, script=WRITER_PROBE)
        self.assertEqual(rejected.returncode, 2, rejected.stdout + rejected.stderr)
        self.assertIn("-e ENGINE", rejected.stderr)
        selected = self.call(*args, "-e", "inkmd", script=WRITER_PROBE)
        self.assertEqual(selected.returncode, 0, selected.stdout + selected.stderr)
        self.assertIn("writer reached: pdf", selected.stdout)

    def test_odt_validates_the_number_of_explicit_engines(self):
        args = ("--profile", "agent", self.source, "--to", "odt")
        for engine in (("-e", "pandoc,inkmd"), ("-e", "pandoc", "-e", "pandoc")):
            with self.subTest(engine=engine):
                done = self.call(*args, *engine, script=WRITER_PROBE)
                self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
                self.assertIn("one -e ENGINE", done.stderr)
        selected = self.call(*args, "-e", "pandoc", script=WRITER_PROBE)
        self.assertEqual(selected.returncode, 0, selected.stdout + selected.stderr)
        self.assertIn("writer reached: odt", selected.stdout)

    def test_odt_validates_a_one_target_list_and_an_explicit_pandoc_converter(self):
        for target, converter in (("odt,", ""), ("odt", "pdfmd-options: {converters: {odt: [pandoc]}}\n")):
            self.source.write_text(f"---\n{converter}title: Fixture\n---\n\nText.\n", encoding="utf-8")
            args = ("--profile", "agent", self.source, "--to", target)
            with self.subTest(target=target, converter=converter):
                rejected = self.call(*args, "-e", "pandoc,inkmd", script=WRITER_PROBE)
                self.assertEqual(rejected.returncode, 2, rejected.stdout + rejected.stderr)
                self.assertIn("one -e ENGINE", rejected.stderr)
                selected = self.call(*args, "-e", "pandoc", script=WRITER_PROBE)
                self.assertEqual(selected.returncode, 0, selected.stdout + selected.stderr)
                self.assertIn("writer reached: odt", selected.stdout)

    def test_document_presentation_does_not_change_the_profile_tex_writer(self):
        self.source.write_text("---\npdfmd-options: {presentation: true}\n---\n\nText.\n", encoding="utf-8")
        args = (self.source, "--stop-at", "tex")
        for profile, flags, writer in (("agent", (), "latex"), ("agent", ("-p",), "beamer"), ("off", (), "beamer")):
            with self.subTest(profile=profile, flags=flags):
                done = self.call("--profile", profile, *args, *flags, script=WRITER_PROBE)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertIn(f"writer reached: {writer}", done.stdout)

    def test_explicit_output_checks_derived_picture_paths(self):
        output = self.root / "dest.png"
        for directory, flags in ((self.root / "dest", ()), (self.root, ("--no-page-folder",))):
            with self.subTest(directory=directory.name):
                directory.mkdir(exist_ok=True)
                previous = directory / ("dest-001.png" if flags else "001.png")
                previous.write_bytes(b"previous page")
                args = ("--profile", "agent", self.source, "--to", "png", "-e", "inkmd", "-o", output, *flags)
                done = self.call(*args, script=WRITER_PROBE)
                self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
                self.assertIn(previous.name, done.stderr)
                self.assertIn("--rewrite", done.stderr)
                self.assertEqual(previous.read_bytes(), b"previous page")
                self.assertFalse(output.exists())
                allowed = self.call(*args, "--rewrite", script=WRITER_PROBE)
                self.assertEqual(allowed.returncode, 0, allowed.stdout + allowed.stderr)
                self.assertIn("writer reached: pdf", allowed.stdout)

    @unittest.skipUnless(can_symlink(), "needs symbolic links")
    def test_explicit_picture_output_refuses_a_linked_page_folder(self):
        elsewhere = self.root / "elsewhere"
        elsewhere.mkdir()
        (self.root / "dest").symlink_to(elsewhere, target_is_directory=True)
        args = ("--profile", "agent", self.source, "--to", "png", "-e", "inkmd", "-o", self.root / "dest.png")
        for flags in ((), ("--rewrite",)):
            with self.subTest(flags=flags):
                done = self.call(*args, *flags, script=WRITER_PROBE)
                self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
                self.assertIn("linked picture page folder", done.stderr)
                self.assertEqual(list(elsewhere.iterdir()), [])

    def test_explicit_picture_output_preserves_a_page_created_during_rendering(self):
        output = self.root / "dest.png"
        script = """
import sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, sys.argv.pop(1))
import pdfmd
from pdfmd_crop import CropError, images

def convert(source, *args, export, **kwargs):
    target = Path(sys.argv[sys.argv.index("-o") + 1])

    def draw(pdf, draft, *args):
        target.write_bytes(b"other writer")
        draft.write_bytes(b"rendered")

    with patch.object(images, "_pages", return_value=1), patch.object(images.rendering, "png", side_effect=draw):
        try:
            export.finish(source, target, source, [])
        except CropError as error:
            print(error, file=sys.stderr)
            raise SystemExit(1)
        raise SystemExit(0)

with patch.object(pdfmd, "convert_one", side_effect=convert):
    pdfmd.main()
"""
        args = ("--profile", "agent", self.source, "--to", "png", "-e", "inkmd", "-o", output)
        done = self.call(*args, script=script)
        self.assertEqual(output.read_bytes(), b"other writer")
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn("already exists", done.stderr)
        allowed = self.call(*args, "--rewrite", script=script)
        self.assertEqual(allowed.returncode, 0, allowed.stdout + allowed.stderr)
        self.assertEqual(output.read_bytes(), b"rendered")

    def test_streaming_requires_a_path_before_discovering_or_reading_input(self):
        for flags in (("--view", "--no-pager"), ("-o", "-", "-e", "inkmd")):
            for paths in ((), ("-",), (self.root,), (self.source.stem,), (self.source, self.source)):
                with self.subTest(flags=flags, paths=paths):
                    done = self.call("--profile", "agent", *flags, *paths, input="stdin text")
                    self.assertEqual(done.returncode, 2, done.stderr)
                    self.assertIn("name one Markdown file by its path", done.stderr)
                    self.assertEqual(done.stdout, "")
        done = self.call("--profile", "agent", self.source, "-o", "-", "-e", "inkmd")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(done.stdout.startswith("%PDF-"))

    def test_existing_pdf_export_checks_the_input_before_dispatch(self):
        source = self.source.with_suffix(".pdf")
        source.write_bytes(b"invalid PDF")
        for flags in (("--crop",), ("--to", "png"), ("-o", "-")):
            with self.subTest(flags=flags):
                done = self.call("--profile", "agent", source, *flags)
                self.assertEqual(done.returncode, 2, done.stderr)
                self.assertIn("name one Markdown file by its path", done.stderr)

    @unittest.skipUnless(can_symlink(), "needs symbolic links")
    def test_build_log_refuses_a_cache_link_outside_its_parent(self):
        outside = tempfile.TemporaryDirectory(prefix="pdfmd-external-record-")
        self.addCleanup(outside.cleanup)
        external = Path(outside.name)
        cache = self.root / ".cache" / "pdfmd"
        cache.parent.mkdir()
        cache.symlink_to(external, target_is_directory=True)
        name = hashlib.sha1(os.fsencode(os.path.normcase(self.source.name))).hexdigest()
        folder = external / "builds" / f"@{name}"
        folder.mkdir(parents=True)
        sentinel = folder / "20000101-000000-ok.log"
        sentinel.write_text("old external log", encoding="utf-8")
        self.source.write_text("---\npdfmd-options: {build-log-keep: 1}\n---\n\nText.\n", encoding="utf-8")
        args = ("--profile", "agent", self.source, "-e", "inkmd", "--build-log", "on", "--cache-location", "document")
        done = self.call(*args, "--json")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertTrue(sentinel.is_file(), "the external log was pruned")
        self.assertEqual(sentinel.read_text(encoding="utf-8"), "old external log")
        self.assertEqual(list(folder.iterdir()), [sentinel])
        self.assertFalse((external / "CACHEDIR.TAG").exists())
        result = json.loads(done.stdout)
        self.assertIsNone(result["record"])
        self.assertIn("build-log-cache-path", {entry["id"] for entry in result["warnings"]})
        self.assertIn("--cache-location", done.stderr)

    def test_failed_build_cleans_only_its_profile_scratch_tree(self):
        temporary = self.root / "temp"
        temporary.mkdir()
        sibling = temporary / "pdfmd-agent-other"
        sibling.mkdir()
        sentinel = sibling / "sentinel"
        sentinel.write_text("keep", encoding="utf-8")
        script = """
import os
import sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, sys.argv.pop(1))
import pdfmd

def fail(*args, **kwargs):
    scratch = Path(os.environ["XDG_CACHE_HOME"]).parent
    (scratch / "probe").write_text("this belongs to the failed build", encoding="utf-8")
    print("scratch=" + str(scratch))
    raise SystemExit(1)

with patch.object(pdfmd, "convert_one", side_effect=fail):
    pdfmd.main()
"""
        done = self.call("--profile", "agent", self.source, "-e", "inkmd", script=script,
                         env={"TMPDIR": str(temporary), "TMP": str(temporary), "TEMP": str(temporary)})
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        scratch, = [Path(line.split("=", 1)[1]) for line in done.stdout.splitlines() if line.startswith("scratch=")]
        self.assertEqual(scratch.parent.resolve(), temporary.resolve())
        self.assertFalse(scratch.exists())
        self.assertEqual(sentinel.read_text(encoding="utf-8"), "keep")

    def test_stream_keeps_degraded_output_and_its_exit_status(self):
        script = """
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0, sys.argv.pop(1))
status = int(sys.argv.pop(1))
import pdfmd
import pdfmd_view

def run(command, **kwargs):
    Path(command[command.index("-o") + 1]).write_bytes(b"%PDF-1.4 stand-in")
    return subprocess.CompletedProcess(command, status, "CHILD CHATTER", "")

with patch.object(pdfmd_view, "subprocess", SimpleNamespace(run=run, DEVNULL=subprocess.DEVNULL)):
    pdfmd.main()
"""
        for status in (3, 1, 0):
            with self.subTest(status=status):
                done = self.call(status, "--profile", "agent", self.source, "-o", "-", "-e", "inkmd",
                                 "--exit-degraded", script=script)
                self.assertEqual(done.returncode, status, done.stderr)
                self.assertEqual(done.stdout, "%PDF-1.4 stand-in" if status != 1 else "")
                self.assertEqual("CHILD CHATTER" in done.stderr, status == 1)

    def test_explicit_output_requires_rewrite(self):
        output = self.root / "dest.pdf"
        output.write_bytes(b"old output")
        self.source.write_text("---\npdfmd-options: {rewrite: true}\n---\nText\n", encoding="utf-8")
        args = ("--profile", "agent", self.source, "-e", "inkmd", "-o", output)
        for flags in ((), ("--no-rewrite",)):
            done = self.call(*args, *flags)
            self.assertEqual(done.returncode, 2, done.stderr)
            self.assertIn("--rewrite", done.stderr)
            self.assertEqual(output.read_bytes(), b"old output")
        done = self.call(*args, "--rewrite")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(output.read_bytes().startswith(b"%PDF"))

    def test_failed_engine_selection_keeps_the_public_output(self):
        output = self.root / "dest.pdf"
        output.write_bytes(b"old output")
        done = self.call("--profile", "agent", self.source, "-e", "no-such-pdfmd-engine",
                         "--rewrite", "-o", output)
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertIn("is out of date: this build failed", done.stderr)
        self.assertEqual(output.read_bytes(), b"old output")
        self.assertNotIn("OK    article.md >", done.stdout)



    @unittest.skipUnless(shutil.which("pandoc"), "Pandoc is needed to reach the PDF engine")
    def test_failed_engine_does_not_try_the_document_chain(self):
        self.source.write_text("---\npdf-engine: lualatex,typst\n---\nText\n", encoding="utf-8")
        script = '''
import subprocess
import sys
from unittest.mock import patch
sys.path.insert(0, sys.argv.pop(1))
import pdfmd
import pdfmd_build

def render(command, engine, *args, **kwargs):
    return subprocess.run([sys.executable, "-c",
                           "import sys; print('engine tried: ' + sys.argv[1], file=sys.stderr); sys.exit(1)",
                           engine], capture_output=True, text=True)

with patch.object(pdfmd, "engine_executable", return_value=sys.executable), \
     patch.object(pdfmd_build, "run_engine_command", side_effect=render):
    pdfmd.main()
'''
        done = self.call("--profile", "agent", self.source, "-e", "lualatex", "--engine-fallback", "on",
                         "--json", "--no-auto", "mainfont", "unicode", "texpackages", script=script)
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertIn("engine tried: lualatex", done.stderr)
        self.assertNotIn("engine tried: typst", done.stderr)
        self.assertEqual(json.loads(done.stdout)["fallbacks"], [])

    @unittest.skipUnless(shutil.which("pandoc"), "Pandoc is needed for HTML output")
    def test_isolation_keeps_only_named_settings_and_engine_free_output(self):
        project = self.root / ".pdfmd"
        project.mkdir()
        self.config.write_text("options: {ok-delimiter: MACHINE}\n", encoding="utf-8")
        (project / "config.yaml").write_text("options: {path-style: full}\n", encoding="utf-8")
        (project / "metadata.yaml").write_text("title: Folder title\n", encoding="utf-8")
        (self.root / "metadata.yaml").write_text("title: Discovered title\n", encoding="utf-8")
        explicit = self.root / "named.yaml"
        explicit.write_text("title: Explicit title\n", encoding="utf-8")
        defaults = self.root / "settings.yml"
        defaults.write_text("metadata: {author: Defaults author}\n", encoding="utf-8")
        output = self.root / "dest.html"
        base = (self.source, "-o", output, "--standalone")
        standard = self.call(*base)
        self.assertEqual(standard.returncode, 0, standard.stderr)
        self.assertIn("MACHINE", standard.stdout)
        self.assertIn("Discovered title", output.read_text(encoding="utf-8"))
        isolated = self.call("--profile", "agent", *base, "--rewrite", "-y", explicit, "--defaults", defaults)
        self.assertEqual(isolated.returncode, 0, isolated.stderr)
        self.assertNotIn("MACHINE", isolated.stdout)
        rendered = output.read_text(encoding="utf-8")
        self.assertIn("Explicit title", rendered)
        self.assertIn("Defaults author", rendered)
        self.assertNotIn("Folder title", rendered)
        isolated = self.call("--profile", "agent", *base, "--rewrite")
        self.assertEqual(isolated.returncode, 0, isolated.stderr)
        rendered = output.read_text(encoding="utf-8")
        self.assertNotIn("Discovered title", rendered)
        self.assertNotIn("Folder title", rendered)

    def test_explicit_diagnostic_destinations(self):
        self.source.write_text("---\npdfmd-options: {history: {store: file}, build-log: on, log: implicit.log}\n---\nText\n",
                               encoding="utf-8")
        cache = self.root / "cache"
        env = {"XDG_CACHE_HOME": str(cache), "LOCALAPPDATA": str(cache), "PDFMD_BUILD_LOG": "on"}
        base = ("--profile", "agent", self.source, "-e", "inkmd")
        builds = cache / "pdfmd" / "builds"
        done = self.call(*base, env=env)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse(builds.exists())
        self.assertFalse((self.root / "implicit.log").exists())
        self.assertFalse(self.source.with_suffix(".hst").exists())
        self.assertNotIn("BUILD NOTES", self.source.read_text(encoding="utf-8"))
        log = self.root / "diagnostics.log"
        unnamed = self.call(*base, "--build-log", "on", env=env)
        self.assertEqual(unnamed.returncode, 2, unnamed.stderr)
        self.assertIn("--cache-location", unnamed.stderr)
        done = self.call(*base, "--log", log, "--json", "--build-log", "on", "--cache-location", "global", env=env)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(builds.is_dir())
        self.assertIn("OK", log.read_text(encoding="utf-8"))
        self.assertIsNotNone(json.loads(done.stdout)["record"])
        done = self.call(*base, "--json", "--build-log", "on", "--cache-location", "document", env=env)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue((self.root / ".cache" / "pdfmd" / "builds").is_dir())

    @unittest.skipUnless(find_spec("pypdf"), "pypdf is needed to inspect PDF Info")
    def test_profile_does_not_stamp_pdf_info(self):
        from pypdf import PdfReader

        output = self.source.with_suffix(".pdf")
        done = self.call("--profile", "agent", self.source, "-e", "inkmd", "--stamp-pdf-metadata", "-o", output)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("/PdfmdVersions", PdfReader(output).metadata or {})
        self.assertNotIn("/PdfmdBuildDate", PdfReader(output).metadata or {})

    @unittest.skipUnless(shutil.which("pandoc"), "Pandoc is needed for separate writers")
    def test_separate_writers_keep_the_profile_and_named_record_destination(self):
        config, cache, output = (self.root / kind for kind in ("config", "cache", "output"))
        user = config / "pdfmd" / "config.yaml"
        user.parent.mkdir(parents=True)
        user.write_text("profile: agent\n", encoding="utf-8")
        output.mkdir()
        self.source.write_text("---\npdfmd-options: {stamp: true}\n---\nText.\n", encoding="utf-8")
        done = self.call(self.source, "--to", "html,docx", "-o", output, "--build-log", "on",
                         "--cache-location", "global",
                         env={"PDFMD_CONFIG": "", "XDG_CONFIG_HOME": str(config), "APPDATA": str(config),
                              "XDG_CACHE_HOME": str(cache), "LOCALAPPDATA": str(cache)})
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(sorted(path.suffix for path in output.iterdir()), [".docx", ".html"])
        self.assertTrue(list((cache / "pdfmd" / "builds").rglob("*.log")))
        self.assertNotIn("BUILD NOTES", self.source.read_text(encoding="utf-8"))

    @unittest.skipUnless(shutil.which("pandoc"), "Pandoc is needed for reusable LaTeX exports")
    def test_latex_export_requires_a_location_for_reusable_assets(self):
        cache = self.root / "cache"
        bibliography = self.root / "refs_%2024.bib"
        bibliography.write_text("@book{book, title={Percent Path Book}, year={2024}}\n", encoding="utf-8")
        self.source.write_text(f"---\nbibliography: {bibliography.name}\n"
                               "pdfmd-options: {citation-engine: natbib}\n---\n\n[@book]\n", encoding="utf-8")
        output = self.source.with_suffix(".tex")
        args = ("--profile", "agent", self.source, "-o", output, "--standalone")
        env = {"XDG_CACHE_HOME": str(cache), "LOCALAPPDATA": str(cache)}
        refused = self.call(*args, env=env)
        self.assertEqual(refused.returncode, 2, refused.stderr)
        self.assertIn("--cache-location", refused.stderr)
        self.assertFalse(output.exists())
        for location, root in (("global", cache), ("document", self.root / ".cache")):
            with self.subTest(location=location):
                done = self.call(*args, "--cache-location", location, "--rewrite", env=env)
                self.assertEqual(done.returncode, 0, done.stderr)
                alias, = root.rglob("*.bib")
                self.assertEqual(alias.read_bytes(), bibliography.read_bytes())
                self.assertIn(alias.resolve().as_posix(), output.read_text(encoding="utf-8"))

    def test_profile_build_and_doctor_leave_persistent_state_untouched(self):
        config, cache, data, tex = (self.root / kind for kind in ("config", "cache", "data", "tex"))
        for directory in (config, cache, data, tex):
            directory.mkdir()
            (directory / "existing").write_text("keep", encoding="utf-8")
        env = {"XDG_CONFIG_HOME": str(config), "APPDATA": str(config),
               "XDG_CACHE_HOME": str(cache), "LOCALAPPDATA": str(cache),
               "XDG_DATA_HOME": str(data), "TEXMFVAR": str(tex), "PDFMD_NO_PROMPT": ""}
        self.source.write_text("---\npdfmd-options: {cache: {location: document}}\n---\nText.\n",
                               encoding="utf-8")
        script = """
import os
import sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, sys.argv.pop(1))
import pdfmd
from pdfmd_kits.kitfile import load_kit

source = Path("article.md")
manifest = Path(".kit")
manifest.write_text("kit-format: 2\\nkind: engine\\nname: fixture\\n"
                    "engine: {program: absent-fixture, command: ['{in}', '{out}'], takes: [docx], gives: [pdf], rank: 0}\\n",
                    encoding="utf-8")
kit = load_kit(manifest)
original = pdfmd.convert_one

def build(*args, **kwargs):
    with patch.object(pdfmd, "pandoc_version", return_value=(3, 1, 2)):
        pdfmd.warn_old_pandoc()
    cache = pdfmd.document_cache_root(source, [])
    cache.mkdir(parents=True, exist_ok=True)
    (cache / "fixture").write_text("cache", encoding="utf-8")
    (Path(os.environ["TEXMFVAR"]) / "fixture").write_text("tool cache", encoding="utf-8")
    return original(*args, **kwargs)

with patch.object(pdfmd, "registered_cards", return_value={"fixture": kit}), \
     patch.object(pdfmd, "convert_one", side_effect=build), \
     patch("pdfmd_kits.engine.find_program", return_value=None):
    pdfmd.main()
"""
        for args in ((self.source, "-e", "inkmd"), ("--doctor",)):
            with self.subTest(args=args):
                done = self.call("--profile", "agent", *args, env=env, script=script)
                self.assertEqual(done.returncode, 0, done.stderr)
                for directory in (config, cache, data, tex):
                    self.assertEqual([path.name for path in directory.iterdir()], ["existing"])
                    self.assertEqual((directory / "existing").read_text(encoding="utf-8"), "keep")
                self.assertFalse((self.root / ".cache").exists())

    def test_config_off_disables_first_run_notice_markers(self):
        script = """
import sys
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0, sys.argv.pop(1))
import pdfmd
from pdfmd_kits.engine import first_card_notice

with patch.object(pdfmd, "pandoc_version", return_value=(3, 1, 2)):
    pdfmd.warn_old_pandoc()
    print(first_card_notice(SimpleNamespace(name="fixture")))
"""
        config = self.root / "state"
        done = self.call(env={"PDFMD_CONFIG": "off", "PDFMD_NO_PROMPT": "",
                              "XDG_CONFIG_HOME": str(config), "APPDATA": str(config)}, script=script)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.strip(), "False")
        self.assertFalse(config.exists())

    @unittest.skipUnless(shutil.which("pandoc"), "Pandoc is needed for HTML output")
    def test_project_tool_pins_are_ignored_even_with_permission(self):
        pin = json.dumps(sys.executable)
        self.source.write_text(f"---\npdfmd-options: {{pandoc-path: {pin}}}\n---\nText.\n", encoding="utf-8")
        metadata = self.root / "named.yaml"
        metadata.write_text("pdfmd-options: {typst-path: bogus-typst}\n", encoding="utf-8")
        for permission in ((), ("--allow-document-limits", "tool-paths")):
            with self.subTest(permission=permission):
                done = self.call("--profile", "agent", self.source, "-t", "html", "-y", metadata, *permission)
                self.assertEqual(done.returncode, 0, done.stderr)
                for key in ("pandoc-path", "typst-path"):
                    self.assertIn(key + " is ignored under the agent profile", done.stderr)
                self.assertIn("Text.", self.source.with_suffix(".html").read_text(encoding="utf-8"))
        done = self.call("--profile", "agent", self.source, "-t", "html", "--pandoc-path", shutil.which("pandoc"))
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_limit_permissions_do_not_raise_profile_ceilings(self):
        self.source.write_text("---\npdfmd-options: {build-log-keep: 100, build-log-max-size: 999, "
                               "shrink-timeout: -1, diagram-timeout: 4}\n---\nText.\n", encoding="utf-8")
        script = """
import sys
from unittest.mock import patch
sys.path.insert(0, sys.argv.pop(1))
import pdfmd
from pdfmd_config.limits import resolve, timeout_rank

def doctor(**kwargs):
    document = kwargs['document']
    metadata = kwargs['metadata_files']
    print(tuple(resolve(document, metadata, name, default, int, rank=rank)
                for name, default, rank in [
                    ('build-log-keep', 5, int), ('build-log-max-size', 512, int),
                    ('shrink-timeout', 30, timeout_rank), ('diagram-timeout', 120, timeout_rank)]))
    return True

with patch.object(pdfmd, "doctor_report", side_effect=doctor):
    pdfmd.main()
"""
        for permission in ((), ("--allow-document-limits", "build-log-keep,build-log-max-size,shrink-timeout")):
            with self.subTest(permission=permission):
                done = self.call("--profile", "agent", self.source, "--doctor", *permission, script=script)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertIn("(5, 512, 30, 4)", done.stdout)
                for key in ("build-log-keep", "build-log-max-size", "shrink-timeout"):
                    self.assertIn(key + " cannot exceed", done.stderr)


    @unittest.skipUnless(shutil.which("pandoc"), "Pandoc is needed for defaults files")
    def test_defaults_cannot_add_input_files(self):
        extra = self.root / "second.md"
        extra.write_text("Extra input\n", encoding="utf-8")
        defaults = self.root / "settings.yml"
        defaults.write_text("input-files: [second.md]\n", encoding="utf-8")
        done = self.call("--profile", "agent", self.source, "--to", "html", "--defaults", defaults)
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn("sets input-files", done.stderr)
        self.assertFalse(self.source.with_suffix(".html").exists())

    @unittest.skipUnless(shutil.which("pandoc"), "Pandoc is needed for defaults files")
    def test_profile_defaults_stay_inside_the_invocation_folder(self):
        project = self.root / "project"
        project.mkdir()
        outside = self.root / "outside.yaml"
        outside.write_text("metadata: {pagetitle: Outside}\n", encoding="utf-8")
        cases = [outside, "../outside.yaml"]
        linked = project / "linked.yaml"
        try:
            linked.symlink_to(outside)
        except (OSError, NotImplementedError):
            pass
        else:
            cases.append(linked)
        base = project / "base.yaml"
        base.write_text("defaults: ../outside.yaml\n", encoding="utf-8")
        cases.append(base)
        env = {**self.env, "PDFMD_NO_PROMPT": "1"}
        for defaults in cases:
            with self.subTest(defaults=defaults):
                done = subprocess.run(
                    [sys.executable, str(CLI), "--profile", "agent", str(self.source), "-t", "html",
                     "--defaults", str(defaults)], cwd=project, env=env, input="", capture_output=True,
                    encoding="utf-8", timeout=30,
                )
                self.assertEqual(done.returncode, 2, done.stderr)
                self.assertIn("outside the invocation folder", done.stderr)
        self.assertFalse(self.source.with_suffix(".html").exists())

    @unittest.skipUnless(shutil.which("pandoc"), "Pandoc is needed for defaults files")
    def test_profile_bounds_each_named_and_nested_defaults_file(self):
        nested = self.root / "nested.yaml"
        nested.write_text("#" + "a" * (1024 * 1024) + "\nmetadata: {pagetitle: Nested}\n", encoding="utf-8")
        base = self.root / "base.yaml"
        base.write_text("defaults: nested\n", encoding="utf-8")
        for defaults in (base, nested):
            with self.subTest(defaults=defaults):
                done = self.call("--profile", "agent", self.source, "-t", "html", "--defaults", defaults)
                self.assertEqual(done.returncode, 2, done.stderr)
                self.assertIn("exceeds 1024 KiB", done.stderr)
                self.assertIn(nested.name, done.stderr)
                self.assertIn("set by the built-in agent profile", done.stderr)
                self.assertIn("--agent-defaults-max-kib", done.stderr)
        nested.write_text("metadata: {pagetitle: Nested}\n#" + "é" * 620 + "\n", encoding="utf-8")
        args = ("--profile", "agent", self.source, "-t", "html", "--standalone", "--defaults", base,
                "--agent-defaults-max-kib")
        refused = self.call(*args, 1)
        self.assertEqual(refused.returncode, 2, refused.stderr)
        self.assertIn("exceeds 1 KiB", refused.stderr)
        self.assertIn("set by --agent-defaults-max-kib on the command line", refused.stderr)
        self.assertIn("--profile off", refused.stderr)
        accepted = self.call(*args, 2)
        self.assertEqual(accepted.returncode, 0, accepted.stderr)
        self.assertIn("<title>Nested</title>", self.source.with_suffix(".html").read_text(encoding="utf-8"))

    @unittest.skipUnless(shutil.which("pandoc"), "Pandoc is needed for defaults files")
    def test_profile_refuses_defaults_paths_that_pandoc_versions_resolve_differently(self):
        plain = self.root / "common"
        plain.write_text("metadata: {pagetitle: Extensionless}\n", encoding="utf-8")
        suffixed = plain.with_suffix(".yaml")
        suffixed.write_text("metadata: {pagetitle: YAML}\n", encoding="utf-8")
        nested = self.root / "base.yaml"
        common = ("--profile", "agent", self.source, "-t", "html", "--standalone", "--defaults")
        for inherited in ("common", "${.}/common.yaml"):
            with self.subTest(inherited=inherited):
                nested.write_text(f"defaults: {inherited}\n", encoding="utf-8")
                done = self.call(*common, nested)
                self.assertEqual(done.returncode, 2, done.stderr)
                self.assertIn("defaults", done.stderr)
        refused = self.call(*common, plain)
        self.assertEqual(refused.returncode, 2, refused.stderr)
        accepted = self.call(*common, suffixed)
        self.assertEqual(accepted.returncode, 0, accepted.stderr)
        self.assertIn("<title>YAML</title>", self.source.with_suffix(".html").read_text(encoding="utf-8"))

    @unittest.skipUnless(shutil.which("pandoc"), "Pandoc is needed for defaults and metadata files")
    def test_profile_warning_requires_a_known_profile_name(self):
        metadata = self.root / "named.yaml"
        metadata.write_text("profile: conference\n", encoding="utf-8")
        defaults = self.root / "settings.yaml"
        for value in ("conference", "AgEnT"):
            with self.subTest(value=value):
                defaults.write_text(f"metadata: {{profile: {value}}}\n", encoding="utf-8")
                done = self.call("--profile", "agent", self.source, "-t", "html", "--defaults", defaults,
                                 "-y", metadata)
                self.assertEqual(done.returncode, 0, done.stderr)
                warnings = [line for line in done.stderr.splitlines() if "profile-ignored-in-document" in line]
                self.assertEqual(len(warnings), 1 if value == "AgEnT" else 0, warnings)
                if warnings:
                    self.assertIn(defaults.name, warnings[0])

    @unittest.skipUnless(shutil.which("pandoc"), "Pandoc is needed for bridge intermediates")
    def test_profile_requires_one_correct_engine_for_the_office_and_ebook_bridges(self):
        script = """
import subprocess
import sys
from contextlib import ExitStack
from unittest.mock import patch
sys.path.insert(0, sys.argv.pop(1))
import pdfmd

def write(source, output, *_):
    assert source.is_file() and source.stat().st_size
    output.write_text(source.suffix, encoding="utf-8")

def office(*args):
    write(*args)
    return True, ""

def ebook(*args):
    write(*args)
    return subprocess.CompletedProcess([], 0, "", "")

with ExitStack() as stack:
    stack.enter_context(patch.object(pdfmd, "resolve_soffice", return_value=sys.executable))
    stack.enter_context(patch.object(pdfmd, "resolve_calibre", return_value=sys.executable))
    stack.enter_context(patch.object(pdfmd, "run_soffice_convert", side_effect=office))
    stack.enter_context(patch.object(pdfmd, "run_calibre_convert", side_effect=ebook))
    pdfmd.main()
"""
        for target, engine, intermediate in (("doc", "soffice", ".docx"), ("azw3", "calibre", ".epub")):
            output = self.source.with_suffix("." + target)
            args = ("--profile", "agent", self.source, "-o", output)
            with self.subTest(target=target):
                named = ("--converter", f"{target}={engine}")
                chain = ("--converter", f"{target}={engine},pandoc")
                for flags in ((), ("-e", "inkmd"), ("-e", f"{engine},inkmd"), ("-e", engine, "-e", engine),
                              named, (*named, "-e", "inkmd"), (*chain, "-e", engine)):
                    done = self.call(*args, *flags, script=script)
                    self.assertEqual(done.returncode, 2, done.stderr)
                    self.assertIn("--profile off", done.stderr)
                    self.assertFalse(output.exists())
                done = self.call(*args, "-e", engine, script=script)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(output.read_text(encoding="utf-8"), intermediate)
                done = self.call(*args, *named, "-e", engine, "--rewrite", script=script)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(output.read_text(encoding="utf-8"), intermediate)
                self.assertNotIn("--engine is ignored", done.stderr)

        args = ("--profile", "agent", self.source, "-t", "odt")
        implicit = self.call(*args, script=script)
        self.assertEqual(implicit.returncode, 2, implicit.stderr)
        self.assertIn("-e pandoc or -e soffice", implicit.stderr)
        direct = self.call(*args, "-e", "pandoc", script=script)
        self.assertEqual(direct.returncode, 0, direct.stderr)
        self.assertTrue(self.source.with_suffix(".odt").read_bytes().startswith(b"PK"))
        bridge = self.call(*args, "-e", "soffice", script=script)
        self.assertEqual(bridge.returncode, 0, bridge.stderr)
        self.assertEqual(self.source.with_suffix(".odt").read_text(encoding="utf-8"), ".docx")


DEGRADED_ENGINE = """
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch
from contextlib import ExitStack
sys.path.insert(0, sys.argv.pop(1))
mode = sys.argv.pop(1)
import pdfmd
import pdfmd_build
from pdfmd_base import result_event
from pdfmd_unicode import fonts_choice

def render(command, engine, output, *args, **kwargs):
    if mode == "fail" or mode == "fallback" and engine == "lualatex":
        return subprocess.run([sys.executable, "-c",
                               "import sys; print('stand-in engine failed', file=sys.stderr); sys.exit(1)"],
                               capture_output=True, text=True)
    if mode == "font":
        fonts_choice.preferred_font()
    if mode == "other":
        result_event("degrade", "feature-lost", "stand-in dropped a feature")
    Path(output).write_bytes(b"%PDF-1.4 stand-in")
    return subprocess.CompletedProcess(command, 0, "", "")

def executable(name):
    return None if mode == "missing" and name == "lualatex" else sys.executable

with ExitStack() as stack:
    stack.enter_context(patch.object(pdfmd, "engine_executable", side_effect=executable))
    stack.enter_context(patch.object(pdfmd_build.pdfmd_install, "typst_too_old", return_value=None))
    stack.enter_context(patch.object(pdfmd_build, "run_engine_command", side_effect=render))
    stack.enter_context(patch.object(fonts_choice, "font_missing", side_effect=lambda name: name == pdfmd.PREFERRED_FONT))
    pdfmd.main()
"""


@unittest.skipUnless(shutil.which("pandoc"), "Pandoc is needed to reach the PDF engine")
class ExitDegraded(unittest.TestCase):
    setUp = AgentProfile.setUp
    call = AgentProfile.call

    def build(self, mode, *args, engine="typst"):
        return self.call(mode, self.source, "-e", engine, "--engine-fallback", "on", "--build-log", "off",
                         "--no-shrink", "--no-stamp-pdf-metadata", "--no-auto", "mainfont", "unicode", "texpackages",
                         *args, script=DEGRADED_ENGINE)

    def test_engine_fallback_is_opt_in(self):
        for mode in ("fallback", "missing"):
            with self.subTest(mode=mode):
                engine = "lualatex,typst"
                self.assertEqual(self.build(mode, engine=engine).returncode, 0)
                done = self.build(mode, "--exit-degraded", "--json", engine=engine)
                self.assertEqual(done.returncode, 3, done.stderr)
                result = json.loads(done.stdout)
                self.assertEqual(result["status"], "degraded")
                self.assertIsNone(result["error"])
                self.assertEqual(result["engine"]["used"], "typst")

    def test_font_substitution_and_document_key(self):
        self.source.write_text("---\npdfmd-options: {exit-degraded: true}\n---\nText\n", encoding="utf-8")
        done = self.build("font")
        self.assertEqual(done.returncode, 3, done.stderr)
        self.assertIn("OK", done.stdout)
        self.assertEqual(self.build("font", "--no-exit-degraded").returncode, 0)
        self.assertEqual(self.build("font", "--strict").returncode, 1)
        self.assertEqual(self.build("fail").returncode, 1)
        self.assertEqual(self.build("other").returncode, 0)

    def test_profile_does_not_opt_in(self):
        standard = self.build("font", "--profile", "agent")
        self.assertEqual(standard.returncode, 0, standard.stderr)
        enabled = self.build("font", "--profile", "agent", "--exit-degraded")
        self.assertEqual(enabled.returncode, 3, enabled.stderr)
