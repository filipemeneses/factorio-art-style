"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/blender_plume.py."""
from pathlib import Path
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender"))
import factorio_rig
from fakit import compiler

pipe = dict(type="pipe", path=[[-1,0,.17],[1,0,.17],[1,0,1.5]], radius=.12, bend=.3)
mist = dict(type="mist", playback="working", height=2, at=[0,1])
spec = dict(name="test-plume", kind="building", tiles=[5,5], loop=12, mask=False, parts=[
    dict(id="weld", **pipe, collars=[1], burnish={"pipe": dict(strength=.9, alloy="bronze", hammer=.6)},
         wear=[dict(kind="buff", target="pipe", at=[0,0,.27], radii=[.3,.2,.1])]),
    dict(id="steam", **mist, profile="plume", width=.6, wind=[.2,.1]),
    dict(id="legacy", **mist),
])
scene = compiler.Compiler(spec)
configs, report = scene.run(factorio_rig)
assert not [i for i in report["issues"] if i["level"] == "error"], report["issues"]
layers = {l["name"]: l for l in configs[""]["layers"]}
assert layers["vapor"]["collections"] == ["Vapor"]
assert layers["vapor"]["holdout"] == ["Static"]
assert layers["vapor"]["flags"]["fadeout"] and layers["vapor"]["flags"]["soften_px"] > 0
assert "soften_px" not in layers["working"]["flags"]
assert bpy.data.objects["legacy/mist"].users_collection[0].name == "Working"
assert bpy.data.objects["weld/collar1"] and not bpy.data.objects.get("weld/collar0")
assert bpy.data.objects["weld/flange0"] and bpy.data.objects["weld/flange2"]
mat = bpy.data.objects["weld/pipe"].active_material
shader = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
assert shader.inputs["Coat Roughness"].is_linked
normal = shader.inputs["Normal"].links[0].from_node
assert normal.label == "Hammered finish"
assert shader.inputs["Coat Normal"].links[0].from_node == normal
assert abs(normal.inputs["Strength"].default_value-.6) < .001
obj = bpy.data.objects["steam/plume"]
assert obj.users_collection[0].name == "Vapor" and not obj.visible_shadow
alpha = obj.data.attributes["opacity"].data
assert alpha[0].value == alpha[-1].value == 0 and alpha[len(alpha)//2].value > 0

def sample(frame):
    bpy.context.scene.frame_set(frame)
    geo = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    return [tuple(v.co) for v in geo.vertices]

assert sample(1) != sample(6) and sample(1) == sample(13)
for i, bad in enumerate([dict(**pipe, collars=[2]), dict(**mist, profile="cloud"),
                         dict(**pipe, burnish={"pipe": dict(strength=.9, alloy="steel", hammer=2)})]):
    try:
        scene.build_part(dict(id=f"bad{i}", **bad))
    except ValueError:
        continue
    raise AssertionError(bad)
print("Plume opacity, loop, isolation, selective collars and buffed coat passed")
