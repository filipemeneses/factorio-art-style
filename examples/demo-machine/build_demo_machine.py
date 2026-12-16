"""
Builds a procedural 3x3 Factorio-style machine to exercise the whole pipeline.

    blender -b --factory-startup --python examples/demo-machine/build_demo_machine.py

Writes examples/demo-machine/demo_machine.blend. Collections:
    Static  - everything that never moves      -> "base" layer (1 frame, repeat_count)
    Moving  - fan rotor, flywheel, piston      -> "anim" layer (32-frame seamless loop)
Lamps use FA_Lamp_* materials (-> glow layer); the tint panel uses FA_Mask (-> mask layer).
"""
import math
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "blender"))
import factorio_rig as fr  # noqa: E402

LOOP = 32  # frames in the animation loop (render 1..32, frame 33 == frame 1)

# ---------------------------------------------------------------------------------------------
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.frame_start, scene.frame_end = 1, LOOP
scene.render.fps = 60
bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"

fr.create_material_library()
M = bpy.data.materials
static = fr.ensure_collection("Static", scene.collection)
moving = fr.ensure_collection("Moving", scene.collection)
fr.setup_rig(scene, {"tiles": [3, 3], "canvas": [5, 7]})
pivot = bpy.data.objects["FA_Pivot"]


def finish(obj, coll, mat, parent=pivot, bevel=0.0, smooth=False):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    coll.objects.link(obj)
    if mat is not None and hasattr(obj.data, "materials"):
        obj.data.materials.clear()
        obj.data.materials.append(M[mat])
    if parent is not None:
        mw = obj.matrix_world.copy()
        obj.parent = parent
        obj.matrix_world = mw
    if bevel > 0:
        b = obj.modifiers.new("Bevel", "BEVEL")
        b.width = bevel
        b.segments = 2
        b.limit_method = "ANGLE"
        b.harden_normals = False
    if smooth and obj.type == "MESH":
        for p in obj.data.polygons:
            p.use_smooth = abs(p.normal.z) < 0.5 or smooth == "all"
        # sharp rims between flat caps and smooth sides
        try:
            obj.data.set_sharp_from_angle(angle=math.radians(40))
        except Exception:
            pass
    return obj


def box(name, size, loc, coll, mat, rot=(0, 0, 0), bevel=0.015, parent=pivot):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.name = name
    o.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return finish(o, coll, mat, parent, bevel)


def cyl(name, r, depth, loc, coll, mat, rot=(0, 0, 0), verts=32, bevel=0.01, parent=pivot, fill=True):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=depth, location=loc, rotation=rot,
                                        end_fill_type="NGON" if fill else "NOTHING")
    o = bpy.context.active_object
    o.name = name
    return finish(o, coll, mat, parent, bevel, smooth=True)


def array(obj, count, offset):
    a = obj.modifiers.new("Array", "ARRAY")
    a.count = count
    a.use_relative_offset = False
    a.use_constant_offset = True
    a.constant_offset_displace = offset
    return obj


def pipe(name, points, radius, coll, mat, parent=pivot):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = radius
    cu.bevel_resolution = 4
    cu.use_fill_caps = True
    sp = cu.splines.new("POLY")
    sp.points.add(len(points) - 1)
    for p, co in zip(sp.points, points):
        p.co = (*co, 1.0)
    o = bpy.data.objects.new(name, cu)
    scene.collection.objects.link(o)
    return finish(o, coll, mat, parent)


# --- static body ------------------------------------------------------------------------------
PL = 0.22                                   # plinth height
box("Plinth", (2.92, 2.92, PL), (0, 0, PL / 2), static, "FA_Steel_Dark", bevel=0.03)
box("PlinthTrimFront", (2.70, 0.05, 0.07), (0, -1.47, PL - 0.05), static, "FA_Hazard", bevel=0.008)
box("PlinthTrimWest", (0.05, 2.5, 0.07), (-1.47, 0, PL - 0.05), static, "FA_Hazard", bevel=0.008)
for i, (x, y) in enumerate([(-1.33, -1.33), (1.33, -1.33), (-1.33, 1.33), (1.33, 1.33)]):
    box(f"Foot{i}", (0.26, 0.26, 0.10), (x, y, PL + 0.05), static, "FA_Paint_Cream", bevel=0.02)

