"""scripts/wrap_changelog.py: the changelog's 90-column wrap (decisions D170, D198 and D201)."""
import importlib.util
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

ROOT = Path(__file__).resolve().parent.parent
_SPEC = importlib.util.spec_from_file_location("wrap_changelog", ROOT / "scripts" / "wrap_changelog.py")
wrap = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(wrap)


def run(text, width=40, limit=45):
    return wrap.rewrap(text, width, limit)[0]


class Reflow(unittest.TestCase):
    def test_a_long_paragraph_is_wrapped_and_keeps_its_words(self):
        text = "word " * 30
        out = run(text.strip())
        self.assertTrue(all(len(line) <= 40 for line in out.split("\n")))
        self.assertEqual(" ".join(out.split()), " ".join(text.split()))

    def test_text_already_short_enough_is_left_alone(self):
        text = "line one of a paragraph\nline two of the same paragraph"
        self.assertEqual(run(text), text)

    def test_a_list_item_gets_a_hanging_indent(self):
        out = run("- " + "alpha beta gamma " * 6).split("\n")
        self.assertTrue(out[0].startswith("- "))
        self.assertTrue(all(line.startswith("  ") for line in out[1:]))
        self.assertTrue(all(len(line) <= 40 for line in out))

    def test_an_indented_list_item_keeps_its_indent(self):
        out = run("  - " + "alpha beta gamma " * 6).split("\n")
        self.assertTrue(out[0].startswith("  - "))
        self.assertTrue(all(line.startswith("    ") for line in out[1:]))

    def test_the_pre_edit_state_start_stays_on_one_line(self):
        out = run("Pre-edit state: commit `abcdef1`. " + "tail words " * 8)
        self.assertTrue(out.startswith("Pre-edit state: commit `abcdef1`."))

    def test_a_word_that_would_start_a_list_or_heading_stays_on_the_previous_line(self):
        for word in ("-", "2020.", "#12", ">", "|"):
            text = "x" * 38 + f" {word} " + "tail " * 12
            for line in run(text).split("\n"):
                self.assertFalse(wrap._SPECIAL.match(line), f"{word!r} started {line!r}")

    def test_spacing_inside_a_long_code_span_is_kept(self):
        span = "`NOTE  the cache is 1.3 GB, more than cache.max-mb (1000 MB)`"
        out = run("start " + span + " end " + "tail " * 12)
        self.assertIn("NOTE  the", out)

    def test_headings_tables_quotes_hard_breaks_and_fences_are_never_touched(self):
        long = "word " * 30
        untouched = [f"## {long}", f"| {long} |", f"> {long}", f"{long}  ", f"```\n{long}\n```", f"    {long}"]
        for block in untouched:
            self.assertEqual(run(block), block)

    def test_a_nested_list_inside_an_item_stays_as_it_is(self):
        text = "- " + "alpha " * 12 + "\n  - nested " + "beta " * 12
        self.assertEqual(run(text), text)

    def test_a_second_pass_changes_nothing(self):
        once = run("- " + "alpha beta " * 20 + "\n\n" + "plain " * 40)
        self.assertEqual(run(once), once)


class TheChangelog(unittest.TestCase):
    def test_no_paragraph_or_simple_list_item_is_left_long(self):
        text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        _, changed, _ = wrap.rewrap(text, 90, 100)
        self.assertEqual(changed, 0, "CHANGELOG.md has text longer than 100 columns: run "
                                     "python3 scripts/wrap_changelog.py --write")


if __name__ == "__main__":
    unittest.main()
