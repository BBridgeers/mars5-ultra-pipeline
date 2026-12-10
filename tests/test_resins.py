from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path


class ResinRegistryTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.home = Path(self._tmp.name) / "mars5-home"
        self._old = {k: os.environ.get(k) for k in ("MARS5_HOME", "MARS5_RESIN")}
        os.environ["MARS5_HOME"] = str(self.home)
        os.environ.pop("MARS5_RESIN", None)
        # Import after setting the environment so module-level constants are not involved.
        from mars5 import resins
        self.resins = resins

    def tearDown(self) -> None:
        for key, value in self._old.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self._tmp.cleanup()

    def test_init_creates_bench_default(self) -> None:
        data = self.resins.ensure_config()
        self.assertEqual(data["printer"], "elegoo-mars-5-ultra")
        self.assertEqual(data["default_resin"], "bench-rock")
        resolved = self.resins.resolve_resin()
        self.assertTrue(Path(resolved["profile"]).is_file())
        self.assertEqual(resolved["source"], "registry")

    def test_add_use_and_list(self) -> None:
        self.resins.ensure_config()
        source = self.home / "clear-green.toml"
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text("name = \"Clear Green\"\nlayer_height_mm = 0.05\n", encoding="utf-8")
        result = self.resins.add_resin(
            "clear-green", source, label="Water Washable 2.0 Clear Green",
            brand="Elegoo", resin_type="Water Washable 2.0", color="Clear Green",
            lot="LOT-1", expiry="2027-08-26",
        )
        self.assertEqual(result["name"], "clear-green")
        self.assertTrue(Path(result["profile"]).is_file())
        self.resins.set_default("clear-green")
        resolved = self.resins.resolve_resin()
        self.assertEqual(resolved["name"], "clear-green")
        self.assertEqual(resolved["metadata"]["color"], "Clear Green")
        rows = self.resins.list_resins()
        self.assertEqual(len(rows), 2)
        self.assertTrue(any(row["default"] for row in rows if row["name"] == "clear-green"))

    def test_unknown_resin_is_rejected(self) -> None:
        self.resins.ensure_config()
        with self.assertRaises(self.resins.ResinError):
            self.resins.resolve_resin("does-not-exist")

    def test_invalid_profile_is_rejected(self) -> None:
        self.resins.ensure_config()
        source = self.home / "bad.toml"
        source.write_text("not = [", encoding="utf-8")
        with self.assertRaises(self.resins.ResinError):
            self.resins.add_resin("bad", source)

    def test_printer_mismatch_is_rejected(self) -> None:
        self.resins.ensure_config()
        config = json.loads(self.resins.config_path().read_text(encoding="utf-8"))
        config["printer"] = "some-other-printer"
        self.resins.config_path().write_text(json.dumps(config), encoding="utf-8")
        with self.assertRaises(self.resins.ResinError):
            self.resins.ensure_config()


if __name__ == "__main__":
    unittest.main()