HY, HD, HH = 0.42, 1.70, 0.98               # housing centre-y, depth, height
box("Housing", (2.36, HD, HH), (0, HY, PL + HH / 2), static, "FA_Paint_Blue", bevel=0.035)
box("HousingRoofRim", (2.44, HD + 0.08, 0.06), (0, HY, PL + HH + 0.03), static, "FA_Paint_Cream", bevel=0.012)
box("Hatch", (0.62, 0.05, 0.56), (-0.55, HY - HD / 2 - 0.02, PL + 0.40), static, "FA_Steel_Dark", bevel=0.012)
box("HatchHandle", (0.30, 0.04, 0.04), (-0.55, HY - HD / 2 - 0.06, PL + 0.52), static, "FA_Brass", bevel=0.006)
box("TintPanel", (0.80, 0.04, 0.22), (0.55, HY - HD / 2 - 0.02, PL + HH - 0.20), static, "FA_Mask", bevel=0.01)
box("FurnacePortFrame", (0.50, 0.06, 0.28), (0.55, HY - HD / 2 - 0.03, PL + 0.30), static, "FA_Iron_Rusty", bevel=0.01)
box("FurnacePort", (0.38, 0.04, 0.16), (0.55, HY - HD / 2 - 0.055, PL + 0.30), static, "FA_Lamp_Orange", bevel=0.0)
cyl("StatusLamp", 0.06, 0.06, (-1.02, HY - HD / 2 - 0.03, PL + HH - 0.18), static, "FA_Lamp_Green",
    rot=(math.pi / 2, 0, 0), verts=16, bevel=0.0)
cyl("StatusLampBezel", 0.085, 0.03, (-1.02, HY - HD / 2 - 0.01, PL + HH - 0.18), static, "FA_Steel_Dark",
    rot=(math.pi / 2, 0, 0), verts=16, bevel=0.004)

# rivets along the housing's front edges, vents on the west side
r = cyl("RivetsTop", 0.022, 0.03, (-1.08, HY - HD / 2 - 0.015, PL + HH - 0.05), static, "FA_Paint_Cream",
        rot=(math.pi / 2, 0, 0), verts=8, bevel=0.0)
array(r, 16, (0.144, 0, 0))
r = cyl("RivetsBottom", 0.022, 0.03, (-1.08, HY - HD / 2 - 0.015, PL + 0.06), static, "FA_Paint_Cream",
        rot=(math.pi / 2, 0, 0), verts=8, bevel=0.0)
array(r, 16, (0.144, 0, 0))
v = box("Vents", (0.03, 0.9, 0.05), (-1.19, HY, PL + 0.25), static, "FA_Steel_Dark", bevel=0.005)
array(v, 6, (0, 0, 0.1))

# fan shroud on the roof
ROOF = PL + HH + 0.06
FX, FY = 0.42, HY + 0.05
cyl("FanShroud", 0.56, 0.16, (FX, FY, ROOF + 0.08), static, "FA_Steel_Dark", verts=48, bevel=0.0, fill=False)
bpy.context.active_object.modifiers.new("Solid", "SOLIDIFY").thickness = 0.06
cyl("FanFloor", 0.52, 0.02, (FX, FY, ROOF + 0.01), static, "FA_Rubber", verts=48, bevel=0.0)
box("FanStrut", (1.08, 0.06, 0.04), (FX, FY, ROOF + 0.11), static, "FA_Paint_Cream", bevel=0.006)

