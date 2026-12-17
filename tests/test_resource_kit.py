import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import resource_kit as rk  # noqa: E402


def blob(size=200, box=(50, 70, 150, 130), color=(0.8, 0.6, 0.1)):
    """Transparent square with an opaque rectangle (x0, y0, x1, y1)."""
    arr = np.zeros((size, size, 4), np.float32)
    x0, y0, x1, y1 = box
    arr[y0:y1, x0:x1, :3] = color
    arr[y0:y1, x0:x1, 3] = 1.0
    return arr


class ResizeTests(unittest.TestCase):
    def test_float64_input_is_not_garbage(self):
        # contrast() hands back float64; PIL's "F" mode must not read that buffer as float32
        arr = blob().astype(np.float64)
        out = rk.resize_pm(arr, 64, 64)
        self.assertFalse(np.isnan(out).any())
        inside = out[..., 3] > 0.99
        self.assertTrue(inside.any())
        np.testing.assert_allclose(out[inside][:, :3].mean(0), (0.8, 0.6, 0.1), atol=0.02)

    def test_no_dark_fringe(self):
        out = rk.resize_pm(blob(), 50, 50)
        edge = (out[..., 3] > 0.05) & (out[..., 3] < 0.95)
        self.assertGreater(out[edge][:, 0].min(), 0.7)       # colour kept at partial coverage


class IconTests(unittest.TestCase):
    def test_mip_layout_and_fill(self):
        sheet = rk.icon_with_mips(blob(), fill=62 / 64)
        self.assertEqual(sheet.shape, (64, 120, 4))
        x = 0
        for s in rk.MIP_SIZES:
            level = sheet[:s, x:x + s, 3]
            self.assertTrue((level > 0.5).any(), f"level {s} is empty")
            self.assertFalse((sheet[s:, x:x + s, 3] > 0).any(), f"level {s} spills below its square")
            x += s
        x0, x1, y0, y1 = rk.alpha_bbox(sheet[:, :64], 0.5)
        self.assertGreaterEqual(x1 - x0, 60)                   # the wide side fills the icon
        self.assertLess(abs((y0 + y1) / 2 - 32), 2)            # centred

    def test_particle_and_shadow(self):
        chip, shadow = rk.particle_pair(blob(box=(80, 80, 120, 110)), size_px=14)
        self.assertEqual(chip.shape, (32, 32, 4))
        self.assertLessEqual(shadow[..., 3].max(), 0.5 + 1e-6)
        self.assertEqual(shadow[..., :3].max(), 0.0)
        cx_chip = np.nonzero(chip[..., 3].max(0) > 0.5)[0].mean()
        cx_shadow = np.nonzero(shadow[..., 3].max(0) > 0.1)[0].mean()
        self.assertGreater(cx_shadow, cx_chip)                 # cast east, away from the west sun


class SheetTests(unittest.TestCase):
    def test_report_lists_eight_stages(self):
        with tempfile.TemporaryDirectory() as tmp:
            arr = np.zeros((1024, 1024, 4), np.uint8)
            arr[40:80, 40:80] = (200, 150, 30, 255)
            Image.fromarray(arr, "RGBA").save(Path(tmp) / "s.png")
            rep = rk.sheet_report(Path(tmp) / "s.png")
        self.assertEqual(len([l for l in rep.splitlines() if l.strip()[:1].isdigit()]), 8)


class ModTests(unittest.TestCase):
    def test_mod_has_resource_items_fluid_and_autoplace(self):
        spec = rk.load_spec(Path(__file__).resolve().parents[1] / "examples" / "gold" / "gold.yaml")
        spec["_spec"] = "examples/gold/gold.yaml"
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            P = rk.Paths(tmp / "gold.yaml", spec)
            P.packed.mkdir(parents=True)
            on, pn, mn = spec["ore"]["name"], spec["plate"]["name"], spec["molten"]["name"]
            names = [f"{on}.png", f"{on}-icon.png", f"{pn}-icon.png", f"{mn}-icon.png"]
            names += [f"{on}-{v}-icon.png" for v in (1, 2, 3)]
            names += [f"{on}-particle-{i}.png" for i in range(1, 5)]
            names += [f"{on}-particle-shadow-{i}.png" for i in range(1, 5)]
            for n in names:
                Image.new("RGBA", (4, 4)).save(P.packed / n)
            rk.write_mod(spec, P, tmp / "fa-gold")
            data = (tmp / "fa-gold" / "data.lua").read_text(encoding="utf-8")
            info = json.loads((tmp / "fa-gold" / "info.json").read_text(encoding="utf-8"))
            locale = (tmp / "fa-gold" / "locale" / "en" / "locale.cfg").read_text(encoding="utf-8")
        for needle in ('type = "resource"', f'name = "{on}"', f'name = "{pn}"', 'type = "fluid"',
                       "draw_as_glow = true", 'categories = {"smelting"}', 'categories = {"metallurgy"}',
                       "variation_count = 8", "mipmap_count = 4",
                       f'mg.autoplace_settings.entity.settings["{on}"]'):
            self.assertIn(needle, data)
        self.assertIn("? space-age", info["dependencies"])
        self.assertIn(f"{mn}=Molten gold", locale)
        self.assertEqual(data.count("{"), data.count("}"))


if __name__ == "__main__":
    unittest.main()
