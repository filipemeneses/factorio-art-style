"""Offline tests for tools/lint.py: a synthetic mod (generated PNGs, no game files) and a hand-made
data.raw. Each broken entity must raise its rule; the clean one must raise nothing."""
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import lint  # noqa: E402

MOD = "fa-lint-test"


def png(path, rgba):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.asarray(rgba, np.uint8), "RGBA").save(path)


def blank(w, h):
    return np.zeros((h, w, 4), np.uint8)


def square(w, h, x0, y0, x1, y1, rgba):
    a = blank(w, h)
    a[y0:y1, x0:x1] = rgba
    return a


def strip(frames):
    return np.concatenate(frames, 1)


def moving_square(xs, size=64, side=16):
    return strip([square(size, size, x, 24, x + side, 24 + side, (200, 200, 200, 255)) for x in xs])


def make_mod(root):
    g = root / MOD / "graphics"
    png(g / "body.png", square(192, 192, 16, 16, 176, 176, (128, 128, 128, 255)))
    png(g / "big-body.png", square(384, 384, 16, 16, 368, 368, (128, 128, 128, 255)))
    png(g / "mask.png", square(192, 192, 16, 16, 176, 176, (230, 230, 230, 255)))
    png(g / "shadow.png", square(192, 192, 40, 40, 190, 176, (0, 0, 0, 200)))
    glow = square(64, 64, 0, 0, 64, 64, (0, 0, 0, 255))
    glow[24:40, 24:40] = (255, 220, 120, 255)
    png(g / "glow.png", glow)
    # a dot going round a circle: the loop closes
    ring = [(int(24 + 16 * np.cos(t)), int(24 + 16 * np.sin(t))) for t in np.linspace(0, 2 * np.pi, 8, endpoint=False)]
    png(g / "loop.png", strip([square(64, 64, x, y, x + 12, y + 12, (200, 200, 200, 255)) for x, y in ring]))
    png(g / "seam.png", moving_square(range(10, 26, 2)))  # 8 frames sliding right, then a jump back
    png(g / "strip.png", moving_square([8, 16, 24, 32]))
    png(g / "wide.png", blank(8256, 8))
    png(g / "leftover.png", blank(8, 8))
    icon = blank(120, 64)
    icon[:, :, 3] = 255
    png(g / "icon.png", icon)
    png(g / "icon64.png", square(64, 64, 0, 0, 64, 64, (90, 90, 90, 255)))
    png(root / "data" / "base" / "graphics" / "peer.png", square(64, 64, 8, 8, 56, 56, (100, 100, 100, 255)))
    (root / "data" / "base" / "info.json").write_text('{"name": "base", "version": "2.1.0"}')


def f(name):
    return f"__{MOD}__/graphics/{name}"


def layer(name, w=192, h=192, **kw):
    return {"filename": f(name), "width": w, "height": h, "scale": 0.5, **kw}


def machine(name, layers, box=1.5, icon="icon.png", icon_size=64):
    return {"type": "assembling-machine", "name": name, "flags": ["placeable-player", "player-creation"],
            "selection_box": [[-box, -box], [box, box]], "collision_box": [[-box + 0.3, -box + 0.3], [box - 0.3, box - 0.3]],
            "icon": f(icon), "icon_size": icon_size, "graphics_set": {"animation": {"layers": layers}}}


MASK = layer("mask.png", apply_runtime_tint=True)
SHADOW = layer("shadow.png", draw_as_shadow=True)

