import json
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from compare_highlights import compare, values


class HighlightsTests(unittest.TestCase):
    def test_saturation_is_distinct_from_brightness(self):
        im = Image.new("RGB", (4,1))
        im.putdata([(255,1,0), (0,0,218), (200,100,80), (0,0,0)])
        low, mid, high, peak, bright, saturated = values(im)
        self.assertEqual((bright, saturated), (.5,.25))
        self.assertAlmostEqual(mid, 209/255)
        self.assertLess(low, high)
        self.assertLess(high, peak)

    def test_identical_surface_on_two_entities(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            entities = [dict(name=name, placed=True, box=[x,0,x+1,1], status="working")
                        for name,x in [("one",0),("two",1)]]
            layout = dict(ppt=32, center=[1,.5], resolution=[64,32], entities=entities)
            (folder/"layout.json").write_text(json.dumps(layout))
            im = Image.new("RGB",(64,32))
            im.paste("white",(48,16,50,18))
            im.save(folder/"day.png")
            regions = [("spot","0","0","4","4")]
            rows = list(compare(folder, ["one","two"], regions))
            self.assertEqual([r[-1][-1] for r in rows], [0.,1.])
            im.paste("blue",(48,16,49,17))
            im.paste("red",(16,16,17,17))
            im.save(folder/"night.png")
            night = list(compare(folder, ["one","two"], regions, night=True, color=True))
            self.assertEqual([r[-1][-1] for r in night], [1.,-.25])
            with self.assertRaisesRegex(ValueError, "missing machines"):
                list(compare(folder, ["absent"], regions))
