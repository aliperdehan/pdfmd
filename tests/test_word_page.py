"""Word pages have their own lifetime, independent of builds and saved results."""

import base64
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "lib")]
import isolation_support  # noqa: E402,F401
from pdfmd_serve import Core


class WordPage(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "Письмо.rtf"
        self.source.write_bytes(br'{\rtf1 text {\field{\*\fldinst INCLUDEPICTURE "https://example.org/a.png"}}}')
        self.core = Core(self.root)
        self.addCleanup(self.core.close)
        office = patch("pdfmd_engines.tools.resolve_soffice", return_value=sys.executable)
        self.office = office.start()
        self.addCleanup(office.stop)
        limit = patch("pdfmd_engines.tools.soffice_limit", return_value=10)
        limit.start()
        self.addCleanup(limit.stop)

    def call(self, method, **body):
        if method == "DELETE":
            return self.core.handle(method, "/api/word-page?id=" + body["id"])
        return self.core.handle(method, "/api/word-page", body)

    def start(self):
        status, result = self.call("POST", file=self.source.name)
        self.assertEqual(status, 200, result)
        return result["id"]

    def test_no_office_and_wrong_file(self):
        self.office.return_value = None
        self.assertEqual(self.call("POST", file=self.source.name)[0], 501)
        (self.root / "a.txt").write_text("text")
        self.assertEqual(self.call("POST", file="a.txt")[0], 400)

    def test_render_only_on_request_and_leave_external_pictures_out(self):
        def command(args, scratch):
            self.assertNotIn(br"\fldinst", Path(args[-1]).read_bytes())
            self.assertNotEqual(Path(args[-1]), self.source)
            return [sys.executable, "-c", "import shutil,sys;shutil.copyfile(sys.argv[1],sys.argv[2])",
                    str(ROOT / "gui/web/fixtures/report.pdf"), str(scratch / (Path(args[-1]).stem + ".pdf"))]

        with patch("pdfmd_routing.linked.walled", side_effect=command) as office:
            ident = self.start()
            self.assertFalse(office.called)
            status, result = self.call("PUT", id=ident)
        self.assertEqual(status, 200, result.get("error"))
        self.assertTrue(base64.b64decode(result["pdf"]).startswith(b"%PDF"))
        self.assertTrue(result["omitted"])
        self.assertIn(b"example.org", self.source.read_bytes())
        self.assertEqual(self.core.results, {})
        self.assertIsNone(self.core.job)
        self.assertEqual(self.call("PUT", id=ident)[0], 409)

    def test_missing_file_after_selection_never_runs_office(self):
        ident = self.start()
        self.source.unlink()
        self.assertEqual(self.call("PUT", id=ident)[1]["code"], "word_changed")

    def test_file_replaced_by_link_between_requests(self):
        ident = self.start()
        self.source.unlink()
        try:
            self.source.symlink_to(ROOT / "README.md")
        except OSError:
            self.skipTest("cannot create a symlink")
        self.assertIn(self.call("PUT", id=ident)[0], (400, 403, 404))

    def test_limit_rejects_fractions_and_evicts_only_old_previews(self):
        with tempfile.TemporaryDirectory() as temp, patch("pdfmd_cache.cache_root", return_value=Path(temp)):
            folder = Path(temp) / "word-pages"
            folder.mkdir()
            old = folder / ("a" * 64 + ".page")
            new = folder / ("b" * 64 + ".page")
            old.write_bytes(bytes(700000))
            new.write_bytes(bytes(700000))
            import os
            os.utime(old, (100, 100))
            for limit in (-1, 1.5, True, 4097):
                self.assertEqual(self.core.handle("PUT", "/api/word-cache", {"limit": limit})[0], 400)
            self.assertEqual(self.core.handle("PUT", "/api/word-cache", {"limit": 1})[0], 200)
            self.assertFalse(old.exists())
            self.assertTrue(new.exists())

    def test_preview_cache_tracks_contents_version_and_clear(self):
        cache = self.root.parent / (self.root.name + "-cache")
        import shutil
        self.addCleanup(shutil.rmtree, cache, True)
        launches = []

        def command(args, scratch):
            launches.append(args[-1])
            return [sys.executable, "-c", "import shutil,sys;shutil.copyfile(sys.argv[1],sys.argv[2])",
                    str(ROOT / "gui/web/fixtures/report.pdf"), str(scratch / "document.pdf")]

        def render(limit=1):
            status, answer = self.call("POST", file=self.source.name, cacheMiB=limit)
            self.assertEqual(status, 200, answer)
            status, answer = self.call("PUT", id=answer["id"])
            self.assertEqual(status, 200, answer.get("error"))
            return answer

        with patch("pdfmd_cache.cache_root", return_value=cache), patch(
                "pdfmd_serve.programs._run_probe_isolated", return_value=("ok", "LibreOffice 25.8")) as probe, patch(
                "pdfmd_routing.linked.walled", side_effect=command):
            first = render()
            self.assertEqual(render(), first)
            self.assertEqual(len(launches), 1)
            self.source.write_bytes(br"{\rtf1 changed}")
            render()
            probe.return_value = ("ok", "LibreOffice 26.2")
            render()
            self.assertEqual(len(launches), 3)
            self.assertFalse(self.core.results)
            keep = cache / "other"
            keep.write_bytes(b"keep")
            self.assertEqual(self.core.handle("DELETE", "/api/word-cache")[0], 200)
            self.assertTrue(keep.exists())
            render()
            self.assertEqual(len(launches), 4)
            render(0)
            render()
            self.assertEqual(len(launches), 6)

    def test_cancel_only_the_matching_preview(self):
        started = threading.Event()

        def slow(args, scratch):
            started.set()
            return [sys.executable, "-c", "import time;time.sleep(15)"]

        with patch("pdfmd_routing.linked.walled", side_effect=slow), ThreadPoolExecutor(1) as pool:
            ident = self.start()
            job = pool.submit(self.call, "PUT", id=ident)
            self.assertTrue(started.wait(4))
            second = self.start()
            self.call("DELETE", id=ident)
            self.assertEqual(job.result(timeout=5)[0], 409)
            self.assertNotEqual(ident, second)
            self.assertEqual(self.call("DELETE", id=second)[0], 200)
            self.assertEqual(self.call("PUT", id=second)[0], 409)
