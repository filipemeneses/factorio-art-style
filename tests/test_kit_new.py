import math
import re
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import kit  # noqa: E402
import kit_new as kn  # noqa: E402
import style_checks as sc  # noqa: E402


def conn(x, y, direction, flow):
    return {"pipe_connections": [{"position": [x, y], "direction": direction, "flow_direction": flow}]}


# an oil refinery's connections: inputs south at x -1 and 1, outputs north at -2, 0, 2
REFINERY = {"name": "oil-refinery", "type": "assembling-machine", "tile_width": 5, "tile_height": 5,
            "collision_box": [[-2.4, -2.4], [2.4, 2.4]], "crafting_categories": ["oil-processing"],
            "crafting_speed": 1, "fluid_boxes": [conn(-1, 2, 8, "input"), conn(1, 2, 8, "input"),
                                                 conn(-2, -2, 0, "output"), conn(0, -2, 0, "output"),
                                                 conn(2, -2, 0, "output")]}
# a 4x4 with one connection on each side, the east and west ones off centre
SIDES4 = {"name": "x4", "type": "assembling-machine", "tile_width": 4, "tile_height": 4,
          "collision_box": [[-1.9, -1.9], [1.9, 1.9]], "crafting_categories": ["crafting"],
          "fluid_boxes": [conn(0.5, -1.5, 0, "input"), conn(-0.5, 1.5, 8, "output"),
                          conn(1.5, 0.5, 4, "input-output"), conn(-1.5, -0.5, 12, "input-output")]}


def load(path):
    """As kit.py reads a spec: only true/false are booleans, so `on:` stays a key."""
    return yaml.load(Path(path).read_text(encoding="utf-8"), Loader=kit._spec_loader(yaml))


def write(proto, copy=None, **kw):
    d = tempfile.mkdtemp()
    path = Path(d) / "my_machine.yaml"
    copy = copy or f"assembling-machine/{proto['name']}"
    kn.new_spec(path, copy, game=lambda c: proto if c == copy else None, **kw)
    return path, load(path)


def circles(spec):
    """{id: (x, y, r, side)} of the ground-standing round parts, in model metres."""
    D = spec["tiles"][1]
    return {p["id"]: (p["at"][0], kn.model_y(p["at"][1], D), p["radius"])
            for p in spec["parts"] if p.get("type") in ("cylinder", "tank") and "on" not in p}


class CatalogueTests(unittest.TestCase):
    def test_every_builder_is_listed(self):
        src = (ROOT / "blender" / "fakit" / "parts.py").read_text(encoding="utf-8")
        table = src[src.index("BUILDERS = {"):]
        builders = set(re.findall(r'"(\w+)":', table[:table.index("}")]))
        listed = {t for _, t, _, _, _ in kn.catalogue()}
        self.assertEqual(builders, listed)

    def test_defaults_come_first_in_table_order(self):
        cat = {t: keys for _, t, keys, _, _ in kn.catalogue()}
        self.assertEqual(list(cat["port"])[:5], ["side", "offset", "length", "height", "radius"])
        self.assertEqual(cat["port"]["length"], 0.85)
        self.assertNotIn("id", cat["housing"])

    def test_required_keys_of_parts_without_defaults(self):
        cat = {t: keys for _, t, keys, _, _ in kn.catalogue()}
        self.assertTrue(any(v == "required" for v in cat["pressure_vessel"].values()))

    def test_one_line_a_type(self):
        text = kn.parts_text()
        self.assertIn("\nport: side=south offset=0", text)
        self.assertIn("\nfan*: ", text)
        self.assertTrue(all(len(line) <= 150 for line in text.splitlines()[2:]))

    def test_one_type_in_full(self):
        text = kn.parts_text("port")
        self.assertIn("  length: 0.85", text)
        self.assertIn("docs/SPEC.md: ", text)

    def test_unknown_type_names_the_near_ones(self):
        with self.assertRaises(SystemExit) as e:
            kn.parts_text("tan")
        self.assertIn("tank", str(e.exception))