ENTITIES = {
    "clean-machine": [{**layer("body.png"), "repeat_count": 8}, {**MASK, "repeat_count": 8}, {**SHADOW, "repeat_count": 8},
                      layer("loop.png", 64, 64, frame_count=8, line_length=8, draw_as_glow=True, blend_mode="additive")],
    "missing-machine": [layer("nope.png")],
    "outside-machine": [layer("strip.png", 64, 64, frame_count=8, line_length=4)],
    "wide-machine": [layer("wide.png", 64, 8, frame_count=129, line_length=129)],
    "offgrid-machine": [layer("body.png", shift=[1 / 128, 0])],
    "shadow-machine": [layer("body.png"), layer("shadow.png")],
    "glow-machine": [layer("body.png"), layer("glow.png", 64, 64)],
    "cycle-machine": [layer("strip.png", 64, 64, frame_count=4, line_length=4), layer("body.png")],
    "seam-machine": [layer("seam.png", 64, 64, frame_count=8, line_length=8)],
    "filenames-machine": [{"filenames": [f("strip.png")], "lines_per_file": 1, "width": 64, "height": 64,
                           "frame_count": 8, "line_length": 4, "scale": 0.5}],
}


class LintSynthetic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        make_mod(root)
        data = {"assembling-machine": {n: machine(n, ls) for n, ls in ENTITIES.items()}}
        data["assembling-machine"]["big-machine"] = machine("big-machine", [layer("big-body.png", 384, 384)], box=0.5)
        data["assembling-machine"]["icon-machine"] = machine("icon-machine", [layer("body.png"), MASK],
                                                             icon="icon64.png", icon_size=32)
        for peer in ("peer-a", "peer-b"):  # stand-ins for vanilla machines, which carry masks
            p = machine(peer, [])
            p["graphics_set"]["animation"]["layers"] = [
                {"filename": "__base__/graphics/peer.png", "width": 64, "height": 64, "scale": 0.5},
                {"filename": "__base__/graphics/peer.png", "width": 64, "height": 64, "scale": 0.5,
                 "apply_runtime_tint": True}]
            p["icon"] = "__base__/graphics/peer.png"
            data["assembling-machine"][peer] = p
        targets = sorted(("assembling-machine", n) for n in data["assembling-machine"] if not n.startswith("peer"))
        files = lint.Files(root / "data", {MOD: root / MOD})
        cls.report = lint.Report()
        cls.linter = lint.Linter(data, files, cls.report, targets, {MOD}, {"assembling-machine"},
                                 SimpleNamespace(no_pixels=False, seam_ratio=3.0))
        cls.stats = cls.linter.run()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def rules(self, entity, severity=None):
        return {i["rule"] for i in self.report.issues
                if i["entity"] == entity and (severity is None or i["severity"] == severity)}

    def assertRule(self, entity, rule, severity):
        self.assertIn(rule, self.rules(entity, severity), f"{entity}: {self.rules(entity)}")

    def test_clean_entity_has_no_issues(self):
        self.assertEqual([i for i in self.report.issues if i["entity"] == "clean-machine"], [])

    def test_files_and_bounds(self):
        self.assertRule("missing-machine", "missing-file", "error")
        self.assertRule("outside-machine", "outside-image", "error")
        self.assertRule("wide-machine", "image-too-wide", "error")
        self.assertRule("filenames-machine", "filenames", "error")

    def test_pixel_grid(self):
        self.assertRule("offgrid-machine", "shift-grid", "info")
        msg = next(i["hint"] for i in self.report.issues if i["rule"] == "shift-grid")
        self.assertIn("util.by_pixel", msg)

    def test_flags_from_content(self):
        self.assertRule("shadow-machine", "shadow-flag", "warning")
        self.assertRule("glow-machine", "light-flag", "error")

    def test_animation_rules(self):
        self.assertRule("cycle-machine", "layer-cycle", "warning")
        self.assertRule("seam-machine", "loop-seam", "warning")
        self.assertNotIn("loop-seam", self.rules("clean-machine"))

    def test_mask_size_icons_and_files(self):
        self.assertRule("shadow-machine", "no-mask", "warning")
        self.assertRule("big-machine", "oversize", "warning")
        self.assertRule("icon-machine", "icon-size", "error")
        self.assertRule(MOD, "unused-file", "info")
        unused = {i["file"] for i in self.report.issues if i["rule"] == "unused-file"}
        self.assertEqual(unused, {f("leftover.png")})
        self.assertGreater(self.stats[("assembling-machine", "big-machine")]["extent"]["below"], 1.25)


