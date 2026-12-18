import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import kit  # noqa: E402
import style_checks as sc  # noqa: E402

# the oil refinery's connections as the game's data stage dumps them (direction 0 north, 8 south)
REFINERY = {"fluid_boxes": [
    {"production_type": "input", "pipe_connections": [{"flow_direction": "input", "direction": 8, "position": [-1, 2]}]},
    {"production_type": "input", "pipe_connections": [{"flow_direction": "input", "direction": 8, "position": [1, 2]}]},
    {"production_type": "output", "pipe_connections": [{"flow_direction": "output", "direction": 0, "position": [-2, -2]}]},
    {"production_type": "output", "pipe_connections": [{"flow_direction": "output", "direction": 0, "position": [0, -2]}]},
    {"production_type": "output", "pipe_connections": [{"flow_direction": "output", "direction": 0, "position": [2, -2]}]},
]}


def game(copy):
    return REFINERY if copy == "assembling-machine/oil-refinery" else None


def port(pid, side, offset):
    return {"id": pid, "type": "port", "side": side, "offset": offset}


def spec(parts, **kw):
    s = {"name": "fa-x", "kind": "building", "tiles": [5, 5], "layout": "tiles", "directions": 4,
         "prototype": {"copy": "assembling-machine/oil-refinery", "fluid_boxes": "keep"}, "parts": parts}
    s.update(kw)
    return s


def box(lo, hi, kind="cylinder"):
    return {"lo": list(lo), "hi": list(hi), "type": kind, "moving": False, "base": False}


# a south port as the compiler places it in a 5x5 tile layout: stub from y -2.93 to -1.98
SOUTH_STUB = box((-1.315, -2.93, 0.015), (-0.685, -1.98, 0.645), "port")
REFINERY_PORTS = [port("i1", "south", -1), port("i2", "south", 1), port("o1", "north", -2),
                  port("o2", "north", 0), port("o3", "north", 2)]


class ConnectionTests(unittest.TestCase):
    def test_refinery_connections_in_spec_terms(self):
        self.assertEqual(sc.connections(REFINERY), [
            ("north", -2.0, "output"), ("north", 0.0, "output"), ("north", 2.0, "output"),
            ("south", -1.0, "input"), ("south", 1.0, "input")])

    def test_east_west_offset_counts_tiles_north(self):
        proto = {"fluid_box": {"pipe_connections": [
            {"direction": 4, "position": {"x": 1, "y": -1}},           # east side, one tile north
            {"direction": 12, "position": [-1, 0.5]},                   # west side, half a tile south
            {"direction": 8, "position": [0, 1], "connection_type": "underground"}]}}
        self.assertEqual([c[:2] for c in sc.connections(proto)], [("east", 1.0), ("west", -0.5)])


class FluidTests(unittest.TestCase):
    def messages(self, s):
        return [m for _, _, m in sc.check_fluids(s, game)]

    def test_matching_ports_pass(self):
        self.assertEqual(self.messages(spec(REFINERY_PORTS)), [])

    def test_missing_and_extra_ports_are_named(self):
        parts = REFINERY_PORTS[:4] + [port("odd", "east", 0)]
        out = sc.check_fluids(spec(parts), game)
        self.assertEqual(len(out), 2)
        self.assertIn("north 2 (output)", out[0][2])
        self.assertIn("{type: port, side: north, offset: 2}", out[0][2])
        self.assertEqual(out[1][1], "odd")

    def test_one_facing_and_metres_and_no_fluid_boxes_warn(self):
        self.assertIn("directions: 4", self.messages(spec(REFINERY_PORTS, directions=1))[0])
        self.assertIn("layout: tiles", self.messages(spec(REFINERY_PORTS, layout="metres"))[0])
        no_fluid = spec(REFINERY_PORTS, prototype={"copy": "assembling-machine/oil-refinery"})
        self.assertIn("no fluid boxes", self.messages(no_fluid)[0])

    def test_kit_facings_count_as_four_way(self):
        # kit.py builds each facing as directions 1 with gfx set; turned facings have turned ports
        north = spec(REFINERY_PORTS[:4], directions=1, gfx="fa-x")
        east = spec([port("o1", "east", 2)], directions=1, gfx="fa-x", name="fa-x-east")
        self.assertEqual(len(self.messages(north)), 1)                  # the missing port only
        self.assertEqual(self.messages(east), [])

    def test_without_game_data_only_the_spec_checks_run(self):
        self.assertEqual(sc.check_fluids(spec(REFINERY_PORTS[:1]), None), [])
        self.assertEqual(sc.check_fluids(spec(REFINERY_PORTS[:1]), lambda copy: None), [])


