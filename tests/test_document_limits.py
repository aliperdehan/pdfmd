"""A project may request a tighter limit; permission comes from the user."""
from __future__ import annotations

import contextlib
import io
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

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import pdfmd  # noqa: E402


class LimitProject(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="pdfmd-limits-")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.project = self.root / "project"
        self.project.mkdir()
        self.source = self.project / "doc.md"
        self.config = self.root / "config.yaml"
        self.user = self.root / "user"
        self.env = {**os.environ, "PDFMD_CONFIG": str(self.config), "XDG_CONFIG_HOME": str(self.user),
                    "APPDATA": str(self.user), "PDFMD_NO_PROMPT": "1", "PDFMD_NO_SOFFICE": "1"}
        self.addCleanup(pdfmd.load_config.cache_clear)

    def put(self, options):
        self.source.write_text(f"---\npdfmd-options: {options}\n---\n\nText.\n", encoding="utf-8")

    def configure(self, options):
        self.config.write_text(f"options: {options}\n", encoding="utf-8")
        pdfmd.load_config.cache_clear()

    def command(self, *args):
        return subprocess.run([sys.executable, str(ROOT / "scripts/pdfmd"), *map(str, args)], cwd=self.project,
                              env=self.env, capture_output=True, text=True, encoding="utf-8")

    def trust(self, folder=None):
        done = self.command("--trust", folder or self.project)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def assert_policy(self, name, config, lower, higher, expected, read):
        """Check effective values with all three sources of user permission."""
        baseline, tightened, raised = expected
        with mock.patch.dict(os.environ, self.env), contextlib.redirect_stderr(io.StringIO()) as errors:
            self.configure(config)
            self.put(higher)
            self.assertEqual(read(), baseline)
            self.assertIn(f"{name} cannot exceed the user limit", errors.getvalue())
            self.put(lower)
            self.assertEqual(read(), tightened)
            self.put(higher)
            self.configure(config[:-1] + f", allow-document-{name.replace('.', '-')}: true}}")
            self.assertEqual(read(), raised)
            self.configure(config)
            with mock.patch.object(pdfmd, "ALLOW_DOCUMENT_LIMITS_CLI", ((name,),), create=True):
                self.assertEqual(read(), raised)
            self.trust()
            self.assertEqual(read(), raised)

    def assert_clamped_build(self, name, *args):
        if shutil.which("pandoc") is None:
            self.skipTest("needs Pandoc")
        done = self.command(self.source, "-t", "html", "--no-stamp", *args)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        text = done.stdout + done.stderr
        self.assertEqual(text.count(f"{name} cannot exceed the user limit"), 1, text)
        return text


