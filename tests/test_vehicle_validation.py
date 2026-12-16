"""Offline tests for directional extraction and paired validation."""
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import gamedata as game
import calibrate
import score
import validate_vehicles as validation


class DirectionTest(unittest.TestCase):
    def test_stripes_select_frame_zero_across_files(self):
        layer = {"size": 2, "frame_count": 2, "direction_count": 8, "scale": 0.5,
                 "stripes": [{"filename": "one", "width_in_frames": 2, "height_in_frames": 3},
                             {"filename": "two", "width_in_frames": 2, "height_in_frames": 5,
                              "x": 1, "y": 2}]}
        im = Image.new("RGBA", (5, 12))
        im.paste("red", (1, 4, 3, 6))
        files = Mock()
        files.open.return_value = im
        sprite = validation.body([layer], files, 4)
        files.open.assert_called_once_with("two")
        self.assertEqual(sprite.getpixel((0, 0)), (255, 0, 0, 255))
        self.assertIn("stripes", layer)
        with self.assertRaises(ValueError):
            game.oriented_layer(dict(layer, stripes=layer["stripes"][:1]), 7)

    def test_split_sheets_and_front_back_symmetry(self):
        layer = {"width": 12, "height": 10, "direction_count": 16, "line_length": 2,
                 "filenames": ["a", "b", "c", "d"], "lines_per_file": 2,
                 "back_equals_front": True}
        east = game.oriented_layer(layer, 2)
        self.assertEqual(east["filename"], "c")
        self.assertEqual(east["position"], (0, 0))
        self.assertEqual(game.oriented_layer(layer, 6), east)
        self.assertEqual(game.oriented_layer(dict(layer, back_equals_front=False), 3)["position"], (0, 10))
        self.assertEqual(game.oriented_layer(layer, 0), layer)

    def test_single_file_and_static_layers(self):
        base = {"filename": "base", "size": 20}
        self.assertEqual(game.oriented_layer(base, 5), base)
        moving = dict(base, direction_count=24, line_length=8, position=[1, 2])
        self.assertEqual(game.oriented_layer(moving, 3)["position"], (21, 22))
        with self.assertRaises(ValueError):
            game.oriented_layer(dict(moving, direction_count=6), 1)


class ValidationTest(unittest.TestCase):
    def test_interior_step_ignores_transparency_and_border(self):
        im = Image.new("RGBA", (12, 12), "black")
        im.putpixel((0, 5), (255, 255, 255, 255))
        im.putpixel((6, 6), (255, 255, 255, 0))
        self.assertEqual(score.interior_step(im), 0)
        self.assertEqual(score.interior_step(Image.new("RGBA", (1, 1))), 0)

    def test_interior_floor_requires_a_crisp_step_on_each_frame(self):
        ref = json.loads(score.REFERENCE.read_text(encoding="utf-8"))
        directions = score.direction_reference(ref["game_version"])
        peers, bands = validation.comparison(ref["peers"], "car")[1]
        del directions["car"]
        self.assertIsNone(score.interior_limits(peers, "E", directions))
        limits = score.interior_limits(peers, "NE", directions)
        im = Image.new("RGBA", (20, 20), "black")
        im.paste("white", (10, 0, 20, 20))
        self.assertEqual(score.interior_step(im), 1)
        adjusted = score.interior_bands(bands, limits, {"interior_step": 1})
        key = "straight_pct"
        self.assertEqual({k for k in bands if bands[k] != adjusted[k]}, {key})
        self.assertTrue(0 < adjusted[key][0] < bands[key][0])
        self.assertEqual(adjusted[key][1], bands[key][1])
        for label in ("blur 0.7 px", "contrast x0.8"):
            step = score.interior_step(calibrate.MILD_EDITS[label](im))
            self.assertLessEqual(step, 0.8)
            self.assertEqual(score.interior_bands(bands, limits, {"interior_step": step}), bands)
        self.assertEqual(score.interior_bands(bands, limits, {"interior_step": 204/255}), bands)

    def test_training_never_uses_compass_slots(self):
        reference = json.loads(score.REFERENCE.read_text(encoding="utf-8"))
        vehicles = score.direction_reference(reference["game_version"])
        self.assertEqual(set(vehicles), set(game.PEER_SETS["vehicle"]))
        hashes = set()
        for vehicle in vehicles.values():
            period = vehicle["period"]
            expected = {i + d for i in range(8, period, 16) for d in (-1, 1)}
            self.assertEqual(set(map(int, vehicle["samples"])), expected)
            hashes.update(s["sha256"] for s in vehicle["samples"].values())
        self.assertEqual(len(hashes), 40)
        layer = dict(filename="body", size=1, direction_count=128,
                     back_equals_front=True, line_length=128)
        self.assertEqual(game.oriented_layer(layer, 39, divisions=64)["position"], (28, 0))

    def test_directional_folds_and_invariants(self):
        reference = json.loads(score.REFERENCE.read_text(encoding="utf-8"))
        directions = score.direction_reference(reference["game_version"])
        models = validation.comparison(reference["peers"], "car")
        del directions["car"]  # a held-out design must never supply even a neighbour
        peers, baseline = models[1]
        key = "outline_straight_pct"
        for h in ("N", "E", "S", "W", "static", "frame 3"):
            old, new = validation.directional_comparison(models, h, directions)
            self.assertEqual(old, new)
        floors = set()
        for h in score.HEADINGS[1::2]:
            bands = score.direction_bands(baseline, peers, h, directions)
            self.assertEqual({k for k in bands if bands[k] != baseline[k]}, {key})
            self.assertEqual(bands[key][1], baseline[key][1])
            self.assertTrue(0 < bands[key][0] < baseline[key][0])
            floors.add(bands[key][0])
        self.assertGreater(len(floors), 1)

    def test_entire_design_held_out(self):
        pool = json.loads(score.REFERENCE.read_text(encoding="utf-8"))["peers"]
        before = validation.comparison(pool, "car")
        for peers, bands in before:
            self.assertNotIn("car", peers)
            self.assertEqual(len(peers), 5)
            self.assertEqual(len(bands), 17)
        pool["car"]["metrics"] = {k: 0 for k in score.METRICS}
        pool["car"]["palette"] = None
        self.assertEqual(before, validation.comparison(pool, "car"))
        self.assertEqual(6, len(validation.comparison(
            json.loads(score.REFERENCE.read_text(encoding="utf-8"))["peers"])[0][0]))

    def test_baseline_is_the_tested_heading(self):
        pool = json.loads(score.REFERENCE.read_text(encoding="utf-8"))["peers"]
        frame = pool["car"]
        frame["metrics"]["detail"] = 10
        mirror = {**frame, "rules": {"light": -1}}
        records = {"clean": frame, "unchanged": frame, "mirrored": mirror}
        for flags, hits in validation.evaluate(records, validation.comparison(pool, "car")):
            self.assertIn("detail", flags)
            self.assertEqual(hits, {"mirrored"})

    def test_paired_losses_across_headings(self):
        a, b = (set(), {"blur"}), (set(), set())
        rows = [("design", "E", a, b), ("design", "S", b, a)]
        self.assertEqual(validation.edit_counts(rows, ["blur"]),
                         (1, 1, [("design", "E", "blur")], [("design", "S", "blur")]))
        with self.assertRaisesRegex(ValueError, "lost"):
            validation.check_regression({"held": rows}, "held")
