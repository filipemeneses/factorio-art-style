import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from measure_water import compare, measure, tile_box


def stripes(width, height, phase, period=8):
    x = np.arange(width)
    v = .5 + .25*np.sin(2*np.pi*(x - phase)/period)
    return np.repeat(np.repeat(v[None, :, None], height, 0), 3, 2).astype(np.float32)


class MeasureWaterTests(unittest.TestCase):
    def test_still_water_does_not_change(self):
        s = measure(np.stack([stripes(32, 16, 0)]*9))
        self.assertEqual((s["change"], s["loop"]), (0., 0.))
        self.assertEqual(s["corr"], [1., 1., 1., 1.])
        self.assertAlmostEqual(s["wavelength"], 8, delta=1)

    def test_drifting_water_changes_and_decorrelates(self):
        s = measure(np.stack([stripes(32, 16, f) for f in range(9)]))
        self.assertGreater(s["change"], .3)
        self.assertLess(s["corr"][1], s["corr"][0])
        self.assertAlmostEqual(s["corr"][3], np.cos(np.pi*2*8/8), places=1)

    def test_ripple_is_the_size_of_what_moves(self):
        # Fine still stripes (a bed) under slow, broad moving stripes: the ripple is the broad one.
        bed = stripes(96, 48, 0, period=4) - .5
        s = measure(np.stack([stripes(96, 48, f*.5, period=24) + bed*.4 for f in range(9)]))
        self.assertAlmostEqual(s["ripple"], 24, delta=4)
        self.assertLess(s["wavelength"], s["ripple"]*.7)     # the still frame mixes in the bed
        self.assertTrue(np.isnan(measure(np.stack([stripes(96, 48, 0)]*9))["ripple"]))

    def test_colour_and_scale(self):
        flat = np.zeros((3, 8, 8, 3), np.float32) + np.array([17, 117, 132], np.float32)/255
        s = measure(flat, scale=2.)
        self.assertEqual(s["rgb"], (17, 117, 132))
        self.assertAlmostEqual(s["detail"], 0., places=5)
        self.assertTrue(np.isnan(s["wavelength"]))
        self.assertGreater(s["chroma"], 20)

    def test_regions_on_machines_and_tiles(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            entities = [dict(name="pool", placed=True, box=[0, 0, 1, 1], status="working")]
            layout = dict(ppt=32, center=[1, .5], resolution=[64, 32], entities=entities)
            (folder/"layout.json").write_text(json.dumps(layout))
            (folder/"frames").mkdir()
            for f in range(3):
                im = Image.new("RGB", (64, 32), (17, 117, 132))
                im.paste((200, 200, 200) if f % 2 else (17, 117, 132), (8, 8, 24, 24))
                im.save(folder/"frames"/f"anim_{f + 1:03d}.png")
            self.assertEqual(tile_box(layout, [1, 0, 2, 1]), (32, 0, 64, 32))
            rows = list(compare(folder, ["pool"], [("blink", "-16", "-16", "16", "16")],
                                [("lake", "1", "0", "2", "1")]))
            (lake, none, still), (blink, entity, moving) = rows
            self.assertEqual((lake, none, still["change"]), ("lake", None, 0.))
            self.assertEqual((blink, entity["name"], moving["change"]), ("blink", "pool", 1.))
            with self.assertRaisesRegex(ValueError, "missing machines"):
                list(compare(folder, ["absent"], [("x", "0", "0", "4", "4")]))


if __name__ == "__main__":
    unittest.main()
