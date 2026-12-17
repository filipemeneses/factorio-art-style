import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from check_motion import crop_box, measure


class MotionTests(unittest.TestCase):
    def test_zoom(self):
        layout = dict(resolution=[320, 240], center=[2, 3], ppt=32)
        entity = dict(box=[1, 2, 5, 6])
        self.assertEqual(crop_box(layout, entity, [-20, 0, 20, 4]), (182, 152, 202, 154))
        with self.assertRaises(ValueError):
            crop_box(layout, entity, [-999, 0, 0, 1])

    def test_measure(self):
        with tempfile.TemporaryDirectory() as tmp:
            frames = []
            for i, value in enumerate([20, 10, 20]):
                im = Image.new("RGB", (2, 2))
                im.putpixel((0, 0), (0, value, 0))
                frames.append(Path(tmp) / f"{i}.png")
                im.save(frames[-1])
            results = measure(frames, {"all": (0, 0, 2, 2), "fixed": (1, 1, 2, 2)})
            self.assertEqual(results, {"all": .25, "fixed": 0})
            with self.assertRaises(ValueError):
                measure(frames[:1], {})
