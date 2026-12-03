"""Regression checks for the approval boundary and replay invariants."""
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from benchmark import FIRST, RETURN, abilities, run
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
        self.assertEqual(len(rows), 80)
        self.assertFalse(any(row["false_memory"] for row in rows))
        self.assertEqual(sum(row["protection"] is True for row in rows), 20)
        self.assertEqual(sum(row["history_correct"] is True for row in rows), 10)
        self.assertEqual(sum(row["resumed"] == "queue_request" for row in rows), 5)

    def test_every_ability_scores_every_case_it_claims(self):
        scores = abilities(run())
        self.assertEqual(set(scores), {"information_extraction", "multi_session_reasoning",
                                       "temporal_reasoning", "knowledge_update", "abstention"})
        for name, result in scores.items():
            with self.subTest(ability=name):
                self.assertGreater(result["tested"], 0)
                self.assertEqual(result["correct"], result["tested"])

    def test_episode_reads_a_window_and_timeline_keeps_refusals(self):
        with TemporaryDirectory() as directory:
            memory = Memory(Path(directory) / "memory.sqlite")
            first = dict(session="s1", message="m1", timestamp=FIRST, quote="Debit on the 7th.")
            later = dict(session="s2", message="m1", timestamp=RETURN, quote="Debit on the 3rd.")
            original = memory.remember("instruction", "debit", "Debit on the 7th.", "Salary", first, FIRST)
            self.assertTrue(memory.request_supersession(
                original, "Debit on the 3rd.", "New job", provenance=later,
                confirmed=True, valid_from=RETURN)["accepted"])

            self.assertEqual([row["statement"] for row in memory.episode("debit", FIRST, RETURN)],
                             ["Debit on the 7th."])
            self.assertEqual([row["statement"] for row in memory.episode("debit", RETURN)], ["Debit on the 3rd."])
            self.assertEqual(memory.episode("debit", "2026-02-01T00:00:00+00:00"), [])

            timeline = memory.timeline("debit")
            self.assertEqual([row["event"] for row in timeline], ["remember", "supersede"])
            memory.request_supersession(original, "Debit on the 9th.", "Guess", provenance=later,
                                        confirmed=True, valid_from=RETURN)
            self.assertEqual([row["event"] for row in memory.timeline("debit")],
                             ["remember", "supersede", "refusal"])

    def test_agent_holding_an_older_view_cannot_replace_the_record(self):
        with TemporaryDirectory() as directory:
            memory = Memory(Path(directory) / "memory.sqlite")
            first = dict(session="s1", message="m1", timestamp=FIRST, quote="Debit on the 7th.")
            later = dict(session="s2", message="m1", timestamp=RETURN, quote="Debit on the 3rd.")
            original = memory.remember("instruction", "debit", "Debit on the 7th.", "Salary", first, FIRST)
            watermark = memory.recall("debit")[0]["recorded_at"]
            memory.request_supersession(original, "Debit on the 3rd.", "New job", provenance=later,
                                        confirmed=True, valid_from=RETURN)

            self.assertEqual(memory.recall("debit", RETURN, known_at=watermark)[0]["statement"],
                             "Debit on the 7th.")
            stale = memory.request_supersession(original, "Debit on the 9th.", "Agent B guess",
                                                provenance=later, confirmed=True, valid_from=RETURN,
                                                known_at=watermark)
            self.assertFalse(stale["accepted"])
            self.assertIn("holds a view", stale["reason"])
            self.assertEqual(memory.recall("debit")[0]["statement"], "Debit on the 3rd.")


if __name__ == "__main__":
    unittest.main()
