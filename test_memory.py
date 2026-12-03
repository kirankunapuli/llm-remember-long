"""Regression checks for the approval boundary and replay invariants."""
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from benchmark import FIRST, RETURN, run
from memory import Memory


class MemoryTests(unittest.TestCase):
    def test_staged_approval_is_idempotent_and_rechecks_original_record(self):
        with TemporaryDirectory() as directory:
            memory = Memory(Path(directory) / "memory.sqlite")
            provenance = dict(session="s1", message="m1", timestamp=FIRST, quote="Debit on the 7th.")
            original = memory.remember("instruction", "debit", "7th", "Salary", provenance, FIRST)
            proposal = memory.propose(original, "3rd", "New job", provenance)["proposal"]["id"]
            competing = memory.propose(original, "4th", "Different job", provenance)["proposal"]["id"]

            self.assertEqual(memory.recall("debit")[0]["id"], original)
            accepted = memory.approve(proposal)
            self.assertTrue(accepted["accepted"])
            self.assertEqual(memory.approve(proposal), accepted)
            self.assertFalse(memory.approve(competing)["accepted"])
            self.assertEqual(memory.recall("debit")[0]["supersedes"], original)
            self.assertEqual(memory.recall("debit", RETURN)[0]["id"], original)

    def test_log_rejects_modification(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "memory.sqlite"
            memory = Memory(path)
            memory.checkpoint("debit", {"next": "review"})
            with sqlite3.connect(path) as db:
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute("DELETE FROM events")
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute("UPDATE events SET payload = '{}'")

    def test_fixture_replay(self):
        rows = run()
        self.assertEqual(len(rows), 60)
        self.assertFalse(any(row["false_memory"] for row in rows))
        self.assertEqual(sum(row["protection"] is True for row in rows), 10)
        self.assertEqual(sum(row["history_correct"] is True for row in rows), 10)
        self.assertEqual(sum(row["resumed"] == "queue_request" for row in rows), 5)


if __name__ == "__main__":
    unittest.main()
