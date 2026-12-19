"""tools/blueprint.py on a synthetic drawing of a known shape: a 12 x 8 x 4 m box with a tank
lying on it (a cylinder along x, 10 m long, radius 2.5 m). Its three views are line art drawn here
at 20 px a metre, with dimension lines, a label and a gap in the outline, as a measured drawing
has. A visual hull of this shape is exact: 384 m3 of box and 196.3 m3 of tank."""
import io
import json
import math
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import numpy as np
import yaml
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import blueprint as bp  # noqa: E402

try:
    import trimesh  # noqa: F401
    import skimage  # noqa: F401
    import creature_mesh  # noqa: F401
except ImportError:            # the mesh tools are optional (requirements-mesh.txt)
    trimesh = None

needs_mesh = unittest.skipIf(trimesh is None, "needs requirements-mesh.txt")

PX = 20.0                                            # px a metre the fixture is drawn at
BOX = (12.0, 8.0, 4.0)
TANK_LEN, TANK_R, TANK_Z = 10.0, 2.5, 6.5
VOLUME = BOX[0] * BOX[1] * BOX[2] + math.pi * TANK_R ** 2 * TANK_LEN


def inside(view, u, v):
    """The shape's silhouette in a view, at (u, v) metres: front x, z; side y, z; top x, y."""
    if view == "front":
        return ((abs(u) <= 6) & (v >= 0) & (v <= 4)) | ((abs(u) <= 5) & (v >= 4) & (v <= 9))
    if view == "side":
        return ((abs(u) <= 4) & (v >= 0) & (v <= 4)) | (u ** 2 + (v - TANK_Z) ** 2 <= TANK_R ** 2)
    return (abs(u) <= 6) & (abs(v) <= 4)


SPAN = {"front": ((-9, 9), (-4, 12)), "side": ((-7, 7), (-4, 12)), "top": ((-9, 9), (-7, 7))}


def drawing(view, px=PX, gap=True, ink=0, paper=255):
    """Line art of a view, drawn as drafting does: the outline and the box-tank seam heavy (3 px),
    a dimension line under it tied to the corners by extension lines (hairlines, 1 px), a label
    and a 3 px gap in the outline."""
    from scipy import ndimage
    (u0, u1), (v0, v1) = SPAN[view]
    w, h = int((u1 - u0) * px), int((v1 - v0) * px)
    uu = u0 + (np.arange(w) + 0.5) / px
    vv = v1 - (np.arange(h) + 0.5) / px
    m = inside(view, uu[None, :], vv[:, None])
    line = m & (ndimage.distance_transform_edt(m) <= 3)
    if gap:                                            # a break in the outline, as a scan has
        ys, xs = np.nonzero(line)
        top = ys.min()
        cols = xs[ys == top]
        c = int(np.median(cols))
        line[top:top + 3, c:c + 3] = False
    im = Image.new("L", (w, h), paper)
    a = np.asarray(im).copy()
    a[line] = ink
    im = Image.fromarray(a)
    d = ImageDraw.Draw(im)

    def p(u, v):
        return ((u - u0) * px, (v1 - v) * px)

    def box(a, b, **kw):
        (xa, ya), (xb, yb) = p(*a), p(*b)
        d.rectangle([min(xa, xb), min(ya, yb), max(xa, xb), max(ya, yb)], **kw)
    if view != "top":
        d.line([p(-4 if view == "side" else -6, 4), p(4 if view == "side" else 6, 4)], fill=ink, width=3)  # the seam
        x = 4 if view == "side" else 6
        d.line([p(-x, -0.2), p(-x, -2)], fill=ink, width=1)      # extension lines
        d.line([p(x, -0.2), p(x, -2)], fill=ink, width=1)
        d.line([p(-x, -1.6), p(x, -1.6)], fill=ink, width=1)     # the dimension line
        box((-0.8, -2.2), (0.8, -3.2), fill=ink)      # its label
    else:
        box((-5, 2.5), (5, -2.5), outline=ink, width=3)   # the tank in plan
        d.line([p(-6, -5.5), p(6, -5.5)], fill=ink, width=1)
        box((6.8, -6.2), (8.6, -5.4), fill=ink)
    return im


