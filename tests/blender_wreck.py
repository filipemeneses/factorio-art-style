"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/blender_wreck.py."""
from pathlib import Path
import math
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender"))
import factorio_rig
import wreck
from fakit import compiler, layout

spec = dict(name="test-wreck", kind="building", tiles=[4, 4], loop=8, mask=False, layout="tiles",
            remnants={"seed": 2, "frames": 90}, parts=[
    dict(id="footing", type="terrace", at=[0, -0.3], size=[3.2, 3.0, .5], finish="limestone"),
    dict(id="pool", type="cistern", on="footing", at=[-0.6, -0.1], size=[1.4, 1.6], surface="glints",
         playback="ambient"),
    dict(id="drum", type="tank", at=[1.0, 0.6], radius=.55, height=1.3, paint="green", bands=2, top="flat"),
    dict(id="feed", type="pipe", radius=.1, paint="copper", path=[[1.0, .6, 1.3], [1.0, .6, 1.7], [-0.6, .6, 1.7]]),
    dict(id="valve", type="handwheel", on="drum", at=[0, -0.55], radius=.14),
    dict(id="light", type="lamp", on="drum", at=[.3, .3], color="green", size=.1),
])
configs, report = compiler.Compiler(spec).run(factorio_rig)
assert not [i for i in report["issues"] if i["level"] == "error"], report["issues"]
assert set(configs) == {"", layout.REMNANTS_SUFFIX}, list(configs)
cfg = configs[layout.REMNANTS_SUFFIX]
assert cfg["name"] == "test-wreck-remnants" and cfg["directions"] == 1
assert [L["pass"] for L in cfg["layers"]] == ["main", "shadow"], cfg["layers"]
x0, y0, x1, y1 = cfg["remnants"]["footprint"]
assert abs((x1 - x0) - 4) < 1e-6 and abs((y1 - y0) - 4 * math.sqrt(2)) < 1e-3, cfg["remnants"]
assert abs(cfg["remnants"]["depth_scale"] - math.sqrt(2)) < 1e-6

# settings: validated in the compiler, read with defaults in the wreck
for bad in ({"smoke": 1}, {"scorch": 1.5}, {"frames": 5}, "yes"):
    try:
        layout.remnants_settings(bad)
    except ValueError:
        pass
    else:
        raise AssertionError(f"remnants setting {bad!r} accepted")
assert wreck.settings_from({"seed": 4})["seed"] == 4
assert wreck.settings_from({})["scorch"] == wreck.DEFAULTS["scorch"]

# parts sort into classes (attached dressings ride on their mount)
mats = {m.name: wreck.role_of(m) for m in bpy.data.materials}
assert any(r == "water" for r in mats.values()), mats
assert mats.get("FA_Lamp_Green", "metal") == "metal"          # no working lamps in a wreck
assert bpy.data.objects["valve"].get("fa_on") == "drum"

# the wreck: a heap of the model's own pieces inside its footprint, no water, sources left out
scene = bpy.context.scene
stats = factorio_rig.wreck_scene(scene, cfg)
print("blender_wreck:", stats)
assert stats["stumps"] >= 1 and stats["pieces"] >= 6 and stats["rubble"] > 0, stats
assert 0.3 < stats["height"] < 3.0, stats
assert stats["water_faces"] > 0, stats
coll = bpy.data.collections[layout.WRECK]
meshes = [o for o in coll.all_objects if o.type == "MESH"]
for o in meshes:              # pieces keep the slot, not the faces
    wet = {i for i, m in enumerate(o.data.materials) if wreck.role_of(m) == "water"}
    assert not any(p.material_index in wet for p in o.data.polygons), f"water left on {o.name}"
pieces = [o for o in meshes if o.get(wreck.KEY) and not o.name.startswith("rubble/")]
assert {o[wreck.KEY] for o in pieces} >= {"masonry", "vessel", "line"}, {o[wreck.KEY] for o in pieces}
lim = (x0 - 0.4, y0 - 0.4 * math.sqrt(2), x1 + 0.4, y1 + 0.4 * math.sqrt(2))
for o in meshes:
    if not o.name.startswith(("Blast", "Stain")):
        p = o.matrix_world.translation
        assert wreck._outline(p.x, p.y, lim) <= 1.0 + 1e-6, f"{o.name} strayed to {tuple(p)}"
        assert p.z > -0.05, f"{o.name} under the ground"
assert "Blast" in bpy.data.objects and bpy.data.objects["Blast"].users_collection[0] == coll
assert scene.rigidbody_world is None, "rigid-body world left behind"
assert not [o for o in bpy.data.objects if o.name.startswith(("FA_WreckGround", "proxy"))]
for name in ("Static", "Ambient"):
    lc = bpy.context.view_layer.layer_collection.children.get(name)
    assert lc is None or lc.exclude, f"source collection {name} still renders"
scorched = [m for o in meshes for m in o.data.materials if m and m.get("fa_wreck_scorched")]
assert scorched, "no scorch on the pieces"
print("blender_wreck: ok")
