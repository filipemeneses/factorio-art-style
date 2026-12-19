"""Offline tests of the rope and ribbon solver (blender/fakit/rope.py: numpy only)."""
import math
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "blender"))
from fakit import rope  # noqa: E402


def catenary_sag(span, length):
    """Sag of a catenary of `length` hung between two points `span` apart at one height."""
    lo, hi = 1e-4, 1e4
    for _ in range(200):                       # length(a) = 2a sinh(span / 2a) falls as a grows
        a = math.sqrt(lo * hi)
        if 2 * a * math.sinh(span / (2 * a)) > length:
            lo = a
        else:
            hi = a
    return a * (math.cosh(span / (2 * a)) - 1)


class HangingRope(unittest.TestCase):
    def setUp(self):
        self.r = rope.solve([[0, 0, 1], [1, 0, 1]], slack=0.08, spacing=0.02, stiffness=0.0)

    def test_ends_stay_pinned(self):
        np.testing.assert_allclose(self.r.points[0], [0, 0, 1])
        np.testing.assert_allclose(self.r.points[-1], [1, 0, 1])

    def test_keeps_its_length(self):
        self.assertAlmostEqual(self.r.length, 1.08, delta=0.01)
        self.assertLess(self.r.strain(), 0.02)

    def test_sags_like_a_catenary(self):
        sag = 1 - self.r.points[:, 2].min()
        self.assertAlmostEqual(sag, catenary_sag(1.0, 1.08), delta=0.1 * catenary_sag(1.0, 1.08))

    def test_is_symmetric(self):
        z = self.r.points[:, 2]
        np.testing.assert_allclose(z, z[::-1], atol=2e-3)
        self.assertLess(abs(self.r.points[:, 1]).max(), 1e-9)       # stays in its vertical plane

    def test_frames_are_orthonormal_and_level(self):
        T, N, W = self.r.tangent, self.r.normal, self.r.width
        for a in (T, N, W):
            np.testing.assert_allclose(np.linalg.norm(a, axis=1), 1, atol=1e-6)
        self.assertLess(abs((T * N).sum(1)).max(), 1e-6)
        self.assertLess(abs((T * W).sum(1)).max(), 1e-6)
        # a hanging belt keeps its cartridges level and its face up
        self.assertLess(abs(W[:, 2]).max(), 1e-3)
        self.assertGreater(N[:, 2].min(), 0.5)

    def test_bend_is_positive_in_a_hanging_loop(self):
        # the loop curls toward its upper face all along
        self.assertGreater(np.median(self.r.bend), 0)
        self.assertGreater(self.r.curvature[len(self.r.points) // 2], 0.3)


class Solver(unittest.TestCase):
    def test_is_deterministic(self):
        kw = dict(slack=0.1, spacing=0.03, collide=rope.sphere_collider([0.5, 0, 0.6], 0.3), radius=0.02)
        a = rope.solve([[0, 0, 1], [0.3, 0.2, 1.1], [1, 0, 0.9]], **kw)
        b = rope.solve([[0, 0, 1], [0.3, 0.2, 1.1], [1, 0, 0.9]], **kw)
        self.assertTrue(np.array_equal(a.points, b.points))
        self.assertTrue(np.array_equal(a.normal, b.normal))

    def test_vertical_span_is_seeded(self):
        a = rope.solve([[0, 0, 1], [0, 0, 0]], slack=0.2, seed=rope.seed_of("x:0"))
        b = rope.solve([[0, 0, 1], [0, 0, 0]], slack=0.2, seed=rope.seed_of("x:0"))
        c = rope.solve([[0, 0, 1], [0, 0, 0]], slack=0.2, seed=rope.seed_of("y:0"))
        self.assertTrue(np.array_equal(a.points, b.points))
        self.assertFalse(np.allclose(a.points, c.points))
        self.assertGreater(np.linalg.norm(a.points[:, :2], axis=1).max(), 0.03)   # it bows out

    def test_mid_anchor_holds(self):
        r = rope.solve([[0, 0, 1], [0.5, 0, 1.2], [1, 0, 1]], slack=0.1, pin="all")
        np.testing.assert_allclose(r.points[r.anchor_nodes[1]], [0.5, 0, 1.2])
        self.assertTrue(r.pinned[r.anchor_nodes[1]])

    def test_free_guide_lets_go(self):
        r = rope.solve([[0, 0, 1], [0.5, 0, 1.2], [1, 0, 1]], slack=0.1, pin="ends")
        self.assertFalse(r.pinned[r.anchor_nodes[1]])
        self.assertLess(r.points[:, 2].max(), 1.0 + 1e-6)      # nothing holds it up any more

    def test_stiffness_rounds_a_held_point(self):
        def turn_at_anchor(stiffness):
            r = rope.solve([[0, 0, 1], [0.5, 0, 1.1], [1, 0, 1]], slack=0.1, stiffness=stiffness, spacing=0.025)
            d = np.diff(r.points, axis=0)
            d /= np.linalg.norm(d, axis=1)[:, None]
            a = r.anchor_nodes[1]
            return math.degrees(math.acos(np.clip(d[a - 1] @ d[a], -1, 1)))
        limp, stiff = turn_at_anchor(0.0), turn_at_anchor(1.0)
        self.assertGreater(limp, 60)                     # a limp cord hangs off a hook in a V
        self.assertLess(stiff, 15)                       # a stiff belt rounds over it

    def test_slack_sets_the_sag(self):
        tight = rope.solve([[0, 0, 1], [1, 0, 1]], slack=0.02)
        loose = rope.solve([[0, 0, 1], [1, 0, 1]], slack=0.15)
        self.assertLess(loose.points[:, 2].min(), tight.points[:, 2].min() - 0.1)

    def test_drapes_over_a_sphere(self):
        c, R, r = np.array([0.5, 0, 0.5]), 0.3, 0.02
        hang = rope.solve([[0, 0, 0.75], [1, 0, 0.75]], slack=0.15, collide=rope.sphere_collider(c, R), radius=r)
        d = np.linalg.norm(hang.points - c, axis=1)
        self.assertGreater(d.min(), R + r - 2e-3)                 # nothing inside the sphere
        self.assertTrue(hang.contact.any())
        on = hang.contact
        out = (hang.points[on] - c) / d[on, None]
        np.testing.assert_allclose(hang.normal[on] @ np.eye(3), hang.normal[on])
        # the ribbon's face turns to the surface where it lies on it
        self.assertGreater(((hang.normal[on] * out).sum(1)).min(), 0.8)
        # bent over it (convex side up) at the sphere's curvature, curling back where it leaves
        self.assertAlmostEqual(np.median(hang.bend[on]), -1 / (R + r), delta=0.1 / (R + r))

    def test_lies_on_the_ground(self):
        r = rope.solve([[0, 0, 0.3], [1, 0, 0.3]], slack=0.6, collide=rope.plane_collider(0.0), radius=0.01)
        self.assertGreater(r.points[:, 2].min(), 0.01 - 1e-3)
        self.assertGreater(r.contact.sum(), 5)

    def test_twist_turns_the_ribbon(self):
        flat = rope.solve([[0, 0, 1], [1, 0, 1]], slack=0.01, stiffness=1.0)
        turned = rope.solve([[0, 0, 1], [1, 0, 1]], slack=0.01, stiffness=1.0, twist=0.5)
        self.assertGreater(flat.normal[-1] @ turned.normal[-1] * -1, 0.9)   # half a turn: face flipped

    def test_sample_walks_the_rope(self):
        r = rope.solve([[0, 0, 1], [0.4, 0.3, 1.1], [1, 0, 0.8]], slack=0.06, pin="ends")
        s = np.arange(0.03, r.length, 0.06)
        p, t, n, w = r.sample(s)
        steps = np.linalg.norm(np.diff(p, axis=0), axis=1)
        self.assertTrue(np.all(steps > 0.05) and np.all(steps < 0.061))
        self.assertLess(abs((t * n).sum(1)).max(), 1e-6)
        np.testing.assert_allclose(np.cross(n, t), w, atol=1e-6)

    def test_smooth_passes_through_the_nodes(self):
        r = rope.solve([[0, 0, 1], [0.5, 0.2, 1], [1, 0, 1]], slack=0.05, spacing=0.05)
        sm = r.smooth(4)
        self.assertEqual(len(sm), (len(r.points) - 1) * 4 + 1)
        np.testing.assert_allclose(sm[::4], r.points, atol=1e-9)

    def test_rejects_a_single_point(self):
        with self.assertRaises(ValueError):
            rope.solve([[0, 0, 0]])


if __name__ == "__main__":
    unittest.main()
