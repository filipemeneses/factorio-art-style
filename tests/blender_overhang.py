"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/blender_overhang.py."""
from pathlib import Path
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender"))
import factorio_rig
from fakit import compiler

spec = dict(name="test-overhang", kind="building", tiles=[5, 5], loop=8, mask=False,
            assemblies={"turn": dict(pivot=[-.85, 0], angle=25)}, parts=[
    dict(id="deck", type="terrace", at=[-.85, 0], size=[3.4, 2, .65],
         assembly="turn", rear_inset=[1,.15], finish="limestone"),
    dict(id="filter", type="pressure_vessel", on="deck", radius=.47, height=1.5,
         burnish={"shell": .9, "clamp": .52},
         wear=[dict(target="shell", kind="oxide", at=[0,-.47,.5], radii=[.27,.25,.21])]),
    dict(id="plain", type="pressure_vessel", at=[1.65,0], radius=.47, height=1.5),
])
scene = compiler.Compiler(spec)
_, report = scene.run(factorio_rig)
assert not [issue for issue in report["issues"] if issue["level"] == "error"], report["issues"]
slab = bpy.data.objects["deck/casting"]
assert min((slab.matrix_world @ Vector(c)).x for c in slab.bound_box) < -2.56
assert report["part_boxes"]["deck"]["lo"][0] > -2.5
assert len(slab.data.polygons) == 10
assert len(slab.data.vertices) == 16
assert min(v.co.x for v in slab.data.vertices if v.co.y > .99) > -.71

def shader(name):
    mat = bpy.data.objects[name].active_material
    return next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")

coat = shader("filter/shell").inputs["Coat Weight"]
assert coat.default_value > .7 and coat.is_linked  # oxide interrupts the clear coat
assert shader("plain/shell").inputs["Coat Weight"].default_value == 0
assert shader("filter/clamp").inputs["Coat Weight"].default_value > .4
for i, kw in enumerate([dict(rear_inset=[.8,.8]), dict(rear_inset=[-.3,0]),
                        dict(burnish={"missing": .2}), dict(burnish={"casting": 1.1})]):
    try:
        scene.build_part(dict(id=f"bad{i}", type="terrace", size=[1,1,.5], **kw))
    except ValueError as exc:
        assert "burnish" in str(exc) or "rear_inset" in str(exc), exc
    else:
        raise AssertionError(kw)
print("Tapered footprint, selective burnishing, wear masks and invalid targets passed")
