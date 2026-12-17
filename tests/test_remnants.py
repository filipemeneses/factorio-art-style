"""Remnants (the corpse a destroyed building leaves) outside Blender: settings, the spec variant,
the packer and the generated mod. tests/blender_wreck.py covers the wreck itself."""
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "blender"))
import kit
import kit_mod
import spritesheet

try:
    from fakit import layout          # needs mathutils (Blender, or the mathutils wheel)
except ImportError:
    layout = None


class SpecTests(unittest.TestCase):
    def test_destroyed_example_extends_v5(self):
        base = kit.load_spec(ROOT / "examples/reedworks-v5/reedworks.yaml")
        spec = kit.load_spec(ROOT / "examples/reedworks-destroyed/reedworks.yaml")
        self.assertEqual(spec["name"], "fa-reedworks-destroyed")
        self.assertEqual(spec["parts"], base["parts"])
        self.assertIsInstance(spec["remnants"], dict)
        self.assertNotIn("remnants", base)

    def test_configs_flag(self):
        with tempfile.TemporaryDirectory() as d:
            paths = kit.Paths(Path(d) / "x.yaml", {"name": "x"})
            self.assertEqual(paths.suffixes(), [""])                 # nothing built yet
            paths.build.mkdir()
            paths.report.write_text('{"configs": ["", "-remnants"]}', encoding="utf-8")
            self.assertEqual(paths.suffixes(), ["", "-remnants"])
            self.assertEqual(paths.suffixes(["remnants"]), ["-remnants"])
            self.assertEqual(paths.suffixes(["main"]), [""])


@unittest.skipIf(layout is None, "fakit.layout needs mathutils")
class SettingsTests(unittest.TestCase):
    def test_values(self):
        self.assertIsNone(layout.remnants_settings(None))
        self.assertIsNone(layout.remnants_settings(False))
        self.assertEqual(layout.remnants_settings(True), {})
        self.assertEqual(layout.remnants_settings({"seed": 3, "scorch": 0.4}), {"seed": 3, "scorch": 0.4})
        self.assertEqual(layout.remnants_settings({"frames": 0}), {"frames": 0})     # no physics

    def test_rejects(self):
        for bad in ({"smoke": 1}, {"scorch": 2}, {"spread": -1}, {"frames": 10}, {"tilt": True}, "yes"):
            with self.assertRaises(ValueError, msg=repr(bad)):
                layout.remnants_settings(bad)

    def test_config(self):
        configs = layout.add_remnants({}, "fa-test", "building", [5, 5], {"seed": 2},
                                      footprint=[-2.5, -2.5, 2.5, 4.571], depth_scale=2 ** 0.5)
        cfg = configs[layout.REMNANTS_SUFFIX]
        self.assertEqual(cfg["name"], "fa-test-remnants")
        self.assertEqual(cfg["directions"], 1)
        self.assertEqual([L["pass"] for L in cfg["layers"]], ["main", "shadow"])
        self.assertTrue(all(L["collections"] == [layout.WRECK] for L in cfg["layers"]))
        self.assertEqual(cfg["remnants"]["seed"], 2)
        self.assertEqual(cfg["remnants"]["footprint"], [-2.5, -2.5, 2.5, 4.571])
        self.assertGreater(min(cfg["canvas"]), 5)                 # footprint plus heap and blast mark
        self.assertEqual(layout.add_remnants({}, "x", "building", [3, 3], None, footprint=[0, 0, 1, 1]), {})
        with self.assertRaises(ValueError):
            layout.add_remnants({}, "x", "turret", [2, 2], {}, footprint=[-1, -1, 1, 1])


class ModTests(unittest.TestCase):
    spec = {"name": "fa-test", "title": "Test", "tiles": [5, 5], "remnants": {"seed": 1},
            "factorio_version": "2.1", "prototype": {"copy": "assembling-machine/oil-refinery"},
            "parts": []}

    def test_corpse_prototype(self):
        with tempfile.TemporaryDirectory() as d:
            kit_mod.write_mod(d, "fa-test", self.spec, {})
            data = (Path(d) / "data.lua").read_text(encoding="utf-8")
            locale = (Path(d) / "locale/en/locale.cfg").read_text(encoding="utf-8")
        self.assertIn('type = "corpse"', data)
        self.assertIn('name = name .. "-remnants"', data)
        self.assertIn('final_render_layer = "remnants"', data)
        self.assertIn("tile_width = 5", data)
        self.assertIn('require(path .. name .. "-remnants-graphics").animation', data)
        self.assertIn("e.corpse = remnants.name", data)
        self.assertIn("data:extend({ e, item, recipe, remnants })", data)
        self.assertIn("fa-test-remnants=Test remnants", locale)

    def test_no_corpse_without_key(self):
        spec = dict(self.spec)
        del spec["remnants"]
        with tempfile.TemporaryDirectory() as d:
            kit_mod.write_mod(d, "fa-test", spec, {})
            data = (Path(d) / "data.lua").read_text(encoding="utf-8")
        self.assertNotIn("corpse", data)
        self.assertIn("data:extend({ e, item, recipe })", data)
        self.assertFalse(kit_mod.has_remnants({"kind": "turret", "remnants": True}))


class PackTests(unittest.TestCase):
    def test_bake_shadow(self):
        body = np.zeros((2, 2, 4), np.float32)
        body[0, 0] = (0.8, 0.6, 0.4, 1.0)
        shadow = np.zeros((2, 2, 4), np.float32)
        shadow[..., 3] = 1.0
        out = spritesheet.bake_shadow(body, shadow)
        self.assertTrue(np.allclose(out[0, 0], (0.8, 0.6, 0.4, 1.0)))       # body over shadow
        self.assertTrue(np.allclose(out[1, 1], (0, 0, 0, spritesheet.REMNANT_SHADOW)))

    def test_far_specks_cleared(self):
        sprite = np.zeros((800, 800, 4), np.float32)
        sprite[300:500, 300:500, 3] = 0.3                       # halo, up to 64 px out
        sprite[364:436, 364:436] = (0.5, 0.4, 0.3, 1.0)        # the heap
        sprite[2, 2, 3] = sprite[797, 797, 3] = 0.05            # specks at the canvas corners
        out = spritesheet.near_heap(sprite)                     # 2.5 tiles at 64 px
        self.assertEqual(out[2, 2, 3], 0)
        self.assertEqual(out[797, 797, 3], 0)
        self.assertTrue(np.array_equal(out[300:500, 300:500], sprite[300:500, 300:500]))

    def test_report_semi_share(self):
        arr = np.zeros((40, 40, 4), np.float32)
        arr[:20, :, :3] = np.linspace(0.1, 0.9, 40)[None, :, None]
        arr[:20, :, 3] = 1.0
        arr[20:30, :, 3] = 0.5                 # shadow: visible, partly transparent
        rep = spritesheet.remnants_report(arr)
        self.assertAlmostEqual(rep["semi share"], 1 / 3)
        self.assertEqual(set(spritesheet.REMNANTS_RANGES) - set(rep), set())

    def test_graphics_lua(self):
        lua = spritesheet.remnants_lua("fa-test-remnants", "__fa-test__/graphics/entity/fa-test/")
        self.assertIn('local path = "__fa-test__/graphics/entity/fa-test/"', lua)
        self.assertIn('util.sprite_load(path .. "fa-test-remnants", { scale = 0.5, direction_count = 1 })', lua)


if __name__ == "__main__":
    unittest.main()