def write_study(folder, views=None, kind="building", side_px=PX, side_scale=None):
    folder = Path(folder)
    (folder / "drawings").mkdir(parents=True, exist_ok=True)
    drawing("front").save(folder / "drawings" / "front.png")
    drawing("side", px=side_px).save(folder / "drawings" / "side.png")
    drawing("top").save(folder / "drawings" / "top.png")
    cfg = {"name": "boxtank", "kind": kind, "views": views or {
        "front": {"image": "drawings/front.png", "scale": "200 px = 10 m"},
        "side": {"image": "drawings/side.png", "scale": side_scale or "200 px = 10 m"},
        "top": {"image": "drawings/top.png", "width": "12 m"},
    }}
    path = folder / "boxtank.yaml"
    path.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    return path


class Lengths(unittest.TestCase):
    def test_units(self):
        self.assertAlmostEqual(bp.parse_length("4.5 m"), 4.5)
        self.assertAlmostEqual(bp.parse_length(20), 20.0)
        self.assertAlmostEqual(bp.parse_length("12 ft 6 in"), 3.81)
        self.assertAlmostEqual(bp.parse_length("12'-6\""), 3.81)
        self.assertAlmostEqual(bp.parse_length("30 feet"), 9.144)
        self.assertAlmostEqual(bp.parse_length("850 mm"), 0.85)
        for bad in ("twelve feet", "12 ft 6", "4 m tall"):
            with self.assertRaises(ValueError):
                bp.parse_length(bad)

    def test_scale_bar(self):
        self.assertAlmostEqual(bp.parse_scale("412 px = 20 ft"), 412 / 6.096)
        self.assertAlmostEqual(bp.parse_scale("200px=10m"), 20.0)
        with self.assertRaisesRegex(ValueError, "resolution"):
            bp.parse_scale("1:100")
        with self.assertRaises(ValueError):
            bp.parse_scale("20 ft")


class Silhouettes(unittest.TestCase):
    def test_line_art_fills_and_drops_the_dimensions(self):
        im = drawing("front")
        self.assertTrue(bp.line_art(im))
        mask, how = bp.silhouette_lines(np.asarray(im))
        self.assertFalse(how["inverted"])
        self.assertTrue(how["hairlines"].startswith("dropped"), how)
        (u0, u1), (v0, v1) = SPAN["front"]
        uu = u0 + (np.arange(im.width) + 0.5) / PX
        vv = v1 - (np.arange(im.height) + 0.5) / PX
        truth = inside("front", uu[None, :], vv[:, None])
        iou = (mask & truth).sum() / (mask | truth).sum()
        self.assertGreater(iou, 0.97, how)
        ys, xs = np.nonzero(mask)                     # no dimension line or label below the box
        self.assertGreaterEqual(vv[ys.max()], -0.15)

    def test_white_on_blue(self):
        im = drawing("side", ink=240, paper=60)
        mask, how = bp.silhouette_lines(np.asarray(im))
        self.assertTrue(how["inverted"])
        area = mask.sum() / PX ** 2
        self.assertAlmostEqual(area, 8 * 4 + math.pi * TANK_R ** 2, delta=2.0)

    def test_photo_is_not_line_art(self):
        rng = np.random.default_rng(1)
        a = np.clip(rng.normal(128, 50, (120, 160, 3)), 0, 255).astype(np.uint8)
        self.assertFalse(bp.line_art(Image.fromarray(a)))


