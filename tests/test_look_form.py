import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import kit  # noqa: E402
import score  # noqa: E402
import spritesheet  # noqa: E402


def frame(draw, size=(200, 200)):
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    draw(ImageDraw.Draw(im))
    return im


def render_dir(layers):
    """A render folder as factorio_rig writes it: {layer: (image, ao image or None)}."""
    d = Path(tempfile.mkdtemp())
    man = {"supersample": 1, "layers": []}
    for name, (im, ao) in layers.items():
        (d / name / "0").mkdir(parents=True)
        im.save(d / name / "0" / "0000.png")
        entry = {"name": name, "pass": "main", "path": name}
        if ao is not None:
            (d / f"{name}__ao" / "0").mkdir(parents=True)
            ao.save(d / f"{name}__ao" / "0" / "0000.png")
            entry["ao_path"] = f"{name}__ao"
        man["layers"].append(entry)
    man["layers"].append({"name": "shadow", "pass": "shadow", "path": "shadow"})
    (d / "manifest.json").write_text(json.dumps(man), encoding="utf-8")
    return d


class PackedStillTests(unittest.TestCase):
    def test_main_layers_in_order_with_their_contact_ao(self):
        body = frame(lambda g: g.rectangle((60, 60, 140, 140), fill=(150, 140, 120, 255)))
        ao = frame(lambda g: g.ellipse((40, 40, 160, 160), fill=(0, 0, 0, 255)))
        top = frame(lambda g: g.rectangle((90, 90, 110, 110), fill=(200, 40, 40, 255)))
        d = render_dir({"base": (body, ao), "anim": (top, None)})
        im = spritesheet.packed_still(d)
        a = np.asarray(im)
        self.assertEqual(im.size, (200, 200))
        self.assertGreater(a[50, 100, 3], 0)                   # the AO fringe outside the body
        self.assertLess(a[50, 100, :3].max(), 10)              # ... is black
        self.assertGreater(a[100, 100, 0], a[100, 100, 1] + 80)  # anim over base
        self.assertEqual(a[5, 5, 3], 0)

    def test_packer_options_apply(self):
        body = frame(lambda g: g.rectangle((60, 60, 140, 140), fill=(150, 140, 120, 255)))
        ao = frame(lambda g: g.ellipse((40, 40, 160, 160), fill=(0, 0, 0, 255)))
        d = render_dir({"base": (body, ao)})
        without = np.asarray(spritesheet.packed_still(d, ["--ao-strength", "0"]))
        self.assertEqual(without[50, 100, 3], 0)


class FormTests(unittest.TestCase):
    def test_a_box_is_straighter_than_a_drum(self):
        box = frame(lambda g: (g.rectangle((40, 40, 160, 160), fill=(120, 120, 120, 255)),
                               g.rectangle((40, 40, 160, 90), fill=(200, 200, 200, 255))))
        drum = frame(lambda g: (g.ellipse((40, 40, 160, 160), fill=(120, 120, 120, 255)),
                                g.ellipse((60, 50, 140, 100), fill=(200, 200, 200, 255))))
        b, d = score.form_numbers(box), score.form_numbers(drum)
        self.assertGreater(b["outline_straight_pct"], 90)
        self.assertLess(d["outline_straight_pct"], b["outline_straight_pct"] - 40)
        self.assertGreater(b["straight_pct"], d["straight_pct"])


class ReferenceBandTests(unittest.TestCase):
    def test_building_bands_from_the_bundled_peers(self):
        bands = score.reference_bands("building")
        for k in score.FORM:
            lo, hi, median = bands[k]
            self.assertLessEqual(lo, median)
            self.assertLessEqual(median, hi)

    def test_stale_reference(self):
        d = Path(tempfile.mkdtemp())
        (d / "peers.json").write_text(json.dumps({"metrics_version": -1, "peers": {}}), encoding="utf-8")
        with mock.patch.object(score, "REFERENCE", d / "peers.json"):
            with self.assertRaises(ValueError):
                score.reference_bands("building")


class LookFormTests(unittest.TestCase):
    BANDS = {"straight_pct": (5.0, 38.0, 20.0), "outline_straight_pct": (0.0, 55.0, 28.0)}

    def run_form(self, im, blockout, part_boxes=True):
        d = Path(tempfile.mkdtemp())
        P = mock.Mock(name="P")
        P.name, P.build = "fa-x", d
        P.report = d / "r.json"
        boxes = {"body": {"lo": [-1.5, -1.5, 0], "hi": [1.5, 2.74, 1], "type": "housing"}} if part_boxes else {}
        P.report.write_text(json.dumps({"tiles": [3, 3], "part_boxes": boxes}), encoding="utf-8")
        spec = {"name": "fa-x", "kind": "building", "layout": "tiles", "tiles": [3, 3]}
        out = []
        with mock.patch.object(spritesheet, "packed_still", return_value=im), \
                mock.patch.object(score, "reference_bands", return_value=self.BANDS), \
                mock.patch("builtins.print", side_effect=lambda *a: out.append(" ".join(map(str, a)))):
            kit.look_form(spec, P, d, blockout)
        return "\n".join(out), json.loads((d / "fa-x-form.json").read_text(encoding="utf-8"))

    def test_a_boxy_blockout_gets_the_fix(self):
        def panels(g):                               # a box with banded panels: all straight edges
            g.rectangle((40, 40, 160, 160), fill=(60, 60, 60, 255))
            for i in range(10):
                g.rectangle((40, 40 + 12 * i, 160, 45 + 12 * i), fill=(180, 180, 180, 255))
        box = frame(panels)
        text, saved = self.run_form(box, blockout=True)
        self.assertIn("grey model", text)
        self.assertIn("TOO HIGH", text)
        self.assertIn("corner_style: chamfer", text)
        self.assertFalse(saved["ok"]["outline_straight_pct"])
        lo, hi, _ = saved["ranges"]["straight_pct"]
        self.assertAlmostEqual(hi, 38.0 + kit.BLOCKOUT_STRAIGHT_ALLOWANCE)
        self.assertTrue(saved["ok"]["bare_pct"])

    def test_painted_look_uses_vanilla_range(self):
        drum = frame(lambda g: g.ellipse((40, 40, 160, 160), fill=(120, 120, 120, 255)))
        text, saved = self.run_form(drum, blockout=False)
        self.assertEqual(saved["ranges"]["straight_pct"], [5.0, 38.0, 20.0])
        self.assertNotIn("grey model", text)

    def test_hand_made_model_has_no_bare_share(self):
        drum = frame(lambda g: g.ellipse((40, 40, 160, 160), fill=(120, 120, 120, 255)))
        text, saved = self.run_form(drum, blockout=True, part_boxes=False)
        self.assertNotIn("bare ground", text)
        self.assertNotIn("bare_pct", saved["numbers"])


