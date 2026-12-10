from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

AGENT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AGENT_ROOT))

try:
    import numpy as np
    import pymeshlab  # noqa: F401
    import trimesh
    MESH_DEPS = True
except Exception:
    MESH_DEPS = False

from mars5 import mesh as meshmod  # noqa: E402


@unittest.skipUnless(MESH_DEPS, "mesh dependencies are unavailable in this environment")
class MeshTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _broken_cube(self) -> Path:
        box = trimesh.creation.box(extents=(10, 20, 30))
        keep = np.ones(len(box.faces), dtype=bool)
        keep[:2] = False
        box.update_faces(keep)
        path = self.tmp / "broken.stl"
        box.export(path)
        return path

    def _flipped_cube(self) -> Path:
        box = trimesh.creation.box(extents=(10, 20, 30))
        faces = box.faces.copy()
        faces[0] = faces[0][::-1]
        flipped = trimesh.Trimesh(vertices=box.vertices.copy(), faces=faces, process=True)
        path = self.tmp / "flipped.stl"
        flipped.export(path)
        return path

    def test_inspect_detects_hole(self) -> None:
        path = self._broken_cube()
        loaded = meshmod.load_mesh(path)
        report = meshmod.inspect_mesh(loaded, path, assume_mm=True)
        self.assertFalse(report["watertight"])
        self.assertGreater(report["boundary_edges"], 0)
        self.assertEqual(report["holes"], 1)
        self.assertFalse(report["printable_topology"])

    def test_repair_restores_watertight_volume(self) -> None:
        path = self._broken_cube()
        out = self.tmp / "fixed.stl"
        report = meshmod.repair_mesh(path, out, assume_mm=True)
        self.assertEqual(report["status"], "ok")
        self.assertTrue(report["output"]["watertight"])
        self.assertAlmostEqual(report["output"]["volume"], 6000.0, delta=1.0)
        self.assertEqual(report["output"]["boundary_edges"], 0)
        self.assertEqual(report["output"]["nonmanifold_edges"], 0)
        self.assertTrue(out.is_file())

    def test_scale_and_3mf_output(self) -> None:
        path = self._broken_cube()
        out = self.tmp / "fixed.3mf"
        report = meshmod.repair_mesh(path, out, scale_longest_mm=60.0, assume_mm=True)
        self.assertEqual(report["status"], "ok")
        self.assertAlmostEqual(max(report["output"]["extents"]), 60.0, delta=0.1)
        self.assertAlmostEqual(report["output"]["volume"], 48000.0, delta=10.0)
        scene = trimesh.load(out)
        reloaded = scene.to_mesh()
        self.assertTrue(reloaded.is_watertight)

    def test_flipped_normals_are_inverted_outward(self) -> None:
        path = self._flipped_cube()
        out = self.tmp / "unflipped.stl"
        report = meshmod.repair_mesh(path, out, assume_mm=True)
        self.assertEqual(report["status"], "ok")
        self.assertTrue(report["output"]["winding_consistent"])
        self.assertGreater(report["output"]["volume"], 0)
        self.assertTrue(report["repair"]["inverted_after_repair"])

    def test_thin_plate_is_flagged(self) -> None:
        plate = trimesh.creation.box(extents=(10, 20, 0.5))
        path = self.tmp / "plate.stl"
        plate.export(path)
        out = self.tmp / "plate_fixed.stl"
        report = meshmod.repair_mesh(
            path, out, scale_longest_mm=20.0, thin_wall=True, assume_mm=True
        )
        self.assertEqual(report["status"], "ok")
        self.assertIsNotNone(report["thickness"])
        self.assertGreater(report["thickness"]["thin_fraction"], 0)
        self.assertTrue(report["operator_review_required"])

    def test_cli_writes_report(self) -> None:
        path = self._broken_cube()
        out = self.tmp / "cli_fixed.stl"
        report_path = self.tmp / "cli_report.json"
        result = subprocess.run(
            [
                sys.executable, "bench/mesh_check.py", str(path),
                "--out", str(out), "--scale-longest-mm", "60",
                "--report", str(report_path), "--json",
            ],
            cwd=AGENT_ROOT, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        report = json.loads(report_path.read_text(encoding="utf-8"))
        self.assertEqual(report["status"], "ok")
        self.assertTrue(out.is_file())


if __name__ == "__main__":
    unittest.main()