@needs_mesh
class Study(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_calibration_and_alignment(self):
        s = bp.Study(write_study(self.dir))
        self.assertAlmostEqual(s.views["front"].px_per_m, 20.0)
        self.assertAlmostEqual(s.views["top"].px_per_m, 20.0, delta=0.3)     # from the known width
        for axis, size in zip("xyz", (12, 8, 9)):
            self.assertAlmostEqual(s.extent[axis], size, delta=0.15)
        for axis, seen, apart in s.pairs:
            self.assertLess(apart, 0.02, (axis, seen))
        self.assertFalse(any("WARNING" in line for line in bp.mismatch_lines(s)))

    def test_mismatch_is_reported(self):
        s = bp.Study(write_study(self.dir, side_px=21.0))          # side drawn 5 % bigger than its bar says
        apart = {axis: a for axis, _, a in s.pairs}
        self.assertAlmostEqual(apart["z"], 0.05, delta=0.012)
        self.assertAlmostEqual(apart["y"], 0.05, delta=0.012)
        self.assertLess(apart["x"], 0.02)
        lines = bp.mismatch_lines(s)
        self.assertTrue(any(line.lstrip().startswith("height") and "WARNING" in line for line in lines), lines)

    def test_known_dimension_must_show_in_the_view(self):
        path = write_study(self.dir, views={
            "front": {"image": "drawings/front.png", "depth": "8 m"},
            "side": {"image": "drawings/side.png", "scale": "200 px = 10 m"}})
        with self.assertRaisesRegex(ValueError, "does not show"):
            bp.Study(path)

    def test_hull_bounds_and_volume(self):
        s = bp.Study(write_study(self.dir))
        occ, pitch, lo = bp.carve(s, res=96)
        self.assertAlmostEqual(float(occ.sum()) * pitch ** 3 / VOLUME, 1.0, delta=0.04)
        m = bp.hull_mesh(occ, pitch, lo)
        self.assertTrue(m.is_watertight)
        (x0, y0, z0), (x1, y1, z1) = m.bounds
        for got, want in ((x1 - x0, 12), (y1 - y0, 8), (z1 - z0, 9)):
            self.assertAlmostEqual(got, want, delta=0.25)
        self.assertAlmostEqual(z0, 0.0, delta=0.1)
        self.assertAlmostEqual((x0 + x1) / 2, 0.0, delta=0.15)
        self.assertAlmostEqual(m.volume / VOLUME, 1.0, delta=0.04)

    def test_two_views_carve_the_same_box(self):
        path = write_study(self.dir, views={
            "front": {"image": "drawings/front.png", "scale": "200 px = 10 m"},
            "side": {"image": "drawings/side.png", "height": "9 m"}})
        s = bp.Study(path)
        occ, pitch, lo = bp.carve(s, res=96)
        self.assertAlmostEqual(float(occ.sum()) * pitch ** 3 / VOLUME, 1.0, delta=0.05)

    def test_masses(self):
        s = bp.Study(write_study(self.dir))
        occ, pitch, lo = bp.carve(s, res=96)
        found = bp.masses(occ, pitch, lo)
        base = found[0]
        self.assertEqual(base["z"][0], 0.0)
        self.assertAlmostEqual(base["z"][1], 4.0, delta=0.3)
        self.assertAlmostEqual(base["x"][1] - base["x"][0], 12, delta=0.3)
        self.assertAlmostEqual(base["y"][1] - base["y"][0], 8, delta=0.3)
        self.assertGreater(base["fill"], 0.95)
        tank = [m for m in found if m["z"][0] >= 3.9]
        self.assertTrue(tank)
        self.assertTrue(all(abs(m["x"][1] - m["x"][0] - 10) < 0.3 for m in tank))
        self.assertLessEqual(len(found), 7)

    def test_make_writes_everything_and_compares(self):
        s = bp.Study(write_study(self.dir))
        saved = bp.make(s, res=96)
        self.assertTrue((self.dir / "meshes" / "boxtank-hull.glb").is_file())
        for f in ("boxtank-proportions.json", "boxtank-proportions.png", "boxtank-hull-vs-blueprint.png"):
            self.assertTrue((self.dir / "build" / f).is_file(), f)
        nums = saved["hull_vs_drawings"]
        for name, v in nums["views"].items():
            self.assertGreater(v["overlap"], 0.93, name)
        for axis, d in nums["proportions"].items():
            self.assertLess(abs(d), 0.03, axis)
        self.assertAlmostEqual(saved["ratios"]["height/width"], 0.75, delta=0.02)
        self.assertTrue(saved["spec_lines"][0].startswith("- {id: hull, type: mesh, file: meshes/boxtank-hull.glb"))
        out = io.StringIO()
        with redirect_stdout(out):
            print("\n".join(bp.report(s, saved, self.dir)))
        self.assertIn("hull vs drawings", out.getvalue())
        # the written GLB comes back in kit axes at the same size
        m = bp.load_mesh(self.dir / "meshes" / "boxtank-hull.glb")
        ext = m.bounds[1] - m.bounds[0]
        self.assertTrue(np.allclose(ext, [12, 8, 9], atol=0.3), ext)

    def test_spec_lines_keep_true_depth(self):
        s = bp.Study(write_study(self.dir))
        occ, pitch, lo = bp.carve(s, res=64)
        found = bp.masses(occ, pitch, lo)
        comp = bp.compression(s.extent, "building", None, tiles=3)
        lines = bp.spec_lines(s, found, comp, "meshes/boxtank-hull.glb")
        hull = yaml.safe_load(lines[0])[0]
        w, d, h = hull["size"]
        self.assertAlmostEqual(d / w, s.extent["y"] / s.extent["x"], places=2)    # never stretched
        depth = comp["tiles"][1]
        front_on_edge = d / 2 - depth / 2                                          # model y of its centre
        self.assertAlmostEqual(hull["at"][1], bp.tile_n(front_on_edge, depth), places=2)
        tank = yaml.safe_load(lines[2])[0]
        self.assertEqual((tank["type"], tank["axis"]), ("cylinder", "x"))
        self.assertAlmostEqual(tank["radius"], TANK_R * comp["k"], delta=0.05)
        car = bp.spec_lines(s, found, bp.compression(s.extent, "vehicle"), "meshes/x.glb")
        self.assertIn("orient: [0, 0, 180]", car[0])

    def test_kit_view_turns_vehicles_and_drops_ground_cover(self):
        V = np.array([[1.0, 2.0, 0.5], [1.5, 2.0, 0.5], [1.0, 2.5, 1.0], [0, 0, 0], [1, 0, 0.01], [0, 1, 0.0]])
        F = np.array([[0, 1, 2], [3, 4, 5]])
        V2, F2 = bp.kit_view(V, F, {"kind": "vehicle"})
        self.assertEqual(len(F2), 1)
        self.assertTrue(np.allclose(V2[0], [-1.0, -2.0, 0.5]))
        V3, _ = bp.kit_view(V, F, {"kind": "building", "layout": "tiles", "tiles": [3, 3]})
        self.assertTrue(np.allclose(V3, V))                                        # measured as built

    def test_ground_and_convex(self):
        a = np.asarray(drawing("front")).copy()
        h = a.shape[0]
        ground = int((SPAN["front"][1][1] - 1.0) * PX)       # a cut 1 m above the box's foot
        Image.fromarray(a).save(self.dir / "front.png")
        ring = Image.new("L", (300, 300), 255)               # a plan whose wall ring a door breaks
        d = ImageDraw.Draw(ring)
        d.ellipse([50, 50, 250, 250], outline=0, width=14)
        d.rectangle([235, 130, 300, 170], fill=255)
        ring.save(self.dir / "top.png")
        cfg = {"name": "cut", "views": {
            "front": {"image": "front.png", "scale": "20 px = 1 m", "ground": ground, "crop": [0, 0, a.shape[1], h]},
            "top": {"image": "top.png", "scale": "20 px = 1 m", "convex": True}}}
        (self.dir / "cut.yaml").write_text(yaml.safe_dump(cfg), encoding="utf-8")
        s = bp.Study(self.dir / "cut.yaml")
        self.assertAlmostEqual(s.views["front"].extent()["z"], 8.0, delta=0.15)
        top = s.views["top"]
        self.assertGreater(top.mask.sum(), 0.95 * math.pi * 100 ** 2)
        self.assertTrue(top.how["convex"])

    def dome(self, revolve=False):
        """A drum of radius 3 m and 3 m high under a half-ellipse dome 1.5 m high, as alpha
        silhouettes: the front elevation and the round plan."""
        px = 20
        def save(name, inside, w, h):
            uu = (np.arange(w) + 0.5) / px - w / px / 2
            vv = h / px - (np.arange(h) + 0.5) / px - 0.5
            m = inside(uu[None, :], vv[:, None])
            a = np.zeros((h, w, 4), np.uint8)
            a[m] = (90, 90, 90, 255)
            Image.fromarray(a, "RGBA").save(self.dir / name)
        save("front.png", lambda u, v: (v >= 0) & ((v <= 3) & (abs(u) <= 3) | ((u / 3) ** 2 + ((v - 3) / 1.5) ** 2 <= 1)), 160, 120)
        save("top.png", lambda u, v: u ** 2 + (v - 3.5) ** 2 <= 9, 160, 160)
        cfg = {"name": "dome", "views": {"front": {"image": "front.png", "px_per_m": px},
                                         "top": {"image": "top.png", "px_per_m": px}}}
        if revolve:
            cfg["revolve"] = True
        (self.dir / "dome.yaml").write_text(yaml.safe_dump(cfg), encoding="utf-8")
        return bp.Study(self.dir / "dome.yaml")

    def test_revolve_rounds_a_dome(self):
        exact = math.pi * 9 * 3 + 2 / 3 * math.pi * 9 * 1.5
        vault = bp.carve(self.dome(), res=96)
        round_ = bp.carve(self.dome(revolve=True), res=96)
        vol = [float(o.sum()) * p ** 3 for o, p, _ in (vault, round_)]
        self.assertGreater(vol[0] / exact, 1.04)                # the cross vault
        self.assertAlmostEqual(vol[1] / exact, 1.0, delta=0.03)

    def test_lathe_turns_the_profile(self):
        z, r = bp.profile(self.dome())
        self.assertAlmostEqual(float(np.interp(1.5, z, r)), 3.0, delta=0.08)
        self.assertAlmostEqual(float(np.interp(3.75, z, r)), 3 * math.sqrt(0.75), delta=0.08)
        crown = bp.lathe(z, r, 3.0)                        # the dome alone, its floor at 0
        self.assertTrue(crown.is_watertight)
        self.assertAlmostEqual(crown.extents[2], 1.5, delta=0.08)
        self.assertAlmostEqual(crown.extents[0], 6.0, delta=0.15)
        self.assertAlmostEqual(crown.volume / (2 / 3 * math.pi * 9 * 1.5), 1.0, delta=0.05)
        whole = bp.lathe(z, r)
        exact = math.pi * 9 * 3 + 2 / 3 * math.pi * 9 * 1.5
        self.assertAlmostEqual(whole.volume / exact, 1.0, delta=0.04)
        tall = bp.lathe(z, r, 3.0, stretch=1.5)            # raised for the game's view
        self.assertAlmostEqual(tall.extents[2], 1.5 * crown.extents[2], delta=0.01)
        self.assertAlmostEqual(tall.extents[0], crown.extents[0], delta=0.01)
        with self.assertRaises(ValueError):
            bp.lathe(z, r, 5.0, 6.0)                       # above the drawing

    def test_a_changed_model_scores_lower(self):
        s = bp.Study(write_study(self.dir))
        occ, pitch, lo = bp.carve(s, res=64)
        m = bp.hull_mesh(occ, pitch, lo)
        tall = m.vertices * [0.1, 0.1, 0.13]          # compressed, and 30 % taller
        nums, _ = bp.compare(s, tall, m.faces)
        self.assertGreater(nums["proportions"]["height"], 0.15)
        self.assertLess(nums["views"]["front"]["overlap"], 0.85)
        self.assertIn("height", bp.describe(nums))


class Compression(unittest.TestCase):
    SIZES = {"entities": [
        {"name": "oil-refinery", "kind": "building", "tiles": [5, 5], "height": 3.0},
        {"name": "foundry", "kind": "building", "tiles": [5, 5], "height": 3.5},
        {"name": "assembling-machine-2", "kind": "building", "tiles": [3, 3], "height": 1.6},
        {"name": "tank", "kind": "vehicle", "length": 3.4, "width": 2.6, "height": 1.4},
        {"name": "car", "kind": "vehicle", "length": 2.6, "width": 1.6, "height": 1.0}]}

    def test_a_plant_comes_to_five_tiles(self):
        c = bp.compression({"x": 40.0, "y": 32.0, "z": 18.0}, "building", self.SIZES)
        self.assertEqual(c["tiles"], [5, 4])
        self.assertAlmostEqual(c["size"]["height"], 18 * 5 / 40, places=3)
        self.assertAlmostEqual(c["size"]["depth"] / c["size"]["width"], 32 / 40, places=3)
        self.assertEqual({p["name"] for p in c["peers"]}, {"oil-refinery", "foundry"})
        self.assertEqual(c["height_vs_peers"], "lower than all of them")

    def test_tiles_override_and_vehicle_length(self):
        c = bp.compression({"x": 40.0, "y": 40.0, "z": 10.0}, "building", None, tiles=7)
        self.assertEqual(c["tiles"], [7, 7])
        v = bp.compression({"x": 1.8, "y": 4.5, "z": 1.5}, "vehicle", self.SIZES)     # a car
        self.assertAlmostEqual(v["size"]["depth"], round(bp.SIZE_RULE["vehicle"][0] * math.sqrt(4.5), 1), places=3)
        self.assertNotIn("tiles", v)
        self.assertEqual(v["peers"][0]["name"], "car")

    def test_tile_layout_inverse(self):
        # compiler.depth_y: y = sqrt2 n + (sqrt2 - 1) / 2 D
        for n, D in ((0.0, 5.0), (2.5, 5.0), (-1.2, 3.0)):
            y = math.sqrt(2) * n + (math.sqrt(2) - 1) / 2 * D
            self.assertAlmostEqual(bp.tile_n(y, D), n)


class KitWiring(unittest.TestCase):
    def test_kit_dispatches_blueprint(self):
        import kit
        with tempfile.TemporaryDirectory() as tmp:
            out = io.StringIO()
            with redirect_stdout(out):
                kit.main(["blueprint", "init", str(Path(tmp) / "study.yaml")])
            cfg = yaml.safe_load((Path(tmp) / "study.yaml").read_text(encoding="utf-8"))
            self.assertEqual(set(cfg["views"]), {"front", "side", "top"})
            self.assertTrue((Path(tmp) / "drawings").is_dir())

    def test_blueprint_key(self):
        self.assertEqual(bp.blueprint_ref({"blueprint": "s.yaml"}), ("s.yaml", []))
        self.assertEqual(bp.blueprint_ref({"blueprint": {"file": "s.yaml", "skip": ["stack", "fire"]}}),
                         ("s.yaml", ["stack", "fire"]))
        self.assertEqual(bp.blueprint_ref({"blueprint": {"file": "s.yaml", "skip": "stack"}}), ("s.yaml", ["stack"]))
        self.assertEqual(bp.blueprint_ref({}), (None, []))

    def test_vanilla_sizes_table(self):
        sizes = bp.load_sizes()
        if sizes is None:
            self.skipTest("docs/vanilla-sizes.json not measured")
        kinds = {r["kind"] for r in sizes["entities"]}
        self.assertEqual(kinds, {"building", "turret", "vehicle"})
        refinery = next(r for r in sizes["entities"] if r["name"] == "oil-refinery")
        self.assertEqual(refinery["tiles"], [5, 5])
        self.assertTrue(json.dumps(sizes))


if __name__ == "__main__":
    unittest.main()
