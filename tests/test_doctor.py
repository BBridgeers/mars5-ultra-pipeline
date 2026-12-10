from __future__ import annotations

import unittest

from mars5.doctor import check


class DoctorTests(unittest.TestCase):
    def test_report_shape(self):
        report = check()
        self.assertIn("checks", report)
        self.assertIn("printer_contact", report)
        self.assertFalse(report["printer_contact"])
        self.assertEqual(report["printer"], "elegoo-mars-5-ultra (only supported printer)")
        names = {item["name"] for item in report["checks"]}
        self.assertTrue({"python", "encrust", "uvtools", "config", "intake_ui"} <= names)


if __name__ == "__main__":
    unittest.main()
