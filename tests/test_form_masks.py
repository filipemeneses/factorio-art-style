"""The packer's paint-over masks from the rig's form passes (spritesheet.form_masks)."""
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import spritesheet as ss

T = math.radians(45)
META = {"names": ["normal", "ao", "height", "id"], "height_m": 16.0, "ao_distance": 0.2,
        # the rig's camera, tilted 45 degrees, looking north: right, up, back in world space
        "camera_axes": [[1, 0, 0], [0, math.cos(T), math.sin(T)], [0, -math.sin(T), math.cos(T)]],
        "sun": [-0.64, -0.03, 0.77]}
UP = np.array([0.0, 0.0, 1.0])


def scene(size=96):
    """A deck (object 1, 0.2 m high) with a block on it (object 2, 1.2 m) whose west and east
    top edges are rounded over 6 render pixels and whose south face shows below its top. World
    normals, render size (supersample 2)."""
    n = np.zeros((size, size, 3))
    n[...] = UP
    ids = np.ones((size, size), np.int32)
    h = np.full((size, size), 0.2)
    ao = np.ones((size, size))
    ids[16:48, 20:44], h[16:48, 20:44] = 2, 1.2
    for k in range(6):                        # rounded rims, normals turning west / east
        a = math.radians(90 * (k + 0.5) / 6)
        n[16:48, 20 + k] = (-math.cos(a), 0, math.sin(a))
        n[16:48, 43 - k] = (math.cos(a), 0, math.sin(a))
    for k in range(4):                        # the south face, from the top edge down to the deck
        n[44 + k, 20:44] = (0, -1, 0)
        h[44 + k, 20:44] = 1.2 - k / 3
    ao[48:52, 20:44] = 0.3                    # contact crevice in front of the block
    ids[:2], ids[:, :2] = 0, 0                # background around the edge
    return n, ids, h, ao


def write_passes(folder, n, ids, h, ao, i=0):
    folder.mkdir(parents=True, exist_ok=True)
    enc = (np.clip(n * 0.5 + 0.5, 0, 1) * 255 + 0.5).astype(np.uint8) * (ids > 0)[..., None]
    Image.fromarray(enc, "RGB").save(folder / f"{i:04d}_normal.png")
    Image.fromarray((ao * 255 + 0.5).astype(np.uint8), "L").save(folder / f"{i:04d}_ao.png")
    for name, v in (("height", h / META["height_m"] * 65535), ("id", ids)):
        Image.fromarray(np.round(v).astype(np.uint16)).save(folder / f"{i:04d}_{name}.png")


def args(*extra):
    return ss.parser().parse_args(["render", *extra])


class FormMaskTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        write_passes(cls.dir / "base__passes" / "0", *scene())
        cls.manifest = {"supersample": 2, "px_per_tile": 64, "form_passes": META}
        cls.layer = {"name": "base", "pass": "main", "path": "base", "passes_path": "base__passes"}
        cls.masks = ss.layer_masks(str(cls.dir), cls.manifest, cls.layer, 0, args())(0)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_masks_come_at_sprite_size(self):
        for name, m in self.masks.items():
            self.assertEqual(m.shape, (48, 48), name)
            self.assertTrue(((m >= 0) & (m <= 1)).all(), name)

    def test_clay_is_lit_by_the_sun_and_sky(self):
        c = self.masks["clay"]
        self.assertGreater(c[12, 11], c[12, 16])            # west rim faces the sun from the west
        self.assertLess(c[12, 20], c[12, 16] * 0.8)         # east rim turns away from it
        self.assertLess(c[23, 16], c[20, 16] * 0.5)         # the south face, under the top
        self.assertEqual(c[0].max(), 0)                     # background edge
        self.assertEqual(self.masks["coverage"][0, 5], 0)

    def test_level_object_boundaries_are_no_seams(self):
        # where the south face meets the deck (render row 48, sprite row 24) both sides stand at
        # the same height: a contact line for the AO pass, not a seam
        self.assertLess(self.masks["seam"][24, 16], 0.05)

    def test_seam_darkens_only_the_part_behind(self):
        m = self.masks
        self.assertGreater(m["seam"][7, 16], 0.4)           # deck just north of the block
        self.assertLess(m["seam"][8, 16], 0.05)              # the block's own edge stays clean
        self.assertLess(m["seam"][4, 16], 0.05)              # deck further away

    def test_occlusion(self):
        m = self.masks
        self.assertGreater(m["occluded"][25, 16], 0.9)
        self.assertEqual(m["occluded"][4, 16], 0)
        self.assertLess(m["clay"][25, 16], m["clay"][30, 16] * 0.5)

    def test_contrast_follows_form_not_colour(self):
        """A dark rust patch on an open, flat deck is no crevice for the form masks; the
        image masks darken it further, and lighten the paint around it."""
        rgb = np.full((48, 48, 3), 0.55, np.float32)
        rgb[10:16, 34:42] = (0.25, 0.14, 0.08)                 # rust on the flat deck, far from any part
        frame = np.dstack([rgb, np.ones((48, 48), np.float32)])
        a = args("--cavity", "1", "--edges", "0.5", "--highlights", "0", "--clarity", "0")
        form = ss.process(frame, "main", a, self.masks)
        image = ss.process(frame, "main", a)
        np.testing.assert_allclose(form[11, 35, :3], frame[11, 35, :3], atol=1e-6)
        self.assertLess(image[11, 35, :3].sum(), frame[11, 35, :3].sum() - 0.05)
        # the crevice in front of the block is darkened whatever its colour, and the sunlit
        # west rim lightened
        self.assertLess(form[25, 16, :3].sum(), frame[25, 16, :3].sum() * 0.6)
        self.assertGreater(form[12, 11, :3].sum(), frame[12, 11, :3].sum() + 0.05)

    def test_fallback_to_the_image(self):
        d, man, lay = str(self.dir), self.manifest, self.layer
        self.assertIsNone(ss.layer_masks(d, man, lay, 0, args("--masks", "image")))
        self.assertIsNone(ss.layer_masks(d, {"supersample": 2}, lay, 0, args()))
        self.assertIsNone(ss.layer_masks(d, man, {**lay, "passes_path": None}, 0, args()))
        self.assertIsNone(ss.layer_masks(d, man, {**lay, "pass": "shadow"}, 0, args()))
        with self.assertRaises(SystemExit):
            ss.layer_masks(d, {"supersample": 2}, lay, 0, args("--masks", "passes"))
        frame = np.random.default_rng(3).random((16, 16, 4)).astype(np.float32)
        frame[..., 3] = 1
        a = args("--cavity", "0.8", "--edges", "0.3", "--highlights", "0.7")
        old = ss.highlights(ss.contrast(ss.sharpen(frame, a.sharpen, a.clarity), a.cavity, a.edges), a.highlights)
        np.testing.assert_allclose(ss.process(frame, "main", a), old, atol=1e-6)

    def test_packed_still_reads_the_passes(self):
        d = self.dir
        size = 96
        frame = np.zeros((size, size, 4), np.uint8)
        frame[...] = (140, 140, 140, 255)
        (d / "base" / "0").mkdir(parents=True, exist_ok=True)
        Image.fromarray(frame, "RGBA").save(d / "base" / "0" / "0000.png")
        man = {"version": 1, "entity": "t", "supersample": 2, "px_per_tile": 64,
               "form_passes": META, "layers": [self.layer]}
        (d / "manifest.json").write_text(json.dumps(man))
        opts = ["--cavity", "1", "--highlights", "0", "--clarity", "0", "--edges", "0"]
        form = np.asarray(ss.packed_still(d, opts), np.float32)
        image = np.asarray(ss.packed_still(d, [*opts, "--masks", "image"]), np.float32)
        self.assertLess(form[25, 16, 0], 100)                 # the crevice, from the AO pass
        self.assertEqual(image[25, 16, 0], 140)               # a flat image has no crevices


if __name__ == "__main__":
    unittest.main()
