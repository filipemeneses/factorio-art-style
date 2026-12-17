import sys
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from compare_frames import clips, compare, row
from spritesheet import soften, split_vapor


class VaporTests(unittest.TestCase):
    def test_scatter_tracks_coverage_and_preserves_day_color(self):
        frame = np.array([[[.7,.8,.9,a] for a in (0,.25,1)]], dtype=np.float32)
        body, light = split_vapor(frame, .29)
        coverage = frame[...,3:4]
        np.testing.assert_allclose(body[...,3:4], coverage)
        np.testing.assert_allclose(body[...,:3]*coverage + light[...,:3], frame[...,:3]*coverage)
        self.assertEqual(light[0,0,:3].sum(), 0)
        self.assertGreater(light[0,1,2], light[0,1,0])
        with self.assertRaises(ValueError):
            split_vapor(frame, 1.1)

    def test_night_clip_uses_the_recorded_cycle(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            frames = folder/"frames"
            frames.mkdir()
            layout = dict(center=[.5,.5], ppt=32, resolution=[32,32], every=5, frames=2,
                          entities=[dict(placed=True,box=[0,0,1,1])])
            for i in (1,2):
                Image.new("RGB",(32,32),(0,0,80*i)).save(frames/f"night_{i:03d}.png")
            def render():
                (folder/"layout.json").write_text(json.dumps(layout))
                compare(folder, folder/"out.gif", [1], [-16,-16,16,16], night=True)
            with self.assertRaisesRegex(ValueError, "night-frames"):
                render()
            layout["night_frames"] = True
            render()
            with Image.open(folder/"out.gif") as gif:
                self.assertEqual(gif.n_frames, 2)
                gif.seek(1)
                self.assertEqual(gif.convert("RGB").getpixel((0,0)),(0,0,160))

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
