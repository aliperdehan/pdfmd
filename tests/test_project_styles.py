"""Project templates, citation styles and style sheets through the checkout."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401
from env_support import can_symlink  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PANDOC = shutil.which("pandoc")


@unittest.skipUnless(can_symlink(), "needs symbolic links")
class TemplatePathPolicy(unittest.TestCase):
    def setUp(self):
        import pdfmd

        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name).resolve()
        self.project = self.root / "Project"
        self.project.mkdir()
        self.document = self.project / "sample.md"
        self.document.touch()
        self.policy = pdfmd.load_package("pdfmd_config.project_styles")
        setting = mock.patch.object(self.policy, "user_option", return_value="refuse")
        setting.start()
        self.addCleanup(setting.stop)

    def assert_refused(self, path):
        with self.assertRaisesRegex(SystemExit, "project-template-symlink: allow"):
            self.policy.template_path_allowed(self.document, path, explicit=True)

    def test_missing_target_and_loop_fail_closed(self):
        loop = self.project / "loop.html"
        loop.symlink_to(loop.name)
        dangling = self.project / "dangling.html"
        dangling.symlink_to("missing.html")
        for path in (loop, dangling):
            with self.subTest(path=path.name):
                self.assert_refused(path)

    @unittest.skipIf(not hasattr(os, "geteuid") or os.geteuid() == 0, "root can traverse a denied folder")
    def test_denied_directory_fails_closed(self):
        denied = self.project / "denied"
        denied.mkdir()
        candidate = denied / "chosen.html"
        candidate.touch()
        denied.chmod(0)
        self.addCleanup(denied.chmod, 0o700)
        self.assert_refused(candidate)

    def test_parent_steps_keep_project_alias_in_ancestry(self):
        elsewhere = self.root / "elsewhere"
        elsewhere.mkdir()
        template = elsewhere / "outside.html"
        template.touch()
        alias = self.root / "alias"
        alias.symlink_to(self.project, target_is_directory=True)
        self.assert_refused(alias / ".." / "elsewhere" / template.name)

    def test_case_alias_still_enters_the_project(self):
        alias = self.project.with_name(self.project.name.lower())
        if not alias.exists():
            self.skipTest("test volume is case-sensitive")
        template = self.root / "outside.html"
        template.touch()
        link = self.project / "chosen.html"
        link.symlink_to(template)
        self.assert_refused(alias / link.name)

    def test_typst_loader_checks_local_template_path(self):
        import pdfmd
        from pdfmd_lua import typst

        external = self.root / "outside.typst"
        external.write_text("Outside.\n$body$\n", encoding="utf-8")
        link = self.project / "chosen.typst"
        link.symlink_to(external)
        with mock.patch.object(typst, "heading_args", return_value=[]), \
                self.assertRaisesRegex(SystemExit, "project-template-symlink: allow"):
            pdfmd.typst_filter_args("typst", ["pandoc", "--template", link.name], self.project,
                                    document=self.document)

    def test_unreadable_partial_does_not_skip_a_later_refused_link(self):
        template = self.project / "sample.html5"
        template.write_text("$broken.html5()$\n$shared.html5()$\n$body$\n", encoding="utf-8")
        (self.project / "broken.html5").write_bytes(b"\xff")
        outside = self.root / "outside.html5"
        outside.write_text("Shared partial.\n", encoding="utf-8")
        (self.project / "shared.html5").symlink_to(outside)
        with self.assertRaisesRegex(SystemExit, r"shared\.html5: template symlink leaves the project"):
            self.policy.template_args(self.document, [], "html", self.project / "out.html",
                                      ["--template", template.name], self.project, None, False)

    def test_deep_partial_chain_does_not_skip_a_later_refused_link(self):
        template = self.project / "sample.html5"
        template.write_text("$partial0.html5()$\n$shared.html5()$\n$body$\n", encoding="utf-8")
        depth = sys.getrecursionlimit()
        for index in range(depth):
            child = f"$partial{index + 1}.html5()$\n" if index + 1 < depth else "End.\n"
            (self.project / f"partial{index}.html5").write_text(child, encoding="utf-8")
        outside = self.root / "outside.html5"
        outside.write_text("Shared partial.\n", encoding="utf-8")
        (self.project / "shared.html5").symlink_to(outside)
        with mock.patch.object(self.policy, "template_path_allowed", wraps=self.policy.template_path_allowed) as check, \
                self.assertRaisesRegex(SystemExit, r"shared\.html5: template symlink leaves the project"):
            self.policy.template_args(self.document, [], "html", self.project / "out.html",
                                      ["--template", template.name], self.project, None, False)
        check.assert_any_call(self.document, self.project / f"partial{depth - 1}.html5", explicit=True)

    def test_shared_template_partial_is_read_once(self):
        template = self.project / "sample.html5"
        template.write_text("$left.html5()$\n$right.html5()$\n$body$\n", encoding="utf-8")
        shared = self.project / "shared.html5"
        shared.write_text("<header>Shared partial.</header>\n", encoding="utf-8")
        for name, call in (("left", "shared"), ("right", "./shared")):
            (self.project / f"{name}.html5").write_text(f"${call}.html5()$\n", encoding="utf-8")
        original = Path.read_text
        reads = []

        def read(path, *args, **kwargs):
            if path.resolve() == shared:
                reads.append(path)
            return original(path, *args, **kwargs)

        with mock.patch.object(Path, "read_text", read):
            self.policy.template_args(self.document, [], "html", self.project / "out.html",
                                      ["--template", template.name], self.project, None, False)
        self.assertEqual(len(reads), 1)

    def test_deep_typst_partial_chain_can_be_copied(self):
        from pdfmd_lua import typst

        depth = sys.getrecursionlimit()
        template = self.project / "sample.typst"
        target = self.root / "cache"
        target.mkdir()
        for index in range(depth):
            child = f"$partial{index + 1}.typ()$\n" if index + 1 < depth else "End.\n"
            (self.project / f"partial{index}.typ").write_text(child, encoding="utf-8")
        copied = typst.copy_partials("$partial0.typ()$\n$body$\n", template, [], target)
        self.assertRegex(copied, r"^\$partial-[a-f0-9]{64}\.typ\(\)\$")
        self.assertEqual(len(list(target.glob("partial-*.typ"))), depth)


@unittest.skipUnless(PANDOC, "needs Pandoc")
class ProjectStyles(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.config = self.root / "config"
        self.env = {**os.environ, "XDG_CONFIG_HOME": str(self.config), "APPDATA": str(self.config)}
        self.write("sample.md", "Sample body.\n")

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def build(self, writer, *args, output_name="result.out"):
        output = self.root / output_name
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), "sample.md",
                               "--to", writer, "-o", str(output), "--no-stamp", "--no-backup", "--verbose", *args],
                              cwd=self.root, env=self.env, capture_output=True, encoding="utf-8", timeout=120)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return output.read_text(encoding="utf-8"), done.stdout + done.stderr

    def test_writer_and_location_order(self):
        self.write("config/pdfmd/template.html5", "<main>Config $body$</main>\n")
        self.write("templates/sample.html5", "<main>Nested $body$</main>\n")
        self.write("template.html5", "<main>Root $body$</main>\n")
        self.write("sample.html", "<main>Document $body$</main>\n")
        self.write("template.latex", "% Latex template\n$body$\n")
        for name, marker in (("sample.html", "Document"), ("template.html5", "Root"),
                             ("templates/sample.html5", "Nested"), ("config/pdfmd/template.html5", "Config")):
            with self.subTest(name=name):
                output, log = self.build("html")
                self.assertIn(f"<main>{marker} ", output)
                self.assertRegex(log, rf"AUTO TEMPLATE\s+[^\n]*{Path(name).name}")
            (self.root / name).unlink()
        output, _ = self.build("latex")
        self.assertIn("% Latex template", output)

    def test_a_previous_html_export_is_skipped_during_discovery(self):
        self.build("html", "--build-log", "on", output_name="sample.html")
        self.write("template.html5", "<main>Template $body$</main>\n")
        output, _ = self.build("html")
        self.assertIn("<main>Template ", output)

    def test_a_finished_page_beside_the_document_is_no_template(self):
        # an older export whose build record is gone (or one that another program made) was taken for the template: the output was the old page
        old = "<html><body><p>Old page, $5 body $6, ${render()}, $x$ body $y$.</p></body></html>\n"
        for name in ("sample.html", "sample.html5", "templates/sample.html"):
            with self.subTest(name=name):
                page = self.write(name, old)
                output, log = self.build("html")
                self.assertIn("<p>Sample body.</p>", output)
                self.assertNotIn("Old page", output)
                self.assertNotIn("AUTO TEMPLATE", log)
                self.assertIn("is not used as the template", log)
                self.assertEqual(page.read_text(encoding="utf-8"), old)
                page.unlink()
        self.write("sample.html", old)
        self.write("template.html5", "<main>Template $body$</main>\n")
        self.assertIn("<main>Template ", self.build("html")[0], "the next candidate is taken")

    def test_what_counts_as_a_template(self):
        self.write("text.html", "<i>$body$</i>\n")
        for source in ("$body$", "${body}", "${ body }", "$body/nowrap$", "$if(body)$x$endif$", "$text()$", "${text.html()}", "a $$ b ${ text() }"):
            with self.subTest(source=source):
                self.write("sample.html", f"<main>Mine {source}</main>\n")
                self.assertIn("<main>Mine ", self.build("html")[0])

    def test_a_template_by_name_without_the_text_is_said(self):
        self.write("template.html", "<main>No place for the text</main>\n")
        output, log = self.build("html")
        self.assertIn("<p>Sample body.</p>", output)
        self.assertIn("nothing in it says $body$", log)
        self.assertIn("No place for the text", self.build("html", "--template", "template.html")[0], "named, it is used as it is")

    @unittest.skipUnless(PANDOC, "needs pandoc")
    def test_every_template_of_pandoc_counts(self):
        import pdfmd
        takes = pdfmd.load_package("pdfmd_config.project_styles").takes_the_text
        for writer in ("html5", "latex", "beamer", "typst", "context", "ms", "man", "epub3", "revealjs", "slidy", "docbook5", "jats", "markdown",
                       "plain", "rst", "org", "texinfo", "opendocument", "rtf", "asciidoc", "mediawiki"):
            done = subprocess.run([PANDOC, "-D", writer], capture_output=True, text=True, encoding="utf-8")
            if done.returncode == 0 and done.stdout.strip():
                with self.subTest(writer=writer):
                    self.assertTrue(takes(self.write(f"default.{writer}", done.stdout), []))

    def test_recorded_styles_are_skipped_beyond_the_document_directory(self):
        for name in ("templates/template.html5", "config/pdfmd/sample.html5", "config/pdfmd/templates/template.html5"):
            with self.subTest(name=name):
                (self.root / name).parent.mkdir(parents=True, exist_ok=True)
                self.build("html", "--no-auto", "template", "--build-log", "on", output_name=name)
                before = (self.root / name).read_bytes()
                output, log = self.build("html")
                self.assertIn("<p>Sample body.</p>", output)
                self.assertNotIn("AUTO TEMPLATE", log)
                self.assertEqual((self.root / name).read_bytes(), before)
                (self.root / name).unlink()

    def test_recorded_css_and_csl_are_skipped_while_explicit_css_still_works(self):
        self.write("sample.md", "Generated file.\n")
        self.build("plain", "--build-log", "on", output_name="sample.css")
        self.build("plain", "--build-log", "on", output_name="sample.csl")
        self.write("sample.md", "---\nreferences:\n- {id: book, type: book, title: A Book}\n---\n\nSee [@book].\n")
        output, log = self.build("html", "--standalone")
        self.assertNotIn("sample.css", output)
        self.assertNotIn("AUTO CSS", log)
        self.assertNotIn("AUTO CSL", log)
        output, _ = self.build("html", "--standalone", "--css", "sample.css")
        self.assertIn("sample.css", output)

    def test_other_text_writers_choose_their_own_template(self):
        for writer in ("beamer", "context", "typst", "revealjs"):
            self.write(f"templates/template.{writer}", f"Fixture {writer}\n$body$\n")
        for writer in ("beamer", "context", "typst", "revealjs"):
            with self.subTest(writer=writer):
                output, log = self.build(writer)
                self.assertIn(f"Fixture {writer}", output)
                self.assertIn(f"template.{writer}", log)

    def test_outside_project_links_use_one_policy_for_each_writer(self):
        self.write("project/sample.md", "Sample body.\n")
        config = self.write("user.yaml", "options: {}\n")
        self.env["PDFMD_CONFIG"] = str(config)
        root = self.root
        for writer, suffix in (("latex", "latex"), ("typst", "typst"), ("html", "html5"),
                               ("context", "context"), ("ms", "ms")):
            with self.subTest(writer=writer):
                outside = self.write(f"shared/source.{suffix}", "Shared marker\n$body$\n")
                link = root / "project" / f"sample.{suffix}"
                try:
                    link.symlink_to(outside)
                except OSError as error:
                    self.skipTest(f"cannot create a symlink: {error}")
                self.write(f"project/template.{suffix}", "Local marker\n$body$\n")
                with mock.patch.object(self, "root", root / "project"):
                    config.write_text("options: {}\n", encoding="utf-8")
                    self.assertIn("Shared marker", self.build(writer)[0])
                    config.write_text("options: {project-template-symlink: refuse}\n", encoding="utf-8")
                    output, log = self.build(writer)
                    self.assertIn("Local marker", output)
                    self.assertIn("project-template-symlink: allow", log)
                    self.assertNotIn("Shared marker", output)
                    config.write_text("options: {project-template-symlink: allow}\n", encoding="utf-8")
                    self.assertIn("Shared marker", self.build(writer)[0])

    def test_automatic_ms_template_link_notes_the_outside_target(self):
        self.write("project/sample.md", "Sample body.\n")
        external = self.write("shared/source.ms", ".TL\nShared roff template\n$body$\n")
        project = self.root / "project"
        link = project / "sample.ms"
        try:
            link.symlink_to(external)
        except OSError as error:
            self.skipTest(f"cannot create a symlink: {error}")
        self.env["PDFMD_CONFIG"] = "off"
        with mock.patch.object(self, "root", project):
            output, log = self.build("ms")
            self.assertIn("Shared roff template", output)
            notes = [line for line in log.splitlines() if line.startswith("NOTE  ms-template-link-outside:")]
            self.assertEqual(len(notes), 1, log)
            self.assertIn("sample.ms", notes[0])
            self.assertIn("source.ms", notes[0])
            self.assertIn("project-template-symlink: refuse", notes[0])

            for flags in (("--template=sample.ms",), ("--mute", "ms-template-link-outside")):
                output, log = self.build("ms", *flags)
                self.assertIn("Shared roff template", output)
                self.assertNotIn("NOTE  ms-template-link-outside:", log)

    def test_explicit_template_symlinks_from_metadata_cli_and_defaults_are_refused(self):
        project = self.root / "project"
        document = self.write("project/sample.md", "Sample body.\n")
        external = self.write("shared/report.html5", "<main>Shared $body$</main>\n")
        config = self.write("user.yaml", "options: {project-template-symlink: refuse}\n")
        self.env["PDFMD_CONFIG"] = str(config)
        link = project / "chosen.html5"
        alias = self.root / "project-alias"  # An alternate spelling, such as a Windows short path.
        linked_folder = project / "external-templates"
        try:
            link.symlink_to(external)
            alias.symlink_to(project, target_is_directory=True)
            linked_folder.symlink_to(external.parent, target_is_directory=True)
        except OSError as error:
            self.skipTest(f"cannot create a symlink: {error}")
        self.write("project/defaults.yaml", "template: chosen.html5\n")
        for explicit in (("--template=chosen.html5",), ("--defaults=defaults.yaml",), (),
                         (f"--template={alias / link.name}",),
                         (f"--template={alias / linked_folder.name / external.name}",)):
            with self.subTest(explicit=explicit):
                options = "pdfmd-options: {template: chosen.html5, project-template-symlink: allow}" if not explicit else ""
                document.write_text(f"---\n{options}\n---\n\nSample body.\n", encoding="utf-8")
                done = subprocess.run([sys.executable, str(ROOT / "scripts/pdfmd"), document, "-t", "html",
                                       "--no-stamp", "--no-backup", *explicit], cwd=project, env=self.env,
                                      capture_output=True, encoding="utf-8")
                self.assertNotEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertIn("project-template-symlink: allow", done.stderr)
        document.write_text("Sample body.\n", encoding="utf-8")
        with mock.patch.object(self, "root", project):
            self.assertIn("<main>Shared ", self.build("html", "--template", str(external))[0])
            local = self.write("local.html5", "<main>Inside $body$</main>\n")
            link.unlink()
            link.symlink_to(local)
            self.assertIn("<main>Inside ", self.build("html", "--template=chosen.html5")[0])
            self.assertIn("<main>Inside ", self.build("html", f"--template={alias / link.name}")[0])

    def test_refuse_checks_a_typst_templates_partials(self):
        project = self.root / "project"
        self.write("project/sample.md", "Body.\n")
        self.write("project/sample.typst", "$shared.typst()$\n$body$\n")
        outside = self.write("shared/content.typst", "Shared partial marker.\n")
        config = self.write("user.yaml", "options: {project-template-symlink: allow}\n")
        self.env["PDFMD_CONFIG"] = str(config)
        link = project / "shared.typst"
        try:
            link.symlink_to(outside)
        except OSError as error:
            self.skipTest(f"cannot create a symlink: {error}")
        with mock.patch.object(self, "root", project):
            self.assertIn("Shared partial marker", self.build("typst")[0])
            config.write_text("options: {project-template-symlink: refuse}\n", encoding="utf-8")
            output, log = self.build("typst")
        self.assertNotIn("Shared partial marker", output)
        self.assertIn("project-template-symlink: allow", log)
        self.assertIn("shared.typst", log)

    def test_shared_typst_partial_renders_at_each_call(self):
        self.env["PDFMD_CONFIG"] = str(
            self.write("user.yaml", "options: {project-template-symlink: refuse}\n"))
        template = self.write("sample.typst", "$left.typ()$\n$right.typ()$\n$body$\n")
        for name in ("left", "right"):
            self.write(f"{name}.typ", f"{name}: $shared.typ()$\n")
        self.write("shared.typ", "Shared marker")
        output, _ = self.build("typst", "--template", template.name)
        self.assertIn("left: Shared marker", output)
        self.assertIn("right: Shared marker", output)

    @unittest.skipUnless(can_symlink(), "needs symbolic links")
    def test_refuse_checks_pandoc_partials_in_other_writers(self):
        project = self.root / "project"
        self.write("project/sample.md", "Body.\n")
        self.write("project/sample.html5", "$shared.html5()$\n$body$\n")
        outside = self.write("shared/content.html5", "<header>Shared partial marker.</header>\n")
        config = self.write("user.yaml", "options: {project-template-symlink: refuse}\n")
        self.env["PDFMD_CONFIG"] = str(config)
        (project / "shared.html5").symlink_to(outside)
        with mock.patch.object(self, "root", project):
            output, log = self.build("html")
        self.assertNotIn("Shared partial marker", output)
        self.assertIn("project-template-symlink: allow", log)
        self.assertIn("shared.html5", log)

    def test_refuse_checks_an_explicit_office_reference_link(self):
        project = self.root / "project"
        document = self.write("project/sample.md", "Body.\n")
        config = self.write("user.yaml", "options: {project-template-symlink: refuse}\n")
        outside = self.root / "shared.docx"
        with outside.open("wb") as output:
            subprocess.run(["pandoc", "--print-default-data-file", "reference.docx"], stdout=output, check=True)
        link = project / "linked.docx"
        try:
            link.symlink_to(outside)
        except OSError as error:
            self.skipTest(f"cannot create a symlink: {error}")
        done = subprocess.run(
            [sys.executable, str(ROOT / "scripts/pdfmd"), str(document), "-o", "out.docx", "--reference-doc", str(link)],
            cwd=project, env={**self.env, "PDFMD_CONFIG": str(config)}, capture_output=True, encoding="utf-8")
        self.assertNotEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("project-template-symlink: allow", done.stderr)

    def test_explicit_template_and_opt_out(self):
        self.write("template.html5", "<main>Automatic $body$</main>\n")
        self.write("chosen.html", "<main>Explicit $body$</main>\n")
        self.write("sample.md", "---\npdfmd-options: {template: chosen.html}\n---\n\nBody.\n")
        output, log = self.build("html", "--no-auto", "template")
        self.assertIn("<main>Explicit ", output)
        self.assertIn("AUTO TEMPLATE", log)
        self.write("cli.html", "<main>CLI $body$</main>\n")
        output, _ = self.build("html", "--template=cli.html")
        self.assertIn("<main>CLI ", output)
        self.write("sample.md", "Body.\n")
        output, log = self.build("html", "--no-auto", "template")
        self.assertNotIn("<main>Automatic ", output)
        self.assertNotIn("AUTO TEMPLATE", log)

    def test_defaults_template_precedes_discovery(self):
        self.write("template.html5", "<main>Automatic $body$</main>\n")
        self.write("chosen.html", "<main>Defaults $body$</main>\n")
        self.write("defaults.yaml", "template: chosen.html\n")
        output, _ = self.build("html", "--defaults=defaults.yaml")
        self.assertIn("<main>Defaults ", output)

    def test_html_template_in_a_report(self):
        self.write("sample.md", "---\nchapter: 1\npdfmd-options: {report-build: patch}\n---\n\nFirst.\n")
        self.write("chapter.md", "---\nchapter: 2\n---\n\nSecond.\n")
        self.write("template.html5", "<main>Report $body$</main>\n")
        output, _ = self.build("html", "--report", "chapter.md")
        self.assertIn("<main>Report ", output)
        self.assertIn("First.", output)
        self.assertIn("Second.", output)

    def test_explicit_css_and_local_discovery(self):
        self.write("templates/sample.css", "body { color: red }\n")
        self.write("pdfmd.css", "body { color: blue }\n")
        self.write("sample.css", "body { color: green }\n")
        output, log = self.build("html", "--standalone")
        self.assertIn("sample.css", output)
        self.assertNotIn("pdfmd.css", output)
        self.assertRegex(log, r"AUTO CSS\s+[^\n]*sample\.css")
        self.write("sample.md", "---\npdfmd-options: {no-auto: [css]}\n---\n\nSample body.\n")
        output, _ = self.build("html", "--standalone")
        self.assertNotIn("sample.css", output)
        self.write("sample.md", "Sample body.\n")
        self.write("chosen.css", "body { color: black }\n")
        output, _ = self.build("html", "--standalone", "--css", "chosen.css")
        self.assertIn("chosen.css", output)
        self.assertNotIn("sample.css", output)
        self.write("defaults.yaml", "css: [chosen.css]\n")
        output, _ = self.build("html", "--standalone", "--defaults=defaults.yaml")
        self.assertIn("chosen.css", output)
        self.assertNotIn("sample.css", output)

    def test_command_line_css_metadata_suppresses_discovery(self):
        self.write("sample.css", "body { color: red }\n")
        self.write("chosen.css", "body { color: blue }\n")
        for options in (("--metadata=css:chosen.css",), ("-Mcss=chosen.css",), ("-M", "css:chosen.css"),
                        ("--metadata=css:chosen.css", "--no-auto", "css")):
            with self.subTest(options=options):
                output, log = self.build("html", "--standalone", *options)
                self.assertIn("chosen.css", output)
                self.assertNotIn("sample.css", output)
                self.assertNotRegex(log, r"AUTO CSS\s+[^\n]*sample\.css")

    @unittest.skipUnless(shutil.which("typst"), "needs Typst")
    def test_pdf_carries_the_template_used_by_its_writer(self):
        import pdfmd

        if pdfmd.pypdf is None:
            self.skipTest("needs pypdf")
        self.write("templates/sample.typst", "Fixture.\n\n$body$\n")
        self.write("template.latex", "% Wrong writer\n$body$\n")
        output = self.root / "result.pdf"
        command = [sys.executable, str(ROOT / "scripts" / "pdfmd"), "sample.md", "-e", "typst",
                   "-o", str(output), "--attach-source", "--verbose"]
        for flags, expected in (([], False), (["--attach-template"], True),
                                (["--bundle", "all", "--no-attach-template"], False)):
            with self.subTest(flags=flags):
                done = subprocess.run([*command, *flags], cwd=self.root, env=self.env, capture_output=True,
                                      encoding="utf-8", timeout=120)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                reader = pdfmd.pypdf.PdfReader(output)
                manifest = json.loads(reader.attachments[pdfmd.ATTACH_MANIFEST][0])
                files = {entry["path"] for entry in manifest.get("extras", [])}
                self.assertEqual("templates/sample.typst" in files, expected)
                self.assertRegex(done.stdout, r"AUTO TEMPLATE\s+[^\n]*sample\.typst")

    @unittest.skipUnless(shutil.which("typst"), "needs Typst")
    def test_bundle_keeps_project_files_when_attaching_an_external_template(self):
        import pdfmd

        if pdfmd.pypdf is None:
            self.skipTest("needs pypdf")
        external = self.write("house.typst", "External.\n\n$body$\n")
        document = self.write("project/sample.md", "Sample body.\n")
        local = self.write("project/templates/house.typst", "Local.\n\n$body$\n")
        numbered = self.write("project/templates/house (1).typst", "Another local file.\n")
        output = self.root / "result.pdf"
        restored = self.root / "restored"
        for args in ([str(document), "-e", "typst", "-o", str(output), "--template", str(external),
                      "--bundle", "all", "--attach-template", "--no-backup", "--no-stamp"],
                     ["--restore", str(output), "-o", str(restored)]):
            done = subprocess.run([sys.executable, str(ROOT / "scripts" / "pdfmd"), *args],
                                  cwd=document.parent, env=self.env, capture_output=True, encoding="utf-8", timeout=120)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        templates = restored / "templates"
        self.assertEqual((templates / local.name).read_bytes(), local.read_bytes())
        self.assertEqual((templates / numbered.name).read_bytes(), numbered.read_bytes())
        self.assertEqual((templates / "house (2).typst").read_bytes(), external.read_bytes())

    @unittest.skipUnless(shutil.which("typst"), "needs Typst")
    def test_attached_template_counts_towards_the_bundle_limit(self):
        import pdfmd

        if pdfmd.pypdf is None:
            self.skipTest("needs pypdf")
        self.write("project/sample.md", "---\npdfmd-options: {bundle-max-mb: 1}\n---\n\nSample.\n")
        self.write("project/data.bin", "a" * (512 * 1024))
        output = self.root / "result.pdf"
        for path, amount, attach, over in (("house.typst", 600, True, True),
                                           ("project/house.typst", 600, True, True),
                                           ("project/house.typst", 600, False, False),
                                           ("project/house.typst", 200, True, False)):
            with self.subTest(path=path, amount=amount, attach=attach):
                template = self.write(path, "/*" + "a" * (amount * 1024) + "*/\n\n$body$\n")
                command = [sys.executable, str(ROOT / "scripts" / "pdfmd"), "sample.md", "-e", "typst",
                           "-o", str(output), "--template", str(template), "--bundle", "all", "--no-backup", "--no-stamp",
                           "--attach-template" if attach else "--no-attach-template"]
                done = subprocess.run(command, cwd=self.root / "project", env=self.env, capture_output=True,
                                      encoding="utf-8", timeout=120)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertEqual("over the 1 MB limit" in done.stderr, over)
                attachments = pdfmd.read_pdf_attachments(output)
                self.assertIn(pdfmd.ATTACH_SOURCE, attachments)
                self.assertEqual("files/data.bin" in attachments, not over)
                manifest = json.loads(attachments[pdfmd.ATTACH_MANIFEST])
                self.assertEqual(any(item.get("from") == "template" for item in manifest.get("extras", [])),
                                 attach and not over)

    def test_csl_from_templates_and_explicit_style(self):
        self.write("sample.md", "---\nreferences:\n- {id: book, type: book, title: A Book}\n---\n\nSee [@book].\n")
        style = ('<style xmlns="http://purl.org/net/xbiblio/csl" version="1.0" class="in-text">'
                 '<info><title>Fixture</title><id>http://example.invalid/style</id></info>'
                 '<citation><layout prefix="MARKER "><text variable="title"/></layout></citation>'
                 '<bibliography><layout><text variable="title"/></layout></bibliography></style>')
        self.write("templates/sample.csl", style)
        self.write("csl.csl", style.replace("MARKER", "ROOT STYLE"))
        output, log = self.build("html")
        self.assertIn("ROOT STYLE A Book", " ".join(output.split()))
        self.assertRegex(log, r"AUTO CSL\s+[^\n]*csl\.csl")
        (self.root / "csl.csl").unlink()
        output, log = self.build("html")
        self.assertIn("MARKER A Book", " ".join(output.split()))
        self.assertRegex(log, r"AUTO CSL\s+[^\n]*sample\.csl")
        output, _ = self.build("html", "--no-auto", "csl")
        self.assertNotIn("MARKER", output)
        self.write("explicit.csl", style.replace("MARKER", "EXPLICIT STYLE"))
        output, _ = self.build("html", "--csl=explicit.csl")
        self.assertIn("EXPLICIT STYLE A Book", " ".join(output.split()))
        self.write("defaults.yaml", "csl: explicit.csl\n")
        output, _ = self.build("html", "--defaults=defaults.yaml")
        self.assertIn("EXPLICIT STYLE A Book", " ".join(output.split()))

    def test_defaults_keep_csl_metadata_across_files_and_parents(self):
        self.write("sample.md", "---\nreferences:\n- {id: book, type: book, title: A Book}\n---\n\nSee [@book].\n")
        style = ('<style xmlns="http://purl.org/net/xbiblio/csl" version="1.0" class="in-text">'
                 '<citation><layout prefix="LABEL "><text variable="title"/></layout></citation></style>')
        for name in ("chosen", "later", "sample"):
            self.write(name + ".csl", style.replace("LABEL", name.upper()))
        self.write("one.yaml", "metadata: {csl: chosen.csl}\n")
        self.write("two.yaml", "metadata: {author: Example}\n")
        self.write("child.yaml", "defaults: one.yaml\nmetadata: {author: Example}\n")
        self.write("override.yaml", "metadata: {csl: later.csl}\n")
        for defaults, expected in ((("one", "two"), "CHOSEN"), (("child",), "CHOSEN"),
                                   (("one", "override", "two"), "LATER")):
            with self.subTest(defaults=defaults):
                output, _ = self.build("html", "-y", *(f"--defaults={name}.yaml" for name in defaults))
                self.assertIn(f"{expected} A Book", " ".join(output.split()))


    def test_nested_defaults_parent_resolves_scalar_csl_from_its_directory(self):
        self.write("sample.md", "---\nreferences:\n- {id: book, type: book, title: A Book}\n---\n\nSee [@book].\n")
        style = ('<style xmlns="http://purl.org/net/xbiblio/csl" version="1.0" class="in-text">'
                 '<citation><layout prefix="MARKER "><text variable="title"/></layout></citation></style>')
        self.write("shared/style.csl", style.replace("MARKER", "PARENT STYLE"))
        self.write("sample.csl", style.replace("MARKER", "DISCOVERED STYLE"))
        self.write("shared/parent.yaml", 'csl: "${.}/style.csl"\n')
        self.write("child.yaml", "defaults: shared/parent.yaml\nmetadata: {author: Example}\n")
        output, log = self.build("html", "-y", "--defaults=child.yaml")
        self.assertIn("PARENT STYLE A Book", " ".join(output.split()))
        self.assertNotIn("DISCOVERED STYLE", output)
        self.assertRegex(log.replace("\\", "/"), r"AUTO CSL[^\n]*shared/style\.csl")


class TemplateAttachment(unittest.TestCase):
    def test_roff_pdf_engines_discover_ms_templates(self):
        import pdfmd
        from pdfmd_config.project_styles import pdf_writer, template_args

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            document = root / "sample.md"
            document.write_text("Body.\n", encoding="utf-8")
            html = root / "template.html5"
            html.write_text("<main>$body$</main>\n", encoding="utf-8")
            template = root / "template.ms"
            template.write_text(".TL\nRoff title\n$body$\n", encoding="utf-8")
            for engine in ("groff", "pdfroff"):
                with self.subTest(engine=engine), mock.patch.object(pdfmd, "config_path", return_value=None):
                    writer = pdf_writer(engine, False)
                    args = (document, [], writer, root / "sample.pdf", [], root)
                    self.assertEqual(template_args(*args, None, False), ["--template", str(template)])
                    self.assertEqual(template_args(*args, ["template"], False), [])
            template.unlink()
            for engine in ("groff", "pdfroff"):
                with self.subTest(engine=engine), mock.patch.object(pdfmd, "config_path", return_value=None):
                    writer = pdf_writer(engine, False)
                    self.assertEqual(template_args(document, [], writer, root / "sample.pdf", [], root, None, False), [])

    def test_an_external_template_is_restored_under_templates(self):
        import pdfmd

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            document = root / "project" / "sample.md"
            document.parent.mkdir()
            document.write_text("Body.\n", encoding="utf-8")
            template = root / "common.latex"
            template.write_text("Template $body$\n", encoding="utf-8")
            with mock.patch.object(pdfmd, "TEMPLATE_ATTACH_CLI", True):
                _, _, manifest = pdfmd.source_attachments(
                    document, root / "sample.pdf", [], [], [], None, template=template.resolve())
            self.assertIn("templates/common.latex", {entry["path"] for entry in manifest["extras"]})

    def test_only_opted_in_template_is_attached_in_plain_and_bundled_source(self):
        import pdfmd

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            document = root / "sample.md"
            document.write_text("Body.\n", encoding="utf-8")
            template = root / "templates" / "sample.latex"
            template.parent.mkdir()
            template.write_text("Template $body$\n", encoding="utf-8")
            for setting in ({}, {"attach-template": True}, {"bundle": "all"}, {"bundle": "all", "attach-template": True}):
                with self.subTest(setting=setting):
                    document.write_text(f"---\npdfmd-options: {json.dumps(setting)}\n---\n\nBody.\n",
                                        encoding="utf-8")
                    with mock.patch.object(pdfmd, "TEMPLATE_ATTACH_CLI", None):
                        _, _, manifest = pdfmd.source_attachments(
                            document, root / "sample.pdf", [], [], [], None, template=template)
                    files = {entry["path"] for entry in manifest.get("extras", [])}
                    self.assertEqual("templates/sample.latex" in files, setting.get("attach-template", False))
