"""STIX Two falls back to copies in two repositories when its CTAN archive cannot be fetched (no network: every opener is a stand-in)."""

import hashlib
import io
import ssl
import sys
import tempfile
import unittest
import urllib.error
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "lib"))

from pdfmd_setup import registry  # noqa: E402
from pdfmd_unicode import fonts, install  # noqa: E402
from pdfmd_unicode.download import DEFAULT_RETRIES  # noqa: E402

CTAN = "https://mirrors.ctan.org/fonts/x.zip"
REPO_FONTS = ROOT / "data" / "fonts" / "stix-two"
CERT = urllib.error.URLError(ssl.SSLCertVerificationError("[SSL: CERTIFICATE_VERIFY_FAILED] certificate has expired"))
EXPECTED = {f"STIXTwoText-{style}" for style in ("Regular", "Italic", "Bold", "BoldItalic")} | {"STIXTwoMath-Regular"}


def blob_sha1(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


class Reply:
    def __init__(self, data):
        self.data = data

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return self.data

    def geturl(self):
        return "https://good.mirror.example/x"


def opener_for(answers):
    """`answers` maps a URL to bytes or an exception (an exception is raised every time that URL is asked for)."""
    calls = []

    def opener(request, timeout=None, context=None):
        calls.append(request.full_url)
        answer = answers[request.full_url]
        if isinstance(answer, BaseException):
            raise answer
        return Reply(answer)
    opener.calls = calls
    return opener


class Catalogue(unittest.TestCase):
    package = install.PACKAGES["stix"]

    def test_the_catalogue_has_two_fallback_sets_in_the_agreed_order(self):
        labels = [alternate["label"] for alternate in self.package["alternates"]]
        self.assertEqual(len(labels), 2)
        self.assertIn("pdfmd repository", labels[0])
        self.assertIn("nulabreport", labels[1])

    def test_every_fallback_file_is_pinned_to_a_commit_and_a_blob_checksum(self):
        for alternate in self.package["alternates"]:
            with self.subTest(alternate["label"]):
                self.assertEqual({Path(item["name"]).stem for item in alternate["files"]}, EXPECTED)
                for item in alternate["files"]:
                    self.assertRegex(item["url"], r"^https://raw\.githubusercontent\.com/aliperdehan/[a-z]+/[0-9a-f]{40}/[\w/.-]+$")
                    self.assertRegex(item["git_sha1"], r"^[0-9a-f]{40}$")
                    self.assertTrue(item["url"].endswith("/" + item["name"]), item["url"])
                    self.assertGreater(item["size"], 100_000)

    def test_the_first_fallback_is_the_opentype_files_the_main_source_gives(self):
        main = {item["name"]: item["size"] for item in self.package["files"]}
        first = {item["name"]: item["size"] for item in self.package["alternates"][0]["files"]}
        self.assertEqual(main, first, "the repository copy is the same files as the CTAN archive")

    def test_the_second_fallback_is_truetype(self):
        names = [item["name"] for item in self.package["alternates"][1]["files"]]
        self.assertTrue(all(name.startswith("STIXTwo") and name.endswith(".ttf") for name in names), names)

    def test_the_vendored_files_are_the_ones_the_catalogue_pins(self):
        for item in self.package["alternates"][0]["files"]:
            with self.subTest(item["name"]):
                data = (REPO_FONTS / item["name"]).read_bytes()
                self.assertEqual((len(data), blob_sha1(data)), (item["size"], item["git_sha1"]))

    def test_the_vendored_licence_and_the_readme_are_there(self):
        for name in ("OFL.txt", "README.md"):
            self.assertTrue((REPO_FONTS / name).is_file(), name)
        self.assertIn("SIL OPEN FONT LICENSE", (REPO_FONTS / "OFL.txt").read_text(encoding="utf-8").upper())
        text = (REPO_FONTS / "README.md").read_text(encoding="utf-8")
        for item in self.package["alternates"][0]["files"]:
            self.assertIn(hashlib.sha256((REPO_FONTS / item["name"]).read_bytes()).hexdigest(), text, item["name"])

    def test_the_vendored_files_are_stix_two_and_the_math_one_has_a_math_table(self):
        found = {face.family for name in ("STIXTwoText-Regular.otf", "STIXTwoMath-Regular.otf")
                 for face in fonts.file_faces(REPO_FONTS / name)}
        self.assertEqual(found, {"STIX Two Text", "STIX Two Math"})
        self.assertIn(b"MATH", (REPO_FONTS / "STIXTwoMath-Regular.otf").read_bytes()[:4096])

    def test_the_default_retries_in_the_settings_text_is_the_one_in_the_code(self):
        self.assertIn(f"{DEFAULT_RETRIES} extra tries", registry.UNSET["options.download-retries"])
        self.assertGreater(DEFAULT_RETRIES, 2, "mirrors.ctan.org failed three runs in a row with two extra tries")


class Falling(unittest.TestCase):
    def setUp(self):
        self.otf, self.ttf = b"OTTO-opentype-bytes", b"\x00\x01\x00\x00-truetype-bytes"
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as bundle:
            bundle.writestr("pkg/a.otf", self.otf)        # the archive lacks b.otf: the main source fails half way
        archive = buffer.getvalue()
        self.urls = {"one_a": "https://raw.githubusercontent.com/x/one/" + "1" * 40 + "/a.otf",
                     "one_b": "https://raw.githubusercontent.com/x/one/" + "1" * 40 + "/b.otf",
                     "two_a": "https://raw.githubusercontent.com/x/two/" + "2" * 40 + "/a.ttf",
                     "two_b": "https://raw.githubusercontent.com/x/two/" + "2" * 40 + "/b.ttf"}
        zip_pin = {"zip": CTAN, "zip_sha256": hashlib.sha256(archive).hexdigest()}
        self.package = {
            "title": "T", "license": "OFL-1.1", "homepage": "h", "size": 1, "scripts": ["Latn"],
            "files": ({**zip_pin, "member": "pkg/a.otf", "name": "a.otf", "size": len(self.otf)},
                      {**zip_pin, "member": "pkg/b.otf", "name": "b.otf", "size": 1}),
            "alternates": (
                {"label": "the first copy", "files": (
                    {"url": self.urls["one_a"], "name": "a.otf", "size": len(self.otf), "git_sha1": blob_sha1(self.otf)},
                    {"url": self.urls["one_b"], "name": "b.otf", "size": len(self.otf), "git_sha1": blob_sha1(self.otf)})},
                {"label": "the second copy", "files": (
                    {"url": self.urls["two_a"], "name": "a.ttf", "size": len(self.ttf), "git_sha1": blob_sha1(self.ttf)},
                    {"url": self.urls["two_b"], "name": "b.ttf", "size": len(self.ttf), "git_sha1": blob_sha1(self.ttf)})},
            ),
        }
        self.archive = archive
        real = install.PACKAGES
        install.PACKAGES = {"t": self.package}
        self.addCleanup(lambda: setattr(install, "PACKAGES", real))

    def run_install(self, answers, retries=0):
        opener, log = opener_for({CTAN: self.archive, **answers}), []
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            failed = install.install(["t"], folder, log=log.append, opener=opener, retries=retries)
            files = sorted(path.name for path in (folder / "t").glob("*")) if (folder / "t").is_dir() else []
            manifest = install.read_manifest(folder).get("packages", {}).get("t")
            have = sorted(install.installed(folder))
            licence = (folder / "t" / "LICENSE-pdfmd.txt").read_text(encoding="utf-8") if files else ""
            return failed, files, manifest, have, log, opener.calls, licence

    def complete_main(self):
        """Make the main source work: an archive that holds both files."""
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as bundle:
            bundle.writestr("pkg/a.otf", self.otf)
            bundle.writestr("pkg/b.otf", self.otf)
        self.archive = buffer.getvalue()
        self.package["files"] = tuple({**item, "zip_sha256": hashlib.sha256(self.archive).hexdigest()}
                                      for item in self.package["files"])

    def test_the_main_source_is_used_first_and_the_alternates_are_not_touched(self):
        self.complete_main()
        failed, files, manifest, have, log, calls, licence = self.run_install({})
        self.assertEqual((failed, files, calls), ([], ["LICENSE-pdfmd.txt", "a.otf", "b.otf"], [CTAN]))
        self.assertEqual((manifest["source"], manifest["files"]), (install.MAIN_SOURCE, ["a.otf", "b.otf"]))
        self.assertFalse(any(line.startswith("WARN") for line in log))

    def test_a_failing_main_source_falls_back_to_the_first_copy_and_leaves_no_partial_file(self):
        failed, files, manifest, have, log, calls, licence = self.run_install(
            {self.urls["one_a"]: self.otf, self.urls["one_b"]: self.otf})
        self.assertEqual(failed, [])
        self.assertEqual(files, ["LICENSE-pdfmd.txt", "a.otf", "b.otf"])
        self.assertEqual((manifest["source"], manifest["files"]), ("the first copy", ["a.otf", "b.otf"]))
        self.assertEqual(have, ["t"])
        self.assertIn(install.MAIN_SOURCE, " ".join(line for line in log if line.startswith("WARN")))
        self.assertIn("trying the first copy", " ".join(log))
        self.assertIn("from the first copy", licence)

    def test_when_the_first_copy_fails_too_the_truetype_copy_is_installed_and_recognised(self):
        failed, files, manifest, have, log, calls, licence = self.run_install(
            {self.urls["one_a"]: CERT, self.urls["two_a"]: self.ttf, self.urls["two_b"]: self.ttf})
        self.assertEqual(failed, [])
        self.assertEqual(files, ["LICENSE-pdfmd.txt", "a.ttf", "b.ttf"], "no OpenType file of an earlier try is left")
        self.assertEqual((manifest["source"], manifest["files"]), ("the second copy", ["a.ttf", "b.ttf"]))
        self.assertEqual(have, ["t"], "a package installed from TrueType files counts as installed")
        self.assertEqual(sum(line.startswith("WARN") for line in log), 2)

    def test_a_copy_with_a_wrong_checksum_is_refused_and_the_next_one_is_tried(self):
        failed, files, manifest, have, log, calls, licence = self.run_install(
            {self.urls["one_a"]: b"tampered", self.urls["two_a"]: self.ttf, self.urls["two_b"]: self.ttf})
        self.assertEqual((failed, manifest["source"]), ([], "the second copy"))
        self.assertTrue(any("checksum mismatch" in line for line in log))

    def test_when_every_source_fails_the_package_fails_and_the_last_error_is_reported(self):
        failed, files, manifest, have, log, calls, licence = self.run_install(
            {self.urls["one_a"]: CERT, self.urls["two_a"]: urllib.error.HTTPError(self.urls["two_a"], 404, "Not Found", {}, io.BytesIO())})
        self.assertEqual((failed, files, manifest, have), (["t"], [], None, []))
        self.assertTrue(any(line.startswith("Could not install t") and "404" in line for line in log), log)

    def test_a_failed_fallback_does_not_replace_a_package_that_is_already_installed(self):
        opener = opener_for({CTAN: CERT, self.urls["one_a"]: CERT, self.urls["two_a"]: CERT})
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder / "t").mkdir()
            (folder / "t" / "a.otf").write_bytes(b"old")
            self.assertEqual(install.install(["t"], folder, log=lambda line: None, opener=opener, retries=0), ["t"])
            self.assertEqual((folder / "t" / "a.otf").read_bytes(), b"old")

    def test_the_default_retries_are_spent_on_the_main_source_before_any_fallback(self):
        self.complete_main()
        asked = []
        answers = opener_for({CTAN: self.archive})

        def flaky(request, timeout=None, context=None):
            asked.append(request.full_url)
            if len(asked) <= DEFAULT_RETRIES:
                raise CERT
            return answers(request, timeout)
        with tempfile.TemporaryDirectory() as folder:
            failed = install.install(["t"], Path(folder), log=lambda line: None, opener=flaky, retries=DEFAULT_RETRIES)
            self.assertEqual((failed, asked), ([], [CTAN] * (DEFAULT_RETRIES + 1)))


if __name__ == "__main__":
    unittest.main()
