"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/blender_wetlands.py."""
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender"))
import factorio_rig
from fakit import compiler, layout

# Different dimensions, no tile layout, one eight-frame cycle.
spec = dict(name="test-wetlands", kind="building", tiles=[4, 4], loop=8, mask=False, parts=[
    dict(id="plinth", type="terrace", at=[0, .72], size=[2, 1.44, 1.14]),
    dict(id="pond", type="cistern", at=[0, -.92], size=[2.4, 1.8], playback="ambient"),
    dict(id="weir", type="cascade", on="plinth", into="pond", width=.72, playback="working"),
    dict(id="garden", type="garden", on="plinth", at=[.68, -.67], width=.34, playback="ambient"),
    dict(id="vapor", type="mist", on="plinth", height=.86, playback="working"),
])
configs, report = compiler.compile_spec(spec, factorio_rig)
assert not [i for i in report["issues"] if i["level"] == "error"], report["issues"]
assert bpy.context.scene.render.fps / bpy.context.scene.render.fps_base == 30
layers = {l["name"]: l for l in configs[""]["layers"]}
assert set(layers) == {"base", "shadow", "ambient", "working"}
assert layers["ambient"]["flags"]["always_draw"]
assert layers["working"]["flags"]["fadeout"]
assert "always_draw" not in layers["working"]["flags"]
assert "Working" not in layers["shadow"]["collections"]
assert [l["name"] for l in layout.building_layers(True, True, True)] == [
    "base", "anim", "shadow", "glow", "mask"]


def heights(obj, frame):
    bpy.context.scene.frame_set(frame)
    mesh = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    return [v.co.z for v in mesh.vertices]


for name, collection in [("pond/wavelets", "Ambient"), ("weir/veil", "Working")]:
    obj = bpy.data.objects[name]
    assert [c.name for c in obj.users_collection] == [collection]
    start = heights(obj, 1)
    assert start != heights(obj, 3), name
    assert start == heights(obj, 9), name

spec["directions"] = 4
try:
    compiler.compile_spec(spec, factorio_rig)
except compiler.SpecError as err:
    assert "single-facing" in str(err)
else:
    raise AssertionError("unsupported playback should be rejected")
print("Wetland layer assignment, surface deformation and loop closure passed")
