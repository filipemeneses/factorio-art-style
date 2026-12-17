"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/blender_service.py."""
from pathlib import Path
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender"))
import factorio_rig
from fakit import compiler, layout

pipe = dict(type="pipe", path=[[-1,0,.17],[1,0,.17],[1,0,1.5]], radius=.12, bend=.3)
spec = dict(name="test-service", kind="building", tiles=[5,5], loop=12, mask=False, parts=[
    dict(id="pilot", type="lamp", at=[0,1], color="green", size=.12),
    dict(id="task", type="worklight", at=[0,-1], color="cool", watts=6),
    dict(id="feed", **pipe, unions=[dict(segment=0)],
         burnish={"pipe": dict(alloy="bronze", strength=.85)}),
    dict(id="steam", type="mist", playback="working", height=1.8, width=.5,
         density=1.3, wind=[-.5,.15], at=[-1,1]),
])
scene = compiler.Compiler(spec)
configs, report = scene.run(factorio_rig)
assert not [i for i in report["issues"] if i["level"] == "error"], report["issues"]
layers = {l["name"]: l for l in configs[""]["layers"]}
assert layers["service"]["lights_only"]
assert layers["service"]["flags"] == dict(draw_as_light=True, working_visualisation=True, fadeout=True)
assert not layers["glow"].get("lights_only")
assert [n for n,l in layers.items() if "ServiceLights" in l["collections"]] == ["service"]
assert all(l["name"] != "service" for l in layout.building_layers(False,True,False))
light = bpy.data.objects["task/spill"]
assert light.parent and light.data.energy == 6 and light.data.color.b > light.data.color.r
assert [c.name for c in light.users_collection] == ["ServiceLights"]
assert abs(bpy.data.objects["feed/gasket"].location.x + .15) < .001
puff = bpy.data.objects["steam/mist"]
poses = []
for frame in (1, 7, 13):
    bpy.context.scene.frame_set(frame)
    poses.append((puff.location.copy(), puff.scale.copy()))
assert poses[0] == poses[2] and poses[1][0].x < poses[0][0].x
mat = bpy.data.objects["feed/pipe"].active_material
shader = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
for key in ["Coat Tint","Specular Tint"]:
    r,g,b,_ = shader.inputs[key].default_value
    assert r > g > b
for i, bad in enumerate([dict(**pipe, unions=[dict(segment=0, at=.01)]),
                         dict(**pipe, unions=[dict(segment=1)]*2),
                         dict(**pipe, unions=[dict(segment=.5)]),
                         dict(**pipe, burnish={"pipe": dict(alloy="unknown", strength=.8)}),
                         dict(type="worklight", watts=0),
                         dict(type="worklight", color="green"),
                         dict(type="mist", height=1, density=3)]):
    try:
        scene.build_part(dict(id=f"bad{i}", **bad))
    except ValueError:
        continue
    raise AssertionError(bad)
print("Service lighting, bronze, unions and mist passed")
