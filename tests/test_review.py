from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

AGENT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AGENT_ROOT))

from mars5.artifacts import JobWorkspace  # noqa: E402
from mars5.ledger import Mars5Ledger  # noqa: E402
from mars5.review import build_review  # noqa: E402


class ReviewTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.db = self.root / "workspace/ledger.db"
        self.ledger = Mars5Ledger(self.db)
        self.job = self.ledger.create_job(
            {"object": "review cube", "scale_source": "20 mm test cube",
             "printer": "Elegoo Mars 5 Ultra", "resin": "test resin"},
            "tester", "a" * 64,
        )
        for status in ("generated", "repaired", "prepared", "sliced", "validated"):
            self.ledger.set_status(self.job, status, f"test {status}")
        self.ledger.set_field(self.job, "outcome", "validated_offline")
        self.ws = JobWorkspace(self.root / "workspace/jobs", self.job)
        self.ledger.close()

        try:
            import trimesh
            self.mesh = self.ws.path("repaired", "cube.stl")
            trimesh.creation.box(extents=(20, 20, 20)).export(self.mesh)
        except Exception as exc:  # pragma: no cover
            self._tmp.cleanup()
            self.skipTest(f"mesh deps unavailable: {exc}")
        (self.ws.path("report", "run-report.json")).write_text(json.dumps({
            "status": "validated",
            "classification": {"actions": []},
            "attempts": [{"slice_sha256": "b" * 64, "slice_summary": {
                "fit": {"fits": True}, "cured": {"islands": 0, "suction_cups": 0},
                "supports": {"standing": 0, "no_room_for": 0}, "slicing": {"layers": 400},
                "oriented": {"rotate_deg": [0, 0, 0]}, "repair": {"shells": 1}}}],
        }), encoding="utf-8")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_builds_page_and_handoff(self) -> None:
        result = build_review(self.job, db=self.db, agent_root=self.root)
        self.assertTrue(Path(result["review_html"]).is_file())
        self.assertTrue(Path(result["handoff_md"]).is_file())
        self.assertTrue(Path(result["handoff_json"]).is_file())
        page = Path(result["review_html"]).read_text(encoding="utf-8")
        self.assertIn(self.job, page)
        self.assertIn("NOT PHYSICALLY VALIDATED", page)
        self.assertIn("Rotatable model", page)
        handoff = Path(result["handoff_md"]).read_text(encoding="utf-8")
        self.assertIn("NOT PERFORMED", handoff)
        self.assertIn(self.job, handoff)
        evidence = json.loads(Path(result["handoff_json"]).read_text(encoding="utf-8"))
        self.assertTrue(evidence["not_physically_validated"])
        self.assertEqual(evidence["job_id"], self.job)


if __name__ == "__main__":
    unittest.main()
