"""`backup: {keep: N}` says what `pdfs: N` says (v3.32.43, entry 3do): the newest N, 0 none, a negative number every one, the default every
one; and `backups:` is a second spelling of the `backup:` key."""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "lib"))

os.environ["PDFMD_CONFIG"] = ""
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="pdfmd-test-config-")
os.environ["APPDATA"] = os.environ["XDG_CONFIG_HOME"]

import pdfmd  # noqa: E402
from test_document_limits import LimitProject  # noqa: E402


class Keep(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.md = self.dir / "report.md"

    def document(self, backup: str, key: str = "backup") -> None:
        self.md.write_text(f"---\ntitle: T\npdfmd-options:\n  {key}: {backup}\n---\n\ntext\n", encoding="utf-8")

    def options(self) -> dict:
        return pdfmd.resolve_backup_options(self.md, [], None)

    def copies(self) -> list[str]:
        folder = self.dir / ".backups"
        return sorted(path.name for path in folder.iterdir()) if folder.is_dir() else []

    def back_up(self, times: int) -> None:
        """`times` edits, each backed up; the source's mtime is moved on so that two copies never share a second."""
        for number in range(times):
            self.md.write_text(self.md.read_text(encoding="utf-8").split("\n\ntext")[0] + f"\n\ntext {number}\n", encoding="utf-8")
            stamp = (datetime(2026, 11, 5, 10, 0, 0) + timedelta(minutes=number)).timestamp()
            os.utime(self.md, (stamp, stamp))
            with contextlib.redirect_stdout(io.StringIO()):
                pdfmd.backup_after_success(self.md, [], None, False)

    def test_the_default_keeps_every_copy(self):
        self.document("true")
        self.assertLess(self.options()["keep"], 0)
        self.back_up(4)
        self.assertEqual(len(self.copies()), 4)

    def test_the_default_name_ends_in_the_type_and_bak(self):
        self.document("true")
        self.back_up(1)
        name, = self.copies()
        self.assertRegex(name, r"^report\.\d{8}-\d{6}\.md\.bak$")
        taken = datetime(2026, 11, 5, 10, 0, 0)
        for source, first, second in (("report.md", "report.20261105-100000.md.bak", "report.20261105-100000-2.md.bak"),
                                      ("my.notes.tex", "my.notes.20261105-100000.tex.bak", "my.notes.20261105-100000-2.tex.bak"),
                                      ("Makefile", "Makefile.20261105-100000.bak", "Makefile.20261105-100000-2.bak")):
            with self.subTest(source=source), tempfile.TemporaryDirectory() as tmp:
                folder, path = Path(tmp), Path(tmp) / source
                for number, want in enumerate((first, second)):
                    with mock.patch("pdfmd_history.record.datetime") as clock:
                        clock.now.return_value = taken
                        target = pdfmd.backup_target(folder, pdfmd.backup_template("typed"), path, options={})
                    self.assertEqual(target.name, want)
                    target.write_text(want, encoding="utf-8")
                    os.utime(target, (taken.timestamp() + number,) * 2)      # copies of one second are told apart by the source's own time
                every, plain = pdfmd.backup_snapshots(folder, path, pdfmd.backup_template("compact"))
                self.assertEqual(([one.name for one in every], len(plain)), ([first, second], 2), "read whatever the format is now")

    def test_copies_of_the_older_default_count_and_are_pruned(self):
        self.document("{enabled: true, keep: 2}")
        old = self.dir / ".backups" / "report.md.bak.20260924091500"
        old.parent.mkdir()
        old.write_text(self.md.read_text(encoding="utf-8"), encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            pdfmd.backup_after_success(self.md, [], None, False)
        self.assertEqual(self.copies(), [old.name], "unchanged since the older copy: no new one")
        self.back_up(2)
        self.assertNotIn(old.name, self.copies())
        self.assertEqual(len(self.copies()), 2)

    def test_n_keeps_the_newest_n(self):
        self.document("{enabled: true, keep: 2}")
        self.back_up(4)
        self.assertEqual(len(self.copies()), 2)

    def test_zero_makes_no_copy_and_deletes_none(self):
        self.document("{enabled: true}")
        self.back_up(2)
        self.assertEqual(len(self.copies()), 2)
        self.document("{enabled: true, keep: 0}")
        self.back_up(2)
        self.assertEqual(len(self.copies()), 2, "0 stops the copies; what was kept stays")

    def test_the_words_and_a_negative_number(self):
        for given, want in (("all", -1), ("-5", -5), ("none", 0), ("off", 0), ("0", 0), ("12", 12)):
            self.document("{enabled: true, keep: %s}" % given)
            self.assertEqual(self.options()["keep"], want, given)

    def test_a_wrong_value_is_refused_with_its_name(self):
        self.document("{enabled: true, keep: many}")
        with self.assertRaises(SystemExit) as raised:
            self.options()
        self.assertIn("backup.keep", str(raised.exception))

    def test_an_empty_value_is_no_setting(self):
        for given in ("{enabled: true, keep: }", "{enabled: true, keep: ~}", "{enabled: true, pdfs: ~}"):
            self.document(given)
            options = self.options()
            self.assertEqual((options["keep"], options["pdfs"]), (-1, 0), given)

    def test_backups_is_a_second_spelling_of_backup(self):
        self.document("{keep: 7, pdfs: 3}", key="backups")
        options = self.options()
        self.assertEqual((options["enabled"], options["keep"], options["pdfs"]), (True, 7, 3))
        self.document("true", key="backups")
        self.assertTrue(self.options()["enabled"])

    def test_backup_wins_where_both_are_set(self):
        self.md.write_text("---\ntitle: T\npdfmd-options:\n  backup: {keep: 2}\n  backups: {keep: 9, pdfs: 4}\n---\n\ntext\n", encoding="utf-8")
        options = self.options()
        self.assertEqual((options["keep"], options["pdfs"]), (2, 4), "field by field, `backup` first")


class KeepLimit(LimitProject):
    def test_global_backup_retention_uses_the_smallest_counts(self):
        from pdfmd_config.limits import scope

        install = self.root / "install.yaml"
        install.write_text("options: {backup: {keep: all, pdfs: 6}}\n", encoding="utf-8")
        self.configure("{backup: {keep: 2, pdfs: 0}}")
        self.put("{}")
        with mock.patch.dict(os.environ, self.env), \
                mock.patch("pdfmd_config.install_config_path", return_value=install), scope():
            options = pdfmd.resolve_backup_options(self.source, [], None)
        self.assertEqual((options["keep"], options["pdfs"]), (2, 0))

    def test_conflicting_global_counts_report_on_the_first_extra_prune(self):
        from pdfmd_config.limits import scope
        from pdfmd_log import chatter_scope

        install = self.root / "install.yaml"
        install.write_text("options: {backup: {keep: all}}\n", encoding="utf-8")
        self.configure("{backup: {keep: 2}}")
        folder = self.project / ".backups"
        folder.mkdir()
        milestone = folder / "doc.md.before-submission.20010101-000000.bak"
        milestone.write_text("Milestone", encoding="utf-8")
        snapshots = []
        with mock.patch.dict(os.environ, self.env), \
                mock.patch("pdfmd_config.install_config_path", return_value=install), \
                chatter_scope("normal", frozenset()), contextlib.redirect_stdout(io.StringIO()):
            for number in range(3):
                self.put(f"{{backup: true, test-revision: {number}}}")
                with scope(), contextlib.redirect_stderr(io.StringIO()) as notes:
                    pdfmd.backup_after_success(self.source, [], None, False)
                every, plain = pdfmd.backup_snapshots(folder, self.source, pdfmd.backup_template("compact"))
                self.assertIn(milestone, every)
                self.assertNotIn(milestone, plain)
                self.assertEqual(len(plain), min(number + 1, 2))
                snapshots.append(notes.getvalue())
        self.assertEqual(snapshots[:2], ["", ""])
        self.assertEqual(snapshots[2].count("backup-retention-pruned"), 1, snapshots[2])
        self.assertIn("backup.keep: 2", snapshots[2])
        self.assertIn(pdfmd.display_path(self.config), snapshots[2])
        self.assertIn("--setup", snapshots[2])
        self.assertEqual(milestone.read_text(encoding="utf-8"), "Milestone")

    def test_project_cannot_keep_unlimited_source_copies(self):
        self.assert_policy("backup.keep", "{backup: {keep: 2}}", "{backup: {keep: 0}}",
                           "{backups: {keep: all}}", (2, 0, -1),
                           lambda: pdfmd.resolve_backup_options(self.source, [], None)["keep"])

    def test_build_clamps_source_backup_retention(self):
        self.configure("{backup: {keep: 2}}")
        self.put("{backup: {keep: 20}}")
        self.assert_clamped_build("backup.keep", "--backup")
        self.assertTrue((self.project / ".backups").is_dir())


class BackupPaths(LimitProject):
    def test_explicit_global_root_stays_approved_below_empty_shorthand(self):
        from pdfmd_config.limits import scope

        install = self.root / "install.yaml"
        install.write_text('options: {backup: ""}\n', encoding="utf-8")
        approved = self.root / "approved"
        other = self.root / "other"
        approved.mkdir()
        other.mkdir()
        self.configure("{backup: ../approved}")
        self.put("{}")
        legacy = self.project / "backups"
        try:
            legacy.symlink_to(approved, target_is_directory=True)
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"symlinks unavailable: {error}")
        with mock.patch.dict(os.environ, self.env), \
                mock.patch("pdfmd_config.install_config_path", return_value=install):
            with scope(), contextlib.redirect_stderr(io.StringIO()) as notes:
                options = pdfmd.resolve_backup_options(self.source, [], None)
                self.assertEqual(pdfmd.backup_directory(self.source, options).resolve(), approved)
                self.assertNotIn("ignored backup.dir", notes.getvalue())
            legacy.unlink()
            legacy.symlink_to(other, target_is_directory=True)
            with scope(), contextlib.redirect_stderr(io.StringIO()) as notes:
                options = pdfmd.resolve_backup_options(self.source, [], None)
                self.assertEqual(pdfmd.backup_directory(self.source, options), self.project / ".backups")
                self.assertEqual(notes.getvalue().count("ignored backup.dir"), 1)

    def test_global_empty_shorthand_enables_backups_without_approving_discovery(self):
        from pdfmd_config.limits import scope

        outside = self.root / "outside"
        outside.mkdir()
        link = self.project / "backups"
        link.mkdir()
        self.put("{}")
        self.configure('{backup: ""}')
        with mock.patch.dict(os.environ, self.env), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(pdfmd.backup_before_edit(self.source).parent, link)
            for snapshot in link.iterdir():
                snapshot.unlink()
            link.rmdir()
            try:
                link.symlink_to(outside, target_is_directory=True)
            except (OSError, NotImplementedError) as error:
                self.skipTest(f"symlinks unavailable: {error}")
            with scope(), contextlib.redirect_stderr(io.StringIO()) as log:
                pdfmd.backup_after_success(self.source, [], None, False)
                self.assertEqual(list(outside.iterdir()), [])
                self.assertEqual(len(list((self.project / ".backups").iterdir())), 1)
                self.assertEqual(log.getvalue().count("ignored backup.dir 'backups'"), 1)
                self.assertIn("--trust", log.getvalue())
                self.assertIn("Set backup.dir in the user config or --setup", log.getvalue())
            with scope():
                self.configure('{backup: backups}')
                # The explicit user path still approves the otherwise discovered directory.
                self.assertEqual(pdfmd.backup_before_edit(self.source).parent.resolve(), outside)

    def test_default_and_legacy_backup_directories_require_containment(self):
        from pdfmd_config.limits import scope

        self.put("{backup: {pdfs: 1}}")
        pdf = self.project / "doc.pdf"
        pdf.write_bytes(b"PDF snapshot stand-in")
        for name in (".backups", "backups"):
            outside = self.root / f"outside-{name.lstrip('.')}-{len(name)}"
            outside.mkdir()
            link = self.project / name
            try:
                link.symlink_to(outside, target_is_directory=True)
            except (OSError, NotImplementedError) as error:
                self.skipTest(f"symlinks unavailable: {error}")
            try:
                with self.subTest(name=name), mock.patch.dict(os.environ, self.env), scope(), \
                        contextlib.redirect_stderr(io.StringIO()) as log, contextlib.redirect_stdout(io.StringIO()):
                    pdfmd.backup_after_success(self.source, [], True, False)
                    pdfmd.backup_pdf_after_success(self.source, pdf, [], True, False)
                    snapshot = pdfmd.backup_before_edit(self.source)
                    self.assertFalse(list(outside.iterdir()))
                    self.assertEqual(log.getvalue().count("ignored backup.dir"), 1)
                    if name == ".backups":
                        self.assertIsNone(snapshot)
                    else:
                        self.assertEqual(snapshot.parent, self.project / ".backups")
            finally:
                link.unlink()

    def test_discovered_directory_works_with_folder_trust_or_an_inside_target(self):
        outside = self.root / "outside"
        inside = self.project / "snapshots"
        for folder in (inside, outside):
            folder.mkdir()
        self.put("{}")
        link = self.project / "backups"
        try:
            link.symlink_to(inside, target_is_directory=True)
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"symlinks unavailable: {error}")
        with mock.patch.dict(os.environ, self.env):
            self.assertEqual(pdfmd.backup_before_edit(self.source).parent.resolve(), inside.resolve())
            link.unlink()
            link.symlink_to(outside, target_is_directory=True)
            self.trust()
            self.assertEqual(pdfmd.backup_before_edit(self.source).parent.resolve(), outside.resolve())

    def test_an_outside_fallback_is_unusable_and_disabled_backups_do_not_check_it(self):
        from pdfmd_config.limits import scope

        outside = self.root / "outside"
        outside.mkdir()
        try:
            (self.project / ".backups").symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"symlinks unavailable: {error}")

        self.put("{backup: {dir: ../requested, pdfs: 1}}")
        pdf = self.project / "doc.pdf"
        pdf.write_bytes(b"PDF snapshot stand-in")
        with mock.patch.dict(os.environ, self.env), contextlib.redirect_stdout(io.StringIO()):
            with self.subTest("disabled"), scope(), contextlib.redirect_stderr(io.StringIO()) as log:
                pdfmd.backup_after_success(self.source, [], False, False)
                self.assertNotIn("ignored backup.dir", log.getvalue())
            with self.subTest("fallback"), scope(), contextlib.redirect_stderr(io.StringIO()) as log:
                pdfmd.backup_after_success(self.source, [], None, False)
                pdfmd.backup_pdf_after_success(self.source, pdf, [], None, False)
                self.assertFalse(list(outside.iterdir()))
                self.assertEqual(log.getvalue().count("ignored backup.dir"), 1)
                self.assertIn(".backups/", log.getvalue())
                self.assertIn("--trust", log.getvalue())
                self.assertIn("--setup", log.getvalue())
            with scope(), contextlib.redirect_stderr(io.StringIO()):
                self.assertIsNone(pdfmd.backup_before_edit(self.source))
                self.assertFalse(list(outside.iterdir()))
            cli = pdfmd.backup_before_edit(self.source, cli_directory=outside)
            self.assertEqual(cli.parent, outside)
            self.configure("{backup: {dir: ../outside}}")
            self.put("{}")
            self.assertEqual(pdfmd.backup_before_edit(self.source).parent.resolve(), outside)
            self.put("{backup: {dir: .backups}}")
            self.trust()
            self.assertEqual(pdfmd.backup_before_edit(self.source).parent.resolve(), outside)

    def test_project_paths_fall_back_but_user_paths_and_trust_work(self):
        outside = self.root / "outside"
        (self.project / "backups").mkdir()  # a refusal uses .backups even when a legacy name exists
        local = self.project / ".pdfmd"
        local.mkdir()
        folder_config = local / "config.yaml"
        native_expand = os.path.expanduser
        def expand(path):
            return str(outside) if path == "~/snapshots" else native_expand(path)

        with mock.patch.dict(os.environ, self.env), mock.patch("os.path.expanduser", side_effect=expand):
            for layer in ("document", "folder", "metadata"):
                for path in (str(outside), "../outside", "~/snapshots", "inside"):
                    with self.subTest(layer=layer, path=path), contextlib.redirect_stderr(io.StringIO()) as log:
                        options = f'{{backup: {{enabled: true, dir: {json.dumps(path)}, format: dashed}}}}'
                        linked = []
                        self.put(options if layer == "document" else "{}")
                        folder_config.write_text(f"options: {options if layer == 'folder' else '{}'}\n", encoding="utf-8")
                        if layer == "metadata":
                            metadata = self.project / "doc.yaml"
                            metadata.write_text(f"pdfmd-options: {options}\n", encoding="utf-8")
                            linked.append(metadata)
                        pdfmd.folder_walk.cache_clear()
                        result = pdfmd.resolve_backup_options(self.source, linked, True, "stem")
                        expected = self.project / ("inside" if path == "inside" else ".backups")
                        self.assertEqual(pdfmd.backup_directory(self.source, result), expected)
                        self.assertEqual(result["format"], "stem")
                        self.assertEqual("ignored backup.dir" in log.getvalue(), path != "inside")
                        self.assertEqual(pdfmd.resolve_backup_options(self.source, linked, None)["format"], "dashed")
            self.put("{}")
            self.configure(f'{{backup: {{dir: {json.dumps(str(outside))}, format: dashed}}}}')
            config = pdfmd.resolve_backup_options(self.source, [], True)
            self.assertEqual(pdfmd.backup_directory(self.source, config), outside)
            self.assertEqual(config["format"], "dashed")
            self.put("{backup: {dir: ../outside/subfolder}}")
            config = pdfmd.resolve_backup_options(self.source, [], True)
            self.assertEqual(pdfmd.backup_directory(self.source, config).resolve(), outside / "subfolder")
            self.put("{backup: {dir: ../trusted}}")
            self.trust()
            config = pdfmd.resolve_backup_options(self.source, [], True)
            self.assertEqual(pdfmd.backup_directory(self.source, config).resolve(), self.root / "trusted")

    def test_fix_tables_keeps_the_snapshot_inside_with_a_symlink_or_format(self):
        outside = self.root / "outside"
        outside.mkdir()
        try:
            (self.project / "shortcut").symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"symlinks unavailable: {error}")
        for field, value in (("dir", "shortcut"), ("format", "../../outside/{stem}-%Y.bak")):
            with self.subTest(field=field):
                body = (f'---\npdfmd-options: {{backup: {{{field}: "{value}"}}}}\n---\n\n'
                        "| Name | Result |\n|---|---|\n| Alpha | Beta | Extra |\n")
                self.source.write_text(body, encoding="utf-8")
                done = self.command("--fix-tables", self.source, "--from", "markdown", "--table-repair", "widest")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertEqual(done.stderr.count(f"ignored backup.{field}"), 1, done.stdout + done.stderr)
                if field == "format":
                    self.assertNotIn("--backup-format", done.stderr)
                self.assertFalse(list(outside.iterdir()))
                self.assertNotEqual(self.source.read_text(encoding="utf-8"), body)
                self.assertIn(body, [path.read_text(encoding="utf-8")
                                     for path in (self.project / ".backups").iterdir()])


if __name__ == "__main__":
    unittest.main()
