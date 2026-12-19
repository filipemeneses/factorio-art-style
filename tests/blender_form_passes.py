"""blender -b --factory-startup --python-exit-code 1 -P tests/blender_form_passes.py

Main layers write their form passes (normal, AO, height, object number) beside every frame,
the image stays as it renders without them, and the scene is put back afterwards: no compositor,
the view layer's passes, the world's AO distance and every object's pass index as they were."""
import json
import shutil
import sys
import tempfile
from pathlib import Path

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "blender"))
import factorio_rig
from fakit import compiler

spec = dict(name="test-form-passes", kind="building", tiles=[3, 3], layout="tiles", loop=4, mask=False,
            parts=[dict(id="deck", type="plinth", height=0.2),
                   dict(id="block", type="housing", on="deck.top", size=[1.2, 0.9, 1.0])])
scene = compiler.Compiler(spec)
configs, report = scene.run(factorio_rig)
assert not [x for x in report["issues"] if x["level"] == "error"], report["issues"]
sc = bpy.context.scene
vl = bpy.context.view_layer
before = {o.name: o.pass_index for o in sc.objects}
ao_distance = sc.world.light_settings.distance if sc.world else None

base = dict(configs[""], samples=8, supersample=2)
with_passes, without = tempfile.mkdtemp(prefix="passes-"), tempfile.mkdtemp(prefix="no-passes-")
factorio_rig.render_entity(base, with_passes, only=["base"])
assert sc.compositing_node_group is None, "the pass compositor stayed on the scene"
assert not any(g.name.startswith("FA_FormPasses") for g in bpy.data.node_groups)
assert not vl.use_pass_normal and not vl.use_pass_object_index and not vl.use_pass_ambient_occlusion
assert {o.name: o.pass_index for o in sc.objects} == before, "pass indices were not put back"
assert sc.world.light_settings.distance == ao_distance or ao_distance is None
factorio_rig.render_entity(dict(base, passes=False), without, only=["base"])

man = json.loads((Path(with_passes) / "manifest.json").read_text())
meta = man["form_passes"]
assert meta["names"] == ["normal", "ao", "height", "id"] and len(meta["camera_axes"]) == 3
layer = next(l for l in man["layers"] if l["name"] == "base")
assert layer["passes_path"] == "base__passes", layer
folder = Path(with_passes) / "base__passes" / "0"
assert sorted(p.name for p in folder.iterdir()) == ["0000_ao.png", "0000_height.png", "0000_id.png",
                                                     "0000_normal.png"], sorted(folder.iterdir())
assert json.loads((Path(without) / "manifest.json").read_text())["layers"][0]["passes_path"] is None


def load(path):
    """A PNG's values as written (no colour transform), top row first."""
    im = bpy.data.images.load(str(path))
    im.colorspace_settings.name = "Non-Color"
    w, h = im.size
    return np.array(im.pixels[:], np.float32).reshape(h, w, 4)[::-1]


ids = np.round(load(folder / "0000_id.png")[..., 0] * 65535).astype(int)
h = load(folder / "0000_height.png")[..., 0] * meta["height_m"]
n = load(folder / "0000_normal.png")[..., :3] * 2 - 1
assert len(np.unique(ids[ids > 0])) >= 2, "deck and block share one object number"
assert 0.9 < h.max() < 1.5, f"block top at {h.max():.2f} m"
assert ((ids > 0) & (n[..., 2] > 0.9)).sum() > 100, "no upward faces in the world normal pass"
diff = np.abs(load(Path(with_passes) / "base" / "0" / "0000.png") - load(Path(without) / "base" / "0" / "0000.png"))
assert diff.max() <= 2 / 255, f"the form passes changed the image by up to {diff.max() * 255:.0f} levels"
cover = load(Path(with_passes) / "base" / "0" / "0000.png")[..., 3] > 0.5
assert ((ids > 0) == cover).mean() > 0.98, "object numbers do not cover what the image shows"
print(f"Form passes passed: {len(np.unique(ids[ids > 0]))} objects, block {h.max():.2f} m, image unchanged "
      f"(max {diff.max() * 255:.0f} levels)")
for d in (with_passes, without):
    shutil.rmtree(d, ignore_errors=True)