class PortCoverTests(unittest.TestCase):
    def uncovered(self, *bodies):
        boxes = {"i1": SOUTH_STUB}
        boxes.update({f"b{i}": b for i, b in enumerate(bodies)})
        return sc.uncovered_ports(spec([port("i1", "south", -1)]), boxes)

    def test_vessel_over_the_inner_end_covers(self):
        self.assertEqual(self.uncovered(box((-1.5, -2.1, 0), (-0.5, -1.0, 1.8))), [])

    def test_bare_stub_and_short_vessel_and_post_and_slab_do_not(self):
        self.assertEqual(self.uncovered(), [("i1", "south")])
        self.assertEqual(self.uncovered(box((-1.5, -1.9, 0), (-0.5, -1.0, 1.8))), [("i1", "south")])  # stops short
        self.assertEqual(self.uncovered(box((-1.05, -2.1, 0), (-0.95, -1.0, 1.8))), [("i1", "south")])  # a post
        self.assertEqual(self.uncovered(box((-1.5, -2.1, 0), (-0.5, -1.0, 0.7))), [("i1", "south")])  # a slab
        self.assertEqual(self.uncovered(box((-1.5, -2.1, 0), (-0.5, -1.0, 1.8), "pipe")), [("i1", "south")])


class FootprintTests(unittest.TestCase):
    def test_tile_layout_footprint_is_deeper(self):
        x0, y0, x1, y1 = sc.footprint({"layout": "tiles"}, [5, 5])
        self.assertEqual((x0, y0, x1), (-2.5, -2.5, 2.5))
        self.assertAlmostEqual(y1, 4.571, places=3)
        self.assertEqual(sc.footprint({"layout": "metres"}, [4, 2]), (-2, -1, 2, 1))

    def test_bare_share(self):
        s = {"layout": "metres"}
        full = {"tiles": [2, 2], "part_boxes": {"a": box((-1, -1, 0), (1, 1, 2))}}
        half = {"tiles": [2, 2], "part_boxes": {"a": box((-1, -1, 0), (0, 1, 2)),
                                                "deck": box((-1, -1, 0), (1, 1, 0.2), "plinth")}}
        self.assertAlmostEqual(sc.bare_share(s, full), 0.0)
        self.assertAlmostEqual(sc.bare_share(s, half), 0.5)


class SquareBoxTests(unittest.TestCase):
    def test_large_boxes_with_square_corners(self):
        parts = [{"id": "big", "type": "box", "size": [1.2, 0.8, 1]},
                 {"id": "round", "type": "box", "size": [1.2, 0.8, 1], "corner": 0.1},
                 {"id": "trim", "type": "box", "size": [0.3, 0.2, 0.2]},
                 {"id": "hull", "type": "housing", "size": [2, 2, 2]},
                 {"id": "flat", "type": "housing", "size": [2, 2, 2], "corner": 0}]
        self.assertEqual(sc.square_boxes({"parts": parts}), ["big", "flat"])


class CheckTests(unittest.TestCase):
    def test_only_buildings_with_part_boxes(self):
        self.assertEqual(sc.check({"kind": "turret", "parts": []}, {"part_boxes": {"a": SOUTH_STUB}}), [])
        self.assertEqual(sc.check(spec([]), {}), [])

    def test_bare_and_square_warnings(self):
        parts = [{"id": f"b{i}", "type": "box", "size": [1, 1, 1]} for i in range(4)]
        s = {"name": "fa-x", "kind": "building", "tiles": [2, 2], "layout": "metres", "parts": parts}
        rep = {"tiles": [2, 2], "part_boxes": {"a": box((-1, -1, 0), (0, 1, 2))}}
        msgs = [m for _, _, m in sc.check(s, rep)]
        self.assertEqual(len(msgs), 2)
        self.assertIn("50% of the footprint", msgs[0])
        self.assertIn("4 large square-cornered boxes", msgs[1])


class GamePrototypeTests(unittest.TestCase):
    def setUp(self):
        kit._GAME.clear()
        self.addCleanup(kit._GAME.clear)

    def test_found_in_base_or_space_age(self):
        dumps = {None: {"assembling-machine": {"oil-refinery": REFINERY}},
                 ("space-age",): {"assembling-machine": {"foundry": {"fluid_boxes": []}}}}
        with mock.patch("gamedata.dump", side_effect=lambda enable=None: dumps[enable]):
            self.assertIs(kit.game_prototype("assembling-machine/oil-refinery"), REFINERY)
            self.assertEqual(kit.game_prototype("assembling-machine/foundry"), {"fluid_boxes": []})
            self.assertIsNone(kit.game_prototype("assembling-machine/nothing"))

    def test_no_game_means_no_prototype(self):
        with mock.patch("gamedata.dump", side_effect=SystemExit("no game")):
            self.assertIsNone(kit.game_prototype("assembling-machine/oil-refinery"))


if __name__ == "__main__":
    unittest.main()
