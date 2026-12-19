"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/blender_fire.py."""
from pathlib import Path
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender"))
import factorio_rig
from fakit import compiler

LOOP = 8
spec = dict(name="test-fire", kind="building", tiles=[2, 2], loop=LOOP, parts=[
    dict(id="body", type="box", size=[1.6, 1.4, 0.9], paint="brick#66463a"),
    dict(id="mouth", type="furnace_mouth", on="body.south", size=[0.3, 0.2]),
])

# One facing: the flame card moves to Fire and renders as an animated, working glow layer.
configs, report = compiler.Compiler(spec).run(factorio_rig)
assert not [i for i in report["issues"] if i["level"] == "error"], report["issues"]
layers = {l["name"]: l for l in configs[""]["layers"]}
fire = layers["fire"]
assert fire["pass"] == "glow" and fire["collections"] == ["Fire"] and "Static" in fire["holdout"], fire
assert "frames" not in fire, fire                                     # every frame of the loop
assert fire["flags"] == dict(working_visualisation=True, fadeout=True), fire
assert layers["glow"]["frames"] == "still"                            # the embers stay steady
names = list(layers)
assert names.index("glow") < names.index("fire")                      # light and flicker go on the glow
card = bpy.data.objects["mouth/flame"]
assert [c.name for c in card.users_collection] == ["Fire"], card.users_collection
mat = card.material_slots[0].material
assert mat.name == "FA_Flame/mouth" and mat["fa_glow"]
clock = mat.node_tree.nodes["Clock"].outputs[0]
scene = bpy.context.scene
for frame, t in ((1, 0.0), (LOOP // 2 + 1, 0.5), (LOOP + 1, 1.0)):      # the loop closes on itself
    scene.frame_set(frame)
    assert abs(clock.default_value - t) < 1e-6, (frame, clock.default_value)
emit = next(n for n in mat.node_tree.nodes if n.bl_idname == "ShaderNodeEmission")
assert not emit.inputs["Strength"].is_linked                         # so each pass scales it

# Four facings: no animated layer; the card is removed and the steady glow stays.
configs, report = compiler.Compiler(dict(spec, name="test-fire-4", directions=4)).run(factorio_rig)
assert not [i for i in report["issues"] if i["level"] == "error"], report["issues"]
assert all(l["name"] != "fire" for c in configs.values() for l in c["layers"])
assert "mouth/flame" not in bpy.data.objects and "glow" in {l["name"] for l in configs[""]["layers"]}
assert any("fire animates only" in n for n in report["notes"]), report["notes"]

# Blockouts have no flames.
configs, report = compiler.Compiler(spec, blockout=True).run(factorio_rig)
assert "mouth/flame" not in bpy.data.objects
print("fire ok")
