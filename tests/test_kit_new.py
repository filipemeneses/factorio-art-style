import contextlib
import io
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
import kit_mod  # noqa: E402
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
# an electric mining drill: wet-mining inputs west, east and south; it drops its output north
DRILL = {"name": "drill", "type": "mining-drill", "collision_box": [[-1.4, -1.4], [1.4, 1.4]],
         "mining_speed": 0.5, "resource_searching_radius": 2.49, "vector_to_place_result": [0, -1.85],
         "input_fluid_box": {"pipe_connections": [{"position": [-1, 0], "direction": 12},
                                                  {"position": [1, 0], "direction": 4},
                                                  {"position": [0, 1], "direction": 8}]}}
BURNER = {"name": "burner", "type": "mining-drill", "collision_box": [[-0.7, -0.7], [0.7, 0.7]],
          "mining_speed": 0.25, "resource_searching_radius": 0.99, "vector_to_place_result": [-0.35, -1.3]}
# a pumpjack's one output gives a position for each facing
PUMPJACK = {"name": "jack", "type": "mining-drill", "collision_box": [[-1.2, -1.2], [1.2, 1.2]],
            "output_fluid_box": {"pipe_connections": [{"direction": 0, "flow_direction": "output",
                                                       "positions": [[1, -1], [1, 1], [-1, 1], [-1, -1]]}]}}
TANK = {"name": "tank", "type": "storage-tank", "collision_box": [[-1.3, -1.3], [1.3, 1.3]],
        "fluid_box": {"pipe_connections": [{"direction": 0, "position": [-1, -1]}, {"direction": 4, "position": [1, 1]},
                                           {"direction": 8, "position": [1, 1]},
                                           {"direction": 12, "position": [-1, -1]}]}}
LAB = {"name": "lab", "type": "lab", "collision_box": [[-1.2, -1.2], [1.2, 1.2]], "researching_speed": 1}
CHEST = {"name": "chest", "type": "container", "collision_box": [[-0.35, -0.35], [0.35, 0.35]], "inventory_size": 48}


def load(path):
    """As kit.py reads a spec: only true/false are booleans, so `on:` stays a key."""
    return yaml.load(Path(path).read_text(encoding="utf-8"), Loader=kit._spec_loader(yaml))


def write(proto, copy=None, **kw):
    d = tempfile.mkdtemp()
    path = Path(d) / "my_machine.yaml"
    copy = copy or f"{proto['type']}/{proto['name']}"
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

    def test_unsupported_types_name_the_supported_ones(self):
        with self.assertRaises(SystemExit) as e:
            write(REFINERY, copy="radar/radar")
        for t in ("radar", "assembling-machine", "mining-drill", "storage-tank", "lab", "container"):
            self.assertIn(t, str(e.exception))

    def test_without_game_data_needs_tiles(self):
        d = Path(tempfile.mkdtemp())
        with self.assertRaises(SystemExit):
            kn.new_spec(d / "a.yaml", "assembling-machine/assembling-machine-2", game=lambda c: None)
        kn.new_spec(d / "b.yaml", "assembling-machine/assembling-machine-2", game=lambda c: None, tiles=[3, 3])
        spec = load(d / "b.yaml")
        self.assertEqual(spec["tiles"], [3, 3])
        self.assertEqual(spec["prototype"], {"copy": "assembling-machine/assembling-machine-2"})


