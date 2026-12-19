import contextlib
import io
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import concept  # noqa: E402
import creature_kit as ck  # noqa: E402
import creature_new as cn  # noqa: E402

# a reference card as `kit.py ref IMAGE --out FOLDER --creature` writes it: a dark brown shell with
# lighter copper tones, black shadow, grey patches and a little vivid green
CARD = {"source": "concept.png", "size": [600, 600], "cut": "alpha", "box": [130, 90, 457, 508], "aspect": 1.28,
        "colours": [{"hex": "#3d2e25", "lab": [20.1, 5.9, 8.3], "share": 0.52},
                    {"hex": "#674636", "lab": [32.8, 11.7, 15.5], "share": 0.21},
                    {"hex": "#191412", "lab": [7.6, 1.4, 2.3], "share": 0.14},
                    {"hex": "#4d4b45", "lab": [31.5, 0.0, 3.8], "share": 0.08},
                    {"hex": "#2f8f5a", "lab": [52.0, -40.0, 18.0], "share": 0.03},
                    {"hex": "#976044", "lab": [46.1, 19.1, 25.3], "share": 0.02}]}


def card_folder(d):
    folder = Path(d) / "card"
    (folder / "build").mkdir(parents=True)
    (folder / "build" / "reference.json").write_text(json.dumps(CARD), encoding="utf-8")
    return folder


