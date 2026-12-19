import contextlib
import io
import json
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


class QuietRunTests(unittest.TestCase):
    LINES = ["[factorio-rig] rig ready: tiles=[3, 3] canvas=[5, 4] tiles -> 320x256 px",
             "[factorio-rig] rendering on GPU (OPTIX): a card",
             "[factorio-rig]           base [main] dir 1/4: 32 frame(s) (12s elapsed)",
             "[factorio-rig] done in 40s -> r/manifest.json",
             "          base [main       ]  32 frame(s)/dir  222x210  line_length=8  shift=util.by_pixel(0.0, -12.5)"
             "  -> a.png",
             "", "",
             "  style check vs vanilla (opaque pixels of the main layers):",
             "    value mean        0.300   vanilla 0.26-0.38   ok",
             "    chroma mean      16.000   vanilla 5.00-14.00   HIGH",
             "    warm bias (R>=G>=B) ok  rgb mean=[0.3, 0.2, 0.1]",
             "  graphics: x-graphics.lua"]

    def run_lines(self, lines, verbose=False, quiet_prefixes=()):
        with tempfile.TemporaryDirectory() as tmp:
            log = kit.open_log(Path(tmp) / "x.log", verbose)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = kit.run([sys.executable, "-c", "import sys\nfor l in sys.argv[1:]: print(l)", *lines],
                               quiet_prefixes)
            kit.close_log()
            return code, buf.getvalue(), log.read_text(encoding="utf-8")

    def test_console_keeps_what_needs_action_and_the_log_keeps_all(self):
        code, out, log = self.run_lines(self.LINES)
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines(), ["[factorio-rig] done in 40s -> r/manifest.json", "",
                                            "  style check vs vanilla (opaque pixels of the main layers):",
                                            "    chroma mean      16.000   vanilla 5.00-14.00   HIGH",
                                            "  graphics: x-graphics.lua"])
        self.assertEqual(log.splitlines(), self.LINES)

    def test_passing_style_checks_leave_no_header(self):
        _, out, _ = self.run_lines([line for line in self.LINES if "HIGH" not in line])
        self.assertNotIn("style check", out)

    def test_verbose_and_prefix_filter(self):
        _, out, _ = self.run_lines(self.LINES, verbose=True)
        self.assertEqual(out.splitlines(), self.LINES)
        _, out, _ = self.run_lines(self.LINES + ["Traceback (most recent call last):", '  File "x.py", line 1',
                                                 "ValueError: broken"], quiet_prefixes=("[factorio-rig]",))
        self.assertEqual(out.splitlines(), ["[factorio-rig] done in 40s -> r/manifest.json",
                                            "Traceback (most recent call last):", '  File "x.py", line 1',
                                            "ValueError: broken"])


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
                         (1.0, 0.6, 0.25, 0.05))

    def test_pack_defaults_follow_the_masks(self):
        """Renders without form passes, and specs that ask for image masks, keep the defaults
        tuned on the image's brightness; the spec's own values win either way."""
        spec = self.load("name: m\npack: {edges: 0.3}\n")
        with tempfile.TemporaryDirectory() as tmp:
            old, new = Path(tmp, "old"), Path(tmp, "new")
            for d, man in ((old, {"layers": [{"pass": "main", "passes_path": None}]}),
                           (new, {"form_passes": {"names": ["normal"]},
                                  "layers": [{"pass": "main", "passes_path": "base__passes"}]})):
                d.mkdir()
                (d / "manifest.json").write_text(json.dumps(man))
            self.assertEqual(kit.pack_options(spec, old)["cavity"], 0.84)
            self.assertEqual(kit.pack_options(spec, new)["cavity"], 0.6)
            self.assertEqual(kit.pack_options(spec, new)["edges"], 0.3)
        pinned = self.load("name: m\npack: {masks: image}\n")
        self.assertEqual(kit.pack_options(pinned)["cavity"], 0.84)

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
