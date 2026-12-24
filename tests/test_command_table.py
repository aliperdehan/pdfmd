"""The table of commands that every Colophon client reads (lib/pdfmd_web/commands.json), against the clients."""
import json
import re
import sys
import unittest
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolation_support  # noqa: E402,F401

ROOT = Path(__file__).resolve().parents[1]
TABLE = json.loads((ROOT / "lib" / "pdfmd_web" / "commands.json").read_text(encoding="utf-8"))
MAC = (ROOT / "gui" / "mac" / "Sources" / "App" / "Commands.swift").read_text(encoding="utf-8")


class CommandTable(unittest.TestCase):
    def test_every_command_stands_in_one_menu(self):
        placed = Counter(item for menu in TABLE["menus"] for item in menu["items"] if item != "-")
        self.assertEqual(set(placed), set(TABLE["commands"]))
        self.assertEqual([item for item, times in placed.items() if times > 1], [])
        for ident, command in TABLE["commands"].items():
            self.assertTrue(command["title"].strip(), ident)
            self.assertLessEqual(set(command), {"title", "mac", "setting"}, ident)

    def test_the_mac_does_every_command(self):
        actions = re.findall(r'^        "([\w.]+)": \("\w+:?", \d+\),$', MAC, re.M)
        lists = re.findall(r'"([\w.]+)"', re.search(r"static let lists: Set = \[(.*)\]", MAC)[1])
        self.assertEqual(sorted(actions + lists), sorted(TABLE["commands"]))

    def test_mac_keys_are_written_one_way_and_used_once(self):
        keys = {ident: command["mac"] for ident, command in TABLE["commands"].items() if "mac" in command}
        for ident, key in keys.items():
            self.assertRegex(key, r"^⌃?⌥?⇧?⌘?(?:[^a-z\s⌃⌥⇧⌘]|Tab|Return|Space|Up|Down)$", ident)
            self.assertRegex(key, r"[⌃⌥⌘]", ident + ": a key without a modifier would be typed into the text")
        self.assertEqual([key for key, times in Counter(keys.values()).items() if times > 1], [])
        taken = {f"⌘{number}" for number in range(1, 9)}            # Tab 1 to Tab 8 (Window > Select Tab)
        self.assertEqual(taken & set(keys.values()), set())

    def test_the_wheel_carries_the_table(self):
        self.assertIn('"commands.json"', re.search(r"(?m)^pdfmd_web = \[.*$", (ROOT / "pyproject.toml").read_text(encoding="utf-8"))[0])


if __name__ == "__main__":
    unittest.main()
