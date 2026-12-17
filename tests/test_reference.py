import sys
import unittest
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "blender"))
from fakit.hydraulics import route
from kit import load_spec
from reference import extract


class ReferenceTests(unittest.TestCase):
    def setUp(self):
        self.spec = load_spec(ROOT / "examples/reedworks/reedworks.yaml")

    def test_grounding(self):
        for color, expected in [((79, 96, 49), "green"), ((142, 136, 119), "concrete")]:
            extract(Image.new("RGB", (100, 200), color), self.spec)
            head = next(p for p in self.spec["parts"] if p["id"] == "head")
            self.assertEqual(head["paint"], expected)

    def test_reedworks_v2_grounding(self):
        spec = load_spec(ROOT / "examples/reedworks-v2/reedworks.yaml")
        extract(Image.new("RGB", (112, 92), (142, 136, 119)), spec)
        parts = {p["id"]: p for p in spec["parts"]}
        self.assertEqual(parts["spill"]["into"], "pool")
        self.assertEqual(parts["pool"]["playback"], "ambient")
        self.assertEqual(parts["spill"]["playback"], "working")
        self.assertEqual(parts["head"]["paint"], "concrete")

    def test_bad_reference(self):
        region = self.spec["reference"]["regions"][0]
        region["parts"] = ["missing"]
        with self.assertRaisesRegex(ValueError, "unknown reference target"):
            extract(Image.new("RGB", (8, 8)), self.spec)
        region["box"] = [1, 1, 0, 0]
        with self.assertRaisesRegex(ValueError, "normalized"):
            extract(Image.new("RGB", (8, 8)), self.spec)


class SpillwayTests(unittest.TestCase):
    wall = ((-2.29, .006, 0), (.75, 3.366, 2.01))
    pool = ((-2.13, -1.84, .67), (1.05, -.02, .94))

    def test_auto_drop(self):
        params = route(self.wall, self.pool, 1.34, .23)
        self.assertAlmostEqual(params["height"], .93)
        self.assertAlmostEqual(params["at"][1], -1.87)
        self.assertAlmostEqual(params["z"], -1.15)

    def test_wake_clearance(self):
        short = ((-2.13, -1, .67), self.pool[1])
        route(self.wall, short, 1)
        with self.assertRaisesRegex(ValueError, "wake"):
            route(self.wall, short, 1, wake=.5)

    def test_unreachable(self):
        with self.assertRaisesRegex(ValueError, "miss"):
            route(self.wall, ((0, -2, 0), (3, 0, .27)), 1)
        with self.assertRaisesRegex(ValueError, "positive fall"):
            route(self.wall, self.pool, 1, recess=1.9)
        with self.assertRaisesRegex(ValueError, "supporting wall"):
            route(self.wall, self.pool, 4)
