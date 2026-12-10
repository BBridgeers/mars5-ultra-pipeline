from __future__ import annotations

import sys
import unittest
from pathlib import Path

AGENT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AGENT_ROOT))

from mars5.fixes import classify_attempt, format_actions  # noqa: E402


def clean_report() -> dict:
    return {
        "status": "ok",
        "_slice_exit": 0,
        "_slice_exists": True,
        "fit": {"fits": True, "overflow_mm": [0, 0, 0]},
        "repair": {"closed": True, "boundary_edges": 0, "holes": 0, "shells": 1},
        "cured": {"islands": 0, "islands_removed": 1, "suction_cups": 0,
                  "thin": 0, "risks": []},
        "supports": {"no_room_for": 0, "no_room_why": []},
        "slicing": {"layers": 1000},
    }


class FixClassificationTests(unittest.TestCase):
    def test_clean_with_uv_zero_has_no_actions(self):
        result = classify_attempt(clean_report(), uv={"issues": 0, "exit": 0})
        self.assertEqual(result["actions"], [])
        self.assertFalse(result["blocking"])
        self.assertFalse(result["pending"])
        self.assertIsNone(result["auto_action"])

    def test_unrun_uvtools_is_pending_not_a_pass(self):
        result = classify_attempt(clean_report(), uv=None)
        self.assertEqual(result["actions"][0]["failure_class"], "uvtools_not_run")
        self.assertTrue(result["pending"])
        self.assertTrue(result["operator_required"])
        self.assertIsNone(result["auto_action"])

    def test_fit_failure_is_operator_decision(self):
        report = clean_report()
        report["fit"] = {"fits": False, "overflow_mm": [46.64, 0.0, 35.0]}
        result = classify_attempt(report, uv={"issues": 0, "exit": 0})
        action = result["actions"][0]
        self.assertEqual(action["failure_class"], "does_not_fit")
        self.assertTrue(action["blocking"])
        self.assertIsNone(action["auto_action"])
        self.assertIn("scale", action["operator_action"].lower())

    def test_islands_auto_reslice_when_no_ground_is_clear(self):
        report = clean_report()
        report["cured"]["islands"] = 2
        result = classify_attempt(report, uv={"issues": 0, "exit": 0}, attempt=1)
        self.assertEqual(result["auto_action"],
                         {"kind": "reslice", "supports": "auto-heavy"})
        self.assertFalse(result["blocking"])

    def test_islands_with_no_ground_stop_for_operator(self):
        report = clean_report()
        report["cured"]["islands"] = 2
        report["supports"]["no_room_for"] = 3
        result = classify_attempt(report, uv={"issues": 0, "exit": 0}, attempt=1)
        self.assertTrue(result["blocking"])
        self.assertTrue(any(a["failure_class"] == "no_ground_supports"
                            for a in result["actions"]))
        self.assertIsNone(result["auto_action"])

    def test_max_attempts_removes_auto_action(self):
        report = clean_report()
        report["cured"]["islands"] = 1
        result = classify_attempt(report, uv={"issues": 0, "exit": 0},
                                  attempt=3, max_attempts=3)
        self.assertIsNone(result["auto_action"])
        self.assertTrue(result["blocking"])

    def test_suction_thin_and_no_ground_are_blocking(self):
        report = clean_report()
        report["cured"]["suction_cups"] = 1
        report["cured"]["thin"] = 4
        report["supports"]["no_room_for"] = 2
        result = classify_attempt(report, uv={"issues": 0, "exit": 0})
        classes = {a["failure_class"] for a in result["actions"]}
        self.assertTrue({"suction_cups", "thin_walls", "no_ground_supports"} <= classes)
        self.assertTrue(result["blocking"])
        self.assertIsNone(result["auto_action"])

    def test_uvtools_issues_auto_reslice_only_when_otherwise_clear(self):
        result = classify_attempt(clean_report(), uv={"issues": 1, "exit": 0}, attempt=1)
        self.assertEqual(result["auto_action"],
                         {"kind": "reslice", "supports": "auto-heavy"})
        report = clean_report()
        report["supports"]["no_room_for"] = 1
        result = classify_attempt(report, uv={"issues": 1, "exit": 0}, attempt=1)
        self.assertIsNone(result["auto_action"])

    def test_slice_failure_is_retryable_until_budget_exhausted(self):
        report = clean_report()
        report["_slice_exit"] = 1
        report["_slice_exists"] = False
        result = classify_attempt(report, uv=None, attempt=1)
        action = result["actions"][0]
        self.assertEqual(action["failure_class"], "slice_failed")
        self.assertFalse(action["blocking"])
        self.assertEqual(result["auto_action"],
                         {"kind": "reslice", "supports": "auto"})
        final = classify_attempt(report, uv=None, attempt=3, max_attempts=3)
        self.assertTrue(final["actions"][0]["blocking"])
        self.assertIsNone(final["auto_action"])

    def test_multiple_shells_are_review_not_blocking(self):
        report = clean_report()
        report["repair"]["shells"] = 6
        result = classify_attempt(report, uv={"issues": 0, "exit": 0})
        action = result["actions"][0]
        self.assertEqual(action["failure_class"], "multiple_shells")
        self.assertFalse(action["blocking"])
        self.assertEqual(action["severity"], "review")

    def test_format_actions_is_readable(self):
        report = clean_report()
        report["fit"]["fits"] = False
        text = format_actions(classify_attempt(report, uv={"issues": 0, "exit": 0}))
        self.assertIn("does_not_fit", text)
        self.assertIn("scale", text.lower())


if __name__ == "__main__":
    unittest.main()
