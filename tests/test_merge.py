"""A file that another program changed: the page (gui/web/js/merge.js) and the Mac editor (Merge.swift, `--smoke-merge`) run the same cases."""
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401
ROOT = Path(__file__).resolve().parents[1]
MERGE = ROOT / "gui" / "web" / "js" / "merge.js"
CASES = ROOT / "tests" / "fixtures" / "merge-cases.json"


def node(script, *args):
    return subprocess.run(["node", "-e", script, *map(str, args)], capture_output=True, text=True, encoding="utf-8")


class Cases(unittest.TestCase):
    def test_every_case_says_what_it_is_for_and_its_marks_lie_in_the_text(self):
        for case in json.loads(CASES.read_text(encoding="utf-8")):
            with self.subTest(case["why"]):
                lines, at = len(case["after"]["text"].replace("\r\n", "\n").replace("\r", "\n").split("\n")), 0
                for mark in case["after"]["marks"]:
                    self.assertTrue(at <= mark["from"] <= mark["to"] <= lines, mark)
                    self.assertEqual(mark["kind"] == "both", "theirs" in mark)
                    at = mark["to"]


@unittest.skipUnless(shutil.which("node"), "needs node")
class Page(unittest.TestCase):
    def test_the_cases(self):
        done = node("""
        require(process.argv[1]); const assert = require('assert');
        for (const c of require(process.argv[2])) {
          const r = globalThis.AppMerge.merge(c.base, c.mine, c.disk, c.marks || []);
          assert.deepEqual([r.text, r.marks], [c.after.text, c.after.marks], c.why);
          if ('share' in c.after) assert.equal(r.share, c.after.share, c.why);
        }""", MERGE, CASES)
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_what_holds_for_every_text(self):
        """Random texts, two saves of the program and one of the window: the edits make the text, the marks lie in it in order, all taken lines put back give the window's text again."""
        done = node("""
        require(process.argv[1]); const assert = require('assert'), { merge } = globalThis.AppMerge;
        let seed = 1; const rnd = n => { seed = (seed + 0x6D2B79F5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) % n; };
        const word = () => ['', '', 'a', 'b', 'c', '- x', '| t |', 'w' + rnd(30)][rnd(8)], keys = t => t.split('\\n'), open = r => r.marks.some(m => m.kind === 'both');
        const text = () => Array.from({ length: rnd(12) }, word).join('\\n'), same = l => l.length ? l : [''];       // no line and one empty line are the same text
        const change = t => { const l = keys(t); for (let k = 1 + rnd(3); k; k--) { const i = rnd(l.length + 1); l.splice(i, Math.min(rnd(3), l.length - i), ...Array.from({ length: rnd(3) }, word)); } return l.join('\\n'); };
        const back = r => { const l = keys(r.text); for (const m of [...r.marks].reverse()) if (m.kind === 'taken') l.splice(m.from, m.to - m.from, ...m.old); return same(l); };
        const sound = (mine, r) => { let t = '', at = 0; for (const e of r.edits) { assert(at <= e.from && e.from <= e.to); t += mine.slice(at, e.from) + e.put; at = e.to; } assert.equal(t + mine.slice(at), r.text);
          at = 0; for (const m of r.marks) { assert(at <= m.from && m.from <= m.to && m.to <= keys(r.text).length); at = m.to; } };
        for (let n = 0; n < 4000; n++) {
          const base = text(), mine = rnd(3) ? change(base) : base, disk = change(base), next = rnd(4) ? change(disk) : base, why = JSON.stringify([base, mine, disk, next]);
          const r = merge(base, mine, disk), q = merge(disk, r.text, next, r.marks), saved = change(r.text), s = merge(r.text, r.text, saved, r.marks);
          sound(mine, r); sound(r.text, q); sound(r.text, s);
          assert.deepEqual(back(r), same(keys(mine)), why);
          if (mine === base) assert.equal(r.text, disk, why);
          if (!open(r)) { assert.equal(s.text, saved, why); if (!open(q)) assert.deepEqual(back(q), same(keys(mine)), why); }
          if (mine === base && next === base) assert.deepEqual([q.text, q.marks], [base, []], why);                     // the program took its change back
          for (const again of [merge(disk, r.text, disk, r.marks), merge(r.text, r.text, r.text, r.marks)]) assert.deepEqual([again.text, again.marks], [r.text, r.marks], why);
          const w = t => t.replace(/\\n/g, '\\r\\n'), win = merge(w(base), w(mine), w(disk)); assert.deepEqual([win.text, win.marks], [w(r.text), r.marks], why);
        }""", MERGE)
        self.assertEqual(done.returncode, 0, done.stderr)


if __name__ == "__main__":
    unittest.main()