def directions_dir(images, layer="main"):
    """A rotated render folder: one frame per direction of one main layer."""
    d = Path(tempfile.mkdtemp())
    for i, im in enumerate(images):
        (d / layer / str(i)).mkdir(parents=True)
        im.save(d / layer / str(i) / "0000.png")
    man = {"supersample": 1, "layers": [{"name": layer, "pass": "main", "path": layer}]}
    (d / "manifest.json").write_text(json.dumps(man), encoding="utf-8")
    return d


def panels(g):                                      # a box with banded panels: all straight edges
    g.rectangle((40, 40, 160, 160), fill=(60, 60, 60, 255))
    for i in range(10):
        g.rectangle((40, 40 + 12 * i, 160, 45 + 12 * i), fill=(180, 180, 180, 255))


class RotatedLookFormTests(unittest.TestCase):
    """Turrets and vehicles: judged facing north, as score.py measures them, against their kind's peers."""
    BANDS = {"straight_pct": (10.0, 50.0, 25.0), "outline_straight_pct": (10.0, 80.0, 40.0)}

    def run_form(self, kind, views, blockout=False, base=None):
        d = Path(tempfile.mkdtemp())
        P = mock.Mock(name="P")
        P.name, P.build = "fa-x", d
        P.report = d / "r.json"
        P.report.write_text(json.dumps({"tiles": [2, 2], "part_boxes": {}}), encoding="utf-8")
        spec = {"name": "fa-x", "kind": kind, "tiles": [2, 2]}
        out, kinds = [], []
        with mock.patch.object(score, "reference_bands", side_effect=lambda k: kinds.append(k) or self.BANDS), \
                mock.patch("builtins.print", side_effect=lambda *a: out.append(" ".join(map(str, a)))):
            kit.look_form(spec, P, directions_dir(views), blockout, base_dir=base, directions=len(views))
        return "\n".join(out), json.loads((d / "fa-x-form.json").read_text(encoding="utf-8")), kinds

    def test_head_over_its_pedestal(self):
        head = frame(lambda g: g.ellipse((80, 80, 120, 120), fill=(200, 40, 40, 255)))
        ped = frame(lambda g: g.ellipse((10, 60, 250, 200), fill=(100, 100, 100, 255)), size=(260, 260))
        im = kit.rotated_look({"kind": "turret"}, directions_dir([head]), directions_dir([ped], "base"))
        a = np.asarray(im)
        self.assertEqual(im.size, (260, 260))
        self.assertGreater(a[130, 20, 3], 0)                       # the pedestal past the head's canvas
        self.assertGreater(a[130, 130, 0], a[130, 130, 1] + 80)    # the head on top, centred

    def test_north_is_judged_and_every_direction_measured(self):
        drum = frame(lambda g: g.ellipse((40, 40, 160, 160), fill=(120, 120, 120, 255)))
        views = [frame(panels)] + [drum] * 7
        text, saved, kinds = self.run_form("turret", views)
        self.assertEqual(kinds, ["turret"])
        self.assertIn("north", text)
        self.assertIn("TOO HIGH", text)
        self.assertIn("all 8 directions", text)
        self.assertEqual(list(saved["directions"]), list(kit.LOOK_HEADINGS))
        self.assertEqual(saved["numbers"], saved["directions"]["N"])
        self.assertLess(saved["directions"]["E"]["outline_straight_pct"], saved["numbers"]["outline_straight_pct"])
        self.assertNotIn("bare_pct", saved["numbers"])            # no footprint to fill

    def test_vehicle_bands_and_grey_allowance(self):
        drum = frame(lambda g: g.ellipse((40, 40, 160, 160), fill=(120, 120, 120, 255)))
        text, saved, kinds = self.run_form("vehicle", [drum], blockout=True)
        self.assertEqual(kinds, ["vehicle"])
        self.assertNotIn("directions", saved)
        lo, hi, _ = saved["ranges"]["straight_pct"]
        self.assertAlmostEqual(hi, 50.0 + kit.BLOCKOUT_STRAIGHT["vehicle"])
        self.assertIn("grey model", text)


if __name__ == "__main__":
    unittest.main()
