"""Unit tests for MDZip link resolution (`lib/pdfmd_mdz/links.py`) and save filters (`lib/pdfmd_mdz/filters.py`)."""

from __future__ import annotations

import json
import sys
import tempfile
import unicodedata
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "vendor" / "mdzip-spec" / "fixtures"
sys.path.insert(0, str(ROOT))
import pdfmd  # noqa: E402,F401
from pdfmd_mdz import filters, links  # noqa: E402


def load_json(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class LinkFixtureTests(unittest.TestCase):
    def test_all_spec_link_resolution_cases(self):
        data = load_json("link-resolution-cases.json")
        host = links.HostModel.from_fixture(data["host"])
        cases = data["cases"]
        self.assertGreater(len(cases), 40)
        for case in cases:
            with self.subTest(name=case["name"]):
                raw_origin = case["from"]
                origin = links.LinkOrigin(
                    archive=raw_origin.get("archive"),
                    path=raw_origin.get("path"),
                    host=raw_origin.get("host"),
                )
                raw_ctx = case.get("context") or {}
                ctx_kwargs: dict = {}
                if "hostLocation" in raw_ctx:
                    ctx_kwargs["host_location"] = raw_ctx["hostLocation"]
                if "outsideLinks" in raw_ctx:
                    ctx_kwargs["outside_links"] = raw_ctx["outsideLinks"]
                if "intoArchiveLinks" in raw_ctx:
                    ctx_kwargs["into_archive_links"] = raw_ctx["intoArchiveLinks"]
                if "trustRoot" in raw_ctx:
                    ctx_kwargs["trust_root"] = raw_ctx["trustRoot"]
                if "allowedPaths" in raw_ctx:
                    ctx_kwargs["allowed_paths"] = tuple(raw_ctx["allowedPaths"])
                if "loadOutsideResources" in raw_ctx:
                    ctx_kwargs["load_outside_resources"] = raw_ctx["loadOutsideResources"]
                ctx = links.LinkContext(**ctx_kwargs) if ctx_kwargs else None
                use = case.get("use", "navigate")
                got = links.resolve_link(case["link"], origin, host, context=ctx, use=use)
                expected = case["expected"]
                self.assertEqual(got.kind, expected["kind"])
                self.assertEqual(got.entry, expected.get("entry"))
                self.assertEqual(got.path, expected.get("path"))
                self.assertEqual(got.archive, expected.get("archive"))
                self.assertEqual(got.fragment, expected.get("fragment"))
                if "reason" in expected:
                    self.assertEqual(got.reason, expected["reason"])


class LinkEdgeCaseTests(unittest.TestCase):
    def setUp(self):
        self.host = links.HostModel(
            files=frozenset({
                "MyVault/Notes.md",
                "MyVault/photo.png",
                "MyVault/Folder.mdz/readme.md",
                "Secrets/key.txt",
            }),
            directories=frozenset({"MyVault", "MyVault/Folder.mdz", "Secrets"}),
            archives={
                "MyVault/Project.mdz": links.ArchiveEntrySet(
                    entries=(
                        "index.md",
                        unicodedata.normalize("NFC", "caf\u00e9.md"),
                        "chapters/intro.md",
                        "images/logo.png",
                    ),
                    entry_point="index.md",
                ),
                "MyVault/Other.mdz": links.ArchiveEntrySet(
                    entries=("index.md", "guide.md", "inner.mdz"),
                    entry_point="index.md",
                ),
                "Secrets/Hidden.mdz": links.ArchiveEntrySet(
                    entries=("index.md",),
                    entry_point="index.md",
                ),
            },
            trust_root="MyVault",
        )

    def test_nfc_normalization_matches_nfd_link(self):
        nfd = unicodedata.normalize("NFD", "caf\u00e9.md")
        got = links.resolve_link(
            nfd,
            links.LinkOrigin(archive="MyVault/Project.mdz", path="index.md"),
            self.host,
        )
        self.assertEqual(got.kind, "internal")
        self.assertEqual(got.entry, unicodedata.normalize("NFC", "caf\u00e9.md"))

    def test_encoded_backslash_and_nul_are_invalid(self):
        origin = links.LinkOrigin(archive="MyVault/Project.mdz", path="index.md")
        for bad in ("a%5Cb.md", "a%00b.md", "a%2Fb.md", "a%0Ab.md", "a%7Fb.md", "a%C2%85b.md"):
            with self.subTest(bad=bad):
                got = links.resolve_link(bad, origin, self.host)
                self.assertEqual(got.kind, "unresolved")
                self.assertEqual(got.reason, "invalid")

    def test_explicit_none_trust_root_overrides_host_trust_root(self):
        origin = links.LinkOrigin(archive="MyVault/Project.mdz", path="index.md")
        ctx = links.LinkContext(trust_root=None)
        got = links.resolve_link("../Notes.md", origin, self.host, context=ctx)
        self.assertEqual(got.kind, "unresolved")
        self.assertEqual(got.reason, "denied")

    def test_default_context_inherits_host_trust_root(self):
        origin = links.LinkOrigin(archive="MyVault/Project.mdz", path="index.md")
        got = links.resolve_link("../Notes.md", origin, self.host)
        self.assertEqual(got.kind, "host")
        self.assertEqual(got.path, "MyVault/Notes.md")

    def test_embed_into_another_archive_allowed_when_enabled_and_trusted(self):
        origin = links.LinkOrigin(archive="MyVault/Project.mdz", path="index.md")
        ctx = links.LinkContext(load_outside_resources=True)
        got = links.resolve_link("../Other.mdz/guide.md", origin, self.host, context=ctx, use="embed")
        self.assertEqual(got.kind, "archive")
        self.assertEqual(got.archive, "MyVault/Other.mdz")
        self.assertEqual(got.entry, "guide.md")

    def test_embed_into_untrusted_archive_denied_even_when_enabled(self):
        origin = links.LinkOrigin(archive="MyVault/Project.mdz", path="index.md")
        ctx = links.LinkContext(load_outside_resources=True)
        got = links.resolve_link("../../Secrets/Hidden.mdz/index.md", origin, self.host, context=ctx, use="embed")
        self.assertEqual(got.kind, "unresolved")
        self.assertEqual(got.reason, "denied")

    def test_embed_same_host_origin_inside_trust_root(self):
        origin = links.LinkOrigin(host="MyVault/Notes.md")
        got = links.resolve_link("photo.png", origin, self.host, use="embed")
        self.assertEqual(got.kind, "host")
        self.assertEqual(got.path, "MyVault/photo.png")

    def test_url_schemes(self):
        origin = links.LinkOrigin(archive="MyVault/Project.mdz", path="index.md")
        for url in ("https://example.com/a", "mailto:user@example.com", "data:image/png;base64,AA==", "custom+scheme:foo"):
            with self.subTest(url=url):
                got = links.resolve_link(url, origin, self.host)
                self.assertEqual(got.kind, "url")

    def test_windows_drive_paths_are_invalid_not_urls(self):
        origin = links.LinkOrigin(archive="MyVault/Project.mdz", path="index.md")
        for path in ("C:/Users/example/far.png", "d:\\away\\far.png"):
            with self.subTest(path=path):
                got = links.resolve_link(path, origin, self.host)
                self.assertEqual((got.kind, got.reason), ("unresolved", "invalid"))

    def test_host_fragment_only_and_query_only(self):
        origin = links.LinkOrigin(host="MyVault/Notes.md")
        frag = links.resolve_link("#sec-1", origin, self.host)
        self.assertEqual(frag.kind, "host")
        self.assertEqual(frag.path, "MyVault/Notes.md")
        self.assertEqual(frag.fragment, "sec-1")
        qry = links.resolve_link("?raw=1", origin, self.host)
        self.assertEqual(qry.kind, "host")
        self.assertEqual(qry.path, "MyVault/Notes.md")
        self.assertIsNone(qry.fragment)

    def test_allowed_paths_does_not_bypass_embed_outside_trust_root(self):
        origin = links.LinkOrigin(archive="MyVault/Project.mdz", path="index.md")
        ctx = links.LinkContext(allowed_paths=("Secrets/key.txt",), load_outside_resources=True)
        got = links.resolve_link("../../Secrets/key.txt", origin, self.host, context=ctx, use="embed")
        self.assertEqual(got.kind, "unresolved")
        self.assertEqual(got.reason, "denied")


class FilesystemHostTests(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.root = Path(holder.name).resolve()
        (self.root / "MyVault" / "Folder.mdz").mkdir(parents=True)
        (self.root / "MyVault" / "Folder.mdz" / "readme.md").write_text("# dir\n", encoding="utf-8")
        (self.root / "MyVault" / "Notes.md").write_text("# notes\n", encoding="utf-8")
        (self.root / "Secrets").mkdir()
        (self.root / "Secrets" / "key.txt").write_text("secret\n", encoding="utf-8")

        proj = self.root / "MyVault" / "Project.mdz"
        with zipfile.ZipFile(proj, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("index.md", "# index\n")
            zf.writestr("chapters/intro.md", "# intro\n")

        upper = self.root / "MyVault" / "Upper.MDZ"
        with zipfile.ZipFile(upper, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("manifest.json", json.dumps({"spec": {"version": "1.2.2"}, "entryPoint": "guide.md"}))
            zf.writestr("guide.md", "# guide\n")

    def test_filesystem_host_resolves_files_dirs_and_archives(self):
        host = links.FilesystemHost(self.root, trust_root=self.root / "MyVault")
        origin = links.LinkOrigin(archive="MyVault/Project.mdz", path="index.md")

        # Real directory named *.mdz is treated as an ordinary directory, not an archive
        got_dir = links.resolve_link("../Folder.mdz/readme.md", origin, host)
        self.assertEqual(got_dir.kind, "host")
        self.assertEqual(got_dir.path, "MyVault/Folder.mdz/readme.md")

        # Internal link resolves inside the real .mdz
        got_internal = links.resolve_link("chapters/intro.md", origin, host)
        self.assertEqual(got_internal.kind, "internal")
        self.assertEqual(got_internal.entry, "chapters/intro.md")

        # Cross-archive link to Upper.MDZ uses manifest entryPoint
        got_upper = links.resolve_link("../Upper.MDZ", origin, host)
        self.assertEqual(got_upper.kind, "archive")
        self.assertEqual(got_upper.archive, "MyVault/Upper.MDZ")
        self.assertEqual(got_upper.entry, "guide.md")

        # Trust boundary blocks Secrets/key.txt and reports the denied target
        got_secret = links.resolve_link("../../Secrets/key.txt", origin, host)
        self.assertEqual(got_secret.kind, "unresolved")
        self.assertEqual(got_secret.reason, "denied")
        self.assertEqual(got_secret.target, "Secrets/key.txt")

    def test_denied_reports_target_and_allowed_paths_unlocks_navigate_only(self):
        host = links.FilesystemHost(self.root)
        origin = links.LinkOrigin(archive="MyVault/Project.mdz", path="index.md")
        ctx = links.LinkContext(into_archive_links=False, trust_root=None)

        denied = links.resolve_link("../Notes.md#sec", origin, host, context=ctx)
        self.assertEqual((denied.kind, denied.reason, denied.path, denied.target), ("unresolved", "denied", None, "MyVault/Notes.md"))

        allowed_ctx = links.LinkContext(into_archive_links=False, trust_root=None, allowed_paths=(denied.target,))
        opened = links.resolve_link("../Notes.md#sec", origin, host, context=allowed_ctx)
        self.assertEqual((opened.kind, opened.path, opened.fragment), ("host", "MyVault/Notes.md", "sec"))

        # Allowing one target never unlocks another target or an embed
        other = links.resolve_link("../../Secrets/key.txt", origin, host, context=allowed_ctx)
        self.assertEqual((other.kind, other.reason, other.target), ("unresolved", "denied", "Secrets/key.txt"))
        embed = links.resolve_link("../Notes.md", origin, host, context=allowed_ctx, use="embed")
        self.assertEqual((embed.kind, embed.reason), ("unresolved", "denied"))

        # Another .mdz is denied with its archive path as target, and unsupported even if allowed
        arc_denied = links.resolve_link("../Upper.MDZ/guide.md", origin, host, context=ctx)
        self.assertEqual((arc_denied.kind, arc_denied.reason, arc_denied.target), ("unresolved", "denied", "MyVault/Upper.MDZ"))
        arc_ctx = links.LinkContext(into_archive_links=False, trust_root=None, allowed_paths=(arc_denied.target,))
        arc_res = links.resolve_link("../Upper.MDZ/guide.md", origin, host, context=arc_ctx)
        self.assertEqual((arc_res.kind, arc_res.reason), ("unresolved", "unsupported"))

        # Missing target still reports the denied target before allowance, then not-found after
        missing = links.resolve_link("../Missing.md", origin, host, context=ctx)
        self.assertEqual((missing.kind, missing.reason, missing.target), ("unresolved", "denied", "MyVault/Missing.md"))
        missing_after = links.resolve_link(
            "../Missing.md",
            origin,
            host,
            context=links.LinkContext(into_archive_links=False, trust_root=None, allowed_paths=(missing.target,)),
        )
        self.assertEqual((missing_after.kind, missing_after.reason), ("unresolved", "not-found"))


class FilterTests(unittest.TestCase):
    def test_all_spec_create_filter_cases(self):
        cases = load_json("create-filter-cases.json")
        self.assertGreaterEqual(len(cases), 3)
        for case in cases:
            with self.subTest(name=case["name"]):
                included, excluded = filters.filter_paths(case["inputPaths"], case["filters"])
                self.assertEqual(included, case["expectedIncluded"])
                self.assertEqual(excluded, case["expectedExcluded"])

    def test_default_filters_constant_matches_fixture(self):
        cases = load_json("create-filter-cases.json")
        self.assertEqual(filters.DEFAULT_MDZIP_FILTERS, tuple(cases[0]["filters"]))

    def test_double_star_variants(self):
        self.assertTrue(filters.match_filter("README.md", "**/*.md"))
        self.assertTrue(filters.match_filter("a/b/c.md", "**/*.md"))
        self.assertTrue(filters.match_filter("docs/a.md", "docs/**"))
        self.assertTrue(filters.match_filter("docs", "docs/**"))
        self.assertTrue(filters.match_filter("anything/at/all.txt", "**"))
        self.assertFalse(filters.match_filter("a/b.png", "*.png"))
        self.assertTrue(filters.match_filter("a.png", "?.png"))
        self.assertFalse(filters.match_filter("ab.png", "?.png"))
        self.assertTrue(filters.match_filter("file[1].md", "file[1].md"))


if __name__ == "__main__":
    unittest.main()
