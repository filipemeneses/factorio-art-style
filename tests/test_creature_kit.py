import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import creature_kit as ck  # noqa: E402
import ingame_creatures as ic  # noqa: E402


class SpecTests(unittest.TestCase):
    def test_power(self):
        self.assertEqual(ck.parse_power("300kW"), 300e3)
        self.assertEqual(ck.parse_power("1.2MW"), 1.2e6)
        self.assertEqual(ck.parse_power(" 5 W "), 5.0)
        self.assertEqual(ck.parse_power(250000), 250000.0)
        with self.assertRaises(SystemExit):
            ck.parse_power("lots")

    def test_example_spec_loads(self):
        spec = ck.load_spec(Path(__file__).resolve().parents[1] / "examples" / "arc-mite" / "arc_mite.yaml")
        self.assertEqual(spec["name"], "arc-mite")
        drains = [t["drain_w"] for t in spec["tiers"]]
        self.assertEqual(drains, sorted(drains))             # bigger tiers drain more
        self.assertTrue(all(250e3 <= d <= 5e6 for d in drains))
        self.assertTrue((ck.BEHAVIORS / f"{spec['behavior']['type']}.lua").exists())

    def test_mesh_files_resolve_beside_the_spec(self):
        spec = ck.load_spec(Path(__file__).resolve().parents[1] / "examples" / "arc-mite" / "arc_mite.yaml")
        self.assertEqual(spec["nest"]["form"], "brood")
        self.assertTrue(Path(spec["body"]["mesh"]["file"]).is_file())
        with tempfile.TemporaryDirectory() as tmp:
            example = Path(tmp) / "mesh.yaml"
            example.write_text("tiers: []\nbody: {mesh: {file: shell.ply}}\nnest: {mesh: {file: mound.ply}}\n")
            spec = ck.load_spec(example)
            for part in ("body", "nest"):
                self.assertEqual(Path(spec[part]["mesh"]["file"]).parent, example.parent.resolve())


class LuaTests(unittest.TestCase):
    def test_serializer(self):
        out = ck.lua({"a": 1, "b": [1.5, "x"], "c": {"d": True}, "small-pole": None})
        self.assertIn("a = 1", out)
        self.assertIn('b = { 1.5, "x" }', out)
        self.assertIn("d = true", out)
        self.assertIn('["small-pole"] = nil', out)

    def test_behaviour_has_no_lua53_syntax(self):
        # Factorio runs Lua 5.2: no integer division or bit operators
        for path in ck.BEHAVIORS.glob("*.lua"):
            for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                code = line.split("--")[0]
                self.assertNotIn("//", code, f"{path.name}:{n}")
                self.assertNotRegex(code, r"[^<>~=]~[^=]", f"{path.name}:{n}")


class SheetTests(unittest.TestCase):
    def test_frames_across_files(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d) / "x-run-main"
            (Path(d) / "x-run-main.lua").write_text(
                'return { width = 4, height = 3, shift = util.by_pixel(1.5, -2), line_length = 2,\n'
                '  lines_per_file = 2, filenames = { "-1.png", "-2.png" } }', encoding="utf-8")
            for k in (1, 2):
                arr = np.zeros((6, 8, 4), np.uint8)
                arr[..., 0] = k * 100              # file
                arr[3:, :, 1] = 200                # second row
                arr[:, 4:, 2] = 50                 # second column
                arr[..., 3] = 255
                Image.fromarray(arr, "RGBA").save(Path(d) / f"x-run-main-{k}.png")
            sheet = ck.Sheet(base)
            self.assertEqual(sheet.meta["shift"], (1.5, -2.0))
            # frame 7: row 3 (file 2, its second row), column 2
            f = sheet.frame(7)
            self.assertEqual(f.shape, (3, 4, 4))
            self.assertAlmostEqual(float(f[0, 0, 0]), 200 / 255, places=3)
            self.assertAlmostEqual(float(f[0, 0, 1]), 200 / 255, places=3)
            self.assertAlmostEqual(float(f[0, 0, 2]), 50 / 255, places=3)


