"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/blender_water.py.

Physical water (`surface: physical`): waves and textures loop exactly, the foam attribute follows
the Jacobian, a fall adds rings to its pool, materials keep the frost and wreck roles, and the
painted water stays the default."""
import json
import math
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender"))
import factorio_rig
from fakit import compiler, water

LOOP = 24
spec = dict(name="test-water", kind="building", tiles=[4, 4], loop=LOOP, animation_speed=.2, mask=False, parts=[
    dict(id="plinth", type="terrace", at=[0, .72], size=[2, 1.44, 1.14]),
    dict(id="pond", type="cistern", at=[0, -.92], size=[2.4, 1.8], surface="physical", playback="ambient"),
    dict(id="weir", type="cascade", on="plinth", into="pond", width=.72, surface="physical", playback="working"),
    dict(id="tank", type="basin", on="plinth", at=[.7, .1], size=[.6, .6], raw=True, surface="physical",
         playback="ambient"),
])
configs, report = compiler.compile_spec(spec, factorio_rig)
assert not [i for i in report["issues"] if i["level"] == "error"], report["issues"]
scene = bpy.context.scene


def evaluated(obj, frame):
    scene.frame_set(frame)
    mesh = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    co = [tuple(v.co) for v in mesh.vertices]
    foam = mesh.attributes.get("foam")
    return co, [d.value for d in foam.data] if foam else None


def gap(a, b):
    """Largest coordinate difference between two evaluations of one mesh (float32 phase)."""
    return max(abs(p - q) for u, v in zip(a, b) for p, q in zip(u, v))


# Waves: Geometry Nodes on the frame clock, closing exactly on the loop.
for name, collection in [("pond/water surface", "Ambient"), ("tank/water surface", "Ambient")]:
    obj = bpy.data.objects[name]
    assert [c.name for c in obj.users_collection] == [collection], name
    assert obj.modifiers.get("Waves") and not obj.data.shape_keys, name
    start, foam = evaluated(obj, 1)
    assert foam is not None, f"{name}: no foam attribute"
    assert gap(start, evaluated(obj, 2)[0]) > 1e-4, f"{name}: no motion between frames"
    assert gap(start, evaluated(obj, LOOP + 1)[0]) < 1e-6, f"{name}: the waves do not close the loop"
    data = json.loads(obj["fa_waves"])
    for w in data["waves"] + data["rings"]:
        assert w["n"] == int(w["n"]) and 1 <= w["n"] <= LOOP // 4, w     # whole cycles, <= 1/4 per frame
        omega = math.tau * w["n"] / (LOOP / 12)
        k, depth = w["k"], obj["fa_depth"]
        assert abs((9.81 * k + 7.3e-5 * k ** 3) * math.tanh(k * depth) - omega ** 2) < 1e-6 * omega ** 2, w

# The fall adds rings centred where it lands, in the pool's local frame.
pond = bpy.data.objects["pond/water surface"]
rings = json.loads(pond["fa_waves"])["rings"]
assert rings, "the cascade added no impact rings to its pool"
sheet = bpy.data.objects["weir/sheet"]
points = [sheet.matrix_world @ v.co for v in sheet.data.vertices]
bottom = [p for p in points if p.z < min(q.z for q in points) + 1e-4]
impact = pond.matrix_world.inverted() @ (sum(bottom, bottom[0] * 0) / len(bottom))
assert math.dist(rings[0]["center"], (impact.x, impact.y)) < .05, (rings[0]["center"], impact)

# Folding crests make foam: steep, choppy waves give a foam attribute, calm ones none.
probe = bpy.data.objects.new("probe", water.grid("probe", (1, 1), .02, 0))
scene.collection.objects.link(probe)
calm = water.wind_waves(3, .15, steepness=.02)
water.set_waves(probe, calm)
assert max(evaluated(probe, 1)[1]) == 0
steep = [dict(w, amp=1.4 / w["k"] / len(calm) ** .5, chop=1) for w in calm]
water.set_waves(probe, steep)
foams = [max(evaluated(probe, f)[1]) for f in range(1, LOOP + 1)]
assert max(foams) > .5, foams

# Textures: every water material keys its clock on frames 1..loop+1, so t closes at 1.
for mat in bpy.data.materials:
    if not mat.name.startswith(("FA_Pool", "FA_SpillSheet", "FA_FoamWake")):
        continue
    clock = mat.node_tree.nodes["Clock"].outputs[0]
    for frame, value in ((1, 0), (LOOP // 2 + 1, .5), (LOOP + 1, 1)):
        scene.frame_set(frame)
        assert abs(clock.default_value - value) < 1e-6, (mat.name, frame, clock.default_value)

# The falling sheet and its foam are working effects; frost and wreck treat them as water.
assert {c.name for o in (sheet, bpy.data.objects["weir/wake"]) for c in o.users_collection} == {"Working"}
assert sheet["fa_frost"] == "fall" and bpy.data.objects["weir/wake"]["fa_frost"] == "splash"
import frost  # noqa: E402
import wreck  # noqa: E402
for obj in (pond, sheet, bpy.data.objects["weir/wake"], bpy.data.objects["tank/water surface"]):
    mat = obj.active_material
    assert frost.role_of(mat) == "ice", mat.name
    assert wreck.role_of(mat) == "water", mat.name
assert sheet.active_material.node_tree.nodes.get("Clock")

# Without the key, the painted water keeps its shape-key waves.
spec["parts"][1].pop("surface")
spec["parts"][2].pop("surface")
compiler.compile_spec(spec, factorio_rig)
assert bpy.data.objects["pond/wavelets"].data.shape_keys
assert not bpy.data.objects.get("pond/water surface")
print("blender_water: ok")