class LintHelpers(unittest.TestCase):
    def test_rotated_animation_with_line_length_0_puts_a_direction_per_row(self):
        d = {"filename": "x.png", "width": 10, "height": 10, "frame_count": 5, "direction_count": 4, "line_length": 0}
        cells, ordered, D, F = lint.layout(d, (50, 40))
        self.assertEqual((D, F), (4, 5))
        at = {(c[0], c[1]): (c[3], c[4]) for c in cells}
        self.assertEqual(at[(1, 0)], (0, 10))
        self.assertEqual(at[(3, 4)], (40, 30))

    def test_frame_sequence_reads_only_the_frames_it_names(self):
        # vanilla's cryogenic plant: frame_count 192 = the sequence length, the sheet holds 88 frames
        d = {"filename": "x.png", "width": 10, "height": 10, "frame_count": 192, "line_length": 2,
             "frame_sequence": [1, 2, 3, 2, 1, 1]}
        cells, ordered, D, F = lint.layout(d, (20, 20))
        self.assertEqual(sorted({c[1] for c in cells}), [0, 1, 2])
        self.assertTrue(all(c[4] + 10 <= 20 for c in cells))

    def test_frame_count_stays_the_stride_between_directions(self):
        # vanilla's worms: 10 frames per direction in the sheet, the sequence plays 9 of them
        d = {"filenames": [f"__m__/a-{i}.png" for i in range(1, 11)], "width": 8, "height": 8, "frame_count": 10,
             "direction_count": 16, "slice": 4, "line_length": 4, "lines_per_file": 4,
             "frame_sequence": list(range(1, 10))}
        self.assertEqual(lint.filenames_needed(d), 10)
        cells = {(c[0], c[1]): c for c in lint.layout(d, (32, 32))[0]}
        self.assertNotIn((0, 9), cells)
        self.assertEqual(cells[(15, 8)][2], "__m__/a-10.png")  # picture 158, the 10th file

    def test_duplicate_first_direction_reads_one_direction(self):
        # vanilla's railgun turret: 19 directions over a sheet of one direction's 5 frames
        d = {"filename": "x.png", "width": 52, "height": 12, "frame_count": 5, "line_length": 5,
             "direction_count": 19, "duplicate_first_direction": True}
        cells, ordered, D, F = lint.layout(d, (260, 12))
        self.assertEqual((D, len(cells)), (1, 5))

    def test_filenames_beyond_what_the_layout_reads_are_not_loaded(self):
        # vanilla's big volcanic rock: 16 variations, one per file, and a 17th name never opened
        names = [f"__m__/rock-{i}.png" for i in range(1, 18)]
        d = {"filenames": names, "variation_count": 16, "line_length": 1, "lines_per_file": 1,
             "width": 8, "height": 8}
        self.assertEqual(lint.leaf_files(d), names[:16])

    def test_merge_issues_keeps_every_key(self):
        r = lint.Report()
        for k in ("a.layers[0]", "b.layers[0]"):
            r.add("warning", "loop-seam", "e", k, "same problem", "same fix", "__m__/x.png", "t")
        merged = lint.merge_issues(r.issues)
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]["keys"], ["a.layers[0]", "b.layers[0]"])

    def test_report_lists_entities_only_when_few(self):
        meta = {"mods": "m", "game_version": "2.1", "no_pixels": False, "entities": [("t", f"e{i}") for i in range(40)]}
        text, counts = lint.write_reports(None, [], meta)
        self.assertIn("Entities: 40 (listed in lint.json)", text)
        self.assertEqual(counts, {"error": 0, "warning": 0, "info": 0})


if __name__ == "__main__":
    unittest.main()