class JudgeTests(unittest.TestCase):
    def spec(self):
        return {"tiers": [{"name": "small-x", "drain_w": 300e3}]}

    def test_all_pass(self):
        layout = {
            "erupt": True,
            "checks": {
                "latched": {"latched": 2, "walking": 0, "hatched": 1, "network_a": 1, "network_b": 2},
                "drain": {"drain_w": 600e3, "flow": {"small-x": 600e3 / 60}},
                "fed": {"splits": 1, "nests_laid": 0},
                "cut": {"fled": 2, "poles": []},
                "refuge": {"poles": [{"y": -26, "mites": 2}]},
                "turret": {"corpses_before": 0, "corpses_after": 2, "turret_kills": 2},
            }}
        rows = ic.judge(layout, self.spec())
        self.assertTrue(all(ok for _, ok, _ in rows), rows)

    def test_walking_casualties_do_not_prove_latched_mites_are_targetable(self):
        layout = {"checks": {"turret": {"corpses_before": 0, "corpses_after": 2}}}
        rows = {n: ok for n, ok, _ in ic.judge(layout, self.spec())}
        self.assertFalse(rows["turrets shoot latched mites"])

    def test_still_latched_after_cut_fails(self):
        layout = {"checks": {"cut": {"fled": 1, "poles": [{"y": 1, "mites": 2}]}}}
        rows = dict((n, ok) for n, ok, _ in ic.judge(layout, self.spec()))
        self.assertFalse(rows["they let go when the power is cut"])
        self.assertFalse(rows["the network pays for the drain"])


try:
    import trimesh
    import creature_mesh as cm  # noqa: E402
except ImportError:            # the mesh tools are optional (requirements-mesh.txt)
    cm = None


@unittest.skipIf(cm is None, "needs requirements-mesh.txt")
class ShellTests(unittest.TestCase):
    def test_shell_drops_legs_and_cuts_a_floor(self):
        """A bug-like test mesh in glTF axes (y up, head +x): a domed body with six thin legs
        reaching the ground. The shell keeps the body, loses the legs, gets a flat floor."""
        body = trimesh.creation.icosphere(subdivisions=4, radius=1.0)
        body.apply_scale([0.7, 0.3, 0.45])
        body.apply_translation([0.0, 0.25, 0.0])
        parts = [body]
        for x in (-0.4, 0.0, 0.4):
            for side in (-1, 1):
                leg = trimesh.creation.cylinder(radius=0.025, segment=[[x, 0.2, side * 0.35], [x, -0.2, side * 0.8]])
                parts.append(leg)
        src = trimesh.util.concatenate(parts)
        with tempfile.TemporaryDirectory() as d:
            gen, out = Path(d) / "bug.glb", Path(d) / "shell.ply"
            src.export(gen)
            cm.main(["shell", str(gen), str(out), "--pitch", "0.01", "--faces", "8000"])
            m = trimesh.load(out, process=False)
        ext = m.extents
        self.assertAlmostEqual(ext[1], 1.4, delta=0.06)         # length: the body, head toward +y
        self.assertLess(ext[0], 0.98)                           # width: legs gone (they reach 1.6)
        self.assertLess(ext[2], 0.62)                           # height: dome over a cut floor
        self.assertAlmostEqual(m.bounds[0][2], 0.0, delta=1e-6)  # floor at z = 0
        down = (m.face_normals[:, 2] < -0.95) & (m.triangles_center[:, 2] < 0.01)
        self.assertGreater(m.area_faces[down].sum(), 0.2)       # a real flat belly
        self.assertLess(len(m.faces), 8000 * 1.05)              # decimated to the budget

    def test_shell_facing_the_viewer_loses_its_hair(self):
        """Generated from a front or 3/4 view, the head points at the image's viewer (+z) and
        the back carries thin stubs of hair: --head +z turns it to +y, --despike strips the
        stubs the margin kept, --relief deepens a groove and adds no height."""
        src = trimesh.creation.icosphere(subdivisions=6, radius=1.0)
        src.apply_scale([0.45, 0.3, 0.7])                      # long along z: head at the viewer
        src.apply_translation([0.0, 0.25, 0.0])
        v = src.vertices.copy()
        for x in (-0.2, 0.0, 0.2):                             # stubs grown out of the back, one piece
            for z in (-0.3, 0.0, 0.3):
                near = (np.hypot(v[:, 0] - x, v[:, 2] - z) < 0.02) & (v[:, 1] > 0.3)
                v[near, 1] += 0.12
        src = trimesh.Trimesh(v, src.faces)
        with tempfile.TemporaryDirectory() as d:
            gen = Path(d) / "bug.glb"
            src.export(gen)
            out = {}
            for name, extra in (("hairy", []), ("clean", ["--despike", "0.03", "--relief", "2"])):
                path = Path(d) / f"{name}.ply"
                cm.main(["shell", str(gen), str(path), "--head", "+z", "--pitch", "0.01", "--faces", "8000",
                         "--margin", "0.15"] + extra)
                out[name] = trimesh.load(path, process=False)
        hairy, clean = out["hairy"], out["clean"]
        self.assertAlmostEqual(clean.extents[1], 1.4, delta=0.08)   # the body's length on +y
        self.assertLess(clean.extents[0], 1.0)
        self.assertGreater(hairy.extents[2], 0.49)                  # the margin kept the stubs
        self.assertLess(clean.extents[2], 0.46)                     # despiked: about the dome alone


if __name__ == "__main__":
    unittest.main()
