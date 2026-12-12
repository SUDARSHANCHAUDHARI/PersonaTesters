"""Unit tests for scripts/merge_reports.py. Run: python3 -m unittest discover -s tests"""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("merge_reports", ROOT / "scripts" / "merge_reports.py")
merge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(merge)


class Merge(unittest.TestCase):
    def test_merges_web_and_android_and_ranks(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            (base / "runs" / "maya").mkdir(parents=True)
            (base / "android" / "raj").mkdir(parents=True)
            (base / "runs" / "maya" / "findings.json").write_text(json.dumps({
                "persona": "maya", "platform": "web", "goal_reached": True, "score": 6,
                "issues": [{"title": "Cart count stays at 0", "severity": "major", "screens": ["002"]},
                           {"title": "Field has no label", "severity": "low"}]}))
            (base / "android" / "raj" / "findings.json").write_text(json.dumps({
                "persona": "raj", "goal_reached": False, "score": 3,
                "issues": [{"title": "Cart count stays at 0!", "severity": "critical"},
                           {"title": "Focus lost after Back", "severity": "weird"}]}))
            (base / "android" / "broken").mkdir()
            (base / "android" / "broken" / "findings.json").write_text("{not json")
            self.assertEqual(merge.main(["x", str(base)]), 0)
            text = (base / "SUMMARY.md").read_text()
            self.assertIn("| raj | android | no | 3 | 2 |", text)
            self.assertIn("(3 distinct)", text)
            first_issue = [line for line in text.splitlines() if line.startswith("| blocker")][0]
            self.assertIn("maya (web, 002); raj (android)", first_issue)
            self.assertIn("| minor | Focus lost after Back |", text)      # unknown severity -> minor
            self.assertIn("| cosmetic | Field has no label |", text)       # low -> cosmetic

    def test_nothing_to_merge(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(merge.main(["x", d]), 1)

    def test_pipes_escaped(self):
        self.assertEqual(merge.esc("a|b\nc"), "a\\|b c")


if __name__ == "__main__":
    unittest.main()
