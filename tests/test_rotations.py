import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from rotations import rotate_spec, turn  # noqa: E402


class RotationTests(unittest.TestCase):
    spec = {"name": "m", "directions": 4, "parts": [
        {"id": "in", "type": "port", "side": "south", "offset": -1.0},
        {"id": "out", "type": "port", "side": "north", "offset": 2.0},
        {"id": "tank", "type": "tank", "at": [1.0, 2.0], "axis": "x"},
        {"id": "run", "type": "pipe", "path": [[1.0, 2.0, 0.5], "tank.north"]},
        {"id": "lamp", "type": "lamp", "on": "tank.south", "at": [0.2, 0.4]},
    ]}

    def test_quarter_turns_are_clockwise(self):
        self.assertEqual(turn(0, 1, 1), (1, 0))             # north goes east
        self.assertEqual(turn(3, 4, 4), (3, 4))

    def test_connections_follow_the_game(self):
        parts = {p["id"]: p for p in rotate_spec(self.spec, "east")["parts"]}
        self.assertEqual((parts["in"]["side"], parts["in"]["offset"]), ("west", 1.0))
        self.assertEqual((parts["out"]["side"], parts["out"]["offset"]), ("east", -2.0))

    def test_ground_plan_turns_and_wall_mounts_stay(self):
        out = rotate_spec(self.spec, "east")
        parts = {p["id"]: p for p in out["parts"]}
        self.assertEqual(out["name"], "m-east")
        self.assertEqual(out["gfx"], "m")
        self.assertEqual(parts["tank"]["at"], [2.0, -1.0])
        self.assertEqual(parts["tank"]["axis"], "y")
        self.assertEqual(parts["run"]["path"], [[2.0, -1.0, 0.5], "tank.east"])
        self.assertEqual(parts["lamp"]["at"], [0.2, 0.4])

    def test_north_is_unchanged(self):
        out = rotate_spec(self.spec, "north")
        self.assertEqual(out["name"], "m")
        self.assertEqual(out["parts"], self.spec["parts"])


if __name__ == "__main__":
    unittest.main()
