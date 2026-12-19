import contextlib
import io
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import kit  # noqa: E402

BG = (92, 82, 66)


class FacingSheetTests(unittest.TestCase):
    def test_facings_share_one_box_two_by_two(self):
        with tempfile.TemporaryDirectory() as tmp:
            looks = {}
            for i, way in enumerate(("north", "east", "south", "west")):
                im = Image.new("RGB", (200, 200), BG)
                im.paste((200, 30, 30), (40 + 10 * i, 50, 80 + 10 * i, 120))   # each facing drawn elsewhere
                looks[way] = Path(tmp) / f"{way}.png"
                im.save(looks[way])
            out = kit.facing_sheet(looks, Path(tmp) / "sheet.png", margin=5)
            sheet = Image.open(out)
            w, h = (110 - 40) + 10, (120 - 50) + 10           # union of the four boxes plus margins
            self.assertEqual(sheet.size, (2 * w + 4, 2 * h + 4))
            # west (bottom right) keeps its offset inside the shared box: drawn 30 px right of north's
            self.assertEqual(sheet.getpixel((w + 4 + 5 + 30 + 5, h + 4 + 5 + 30)), (200, 30, 30))
            self.assertEqual(sheet.getpixel((w + 4 + 5 + 2, h + 4 + 5 + 30)), BG)

    def test_canvases_of_different_sizes_line_up_on_the_footprint(self):
        with tempfile.TemporaryDirectory() as tmp:
            looks = {}
            for way, size in (("north", (200, 160)), ("east", (120, 240))):
                im = Image.new("RGB", size, BG)
                cx, cy = size[0] // 2, size[1] // 2      # the canvas is centred on the footprint
                im.paste((200, 30, 30), (cx - 20, cy - 30, cx + 20, cy + 10))
                looks[way] = Path(tmp) / f"{way}.png"
                im.save(looks[way])
            sheet = Image.open(kit.facing_sheet(looks, Path(tmp) / "sheet.png", margin=5))
            w = 40 + 10
            self.assertEqual(sheet.size, (2 * w + 4, 40 + 10))
            for x0 in (0, w + 4):                       # same place in both tiles, no black padding
                self.assertEqual(sheet.getpixel((x0 + 5, 5)), (200, 30, 30))
                self.assertEqual(sheet.getpixel((x0 + 2, 48)), BG)


class ReportTests(unittest.TestCase):
    rep = {"name": "m", "parts": 2, "objects": 9, "objects_per_tile": 1.0, "height_m": 3.0,
           "canvas": [7, 7], "issues": [{"level": "warning", "part": None, "message": "no lamps"}]}

    def report(self, rep, seen):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            kit.print_report(rep, seen=seen)
        return buf.getvalue()

    def test_later_facings_count_repeated_issues(self):
        seen = set()
        self.assertIn("no lamps", self.report(self.rep, seen))
        later = self.report(dict(self.rep, name="m-east"), seen)
        self.assertNotIn("no lamps", later)
        self.assertIn("1 more, as in the facings above", later)


class DoneLineTests(unittest.TestCase):
    def test_lists_only_pictures_written_during_the_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            old, new = Path(tmp) / "old.png", Path(tmp) / "m-preview.gif"
            old.write_bytes(b"x")
            os.utime(old, (1, 1))                          # written long before the run
            new.write_bytes(b"x")
            (Path(tmp) / "m-preview.png.thumb.png").write_bytes(b"x")
            line = kit.done_line("all", "m", tmp, time.monotonic() - 75, "python tools/kit.py verify m.yaml")
        self.assertTrue(line.startswith("done: all m in 1m15s; open "), line)
        self.assertIn("m-preview.gif", line)
        self.assertNotIn("old.png", line)
        self.assertNotIn("thumb", line)
        self.assertTrue(line.endswith("; next: python tools/kit.py verify m.yaml"))


class BuildingDefaultTests(unittest.TestCase):
    def load(self, head):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "m.yaml"
            path.write_text(head + "tiles: [3, 3]\nparts:\n  - {id: base, type: plinth}\n", encoding="utf-8")
            return kit.load_spec(path)

    def test_buildings_default_to_the_tile_grid(self):
        self.assertEqual(self.load("name: m\n")["layout"], "tiles")
        self.assertEqual(self.load("name: m\nlayout: metres\n")["layout"], "metres")

    def test_turrets_and_vehicles_have_no_layout(self):
        self.assertNotIn("layout", self.load("name: m\nkind: turret\n"))

    def test_buildings_start_from_the_measured_render_and_pack(self):
        spec = self.load("name: m\nrender: {samples: 32}\n")
        self.assertEqual(spec["render"], {"exposure": 0.12, "samples": 32})
        self.assertEqual(self.load("name: m\nrender: {exposure: -0.2}\n")["render"]["exposure"], -0.2)
        opts = kit.pack_options(spec)
        self.assertEqual((opts["highlights"], opts["cavity"], opts["edges"], opts["clarity"]),
                         (0.78, 0.84, 0.14, 0.05))

    def test_turrets_keep_the_rig_render_defaults(self):
        spec = self.load("name: m\nkind: turret\n")
        self.assertNotIn("render", spec)
        self.assertNotIn("clarity", kit.pack_options(spec))

    def test_unknown_layout(self):
        with self.assertRaises(SystemExit) as stop:
            self.load("name: m\nlayout: grid\n")
        self.assertIn("tiles or metres", str(stop.exception))


class FacingsOptionTests(unittest.TestCase):
    def spec(self, tmp, extra=""):
        path = Path(tmp) / "m.yaml"
        path.write_text("name: m\ntiles: [3, 3]\nlayout: tiles\n" + extra +
                        "parts:\n  - {id: base, type: plinth}\n", encoding="utf-8")
        return str(path)

    def test_facings_need_a_four_facing_building(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(SystemExit) as stop:
            kit.main(["look", self.spec(tmp), "--facings", "east"])
        self.assertIn("directions: 4", str(stop.exception))

    def test_facings_are_only_for_build_and_look(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(SystemExit) as stop:
            kit.main(["render", self.spec(tmp, "directions: 4\n"), "--facings", "east"])
        self.assertIn("every facing", str(stop.exception))

    def test_unknown_facing(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(SystemExit) as stop:
            kit.main(["look", self.spec(tmp, "directions: 4\n"), "--facings", "up"])
        self.assertIn("unknown up", str(stop.exception))


if __name__ == "__main__":
    unittest.main()