class Mechanism(LimitProject):
    def test_header_size_uses_smallest_global_ceiling(self):
        from pdfmd_config.limits import scope
        from pdfmd_tex.inputs import header_max_kib

        install = self.root / "install.yaml"
        install.write_text("options: {header-max-kib: 8}\n", encoding="utf-8")
        self.configure("{header-max-kib: 2}")
        self.put("{header-max-kib: 4}")
        with (mock.patch.dict(os.environ, self.env),
              mock.patch("pdfmd_config.install_config_path", return_value=install),
              contextlib.redirect_stderr(io.StringIO()) as errors, scope()):
            origin = []
            self.assertEqual(header_max_kib(self.source, [], selected_source=origin), 2)
            self.assertEqual(origin, [self.config])
            self.assertIn("header-max-kib cannot exceed the user limit (2)", errors.getvalue())

            self.put("{header-max-kib: 1}")
            origin.clear()
            self.assertEqual(header_max_kib(self.source, [], selected_source=origin), 1)
            self.assertEqual(origin, [self.source])

            with mock.patch.object(pdfmd, "ALLOW_DOCUMENT_LIMITS_CLI", (("header-max-kib",),), create=True):
                self.put("{header-max-kib: 4}")
                origin.clear()
                self.assertEqual(header_max_kib(self.source, [], selected_source=origin), 4)
                self.assertEqual(origin, [self.source])

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_oversized_header_warning_names_the_tighter_user_settings_file(self):
        install = self.root / "install.yaml"
        install.write_text("options: {header-max-kib: 8}\n", encoding="utf-8")
        self.configure("{header-max-kib: 2}")
        self.source.write_text("---\npdfmd-header-file-1: named.tex\n---\n\nBody.\n", encoding="utf-8")
        header = "% REFUSED HEADER "
        (self.project / "named.tex").write_bytes((header + "x" * (3 * 1024 - len(header))).encode("ascii"))
        target = self.project / "out.tex"
        args = ["pdfmd", str(self.source), "--to", "latex", "-o", str(target), "--no-stamp",
                "--no-backup", "--json", "--path-style", "full"]
        self.addCleanup(os.chdir, Path.cwd())
        with mock.patch.dict(os.environ, self.env), mock.patch.object(sys, "argv", args), \
                mock.patch("pdfmd_config.install_config_path", return_value=install), \
                contextlib.redirect_stdout(io.StringIO()) as record:
            pdfmd.main()
        tex = target.read_text(encoding="utf-8")
        self.assertIn("Body.", tex)
        self.assertNotIn("REFUSED HEADER", tex)
        warning, = [entry for entry in json.loads(record.getvalue())["warnings"]
                    if entry["id"] == "header-file-unreadable"]
        self.assertIn(f"header-max-kib (2 KiB, set by {self.config})", warning["message"])
        self.assertNotIn(install.name, warning["message"])

    def test_total_embed_cap_retains_the_smallest_global_setting_until_authorised(self):
        from pdfmd_config.limits import read_budget, scope

        key = "embed-max-total-bytes"
        install = self.root / "install.yaml"
        install.write_text(f"options: {{{key}: 20}}\n", encoding="utf-8")
        self.configure(f"{{{key}: 40}}")
        self.put(f"{{{key}: 80}}")
        with (mock.patch.dict(os.environ, self.env),
              mock.patch("pdfmd_config.install_config_path", return_value=install),
              contextlib.redirect_stderr(io.StringIO()) as errors):
            with scope():
                self.assertEqual(read_budget("embed-total", self.source).caps[1][0], 20)
            self.assertIn(f"set by {pdfmd.display_path(install)}", errors.getvalue())
            self.configure(f"{{{key}: 40, allow-document-{key}: true}}")
            with scope():
                self.assertEqual(read_budget("embed-total", self.source).caps[1][0], 80)

    def test_auxiliary_read_cap_precedence_and_source_diagnostics(self):
        from pdfmd_config.limits import read_budget, scope

        prefix = "obsidian-vault"
        key = f"{prefix}-max-bytes"
        install = self.root / "install.yaml"
        shared = self.root / "shared.yaml"
        outside = self.root / "outside.yaml"
        folder = self.project / ".pdfmd" / "config.yaml"
        folder.parent.mkdir()
        payload = self.project / "test.json"
        payload.write_bytes(b"123456789")
        self.configure(f"{{{key}: 6}}")
        install.write_text(f"options: {{{key}: 5}}\n", encoding="utf-8")
        shared.write_text(f"pdfmd-options: {{{key}: 4}}\n", encoding="utf-8")
        folder.write_text(f"options: {{{key}: 3}}\n", encoding="utf-8")
        self.put(f"{{{key}: 2}}")
        with (mock.patch.dict(os.environ, self.env),
              mock.patch("pdfmd_config.install_config_path", return_value=install),
              mock.patch.object(pdfmd, "is_global_metadata", side_effect=lambda path: path == shared)):
            for setting, layer, metadata in (
                (2, self.source, [shared]), (3, folder, [shared]),
                (4, shared, [shared]), (5, install, []), (6, self.config, []),
            ):
                with self.subTest(layer=layer), scope(), contextlib.redirect_stderr(io.StringIO()) as errors:
                    self.assertIsNone(read_budget(prefix, self.source, metadata).read(payload))
                    self.assertIn(f"{key} ({setting}", errors.getvalue())
                    self.assertIn(f"set by {pdfmd.display_path(layer)}", errors.getvalue())
                    self.assertIn(f"--read-cap {key}=COUNT", errors.getvalue())
                    self.assertIn("--trust", errors.getvalue())
                    self.assertIn("--setup", errors.getvalue())
                if layer == self.source:
                    self.put("{}")
                elif layer == folder:
                    folder.unlink()
                    pdfmd.folder_walk.cache_clear()
                elif layer == install:
                    install.unlink()
                    pdfmd.load_config.cache_clear()
            self.put(f"{{{key}: 9}}")
            with scope(), contextlib.redirect_stderr(io.StringIO()) as errors:
                self.assertIsNone(read_budget(prefix, self.source).read(payload))
                self.assertIn(f"set by {pdfmd.display_path(self.config)}", errors.getvalue())
                self.assertIn(f"--read-cap {key}=COUNT", errors.getvalue())
            self.trust()
            with scope(), contextlib.redirect_stderr(io.StringIO()) as errors:
                self.assertEqual(read_budget(prefix, self.source).read(payload), b"123456789")
                self.assertEqual(read_budget(prefix, self.source).read(payload), b"123456789")
                self.assertEqual(errors.getvalue().count("trusted-read-cap-raised"), 1)
                self.assertIn(f"set by {pdfmd.display_path(self.source)}", errors.getvalue())
            outside.write_text(f"pdfmd-options: {{{key}: 1}}\n", encoding="utf-8")
            with scope(), contextlib.redirect_stderr(io.StringIO()):
                self.assertIsNone(read_budget(prefix, self.source, [outside]).read(payload))

    def test_context_free_defaults_attribution_uses_the_smallest_valid_global_cap(self):
        from pdfmd_config.limits import read_budget, scope
        from pdfmd_log import chatter_scope

        prefix = "pandoc-defaults-attribution"
        key = f"{prefix}-max-bytes"
        self.configure(f"{{{key}: 2}}")
        install = self.root / "install.yaml"
        payload = self.project / "default.yaml"
        payload.write_bytes(b"toc: true")
        sibling = self.project / "other.yaml"
        sibling.write_bytes(b"toc: false")
        for install_value in ("10", "bogus"):
            with self.subTest(install_value=install_value):
                install.write_text(f"options: {{{key}: {install_value}}}\n", encoding="utf-8")
                pdfmd.load_config.cache_clear()
                with mock.patch.dict(os.environ, self.env), \
                        mock.patch("pdfmd_config.install_config_path", return_value=install), \
                        scope(), contextlib.redirect_stderr(io.StringIO()) as errors:
                    budget = read_budget(prefix)
                    self.assertIsNone(budget.read(payload))
                    self.assertIsNone(budget.read(sibling))
                    self.assertIsNone(read_budget(prefix).read(payload))
                    notes = [line for line in errors.getvalue().splitlines() if "optional read exceeds" in line]
                    self.assertEqual(len(notes), 1, errors.getvalue())
                    self.assertTrue(notes[0].startswith("NOTE  context-free-read-cap:"))
                    self.assertIn(f"{key} (2, set by {pdfmd.display_path(self.config)})", notes[0])
                    self.assertIn(f"--read-cap {key}=COUNT", notes[0])
                    invalid = [line for line in errors.getvalue().splitlines() if "ignoring it" in line]
                    self.assertEqual(len(invalid), int(install_value == "bogus"), errors.getvalue())
                    if invalid:
                        self.assertIn(f"{pdfmd.display_path(install)}: {key}", invalid[0])
        for mute in ("context-free-read-cap", "auxiliary-read-limit"):
            with self.subTest(mute=mute), mock.patch.dict(os.environ, self.env), \
                    scope(), chatter_scope(None, frozenset({mute})), contextlib.redirect_stderr(io.StringIO()) as errors:
                self.assertIsNone(read_budget(prefix).read(payload))
                self.assertNotIn("optional read exceeds", errors.getvalue())

    def test_context_free_attribution_reports_the_first_cap_hit_per_scope(self):
        from types import SimpleNamespace

        from pdfmd_config.limits import scope
        from pdfmd_log import chatter_scope, lua_warnings

        name = "pandoc-defaults-attribution"
        self.configure(f"{{{name}-max-files: 1, {name}-max-bytes: 32}}")
        first, second, large = (self.project / f"{stem}.yaml" for stem in ("first", "second", "large"))
        for path in (first, second):
            path.write_text("toc: true\n", encoding="utf-8")
        large.write_text("#" + "x" * 32 + "\ntoc: true\n", encoding="utf-8")
        line = "[pdfmd-lua:cellalign.lua] WARN  cell-tag-length: test fixture\n"

        def attribute(*paths):
            command = [f"--defaults={path}" for path in paths]
            result = SimpleNamespace(stderr=line)
            lua_warnings(result, command, cwd=self.project)
            self.assertEqual(result.stderr, line)

        with mock.patch.dict(os.environ, self.env):
            with scope(), contextlib.redirect_stderr(io.StringIO()) as notes:
                attribute(first, second)
                attribute(large)
            self.assertEqual(notes.getvalue().count("context-free-read-cap"), 1, notes.getvalue())
            self.assertIn(f"exceeds {name}-max-files", notes.getvalue())
            with scope(), contextlib.redirect_stderr(io.StringIO()) as notes:
                attribute(large)
                attribute(first, second)
            self.assertEqual(notes.getvalue().count("context-free-read-cap"), 1, notes.getvalue())
            self.assertIn(f"exceeds {name}-max-bytes", notes.getvalue())
            self.assertNotIn(f"exceeds {name}-max-files", notes.getvalue())
            with scope(), chatter_scope(None, frozenset({"auxiliary-read-limit"})), \
                    contextlib.redirect_stderr(io.StringIO()) as notes:
                attribute(large)
                attribute(first, second)
                self.assertNotIn("optional read exceeds", notes.getvalue())
        security = (ROOT / "docs" / "design" / "security.md").read_text(encoding="utf-8")
        self.assertIn("`context-free-read-cap` note per scope", security)

    def test_malformed_retained_metadata_keeps_the_tighter_cap_even_with_trust(self):
        from pdfmd_config.limits import read_budget, scope

        prefix = "wikilink-heading"
        key = f"{prefix}-max-files"
        retained = self.root / "metadata.yaml"
        self.configure(f"{{{key}: 0}}")
        self.put(f"{{global-metadata: false, {key}: 2}}")
        self.trust()
        cases = (
            ("pdfmd-options: [\n", 0),
            ("---\npdfmd-options: [\n---\n", 0),
            ("date: 2026-13-01\n", 0),
            ("value: " + "[" * sys.getrecursionlimit() + "0" + "]" * sys.getrecursionlimit(), 0),
            ("title: Valid metadata\n", 2),
            ("---\ntitle: Valid metadata\n---\n", 2),
        )
        for text, cap in cases:
            with self.subTest(text=text):
                retained.write_text(text, encoding="utf-8")
                with mock.patch.dict(os.environ, self.env), \
                        mock.patch("pdfmd_metadata.chosen_global_metadata", return_value=retained), \
                        scope(), contextlib.redirect_stderr(io.StringIO()) as errors:
                    read_budget("obsidian-vault", self.source)
                    budget = read_budget(prefix, self.source)
                    self.assertEqual(budget.caps[0][0], cap, errors.getvalue())
                    log = errors.getvalue()
                    self.assertEqual(log.count("trusted-read-cap-raised"), int(cap == 2), log)
                    self.assertEqual(log.count("retained-global-metadata-invalid-yaml"), int(cap == 0), log)
                    if cap == 0:
                        self.assertIn(f"NOTE  retained-global-metadata-invalid-yaml: {pdfmd.display_path(retained)}", log)
                        self.assertIn("Fix the YAML", log)
                        self.assertIn("--read-cap NAME=COUNT", log)

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_spawned_batch_workers_keep_the_last_read_cap_override(self):
        prefix = "wikilink-heading"
        for name in ("one", "two"):
            (self.project / f"{name}.md").write_text(
                "---\npdfmd-options: {flavour: obsidian}\n---\n\n[[linked#Results|Link]].\n", encoding="utf-8")
        (self.project / "linked.md").write_text("## Results\n", encoding="utf-8")
        done = self.command("-b", "one.md", "two.md", "-j", "2", "--to", "html", "--no-stamp",
                            "--read-cap", f"{prefix}-max-files=0",
                            "--read-cap", f"{prefix}-max-files=1",
                            "--read-cap", f"{prefix}-max-bytes=128")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        for name in ("one", "two"):
            self.assertIn('href="linked.html#results"', (self.project / f"{name}.html").read_text(encoding="utf-8"))

    def test_read_cap_cli_validates_the_named_counts(self):
        from pdfmd_config.limits import READ_CAP_DEFAULTS

        args = [argument for name in READ_CAP_DEFAULTS for argument in ("--read-cap", f"{name}=1")]
        done = self.command(*args, "--version")
        self.assertEqual(done.returncode, 0, done.stderr)
        for bad in ("unknown-max-bytes=2", "obsidian-vault-max-files", "obsidian-vault-max-files=-1",
                    "eisvogel-template-max-files=1"):
            with self.subTest(bad=bad):
                done = self.command("--read-cap", bad, "--version")
                self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
                self.assertIn("--read-cap", done.stderr)

    def test_numeric_consumers_keep_the_lower_layer_for_invalid_values(self):
        from pdfmd_crop.build import draw_targets
        from pdfmd_filters import image_dpi_for
        from pdfmd_shrink import timeout_for

        def export_dpi():
            target = self.project / "page.png"
            with mock.patch("pdfmd_crop.images.pictures", return_value=[target]) as draw:
                draw_targets(self.project / "in.pdf", target, ["png"], self.source, [])
            return draw.call_args.args[3]

        def office_timeout():
            with mock.patch.object(pdfmd, "SOFFICE_TIMEOUT_NOW", None):
                pdfmd.set_soffice_limit(self.source, [])
                return pdfmd.SOFFICE_TIMEOUT_NOW

        cases = (
            ("bundle-max-mb", 2, lambda: pdfmd.bundle_limit_bytes(self.source, []) / 1048576, False),
            ("soffice-timeout", 7, office_timeout, True),
            ("shrink-timeout", 7, lambda: timeout_for(self.source, []), True),
            ("image-dpi", 144, lambda: image_dpi_for(self.source), False),
            ("image-dpi", 144, export_dpi, False),
        )
        with mock.patch.dict(os.environ, self.env):
            for key, baseline, read, is_timeout in cases:
                self.configure(f"{{{key}: {baseline}}}")
                for bad in ("true", "0", "-1", "1e308", ".nan", "'7 seconds'"):
                    if is_timeout and bad in ("0", "-1"):
                        continue
                    with self.subTest(key=key, reader=read.__name__, bad=bad), contextlib.redirect_stderr(io.StringIO()) as errors:
                        self.put(f"{{{key}: {bad}}}")
                        self.assertEqual(read(), baseline)
                        self.assertIn(f"{key} must", errors.getvalue())
                        self.assertIn("ignoring it", errors.getvalue())

    def test_embed_limits_follow_layer_policy(self):
        from pdfmd_obsidian.notes import NoteEmbeds

        for name, attribute in (("embed-depth", "depth"), ("embed-max-bytes", "maximum")):
            with self.subTest(name=name):
                def value():
                    return getattr(NoteEmbeds(self.source, [], None, False, False), attribute)

                self.assert_policy(name, f"{{{name}: 2}}", f"{{{name}: 1}}", f"{{{name}: 4}}", (2, 1, 4), value)
                # The trusted folder still cannot make an invalid value valid.
                self.put(f"{{{name}: true}}")
                with mock.patch.dict(os.environ, self.env), contextlib.redirect_stderr(io.StringIO()) as errors:
                    self.assertEqual(value(), 2)
                    self.assertIn(f"{name} needs a whole number", errors.getvalue())
                done = self.command("--untrust", self.project)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_embed_limits_keep_the_tighter_folder_values_after_an_invalid_request(self):
        from pdfmd_config.limits import scope
        from pdfmd_obsidian.notes import NoteEmbeds

        settings = self.project / ".pdfmd"
        settings.mkdir()
        (settings / "config.yaml").write_text("options: {embed-depth: 1, embed-max-bytes: 2}\n", encoding="utf-8")
        self.configure("{embed-depth: 3, embed-max-bytes: 4}")
        self.put("{embed-depth: true, embed-max-bytes: huge}")
        with (mock.patch.dict(os.environ, self.env),
              contextlib.redirect_stderr(io.StringIO()) as errors, scope()):
            embeds = NoteEmbeds(self.source, [], None, False, False)
        self.assertEqual((embeds.depth, embeds.maximum), (1, 2))
        self.assertIn("embed-depth needs a whole number", errors.getvalue())
        self.assertIn("embed-max-bytes needs a whole number", errors.getvalue())

    def test_large_yaml_integer_preserves_the_other_settings(self):
        self.put("{diagram-timeout: " + "9" * 5000 + ", max-asset-mb: 2}")
        self.configure("{diagram-timeout: 8}")
        with mock.patch.dict(os.environ, self.env), contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(pdfmd.diagram_timeout_for(self.source, []), 8)
            self.assertEqual(pdfmd.frontmatter_pdfmd_options(self.source)["max-asset-mb"], 2)
        self.assertIn("diagram-timeout must be finite and in range", errors.getvalue())

    def test_invalid_per_install_bundle_ceiling_keeps_valid_user_ceiling(self):
        install = self.root / "install.yaml"
        install.write_text("options: {bundle-max-mb: 1.0e+308}\n", encoding="utf-8")
        self.configure("{bundle-max-mb: 4}")
        self.put("{bundle-max-mb: 10}")
        with mock.patch("pdfmd_config.install_config_path", return_value=install), \
                mock.patch.dict(os.environ, self.env), contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(pdfmd.bundle_limit_bytes(self.source, []), 4 * 1048576)
        self.assertRegex(errors.getvalue(), r"bundle-max-mb must be at most .*platform-sized integer.*ignoring it")
        self.assertIn(install.name, errors.getvalue())

    def test_permission_flag_accepts_named_limits_only(self):
        self.assertEqual(self.command("--allow-document-limits", "diagram-timeout,pandoc-memory", "--version").returncode, 0)
        bad = self.command("--allow-document-limits", "bogus", "--version")
        self.assertEqual(bad.returncode, 2)
        self.assertIn("bogus", bad.stderr)

    def test_setup_explains_which_ceiling_survives_omitted_global_metadata(self):
        from pdfmd_config.limits import resolve
        from pdfmd_setup.registry import settings_for

        shared = self.root / "metadata.yaml"
        shared.write_text("pdfmd-options: {diagram-timeout: 8}\n", encoding="utf-8")
        self.configure("{}")
        self.put("{diagram-timeout: 10}")
        with mock.patch.dict(os.environ, self.env), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(resolve(self.source, [shared], "diagram-timeout", 120, float), 8)
            self.assertEqual(resolve(self.source, [], "diagram-timeout", 120, float), 10)
            self.configure("{diagram-timeout: 8}")
            self.assertEqual(resolve(self.source, [], "diagram-timeout", 120, float), 8)
        row = next(setting for setting in settings_for(()) if setting.key == "options.allow-document-diagram-timeout")
        self.assertIn("per-install config", row.help)
        self.assertIn("omit global metadata", row.help)

    def test_resolution_and_permissions(self):
        from pdfmd_config.limits import resolve, scope
        self.configure("{diagram-timeout: 8}")
        self.put("{diagram-timeout: 10}")
        with mock.patch.dict(os.environ, self.env), mock.patch.object(pdfmd, "ALLOW_DOCUMENT_LIMITS_CLI", (), create=True):
            errors = io.StringIO()
            with scope(), contextlib.redirect_stderr(errors):
                for _ in range(2):
                    self.assertEqual(resolve(self.source, [], "diagram-timeout", 120, float), 8)
            message = errors.getvalue()
            self.assertEqual(message.count("WARN"), 1, message)
            for text in ("--allow-document-limits diagram-timeout", "allow-document-diagram-timeout", "--trust"):
                self.assertIn(text, message)
            self.put("{diagram-timeout: 4}")
            self.assertEqual(resolve(self.source, [], "diagram-timeout", 120, float), 4)
            self.put("{diagram-timeout: 10}")
            with mock.patch.object(pdfmd, "ALLOW_DOCUMENT_LIMITS_CLI", (("pandoc-memory",),)):
                with contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(resolve(self.source, [], "diagram-timeout", 120, float), 8)
            with mock.patch.object(pdfmd, "ALLOW_DOCUMENT_LIMITS_CLI", (("diagram-timeout",),)):
                self.assertEqual(resolve(self.source, [], "diagram-timeout", 120, float), 10)
            self.configure("{diagram-timeout: 8, allow-document-diagram-timeout: true}")
            self.assertEqual(resolve(self.source, [], "diagram-timeout", 120, float), 10)

    def test_nonfinite_cli_budgets_are_usage_errors(self):
        self.put("{}")
        for key, value, extra in (("max-asset-mb", "inf", ("--check",)),
                                  ("max-output-mb", "nan", ("-t", "html")),
                                  ("max-asset-mb", "1e308", ("--check",))):
            with self.subTest(key=key, value=value):
                done = self.command(self.source, f"--{key}", value, *extra)
                self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
                self.assertIn("finite", done.stderr)
                self.assertNotIn("Traceback", done.stderr)

    def test_invalid_user_ceiling_names_the_config_and_uses_the_default(self):
        self.configure("{max-asset-mb: .inf}")
        self.put("{}")
        done = self.command(self.source, "--check")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(done.stderr.count("max-asset-mb must be finite and in range"), 1)
        self.assertIn(self.config.name, done.stderr)

    def test_oversized_document_limits_use_defaults(self):
        from pdfmd_engines import memory

        huge = "9" * 400
        self.put("{diagram-timeout: " + huge + ", backup: {pdfs: .inf}, pandoc-memory: " + huge + "m}")
        with mock.patch.dict(os.environ, self.env), contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(pdfmd.diagram_timeout_for(self.source, []), pdfmd.DIAGRAM_TIMEOUT)
            self.assertEqual(pdfmd.resolve_backup_options(self.source, [], None)["pdfs"], 0)
            with memory.scope():
                memory.set_limit(self.source, [])
                self.assertEqual(os.environ[memory.ENV], "")
        for key in ("diagram-timeout", "backup.pdfs", "pandoc-memory"):
            self.assertEqual(errors.getvalue().count(key), 1, errors.getvalue())

    def test_nan_cannot_replace_the_ceiling(self):
        from pdfmd_config.limits import resolve

        self.configure("{diagram-timeout: 8}")
        self.put("{diagram-timeout: .nan}")
        with mock.patch.dict(os.environ, self.env), contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(resolve(self.source, [], "diagram-timeout", 120, float), 8)
            self.assertIn("diagram-timeout must be finite and in range", errors.getvalue())

    def test_trust_is_per_source_and_resolved(self):
        from pdfmd_config.limits import resolve
        self.configure("{diagram-timeout: 8}")
        self.put("{}")
        outside = self.root / "outside.yaml"
        outside.write_text("pdfmd-options: {diagram-timeout: 10}\n", encoding="utf-8")
        self.trust()
        with mock.patch.dict(os.environ, self.env), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(resolve(self.source, [outside], "diagram-timeout", 120, float), 8)
            self.put("{diagram-timeout: 10}")
            self.assertEqual(resolve(self.source, [], "diagram-timeout", 120, float), 10)

    def test_warning_trust_command_covers_external_metadata_and_document(self):
        from pdfmd_config.limits import resolve
        self.configure("{diagram-timeout: 8}")
        self.put("{}")
        outside = self.root / "metadata" / "outside.yaml"
        outside.parent.mkdir()
        outside.write_text("pdfmd-options: {diagram-timeout: 10}\n", encoding="utf-8")
        token = str(self.root)
        with mock.patch.dict(os.environ, self.env), contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(resolve(self.source, [outside], "diagram-timeout", 120, float), 8)
            self.assertIn(token, errors.getvalue())
            self.assertIn("review before trusting", errors.getvalue())
            self.assertIn("narrowest shared folder", errors.getvalue())
            self.assertNotIn(str(outside.parent), errors.getvalue().split("--trust")[-1])
        self.trust(self.root)
        with mock.patch.dict(os.environ, self.env):
            self.assertEqual(resolve(self.source, [outside], "diagram-timeout", 120, float), 10)

    def test_embed_and_header_limits_are_named_permissions(self):
        from pdfmd_config.limits import PERMISSIONS, PREFIX

        for name in ("allow-document-embed-depth", "allow-document-embed-max-bytes", "allow-document-header-max-kib",
                     "allow-document-wikilink-embed-depth"):
            with self.subTest(name=name):
                self.assertTrue(name.startswith(PREFIX))
                self.assertIn(name[len(PREFIX):], PERMISSIONS)

    def test_worker_state_has_an_empty_default_permission(self):
        self.assertEqual(pdfmd.worker_state()["ALLOW_DOCUMENT_LIMITS_CLI"], ())

    def test_scope_does_not_load_for_version(self):
        code = ("import sys; import pdfmd; sys.argv = ['pdfmd', '--version']; "
                "pdfmd.main()")
        # The main entry catches SystemExit only at the caller, so print the module state there.
        code = "try:\n    " + code + "\nexcept SystemExit:\n    print('pdfmd_config.limits' in sys.modules)"
        done = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=self.env,
                              capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(done.stdout.splitlines()[-1], "False")

    @unittest.skipUnless(shutil.which("pandoc"), "needs Pandoc")
    def test_project_permission_is_ignored_and_mute_works(self):
        self.put("{allow-document-diagram-timeout: true}")
        folder = self.project / ".pdfmd"
        folder.mkdir()
        (folder / "config.yaml").write_text("options: {allow-document-pandoc-memory: true}\n", encoding="utf-8")
        done = self.command(self.source, "-t", "html", "--no-stamp", "--json")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(done.stderr.count("cannot grant permission"), 2, done.stderr)
        self.assertIn("document-limit-permission", done.stdout)
        muted = self.command(self.source, "-t", "html", "--no-stamp", "--mute", "document-limit-permission")
        self.assertEqual(muted.returncode, 0, muted.stdout + muted.stderr)
        self.assertNotIn("cannot grant permission", muted.stderr)


if __name__ == "__main__":
    unittest.main()