class TypeStarterTests(unittest.TestCase):
    """Starters around the non-crafting types the mod writer ships (kit_mod.TYPES)."""

    def test_drill_turns_with_its_wet_mining_ports(self):
        path, spec = write(DRILL)
        self.assertEqual(spec["directions"], 4)
        self.assertEqual(spec["layout"], "tiles")
        self.assertEqual(spec["tiles"], [3, 3])
        self.assertEqual(spec["prototype"], {"copy": "mining-drill/drill", "mining_speed": 0.5,
                                             "resource_searching_radius": 2.49, "fluid_boxes": "keep"})
        ports = sorted((p["side"], p["offset"]) for p in spec["parts"] if p["type"] == "port")
        self.assertEqual(ports, [("east", 0), ("south", 0), ("west", 0)])
        self.assertEqual(sc.check_fluids(spec, lambda c: DRILL), [])
        self.assertIn("drops what it mines at [0, 1.85]", path.read_text(encoding="utf-8"))

    def test_drill_without_pipes_still_turns(self):
        # the place it drops what it mines turns with it, so its picture must
        _, spec = write(BURNER)
        self.assertEqual(spec["directions"], 4)
        self.assertEqual(spec["tiles"], [2, 2])
        self.assertNotIn("fluid_boxes", spec["prototype"])
        self.assertFalse([p for p in spec["parts"] if p["type"] == "port"])

    def test_pumpjack_port_from_its_facing_positions(self):
        _, spec = write(PUMPJACK)
        ports = [(p["id"], p["side"], p["offset"]) for p in spec["parts"] if p["type"] == "port"]
        self.assertEqual(ports, [("out-1", "north", 1)])

    def test_body_fits_across_in_every_facing(self):
        # ports on three sides push the body off centre; a quarter turn makes its offset north one east
        for proto in (REFINERY, SIDES4, DRILL, PUMPJACK, TANK):
            _, spec = write(proto)
            W = spec["tiles"][0]
            body = next(p for p in spec["parts"] if p["id"] == "body")
            reach = max(abs(body["at"][0]), abs(body["at"][1])) + body["size"][0] / 2
            self.assertLessEqual(reach, W / 2 - 0.15 + 0.01, proto["name"])

    def test_storage_tank_four_ports_and_a_still_picture(self):
        path, spec = write(TANK)
        self.assertEqual(spec["directions"], 4)
        self.assertEqual(spec["prototype"], {"copy": "storage-tank/tank", "fluid_boxes": "keep"})
        self.assertEqual(len([p for p in spec["parts"] if p["type"] == "port"]), 4)
        self.assertFalse([p for p in spec["parts"] if p["type"] == "fan"])      # it would stand still
        self.assertEqual(sc.check_fluids(spec, lambda c: TANK), [])
        self.assertIn("fluid window", path.read_text(encoding="utf-8"))

    def test_single_picture_types(self):
        _, spec = write(LAB)
        self.assertNotIn("directions", spec)
        self.assertEqual(spec["prototype"], {"copy": "lab/lab", "researching_speed": 1})
        self.assertTrue([p for p in spec["parts"] if p["type"] == "fan"])        # the lab animates
        _, spec = write(CHEST)
        self.assertEqual(spec["tiles"], [1, 1])
        self.assertEqual(spec["prototype"], {"copy": "container/chest", "inventory_size": 48})
        self.assertFalse([p for p in spec["parts"] if p["type"] == "fan"])


GUN = {"name": "gun-turret", "type": "ammo-turret", "collision_box": [[-0.7, -0.7], [0.7, 0.7]],
       "attack_parameters": {"range": 18}}
LASER = {"name": "laser-turret", "type": "electric-turret", "collision_box": [[-0.7, -0.7], [0.7, 0.7]]}
CAR = {"name": "car", "type": "car", "collision_box": [[-0.7, -1], [0.7, 1]], "max_health": 450}
BATTLE_TANK = {"name": "tank", "type": "car", "collision_box": {"left_top": {"x": -0.9, "y": -1.3},
                                                               "right_bottom": {"x": 0.9, "y": 1.3}}}


