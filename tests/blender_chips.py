"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/blender_chips.py."""
import sys
from pathlib import Path

import bpy
import bmesh

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender"))
import factorio_rig
from fakit import compiler
from fakit.wetlands import chip_casting

chip = dict(at=[-.97, -.72, .56], radii=[.31, .24, .26], seed=37)
spec = dict(name="test-chips", kind="building", tiles=[5, 5], loop=8, mask=False, parts=[
    dict(id="plain", type="terrace", size=[2, 1.5, .6], at=[-1.1, 0], plain_cast=True,
         finish="limestone", chips=[chip]),
    dict(id="taper", type="terrace", size=[2, 1.5, .6], at=[1.1, 0], rear_inset=[.38, .16],
         plain_cast=True, chips=[chip]),
])
_, report = compiler.Compiler(spec).run(factorio_rig)
assert not [i for i in report["issues"] if i["level"] == "error"], report["issues"]
for name in ("plain", "taper"):
    obj = bpy.data.objects[name + "/casting"]
    assert obj.active_material and len(obj.data.vertices) > 16
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    assert all(e.is_manifold for e in bm.edges)
    assert 1.2 < bm.calc_volume() < 1.77
    bm.free()
    original = obj.data
    for coords, radii in [([9, 9, 9], [.1]*3), ([0, 0, .3], [.08]*3),
                          ([0]*3, [-1]*3), ([0]*3, [8]*3)]:
        try:
            chip_casting(obj, [dict(at=coords, radii=radii)], 7)
        except ValueError:
            pass
        else:
            raise AssertionError(coords)
        assert obj.data == original
assert not bpy.data.objects.get("chip tool")
assert not bpy.data.objects.get("casting blank")
print("Terrace chips passed")