class StarterTests(unittest.TestCase):
    def test_refinery_ports_vessels_and_prototype(self):
        _, spec = write(REFINERY)
        self.assertEqual(spec["name"], "fa-my-machine")
        self.assertEqual(spec["tiles"], [5, 5])
        self.assertEqual(spec["directions"], 4)
        self.assertEqual(spec["layout"], "tiles")
        self.assertEqual(spec["prototype"], {"copy": "assembling-machine/oil-refinery",
                                             "crafting_categories": ["oil-processing"],
                                             "crafting_speed": 1, "fluid_boxes": "keep"})
        ports = sorted((p["side"], p["offset"]) for p in spec["parts"] if p["type"] == "port")
        self.assertEqual(ports, [("north", -2), ("north", 0), ("north", 2), ("south", -1), ("south", 1)])

    def test_the_fluid_checks_pass(self):
        for proto in (REFINERY, SIDES4):
            _, spec = write(proto)
            game = lambda c, p=proto: p if c.endswith(p["name"]) else None   # noqa: E731
            self.assertEqual(sc.check_fluids(spec, game), [], proto["name"])

    def test_each_vessel_covers_its_stub_and_stays_in_the_square(self):
        for proto in (REFINERY, SIDES4):
            _, spec = write(proto)
            W, D = spec["tiles"]
            back = kn.model_y(D / 2, D)
            round_parts = circles(spec)
            for p in spec["parts"]:
                if p["type"] != "port":
                    continue
                x, y, r = round_parts[f"{p['id']}-vessel"]
                self.assertTrue(-W / 2 <= x - r and x + r <= W / 2 and -D / 2 <= y - r and y + r <= back, p)
                # the stub's inner end, 0.85 m in from the edge and 0.33 m south of where it shows
                side, off = p["side"], p["offset"]
                if side in ("south", "north"):
                    end = (off, -D / 2 - 0.33 + 0.85) if side == "south" else (off, back - 0.33 - 0.85)
                else:
                    sx = 1 if side == "east" else -1
                    end = (sx * (W / 2 - 0.85), kn.model_y(off, D) - 0.33)
                self.assertLess(math.dist((x, y), end), r, p)

    def test_round_parts_do_not_overlap(self):
        for proto in (REFINERY, SIDES4):
            _, spec = write(proto)
            items = list(circles(spec).items())
            for i, (a, (ax, ay, ar)) in enumerate(items):
                for b, (bx, by, br) in items[i + 1:]:
                    self.assertGreater(math.dist((ax, ay), (bx, by)), ar + br - 0.05, (proto["name"], a, b))

    def test_body_and_house_fit_the_square(self):
        _, spec = write(SIDES4)
        body = next(p for p in spec["parts"] if p["id"] == "body")
        self.assertEqual(body["size"][0], body["size"][1])            # square: it turns with the facings
        self.assertLessEqual(body["size"][0], 4 - 0.4)
        self.assertIn("house", [p["id"] for p in spec["parts"]])

    def test_body_is_round_and_off_the_grid(self):
        # square, upright boxes read 33-45 % straight lines on the grey model, these 25-32; vanilla's median is 25
        _, spec = write(SIDES4)
        body, house = (next(p for p in spec["parts"] if p["id"] == pid) for pid in ("body", "house"))
        self.assertGreaterEqual(body["corner"], 0.4)
        self.assertGreater(body["batter"], 0)
        self.assertGreater(house["batter"], 0)
        self.assertNotEqual(house["rot"] % 90, 0)

    def test_no_connections_one_facing(self):
        proto = {k: v for k, v in REFINERY.items() if k != "fluid_boxes"}
        _, spec = write(proto)
        self.assertNotIn("directions", spec)
        self.assertNotIn("fluid_boxes", spec["prototype"])
        self.assertFalse([p for p in spec["parts"] if p["type"] == "port"])
        body = next(p for p in spec["parts"] if p["id"] == "body")
        self.assertGreater(body["size"][1], body["size"][0])          # fills the deeper rectangle


class NewSpecTests(unittest.TestCase):
    def test_keeps_an_existing_file(self):
        path, _ = write(REFINERY)
        with self.assertRaises(SystemExit):
            kn.new_spec(path, "assembling-machine/oil-refinery", game=lambda c: REFINERY)
        kn.new_spec(path, "assembling-machine/oil-refinery", game=lambda c: REFINERY, force=True)

    def test_only_crafting_machines(self):
        with self.assertRaises(SystemExit) as e:
            write(REFINERY, copy="mining-drill/electric-mining-drill")
        self.assertIn("mining-drill", str(e.exception))

    def test_without_game_data_needs_tiles(self):
        d = Path(tempfile.mkdtemp())
        with self.assertRaises(SystemExit):
            kn.new_spec(d / "a.yaml", "assembling-machine/assembling-machine-2", game=lambda c: None)
        kn.new_spec(d / "b.yaml", "assembling-machine/assembling-machine-2", game=lambda c: None, tiles=[3, 3])
        spec = load(d / "b.yaml")
        self.assertEqual(spec["tiles"], [3, 3])
        self.assertEqual(spec["prototype"], {"copy": "assembling-machine/assembling-machine-2"})


if __name__ == "__main__":
    unittest.main()
