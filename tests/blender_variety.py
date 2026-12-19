"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/blender_variety.py.

Per-part variety in the weathered materials (WEATHERING variety and part_tone): identical parts wear
differently, the same in every run, and fixed to the part as it moves; `variety: 0` keeps the old
shared pattern. Renders two identical cubes far apart on a small CPU Cycles frame.
"""
import sys
import tempfile
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender"))
import factorio_rig as fr
from fakit import geo

W, H = 160, 80
OUT = Path(tempfile.mkdtemp(prefix="fa-variety-"))


def scene():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = 24
    sc.cycles.use_denoising = False
    sc.cycles.seed = 3
    sc.render.resolution_x, sc.render.resolution_y = W, H
    sc.render.image_settings.file_format = "PNG"
    sc.view_settings.view_transform = "Standard"
    world = sc.world or bpy.data.worlds.new("W")
    sc.world = world
    if world.node_tree is None:
        world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.3, 0.3, 0.3, 1)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = 8.0
    cam.location = (0, 0, 10)
    sc.collection.objects.link(cam)
    sc.camera = cam
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy = 3.0
    sc.collection.objects.link(sun)
    cubes = []
    for name, x in (("tank_a/body", -2.0), ("tank_b/body", 2.0)):
        me = bpy.data.meshes.new(name)
        me.from_pydata([(-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1), (-1, -1, 1), (1, -1, 1), (1, 1, 1),
                        (-1, 1, 1)], [], [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3),
                                          (3, 7, 4, 0)])
        o = bpy.data.objects.new(name, me)
        o.location = (x, 0, 0)
        o["fa_tone"] = (0.0, 0.0, 0.0)
        sc.collection.objects.link(o)
        cubes.append(o)
    return sc, cubes


def render(sc, tag):
    path = OUT / f"{tag}.png"
    sc.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(str(path))
    px = np.array(img.pixels[:], dtype=np.float32).reshape(H, W, 4)[..., :3]
    bpy.data.images.remove(img)
    return px


def halves(px):
    """The two cubes' tops, each 2 m = 40 px wide, centred at x = -2 and +2 m (20 px per m)."""
    return px[20:60, 20:60], px[20:60, 100:140]


def blocks(a):
    """4 px block means: sampling noise averages out, the wear pattern stays."""
    return a.reshape(10, 4, 10, 4, 3).mean(axis=(1, 3))


def material(weathering):
    fr.create_material_library(None, {"chips": 2.0, "rust_tones": 1.0, "streaks": 1.0, **weathering})
    return bpy.data.materials["FA_Paint_Blue"]


sc, cubes = scene()

# Graph: variety reads Object Info Random into the wear noise; variety 0 builds the old graph.
mat = material({"variety": 0})
assert "FA_Variety" not in mat.node_tree.nodes and "FA_Tone" not in mat.node_tree.nodes
mat = material({})
nodes = mat.node_tree.nodes
assert nodes["FA_Variety"].bl_idname == "ShaderNodeObjectInfo" and nodes["FA_Tone"].attribute_type == "OBJECT"
noises = [n for n in nodes if n.bl_idname == "ShaderNodeTexNoise"]
assert noises and all(n.inputs["Vector"].is_linked for n in noises)
assert all(n.inputs["Vector"].links[0].from_node.bl_idname in ("ShaderNodeVectorMath", "ShaderNodeMapping")
           for n in noises)

for c in cubes:
    c.data.materials.append(bpy.data.materials["FA_Paint_Blue"])

# variety 0: both cubes carry the same chips, so they differ only by sampling noise
material({"variety": 0})
a, b = halves(render(sc, "shared"))
shared = float(np.abs(blocks(a) - blocks(b)).mean())
material({})
px = render(sc, "varied")
a, b = halves(px)
varied = float(np.abs(blocks(a) - blocks(b)).mean())
print(f"cube difference: shared {shared:.4f}, varied {varied:.4f}")
assert varied > 3 * shared and varied > 0.01, (shared, varied)
# the same in every run
assert np.array_equal(px, render(sc, "again"))
# fixed to the part: move cube b onto a new spot and its top looks as before
cubes[1].location.y = 1.0
moved = render(sc, "moved")
_, b2 = halves(np.roll(moved, -20, axis=0))     # 1 m north = 20 px up the image (row 0 is the bottom)
drift = float(np.abs(blocks(b2) - blocks(b)).mean())
print(f"moved part: {drift:.4f}")
assert drift < 1.5 * shared + 0.003, drift
cubes[1].location.y = 0.0

# part tone: fa_tone shifts value by about part_tone; warmth tilts red against blue
material({"part_tone": 0.1, "chips": 0.0, "rust_tones": 0.0, "streaks": 0.0})
cubes[0]["fa_tone"], cubes[1]["fa_tone"] = (-1.0, 0.0, 0.0), (1.0, 0.0, 0.0)
a, b = halves(render(sc, "tone"))
ratio = float(b.mean() / a.mean())
print(f"tone ratio {ratio:.3f}")
assert 1.1 < ratio < 1.4, ratio            # (1.1 / 0.9) ** 2.2 = 1.55 in linear light, less after grime and shading
cubes[0]["fa_tone"], cubes[1]["fa_tone"] = (0.0, -1.0, 0.0), (0.0, 1.0, 0.0)
a, b = halves(render(sc, "warmth"))
warm = (b[..., 0].mean() / b[..., 2].mean()) / (a[..., 0].mean() / a[..., 2].mean())
print(f"warmth ratio {warm:.3f}")
assert warm > 1.1, warm

# geo.part_tone: fixed per id, spread over -1..1, different for similar ids
tones = [geo.part_tone(f"tank{i}") for i in range(40)]
assert geo.part_tone("tank3") == tones[3] and len(set(tones)) == 40
assert all(-1 <= v <= 1 and -1 <= w <= 1 for v, w, _ in tones)
assert min(v for v, _, _ in tones) < -0.5 and max(v for v, _, _ in tones) > 0.5
print("Variety passed")
