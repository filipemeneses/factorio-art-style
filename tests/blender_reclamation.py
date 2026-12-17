"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/blender_reclamation.py."""
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender"))
import factorio_rig
from fakit import compiler

# Pivot is deliberately off centre. Ground coordinates are metres in this fixture.
spec = dict(name="test-reclamation", kind="building", tiles=[6, 6], loop=8, mask=False,
            assemblies={"unit": dict(pivot=[.25, 0], angle=90)}, parts=[
    dict(id="deck", type="terrace", at=[1, 0], size=[1.5, 1.4, 1],
         assembly="unit", finish="limestone"),
    dict(id="vent", type="chimney", on="deck", at=[.25, 0], height=.75, cap=False),
    dict(id="green", type="climber", on="deck", at=[0, -.7], width=.6, playback="ambient"),
    dict(id="tank", type="pressure_vessel", at=[-1, 0], radius=.5, height=1.5),
    dict(id="line", type="pipe", path=["vent.top", [.25, 1, 2], [-1, 0, 2], "tank.top"], radius=.07),
    dict(id="port", type="port", side="south", offset=-1),
    dict(id="walk", type="catwalk", at=[-1, -1.4], size=[1, 1]),
    dict(id="valve", type="handwheel", on="walk"),
    dict(id="window", type="sight_pipe", at=[1.6, -1.5]),
    dict(id="house", type="kiosk", at=[1.8, 1], size=[1, 1, 1], vent=True),
])
scene = compiler.Compiler(spec, False)
configs, report = scene.run(factorio_rig)
assert report["smoke"] == [[.25, 1, 1.75]], report["smoke"]
anchor = scene.parts["line"]["spec"]["path"][0]
assert tuple(round(v, 5) for v in anchor) == (.25, 1, 1.75), anchor
assert scene.parts["port"]["root"].matrix_world.translation.x == -1
assert report["part_boxes"]["green"]["moving"]
assert bpy.data.objects["green/runner"].users_collection[0].name == "Ambient"
assert not [x for x in report["issues"] if x["level"] == "error"], report["issues"]

for part, message in [
    (dict(id="bad", type="port", assembly="unit"), "grid ports"),
    (dict(id="bad", type="box", on="deck", assembly=None), "share an assembly"),
    (dict(id="bad", type="box", assembly="absent"), "unknown assembly"),
]:
    try:
        scene.build_part(part)
    except compiler.SpecError as exc:
        assert message in str(exc), exc
    else:
        raise AssertionError(part)
print("Turned mounts, path anchors, smoke, playback and grid port guards passed")
