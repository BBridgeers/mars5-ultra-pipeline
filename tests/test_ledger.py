import tempfile
import unittest
from pathlib import Path

from mars5.ledger import LedgerError, Mars5Ledger


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ledger = Mars5Ledger(Path(self.tmp.name) / "ledger.db")
        self.job = self.ledger.create_job({"object": "test cube", "scale_mm": 20}, "tester")

    def tearDown(self):
        self.ledger.close()
        self.tmp.cleanup()

    def test_create_and_read_job(self):
        job = self.ledger.job(self.job)
        self.assertEqual(job["status"], "intake")
        self.assertEqual(job["operator"], "tester")

    def test_forward_transition_and_reject_backwards(self):
        self.ledger.set_status(self.job, "generated")
        self.ledger.set_status(self.job, "repaired")
        with self.assertRaises(LedgerError):
            self.ledger.set_status(self.job, "intake")

    def test_event_is_append_only(self):
        first = self.ledger.add_event(self.job, "slice", "verified",
                                      tool="encrust", tool_version="0.9.0",
                                      note="first")
        second = self.ledger.add_event(self.job, "slice", "verified", note="second")
        events = self.ledger.events(self.job)
        self.assertEqual([e["id"] for e in events], [first, second])
        self.assertEqual(events[0]["note"], "first")

    def test_bad_sha_rejected(self):
        with self.assertRaises(LedgerError):
            self.ledger.add_event(self.job, "slice", "verified", input_sha256="not-a-hash")

    def test_approval_consume_once(self):
        sha = "a" * 64
        self.ledger.record_approval(self.job, "transfer", sha, "b" * 64,
                                    "2026-01-01T00:00:00+00:00",
                                    "2099-01-01T00:00:00+00:00", "tester")
        self.assertEqual(
            self.ledger.consume_approval("b" * 64, "transfer", sha,
                                         now="2026-01-01T00:01:00+00:00"),
            self.job,
        )
        self.assertIsNone(
            self.ledger.consume_approval("b" * 64, "transfer", sha,
                                         now="2026-01-01T00:02:00+00:00")
        )

    def test_wrong_scope_or_artifact_refused(self):
        sha = "a" * 64
        self.ledger.record_approval(self.job, "transfer", sha, "b" * 64,
                                    "2026-01-01T00:00:00+00:00",
                                    "2099-01-01T00:00:00+00:00", "tester")
        self.assertIsNone(self.ledger.consume_approval("b" * 64, "start", sha,
                                                       now="2026-01-01T00:01:00+00:00"))
        self.assertIsNone(self.ledger.consume_approval("b" * 64, "transfer", "c" * 64,
                                                       now="2026-01-01T00:01:00+00:00"))

    def test_verify_integrity(self):
        report = self.ledger.verify()
        self.assertEqual(report["integrity"], "ok")
        self.assertEqual(report["foreign_key_errors"], 0)


if __name__ == "__main__":
    unittest.main()
