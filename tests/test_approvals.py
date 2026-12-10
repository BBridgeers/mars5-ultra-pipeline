import tempfile
import unittest
from pathlib import Path

from mars5.approvals import ApprovalError, issue_token, verify_token
from mars5.ledger import Mars5Ledger

SHA = "a" * 64
SECRET = b"test-secret"


def advance(ledger, job, *statuses):
    for status in statuses:
        ledger.set_status(job, status)


class ApprovalTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ledger = Mars5Ledger(Path(self.tmp.name) / "ledger.db")
        self.job = self.ledger.create_job({"object": "test cube"}, "tester")
        advance(self.ledger, self.job, "generated", "repaired", "prepared", "sliced",
                "validated")

    def tearDown(self):
        self.ledger.close()
        self.tmp.cleanup()

    def test_transfer_token_round_trip_and_single_use(self):
        issued = issue_token(self.ledger, self.job, "transfer", SHA, secret=SECRET)
        self.assertEqual(verify_token(self.ledger, issued["token"], "transfer", SHA,
                                      secret=SECRET), self.job)
        with self.assertRaises(ApprovalError):
            verify_token(self.ledger, issued["token"], "transfer", SHA, secret=SECRET)

    def test_wrong_artifact_refused(self):
        issued = issue_token(self.ledger, self.job, "transfer", SHA, secret=SECRET)
        with self.assertRaises(ApprovalError):
            verify_token(self.ledger, issued["token"], "transfer", "b" * 64, secret=SECRET)

    def test_wrong_scope_refused(self):
        issued = issue_token(self.ledger, self.job, "transfer", SHA, secret=SECRET)
        with self.assertRaises(ApprovalError):
            verify_token(self.ledger, issued["token"], "start", SHA, secret=SECRET)

    def test_tampered_token_refused(self):
        issued = issue_token(self.ledger, self.job, "transfer", SHA, secret=SECRET)
        token = issued["token"]
        tampered = token[:-1] + ("A" if token[-1] != "A" else "B")
        with self.assertRaises(ApprovalError):
            verify_token(self.ledger, tampered, "transfer", SHA, secret=SECRET)

    def test_expired_token_refused(self):
        issued = issue_token(self.ledger, self.job, "transfer", SHA, ttl_seconds=-1,
                             secret=SECRET)
        with self.assertRaises(ApprovalError):
            verify_token(self.ledger, issued["token"], "transfer", SHA, secret=SECRET)

    def test_start_requires_transferred_status(self):
        with self.assertRaises(ApprovalError):
            issue_token(self.ledger, self.job, "start", SHA, secret=SECRET)
        advance(self.ledger, self.job, "approved_transfer", "transferred")
        issued = issue_token(self.ledger, self.job, "start", SHA, secret=SECRET)
        self.assertEqual(verify_token(self.ledger, issued["token"], "start", SHA,
                                      secret=SECRET), self.job)


if __name__ == "__main__":
    unittest.main()