# chimney + roof box
cyl("Chimney", 0.15, 1.05, (-0.72, HY + 0.45, ROOF + 0.52), static, "FA_Iron_Rusty", verts=24, bevel=0.0)
cyl("ChimneyCap", 0.19, 0.08, (-0.72, HY + 0.45, ROOF + 1.06), static, "FA_Steel_Dark", verts=24, bevel=0.01)
cyl("ChimneyBand", 0.165, 0.05, (-0.72, HY + 0.45, ROOF + 0.55), static, "FA_Paint_Cream", verts=24, bevel=0.0)
box("RoofBox", (0.62, 0.48, 0.30), (-0.62, HY - 0.30, ROOF + 0.15), static, "FA_Paint_Cream", bevel=0.02)
box("RoofBoxLid", (0.50, 0.36, 0.04), (-0.62, HY - 0.30, ROOF + 0.32), static, "FA_Steel_Dark", bevel=0.01)
v = box("RoofBoxVents", (0.42, 0.02, 0.03), (-0.62, HY - 0.30 - 0.245, ROOF + 0.08), static, "FA_Steel_Dark", bevel=0.0)
array(v, 4, (0, 0, 0.055))

# greebles: roof seams, junction box, corner posts, roof pipe with valve, bolts on the plinth
for i, y in enumerate((HY - 0.62, HY + 0.70)):
    box(f"RoofSeam{i}", (2.30, 0.03, 0.012), (0, y, ROOF + 0.004), static, "FA_Steel_Dark", bevel=0.0)
box("JunctionBox", (0.30, 0.22, 0.18), (1.00, HY + 0.62, ROOF + 0.09), static, "FA_Paint_Blue", bevel=0.015)
box("JunctionLid", (0.24, 0.16, 0.03), (1.00, HY + 0.62, ROOF + 0.195), static, "FA_Paint_Cream", bevel=0.006)
for i, x in enumerate((-1.13, 1.13)):
    box(f"CornerPost{i}", (0.12, 0.12, HH + 0.04), (x, HY - HD / 2 + 0.02, PL + HH / 2), static, "FA_Paint_Cream",
        bevel=0.015)
pipe("RoofPipe", [(-0.32, HY - 0.30, ROOF + 0.12), (-0.05, HY - 0.30, ROOF + 0.12), (-0.05, HY + 0.62, ROOF + 0.12),
                  (0.85, HY + 0.62, ROOF + 0.12)], 0.045, static, "FA_Copper")
bpy.ops.mesh.primitive_torus_add(major_radius=0.09, minor_radius=0.018, location=(-0.05, HY + 0.15, ROOF + 0.20))
finish(bpy.context.active_object, static, "FA_Paint_RustRed", smooth="all").name = "ValveWheel"
cyl("ValveStem", 0.015, 0.08, (-0.05, HY + 0.15, ROOF + 0.16), static, "FA_Steel_Dark", verts=8, bevel=0.0)
r = cyl("PlinthBolts", 0.028, 0.03, (-1.30, -1.462, PL - 0.10), static, "FA_Paint_Cream",
        rot=(math.pi / 2, 0, 0), verts=8, bevel=0.0)
array(r, 11, (0.26, 0, 0))

# pipes (west side) with flanges, cables
pipe("PipeWest", [(-1.30, -1.10, PL + 0.08), (-1.30, -0.10, PL + 0.08), (-1.30, -0.10, ROOF + 0.25),
                  (-0.95, -0.10, ROOF + 0.25)], 0.065, static, "FA_Copper")
for i, loc in enumerate([(-1.30, -0.75, PL + 0.08), (-1.30, -0.10, PL + 0.55)]):
    rot = (math.pi / 2, 0, 0) if i == 0 else (0, 0, 0)
    cyl(f"Flange{i}", 0.095, 0.05, loc, static, "FA_Steel_Dark", rot=rot, verts=16, bevel=0.0)
pipe("Cable", [(1.05, HY - HD / 2 - 0.02, PL + 0.75), (1.20, -0.70, PL + 0.75), (1.25, -1.05, PL + 0.04)],
     0.025, static, "FA_Rubber")

