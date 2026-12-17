import sys
import unittest
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from compare_frames import detail_sheet


class DetailSheetTests(unittest.TestCase):
    def test_order_alignment_and_native_pixels(self):
        layout = dict(center=[1,.5], ppt=32, resolution=[64,32], entities=[
            dict(placed=True, box=[i,0,i+1,1]) for i in range(2)])
        image = Image.new("RGB", (64,32))
        image.putpixel((48,16), (55,66,77))
        image.putpixel((16,24), (33,22,11))
        sheet = detail_sheet(image, layout, [2,1], [[-16,-8,16,8],[-8,12,8,20]])
        self.assertEqual(sheet.size, (35,15))
        self.assertEqual(sheet.getpixel((8,4)), (55,66,77))
        self.assertEqual(sheet.getpixel((27,13)), (33,22,11))
        with self.assertRaisesRegex(ValueError, "out-of-frame"):
            detail_sheet(image, layout, [1], [[-80,-4,4,4]])
