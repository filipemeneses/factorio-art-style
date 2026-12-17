"""blender -b --factory-startup --python-exit-code 1 -P tests/blender_aging.py"""
from pathlib import Path
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender"))
import factorio_rig
from fakit import compiler


def patch(target, kind, z):
    return dict(target=target, kind=kind, at=[0,-.42,z], radii=[.3,.19,.22])


spec = dict(name="test-aging", kind="building", tiles=[5,5], mask=False, parts=[
    dict(id="wall", type="terrace", size=[1,1,1], at=[-1.45,0], rot=12,
         wear=[patch("casting","fracture",.75), patch("casting","spall",.97)]),
    dict(id="tank", type="pressure_vessel", radius=.45, height=1.6,
         burnish={"shell": dict(alloy="bronze", strength=.85, hammer=.4)},
         wear=[patch("shell","grime",.97), patch("shell","rust_bleed",1.2),
               patch("shell","pitting",.95)]),
    dict(id="plain", type="pressure_vessel", radius=.45, height=1.6, at=[1.5,0])
])
scene = compiler.Compiler(spec)
_, report = scene.run(factorio_rig)
assert not [i for i in report["issues"] if i["level"] == "error"], report["issues"]


def shader(name):
    mat = bpy.data.objects[name].active_material
    return next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")


def upstream(node, socket):
    return node.inputs[socket].links[0].from_node


wall = shader("wall/casting")
tank = shader("tank/shell")
assert tank != shader("plain/shell")
for part, material, kinds in [("wall", wall, ["spall","fracture"]), ("tank", tank, ["pitting"])]:
    normal = upstream(material, "Normal")
    color = upstream(material, "Base Color")
    for kind in kinds:
        assert normal.type == "BUMP" and normal.invert
        assert normal.parent.label.startswith(kind)
        assert upstream(normal,"Height") == upstream(color,0)
        assert upstream(normal,"Height").operation == "MULTIPLY"
        normal = upstream(normal,"Normal") if normal.inputs["Normal"].is_linked else None
        color = upstream(color,1)
    if part == "tank":
        assert normal.label == "Hammered finish"
        assert color.parent.label.startswith("rust_bleed")
        assert upstream(color,1).blend_type == "MULTIPLY"
        assert upstream(material,"Coat Weight").inputs[2].default_value[0] == 0
    else:
        assert any(n.type == "TEX_VORONOI" and n.feature == "DISTANCE_TO_EDGE"
                   for n in material.id_data.nodes)
    for n in material.id_data.nodes:
        if n.type == "TEX_COORD" and n.parent and n.parent.label.endswith(" on casting"):
            assert n.object == scene.parts[part]["root"]
print("Localized damage, grime, coating and chained relief passed")
