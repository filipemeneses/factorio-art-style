"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/blender_hex.py."""
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender"))
import factorio_rig as fr
from fakit import compiler

assert fr.parse_hex("#4F6B3A") == ("#4f6b3a", None)
assert fr.parse_hex("brass#c49a50") == ("#c49a50", "brass")
assert fr.parse_hex("green") is None and fr.parse_hex("#4f6b3") is None
for h in ("#55603c", "#b08a4a", "#7d7568", "#1c1a18"):
    assert fr._lab_hex(fr._lab(h)) == h, h
assert fr.hex_base("#5a663f") == "FA_Paint_Green"
assert fr.hex_base("#c0b8ab") == "FA_Paint_Cream"       # a bare hex is always a paint
assert fr.hex_base("#838a35") == "FA_Paint_Green"

spec = dict(name="test-hex", kind="building", tiles=[3, 3], loop=8,
            palette={"paint": "#6f6d48", "frame": "#3d3725"}, parts=[
    dict(id="base", type="plinth"),
    dict(id="hall", type="housing", on="base.top", size=[2.2, 2.2, 1.2], mask=True),
    dict(id="stack", type="chimney", on="hall.top", at=[0.5, 0.5], paint="brass#c49a50"),
])
_, report = compiler.Compiler(spec).run(fr)
assert not [i for i in report["issues"] if i["level"] == "error"], report["issues"]
used = {s.material.name for o in bpy.data.objects if o.type == "MESH" for s in o.material_slots if s.material}
paint = bpy.data.materials["FA_Paint_Green#6f6d48"]
assert paint.name in used and "FA_Brass#c49a50" in used, sorted(used)
assert paint["fa_hex"] == "#6f6d48" and paint["fa_hex_base"] == "FA_Paint_Green"
rgb = paint.node_tree.nodes["FA_Paint"].outputs[0].default_value
assert all(abs(a - b) < 1e-4 for a, b in zip(rgb[:3], fr.hex_lin("#6f6d48"))), tuple(rgb)

# A painted base keeps its steel chips; bare metal wears to a lighter shade of the new colour.
assert fr.hex_recipe("#6f6d48", "FA_Paint_Green")[1][1] == fr.MATERIALS["FA_Paint_Green"][1]
bare = fr.hex_recipe("#c49a50", "FA_Brass")[1][1]
assert fr._lab(bare)[0] > fr._lab("#c49a50")[0] + 15, bare

# Rebuilding the library (the render's weathering) rebuilds hex materials in place.
fr.create_material_library(None, {"chips": 0.2})
assert bpy.data.materials["FA_Paint_Green#6f6d48"] == paint
rgb = paint.node_tree.nodes["FA_Paint"].outputs[0].default_value
assert all(abs(a - b) < 1e-4 for a, b in zip(rgb[:3], fr.hex_lin("#6f6d48")))

# Brick is coursed, tinted or not, and stays coursed when the library is rebuilt; paint is not.
def coursed(mat):
    nodes = {n.bl_idname for n in mat.node_tree.nodes}
    return "ShaderNodeTexBrick" in nodes and "ShaderNodeBump" in nodes
brick = fr.hex_material("#66463a", "FA_Brick")
assert brick.name == "FA_Brick#66463a" and coursed(brick) and coursed(bpy.data.materials["FA_Brick"])
assert not coursed(paint)
fr.create_material_library()
assert coursed(bpy.data.materials["FA_Brick#66463a"])
bsdf = next(n for n in brick.node_tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled")
assert bsdf.inputs["Normal"].links[0].from_node.bl_idname == "ShaderNodeBump"   # joints sit back

for bad, words in (({"paint": None}, "palette role 'paint' is empty"), ({"paint": "#12345"}, "six hex digits"),
                   ({"paint": "mask#123456"}, "a hex colour goes on")):
    try:
        compiler.Compiler(dict(spec, name="test-hex-bad", palette=bad)).run(fr)
    except Exception as exc:
        assert words in str(exc), str(exc)
    else:
        raise AssertionError(bad)
print("hex materials ok")
