"""The `light:` key: a building's fire flickers and lights the ground (tools/kit_mod.py light_lua)."""
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import kit_mod  # noqa: E402

REPORT = {"tiles": [2.0, 2.0], "part_boxes": {
    "fire": {"lo": [0.6, -1.0, 0.03], "hi": [1.0, -0.6, 0.37], "type": "furnace_mouth"},
    "drum": {"lo": [-0.95, -1.0, 0.0], "hi": [0.95, 0.9, 0.87], "type": "cylinder"}}}
SPEC = {"name": "fa-x", "kind": "building", "tiles": [2, 2], "layout": "tiles",
        "prototype": {"copy": "furnace/stone-furnace"}}


class Light(unittest.TestCase):
    def test_no_key_no_light(self):
        self.assertEqual(kit_mod.light_lua(SPEC, REPORT, "furnace"), [])

    def test_a_light_at_the_foot_of_each_mouth(self):
        text = "\n".join(kit_mod.light_lua({**SPEC, "light": True}, REPORT, "furnace"))
        self.assertIn('v.effect = "flicker"', text)
        # the box centre on the ground, seen from the camera aimed at y = 0.2071 D
        sy = -math.sqrt(0.5) * (-0.8 - (math.sqrt(2) - 1))
        self.assertIn(f"shift = {{ 0.800, {sy:.3f} }}", text)
        self.assertEqual(text.count("intensity = 0.4"), 1)          # one mouth, one light

    def test_named_parts_and_options(self):
        lines = kit_mod.light_lua({**SPEC, "light": {"parts": ["drum"], "flicker": False, "size": 6}},
                                  REPORT, "furnace")
        text = "\n".join(lines)
        self.assertNotIn("flicker", text)
        self.assertIn("size = 6", text)

    def test_what_it_refuses(self):
        with self.assertRaises(ValueError):
            kit_mod.light_lua({**SPEC, "light": {"parts": ["nope"]}}, REPORT, "furnace")
        with self.assertRaises(ValueError):
            kit_mod.light_lua({**SPEC, "light": True}, REPORT, "storage-tank")
        with self.assertRaises(ValueError):
            kit_mod.light_lua({**SPEC, "light": True, "directions": 4}, REPORT, "furnace")
        with self.assertRaises(ValueError):
            kit_mod.light_lua({**SPEC, "light": True}, {"tiles": [2, 2], "part_boxes": {}}, "furnace")


if __name__ == "__main__":
    unittest.main()
