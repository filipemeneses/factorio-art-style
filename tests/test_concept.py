import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import concept  # noqa: E402
import kit  # noqa: E402

GREEN = (85, 96, 60)          # FA_Paint_Green's paint colour
DARK = (40, 36, 30)


def rendered(rgb):
    """How a paint of this colour comes out in a look (the model concept.albedo_for inverts)."""
    from spritesheet import lab
    L, a, b = lab(np.array([rgb]) / 255)[0]
    h = concept.lab_hex(((L - concept.ALBEDO_L[1]) / concept.ALBEDO_L[0], a * concept.ALBEDO_CHROMA,
                         b * concept.ALBEDO_CHROMA))
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


GREEN_LOOK = rendered(GREEN)  # what green paint looks like rendered


def subject(size=(200, 300), box=(50, 60, 150, 280), colours=(GREEN, DARK), bg=None):
    """An RGBA picture: a two-colour block (top half, bottom half) on transparency or on `bg`."""
    im = Image.new("RGBA", size, (0, 0, 0, 0) if bg is None else bg + (255,))
    d = ImageDraw.Draw(im)
    mid = (box[1] + box[3]) // 2
    d.rectangle((box[0], box[1], box[2] - 1, mid - 1), fill=colours[0] + (255,))
    d.rectangle((box[0], mid, box[2] - 1, box[3] - 1), fill=colours[1] + (255,))
    return im


class Segmentation(unittest.TestCase):
    def test_alpha_is_used_as_is(self):
        mask, how = concept.segment(subject())
        self.assertEqual(how, "alpha")
        self.assertEqual(int((mask > 127).sum()), 100 * 220)

    def test_border_colour_without_a_model(self):
        im = subject(bg=(200, 200, 200)).convert("RGB")
        with mock.patch.object(concept, "find_model", return_value=None):
            mask, how = concept.segment(im)
        self.assertTrue(how.startswith("border"))
        m = mask > 127
        self.assertTrue(m[170, 100] and not m[10, 10])
        self.assertAlmostEqual(m.mean(), 100 * 220 / (200 * 300), delta=0.02)

    def test_holes_are_filled(self):
        mask = np.zeros((100, 100), np.uint8)
        mask[20:80, 20:80] = 255
        mask[40:60, 40:60] = 0                   # a dark basin the model left out
        out = concept._tidy(mask)
        self.assertEqual(out[50, 50], 255)
        self.assertEqual(out[5, 5], 0)

    def test_model_is_never_looked_for_in_home(self):
        with mock.patch.dict("os.environ", {}, clear=True), \
             mock.patch.object(concept, "ROOT", Path(tempfile.mkdtemp())):
            self.assertIsNone(concept.find_model())

    def test_cut_crops_to_the_subject(self):
        im = subject()
        rgba, box = concept.cut(im, np.asarray(im.getchannel("A")), margin=0)
        self.assertEqual(box, (50, 60, 150, 280))
        self.assertEqual(rgba.size, (100, 220))


class Colours(unittest.TestCase):
    def test_two_colours_two_clusters(self):
        cols = concept.clusters(subject())
        self.assertEqual(len(cols), 2)
        self.assertAlmostEqual(cols[0]["share"], 0.5, delta=0.02)
        self.assertEqual({c["hex"] for c in cols}, {"#%02x%02x%02x" % GREEN, "#%02x%02x%02x" % DARK})

    def test_library_colour_finds_its_material(self):
        g = [c for c in concept.clusters(subject()) if c["hex"] == "#%02x%02x%02x" % GREEN][0]
        self.assertEqual(concept.nearest_material(g["lab"])[0], "green")
        self.assertNotIn("mask", concept.materials())

    def test_palette_paint_from_the_main_mid_tone(self):
        pal = concept.suggest_palette(concept.clusters(subject(colours=(GREEN_LOOK, DARK))))
        self.assertEqual(pal["paint"], "green")
        self.assertEqual(pal["frame"], "steel")             # the dark half is a neutral
        self.assertEqual((pal["light"], pal["accent"]), ("cream", "red"))   # not the paint again

    def test_lab_hex_round_trip(self):
        from spritesheet import lab
        for h in ("#55603c", "#b08a4a", "#1c1a18", "#2e5a82"):
            rgb = np.array([[int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]])
            self.assertEqual(concept.lab_hex(lab(rgb)[0]), h)

    def test_albedo_inverts_the_render(self):
        from spritesheet import lab
        h = concept.albedo_for((40.0, -5.0, 15.0))
        L, a, b = lab(np.array([[int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]]))[0]
        self.assertAlmostEqual(L, 1.29 * 40 - 6.9, delta=0.5)
        self.assertAlmostEqual(np.hypot(a, b), np.hypot(-5, 15) / 0.72, delta=0.8)

    def test_palette_gives_hex_where_no_paint_is_close(self):
        teal = subject(colours=((70, 120, 118), DARK))
        pal = concept.suggest_palette(concept.clusters(teal))
        self.assertTrue(pal["paint"].startswith("#"), pal)
        self.assertIn(f'paint: "{pal["paint"]}"', concept.palette_text(pal))
        self.assertIn("frame: steel", concept.palette_text(pal))

    def test_height_from_proportions(self):
        self.assertEqual(concept.height_for(1.0, 3), 0)
        self.assertAlmostEqual(concept.height_for(1.71, 3), 3.0, places=1)