class RotatedStarterTests(unittest.TestCase):
    """Turret and vehicle starters, shaped as the autocannon turret and the ore hauler."""

    def test_turret_pedestal_and_head(self):
        _, spec = write(GUN)
        self.assertEqual((spec["kind"], spec["tiles"], spec["directions"]), ("turret", [2, 2], 64))
        self.assertNotIn("layout", spec)                 # metres from the centre, as the example
        self.assertEqual(spec["prototype"], {"copy": "ammo-turret/gun-turret"})   # the mod keeps its stats
        base = [p for p in spec["parts"] if p.get("base")]
        self.assertEqual([p["type"] for p in base], ["pedestal"])
        self.assertIsNone(base[0]["trim"])
        self.assertLessEqual(base[0]["radius"], min(spec["tiles"]) / 2)
        ids = {p["id"]: p for p in spec["parts"]}
        self.assertEqual(ids["head"]["on"], "pedestal.top")
        self.assertEqual(ids["head"]["top"], "dome")
        guns = [p for p in spec["parts"] if p["type"] == "barrel"]
        self.assertEqual(len(guns), 2)
        self.assertTrue(all(p["on"] == "mantlet.north" for p in guns))          # they point north
        self.assertGreater(ids["mantlet"]["corner"], 0)
        self.assertTrue([p for p in spec["parts"] if p["type"] == "mask_panel"])

    def test_every_part_on_an_earlier_one(self):
        for proto in (GUN, LASER, CAR, BATTLE_TANK):
            _, spec = write(proto)
            seen = set()
            for p in spec["parts"]:
                if "on" in p:
                    self.assertIn(p["on"].partition(".")[0], seen, (proto["name"], p["id"]))
                seen.add(p["id"])
            self.assertEqual(len(seen), len(spec["parts"]))                   # ids are unique

    def test_laser_turret_has_one_emitter(self):
        _, spec = write(LASER)
        self.assertEqual([p["id"] for p in spec["parts"] if p["type"] == "barrel"], ["emitter"])
        self.assertEqual(spec["prototype"], {"copy": "electric-turret/laser-turret"})

    def test_vehicle_around_the_collision_box(self):
        for proto, tiles, box in ((CAR, [2, 2], (1.4, 2.0)), (BATTLE_TANK, [2, 3], (1.8, 2.6))):
            path, spec = write(proto)
            self.assertEqual((spec["kind"], spec["tiles"], spec["directions"]), ("vehicle", tiles, 64))
            self.assertEqual(spec["prototype"], {"copy": f"car/{proto['name']}"})
            self.assertIn(f"collision box, {box[0]:g} x {box[1]:g} tiles", path.read_text(encoding="utf-8"))
            wheels = [p for p in spec["parts"] if p["type"] == "wheel"]
            self.assertEqual(len(wheels), 4)
            for w in wheels:                         # astride its sides, front and back
                self.assertGreater(abs(w["at"][0]) + w["width"] / 2, box[0] / 2)
                self.assertLess(abs(w["at"][0]) - w["width"] / 2, box[0] / 2)
            ids = {p["id"]: p for p in spec["parts"]}
            self.assertGreaterEqual(ids["chassis"]["size"][1], box[1])
            for pid in ("chassis", "cab"):
                self.assertGreater(ids[pid]["corner"], 0, pid)
            self.assertEqual((ids["rear"]["type"], ids["rear"]["axis"]), ("cylinder", "y"))     # round from behind
            self.assertTrue(ids["rear"]["rims"])                               # lit ends since 5f49f7f
            self.assertLessEqual(ids["rear"]["radius"], ids["chassis"]["size"][0] / 2)
            self.assertGreater(ids["cab"]["at"][1], 0)                         # the cab is at the front
            self.assertTrue(ids["cab"]["mask"])
            self.assertEqual("tank" in proto["name"], "turret_animation" in path.read_text(encoding="utf-8"))

    def test_without_game_data(self):
        d = Path(tempfile.mkdtemp())
        with self.assertRaises(SystemExit) as e:
            kn.new_spec(d / "a.yaml", "car/car", game=lambda c: None)
        self.assertNotIn("ports", str(e.exception))
        kn.new_spec(d / "b.yaml", "car/car", game=lambda c: None, tiles=[2, 2])
        self.assertIn("collision box, 1.4 x 2 tiles", (d / "b.yaml").read_text(encoding="utf-8"))
        kn.new_spec(d / "c.yaml", "ammo-turret/gun-turret", game=lambda c: None, tiles=[2, 2])
        self.assertEqual(load(d / "c.yaml")["kind"], "turret")

    def test_types_the_mod_cannot_draw(self):
        for copy in ("artillery-turret/artillery-turret", "fluid-turret/flamethrower-turret",
                     "locomotive/locomotive", "spider-vehicle/spidertron"):
            with self.assertRaises(SystemExit) as e:
                write(CAR, copy=copy)
            for t in ("ammo-turret", "electric-turret", "car", copy.partition("/")[0]):
                self.assertIn(t, str(e.exception))

    def test_the_mod_keeps_the_copied_stats(self):
        for proto, field in ((GUN, "e.attacking_animation = head"), (CAR, "e.animation = graphics.animation")):
            _, spec = write(proto)
            spec["factorio_version"] = "2.1"
            lua, _, _ = mod_text(spec)
            self.assertIn(f'data.raw["{proto["type"]}"]["{proto["name"]}"]', lua)
            self.assertIn(field, lua)
            self.assertNotIn("collision_box", lua)
            self.assertTrue(blocks_close(lua))


