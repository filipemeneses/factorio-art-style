"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/blender_heat.py.

Heat tint (part `heat:`, fakit/exposure.py) and the ammo belt's strap materials (belt: webbing,
leather; belt: canvas). Builds a small spec, checks the materials, and renders two bare-steel
stacks side by side on a small CPU Cycles frame: the heated one is bluer at its foot and darker at
its top.
"""
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender"))
import factorio_rig as fr
from fakit import compiler, exposure


def build(parts, **extra):
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    spec = dict(name="test-heat", kind="building", tiles=[3, 3], loop=8, mask=False,
                parts=[dict(id="base", type="plinth"), *parts], **extra)
    _, report = compiler.Compiler(spec).run(fr)
    assert not [i for i in report["issues"] if i["level"] == "error"], report["issues"]


def mats(prefix):
    return {s.material.name for o in bpy.data.objects if o.name.startswith(prefix + "/") and o.type == "MESH"
            for s in o.material_slots if s.material}


def temper_ramp(mat):
    return any(n.bl_idname == "ShaderNodeValToRGB" and n.parent and n.parent.label == "heat"
               for n in mat.node_tree.nodes)


# -- spec: heat on a chimney, a furnace mouth and a brick stack ---------------------------------
build([dict(id="hall", type="housing", on="base.top", at=[-0.4, -0.3], size=[1.4, 1.2, 0.9]),
       dict(id="fire", type="furnace_mouth", on="hall.south", size=[0.4, 0.3], heat=True),
       dict(id="stack", type="chimney", on="base.top", at=[0.9, 0.7], radius=0.17, height=1.2, bands=0,
            paint="bare_steel", heat=True),
       dict(id="flue", type="chimney", on="base.top", at=[0.9, -0.6], radius=0.17, height=1.2, bands=0,
            paint="brick", heat={"at": "bottom", "reach": 0.5, "soot": 0.4})])
stack = mats("stack")
assert stack and all(m.startswith("Heat/stack/") for m in stack), stack
assert temper_ramp(bpy.data.materials["Heat/stack/FA_Steel_Bare"])
# brick takes soot, not temper colours; lamps and flames keep their own materials
brick = next(m for m in mats("flue") if "FA_Brick" in m)
assert brick.startswith("Heat/flue/") and not temper_ramp(bpy.data.materials[brick])
fire = mats("fire")
assert any(m.startswith("FA_Lamp") for m in fire) and any(m.startswith("Heat/fire/") for m in fire), fire
assert not any(m.startswith("Heat/") for m in mats("hall")), mats("hall")
# the tint reads the part's own frame, so it turns with the part
heated = bpy.data.materials["Heat/stack/FA_Steel_Bare"]
coord = next(n for n in heated.node_tree.nodes if n.bl_idname == "ShaderNodeTexCoord" and n.parent)
assert coord.object == bpy.data.objects["stack"]

# -- spec checks ---------------------------------------------------------------------------------
assert exposure.heat_spec(True, {"at": "south", "soot": 0.0}) == {"at": "south", "reach": 0.35, "temper": 1.0,
                                                                   "soot": 0.0}
assert exposure.heat_spec("top")["at"] == "top" and exposure.heat_spec([0, 0, 0.3])["at"] == [0, 0, 0.3]
for bad, words in (({"at": "up"}, "use a face"), ({"reach": 0}, "reach must be above 0"),
                   ({"soot": 2}, "soot must be in"), ({"glow": 1}, "unknown key"), (3, "must be true")):
    try:
        build([dict(id="stack", type="chimney", on="base.top", heat=bad)])
    except compiler.SpecError as e:
        assert words in str(e) and "stack" in str(e), e
    else:
        raise AssertionError(bad)

# -- strap materials ------------------------------------------------------------------------------
def on_base(y):              # a belt lying on the plinth, so it does not float
    return [{"at": "base.top", "offset": [x, y, z]} for x, z in ((-0.8, 0.06), (0.0, 0.03), (0.8, 0.06))]


path = on_base(-0.9)
build([dict(id="hide", type="ammo_belt", path=path, belt="webbing"),
       dict(id="cloth", type="ammo_belt", path=on_base(0.5), belt="canvas")])
leather = bpy.data.materials["FA_Leather#4b3423"]
canvas = bpy.data.materials["FA_Canvas#69643f"]
assert "FA_Leather#4b3423" in mats("hide") and "FA_Canvas#69643f" in mats("cloth")


def bsdf(mat):
    return next(n for n in mat.node_tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled")


assert bsdf(leather).inputs["Coat Weight"].is_linked                  # a waxed sheen
assert not bsdf(canvas).inputs["Coat Weight"].is_linked and bsdf(canvas).inputs["Coat Weight"].default_value == 0
try:
    build([dict(id="hide", type="ammo_belt", path=path, belt="chain")])
except compiler.SpecError as e:
    assert "links, webbing or canvas" in str(e), e
else:
    raise AssertionError("belt: chain")

# -- render: a heated stack beside a plain one, seen from the south ---------------------------------
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
fr.create_material_library(None, {"variety": 0})        # both stacks wear alike: only the heat differs
sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.cycles.device, sc.cycles.samples, sc.cycles.use_denoising, sc.cycles.seed = "CPU", 24, False, 3
W, H = 96, 96
sc.render.resolution_x, sc.render.resolution_y = W, H
sc.view_settings.view_transform = "Standard"
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
cam.data.type, cam.data.ortho_scale = "ORTHO", 2.0
cam.location, cam.rotation_euler = (0, -5, 0.5), (np.pi / 2, 0, 0)
sc.collection.objects.link(cam)
sc.camera = cam
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
sun.data.energy, sun.rotation_euler = 3.0, (np.pi / 2, 0, 0)          # from the camera's side
sc.collection.objects.link(sun)
stacks = []
for pid, x in (("plain", -0.5), ("hot", 0.5)):
    root = bpy.data.objects.new(pid, None)
    sc.collection.objects.link(root)
    root.location = (x, 0, 0)
    bpy.ops.mesh.primitive_cylinder_add(radius=0.2, depth=1.0, location=(x, 0, 0.5), vertices=32)
    o = bpy.context.active_object
    o.name = f"{pid}/stack"
    o.parent = root
    o.matrix_parent_inverse = root.matrix_world.inverted()
    o.data.materials.append(bpy.data.materials["FA_Steel_Bare"])
    stacks.append(SimpleNamespace(root=root, objects=[o], part_id=pid))
bpy.context.view_layer.update()
exposure.apply_heat(stacks[1], {"at": "bottom", "reach": 0.4})
path = Path(tempfile.mkdtemp(prefix="fa-heat-")) / "heat.png"
sc.render.filepath = str(path)
bpy.ops.render.render(write_still=True)
img = bpy.data.images.load(str(path))
px = np.array(img.pixels[:], dtype=np.float32).reshape(H, W, 4)[..., :3]   # row 0 at the bottom, 48 px per m


def band(x, z0, z1):            # the middle of a stack's face between heights z0 and z1 (m)
    c = int(48 + x * 48)
    return px[int(z0 * 48) + 24:int(z1 * 48) + 24, c - 4:c + 4].reshape(-1, 3).mean(0)


foot_plain, foot_hot = band(-0.5, 0.02, 0.15), band(0.5, 0.02, 0.15)
top_plain, top_hot = band(-0.5, 0.85, 0.97), band(0.5, 0.85, 0.97)
print(f"foot plain {foot_plain.round(3)} hot {foot_hot.round(3)}; top plain {top_plain.round(3)} hot {top_hot.round(3)}")
assert foot_hot[2] / foot_hot[0] > 1.05 * foot_plain[2] / foot_plain[0]      # bluer where it ran hottest
assert top_hot.mean() < 0.75 * top_plain.mean()                               # sooted at the top
mid_plain, mid_hot = band(-0.5, 0.45, 0.55), band(0.5, 0.45, 0.55)
assert abs(mid_hot.mean() - mid_plain.mean()) < 0.12 * mid_plain.mean()      # untouched between
print("Heat passed")
