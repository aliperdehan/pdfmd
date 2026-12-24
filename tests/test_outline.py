"""The outline (a text's headings) has one rule in three languages: the server's, the page's and the Mac editor's run the same cases."""
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))
CASES = ROOT / "tests" / "fixtures" / "outline-cases.json"


class Outline(unittest.TestCase):
    def test_the_server(self):
        from pdfmd_serve.core import headings
        for case in json.loads(CASES.read_text(encoding="utf-8")):
            with self.subTest(case["why"]):
                found = headings(case["text"].replace("\r\n", "\n"))          # as the endpoint calls it
                self.assertEqual([[h["level"], h["title"], h["line"]] for h in found], case["headings"])

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_the_page(self):
        script = """
        require(process.argv[1]); const assert = require('assert');
        for (const c of require(process.argv[2])) assert.deepEqual(globalThis.AppOutline.headings(c.text).map(h => [h.level, h.title, h.line]), c.headings, c.why);
        """
        done = subprocess.run(["node", "-e", script, str(ROOT / "gui" / "web" / "js" / "outline.js"), str(CASES)], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)


if __name__ == "__main__":
    unittest.main()
