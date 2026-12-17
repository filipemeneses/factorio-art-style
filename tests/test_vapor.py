import sys
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from compare_frames import clips, row
from spritesheet import soften


class VaporTests(unittest.TestCase):
    def test_transparent_background_does_not_bleed_into_plume(self):
        image = np.zeros((21,21,4), dtype=np.float32)
        image[...,0] = 1
        image[10,10] = [0,.6,1,1]
        result = soften(image, 1.35)
        self.assertAlmostEqual(result[...,3].sum(), 1, places=5)
        self.assertGreater(result[10,9,3], 0)
        self.assertLess(result[10,10,3], .5)
        np.testing.assert_allclose(result[10,9,:3], [0,.6,1], atol=1e-6)
        self.assertTrue(np.isfinite(result).all())

    def test_native_zoom_and_slot_order(self):
        layout = dict(center=[1,.5], ppt=32, resolution=[64,32], entities=[
            dict(placed=True, box=[i,0,i+1,1]) for i in range(2)])
        offsets = [-16,-16,16,16]
        im = Image.new("RGB",(64,32))
        im.paste("blue",(32,0,64,32))
        pic = row(im, clips(layout,[2,1],offsets))
        self.assertEqual(pic.size, (32,16))
        self.assertEqual(pic.getpixel((0,0)), (0,0,255))
        self.assertEqual(pic.getpixel((31,0)), (0,0,0))
        with self.assertRaises(ValueError):
            clips(layout,[0],offsets)
