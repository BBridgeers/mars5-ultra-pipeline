from __future__ import annotations

import unittest

from mars5.image_to_3d import ImageBackendError, _find_mesh, generate


class ImageBackendTests(unittest.TestCase):
    def test_find_mesh_in_nested_gradio_result(self):
        result = ({"value": ["/tmp/no.glb", "/tmp/model.glb"]}, "html", {}, 123)
        found = _find_mesh(result)
        self.assertIn(found, {"/tmp/no.glb", "/tmp/model.glb"})
        self.assertTrue(found.endswith(".glb"))

    def test_unknown_backend_is_rejected(self):
        with self.assertRaises(ImageBackendError):
            generate("nope.png", backend="not-a-backend", consent=True)

    def test_consent_required_before_upload(self):
        with self.assertRaises(ImageBackendError):
            generate("nope.png", backend="hunyuan", consent=False)

    def test_meshy_free_is_manual(self):
        with self.assertRaises(ImageBackendError):
            generate("nope.png", backend="meshy-free", consent=True)


if __name__ == "__main__":
    unittest.main()
