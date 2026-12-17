import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from spritesheet import damp_texture


class TextureTests(unittest.TestCase):
    def test_grain_and_coverage(self):
        frame = np.full((20, 20, 4), .41, np.float32)
        frame[::2, :, :3] = .46
        frame[:, 0, 3] = 0
        frame[14, 13, :3] = 1
        self.assertIs(damp_texture(frame, 0), frame)
        out = damp_texture(frame, .85)
        np.testing.assert_array_equal(frame[..., 3], out[..., 3])
        self.assertLess(out[2:10, 3, 0].std(), frame[2:10, 3, 0].std() / 2)
        self.assertEqual(out[14, 13, 0], 1)
        with self.assertRaises(ValueError):
            damp_texture(frame, 1.1)
