"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/blender_creature.py.
Append -- examples/arc-mite/build/arc-mite.spec.json to also test the rendered mite.

The creature's rig: planted feet must not slide (FFF-268), legs never stretch, the feeding pose
braces the front feet on the pole, and the nest holds eggs only: no creature parts on it.
Checked on the lofted body and procedural nest, on the arc mite's generated shell and mound
(examples/arc-mite/meshes, from tools/creature_mesh.py), and on the starters `creature_kit.py new`
writes (tools/creature_new.py) for several leg counts and the extremes of their proportions."""
from pathlib import Path
import json
import sys

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "blender"))
from fakit import creature

MESHES = ROOT / "examples" / "arc-mite" / "meshes"
CREATURE_PARTS = ("CR_Plate", "CR_Head", "CR_Whisker", "CR_Antenna", "CR_Eye", "CR_Body", "CR_Probe",
                  "CR_Arc", "CR_Shell", "CR_Node", "CR_Palp", "CR_Fangs", "CR_Socket")


def tip(seg):
    """The far end of a leg segment: segments are built at their own length along +Z."""
    return seg.matrix_world @ Vector((0.0, 0.0, seg.get("unit", 1.0)))


def check(user_spec, label):
    spec = creature.merged(user_spec)
    spec["name"] = "test-mite"
    scene, cr, info = creature.build_scene(spec)
    g = spec["gait"]
    n = g["frames"]
    size = spec["render"]["size"]

    def foot(leg, frame):
        scene.frame_set(frame)
        return tip(leg["segs"][-1])

    # distance_per_frame is the stride over the loop
    assert abs(info["run"]["distance_per_frame"] - size * g["stride"] / n) < 1e-9, info["run"]

    # a foot on the ground moves back exactly as far as the body moves forward each frame
    start = creature.CLIP_START["run"]
    for leg in cr.legs:
        feet = [foot(leg, start + f) for f in range(n)]
        planted = [i for i in range(n) if feet[i].z < 1e-5 and feet[(i + 1) % n].z < 1e-5]
        assert len(planted) >= n * g["duty"] - 2, (label, leg["pair"], leg["side"], [round(p.z, 3) for p in feet])
        for i in planted:
            step = feet[(i + 1) % n].y - feet[i].y
            if i + 1 < n:      # the loop wraps to the next stride
                assert abs(step + size * g["stride"] / n) < 1e-3, (label, leg["pair"], i, step)

    # legs never stretch: all six segments keep their length on every frame of every clip
    for clip, frames in (("run", n), ("feed", spec["feed"]["frames"]), ("death", spec["death"]["frames"])):
        s0 = creature.CLIP_START[clip]
        for f in range(frames):
            scene.frame_set(s0 + f)
            for leg in cr.legs:
                for seg in leg["segs"]:
                    got = (tip(seg) - seg.matrix_world.translation).length / size
                    assert abs(got - seg["unit"]) < 0.012, (label, clip, f, seg.name, got, seg["unit"])

    # feeding: the front feet rest on the wall the mod places the pole's surface at
    s0 = creature.CLIP_START["feed"]
    arcs = [o for o in bpy.data.collections[creature.COLL].all_objects if o.name.startswith("CR_Arc")]
    for f in range(spec["feed"]["frames"]):
        scene.frame_set(s0 + f)
        # The tube's last two vertices are the centres of its end caps.
        tips = [w.matrix_world @ (tip_pos - root)
                for w, root, tip_pos in zip(cr.whiskers, cr.roots, cr.tips)]
        active = [o for o in arcs if not o.hide_render]
        assert active or not cr.whiskers, (label, f)       # arcs jump between filaments, if any
        for arc in active:
            for i in (-2, -1):
                end = arc.matrix_world @ arc.data.vertices[i].co
                assert min((end - p).length for p in tips) < 1e-5, (label, f, arc.name, end)
        for leg in cr.legs:
            p = tip(leg["segs"][-1])
            if leg["pair"] == 0:
                assert abs(p.y - info["feed"]["wall"]) < 0.01, (label, f, p, info["feed"]["wall"])
            elif "ankle_inset" in spec["legs"]:
                assert abs(p.z) < 1e-5, (label, f, leg["pair"], p)

    # the nest: eggs, resin, beads and arcs only
    nest = bpy.data.collections[creature.NEST_COLL]
    names = [o.name for o in nest.all_objects]
    legs = {s.name for leg in cr.legs for s in leg["segs"] + leg["joints"]}
    assert not [x for x in names if x.startswith(CREATURE_PARTS) or x in legs], names
    assert not set(nest.all_objects) & set(bpy.data.collections[creature.COLL].all_objects)
    return spec, cr, info, names


# the lofted body and the procedural nest
spec, cr, info, names = check({}, "lofted")
eggs = [x for x in names if x.startswith("CR_Egg")]
assert 6 <= len(eggs) <= 12, eggs

# the generated shell and mound
user = {"body": {"mesh": {"file": str(MESHES / "arc-mite-shell.ply"), "length": 0.82}, "clearance": 0.26},
        "head": {"eyes": "fangs", "eye": 0.014, "antenna": 0, "mouth": "fangs", "probe": 0.2,
                 "probe_radius": 0.042, "palp": 0.3, "palp_style": "armoured", "palp_radius": 0.024,
                 "palp_at": [0.085, 0.06]},
        "legs": {"pairs": 4, "at": [0.62, 0.28, -0.08, -0.45], "spread": [62, 22, -18, -52],
                 "reach": [0.30, 0.33, 0.33, 0.31], "coxa": 0.035, "trochanter": 0.03, "femur": 0.22,
                 "genu": 0.045, "tibia": 0.27, "tarsus": 0.13, "radius": 0.03, "knee_up": 0.5,
                 "hair": 1.2, "claw": "point"},
        "gait": {"stride": 0.38},
        "filaments": {"plates": [1, 2, 3, 4], "per_plate": 3, "offset": 0.55, "length": 0.22, "bulb": 0},
        "nest": {"mesh": {"file": str(MESHES / "arc-mite-nest.ply")}}}
spec, cr, info, names = check(user, "generated")
head = [o.name for o in bpy.data.collections[creature.COLL].all_objects
        if o.name.startswith(("CR_Fangs", "CR_Palp", "CR_Eye", "CR_Antenna", "CR_Probe"))]
assert "CR_Fangs" in head and "CR_Probe" not in head, head            # fangs, not a siphon
assert {"CR_Palp-1", "CR_Palp1", "CR_Eye-1", "CR_Eye1"} <= set(head), head
assert not [x for x in head if x.startswith("CR_Antenna")], head       # antenna 0: none
for side in (-1, 1):                     # the eyes sit outside the fangs' roots, not inside them
    assert abs(bpy.data.objects[f"CR_Eye{side}"].location.x) > spec["head"]["probe_radius"] * 2, side
sh = cr.shape
body = [o.name for o in bpy.data.collections[creature.COLL].all_objects]
assert "CR_Shell" in body and not [x for x in body if x.startswith(("CR_Body", "CR_Plate", "CR_Head"))], body
assert abs((sh.y_front - sh.y_rear) - 0.82) < 1e-3, (sh.y_front, sh.y_rear)
assert sh.y_rear < sh.neck < sh.y_front
assert len(cr.whiskers) >= 8, len(cr.whiskers)
for leg in cr.legs:                       # hips under the shell, inside its outline
    t = sh.t_of(leg["hip"].y)
    assert abs(leg["hip"].x) < sh.hw(t), (leg["hip"], sh.hw(t))
    assert sh.floor - 0.02 < leg["hip"].z < sh.z + 0.01, (leg["hip"].z, sh.floor, sh.z)
tips = json.loads((MESHES / "arc-mite-nest.json").read_text(encoding="utf-8"))["tips"]
caps = [x for x in names if x.startswith("CR_Cap") and not x.startswith("CR_CapRim")]
assert "CR_Mound" in names and len(caps) == len(tips) >= 4, (len(caps), len(tips))


def check_brood(frames):
    nest = bpy.data.collections[creature.NEST_COLL]
    roots = [o for o in nest.all_objects if o.name.startswith("CR_Root")]
    sacs = [o for o in nest.all_objects if o.name.startswith("CR_BroodSac")]
    horns = [o for o in nest.all_objects if o.name.startswith("CR_Conductor")]
    bolts = [o for o in nest.all_objects if o.name.startswith("CR_NestArc")]
    assert roots and len(sacs) > 1 and horns and bolts
    heights, flashes = [], []
    for f in range(frames):
        bpy.context.scene.frame_set(creature.CLIP_START["nest"] + f)
        if f == 0:
            planted = [o.matrix_world.copy() for o in roots]
        assert all(o.matrix_world == m for o, m in zip(roots, planted))
        heights.append(sacs[0].matrix_world.to_scale().z)
        active = [o for o in bolts if not o.hide_render]
        flashes.append(bool(active))
        tips = [h.matrix_world @ h.data.vertices[-1].co for h in horns]
        for arc in active:
            for k in (-2, -1):
                p = arc.matrix_world @ arc.data.vertices[k].co
                assert min((p - tip).length for tip in tips) < 1e-5, (f, p)
    assert any(flashes) and not all(flashes)
    assert max(heights) > 1.15 * min(heights)


# the starters `creature_kit.py new` writes: every leg count stands, walks and braces on the pole
sys.path.insert(0, str(ROOT / "tools"))
import creature_new  # noqa: E402

for pairs, shape in ((2, {}), (3, {}), (4, {}), (6, {}),
                     (3, {"width": 0.35, "height": 0.12, "clearance": 0.08}),
                     (4, {"width": 1.0, "height": 0.7, "clearance": 0.5})):
    spec, cr, info, names = check(creature_new.design(pairs, **shape), f"starter {pairs} {shape}")
    assert len(cr.legs) == 2 * pairs and not cr.whiskers, (pairs, shape)
check_brood(spec["nest"]["frames"])


if "--" in sys.argv:
    source = Path(sys.argv[sys.argv.index("--") + 1])
    spec, cr, info, names = check(json.loads(source.read_text(encoding="utf-8")), "arc-mite")
    assert len(cr.legs) == 8
    check_brood(spec["nest"]["frames"])
    assert abs(cr.shape.W - spec["body"]["mesh"]["width"]) < 1e-3
    assert abs(cr.shape.floor - spec["body"]["clearance"]) < 1e-5
    for side in (-1, 1):
        legs = [leg for leg in cr.legs if leg["side"] == side]
        feet = [side * leg["rest"].x for leg in legs]
        assert 0 < feet[0] < feet[1] < min(feet[2:]), feet
        assert max(feet) < cr.shape.W * 0.65, feet
print("blender_creature: ok")
