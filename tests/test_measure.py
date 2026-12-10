from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

from intake.measure import MeasurementError, measure


class MeasureTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.photo = self.tmp / "part.png"
        image = Image.new("RGB", (600, 300), "white")
        draw = ImageDraw.Draw(image)
        # 100 px reference = 24.26 mm; 200 px object = 48.52 mm
        draw.line([(50, 50), (150, 50)], fill="black", width=3)
        draw.line([(200, 150), (400, 150)], fill="black", width=3)
        image.save(self.photo)
        self.spec = {
            "reference": {"kind": "coin", "label": "US quarter", "known_mm": 24.26,
                          "points": [[50, 50], [150, 50]]},
            "dimensions": [
                {"name": "outer_diameter", "points": [[200, 150], [400, 150]]}
            ],
        }

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_two_point_scale_and_provenance(self) -> None:
        result = measure(self.photo, self.spec, out_dir=self.tmp / "out")
        self.assertAlmostEqual(result["scale_mm_per_px"], 0.2426, places=6)
        dim = result["dimensions"][0]
        self.assertAlmostEqual(dim["mm"], 48.52, places=3)
        self.assertEqual(dim["pixel_distance"], 200.0)
        self.assertEqual(dim["source"]["reference_known_mm"], 24.26)
        self.assertEqual(len(result["photo"]["sha256"]), 64)
        self.assertTrue(Path(result["annotated"]).is_file())
        self.assertTrue(Path(result["measurement_json"]).is_file())

    def test_operator_confirmation_is_recorded(self) -> None:
        result = measure(self.photo, self.spec, out_dir=self.tmp / "out2",
                         operator_confirmed=True)
        self.assertTrue(result["operator_confirmed"])

    def test_reference_must_be_real_length(self) -> None:
        spec = json.loads(json.dumps(self.spec))
        spec["reference"]["points"] = [[50, 50], [50, 50]]
        with self.assertRaises(MeasurementError):
            measure(self.photo, spec, out_dir=self.tmp / "out3")

    def test_points_must_be_inside_photo(self) -> None:
        spec = json.loads(json.dumps(self.spec))
        spec["dimensions"][0]["points"] = [[200, 150], [900, 150]]
        with self.assertRaises(MeasurementError):
            measure(self.photo, spec, out_dir=self.tmp / "out4")

    def test_silhouette_overlay_when_model_supplied(self) -> None:
        try:
            import trimesh
        except Exception as exc:  # pragma: no cover
            self.skipTest(f"trimesh unavailable: {exc}")
        model = self.tmp / "cube.stl"
        trimesh.creation.box(extents=(20, 20, 20)).export(model)
        result = measure(self.photo, self.spec, model_path=model,
                         out_dir=self.tmp / "out5")
        self.assertTrue(Path(result["silhouette_overlay"]).is_file())
        self.assertIn("Approximate", result["silhouette_note"])


if __name__ == "__main__":
    unittest.main()