class Compare(unittest.TestCase):
    def test_identical(self):
        im = subject()
        nums, pic = concept.compare(im, im)
        self.assertAlmostEqual(nums["overlap"], 1.0, places=2)
        self.assertAlmostEqual(nums["concept_taller"], 0.0, places=2)
        self.assertLess(nums["colour_de"], 1)
        self.assertIn("same height", concept.describe(nums))
        self.assertGreater(pic.width, pic.height)

    def test_taller_concept_and_missing_colour(self):
        render = subject(colours=(GREEN, DARK))
        tall = subject(size=(200, 500), box=(50, 40, 150, 480), colours=((170, 60, 40), DARK))
        nums, _ = concept.compare(render, tall)
        self.assertGreater(nums["concept_taller"], 0.9)
        self.assertLess(nums["overlap"], 0.6)
        line = concept.describe(nums)
        self.assertIn("taller", line)
        self.assertIn("missing #aa3c28", line)
        self.assertIn("extra #55603c", line)

    def test_blockout_skips_colours(self):
        nums, _ = concept.compare(subject(), subject(), colours=False)
        self.assertNotIn("colour_de", nums)
        self.assertNotIn("colours", concept.describe(nums))


class SpecReference(unittest.TestCase):
    def test_reference_forms(self):
        self.assertEqual(concept.reference_of({"reference": "c.png"}), ("c.png", []))
        self.assertEqual(concept.reference_of({"reference": {"image": "c.png", "features": ["a"]}}), ("c.png", ["a"]))
        self.assertEqual(concept.reference_of({"reference": {"regions": []}}), (None, []))
        self.assertEqual(concept.reference_of({}), (None, []))

    def test_look_reference_writes_picture_and_keeps_features(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            subject().save(t / "reference.png")
            spec = {"reference": {"image": "reference.png", "features": ["twin stacks", "a drum"]}}
            lines = concept.look_reference(spec, t, subject(), t / "build" / "x-vs-reference.png")
            self.assertTrue((t / "reference-cut.png").exists())   # cut once, then reused
            self.assertTrue((t / "build" / "x-vs-reference.png").exists())
            self.assertTrue(json.loads((t / "build" / "x-vs-reference.json").read_text())["overlap"] > 0.99)
            self.assertIn("keep: twin stacks | a drum", lines[1])
            self.assertIsNone(concept.look_reference({}, t, subject(), t / "y.png"))


class RefCommand(unittest.TestCase):
    def test_kit_ref_writes_the_files(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            subject(size=(400, 600), box=(100, 120, 300, 560), colours=(GREEN_LOOK, DARK)).save(t / "concept.png")
            buf = io.StringIO()
            with redirect_stdout(buf):
                kit.main(["ref", str(t / "concept.png"), "--out", str(t / "ex")])
            out = buf.getvalue()
            for f in ("reference.png", "reference-cut.png", "build/reference-card.png", "build/reference.json"):
                self.assertTrue((t / "ex" / f).exists(), f)
            summary = json.loads((t / "ex" / "build" / "reference.json").read_text())
            self.assertEqual(summary["cut"], "alpha")
            self.assertAlmostEqual(summary["aspect"], 2.2, delta=0.05)
            self.assertIn("palette (suggested): {paint: green", out)
            self.assertIn("3x3", out)                       # taller than wide: heights are given
            self.assertIn("spec: reference: {image: reference.png", out)

    def test_large_source_is_kept_small(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            subject(size=(3200, 2400), box=(800, 400, 2400, 2200)).save(t / "big.png")
            with redirect_stdout(io.StringIO()):
                concept.make_reference(t / "big.png", t / "ex", creature=True)
            with Image.open(t / "ex" / "reference.png") as src, Image.open(t / "ex" / "reference-cut.png") as cut:
                self.assertEqual(max(src.size), concept.SOURCE_MAX)
                self.assertLessEqual(max(cut.size), 1024)


if __name__ == "__main__":
    unittest.main()
