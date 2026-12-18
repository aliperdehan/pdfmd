"""The last-resort download without certificate checking: only after every verified source failed on a certificate error,
only with a pinned checksum, and never when the setting says off (no network: every opener is a stand-in)."""

import hashlib
import io
import ssl
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "lib"))

from pdfmd_setup import registry  # noqa: E402
from pdfmd_unicode import install  # noqa: E402
from pdfmd_unicode.download import (ChecksumMismatch, fetch, is_certificate_error, tls_fallback_setting,  # noqa: E402
                                    unverified_context)

URL = "https://example.invalid/a.otf"
OTHER = "https://example.invalid/b.ttf"
CERT = urllib.error.URLError(ssl.SSLCertVerificationError("[SSL: CERTIFICATE_VERIFY_FAILED] certificate has expired"))
DATA = b"OTTO-font-bytes"


def blob_sha1(data):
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
        return URL


def strict_store(content):
    """A machine whose store rejects every certificate: only a call that turns checking off is answered."""
    calls = []

    def opener(request, timeout=None, context=None):
        calls.append((request.full_url, context))
        if context is None or context.verify_mode != ssl.CERT_NONE:
            raise CERT
        answer = content[request.full_url]
        if isinstance(answer, BaseException):
            raise answer
        return Reply(answer)
    opener.calls = calls
    return opener


class Pieces(unittest.TestCase):
    def test_the_unverified_context_encrypts_but_accepts_any_certificate(self):
        context = unverified_context()
        self.assertEqual((context.verify_mode, context.check_hostname), (ssl.CERT_NONE, False))

    def test_a_certificate_error_is_told_from_the_other_failures(self):
        self.assertTrue(is_certificate_error(CERT))
        self.assertTrue(is_certificate_error(ssl.SSLCertVerificationError("x")))
        for other in (urllib.error.URLError(ConnectionRefusedError()), urllib.error.HTTPError(URL, 404, "x", {}, io.BytesIO()),
                      TimeoutError(), ChecksumMismatch("x"), KeyError("m")):
            with self.subTest(other=repr(other)):
                self.assertFalse(is_certificate_error(other))

    def test_a_download_without_certificate_checking_needs_a_check_of_the_content(self):
        with self.assertRaises(ValueError):
            fetch(URL, strict_store({URL: DATA}), lambda line: None, unverified=True)

    def test_fetch_unverified_passes_the_checking_off_context_and_the_check_still_runs(self):
        opener = strict_store({URL: b"tampered"})

        def check(data):
            if data != DATA:
                raise ChecksumMismatch("wrong")
        with self.assertRaises(ChecksumMismatch):
            fetch(URL, opener, lambda line: None, check=check, unverified=True)
        self.assertEqual(opener.calls[0][1].verify_mode, ssl.CERT_NONE)

    def test_the_setting_on_off_and_unset(self):
        class Core:
            def __init__(self, value):
                self.value = value

            def option_flag(self, value):
                return None if value is None else str(value).lower() in {"on", "true", "yes"}

            def config_options(self):
                return {} if self.value is None else {"download-tls-fallback": self.value}
        self.assertEqual([tls_fallback_setting(Core(v)) for v in (None, "on", "off")], [True, True, False])

    def test_the_setting_is_declared_machine_wide_and_on_by_default(self):
        self.assertIn("options.download-tls-fallback", registry.MACHINE)
        self.assertIn("on", registry.UNSET["options.download-tls-fallback"])


class Installing(unittest.TestCase):
    def setUp(self):
        self.package = {
            "title": "T", "license": "OFL-1.1", "homepage": "h", "size": 1, "scripts": ["Latn"],
            "files": ({"url": URL, "name": "a.otf", "size": len(DATA), "git_sha1": blob_sha1(DATA)},),
            "alternates": ({"label": "the copy", "files": (
                {"url": OTHER, "name": "a.ttf", "size": len(DATA), "git_sha1": blob_sha1(DATA)},)},),
        }
        real = install.PACKAGES
        install.PACKAGES = {"t": self.package}
        self.addCleanup(lambda: setattr(install, "PACKAGES", real))

    def run_install(self, content, **options):
        opener, log = strict_store(content), []
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            failed = install.install(["t"], folder, log=log.append, opener=opener, retries=0, **options)
            files = sorted(path.name for path in (folder / "t").glob("*")) if (folder / "t").is_dir() else []
            manifest = install.read_manifest(folder).get("packages", {}).get("t")
        return failed, files, manifest, log, opener.calls

    def test_after_every_verified_source_fails_the_main_source_is_asked_again_unverified(self):
        failed, files, manifest, log, calls = self.run_install({URL: DATA, OTHER: DATA})
        self.assertEqual(failed, [])
        self.assertEqual(files, ["LICENSE-pdfmd.txt", "a.otf"])
        self.assertTrue(manifest["source"].endswith("certificate not checked"), manifest["source"])
        self.assertEqual([context is None for _, context in calls], [True, True, False], "verified tries come first")
        self.assertTrue(any("certificate checking off" in line for line in log))

    def test_a_wrong_checksum_is_refused_even_without_certificate_checking(self):
        failed, files, manifest, log, calls = self.run_install({URL: b"tampered", OTHER: b"tampered"})
        self.assertEqual((failed, files, manifest), (["t"], [], None))
        self.assertTrue(any("checksum mismatch" in line for line in log), log)

    def test_the_setting_off_keeps_a_failed_certificate_check_a_failed_download(self):
        failed, files, manifest, log, calls = self.run_install({URL: DATA, OTHER: DATA}, tls_fallback=False)
        self.assertEqual((failed, files), (["t"], []))
        self.assertTrue(all(context is None for _, context in calls), "no unverified call was made")

    def test_a_failure_that_is_not_a_certificate_check_is_not_retried_unverified(self):
        refused = urllib.error.URLError(ConnectionRefusedError("refused"))
        calls = []

        def opener(request, timeout=None, context=None):
            calls.append(context)
            raise refused
        with tempfile.TemporaryDirectory() as folder:
            failed = install.install(["t"], Path(folder), log=lambda line: None, opener=opener, retries=0)
        self.assertEqual((failed, calls), (["t"], [None, None]))

    def test_a_working_alternate_is_used_verified_and_the_unverified_try_never_happens(self):
        calls = []

        def opener(request, timeout=None, context=None):
            calls.append(context)
            if request.full_url == URL:
                raise CERT
            return Reply(DATA)
        with tempfile.TemporaryDirectory() as folder:
            failed = install.install(["t"], Path(folder), log=lambda line: None, opener=opener, retries=0)
            manifest = install.read_manifest(Path(folder))["packages"]["t"]
        self.assertEqual((failed, manifest["source"], calls), ([], "the copy", [None, None]))


if __name__ == "__main__":
    unittest.main()
