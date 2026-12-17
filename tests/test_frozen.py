"""The frozen patch outside Blender: spec variants, packing and the generated mod."""
import sys
import tempfile
import types
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import kit
import kit_mod
import spritesheet


class SpecVariantTests(unittest.TestCase):
    def test_frozen_example_extends_v5(self):
        base = kit.load_spec(ROOT / "examples/reedworks-v5/reedworks.yaml")
        spec = kit.load_spec(ROOT / "examples/reedworks-frozen/reedworks.yaml")
        self.assertEqual(spec["name"], "fa-reedworks-frozen")
        self.assertEqual(spec["parts"], base["parts"])
        self.assertIn("frozen", spec)
        self.assertNotIn("extends", spec)

    def test_extends_needs_own_name_and_no_loop(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "a.yaml").write_text("extends: b.yaml\nname: a\n", encoding="utf-8")
            (d / "b.yaml").write_text("extends: a.yaml\nname: b\n", encoding="utf-8")
            (d / "c.yaml").write_text("extends: ../reedworks.yaml\n", encoding="utf-8")
            with self.assertRaises(SystemExit):
                kit.load_spec(d / "a.yaml")
            with self.assertRaises(SystemExit):
                kit.load_spec(d / "c.yaml")


class ModTests(unittest.TestCase):
    def test_heating_energy(self):
        self.assertIsNone(kit_mod.heating_energy({"tiles": [3, 3]}))
        self.assertIsNone(kit_mod.heating_energy({"tiles": [3, 3], "frozen": False}))
        self.assertEqual(kit_mod.heating_energy({"tiles": [3, 3], "frozen": True}), "100kW")
        self.assertEqual(kit_mod.heating_energy({"tiles": [5, 5], "frozen": {}}), "200kW")
        self.assertEqual(kit_mod.heating_energy({"tiles": [1, 1], "frozen": {}}), "50kW")
        self.assertEqual(kit_mod.heating_energy({"tiles": [5, 5], "frozen": {"heating": "1MW"}}), "1MW")

    def test_mod_files(self):
        spec = {"name": "fa-test", "tiles": [5, 5], "frozen": {}, "factorio_version": "2.1",
                "prototype": {"copy": "assembling-machine/oil-refinery"}, "parts": []}
        with tempfile.TemporaryDirectory() as d:
            kit_mod.write_mod(d, "fa-test", spec, {})
            data = (Path(d) / "data.lua").read_text(encoding="utf-8")
            fixes = (Path(d) / "data-final-fixes.lua").read_text(encoding="utf-8")
        self.assertIn('e.heating_energy = "200kW"', data)
        self.assertIn('if feature_flags["freezing"] then', data)
        self.assertIn('data.raw["assembling-machine"]["oil-refinery"]', fixes)
        self.assertIn("pipe_covers_frozen", fixes)

    def test_no_frozen_files_without_key(self):
        spec = {"name": "fa-test", "tiles": [3, 3], "factorio_version": "2.1", "parts": []}
        with tempfile.TemporaryDirectory() as d:
            kit_mod.write_mod(d, "fa-test", spec, {})
            self.assertFalse((Path(d) / "data-final-fixes.lua").exists())
            self.assertNotIn("heating_energy", (Path(d) / "data.lua").read_text(encoding="utf-8"))

    def test_four_facings_join_patches(self):
        lua = "\n".join(kit_mod.four_way_graphics({"name": "fa-test"}))
        self.assertIn("frozen[way] = set.frozen_patch", lua)
        self.assertIn("reset_animation_when_frozen = true", lua)


class PackTests(unittest.TestCase):
    args = types.SimpleNamespace(sharpen=0.0, clarity=0.0, cavity=0.0, edges=0.0, contrast_radius=3.0,
                                 highlights=0.0)

    def test_cover_becomes_alpha(self):
        look = np.ones((4, 4, 4), np.float32)
        cover = np.zeros((4, 4, 4), np.float32)
        cover[:2, ..., :3] = 0.5
        out = spritesheet.frozen_patch(look, cover, self.args)
        self.assertTrue(np.allclose(out[:2, ..., 3], 0.5))
        self.assertTrue(np.all(out[2:, ..., 3] == 0))
        srgb = spritesheet.frozen_patch(look, cover, self.args, srgb=True)
        self.assertAlmostEqual(float(srgb[0, 0, 3]), 0.214, places=2)    # 0.5 display -> linear

    def test_graphics_lua(self):
        manifest = {"layers": [{"name": "base", "pass": "main"}, {"name": "frozen", "pass": "frozen"}]}
        packed = {"base": {"frames_per_dir": 1}, "frozen": {"frames_per_dir": 1}}
        kinds = {"base": "main", "frozen": "frozen"}
        lua = spritesheet.gen_graphics_lua("fa-test", "__m__/g", manifest, packed, kinds, 1, 0.5, "single", 1)
        anim = lua.split("graphics.frozen_patch")[0]
        self.assertNotIn("fa-test-frozen", anim)
        self.assertIn('graphics.frozen_patch = layer("fa-test-frozen", { })', lua)
        self.assertIn("graphics.reset_animation_when_frozen = true", lua)


if __name__ == "__main__":
    unittest.main()
