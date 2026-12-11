"""Tests for agent-memento. Standard library only — run with:

    python -m unittest discover -s tests -v
"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from memento.store import MementoStore


class TestStore(unittest.TestCase):
    def test_remember_and_recall(self):
        with tempfile.TemporaryDirectory() as d:
            s = MementoStore(Path(d))
            s.remember("Deploy with npm run deploy", kind="gotcha", tags=["deploy"])
            s.remember("The project uses Python 3.12", kind="fact")
            found = s.recall("deploy")
            self.assertEqual(len(found), 1)
            self.assertIn("deploy", found[0].text.lower())

    def test_checkpoint_writes_markdown(self):
        with tempfile.TemporaryDirectory() as d:
            s = MementoStore(Path(d))
            s.remember("Ship the marathon tracker", kind="goal")
            s.log("Chose SQLite for local-first storage", kind="decision")
            s.log("Auth flow works end to end", kind="progress")
            path = s.checkpoint(title="Demo checkpoint")
            text = path.read_text(encoding="utf-8")
            self.assertIn("Ship the marathon tracker", text)
            self.assertIn("SQLite", text)
            self.assertIn("Auth flow", text)

    def test_empty_recall(self):
        with tempfile.TemporaryDirectory() as d:
            s = MementoStore(Path(d))
            s.init()
            self.assertEqual(s.recall("anything"), [])


if __name__ == "__main__":
    unittest.main()
