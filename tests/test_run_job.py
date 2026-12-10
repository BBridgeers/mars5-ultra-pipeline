from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

AGENT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AGENT_ROOT))

from bench import run_job  # noqa: E402
from mars5.ledger import Mars5Ledger  # noqa: E402


class RunJobHelperTests(unittest.TestCase):
    def test_json_from_noisy_stdout(self):
        value = run_job.json_from_stdout('log line\n{"status":"ok","fit":{"fits":true}}\n')
        self.assertEqual(value["status"], "ok")
        self.assertTrue(value["fit"]["fits"])

    def test_parse_uvtools_last_issue_count(self):
        self.assertEqual(run_job.parse_uvtools("Issues: 3\nlater Issues: 0\n"), 0)
        self.assertIsNone(run_job.parse_uvtools("no report"))


class MeasurementGateTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        try:
            import trimesh
        except Exception as exc:  # pragma: no cover
            self.skipTest(f"trimesh unavailable: {exc}")
        self.glb = self.tmp / "unmeasured.glb"
        trimesh.creation.box(extents=(20, 20, 20)).export(self.glb)
        self.db = self.tmp / "ledger.db"

    def tearDown(self):
        self._tmp.cleanup()

    def test_image_derived_mesh_without_measurement_is_blocked(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = run_job.main([
                str(self.glb), "--object", "unmeasured cube", "--skip-uvtools",
                "--db", str(self.db),
            ])
        self.assertEqual(code, 1)
        report = json.loads(out.getvalue())
        self.assertEqual(report["status"], "blocked")
        self.assertEqual(report["actions"][0]["failure_class"], "missing_measurement")
        ledger = Mars5Ledger(self.db)
        jobs = ledger.jobs(10)
        ledger.close()
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["status"], "blocked")
        self.assertEqual(jobs[0]["outcome"], "blocked_missing_measurement")


if __name__ == "__main__":
    unittest.main()