def mod_text(spec, mod=None, force=False):
    """data.lua (and data-final-fixes.lua or '') kit_mod writes for a spec, and what it printed."""
    d = Path(mod or tempfile.mkdtemp())
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        kit_mod.write_mod(d, "fa-test", spec, {}, force=force)
    fixes = d / "data-final-fixes.lua"
    return ((d / "data.lua").read_text(encoding="utf-8"),
            fixes.read_text(encoding="utf-8") if fixes.exists() else "", out.getvalue())


def type_spec(copy, **kw):
    return dict({"name": "fa-test", "tiles": [3, 3], "layout": "tiles", "factorio_version": "2.1", "parts": [],
                 "prototype": {"copy": copy}}, **kw)


def blocks_close(lua):
    """Every function, if and for in the Lua has its end (comments and strings left out)."""
    code = re.sub(r'"[^"]*"|--[^\n]*', "", lua)
    opened = len(re.findall(r"\b(?:function|then|do)\b", code))
    return opened == len(re.findall(r"\bend\b", code))


class ModTypeTests(unittest.TestCase):
    """kit_mod writes each type's own graphics fields from the kit's renders."""

    FIELDS = {
        "mining-drill/electric-mining-drill": ["e.graphics_set = graphics", "e.wet_mining_graphics_set = nil",
                                               "e.graphics_set_flipped = nil"],
        "storage-tank/storage-tank": ["local function still", "picture = still(graphics.animation)",
                                      "e.window_bounding_box = { { 0, 0 }, { 0, 0 } }"],
        "lab/lab": ["e.on_animation = lit(graphics.animation, graphics.working_visualisations)",
                    "e.off_animation = still(graphics.animation)", "e.frozen_patch = graphics.frozen_patch"],
        "beacon/beacon": ["animation_list = list", 'render_layer = "object", always_draw = true',
                          "e.animation = nil"],
        "solar-panel/solar-panel": ["e.picture = still(graphics.animation)", "e.overlay = nil"],
        "accumulator/accumulator": ["e.chargable_graphics.picture = still(graphics.animation)",
                                    "e.chargable_graphics.charge_animation = lit("],
        "container/steel-chest": ["e.picture = still(graphics.animation)"],
    }

    def test_each_type_gets_its_graphics_fields(self):
        self.assertEqual(set(c.split("/")[0] for c in self.FIELDS) | set(kit_mod.CRAFTING), set(kit_mod.TYPES))
        for copy, want in self.FIELDS.items():
            data, _, _ = mod_text(type_spec(copy))
            for line in want + ["local margin = ", "e.collision_box = { { -1.5 + margin, -1.5 + margin }",
                                "e.water_reflection = nil", "e.integration_patch = nil"]:
                self.assertIn(line, data, copy)
            for line in ("crafting_categories", "fixed_recipe", "e.fluid_boxes = nil"):
                self.assertNotIn(line, data, copy)
            self.assertTrue(blocks_close(data), copy)

    def test_crafting_machines_as_before(self):
        data, _, _ = mod_text(type_spec("assembling-machine/assembling-machine-2"))
        self.assertIn("e.graphics_set = graphics", data)
        self.assertIn("e.crafting_categories = { \"crafting\", \"advanced-crafting\" }", data)
        self.assertIn("e.collision_box = { { -1.2, -1.2 }, { 1.2, 1.2 } }", data)
        self.assertNotIn("margin", data)

    def test_peer_fields_written_back(self):
        spec = type_spec("mining-drill/electric-mining-drill")
        spec["prototype"].update(mining_speed=0.75, crafting_speed=3)
        data, _, _ = mod_text(spec)
        self.assertIn("e.mining_speed = 0.75", data)
        self.assertNotIn("crafting_speed", data)                     # not a drill's field
        spec = type_spec("beacon/beacon")
        spec["prototype"].update(module_slots=4, supply_area_distance=4)
        data, _, _ = mod_text(spec)
        self.assertIn("e.module_slots = 4", data)
        self.assertIn("e.supply_area_distance = 4", data)

    def test_four_facings_of_a_drill_and_a_tank(self):
        data, _, _ = mod_text(type_spec("mining-drill/electric-mining-drill", directions=4))
        self.assertIn('sets[way] = require(path .. name .. "-" .. way .. "-graphics")', data)
        self.assertIn("e.graphics_set = { animation = animation, working_visualisations = { glow } }", data)
        self.assertTrue(blocks_close(data))
        data, _, _ = mod_text(type_spec("storage-tank/storage-tank", directions=4))
        self.assertIn("picture[way] = still(a)", data)
        self.assertLess(data.index("local function still"), data.index("still(a)"))
        self.assertTrue(blocks_close(data))

    def test_optional_fluid_boxes(self):
        data, _, _ = mod_text(type_spec("mining-drill/electric-mining-drill"))
        self.assertIn("e.input_fluid_box = nil", data)               # no wet mining without ports
        spec = type_spec("mining-drill/electric-mining-drill")
        spec["prototype"]["fluid_boxes"] = "keep"
        self.assertNotIn("fluid_box = nil", mod_text(spec)[0])
        for copy, box in (("storage-tank/storage-tank", "e.fluid_box"),
                          ("mining-drill/pumpjack", "e.output_fluid_box")):        # their job: always kept
            self.assertNotIn(f"{box} = nil", mod_text(type_spec(copy))[0], copy)

    def test_unsupported_type_stops_unless_data_lua_is_hand_written(self):
        with self.assertRaises(SystemExit) as e:
            mod_text(type_spec("radar/radar"))
        self.assertIn("mining-drill", str(e.exception))
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "data.lua").write_text("-- by hand\n", encoding="utf-8")
            kit_mod.check_prototype(type_spec("radar/radar"), d)
            data, _, said = mod_text(type_spec("radar/radar"), d)
            self.assertEqual(data, "-- by hand\n")
            self.assertIn("kept", said)
            with self.assertRaises(SystemExit):
                kit_mod.check_prototype(type_spec("radar/radar"), d, force=True)

    def test_single_picture_types_do_not_turn(self):
        with self.assertRaises(SystemExit) as e:
            mod_text(type_spec("lab/lab", directions=4))
        self.assertIn("directions: 4", str(e.exception))
        kit_mod.check_prototype(type_spec("storage-tank/storage-tank", directions=4))

    def test_frozen_types(self):
        data, fixes, _ = mod_text(type_spec("storage-tank/storage-tank", frozen={}))
        self.assertIn('e.heating_energy = "100kW"', data)
        self.assertIn('"fluid_box", "input_fluid_box", "output_fluid_box"', fixes)   # a tank's one fluid box
        self.assertTrue(blocks_close(fixes))
        data, _, said = mod_text(type_spec("solar-panel/solar-panel", frozen={}))
        self.assertIn('e.heating_energy = "100kW"', data)
        self.assertIn("no frozen picture", said)


if __name__ == "__main__":
    unittest.main()
