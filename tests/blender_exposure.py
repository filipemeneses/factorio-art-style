"""blender -b --factory-startup --python-exit-code 1 -P tests/blender_exposure.py"""
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender"))
import factorio_rig
from fakit import compiler

zone = dict(target="casting", kind="runoff", at=[.3, -.5, .6], radii=[.16, .12, .62])
spec = dict(name="test-exposure", kind="building", tiles=[5, 5], loop=12, mask=False,
            assemblies={"garden": dict(pivot=[.8, 0], angle=26)}, parts=[
    dict(id="plain", type="terrace", at=[-.9, 0], size=[1.4, 1, .7]),
    dict(id="wet", type="terrace", at=[.8, 0], assembly="garden", size=[1.4, 1, .7],
         wear=[zone, dict(zone,kind="moss",at=[.3,-.5,.7])]),
    dict(id="bank", type="moss", on="wet", size=[1.2, .2], seed=7),
    dict(id="plant", type="fern", on="wet", at=[.3, 0], playback="ambient", seed=7),
    dict(id="broad", type="fern", on="wet", at=[-.3, 0], playback="ambient", leaf="strap"),
])
scene = compiler.Compiler(spec)
_, report = scene.run(factorio_rig)
assert not [x for x in report["issues"] if x["level"] == "error"], report["issues"]
plain = bpy.data.objects["plain/casting"].active_material
wet = bpy.data.objects["wet/casting"].active_material
assert plain != wet and wet.name.startswith("Wear/wet/")
assert not any(n.type == "TEX_COORD" and n.object for n in plain.node_tree.nodes)
coords = [n.object for n in wet.node_tree.nodes if n.type == "TEX_COORD" and n.object]
assert coords == [scene.parts["wet"]["root"]]*2, coords
shader = next(n for n in wet.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
for socket in ("Base Color", "Metallic", "Roughness"):
    mix = shader.inputs[socket].links[0].from_node
    assert mix.type == "MIX_RGB" and mix.inputs[1].links[0].from_node.type == "MIX_RGB"
for name in ("plant", "broad"):
    obj = bpy.data.objects[name+"/pinnae"]
    assert obj.users_collection[0].name == "Ambient"
    matrices = []
    for frame in (1, 4, 13):
        bpy.context.scene.frame_set(frame)
        matrices.append(obj.matrix_world.copy())
    assert matrices[0] != matrices[1] and matrices[0] == matrices[2]
    assert matrices[0].translation == matrices[1].translation
for i, bad in enumerate([dict(zone, target="unknown"), dict(zone, radii=[0,.3,.1]),
                          dict(zone, strength=2)]):
    try:
        scene.build_part(dict(id=f"bad{i}", type="terrace", size=[1,1,1], wear=[bad]))
    except ValueError as exc:  # build_part raises directly, run wraps this as SpecError
        assert "wear" in str(exc), exc
    else:
        raise AssertionError(bad)
print("Local weathering, shared materials, fern roots and loop closure passed")