# piston sleeve (front-left) and flywheel brackets (front-right)
PX, PY = -0.70, -0.92
cyl("PistonSleeve", 0.20, 0.42, (PX, PY, PL + 0.21), static, "FA_Steel_Dark", verts=32, bevel=0.01)
cyl("PistonSleeveRing", 0.225, 0.06, (PX, PY, PL + 0.40), static, "FA_Paint_Cream", verts=32, bevel=0.0)
WX, WY, WZ = 0.62, -0.92, PL + 0.40
box("FlywheelBracket", (0.10, 0.16, 0.42), (WX - 0.22, WY + 0.06, PL + 0.21), static, "FA_Paint_Cream", bevel=0.01)
box("FlywheelBase", (0.62, 0.36, 0.08), (WX, WY + 0.06, PL + 0.04), static, "FA_Steel_Dark", bevel=0.01)

# --- moving parts -----------------------------------------------------------------------------
rotor = bpy.data.objects.new("FanRotor", None)
scene.collection.objects.link(rotor)
finish(rotor, moving, None)
rotor.location = (FX, FY, ROOF + 0.10)
cyl("FanHub", 0.11, 0.10, (FX, FY, ROOF + 0.10), moving, "FA_Paint_Cream", verts=24, bevel=0.01, parent=rotor)
for i in range(6):
    a = 2 * math.pi * i / 6
    b = box(f"FanBlade{i}", (0.40, 0.13, 0.014), (FX + 0.30 * math.cos(a), FY + 0.30 * math.sin(a), ROOF + 0.10),
            moving, "FA_Paint_Cream", rot=(0.5, 0, a), bevel=0.004, parent=rotor)

wheel = bpy.data.objects.new("Flywheel", None)
scene.collection.objects.link(wheel)
finish(wheel, moving, None)
wheel.location = (WX, WY, WZ)
cyl("FlywheelRim", 0.30, 0.08, (WX, WY, WZ), moving, "FA_Iron_Rusty", rot=(math.pi / 2, 0, 0), verts=48,
    bevel=0.0, parent=wheel, fill=False)
bpy.context.active_object.modifiers.new("Solid", "SOLIDIFY").thickness = 0.07
cyl("FlywheelHub", 0.07, 0.12, (WX, WY, WZ), moving, "FA_Brass", rot=(math.pi / 2, 0, 0), verts=16, parent=wheel)
for i in range(5):
    a = 2 * math.pi * i / 5
    box(f"FlywheelSpoke{i}", (0.03, 0.04, 0.50), (WX, WY, WZ), moving, "FA_Iron_Rusty", rot=(0, a, 0),
        bevel=0.0, parent=wheel)
box("FlywheelMark", (0.06, 0.05, 0.06), (WX, WY - 0.03, WZ + 0.25), moving, "FA_Hazard", bevel=0.004, parent=wheel)

rod = cyl("PistonRod", 0.07, 0.55, (PX, PY, PL + 0.55), moving, "FA_Brass", verts=16)
cap = cyl("PistonCap", 0.16, 0.08, (PX, PY, PL + 0.82), moving, "FA_Paint_Cream", verts=32, parent=rod)

# --- animation (seamless: frame LOOP+1 == frame 1) --------------------------------------------
rotor.rotation_euler.z = 0
rotor.keyframe_insert("rotation_euler", index=2, frame=1)
rotor.rotation_euler.z = 2 * math.pi / 3          # 6 blades: 120 deg loop is seamless
rotor.keyframe_insert("rotation_euler", index=2, frame=LOOP + 1)
wheel.rotation_euler.y = 0
wheel.keyframe_insert("rotation_euler", index=1, frame=1)
wheel.rotation_euler.y = 2 * math.pi
wheel.keyframe_insert("rotation_euler", index=1, frame=LOOP + 1)
z0 = rod.location.z
for f in range(1, LOOP + 2):
    t = (f - 1) / LOOP
    rod.location.z = z0 + 0.16 * (0.5 - 0.5 * math.cos(2 * math.pi * t))
    rod.keyframe_insert("location", index=2, frame=f)

scene.frame_set(1)
out = os.path.join(HERE, "demo_machine.blend")
bpy.ops.wm.save_as_mainfile(filepath=out)
print("saved", out)