class StarterTests(unittest.TestCase):
    def test_spec_loads_with_the_chosen_legs_and_size(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "rust_tick.yaml"
            cn.new_spec(path, pairs=3, size=1.5)
            spec = ck.load_spec(path)
        self.assertEqual(spec["name"], "rust-tick")
        self.assertEqual(spec["title"], "Rust tick")
        legs = spec["legs"]
        self.assertEqual(legs["pairs"], 3)
        for key in ("at", "spread", "reach"):
            self.assertEqual(len(legs[key]), 3, key)
        self.assertEqual(legs["at"], sorted(legs["at"], reverse=True))     # front to rear
        # the small tier is 1.5 times the arc mite's biter-sized 1.35-tile body
        tiles = spec["render"]["size"] * cn.model_length()
        self.assertAlmostEqual(tiles, 1.5 * cn.BITER_BODY_TILES, delta=0.01)
        # the nest stays about a biter spawner's size whatever the creature's
        self.assertAlmostEqual(spec["nest"]["radius"] * spec["render"]["size"], cn.NEST_RADIUS_TILES, delta=0.01)
        self.assertEqual(spec["nest"]["form"], "brood")
        self.assertEqual([t["name"] for t in spec["tiers"]], ["small-rust-tick", "medium-rust-tick", "big-rust-tick"])
        self.assertTrue((ck.BEHAVIORS / f"{spec['behavior']['type']}.lua").exists())
        self.assertNotIn("reference", spec)

    def test_every_run_pose_is_in_reach(self):
        """The legs span the farthest run pose with the knee still bent, for every leg count and the
        extremes of the body's proportions (tests/blender_creature.py poses the real rig)."""
        W, H, C = (cn.LIMITS[k] for k in ("width", "height", "clearance"))
        shapes = [(0.6, 0.3, 0.22), (W[0], H[0], C[0]), (W[1], H[1], C[1]), (W[1], H[0], C[0]), (W[0], H[1], C[1])]
        for pairs in range(cn.LIMITS["legs"][0], cn.LIMITS["legs"][1] + 1):
            for w, h, c in shapes:
                d = cn.design(pairs, 1.0, w, h, c)
                legs, body = d["legs"], d["body"]
                span = legs["femur"] + legs["genu"] + legs["tibia"]
                z = body["clearance"] + cn.BELLY * body["height"] - 0.012
                y0 = -cn.HEAD_LENGTH * 0.35
                for t, a, r in zip(legs["at"], legs["spread"], legs["reach"]):
                    hip = (0.7 * cn._half_width(t, body["width"]), y0 + t * body["length"] / 2, z)
                    rest = (hip[0] + math.cos(math.radians(a)) * r, hip[1] + math.sin(math.radians(a)) * r)
                    for dy, dz in cn.run_feet(d["gait"]["stride"]):
                        far = cn._ankle_distance(hip, (rest[0], rest[1] + dy, dz), legs["tarsus"])
                        self.assertLess(far, 0.81 * span, (pairs, w, h, c))
                        # folded no tighter than the femur and shin allow (creature.py ik2)
                        fold = abs(legs["femur"] - legs["genu"] - legs["tibia"])
                        self.assertGreater(far, fold + 1e-3, (pairs, w, h, c))

    def test_out_of_range_inputs_are_refused(self):
        with self.assertRaises(SystemExit):
            cn.design(pairs=7)
        with self.assertRaises(SystemExit):
            cn.design(size=0.1)

    def test_refuses_to_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "bug.yaml"
            path.write_text("name: mine\n", encoding="utf-8")
            with self.assertRaises(SystemExit):
                cn.new_spec(path)
            self.assertEqual(path.read_text(encoding="utf-8"), "name: mine\n")


class ReferenceTests(unittest.TestCase):
    def test_palette_and_reference_from_the_card(self):
        with tempfile.TemporaryDirectory() as d:
            folder = card_folder(d)
            path = folder / "bug.yaml"
            cn.new_spec(path, ref=folder, features=["domed shell, copper rims", "eight legs"])
            spec = ck.load_spec(path)
        pal = spec["palette"]
        self.assertEqual(pal["copper"], "#3d2e25")          # the largest colour is the shell
        self.assertEqual(pal["copper_dark"], "#191412")     # the darkest
        self.assertEqual(pal["copper_light"], "#674636")    # the largest lighter tone of its hue, not the glint
        self.assertEqual(pal["tarnish"], "#4d4b45")         # grey patches: another family
        self.assertEqual(pal["verdigris"], "#2f8f5a")       # the vivid accent crusts the shell
        self.assertGreater(spec["verdigris"], 0)
        self.assertEqual(spec["tiers"][0]["shell_tint"], "#674636")   # the tint keeps the shell's hue
        self.assertEqual(spec["reference"], {"image": "reference.png",
                                             "features": ["domed shell, copper rims", "eight legs"]})
        self.assertEqual(concept.reference_of(spec), ("reference.png", ["domed shell, copper rims", "eight legs"]))

    def test_reference_image_is_relative_to_the_spec(self):
        with tempfile.TemporaryDirectory() as d:
            folder = card_folder(d)
            path = Path(d) / "specs" / "bug.yaml"
            cn.new_spec(path, ref=folder)
            spec = ck.load_spec(path)
            image = (path.parent / spec["reference"]["image"]).resolve()
            self.assertEqual(image, (folder / "reference.png").resolve())

    def test_a_plain_card_keeps_a_full_palette(self):
        pal, weather, _ = cn.palette_from([{"hex": "#556070", "lab": [40.0, -2.0, -10.0], "share": 1.0}])
        for key in ("copper_dark", "copper", "copper_light", "tarnish", "belly", "joint", "talon"):
            self.assertRegex(pal[key], r"^#[0-9a-f]{6}$", key)
        self.assertEqual(weather, {})
        self.assertEqual(cn.palette_from([])[0], cn.PALETTE)

    def test_missing_card(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(SystemExit) as e:
                cn.new_spec(Path(d) / "bug.yaml", ref=d)
            self.assertIn("kit.py ref", str(e.exception))
            self.assertFalse((Path(d) / "bug.yaml").exists())


class CommandTests(unittest.TestCase):
    def test_new_through_creature_kit(self):
        with tempfile.TemporaryDirectory() as d:
            folder = card_folder(d)
            path = folder / "spark_beetle.yaml"
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                ck.main(["new", str(path), "--legs", "3", "--size", "0.8", "--title", "Spark beetle",
                         "--ref", str(folder), "--features", "low shell; six legs"])
            spec = ck.load_spec(path)
            self.assertEqual(spec["title"], "Spark beetle")
            self.assertEqual(spec["legs"]["pairs"], 3)
            self.assertEqual(spec["reference"]["features"], ["low shell", "six legs"])
            self.assertIn("creature_kit.py all", out.getvalue())
            with self.assertRaises(SystemExit), contextlib.redirect_stdout(io.StringIO()):
                ck.main(["new", str(path)])


if __name__ == "__main__":
    unittest.main()
