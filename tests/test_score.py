"""Offline audit regressions. Run with python -m unittest discover -s tests."""
import io
import json
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np
from PIL import Image, ImageOps

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import gamedata
import score
import calibrate


def frame():
    im = Image.new("RGBA", (128, 96))
    im.paste((220, 130, 50, 255), (16, 16, 48, 80))
    im.paste((40, 65, 90, 255), (48, 16, 80, 80))
    return im


class AuditTest(unittest.TestCase):
    def test_rules_and_origins(self):
        im = frame()
        shadow = Image.new("RGBA", (64, 64), "black")
        main = im, (48, 48)
        good = score.rule_measures(main, (shadow, (12, 32)), (1, 1))
        self.assertTrue(all(ok for _, ok in score.check_rules(good, True).values()))
        shadow.paste((100, 100, 100, 128), (0, 0, 64, 64))
        bad = score.rule_measures((ImageOps.mirror(im), (80, 0)), (shadow, (64, 32)), (2, 1))
        failed = {k for k, (_, ok) in score.check_rules(bad, True).items() if ok is False}
        self.assertEqual(failed, set(score.RULES) - {"shadow_layer"})
        missing = score.rule_measures(main)
        self.assertFalse(score.check_rules(missing, True)["shadow_layer"][1])
        self.assertIsNone(score.check_rules(missing, False)["shadow_layer"][1])

    def test_maps_match_measurements(self):
        maps = {}
        im = frame()
        im.paste((255, 0, 0, 180), (5, 5, 10, 10))
        m = score.metrics(im, maps)
        self.assertEqual(set(maps), {p[0] for p in score.PANELS})
        self.assertAlmostEqual(m["bright_pct"], maps["bright_pct"].sum() * 100 / m["pixels"])
        for k in ("strong_pct", "cool_pct"):
            self.assertFalse(maps[k][5, 5])
            self.assertAlmostEqual(m[k], maps[k].sum() * 100 / (64 * 64))
        self.assertTrue(maps["straight_pct"].any())
        self.assertTrue(maps["outline_straight_pct"].any())

    def test_png_needs_no_game(self):
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()), \
                patch.object(gamedata, "find_game", side_effect=AssertionError):
            path = Path(tmp) / "sprite.png"
            frame().save(path)
            args = ["--image", str(path), "--tiles", "1x1", "--out", tmp]
            score.main(args)
            card = Path(tmp) / "scorecard.json"
            result = json.loads(card.read_text())
            self.assertEqual(len(result["peers"]), 26)
            self.assertEqual(result["of"], 17)
            self.assertEqual(len(result["rules_untested"]), 5)
            self.assertTrue((Path(tmp) / "where.png").is_file())
            score.main(args + ["--peer", "lab", "--peer", "lab"])
            result = json.loads(card.read_text())
            self.assertEqual(result["of"], 16)
            self.assertIsNone(result["palette_ok"])
            self.assertIsNone(result["calibration"])

    def test_invalid_inputs(self):
        with tempfile.TemporaryDirectory() as tmp, redirect_stderr(io.StringIO()):
            image = Path(tmp) / "blank.png"
            shadow = Path(tmp) / "shadow.png"
            Image.new("RGBA", (64, 64)).save(image)
            frame().save(shadow)
            for extra in ([], ["--tiles", "0x2"], ["--shadow", str(shadow)], ["--entity", "car"]):
                with self.subTest(extra=extra), self.assertRaises(SystemExit) as err:
                    score.main(["--image", str(image), "--out", tmp, *extra])
                self.assertEqual(err.exception.code, 2)

    def test_reference_and_leave_one_out(self):
        ref = json.loads(score.REFERENCE.read_text())
        self.assertEqual(ref["metrics_version"], score.METRICS_VERSION)
        pool = ref["peers"]
        self.assertEqual(set(pool), set(sum(gamedata.PEER_SETS.values(), [])))
        peers = {n: pool[n] for n in gamedata.PEER_SETS["vehicle"]}
        before = score.make_bands(peers, pool, exclude=("car",))
        pool["car"]["metrics"]["detail"] = 100
        self.assertEqual(before, score.make_bands(peers, pool, exclude=("car",)))
        for p in pool.values():
            self.assertTrue(all(ok for _, ok in score.check_rules(p["rules"], True).values()))

    def test_vehicle_calibration(self):
        pool = json.loads(score.REFERENCE.read_text())["peers"]
        vehicles = {n: p for n, p in pool.items() if p["kind"] == "vehicle"}
        before = score.calibration(vehicles, pool, profile=score.STANDARD_PROFILE)
        now = score.calibration(vehicles, pool)
        self.assertGreater(now["none"], before["none"])
        self.assertLess(sum(now["counts"].values()), sum(before["counts"].values()))
        self.assertGreater(now["counts"]["cargo-wagon"], 0)
        for name in [None, *vehicles]:
            exclude = (name,) if name else ()
            old = score.make_bands(vehicles, pool, exclude, profile=score.STANDARD_PROFILE)
            new = score.make_bands(vehicles, pool, exclude)
            self.assertEqual(old["value_mean"], new["value_mean"])
            for key in score.DETAIL:
                self.assertEqual(old[key][0], new[key][0])
            for key in score.COLOUR:
                self.assertGreaterEqual(new[key][0], old[key][0])
                self.assertLessEqual(new[key][1], old[key][1])
            for key in ("value_p95", "value_p99", "bright_pct"):
                self.assertEqual(old[key][1], new[key][1])
            if new["value_p99"][0] <= 0.85:
                self.assertEqual(new["bright_pct"][0], 0)

    def test_paired_detection_does_not_trade_one_sprite_for_another(self):
        # Equal totals can hide a regression if different entities triggered them.
        sprites = {name: {"main": (frame(), None), "kind": "vehicle"} for name in ("a", "b")}
        folds = {name: Mock() for name in sprites}
        folds["a"].new_flags.return_value = ["detail"]
        folds["b"].new_flags.return_value = []
        swapped = {"a": folds["b"], "b": folds["a"]}
        lost = calibrate.edit_table([], sprites, {"mirror": ImageOps.mirror}, swapped, folds)
        self.assertEqual(lost, ["a (mirror)"])

    def test_vehicle_minimum_and_vanilla_holdout(self):
        pool = json.loads(score.REFERENCE.read_text())["peers"]
        vehicles = {n: p for n, p in pool.items() if p["kind"] == "vehicle"}
        small = dict(list(vehicles.items())[:4])
        self.assertEqual(score.make_bands(small, pool, profile=score.VEHICLE_PROFILE),
                         score.make_bands(small, pool, profile=score.STANDARD_PROFILE))
        subject = {"main": (frame(), None), "kind": "vehicle", "type": "car"}
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()), \
                patch.object(score, "load_subject", return_value=(subject, "car", None)), \
                patch.object(score, "peer_records", return_value=pool.copy()), \
                patch.object(gamedata, "find_game", return_value=(None, tmp)), \
                patch.object(gamedata, "game_version", return_value="test"):
            score.main(["--entity", "car", "--out", tmp])
            result = json.loads((Path(tmp) / "scorecard.json").read_text())
        self.assertNotIn("car", result["peers"])
        self.assertEqual(result["calibration"], score.calibration(vehicles, pool))
        held_out = score.make_bands(vehicles, pool, exclude=("car",))
        for key, label in score.METRICS.items():
            self.assertEqual(result["bands"][label][:2], list(held_out[key][:2]))

    def test_stationary_bands_and_custom_peers(self):
        pool = json.loads(score.REFERENCE.read_text())["peers"]
        stationary = {n: p for n, p in pool.items() if p["kind"] != "vehicle"}
        self.assertEqual(score.make_bands(stationary, pool),
                         score.make_bands(stationary, pool, profile=score.STANDARD_PROFILE))
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            path = Path(tmp) / "frame.png"
            frame().save(path)
            args = ["--image", str(path), "--kind", "vehicle", "--out", tmp]
            score.main(args)
            card = Path(tmp) / "scorecard.json"
            self.assertEqual(json.loads(card.read_text())["band_profile"], score.VEHICLE_PROFILE)
            args.extend(["--heading", "sw"])
            score.main(args)
            result = json.loads(card.read_text())
            self.assertEqual(result["heading"], "SW")
            self.assertEqual(result["band_profile"], score.DIRECTION_PROFILE)
            self.assertIsNone(result["calibration"])
            for n in gamedata.PEER_SETS["vehicle"]:
                args.extend(["--peer", n])
            score.main(args)
            self.assertEqual(json.loads(card.read_text())["band_profile"], score.STANDARD_PROFILE)

    def test_zip_and_layer_selection(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "test.zip"
            buf = io.BytesIO()
            frame().save(buf, format="PNG")
            with zipfile.ZipFile(archive, "w") as z:
                z.writestr("readme.txt", "")
                z.writestr("test_1/info.json", '{"name":"test","version":"1"}')
                z.writestr("test_1/frame.png", buf.getvalue())
            files = gamedata.Files(tmp, [archive])
            layer = {"stripes": [{"filename": "__test__/frame.png", "x": 48, "y": 16}],
                     "size": 32, "shift": {"x": 0.5, "y": 0}}
            layers = [layer, dict(layer, draw_as_shadow=True), dict(layer, apply_runtime_tint=True),
                      dict(layer, draw_as_glow=True)]
            proto = {"collision_box": [[-0.4, -0.4], [0.4, 0.4]],
                     "graphics_set": {"animation": {"north": {"layers": layers}}}}
            sprites = gamedata.entity_sprites({"furnace": {"test": proto}}, "test", files)
            im, origin = sprites["main"]
            self.assertEqual(im.size, (64, 64))
            self.assertEqual(origin, (0, 32))
            self.assertTrue(np.all(np.asarray(im) == (40, 65, 90, 255)))
            self.assertEqual(sprites["shadow"][1], origin)
            self.assertEqual(sprites["tiles"], (1, 1))
