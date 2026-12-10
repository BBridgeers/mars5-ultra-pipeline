from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

from mars5.ledger import Mars5Ledger
from mars5.settings import build_settings, settings_sha256, write_settings


class SettingsTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.db = self.root / "workspace/ledger.db"
        self.profile = self.root / "resin.toml"
        self.profile.write_text(
            "layer_height_mm = 0.05\n"
            "exposure_s = 2.75\n"
            "bottom_exposure_s = 30.0\n"
            "bottom_layers = 2\n"
            "lift_distance_mm = 6.0\n"
            "lift_speed_mm_min = 65.0\n"
            "retract_distance_mm = 6.0\n"
            "retract_speed_mm_min = 150.0\n"
            "[waits]\n"
            "after_retract_s = 0.5\n",
            encoding="utf-8",
        )
        ledger = Mars5Ledger(self.db)
        self.job = ledger.create_job({
            "object": "settings test", "printer": "elegoo-mars-5-ultra",
            "resin_profile": str(self.profile), "resin": "test resin",
            "support_strategy": "auto", "scale_source": "authored mm",
            "quality_policy": {"name": "first-pass-minimum-artifact"},
        }, "tester", "a" * 64)
        ledger.set_status(self.job, "generated")
        ledger.set_status(self.job, "repaired")
        ledger.set_status(self.job, "prepared")
        ledger.set_status(self.job, "sliced")
        ledger.set_status(self.job, "validated")
        ledger.set_field(self.job, "slice_sha256", "b" * 64)
        ledger.close()
        report = self.root / "workspace/jobs" / self.job / "report"
        report.mkdir(parents=True)
        (report / "rodin_star_150mm_slice.json").write_text(json.dumps({
            "slice": {"sha256": "b" * 64, "json": {
                "fit": {"fits": True},
                "cured": {"islands": 0, "suction_cups": 0},
                "supports": {"standing": 661, "no_room_for": 13},
                "slicing": {"layers": 3000, "layer_height_mm": 0.05},
                "oriented": {"rotate_deg": [0, 0, 0]},
            }},
        }), encoding="utf-8")
        (report / "rodin_150_uvtools_issues.txt").write_text("Issues: 0\n", encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def test_settings_include_profile_and_slice_values(self):
        settings = build_settings(self.job, db=self.db, agent_root=self.root)
        values = {f["key"]: f["value"] for f in settings["fields"]}
        self.assertEqual(values["exposure_s"], 2.75)
        self.assertEqual(values["bottom_exposure_s"], 30.0)
        self.assertEqual(values["layers"], 3000)
        self.assertEqual(values["support_no_ground"], 13)
        self.assertEqual(values["uvtools_issues"], 0)
        self.assertIn("firmware", settings["unknown"])

    def test_write_settings_creates_markdown_and_json(self):
        result = write_settings(self.job, db=self.db, agent_root=self.root)
        md = Path(result["print_settings_md"]).read_text(encoding="utf-8")
        js = json.loads(Path(result["print_settings_json"]).read_text(encoding="utf-8"))
        self.assertIn("Suggested print settings", md)
        self.assertIn("HUMAN SIGN-OFF REQUIRED", md)
        self.assertIn("firmware", js["unknown"])
        self.assertEqual(result["settings_sha256"], settings_sha256(js))


if __name__ == "__main__":
    unittest.main()
