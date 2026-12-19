"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/blender_water.py.

Physical water (`surface: physical`): waves and textures loop exactly, the foam attribute follows
the Jacobian, a working fall rings a patch of its pool that stops with it, materials keep the
frost and wreck roles, and the painted water stays the default."""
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
for name, collection in [("pond/water surface", "Pools"), ("tank/water surface", "Ambient")]:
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

# The working fall puts rings centred where it lands on a patch of its ambient pool, in the
# fall's layer, so they stop with it. The patch keeps the pool's waves and matches it at its edge.
pond = bpy.data.objects["pond/water surface"]
patch = bpy.data.objects["weir/rings"]
assert not json.loads(pond["fa_waves"])["rings"], "the ambient pool kept the working fall's rings"
assert [c.name for c in patch.users_collection] == ["Working"]
data = json.loads(patch["fa_waves"])
rings = data["rings"]
assert rings and data["waves"] == json.loads(pond["fa_waves"])["waves"]
assert max(abs(a - b) for u, v in zip(patch.matrix_world, pond.matrix_world) for a, b in zip(u, v)) < 1e-6
assert 0 < len(patch.data.polygons) < len(pond.data.polygons)
sheet = bpy.data.objects["weir/sheet"]
points = [sheet.matrix_world @ v.co for v in sheet.data.vertices]
bottom = [p for p in points if p.z < min(q.z for q in points) + 1e-4]
impact = pond.matrix_world.inverted() @ (sum(bottom, bottom[0] * 0) / len(bottom))
assert math.dist(rings[0]["center"], (impact.x, impact.y)) < .05, (rings[0]["center"], impact)
rest = {tuple(round(c, 5) for c in v.co): i for i, v in enumerate(pond.data.vertices)}
edge = [(rest[tuple(round(c, 5) for c in v.co)], j) for j, v in enumerate(patch.data.vertices)
        if math.dist(v.co.xy, rings[0]["center"]) > 3.6 * rings[0]["decay"]]
assert edge, "no patch vertices near its edge"
# Past 3.6 decay lengths each ring keeps under e^-3.6 (2.7%) of its height, and its sideways
# chop at most as much again: a few percent of the rings' height, a fraction of a millimetre.
height = sum(r["amp"] for r in rings)
for frame in (1, 9):
    below, above = evaluated(pond, frame)[0], evaluated(patch, frame)[0]
    gap = max(math.dist(below[i], above[j]) for i, j in edge)
    assert gap < .04 * height and gap < 5e-4, (frame, gap, height)
# The covered pond sits in Pools: the ambient layer and the passes that see ambient effects draw
# it, and the working layer leaves it out and holds the ambient effects (plants) out.
layers = {layer["name"]: layer for layer in configs[""]["layers"]}
assert "Pools" in layers["ambient"]["collections"] and "Pools" in layers["shadow"]["collections"]
assert "Pools" not in layers["working"]["collections"] and "Ambient" in layers["working"]["holdout"]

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
for obj in (pond, patch, sheet, bpy.data.objects["weir/wake"], bpy.data.objects["tank/water surface"]):
    mat = obj.active_material
    assert frost.role_of(mat) == "ice", mat.name
    assert wreck.role_of(mat) == "water", mat.name
assert sheet.active_material.node_tree.nodes.get("Clock")

# A fall on the pool's own clock (here ambient too) rings the pool itself: no patch.
spec["parts"][2]["playback"] = "ambient"
configs, _ = compiler.compile_spec(spec, factorio_rig)
assert json.loads(bpy.data.objects["pond/water surface"]["fa_waves"])["rings"]
assert not bpy.data.objects.get("weir/rings") and not bpy.data.collections.get("Pools")
assert all("Ambient" not in (layer.get("holdout") or []) for layer in configs[""]["layers"])
spec["parts"][2]["playback"] = "working"

# Without the key, the painted water keeps its shape-key waves.
spec["parts"][1].pop("surface")
spec["parts"][2].pop("surface")
compiler.compile_spec(spec, factorio_rig)
assert bpy.data.objects["pond/wavelets"].data.shape_keys
assert not bpy.data.objects.get("pond/water surface")
print("blender_water: ok")
