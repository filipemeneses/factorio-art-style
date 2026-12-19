"""blender -b --factory-startup --python-exit-code 1 -P tests/blender_sky.py

`sky: gradient` gives reflections a sky that is brighter overhead and leaves the calibrated
diffuse light alone: the world's nodes switch on and off cleanly, the sky keeps the uniform
world's mean, bad settings are refused, and in a small render a painted sphere keeps its
brightness while a copper one gains a brighter highlight."""
import shutil
import sys
import tempfile
from pathlib import Path

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "blender"))
import factorio_rig as fr

scene = bpy.context.scene
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)


def world_state():
    nt = scene.world.node_tree
    bg = nt.nodes["Background"]
    link = bg.inputs["Color"].links[0].from_node.name if bg.inputs["Color"].is_linked else None
    return (sorted(n.name for n in nt.nodes if n.name.startswith("FA_Sky")), link,
            round(bg.inputs["Strength"].default_value, 5))


cfg = {"tiles": [4, 2], "canvas": [4, 3], "anchor": "center", "supersample": 1, "samples": 32, "exposure": 0.12}
fr.setup_rig(scene, cfg)
assert world_state() == ([], None, fr.DEFAULTS["world_strength"]), world_state()
colour = scene.world.node_tree.nodes["Background"].inputs["Color"].default_value
assert np.allclose(colour[:3], fr.DEFAULTS["world_color"], atol=1e-6), tuple(colour)
for sky in ("gradient", {"ratio": 4}, "gradient"):           # twice in a row: no stray nodes
    fr.setup_rig(scene, dict(cfg, sky=sky))
    nodes, link, strength = world_state()
    assert link == "FA_Sky_Rays" and len(nodes) == 5, (nodes, link)
    assert strength == fr.DEFAULTS["world_strength"], "configure_pass needs the Background's strength"
fr.setup_rig(scene, dict(cfg, sky="uniform"))
assert world_state()[:2] == ([], None), "the gradient's nodes outlived sky: uniform"

# the same mean over the upper hemisphere as the uniform world (sin(elevation) is uniform in
# solid angle there)
s = (np.arange(20000) + 0.5) / 20000
for ratio in (1.0, 3.0, 6.0):
    h, z = fr.sky_levels(ratio)
    assert abs((h + (z - h) * s).mean() - 1) < 1e-6 and abs(z / h - ratio) < 1e-9
for bad in ({"ratio": 0.5}, {"rays": "all"}, {"warm": 1.5}, {"zenith": 2}, "bright", 3):
    try:
        fr.sky_settings({"sky": bad})
    except ValueError:
        continue
    raise AssertionError(f"sky {bad!r} was accepted")

# a painted and a copper sphere: paint keeps its value, copper's sky-facing top brightens
fr.create_material_library()
spheres = {}
for x, mat in ((-1.0, "FA_Paint_Blue"), (1.0, "FA_Copper")):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=0.6, location=(x, 0, 0.6))
    o = bpy.context.object
    for p in o.data.polygons:
        p.use_smooth = True
    o.data.materials.append(bpy.data.materials[mat])
    spheres[mat] = o
out = Path(tempfile.mkdtemp(prefix="sky-"))
values = {}
try:
    for sky in (None, {"ratio": 6}):
        rig = fr.setup_rig(scene, dict(cfg, sky=sky))
        rig["ground"].visible_camera = rig["ground"].is_shadow_catcher = False     # as main passes set it
        scene.render.filepath = str(out / f"{bool(sky)}.png")
        bpy.ops.render.render(write_still=True)
        img = bpy.data.images.load(scene.render.filepath)
        px = np.array(img.pixels[:], dtype=np.float32).reshape(img.size[1], img.size[0], 4)[::-1]
        v, a = px[..., :3].max(axis=2), px[..., 3] > 0.99
        half = v.shape[1] // 2
        paint, copper = v[:, :half][a[:, :half]], v[:, half:][a[:, half:]]
        # the zenith's reflection brightens the highlight while the horizon's darkens the band
        # below it, so copper's mean hardly moves: its bright end and spread do
        values[bool(sky)] = {"paint": paint.mean(), "paint_p95": np.percentile(paint, 95),
                             "copper_p95": np.percentile(copper, 95), "copper_sd": copper.std()}
finally:
    shutil.rmtree(out, ignore_errors=True)
d = {k: values[True][k] - values[False][k] for k in values[False]}
assert abs(d["paint"]) < 0.01 and abs(d["paint_p95"]) < 0.01, f"the painted sphere moved: {d}"
assert d["copper_p95"] > 0.01 and d["copper_sd"] > 0, f"copper did not gain a sky: {d}"
print("sky passed: " + ", ".join(f"{k} {v:+.3f}" for k, v in d.items()))
