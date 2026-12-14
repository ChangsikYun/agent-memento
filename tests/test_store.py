"""Tests for agent-memento. Standard library only — run with:

    python -m unittest discover -s tests -v
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from memento.store import MementoStore, estimate_tokens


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

    def test_forget_removes_memory_and_logs_it(self):
        with tempfile.TemporaryDirectory() as d:
            s = MementoStore(Path(d))
            mem = s.remember("Old deploy rule", kind="gotcha")
            s.remember("Keep this one", kind="fact")
            removed = s.forget(mem.id)
            self.assertIsNotNone(removed)
            self.assertEqual(removed.id, mem.id)
            self.assertEqual(s.recall("deploy"), [])
            self.assertEqual(len(s.all_memories()), 1)
            self.assertTrue(any("Forgot memory" in e["text"] for e in s.all_logs()))
            self.assertIsNone(s.forget("doesnotexist"))

    def test_forget_empty_id_raises(self):
        with tempfile.TemporaryDirectory() as d:
            s = MementoStore(Path(d))
            s.remember("First", kind="fact")
            # An empty id would match everything, so it must be rejected.
            with self.assertRaises(ValueError):
                s.forget("")

    def test_export_html_is_self_contained(self):
        with tempfile.TemporaryDirectory() as d:
            s = MementoStore(Path(d))
            s.remember("Ship the marathon tracker", kind="goal")
            s.log("Chose SQLite for local-first storage", kind="decision")
            path = s.export_html(title="Demo export")
            html = path.read_text(encoding="utf-8")
            self.assertTrue(path.name.endswith(".html"))
            self.assertIn("Demo export", html)
            self.assertIn("Ship the marathon tracker", html)
            self.assertIn("SQLite", html)
            self.assertNotIn("http://", html)
            self.assertNotIn("https://", html)


    def test_pinned_memory_never_decays_and_ranks_first(self):
        with tempfile.TemporaryDirectory() as d:
            s = MementoStore(Path(d))
            s.init()
            old = "2020-01-01T00:00:00+00:00"
            rows = [
                {"id": "aaaaaaaaaaaa", "text": "deploy rule pinned",
                 "kind": "gotcha", "tags": [], "importance": 3,
                 "created_at": old, "pinned": True},
                {"id": "bbbbbbbbbbbb", "text": "deploy rule fresh",
                 "kind": "gotcha", "tags": [], "importance": 5,
                 "created_at": "2999-01-01T00:00:00+00:00"},
            ]
            s.memories_file.write_text(
                "\n".join(json.dumps(r) for r in rows) + "\n",
                encoding="utf-8")
            found = s.recall("deploy")
            self.assertEqual(found[0].id, "aaaaaaaaaaaa")
            self.assertEqual(
                s.effective_importance(found[0]), 3.0)

    def test_old_unpinned_memory_decays(self):
        with tempfile.TemporaryDirectory() as d:
            s = MementoStore(Path(d))
            mem = s.remember("deploy rule", importance=4)
            mem.created_at = "2020-01-01T00:00:00+00:00"
            self.assertLess(s.effective_importance(mem), 0.1)

    def test_budgeted_context_pack_fits_and_keeps_pinned(self):
        with tempfile.TemporaryDirectory() as d:
            s = MementoStore(Path(d))
            s.remember("Never publish directly", kind="gotcha", pinned=True)
            for i in range(30):
                s.remember(f"Filler memory number {i} " + "x" * 80)
            s.log("Waiting on the logo", kind="blocker")
            pack = s.context_pack(budget_tokens=80)
            self.assertLessEqual(estimate_tokens(pack), 80)
            self.assertIn("Never publish directly", pack)
            self.assertIn("Omitted", pack)
            with self.assertRaises(ValueError):
                s.context_pack(budget_tokens=5)

    def test_pin_and_unpin_by_id(self):
        with tempfile.TemporaryDirectory() as d:
            s = MementoStore(Path(d))
            mem = s.remember("A rule")
            self.assertTrue(s.set_pinned(mem.id[:6], True).pinned)
            self.assertTrue(s.all_memories()[0].pinned)
            self.assertFalse(s.set_pinned(mem.id, False).pinned)
            self.assertIsNone(s.set_pinned("nope", True))


if __name__ == "__main__":
    unittest.main()
