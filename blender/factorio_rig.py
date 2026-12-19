"""
Factorio sprite rig for Blender (4.2+ / 5.x, Cycles).

Reproduces the camera, sun and layer passes measured from vanilla Factorio 2.x sprites
(see docs/STYLE_GUIDE.md), then renders every layer the game needs:

    main        RGBA body (static "base" or moving "anim"); contact AO rendered as a sub-pass
    shadow      pure black + alpha, cast on the ground only            -> draw_as_shadow
    glow        RGB emission on black                                  -> draw_as_glow / draw_as_light
    mask        greyscale shading of mask materials, rest transparent  -> apply_runtime_tint
    integration ground AO / dirt patch under the building              -> integration_patch

Command line (run from anywhere):
    blender my_model.blend -b --python blender/factorio_rig.py -- setup  --tiles 3 3 --save
    blender my_model.blend -b --python blender/factorio_rig.py -- render --config my_entity.json --out renders/my_entity
    blender my_model.blend -b --python blender/factorio_rig.py -- materials --save

Inside Blender: Edit > Preferences > Add-ons > Install from disk... > pick this file, then use the
"Factorio" tab in the 3D view sidebar (N).
"""

bl_info = {
    "name": "Factorio Sprite Rig",
    "author": "factorio-art-style toolkit",
    "version": (1, 0, 0),
    "blender": (4, 2, 0),
    "location": "View3D > Sidebar > Factorio",
    "description": "Camera/sun/ground rig and multi-pass renderer matching vanilla Factorio sprites",
    "category": "Render",
}

import json
import math
import os
import sys
import time

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Euler, Vector

# --------------------------------------------------------------------------------------------
# Measured constants (docs/STYLE_GUIDE.md §2-3)
# --------------------------------------------------------------------------------------------
PX_PER_TILE = 64                                     # HR sprites, used in-game with scale = 0.5
CAM_TILT_DEG = 45.0                                  # silo-hole ellipse ratio 0.712-0.719
FOOTPRINT_OFFSET = (math.sqrt(2.0) - 1.0) / 2.0      # 0.2071: south edge of footprint on tile-square bottom
RIG_COLLECTION = "FA_Rig"
PASSES = ("main", "shadow", "glow", "mask", "integration")

DEFAULTS = {
    "name": "my-entity",
    "tiles": [3, 3],              # footprint in tiles: [east-west, north-south]
    "canvas": None,               # render canvas in tiles [w, h]; default (max(tiles)+4) squared
    "supersample": 2,             # render at 2x, packer downsamples (crisper, cleaner AA)
    "anchor": "footprint",        # "footprint" (buildings) or "center" (vehicles, turrets, units)
    "target_offset": [0.0, 0.0, 0.0],
    "samples": 128,
    "denoise": True,
    "device": "auto",             # "auto" | "cpu"
    "sun_rotation_deg": [0.0, -40.0, 3.0],   # 50 deg elevation, shadows fall east, ~3 deg north
    # calibrated so the demo's value distribution lands in vanilla's range
    # (V p05 ~0.03, mean ~0.27, p95 ~0.70; see docs/STYLE_GUIDE.md section 5)
    "sun_strength": 3.6,
    "sun_angle_deg": 1.0,                    # shadow softness
    "sun_color": [1.0, 0.96, 0.90],
    "world_color": [0.78, 0.82, 0.90],
    "world_strength": 0.55,
    "sky": None,                   # None: one world colour; "gradient" or a SKY mapping (setup_world)
    "view_transform": "Standard",
    "look": "Medium High Contrast",
    "exposure": -0.2,
    "ground_color": [0.20, 0.17, 0.13],      # warm bounce light from dirt
    "contact_ao": True,
    "contact_ao_distance": 0.45,   # metres; how far the dark skirt reaches from the base
    "integration_distance": 1.2,   # metres; for the separate integration_patch layer
    "main_emission": 0.0,          # emission multiplier in main passes (lamps "off", like vanilla)
    "passes": True,                # main layers also write their form passes (FormPasses)
    "pass_ao_distance": 0.2,       # metres; reach of the AO pass: crevices and contact lines, not whole undersides
    "pass_height_m": 16.0,         # height pass: 16-bit value 65535 at this height
    "directions": 1,
    "direction_mode": "auto",      # "auto" | "4way" | "rotated"
    "pivot": "FA_Pivot",
    "frames": None,                # [start, end]; default = scene frame range
    "animation_speed": 0.5,
    "layers": None,
}


# --------------------------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------------------------
def log(*a):
    print("[factorio-rig]", *a, flush=True)


def save_blend(filepath=None, **kw):
    """Save the open file (or a copy, with copy=True) without a preview. A preview also goes to
    Blender's thumbnail cache, and on Windows Blender sometimes resolves that cache's folder to a
    garbled name relative to the working directory: empty folders holding .thumbnails/large and
    .thumbnails/fail/blender, left in the repo root by builds. Build files need no preview. The
    preference is put back afterwards, so a user's own Blender keeps theirs."""
    paths = bpy.context.preferences.filepaths
    before = paths.file_preview_type
    paths.file_preview_type = "NONE"
    try:
        if filepath is None:
            bpy.ops.wm.save_mainfile(**kw)
        else:
            bpy.ops.wm.save_as_mainfile(filepath=filepath, **kw)
    finally:
        paths.file_preview_type = before


def merged_config(cfg=None):
    out = json.loads(json.dumps(DEFAULTS))
    for k, v in (cfg or {}).items():
        out[k] = v
    return out


def canvas_tiles(cfg):
    if cfg.get("canvas"):
        return [float(cfg["canvas"][0]), float(cfg["canvas"][1])]
    m = max(cfg["tiles"])
    return [m + 4.0, m + 4.0]          # room for tall parts above and the east-falling shadow


def px_per_tile(cfg):
    """Sheet pixels per tile. Buildings use 64 (scale 0.5). Small units are drawn from sheets
    with more pixels per tile, like vanilla's small biter, which shows the big biter's sheet at
    scale 0.25 (128 px per tile)."""
    return int(cfg.get("px_per_tile") or PX_PER_TILE)


def canvas_px(cfg):
    cw, ch = canvas_tiles(cfg)
    ss = int(cfg["supersample"])
    w = int(round(cw * px_per_tile(cfg))) * ss
    h = int(round(ch * px_per_tile(cfg))) * ss
    return w + (w % 2), h + (h % 2)


def ensure_collection(name, parent):
    coll = bpy.data.collections.get(name)
    if coll is None:
        coll = bpy.data.collections.new(name)
    if parent is not None and coll.name not in parent.children:
        parent.children.link(coll)
    return coll


def ensure_object(name, data, coll):
    obj = bpy.data.objects.get(name)
    if obj is None:
        obj = bpy.data.objects.new(name, data)
    if obj.name not in coll.objects:
        coll.objects.link(obj)
    return obj


def node_tree_of(idblock):
    try:
        if hasattr(idblock, "use_nodes") and not idblock.use_nodes:
            idblock.use_nodes = True
    except Exception:
        pass
    return idblock.node_tree


def sock(sockets, name):
    """First *enabled* socket with this name (Mix nodes have several 'A'/'B'/'Result' sockets)."""
    for s in sockets:
        if s.name == name and getattr(s, "enabled", True):
            return s
    return sockets[name]


# --------------------------------------------------------------------------------------------
# Rig construction
# --------------------------------------------------------------------------------------------
def camera_target(cfg, depth_tiles):
    off = Vector(cfg.get("target_offset") or (0, 0, 0))
    if cfg["anchor"] == "center":
        return off
    return Vector((0.0, FOOTPRINT_OFFSET * depth_tiles, 0.0)) + off


def place_camera(cam, cfg, depth_tiles):
    tilt = math.radians(CAM_TILT_DEG)
    forward = Vector((0.0, math.sin(tilt), -math.cos(tilt)))
    target = camera_target(cfg, depth_tiles)
    cam.location = target - forward * 60.0
    cam.rotation_euler = Euler((tilt, 0.0, 0.0), "XYZ")


def _grid_mesh(name, width, depth, cell_w, cell_d, center):
    """Edge-only grid mesh (for viewport guides; never rendered)."""
    verts, edges = [], []
    x0, x1 = center[0] - width / 2, center[0] + width / 2
    y0, y1 = center[1] - depth / 2, center[1] + depth / 2
    nx = max(1, int(round(width / cell_w)))
    ny = max(1, int(round(depth / cell_d)))
    for i in range(nx + 1):
        x = x0 + (x1 - x0) * i / nx
        verts += [(x, y0, 0.002), (x, y1, 0.002)]
        edges.append((len(verts) - 2, len(verts) - 1))
    for j in range(ny + 1):
        y = y0 + (y1 - y0) * j / ny
        verts += [(x0, y, 0.002), (x1, y, 0.002)]
        edges.append((len(verts) - 2, len(verts) - 1))
    me = bpy.data.meshes.get(name) or bpy.data.meshes.new(name)
    me.clear_geometry()
    me.from_pydata(verts, edges, [])
    me.update()
    return me


# A sky for reflections that is brighter overhead than at the horizon: `sky: gradient`
# (docs/STYLE_GUIDE.md section 3). The calibrated world is one colour, so every mirror-like surface
# reflects the same grey. Here radiance rises linearly with the sine of elevation from the horizon to
# the zenith, as in the CIE standard overcast sky (ratio 3), with the uniform world's mean over the
# hemisphere. Only glossy rays (reflections, and refraction through glass or water) see it: diffuse
# light keeps the calibrated world. A gradient for every ray darkened the shaded sides of paint by
# 0.01-0.03 and reflected no better. The ground plane still blocks everything below the horizon.
SKY = {
    "ratio": 3.0,          # zenith / horizon radiance
    "warm": 0.1,           # the horizon warmer and the zenith cooler by this much (red and blue)
}


def sky_settings(cfg):
    """None for the calibrated one-colour world, else the gradient's SKY settings."""
    s = cfg.get("sky")
    if s in (None, False, "uniform"):
        return None
    if s in (True, "gradient"):
        s = {}
    if not isinstance(s, dict):
        raise ValueError(f"sky: use uniform, gradient or a mapping of {', '.join(SKY)}, not {s!r}")
    unknown = sorted(set(s) - set(SKY))
    if unknown:
        raise ValueError(f"sky: unknown key {', '.join(unknown)} (use {', '.join(SKY)})")
    out = {**SKY, **s}
    if not float(out["ratio"]) >= 1.0 or not 0.0 <= float(out["warm"]) < 1.0:
        raise ValueError("sky: ratio is at least 1 and warm between 0 and 1")
    return out


def sky_levels(ratio):
    """(horizon, zenith) radiance as multiples of the uniform world's, L = h + (z - h) sin(elev),
    with the same mean over the upper hemisphere: a mirror ball sees the same total sky."""
    h = 2.0 / (1.0 + ratio)              # integral of L(s) ds over [0, 1] = 1
    return h, ratio * h


def setup_world(scene, cfg):
    world = bpy.data.worlds.get("FA_World") or bpy.data.worlds.new("FA_World")
    nt = node_tree_of(world)
    bg = nt.nodes.get("Background")
    if bg is None:
        nt.nodes.clear()
        bg = nt.nodes.new("ShaderNodeBackground")
        out = nt.nodes.new("ShaderNodeOutputWorld")
        nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    for n in [n for n in nt.nodes if n.name.startswith("FA_Sky")]:
        nt.nodes.remove(n)
    base = cfg["world_color"]
    bg.inputs["Color"].default_value = (*base, 1.0)
    bg.inputs["Strength"].default_value = cfg["world_strength"]   # configure_pass switches it per pass
    sky = sky_settings(cfg)
    if sky is not None:
        N, L = nt.nodes, nt.links

        def node(kind, name, x, y):
            n = N.new(kind)
            n.name, n.label, n.location = name, name, (x, y)
            return n
        h, z = sky_levels(float(sky["ratio"]))
        w = float(sky["warm"])
        coord = node("ShaderNodeTexCoord", "FA_Sky_Coord", -900, 300)
        sep = node("ShaderNodeSeparateXYZ", "FA_Sky_Up", -700, 300)
        L.new(coord.outputs["Generated"], sep.inputs[0])      # in a world: the ray's direction
        grad = node("ShaderNodeMix", "FA_Sky_Gradient", -500, 300)
        grad.data_type, grad.clamp_factor = "RGBA", True      # below the horizon: the horizon
        L.new(sep.outputs["Z"], grad.inputs["Factor"])
        sock(grad.inputs, "A").default_value = (base[0] * h * (1 + w), base[1] * h, base[2] * h * (1 - w), 1.0)
        sock(grad.inputs, "B").default_value = (base[0] * z * (1 - 0.6 * w), base[1] * z,
                                                base[2] * z * (1 + 0.6 * w), 1.0)
        path = node("ShaderNodeLightPath", "FA_Sky_Path", -500, 0)
        pick = node("ShaderNodeMix", "FA_Sky_Rays", -300, 200)
        pick.data_type = "RGBA"
        L.new(path.outputs["Is Glossy Ray"], pick.inputs["Factor"])
        sock(pick.inputs, "A").default_value = (*base, 1.0)
        L.new(sock(grad.outputs, "Result"), sock(pick.inputs, "B"))
        L.new(sock(pick.outputs, "Result"), bg.inputs["Color"])
        log(f"sky: gradient {sky['ratio']}:1 in reflections, horizon {h:.2f} and zenith {z:.2f} x the uniform world")
    scene.world = world
    return bg


def ground_material(cfg):
    mat = bpy.data.materials.get("FA_Ground") or bpy.data.materials.new("FA_Ground")
    nt = node_tree_of(mat)
    bsdf = nt.nodes.get("Principled BSDF")
    if bsdf is None:
        nt.nodes.clear()
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Base Color"].default_value = (*cfg["ground_color"], 1.0)
    bsdf.inputs["Roughness"].default_value = 1.0
    return mat


def ground_ao_material(distance):
    """Ground as seen in the contact-AO / integration passes: black with alpha = 1 - AO.
    Unlike a shadow catcher lit by the sky, the AO node has a hard distance limit, so the
    dark skirt stays tight around the base like vanilla's."""
    mat = bpy.data.materials.get("FA_GroundAO") or bpy.data.materials.new("FA_GroundAO")
    nt = node_tree_of(mat)
    nt.nodes.clear()
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 32
    ao.only_local = False
    ao.inputs["Distance"].default_value = distance
    inv = nt.nodes.new("ShaderNodeMath")
    inv.operation = "SUBTRACT"
    inv.inputs[0].default_value = 1.0
    nt.links.new(ao.outputs["AO"], inv.inputs[1])
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (0, 0, 0, 1)
    em.inputs["Strength"].default_value = 0.0
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(inv.outputs[0], mix.inputs[0])
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(em.outputs[0], mix.inputs[2])
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    return mat


def setup_render_settings(scene, cfg):
    r = scene.render
    r.engine = "CYCLES"
    w, h = canvas_px(cfg)
    r.resolution_x, r.resolution_y = w, h
    r.resolution_percentage = 100
    r.pixel_aspect_x = r.pixel_aspect_y = 1.0
    r.film_transparent = True
    r.use_persistent_data = True
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGBA"
    r.image_settings.color_depth = "8"
    c = scene.cycles
    c.samples = int(cfg["samples"])
    c.use_adaptive_sampling = True
    c.adaptive_threshold = 0.01
    c.use_animated_seed = False          # same noise pattern every frame -> no shimmer
    c.seed = 0
    c.use_denoising = bool(cfg["denoise"])
    if cfg["denoise"]:
        try:
            c.denoiser = "OPENIMAGEDENOISE"
            c.denoising_prefilter = "ACCURATE"
            c.denoising_use_gpu = True
        except Exception:
            pass
    c.max_bounces = 6
    c.diffuse_bounces = 3
    c.glossy_bounces = 3
    c.transparent_max_bounces = 8
    vs = scene.view_settings
    vs.view_transform = cfg["view_transform"]
    try:
        vs.look = cfg["look"]
    except Exception:
        log(f"look '{cfg['look']}' not available for {cfg['view_transform']}, using None")
        vs.look = "None"
    vs.exposure = cfg["exposure"]
    vs.gamma = 1.0
    setup_device(scene, cfg)


def setup_device(scene, cfg):
    if cfg.get("device", "auto") == "cpu":
        scene.cycles.device = "CPU"
        return
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for t in ("OPTIX", "CUDA", "HIP", "ONEAPI", "METAL"):
            try:
                prefs.compute_device_type = t
            except Exception:
                continue
            prefs.get_devices()
            gpus = [d for d in prefs.devices if d.type == t]
            if gpus:
                for d in prefs.devices:
                    d.use = d.type == t
                scene.cycles.device = "GPU"
                log(f"rendering on GPU ({t}): {', '.join(d.name for d in gpus)}")
                return
    except Exception as e:  # pragma: no cover - depends on machine
        log("GPU setup failed, using CPU:", e)
    scene.cycles.device = "CPU"


def setup_rig(scene=None, cfg=None):
    """Create/update camera, sun, world, ground shadow-catcher, guides and render settings."""
    scene = scene or bpy.context.scene
    cfg = merged_config(cfg)
    rig = ensure_collection(RIG_COLLECTION, scene.collection)

    # camera -----------------------------------------------------------------------------
    cam_data = bpy.data.cameras.get("FA_Camera") or bpy.data.cameras.new("FA_Camera")
    cam = ensure_object("FA_Camera", cam_data, rig)
    cam_data.type = "ORTHO"
    cam_data.sensor_fit = "HORIZONTAL"
    cam_data.ortho_scale = canvas_tiles(cfg)[0]      # 1 Blender unit = 1 tile = 64 px
    cam_data.shift_x = cam_data.shift_y = 0.0
    cam_data.clip_start, cam_data.clip_end = 0.1, 500.0
    place_camera(cam, cfg, cfg["tiles"][1])
    scene.camera = cam

    # sun --------------------------------------------------------------------------------
    sun_data = bpy.data.lights.get("FA_Sun") or bpy.data.lights.new("FA_Sun", "SUN")
    sun = ensure_object("FA_Sun", sun_data, rig)
    sun_data.energy = cfg["sun_strength"]
    sun_data.color = cfg["sun_color"]
    sun_data.angle = math.radians(cfg["sun_angle_deg"])
    sun.rotation_euler = Euler([math.radians(a) for a in cfg["sun_rotation_deg"]], "XYZ")
    sun.location = (0, 0, 20)

    # ground shadow catcher -----------------------------------------------------------------
    gmesh = bpy.data.meshes.get("FA_Ground")
    if gmesh is None:
        gmesh = bpy.data.meshes.new("FA_Ground")
        s = 100.0
        gmesh.from_pydata([(-s, -s, 0), (s, -s, 0), (s, s, 0), (-s, s, 0)], [], [(0, 1, 2, 3)])
    ground = ensure_object("FA_Ground", gmesh, rig)
    ground.is_shadow_catcher = True
    gmesh.materials.clear()
    gmesh.materials.append(ground_material(cfg))
    ground.hide_select = True

    # guides (viewport only) ---------------------------------------------------------------
    w, d = cfg["tiles"]
    tgt = camera_target(cfg, d)
    tile_guide = ensure_object("FA_TileSquareGuide",
                               _grid_mesh("FA_TileSquareGuide", w, d * math.sqrt(2), 1.0, math.sqrt(2), (0, tgt.y)), rig)
    foot_guide = ensure_object("FA_FootprintGuide",
                               _grid_mesh("FA_FootprintGuide", w, d, w, d, (0, 0)), rig)
    for g in (tile_guide, foot_guide):
        g.hide_render = True
        g.hide_select = True
        g.display_type = "WIRE"
        g.show_in_front = True

    # pivot for directions -----------------------------------------------------------------
    if bpy.data.objects.get(cfg["pivot"]) is None:
        piv = bpy.data.objects.new(cfg["pivot"], None)
        piv.empty_display_type = "ARROWS"
        piv.empty_display_size = 1.0
        scene.collection.objects.link(piv)
        log(f"created empty '{cfg['pivot']}' at the origin: parent your model to it for multi-direction renders")

    setup_world(scene, cfg)
    setup_render_settings(scene, cfg)
    scene["fa_config"] = json.dumps({k: cfg[k] for k in cfg if k != "layers"})
    log(f"rig ready: tiles={cfg['tiles']} canvas={canvas_tiles(cfg)} tiles -> {canvas_px(cfg)} px "
        f"(supersample x{cfg['supersample']}), anchor={cfg['anchor']}")
    return {"camera": cam, "sun": sun, "ground": ground, "cfg": cfg}


# --------------------------------------------------------------------------------------------
# Material library (Cycles): weathered, AO-grimed, edge-worn Factorio-style materials
# --------------------------------------------------------------------------------------------
def srgb_to_linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_lin(h):
    h = h.lstrip("#")
    return tuple(srgb_to_linear(int(h[i:i + 2], 16) / 255.0) for i in (0, 2, 4))


# Albedos chosen from the vanilla palette clusters (STYLE_GUIDE §5), slightly brighter than the
# observed pixels because lighting/AO darkens them again.
MATERIALS = {
    # name                  paint         bare metal    rust          wear  rust  rough  metal
    "FA_Paint_Cream":     ("#b5a07f", "#8f8a80", "#6b3f22", 0.55, 0.35, 0.55, 0.0),
    "FA_Paint_Blue":      ("#2e5a82", "#8f8a80", "#6b3f22", 0.55, 0.35, 0.50, 0.0),
    "FA_Paint_Green":     ("#55603c", "#8f8a80", "#6b3f22", 0.55, 0.35, 0.55, 0.0),
    "FA_Paint_RustRed":   ("#9a4a2c", "#8f8a80", "#5a2d18", 0.50, 0.45, 0.60, 0.0),
    "FA_Steel_Dark":      ("#3a3631", "#8a857c", "#5a3a24", 0.70, 0.25, 0.45, 0.3),
    # unpainted, worn steel: the light metal that carries vanilla's brightest pixels on turrets
    # and vehicles (gun-turret top faces, the car's bonnet)
    "FA_Steel_Bare":      ("#bdb6aa", "#dcd6cc", "#5e3c24", 0.50, 0.30, 0.38, 0.35),
    # vanilla's fluid pipes, sampled from base/graphics/entity/pipe: olive-grey metal with pale
    # highlights, and dark rusty flange rings
    "FA_Pipe":            ("#9f957b", "#e2d8be", "#7a4a26", 0.55, 0.42, 0.36, 0.45),
    "FA_Pipe_Flange":     ("#55503c", "#a29c86", "#6b4526", 0.60, 0.40, 0.50, 0.35),
    "FA_Iron_Rusty":      ("#6a4630", "#8a857c", "#88421c", 0.45, 0.70, 0.75, 0.1),
    "FA_Copper":          ("#b9774a", "#e0a070", "#3f6b55", 0.60, 0.20, 0.35, 0.8),
    "FA_Brass":           ("#b08a4a", "#e6c27a", "#5a4a2a", 0.60, 0.20, 0.35, 0.8),
    "FA_Concrete":        ("#7d7568", "#9a9285", "#5a4a3a", 0.30, 0.20, 0.90, 0.0),
    "FA_Rubber":          ("#1c1a18", "#2a2826", "#2a2826", 0.20, 0.05, 0.80, 0.0),
    "FA_Mask":            ("#a8a8a8", "#8f8a80", "#6b5a4a", 0.40, 0.10, 0.55, 0.0),
    # loose material carried on belts and in hoppers (vanilla ore colours)
    "FA_Ore_Iron":        ("#5a6b7c", "#7f8d9b", "#3c4248", 0.20, 0.15, 0.55, 0.25),
    "FA_Ore_Copper":      ("#b8683a", "#e09a62", "#3f6b55", 0.35, 0.30, 0.55, 0.2),
    "FA_Coal":            ("#1f1e1d", "#4a4844", "#2a2826", 0.30, 0.05, 0.45, 0.0),
    "FA_Stone":           ("#8c7b60", "#b0a080", "#6a5a44", 0.30, 0.10, 0.85, 0.0),
    "FA_Glass":           ("#1f2c36", "#55687a", "#2a2a2a", 0.10, 0.02, 0.12, 0.6),
    # fired brick, coursed (BRICK below): chipped brick shows paler clay, "rust" is soot
    "FA_Brick":           ("#7a4636", "#a8705a", "#2c221d", 0.35, 0.20, 0.90, 0.0),
}
# Coursed brick, for any material on FA_Brick (`brick`, `brick#66463a`). On walls the courses run
# round the part's own upright axis, so a drum's bricks wrap it and narrow toward its silhouette,
# the cue that reads it as round; on curved roofs they run in rings (a dome's courses) and on flat
# tops square to the part. Joints are recessed in shading. Sizes are game metres: a course is
# about 4 px at the game's normal zoom (32 px per tile), like the stones of vanilla's stone
# furnace, and so several times a real brick at a building's compression.
BRICK = {
    "course": 0.18,        # m, course height (ring width on roofs)
    "length": 0.40,        # m, brick length
    "joint": 0.028,        # m, mortar joint
    "mortar": "#3a2f29",   # joint colour: dark, as the joints between vanilla's furnace stones
    "tones": 0.8,          # brick-to-brick colour variation (0 = all one colour)
    "pale": "#c08a64",     # the palest brick moves toward this
    "relief": 0.8,         # strength of the recessed joints in shading
    "edge": "#e2c2a6",     # worn arrises: pale, dusty clay catching the sun, not polished metal
}
BRICK_BASES = ("FA_Brick",)
# Edge highlights. Vanilla's crisp, bright edge lines come from rounded edges catching the western
# sun (plus Wube's paint-over). Every edge is rounded in shading by a Bevel normal, and convex edges
# become a lighter, smoother, more specular worn metal. Tuned (with exposure -0.2) so the demo's
# brightest pixels match vanilla buildings: p99 value ~0.90, ~2 % of pixels above 0.85.
# Override per entity with an "edge_highlights" object in the entity config, then re-run the
# `materials` command.
EDGE_HIGHLIGHTS = {
    "radius": 0.015,       # m of rounding; about 1 px at 64 px per tile, so edges stay crisp
                           # and thin parts (hazard trims) keep their own colour
    "amount": 1.0,         # how far convex edges move toward the highlight colour (0 = off)
    "color": "#f4efe6",    # worn, polished metal
    "roughness": 0.18,     # on the edge (faces keep their own)
    "specular": 1.0,       # Specular IOR Level on the edge (faces use 0.35)
    "metallic": 0.3,       # added on the edge
}
# Weathering, measured against vanilla at the pixel level (score.py "pixel feel"): vanilla's texture
# varies in hue, not just brightness (blue paint chipped to brown rust and grey metal, orange-to-brown
# rust, warm and cool grime), and its detail has shapes 2-8 px across, not 1 px speckle.
# Override per entity with a "weathering" object in the spec's render block.
WEATHERING = {
    "hue": 0.12,           # warm/cool drift of the whole surface, features ~5 cm (3-4 px)
    "chips": 1.0,          # chipped paint (x the material's wear): rust-brown rim, bare metal inside,
                           # mostly along edges, a few on faces
    "chip_scale": 11.0,    # noise scale of the chip shapes (higher = smaller chips)
    "rust_tones": 0.7,     # rust varies between dark brown and orange (0 = one colour)
    "streaks": 0.45,       # rust run-off: vertical streaks tinted toward rust
    "stains": 0.45,        # oil and soot stains, mostly on top faces
    "dust": 0.55,          # pale, desaturated dust on top faces (varies colour, lowers saturation)
    "grain": 0.08,         # grain ~2 cm (1-2 px): dark specks cooler, light specks warmer
    "patches": 0.0,        # large rust, cream and blue-grey areas bleeding over the paint, as on the
                           # oil refinery (features ~30 cm; 0 = off)
    "variety": 1.0,        # 1: each object's wear is offset by Object Info Random (a hash of its name, so
                           # the same in every run, facing and frame, and fixed to the part as it moves), and
                           # each part's tone shifts by up to part_tone. 0: identical parts wear identically,
                           # the look before 2026-12-19, which older examples pin.
    "part_tone": 0.04,     # per-part value jitter (x 1 +- this) and half as much warm/cool, like the hand-painted
                           # variation between vanilla's panels. Seeded from the part id (`fa_tone`, geo.Builder).
}
# Offsets of the per-object noise seed (m per unit of Object Info Random). Far larger than any noise
# feature, so two objects share a pattern only if their seeds fall within ~0.003 of each other.
VARIETY_SPAN = (97.3, 61.7, 43.1)
LAMPS = {
    "FA_Lamp_Green":  ("#2bff4a", 8.0),
    "FA_Lamp_Orange": ("#ff8a1c", 10.0),
    "FA_Lamp_Blue":   ("#3ab8ff", 8.0),
    "FA_Lamp_Red":    ("#ff3020", 8.0),
}


def _brick_nodes(N, L, node, math_node, mix_rgb, ramp, coord, geo, paint, normal, bk):
    """(brick colour, shading normal with recessed joints) for _weathered_material: see BRICK."""
    x0, y0 = -1700, -2100

    def sep(src, x, y):
        s = node("ShaderNodeSeparateXYZ", x, y)
        L.new(src, s.inputs[0])
        return s.outputs

    def sq(a, x, y):
        return math_node("MULTIPLY", a, a, x, y)

    def lerp(a, b, t, x, y):            # a + (b - a) * t
        return math_node("ADD", a, math_node("MULTIPLY", math_node("SUBTRACT", b, a, x - 120, y), t, x - 60, y), x, y)

    info = node("ShaderNodeObjectInfo", x0, y0)
    rel = node("ShaderNodeVectorMath", x0 + 150, y0, operation="SUBTRACT")   # from the part's own origin
    L.new(geo.outputs["Position"], rel.inputs[0])
    L.new(info.outputs["Location"], rel.inputs[1])
    d = sep(rel.outputs["Vector"], x0 + 300, y0)
    n = sep(geo.outputs["Normal"], x0 + 300, y0 - 200)
    o = sep(coord.outputs["Object"], x0 + 300, y0 - 400)
    z = sep(geo.outputs["Position"], x0 + 300, y0 - 600)["Z"]          # world height: courses line up across parts
    dx, dy = d["X"], d["Y"]
    level = math_node("SQRT", math_node("ADD", sq(n["X"], x0 + 450, y0 - 150), sq(n["Y"], x0 + 450, y0 - 250),
                                        x0 + 550, y0 - 200), None, x0 + 650, y0 - 200)
    nl = math_node("MAXIMUM", level, 1e-6, x0 + 750, y0 - 200)
    hx, hy = math_node("DIVIDE", n["X"], nl, x0 + 850, y0 - 150), math_node("DIVIDE", n["Y"], nl, x0 + 850, y0 - 250)
    # walls: the face's angle round the axis (0 at the front, the seam at the back) times its distance from
    # the axis, plus the offset along the face. That is a drum's arc length and a flat face's own width.
    phi = math_node("ARCTAN2", hx, math_node("MULTIPLY", hy, -1.0, x0 + 950, y0 - 250), x0 + 1050, y0 - 200)
    dist = math_node("ADD", math_node("MULTIPLY", dx, hx, x0 + 950, y0), math_node("MULTIPLY", dy, hy, x0 + 950, y0 - 80),
                     x0 + 1050, y0)
    along = math_node("SUBTRACT", math_node("MULTIPLY", dy, hx, x0 + 950, y0 + 100),
                      math_node("MULTIPLY", dx, hy, x0 + 950, y0 + 180), x0 + 1050, y0 + 140)
    u_wall = math_node("ADD", math_node("MULTIPLY", phi, dist, x0 + 1150, y0 - 100), along, x0 + 1250, y0)
    # curved roofs: courses in rings round the axis; flat tops: square to the part
    rho = math_node("SQRT", math_node("ADD", sq(dx, x0 + 450, y0 + 250), sq(dy, x0 + 450, y0 + 330), x0 + 550, y0 + 290),
                    None, x0 + 650, y0 + 290)
    turn = math_node("ARCTAN2", dx, math_node("MULTIPLY", dy, -1.0, x0 + 650, y0 + 400), x0 + 750, y0 + 350)
    u_ring = math_node("MULTIPLY", turn, rho, x0 + 850, y0 + 320)
    v_ring = math_node("MULTIPLY", rho, -1.0, x0 + 850, y0 + 420)
    roof = math_node("GREATER_THAN", n["Z"], 0.7, x0 + 650, y0 - 400)
    flat = math_node("LESS_THAN", level, 0.05, x0 + 850, y0 - 400)
    u = lerp(lerp(u_wall, u_ring, roof, x0 + 1450, y0), o["X"], flat, x0 + 1650, y0)
    v = lerp(lerp(z, v_ring, roof, x0 + 1450, y0 - 300), o["Y"], flat, x0 + 1650, y0 - 300)
    uv = node("ShaderNodeCombineXYZ", x0 + 1750, y0 - 150)
    L.new(u, uv.inputs["X"])
    L.new(v, uv.inputs["Y"])

    tex = node("ShaderNodeTexBrick", x0 + 1900, y0 - 150, offset=0.5, offset_frequency=2)
    L.new(uv.outputs["Vector"], tex.inputs["Vector"])
    # Blender's Mortar Size is each brick's share of the joint, so half of it
    for key, val in (("Scale", 1.0), ("Mortar Size", bk["joint"] / 2), ("Mortar Smooth", 0.3), ("Bias", 0.0),
                     ("Brick Width", bk["length"]), ("Row Height", bk["course"])):
        tex.inputs[key].default_value = val
    tex.inputs["Color1"].default_value = (0.0, 0.0, 0.0, 1.0)            # so Color carries each brick's random tone
    tex.inputs["Color2"].default_value = (1.0, 1.0, 1.0, 1.0)
    tex.inputs["Mortar"].default_value = (0.0, 0.0, 0.0, 1.0)
    tone = node("ShaderNodeSeparateColor", x0 + 2100, y0)
    L.new(tex.outputs["Color"], tone.inputs[0])
    p, s = hex_lin(paint), bk["tones"]
    dark = (p[0] * (1 - 0.45 * s), p[1] * (1 - 0.5 * s), p[2] * (1 - 0.4 * s))   # over-fired, slightly purple
    pale = tuple(a + (b - a) * 0.45 * s for a, b in zip(p, hex_lin(bk["pale"])))
    shades = ramp(tone.outputs["Red"], [(0.0, dark), (0.18, tuple(c * (1 - 0.15 * s) for c in p)), (0.6, p),
                                         (1.0, pale)], x0 + 2250, y0)
    color = mix_rgb(tex.outputs["Fac"], shades, hex_lin(bk["mortar"]), x0 + 2500, y0)
    bump = node("ShaderNodeBump", x0 + 2250, y0 - 400, invert=True)     # the joints sit back
    bump.inputs["Strength"].default_value = bk["relief"]
    if "Distance" in bump.inputs:
        bump.inputs["Distance"].default_value = 0.006
    L.new(tex.outputs["Fac"], bump.inputs["Height"])
    L.new(normal, bump.inputs["Normal"])
    return color, bump.outputs["Normal"]


def _weathered_material(name, paint, bare, rust, wear_amt, rust_amt, rough, metal, edge=None, weathering=None):
    eh = {**EDGE_HIGHLIGHTS, **(edge or {})}
    wt = {**WEATHERING, **(weathering or {})}
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nt = node_tree_of(mat)
    nt.nodes.clear()
    N, L = nt.nodes, nt.links

    def node(t, x, y, **props):
        n = N.new(t)
        n.location = (x, y)
        for k, v in props.items():
            setattr(n, k, v)
        return n

    def math_node(op, a, b=None, x=0, y=0, clamp=False):
        m = node("ShaderNodeMath", x, y, operation=op, use_clamp=clamp)
        if isinstance(a, (int, float)):
            m.inputs[0].default_value = a
        else:
            L.new(a, m.inputs[0])
        if b is not None:
            if isinstance(b, (int, float)):
                m.inputs[1].default_value = b
            else:
                L.new(b, m.inputs[1])
        return m.outputs[0]

    def map_range(src, a, b, x, y, to_min=0.0, to_max=1.0):
        m = node("ShaderNodeMapRange", x, y, clamp=True)
        L.new(src, m.inputs["Value"])
        m.inputs["From Min"].default_value = a
        m.inputs["From Max"].default_value = b
        m.inputs["To Min"].default_value = to_min
        m.inputs["To Max"].default_value = to_max
        return m.outputs["Result"]

    def mix_rgb(fac, a, b, x, y, blend="MIX"):
        m = node("ShaderNodeMix", x, y, data_type="RGBA", blend_type=blend, clamp_result=True)
        L.new(fac, m.inputs[0]) if not isinstance(fac, float) else setattr(m.inputs[0], "default_value", fac)
        for key, val in (("A", a), ("B", b)):
            s = sock(m.inputs, key)
            if isinstance(val, tuple):
                s.default_value = (*val, 1.0)
            else:
                L.new(val, s)
        return sock(m.outputs, "Result")

    def noise(scale, x, y, detail=4.0, rough_=0.6, offset=None, stretch=None):
        n = node("ShaderNodeTexNoise", x, y)
        n.inputs["Scale"].default_value = scale
        n.inputs["Detail"].default_value = detail
        n.inputs["Roughness"].default_value = rough_
        if offset or stretch:
            mp = node("ShaderNodeMapping", x - 180, y)
            if offset:
                mp.inputs["Location"].default_value = offset
            if stretch:
                mp.inputs["Scale"].default_value = stretch
            L.new(where, mp.inputs["Vector"])
            L.new(mp.outputs["Vector"], n.inputs["Vector"])
        else:
            L.new(where, n.inputs["Vector"])
        return n.outputs["Fac"]

    def ramp(fac, stops, x, y):
        r = node("ShaderNodeValToRGB", x, y)
        L.new(fac, r.inputs["Fac"])
        els = r.color_ramp.elements
        while len(els) < len(stops):
            els.new(0.5)
        for el, (pos, col) in zip(els, stops):
            el.position = pos
            el.color = (*col, 1.0)
        return r.outputs["Color"]

    def scaled(rgb, k):
        return tuple(min(1.0, c * k) for c in rgb)

    def toward(rgb, other, t):
        return tuple(a + (b - a) * t for a, b in zip(rgb, other))

    coord = node("ShaderNodeTexCoord", -1600, 0)
    where = coord.outputs["Object"]          # where the wear noise is read
    info = None
    if wt["variety"]:
        # Identical parts (a row of tanks, four legs) share object coordinates: offset each object's
        # noise by its own seed so they chip, rust and stain differently.
        info = node("ShaderNodeObjectInfo", -1900, 200)
        info.name = "FA_Variety"
        span = node("ShaderNodeVectorMath", -1750, 200, operation="SCALE")
        span.inputs[0].default_value = VARIETY_SPAN
        L.new(info.outputs["Random"], span.inputs["Scale"])
        seeded = node("ShaderNodeVectorMath", -1600, 200, operation="ADD")
        L.new(coord.outputs["Object"], seeded.inputs[0])
        L.new(span.outputs["Vector"], seeded.inputs[1])
        where = seeded.outputs["Vector"]
    geo = node("ShaderNodeNewGeometry", -1150, -800)
    paint_rgb = node("ShaderNodeRGB", -600, 900)          # the hazard material relinks this one
    paint_rgb.name = "FA_Paint"
    paint_rgb.outputs[0].default_value = (*hex_lin(paint), 1.0)

    ao = node("ShaderNodeAmbientOcclusion", -1150, -350, samples=16)
    ao.inputs["Distance"].default_value = 0.5
    bevel = node("ShaderNodeBevel", -1150, -600, samples=16)   # also the rounded shading normal
    bevel.inputs["Radius"].default_value = eh["radius"]
    dot = node("ShaderNodeVectorMath", -950, -650, operation="DOT_PRODUCT")
    L.new(bevel.outputs["Normal"], dot.inputs[0])
    L.new(geo.outputs["Normal"], dot.inputs[1])
    edge = map_range(math_node("SUBTRACT", 1.0, dot.outputs["Value"], -800, -650), 0.002, 0.06, -650, -650)
    paint_out, shade_normal = paint_rgb.outputs[0], bevel.outputs["Normal"]
    bk = {**BRICK} if name.split("#")[0] in BRICK_BASES else None
    if bk:
        paint_out, shade_normal = _brick_nodes(N, L, node, math_node, mix_rgb, ramp, coord, geo, paint, shade_normal,
                                               bk)

    def mul_rgb(color, factor, x, y):
        comb = node("ShaderNodeCombineColor", x, y - 150)
        for i in range(3):
            L.new(factor, comb.inputs[i])
        return mix_rgb(1.0, color, comb.outputs["Color"], x + 150, y, blend="MULTIPLY")

    # chipped paint: a wide edge zone plus shaped noise, thresholded twice. The outer band is the
    # rusty primer under the paint, the core is bare metal (vanilla: blue paint chipped to brown
    # and grey). Mostly on edges; worn materials chip on faces too.
    bevel_w = node("ShaderNodeBevel", -1150, -1450, samples=8)
    bevel_w.inputs["Radius"].default_value = 0.045
    dot_w = node("ShaderNodeVectorMath", -950, -1450, operation="DOT_PRODUCT")
    L.new(bevel_w.outputs["Normal"], dot_w.inputs[0])
    L.new(geo.outputs["Normal"], dot_w.inputs[1])
    edge_w = map_range(math_node("SUBTRACT", 1.0, dot_w.outputs["Value"], -800, -1450), 0.01, 0.12, -650, -1450)
    chip_n = map_range(noise(wt["chip_scale"], -1000, -1700, detail=10.0, rough_=0.75), 0.3, 0.7, -800, -1700)
    chip_src = math_node("ADD", chip_n, math_node("MULTIPLY", edge_w, 0.5, -500, -1500), -350, -1600)
    t = 1.25 - 0.5 * wear_amt * wt["chips"]
    chip_rim = map_range(chip_src, t, t + 0.03, -200, -1550)
    wear = map_range(chip_src, t + 0.05, t + 0.08, -200, -1700)          # bare metal

    # rust: cavities (AO) + large blotches, in tones from dark brown to orange
    noise_rust = noise(3.5, -1150, 250, detail=8.0, rough_=0.65)
    cavity = map_range(ao.outputs["AO"], 0.85, 0.25, -800, -350)
    blotch = map_range(noise_rust, 0.52, 0.72, -800, 250)
    rust_mask = math_node("MULTIPLY", math_node("ADD", math_node("MULTIPLY", cavity, 0.7, -650, -250), blotch, -500, 0),
                          rust_amt, -350, 0, clamp=True)
    rust_lin = hex_lin(rust)
    rt = wt["rust_tones"]
    rust_dark = scaled(rust_lin, 1.0 - 0.45 * rt)
    rust_lit = toward(rust_lin, hex_lin("#b0561e"), 0.5 * rt)
    rust_col = ramp(noise(9.0, -1000, 1100, offset=(3.1, 7.7, 1.9)), [(0.38, rust_dark), (0.62, rust_lit)], -800, 1100)

    # dirt creeping up from the ground (world Z)
    sep = node("ShaderNodeSeparateXYZ", -1000, -1000)
    L.new(geo.outputs["Position"], sep.inputs[0])
    ground_dirt = map_range(sep.outputs["Z"], 0.0, 0.55, -800, -1000, to_min=0.75, to_max=0.0)
    # rust run-off: noise stretched vertically, tinted toward dark rust
    streak = map_range(noise(2.0, -1000, 500, detail=3.0, stretch=(9.0, 9.0, 0.9)), 0.48, 0.72, -800, 500,
                       to_min=0.0, to_max=wt["streaks"])
    # oil and soot stains, strongest on top faces
    sepn = node("ShaderNodeSeparateXYZ", -1000, -1250)
    L.new(geo.outputs["Normal"], sepn.inputs[0])
    up = map_range(sepn.outputs["Z"], 0.3, 0.9, -800, -1250, to_min=0.35, to_max=1.0)
    stain = math_node("MULTIPLY", map_range(noise(4.5, -1000, 1350, detail=5.0, offset=(11.3, 4.1, 6.7)),
                                            0.58, 0.68, -800, 1350, to_min=0.0, to_max=wt["stains"]),
                      up, -600, 1300)
    # dust settled on top faces
    up_dust = map_range(sepn.outputs["Z"], 0.5, 0.95, -800, 1850)
    dust = math_node("MULTIPLY", map_range(noise(6.0, -1000, 1850, detail=4.0, offset=(2.2, 9.4, 4.4)),
                                           0.45, 0.68, -800, 1950, to_min=0.0, to_max=wt["dust"]),
                     up_dust, -600, 1900)
    # grain (~2 cm): dark specks cooler, light specks warmer, like rust and grime grain
    gn = noise(28.0, -1000, 750, detail=2.0)
    g = wt["grain"]
    grain = node("ShaderNodeCombineColor", 0, 750)
    for i, (lo_, hi_) in enumerate(((1 - g, 1 + 0.6 * g), (1 - g, 1 + 0.4 * g), (1 - 0.5 * g, 1.0))):
        L.new(map_range(gn, 0.3, 0.7, -800, 750 - 60 * i, to_min=lo_, to_max=hi_), grain.inputs[i])
    # and a warm/cool drift (~5 cm) over everything
    h = wt["hue"]
    hue = ramp(noise(18.0, -1000, 1600, detail=3.0, offset=(5.3, 2.9, 8.1)),
               [(0.35, (1.0 - h, 1.0 - 0.4 * h, 1.0)), (0.5, (1.0, 1.0, 1.0)), (0.65, (1.0, 1.0 - 0.35 * h, 1.0 - 1.1 * h))],
               -800, 1600)
    # grime multiplier: darken occluded areas (the deep Factorio crevices)
    grime = map_range(ao.outputs["AO"], 0.0, 1.0, -800, -500, to_min=0.12, to_max=1.0)
    # edge highlight mask: rounded edges that are convex (short-range AO stays high there, while
    # concave corners are occluded and keep their grime)
    ao_short = node("ShaderNodeAmbientOcclusion", -1150, -1150, samples=16)
    ao_short.inputs["Distance"].default_value = eh["radius"] * 2.5
    convex = map_range(ao_short.outputs["AO"], 0.7, 0.95, -800, -1150)
    edge_hi = math_node("MULTIPLY", math_node("MULTIPLY", edge, convex, -650, -1100), eh["amount"],
                        -500, -1100, clamp=True)

    c1 = mix_rgb(chip_rim, paint_out, scaled(rust_lin, 0.75), -150, -100)
    c1 = mix_rgb(wear, c1, hex_lin(bare), -50, -200)
    c2 = mix_rgb(rust_mask, c1, rust_col, 50, -100)
    if wt["patches"]:
        for off, col, k in (((7.1, 2.2, 5.5), "#a4501f", 1.0), ((1.4, 8.8, 3.3), "#b7ab8e", 0.8),
                            ((9.6, 5.1, 0.7), "#5d6470", 0.6)):
            patch = map_range(noise(3.0, -1000, 2200, detail=6.0, rough_=0.7, offset=off), 0.52, 0.66,
                              -800, 2200, to_min=0.0, to_max=wt["patches"] * k)
            c2 = mix_rgb(patch, c2, hex_lin(col), 80, 2200)
    c2 = mix_rgb(streak, c2, rust_col, 100, 500)
    c2 = mix_rgb(ground_dirt, c2, hex_lin("#3b2e22"), 150, -300)
    c2 = mix_rgb(stain, c2, hex_lin("#201e1d"), 200, 1300)
    c2 = mix_rgb(dust, c2, hex_lin("#8a8070"), 250, 1900)
    c2 = mix_rgb(1.0, c2, grain.outputs["Color"], 300, 300, blend="MULTIPLY")
    c2 = mix_rgb(1.0, c2, hue, 300, 1600, blend="MULTIPLY")
    if info is not None and wt["part_tone"]:
        # each part a shade lighter or darker, warmer or cooler: `fa_tone` is (value, warmth) in -1..1 per
        # part (0 where no builder set it). part_tone is in display value, so the factors are raised to 2.2.
        tone = node("ShaderNodeAttribute", -1000, 2500, attribute_type="OBJECT", attribute_name="fa_tone")
        tone.name = "FA_Tone"
        tv = node("ShaderNodeSeparateXYZ", -850, 2500)
        L.new(tone.outputs["Vector"], tv.inputs[0])
        a = wt["part_tone"]

        def gain(src, k, y):            # (1 + k * src) ** 2.2
            return math_node("POWER", math_node("ADD", math_node("MULTIPLY", src, k, -700, y), 1.0, -550, y), 2.2,
                             -400, y)
        val = gain(tv.outputs["X"], a, 2550)
        comb = node("ShaderNodeCombineColor", -100, 2500)
        L.new(math_node("MULTIPLY", val, gain(tv.outputs["Y"], 0.5 * a, 2450), -250, 2550), comb.inputs[0])
        L.new(val, comb.inputs[1])
        L.new(math_node("MULTIPLY", val, gain(tv.outputs["Y"], -0.5 * a, 2350), -250, 2400), comb.inputs[2])
        c2 = mix_rgb(1.0, c2, comb.outputs["Color"], 300, 2500, blend="MULTIPLY")
    c3 = mul_rgb(c2, grime, 300, -500)
    # Worn paint shows grey steel on its edges, but polished brass or copper stays brass or copper:
    # the highlight takes the bare metal's colour as far as the material is metallic. Without this,
    # small coloured metal parts (cartridges, fittings), which are nearly all edge, rendered grey.
    hl = tuple(a + (b - a) * min(1.0, metal) for a, b in zip(hex_lin(eh["color"]), hex_lin(bare)))
    # Brick has no metal under it: its worn arrises are paler clay, matte, and chipped brick is not metallic.
    edge_rough, edge_spec, edge_metal, wear_metal = eh["roughness"], eh["specular"], eh["metallic"], 0.6
    if bk:
        hl = toward(hex_lin(paint), hex_lin(bk["edge"]), 0.8)
        edge_rough, edge_spec, edge_metal, wear_metal = rough, 0.45, 0.0, 0.0
    c4 = mix_rgb(edge_hi, c3, hl, 420, -500)
    c4.node.name = "FA_Edge"            # fakit/exposure.py's heat tint goes in under the worn edges

    def lerp(a, b, t, x, y):  # a + (b - a) * t, a may be a socket
        return math_node("ADD", a, math_node("MULTIPLY", math_node("SUBTRACT", b, a, x - 150, y), t, x - 75, y),
                         x, y, clamp=True)

    bsdf = node("ShaderNodeBsdfPrincipled", 700, 0)
    L.new(c4, bsdf.inputs["Base Color"])
    L.new(shade_normal, bsdf.inputs["Normal"])
    rough_n = math_node("ADD", rough, math_node("MULTIPLY", rust_mask, 0.25, 250, 150), 350, 200, clamp=True)
    L.new(lerp(rough_n, edge_rough, edge_hi, 520, 200), bsdf.inputs["Roughness"])
    metal_n = math_node("ADD", metal, math_node("MULTIPLY", wear, wear_metal, 250, 300), 350, 350, clamp=True)
    metal_n = math_node("ADD", metal_n, math_node("MULTIPLY", edge_hi, edge_metal, 400, 450), 520, 350, clamp=True)
    L.new(metal_n, bsdf.inputs["Metallic"])
    L.new(lerp(0.35, edge_spec, edge_hi, 520, 500), bsdf.inputs["Specular IOR Level"])
    out = node("ShaderNodeOutputMaterial", 1000, 0)
    L.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    mat.diffuse_color = (*hex_lin(paint), 1.0)        # viewport colour
    return mat


def _lamp_material(name, color, strength):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nt = node_tree_of(mat)
    nt.nodes.clear()
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    lin = hex_lin(color)
    bsdf.inputs["Base Color"].default_value = (*[c * 0.25 for c in lin], 1.0)   # dark lens when "off"
    bsdf.inputs["Roughness"].default_value = 0.2
    bsdf.inputs["Emission Color"].default_value = (*lin, 1.0)
    bsdf.inputs["Emission Strength"].default_value = strength
    mat["fa_glow"] = True
    mat.diffuse_color = (*lin, 1.0)
    return mat


# The game's pipes carry a hard, baked directional light that the scene's sun cannot give a smooth
# cylinder, so a mouth that joins them is painted by surface normal. Tones across the pipe, tuned
# until the packed render matches base/graphics/entity/pipe: (position across the screen width, colour).
PIPE_TONES = {
    # running north-south: left edge to right edge
    "FA_Pipe_NS": ((1, 0, 0), ((0.0, "#78715f"), (0.08, "#867c69"), (0.25, "#c1bc9e"), (0.4, "#e0dcc7"),
                               (0.5, "#a6a491"), (0.6, "#a3a08d"), (0.75, "#656454"), (0.92, "#2d2a1c"),
                               (1.0, "#282519"))),
    # running east-west: top to bottom
    "FA_Pipe_EW": ((0, -0.7071, -0.7071), ((0.0, "#68675a"), (0.05, "#7d7b67"), (0.2, "#e0d6b8"),
                                           (0.35, "#e8ddcc"), (0.5, "#a39e86"), (0.65, "#5c5c4c"),
                                           (0.8, "#232219"), (1.0, "#2a2112"))),
}


def _pipe_material(name, across, tones):
    """Unlit paint: the colour is read off the surface normal along `across`, then grimed where the
    pipe runs under something."""
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nt = node_tree_of(mat)
    nt.nodes.clear()
    N, L = nt.nodes, nt.links
    geo = N.new("ShaderNodeNewGeometry")
    dot = N.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    L.new(geo.outputs["Normal"], dot.inputs[0])
    dot.inputs[1].default_value = across
    pos = N.new("ShaderNodeMapRange")
    pos.inputs["From Min"].default_value = -1.0
    L.new(dot.outputs["Value"], pos.inputs["Value"])
    ramp = N.new("ShaderNodeValToRGB")
    L.new(pos.outputs["Result"], ramp.inputs["Fac"])
    els = ramp.color_ramp.elements
    while len(els) < len(tones):
        els.new(0.5)
    for el, (at, colour) in zip(els, tones):
        el.position, el.color = at, (*hex_lin(colour), 1.0)
    ao = N.new("ShaderNodeAmbientOcclusion")
    ao.inputs["Distance"].default_value = 0.3
    shade = N.new("ShaderNodeMapRange")
    shade.inputs["To Min"].default_value = 0.35
    L.new(ao.outputs["AO"], shade.inputs["Value"])
    noise = N.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 14.0
    coord = N.new("ShaderNodeTexCoord")
    L.new(coord.outputs["Object"], noise.inputs["Vector"])
    grain = N.new("ShaderNodeMapRange")
    grain.inputs["From Min"].default_value, grain.inputs["From Max"].default_value = 0.3, 0.7
    grain.inputs["To Min"].default_value, grain.inputs["To Max"].default_value = 0.68, 1.08
    L.new(noise.outputs["Fac"], grain.inputs["Value"])
    strength = N.new("ShaderNodeMath")
    strength.operation = "MULTIPLY"
    L.new(shade.outputs["Result"], strength.inputs[0])
    L.new(grain.outputs["Result"], strength.inputs[1])
    # the warm rust film the game's pipes carry, heaviest beside their flanges, where mouths sit
    blotch = N.new("ShaderNodeTexNoise")
    blotch.inputs["Scale"].default_value = 3.5
    L.new(coord.outputs["Object"], blotch.inputs["Vector"])
    film = N.new("ShaderNodeMapRange")
    film.inputs["From Min"].default_value, film.inputs["From Max"].default_value = 0.35, 0.65
    film.inputs["To Min"].default_value, film.inputs["To Max"].default_value = 0.25, 0.9
    L.new(blotch.outputs["Fac"], film.inputs["Value"])
    rusted = N.new("ShaderNodeMix")
    rusted.data_type, rusted.blend_type = "RGBA", "MULTIPLY"
    L.new(film.outputs["Result"], rusted.inputs[0])
    L.new(ramp.outputs["Color"], sock(rusted.inputs, "A"))
    sock(rusted.inputs, "B").default_value = (0.93, 0.83, 0.66, 1.0)
    emit = N.new("ShaderNodeEmission")
    L.new(sock(rusted.outputs, "Result"), emit.inputs["Color"])
    L.new(strength.outputs[0], emit.inputs["Strength"])
    out = N.new("ShaderNodeOutputMaterial")
    L.new(emit.outputs["Emission"], out.inputs["Surface"])
    mat.diffuse_color = (*hex_lin(tones[2][1]), 1.0)  # viewport colour
    return mat


# Hex colours. A spec may give "#4f6b3a" where it names a material: a paint, made from the library
# paint nearest in colour with the hex as its colour. "brass#c49a50" tints another material instead,
# keeping its wear, rust, roughness and metal: metals render darker than a paint of the same colour.
# On a paint the chips still show steel; on bare metal, concrete or rubber the worn colour moves
# with the tint. Each one is a material named BASE#hex, rebuilt with the library.
HEX_BASES = ("FA_Paint_Cream", "FA_Paint_Blue", "FA_Paint_Green", "FA_Paint_RustRed", "FA_Steel_Dark",
             "FA_Steel_Bare", "FA_Pipe", "FA_Pipe_Flange", "FA_Iron_Rusty", "FA_Copper", "FA_Brass",
             "FA_Concrete", "FA_Rubber", "FA_Stone", "FA_Brick")
_LIBRARY_ARGS = {"edge": None, "weathering": None}


def _lab(h):
    """sRGB hex to CIELAB (D65)."""
    r, g, b = hex_lin(h)
    x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883
    f = [t ** (1 / 3) if t > 216 / 24389 else (24389 / 27 * t + 16) / 116 for t in (x, y, z)]
    return 116 * f[1] - 16, 500 * (f[0] - f[1]), 200 * (f[1] - f[2])


def _lab_hex(lab):
    L, a, b = lab
    fy = (L + 16) / 116
    fx, fz = fy + a / 500, fy - b / 200
    x, y, z = [t ** 3 if t ** 3 > 216 / 24389 else (116 * t - 16) / (24389 / 27) for t in (fx, fy, fz)]
    x, z = x * 0.95047, z * 1.08883
    lin = (3.2406 * x - 1.5372 * y - 0.4986 * z, -0.9689 * x + 1.8758 * y + 0.0415 * z,
           0.0557 * x - 0.2040 * y + 1.0570 * z)
    srgb = [12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055 for c in (max(0.0, v) for v in lin)]
    return "#" + "".join("%02x" % round(min(1.0, max(0.0, c)) * 255) for c in srgb)


def parse_hex(key):
    """'#4f6b3a' -> ('#4f6b3a', None); 'brass#c49a50' -> ('#c49a50', 'brass'); else None."""
    key = str(key).strip()
    base, sep, h = key.rpartition("#")
    if not sep or len(h) != 6 or any(c not in "0123456789abcdefABCDEF" for c in h):
        return None
    return "#" + h.lower(), (base or None)


def hex_base(h):
    """The library paint nearest to h, lightness at half weight."""
    L, a, b = _lab(h)

    def d(name):
        L2, a2, b2 = _lab(MATERIALS[name][0])
        return (0.5 * (L - L2)) ** 2 + (a - a2) ** 2 + (b - b2) ** 2
    return min((n for n in HEX_BASES if n.startswith("FA_Paint")), key=d)


def hex_recipe(h, base=None):
    """(material name, MATERIALS-style row) for a hex colour on a base (FA_* name, or nearest)."""
    base = base or hex_base(h)
    if base not in HEX_BASES:
        raise ValueError(f"{base}{h}: a hex colour goes on one of {', '.join(HEX_BASES)}")
    paint, bare, rust, wear, rust_amt, rough, metal = MATERIALS[base]
    if not base.startswith("FA_Paint"):          # bare surfaces wear to a lighter shade of themselves
        p, q, n = _lab(paint), _lab(bare), _lab(h)
        bare = _lab_hex(tuple(q[i] + n[i] - p[i] for i in range(3)))
    return f"{base}{h}", (h, bare, rust, wear, rust_amt, rough, metal)


def hex_material(h, base=None):
    """The material for a hex colour, made with the library's current edge and weathering settings."""
    name, row = hex_recipe(h, base)
    mat = bpy.data.materials.get(name)
    if mat is not None and mat.get("fa_hex") == h:
        return mat
    mat = _weathered_material(name, *row, _LIBRARY_ARGS["edge"], _LIBRARY_ARGS["weathering"])
    mat["fa_hex"], mat["fa_hex_base"] = h, name[:-len(h)]
    mat.use_fake_user = True
    return mat


def create_material_library(edge_highlights=None, weathering=None):
    """(Re)build the FA_* materials. edge_highlights overrides keys of EDGE_HIGHLIGHTS,
    weathering keys of WEATHERING."""
    _LIBRARY_ARGS.update(edge=edge_highlights, weathering=weathering)
    made = []
    for name, (paint, bare, rust, wear, rust_amt, rough, metal) in MATERIALS.items():
        made.append(_weathered_material(name, paint, bare, rust, wear, rust_amt, rough, metal, edge_highlights,
                                        weathering))
    bpy.data.materials["FA_Mask"]["fa_mask"] = True
    for name, (across, tones) in PIPE_TONES.items():
        made.append(_pipe_material(name, across, tones))
    made.append(_hazard_material(edge_highlights, weathering))
    for name, (color, strength) in LAMPS.items():
        made.append(_lamp_material(name, color, strength))
    for m in [m for m in bpy.data.materials if m.get("fa_hex")]:
        name, row = hex_recipe(m["fa_hex"], m["fa_hex_base"])
        made.append(_weathered_material(name, *row, edge_highlights, weathering))
    for m in made:
        m.use_fake_user = True
    log(f"material library: {', '.join(m.name for m in made)}")
    return made


def _hazard_material(edge_highlights=None, weathering=None):
    """Yellow/black diagonal hazard stripes, grimed like the rest."""
    base = _weathered_material("FA_Hazard", "#d9a520", "#8f8a80", "#5a3a24", 0.6, 0.3, 0.6, 0.0, edge_highlights,
                               weathering)
    nt = base.node_tree
    N, L = nt.nodes, nt.links
    coord = next(n for n in N if n.bl_idname == "ShaderNodeTexCoord")
    paint = N["FA_Paint"]
    wave = N.new("ShaderNodeTexWave")
    wave.location = (-650, 120)
    wave.wave_type = "BANDS"
    wave.bands_direction = "DIAGONAL"
    wave.wave_profile = "SAW"
    wave.inputs["Scale"].default_value = 2.2
    L.new(coord.outputs["Object"], wave.inputs["Vector"])
    step = N.new("ShaderNodeMath")
    step.operation = "GREATER_THAN"
    step.inputs[1].default_value = 0.5
    step.location = (-450, 120)
    L.new(wave.outputs["Fac"], step.inputs[0])
    stripes = N.new("ShaderNodeMix")
    stripes.data_type = "RGBA"
    stripes.location = (-300, 120)
    L.new(step.outputs[0], stripes.inputs[0])
    sock(stripes.inputs, "A").default_value = (*hex_lin("#d9a520"), 1.0)
    sock(stripes.inputs, "B").default_value = (*hex_lin("#1a1714"), 1.0)
    for link in list(paint.outputs[0].links):
        L.new(sock(stripes.outputs, "Result"), link.to_socket)
    return base


# --------------------------------------------------------------------------------------------
# Pass configuration
# --------------------------------------------------------------------------------------------
def iter_layer_collections(lc):
    for child in lc.children:
        yield child
        yield from iter_layer_collections(child)


def set_collection_roles(view_layer, roles, default_role):
    """roles: {collection name: 'visible'|'holdout'|'indirect'|'exclude'} (children inherit)."""
    def walk(lc, inherited):
        for child in lc.children:
            name = child.collection.name
            if name == RIG_COLLECTION:
                child.exclude, child.holdout, child.indirect_only = False, False, False
                continue
            role = roles.get(name, inherited)
            # never exclude a parent whose children are wanted; give it the child's role instead
            child.exclude = role == "exclude" and not _has_wanted_descendant(child, roles)
            child.holdout = role == "holdout"
            child.indirect_only = role == "indirect"
            walk(child, role)
    walk(view_layer.layer_collection, default_role)


def _has_wanted_descendant(lc, roles):
    for c in iter_layer_collections(lc):
        if roles.get(c.collection.name, "exclude") != "exclude":
            return True
    return False


class EmissionState:
    """Scales every emission strength (Principled 'Emission Strength', Emission 'Strength')."""

    def __init__(self):
        self.orig = {}
        self.pipe_links = []
        for mat in bpy.data.materials:
            if not mat.node_tree:
                continue
            for n in mat.node_tree.nodes:
                # Pipe mouths use a linked emitter for baked daylight. Leaving it
                # active in glow adds daylight twice and lights the pipes at night.
                if mat.name in PIPE_TONES and n.bl_idname == "ShaderNodeEmission":
                    strength = n.inputs["Strength"]
                    if strength.is_linked:
                        self.pipe_links.append((mat.node_tree, strength.links[0].from_socket,
                                                strength, strength.default_value))
                for key in ("Emission Strength", "Strength") if n.bl_idname in (
                        "ShaderNodeBsdfPrincipled", "ShaderNodeEmission") else ():
                    s = n.inputs.get(key)
                    if s is not None and not s.is_linked and hasattr(s, "default_value"):
                        self.orig[(mat.name, n.name, key)] = s.default_value

    def scale(self, factor, glow=False):
        for tree, source, strength, value in self.pipe_links:
            if glow and strength.is_linked:
                tree.links.remove(strength.links[0])
                strength.default_value = 0
            elif not glow and not strength.is_linked:
                strength.default_value = value
                tree.links.new(source, strength)
        for (m, n, key), v in self.orig.items():
            bpy.data.materials[m].node_tree.nodes[n].inputs[key].default_value = v * factor

    def restore(self):
        self.scale(1.0)


def holdout_material():
    mat = bpy.data.materials.get("FA_Holdout") or bpy.data.materials.new("FA_Holdout")
    nt = node_tree_of(mat)
    nt.nodes.clear()
    h = nt.nodes.new("ShaderNodeHoldout")
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(h.outputs[0], out.inputs["Surface"])
    return mat


def mask_shade_material():
    mat = bpy.data.materials.get("FA_MaskShade") or bpy.data.materials.new("FA_MaskShade")
    nt = node_tree_of(mat)
    nt.nodes.clear()
    d = nt.nodes.new("ShaderNodeBsdfDiffuse")
    d.inputs["Color"].default_value = (0.8, 0.8, 0.8, 1.0)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(d.outputs[0], out.inputs["Surface"])
    return mat


def is_mask_material(mat):
    return mat is not None and (bool(mat.get("fa_mask")) or mat.name.upper().startswith("MASK")
                                or mat.name.startswith("FA_Mask"))


class MaskSwap:
    """Mask pass: mask materials -> white diffuse (keeps shading), everything else -> holdout."""

    def __init__(self, objects):
        self.slots, self.added = {}, []
        hold, shade = holdout_material(), mask_shade_material()
        for obj in objects:
            if obj.type not in {"MESH", "CURVE", "SURFACE", "META", "FONT"}:
                continue
            if obj.name.startswith("FA_"):
                continue
            if len(obj.material_slots) == 0:
                if obj.data not in self.added:      # meshes can be shared between objects
                    obj.data.materials.append(hold)
                    self.added.append(obj.data)
                continue
            for i, slot in enumerate(obj.material_slots):
                owner = obj if slot.link == "OBJECT" else obj.data
                key = (owner.as_pointer(), i)
                if key in self.slots:
                    continue
                self.slots[key] = (owner, i, slot.material, slot.link)
                new = shade if is_mask_material(slot.material) else hold
                if slot.link == "OBJECT":
                    obj.material_slots[i].material = new
                else:
                    obj.data.materials[i] = new

    def restore(self):
        for owner, i, mat, link in self.slots.values():
            if link == "OBJECT":
                # object-linked slot: find any object with that owner
                owner.material_slots[i].material = mat
            else:
                owner.materials[i] = mat
        for data in self.added:
            data.materials.pop()


class GroundShadowSwap:
    """Shadow pass: objects tagged `fa_no_ground_shadow` stop blocking the sun. Only for this
    pass: turning visible_shadow off for good also hides an object from the contact-AO rays.
    A fluid connection stub (blender/fakit/parts.py `port`) carries the tag. It stands south of
    where it shows, so its shadow would fall past the tile edge, where vanilla's shadows end."""

    def __init__(self, objects):
        self.objects = [o for o in objects if o.get("fa_no_ground_shadow") and o.visible_shadow]
        for o in self.objects:
            o.visible_shadow = False

    def restore(self):
        for o in self.objects:
            o.visible_shadow = True


# --------------------------------------------------------------------------------------------
# Form passes: what the packer's paint-over masks follow (AO and height passes, FFF-146, FFF-336)
# --------------------------------------------------------------------------------------------
FORM_PASSES = ("normal", "ao", "height", "id")


class FormPasses:
    """A main layer also writes the model's form for every frame, beside the image, as
    `<layer>__passes/<direction>/<frame>_<name>.png`:

    normal  world normal as 8-bit RGB, n * 0.5 + 0.5 (the shading normal: bevels included)
    ao      ambient occlusion within `pass_ao_distance` metres, 8-bit grey (1 = open)
    height  height above the ground, 16-bit grey, 65535 at `pass_height_m`
    id      object number, 16-bit grey, 0 where no object is

    Cycles gathers them in the same render, and a compositor File Output node writes them. The
    packer builds its Multiply and Screen masks from them, so contrast follows form rather than
    the colours of rust, grime or grain (tools/spritesheet.py form_masks). A scene that already
    has a compositor keeps it and writes no passes: the packer then reads the image instead."""

    def __init__(self, scene, cfg):
        self.scene, self.vl = scene, bpy.context.view_layer
        self.ok = getattr(scene, "compositing_node_group", False) is None     # Blender 5.0+ compositor API
        if not self.ok:
            log("no form passes: " + ("the scene has its own compositor" if hasattr(scene, "compositing_node_group")
                                      else "they need Blender 5.0 or later") + " (the packer reads the image instead)")
            return
        vl = self.vl
        self.flags = {k: getattr(vl, k) for k in ("use_pass_normal", "use_pass_position",
                                                  "use_pass_ambient_occlusion", "use_pass_object_index")}
        for k in self.flags:
            setattr(vl, k, True)
        ls = scene.world.light_settings
        self.ao_distance, ls.distance = ls.distance, cfg["pass_ao_distance"]
        self.use_comp, scene.render.use_compositing = scene.render.use_compositing, True
        self.index = {}
        for n, obj in enumerate(sorted(scene.objects, key=lambda o: o.name)):   # same numbers every run
            self.index[obj.name] = obj.pass_index
            obj.pass_index = n % 65535 + 1
        tree = bpy.data.node_groups.new("FA_FormPasses", "CompositorNodeTree")
        N, L = tree.nodes, tree.links
        rl = N.new("CompositorNodeRLayers")
        rl.layer = vl.name
        fo = N.new("CompositorNodeOutputFile")
        fo.format.media_type = "IMAGE"
        fo.format.file_format = "PNG"
        fo.format.color_mode = "RGB"
        fo.format.color_depth = "8"
        fo.save_as_render = False                       # data, not colour: no view transform

        def math(op, a, b, clamp=False):
            m = N.new("ShaderNodeMath")
            m.operation, m.use_clamp = op, clamp
            L.new(a, m.inputs[0])
            m.inputs[1].default_value = b
            return m.outputs[0]

        enc = N.new("ShaderNodeVectorMath")
        enc.operation = "MULTIPLY_ADD"
        enc.inputs[1].default_value = enc.inputs[2].default_value = (0.5, 0.5, 0.5)
        L.new(rl.outputs["Normal"], enc.inputs[0])
        z = N.new("ShaderNodeSeparateXYZ")
        L.new(rl.outputs["Position"], z.inputs[0])
        sources = {"normal": enc.outputs[0], "ao": rl.outputs["Ambient Occlusion"],
                   "height": math("DIVIDE", z.outputs["Z"], float(cfg["pass_height_m"]), clamp=True),
                   "id": math("DIVIDE", rl.outputs["Object Index"], 65535.0)}
        for name in FORM_PASSES:
            item = fo.file_output_items.new("VECTOR" if name == "normal" else "FLOAT", name)
            if name != "normal":
                item.override_node_format = True
                item.format.media_type = "IMAGE"
                item.format.file_format = "PNG"
                item.format.color_mode = "BW"
                item.format.color_depth = "8" if name == "ao" else "16"
            L.new(sources[name], fo.inputs[name])
        self.tree, self.out = tree, fo
        scene.compositing_node_group = tree

    def frame(self, folder, i):
        """Name the passes of the next render: folder/<i>_<name>.png."""
        if self.ok:
            self.out.directory = folder
            self.out.file_name = f"{i:04d}_"

    def restore(self):
        if not self.ok:
            return
        self.scene.compositing_node_group = None
        bpy.data.node_groups.remove(self.tree)
        self.scene.render.use_compositing = self.use_comp
        self.scene.world.light_settings.distance = self.ao_distance
        for k, v in self.flags.items():
            setattr(self.vl, k, v)
        for name, v in self.index.items():
            obj = bpy.data.objects.get(name)
            if obj is not None:
                obj.pass_index = v


def form_pass_meta(rig, cfg):
    """What the packer needs to read the passes: the camera's axes and the sun's direction in
    world space (normals are world normals), and the height scale."""
    cam = rig["camera"].rotation_euler.to_matrix()     # neither has a parent; matrix_world may be stale
    sun = rig["sun"].rotation_euler.to_matrix() @ Vector((0.0, 0.0, 1.0))     # towards the sun
    return {"names": list(FORM_PASSES), "height_m": float(cfg["pass_height_m"]),
            "ao_distance": float(cfg["pass_ao_distance"]),
            "camera_axes": [list(cam.col[0]), list(cam.col[1]), list(cam.col[2])],   # right, up, back
            "sun": list(sun.normalized())}


# --------------------------------------------------------------------------------------------
# Frozen pass (blender/frost.py): Factorio's frozen_patch, lit like the main pass
# --------------------------------------------------------------------------------------------
FROZEN_LIGHTING = {"frozen": "main", "cover": "main"}


class FrozenPass:
    """Renders a 'frozen' layer as two sub-passes: the frozen look and its coverage."""

    def __init__(self, scene, cfg, layer):
        import importlib.util
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "frost.py")
        spec = importlib.util.spec_from_file_location("fa_frost", path)
        frost = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(frost)
        self.scene = scene
        self.state = frost.FrostState(scene, layer.get("collections") or [], cfg.get("frozen"))
        pivot = bpy.data.objects.get(cfg["pivot"])
        if self.state.icicles is not None and pivot is not None:     # turn with the model
            self.state.icicles.parent = pivot
            self.state.icicles.matrix_parent_inverse = pivot.matrix_world.inverted()
        self.subpasses = [("frozen", layer["name"]), ("cover", layer["name"] + "__cover")]
        vs = scene.view_settings
        self.view = vs.view_transform
        self.cover_srgb = True

    def enter(self, p):
        """Call after configure_pass: cover values must reach the PNG unchanged."""
        vs = self.scene.view_settings
        self.state.mode("cover" if p == "cover" else "look")
        if p == "cover":
            vs.look, vs.exposure = "None", 0.0
            try:
                vs.view_transform = "Raw"
                self.cover_srgb = False
            except TypeError:
                self.cover_srgb = True
        else:
            vs.view_transform = self.view

    def close(self):
        self.scene.view_settings.view_transform = self.view
        self.state.restore()


# --------------------------------------------------------------------------------------------
# Remnants (blender/wreck.py): the destroyed building, rendered from a throwaway copy of the scene
# --------------------------------------------------------------------------------------------
def wreck_scene(scene, cfg):
    """Turn the loaded model into its wreck (Wreck collection) before a remnants render. The
    render process never saves, so the .blend keeps the intact model."""
    import importlib.util
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wreck.py")
    spec = importlib.util.spec_from_file_location("fa_wreck", path)
    wreck = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(wreck)
    stats = wreck.wreck(scene, merged_config(cfg))
    scene["fa_wreck"] = json.dumps(stats)
    return stats


def wants_contact_ao(cfg, layer):
    return layer["pass"] == "main" and layer.get("contact_ao", cfg["contact_ao"] and not layer.get("holdout"))


def configure_pass(scene, rig, cfg, layer, emission, p=None):
    """p overrides layer['pass']; 'ao' is the internal contact-AO sub-pass of main layers."""
    p = FROZEN_LIGHTING.get(p or layer["pass"], p or layer["pass"])
    if p not in PASSES + ("ao",):
        raise ValueError(f"unknown pass '{p}' (use one of {PASSES})")
    sun, ground = rig["sun"], rig["ground"]
    bg = scene.world.node_tree.nodes["Background"]
    vs = scene.view_settings
    catcher = p in ("shadow", "integration", "ao")

    # World light everywhere except shadow/glow; the sun only where direct light matters.
    bg.inputs["Strength"].default_value = cfg["world_strength"] if p in ("main", "mask", "integration", "ao") else 0.0
    sun.hide_render = p in ("glow", "integration", "ao")
    # The ground always blocks light from below and bounces warm light, but the camera only
    # sees it in the shadow pass (as a shadow catcher) and the AO passes (as a black
    # "1 - ambient occlusion" mask with a hard distance limit). Main sprites stay clean.
    ground.hide_render = p == "glow"
    ground.visible_camera = catcher
    ground.is_shadow_catcher = p == "shadow"
    if p in ("ao", "integration"):
        dist = cfg["contact_ao_distance"] if p == "ao" else cfg["integration_distance"]
        ground.data.materials[0] = ground_ao_material(dist)
    else:
        ground.data.materials[0] = ground_material(cfg)
    scene.render.film_transparent = p != "glow"
    scene.render.image_settings.color_mode = "RGB" if p == "glow" else "RGBA"
    if p in ("main", "mask"):
        vs.look = cfg["look"] if cfg["look"] else "None"
        vs.exposure = cfg["exposure"]
    else:
        vs.look = "None"
        vs.exposure = 0.0
    # The night spill pass contains only light reflected by real surfaces.
    # Existing indicators already have their own working glow layer.
    strength = cfg["main_emission"] if p == "main" else 0.0
    if p == "glow" and not layer.get("lights_only"):
        strength = 1.0
    emission.scale(strength, glow=p == "glow")

    wanted = layer.get("collections") or []
    held = layer.get("holdout") or []
    roles = {}
    for name in wanted:
        roles[name] = "indirect" if catcher else "visible"
    for name in held:
        roles[name] = "indirect" if catcher else "holdout"
    for name in list(roles):
        if bpy.data.collections.get(name) is None:
            raise ValueError(f"layer '{layer['name']}': collection '{name}' does not exist")
    set_collection_roles(bpy.context.view_layer, roles, "exclude" if wanted else
                         ("indirect" if catcher else "visible"))


def default_layers():
    has_glow = any(m.get("fa_glow") for m in bpy.data.materials if m.users > (1 if m.use_fake_user else 0))
    has_mask = any(is_mask_material(m) for m in bpy.data.materials if m.users > (1 if m.use_fake_user else 0))
    layers = [{"name": "main", "pass": "main"}, {"name": "shadow", "pass": "shadow"}]
    if has_glow:
        layers.append({"name": "glow", "pass": "glow"})
    if has_mask:
        layers.append({"name": "mask", "pass": "mask"})
    return layers


# --------------------------------------------------------------------------------------------
# Rendering
# --------------------------------------------------------------------------------------------
def direction_mode(cfg):
    n = int(cfg["directions"])
    if cfg["direction_mode"] != "auto":
        return cfg["direction_mode"]
    if n == 1:
        return "single"
    return "4way" if n in (2, 4) else "rotated"


def layer_frames(scene, cfg, layer):
    fr = layer.get("frames", cfg.get("frames"))
    base = cfg.get("frames") or [scene.frame_start, scene.frame_end]
    if fr == "still":
        f = layer.get("still_frame", base[0])
        return [f, f]
    if fr is None:
        return list(base)
    return [int(fr[0]), int(fr[1])]


def moving_border(scene, camera, layer, frames, margin_px=16):
    """Canvas region (x0, y0, x1, y1 in 0..1) covering everything `layer` shows over `frames`,
    or None to render the whole canvas. Cycles spends most of an animation frame outside it."""
    wanted = layer.get("collections") or []
    held = layer.get("holdout") or []
    names = {o.name for c in wanted if c not in held for o in bpy.data.collections[c].all_objects}
    xs, ys = [], []
    for f in frames:
        scene.frame_set(f)
        for inst in bpy.context.evaluated_depsgraph_get().object_instances:
            obj = inst.object
            source = (inst.parent if inst.is_instance else obj).original
            if wanted and source.name not in names:
                continue
            if obj.type == "VOLUME" or obj.original.particle_systems:
                return None                  # their bounds don't cover what they draw
            if obj.type not in ("MESH", "CURVE", "CURVES", "SURFACE", "FONT", "META", "POINTCLOUD"):
                continue
            for corner in obj.bound_box:
                p = world_to_camera_view(scene, camera, inst.matrix_world @ Vector(corner))
                xs.append(p.x)
                ys.append(p.y)
    if not xs:
        return None
    mx, my = margin_px / scene.render.resolution_x, margin_px / scene.render.resolution_y
    return (max(min(xs) - mx, 0.0), max(min(ys) - my, 0.0),
            min(max(xs) + mx, 1.0), min(max(ys) + my, 1.0))


def render_entity(cfg, out_dir, only=None, scene=None):
    scene = scene or bpy.context.scene
    cfg = merged_config(cfg)
    rig = setup_rig(scene, cfg)
    layers = cfg.get("layers") or default_layers()
    if only:
        layers = [l for l in layers if l["name"] in only]
    out_dir = os.path.abspath(bpy.path.abspath(out_dir))
    os.makedirs(out_dir, exist_ok=True)

    n_dir = int(cfg["directions"])
    mode = direction_mode(cfg)
    pivot = bpy.data.objects.get(cfg["pivot"])
    if n_dir > 1 and (pivot is None or not pivot.children):
        raise RuntimeError(f"{n_dir} directions requested but '{cfg['pivot']}' has no children: "
                           "parent the model to it so it can be rotated")
    pivot_rot = pivot.rotation_euler.z if pivot else 0.0

    emission = EmissionState()
    lc_state = {lc.collection.name: (lc.exclude, lc.holdout, lc.indirect_only)
                for lc in iter_layer_collections(bpy.context.view_layer.layer_collection)}
    frame0 = scene.frame_current
    r = scene.render
    border0 = (r.use_border, r.use_crop_to_border, r.border_min_x, r.border_min_y,
               r.border_max_x, r.border_max_y)
    loose = [o.name for o in scene.collection.objects if not o.name.startswith("FA_") and o.type != "EMPTY"]
    if loose:
        log(f"WARNING: objects directly in the Scene Collection are always rendered: {loose}")

    manifest_path = os.path.join(out_dir, "manifest.json")
    manifest = {}
    if only and os.path.exists(manifest_path):
        with open(manifest_path) as f:
            manifest = json.load(f)
    w_px, h_px = canvas_px(cfg)
    manifest.update({
        "version": 1,
        "entity": cfg["name"],
        "tiles": cfg["tiles"],
        "px_per_tile": px_per_tile(cfg),
        "supersample": int(cfg["supersample"]),
        "canvas_px": [w_px, h_px],
        "center_px": [w_px / 2.0, h_px / 2.0],
        "anchor": cfg["anchor"],
        "directions": n_dir,
        "direction_mode": mode,
        "animation_speed": cfg["animation_speed"],
        "blender": bpy.app.version_string,
    })
    if cfg.get("remnants") is not None:          # a corpse sprite: the packer bakes its shadow in
        manifest["remnants"] = json.loads(scene.get("fa_wreck", "{}"))
    entries = {l["name"]: l for l in manifest.get("layers", [])}
    for layer in (cfg.get("layers") or layers):     # flags are config, not render output: keep
        if layer["name"] in entries:                # them current for layers --only leaves alone
            entries[layer["name"]]["flags"] = layer.get("flags", {})

    t0 = time.time()
    pass_dirs = {}
    if cfg["passes"]:
        manifest["form_passes"] = form_pass_meta(rig, cfg)
    try:
        for layer in layers:
            fs, fe = layer_frames(scene, cfg, layer)
            count = fe - fs + 1
            # a main layer with contact AO renders twice: clean body, then ground-only AO
            subpasses = [(layer["pass"], layer["name"])]
            if wants_contact_ao(cfg, layer):
                subpasses.append(("ao", layer["name"] + "__ao"))
            frozen = FrozenPass(scene, cfg, layer) if layer["pass"] == "frozen" else None
            if frozen:
                subpasses = frozen.subpasses
            for p, subdir in subpasses:
                configure_pass(scene, rig, cfg, layer, emission, p)
                if frozen:
                    frozen.enter(p)
                mask_swap = MaskSwap(list(scene.objects)) if p == "mask" else None
                casters = GroundShadowSwap(list(scene.objects)) if p == "shadow" else None
                form = FormPasses(scene, cfg) if p == "main" and not frozen and cfg["passes"] else None
                if form and form.ok:
                    pass_dirs[layer["name"]] = subdir + "__passes"
                try:
                    for k in range(n_dir):
                        if pivot is not None:
                            pivot.rotation_euler.z = pivot_rot - 2.0 * math.pi * k / n_dir
                        depth = cfg["tiles"][1] if (mode != "4way" or k % 2 == 0) else cfg["tiles"][0]
                        place_camera(rig["camera"], cfg, depth)
                        # an animation only needs the part of the canvas it moves in
                        box = (moving_border(scene, rig["camera"], layer, range(fs, fe + 1))
                               if p == "main" and count > 1 else None)
                        r.use_border, r.use_crop_to_border = box is not None, False
                        if box:
                            r.border_min_x, r.border_min_y, r.border_max_x, r.border_max_y = box
                        for i, f in enumerate(range(fs, fe + 1)):
                            scene.frame_set(f)
                            scene.render.filepath = os.path.join(out_dir, subdir, str(k), f"{i:04d}.png")
                            if form:
                                form.frame(os.path.join(out_dir, subdir + "__passes", str(k)), i)
                            bpy.ops.render.render(write_still=True)
                        log(f"{subdir:>14} [{p}] dir {k + 1}/{n_dir}: {count} frame(s) "
                            f"({time.time() - t0:.0f}s elapsed)")
                finally:
                    if mask_swap:
                        mask_swap.restore()
                    if casters:
                        casters.restore()
                    if form:
                        form.restore()
                    if frozen and subdir == subpasses[-1][1]:
                        frozen.close()
            entries[layer["name"]] = {
                "name": layer["name"],
                "pass": layer["pass"],
                "frames": [fs, fe],
                "frame_count": count,
                "path": layer["name"],
                "ao_path": layer["name"] + "__ao" if len(subpasses) > 1 and not frozen else None,
                "passes_path": pass_dirs.get(layer["name"]),
                **({"cover_path": subpasses[1][1], "cover_srgb": frozen.cover_srgb} if frozen else {}),
                "collections": layer.get("collections"),
                "holdout": layer.get("holdout"),
                "flags": layer.get("flags", {}),
            }
    finally:
        emission.restore()
        (r.use_border, r.use_crop_to_border, r.border_min_x, r.border_min_y,
         r.border_max_x, r.border_max_y) = border0
        for lc in iter_layer_collections(bpy.context.view_layer.layer_collection):
            if lc.collection.name in lc_state:
                lc.exclude, lc.holdout, lc.indirect_only = lc_state[lc.collection.name]
        if pivot is not None:
            pivot.rotation_euler.z = pivot_rot
        place_camera(rig["camera"], cfg, cfg["tiles"][1])
        rig["sun"].hide_render = False
        rig["ground"].hide_render = False
        rig["ground"].visible_camera = True
        rig["ground"].is_shadow_catcher = True
        rig["ground"].data.materials[0] = ground_material(cfg)
        scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = cfg["world_strength"]
        scene.render.film_transparent = True
        scene.render.image_settings.color_mode = "RGBA"
        scene.frame_set(frame0)

    order = [l["name"] for l in (cfg.get("layers") or layers)]
    manifest["layers"] = sorted(entries.values(), key=lambda e: order.index(e["name"]) if e["name"] in order else 99)
    with open(manifest_path, "w") as f:
        json.dump(manifest, f, indent=2)
    log(f"done in {time.time() - t0:.0f}s -> {manifest_path}")
    return manifest_path


# --------------------------------------------------------------------------------------------
# UI (add-on)
# --------------------------------------------------------------------------------------------
class FA_Props(bpy.types.PropertyGroup):
    tiles_w: bpy.props.IntProperty(name="Width (tiles)", default=3, min=1, max=32)
    tiles_d: bpy.props.IntProperty(name="Depth (tiles)", default=3, min=1, max=32)
    supersample: bpy.props.IntProperty(name="Supersample", default=2, min=1, max=4)
    anchor: bpy.props.EnumProperty(name="Anchor", items=[
        ("footprint", "Building footprint", "South edge sits on the bottom of the tile square"),
        ("center", "Centre", "Vehicles, turrets, units: sprite centred on the entity position")])
    config_path: bpy.props.StringProperty(name="Config", subtype="FILE_PATH")
    out_dir: bpy.props.StringProperty(name="Output", subtype="DIR_PATH", default="//renders/")


def _ui_cfg(context):
    p = context.scene.fa_props
    cfg = {}
    if p.config_path and os.path.exists(bpy.path.abspath(p.config_path)):
        with open(bpy.path.abspath(p.config_path)) as f:
            cfg = json.load(f)
    else:
        cfg = {"tiles": [p.tiles_w, p.tiles_d], "supersample": p.supersample, "anchor": p.anchor}
    return cfg


class FA_OT_setup(bpy.types.Operator):
    bl_idname = "factorio.setup_rig"
    bl_label = "Build / Update Rig"
    bl_description = "Create the Factorio camera, sun, ground catcher and tile guides"

    def execute(self, context):
        setup_rig(context.scene, _ui_cfg(context))
        return {"FINISHED"}


class FA_OT_materials(bpy.types.Operator):
    bl_idname = "factorio.materials"
    bl_label = "Add Factorio Materials"

    def execute(self, context):
        create_material_library()
        return {"FINISHED"}


class FA_OT_render(bpy.types.Operator):
    bl_idname = "factorio.render_layers"
    bl_label = "Render All Layers"
    bl_description = "Render every layer/direction/frame (blocks the UI until done)"

    def execute(self, context):
        render_entity(_ui_cfg(context), context.scene.fa_props.out_dir, scene=context.scene)
        return {"FINISHED"}


class FA_PT_panel(bpy.types.Panel):
    bl_label = "Factorio Sprite Rig"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Factorio"

    def draw(self, context):
        p = context.scene.fa_props
        col = self.layout.column(align=True)
        col.prop(p, "tiles_w")
        col.prop(p, "tiles_d")
        col.prop(p, "supersample")
        col.prop(p, "anchor")
        self.layout.operator("factorio.setup_rig", icon="CAMERA_DATA")
        self.layout.operator("factorio.materials", icon="MATERIAL")
        self.layout.separator()
        self.layout.prop(p, "config_path")
        self.layout.prop(p, "out_dir")
        self.layout.operator("factorio.render_layers", icon="RENDER_ANIMATION")


CLASSES = (FA_Props, FA_OT_setup, FA_OT_materials, FA_OT_render, FA_PT_panel)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    bpy.types.Scene.fa_props = bpy.props.PointerProperty(type=FA_Props)


def unregister():
    del bpy.types.Scene.fa_props
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)


# --------------------------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------------------------
def _cli(argv):
    import argparse
    ap = argparse.ArgumentParser(prog="factorio_rig.py", description="Factorio sprite rig")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("setup", "render", "materials"):
        s = sub.add_parser(name)
        s.add_argument("--config", help="entity JSON config (see examples/)")
        s.add_argument("--tiles", nargs=2, type=int)
        s.add_argument("--canvas", nargs=2, type=float)
        s.add_argument("--supersample", type=int)
        s.add_argument("--samples", type=int)
        s.add_argument("--anchor", choices=["footprint", "center"])
        s.add_argument("--device", choices=["auto", "cpu"])
        s.add_argument("--save", action="store_true", help="save the .blend afterwards")
        if name == "render":
            s.add_argument("--out", required=True, help="output folder for frames + manifest.json")
            s.add_argument("--only", help="comma-separated layer names to (re)render")
            s.add_argument("--frames", nargs=2, type=int, help="override frame range (testing)")
            s.add_argument("--quick", action="store_true", help="draft quality: 16 samples, no supersample")
    a = ap.parse_args(argv)

    cfg = {}
    if a.config:
        with open(a.config) as f:
            cfg = json.load(f)
    for key in ("tiles", "canvas", "supersample", "samples", "anchor", "device"):
        v = getattr(a, key, None)
        if v is not None:
            cfg[key] = v
    if a.cmd == "render":
        if a.frames:
            cfg["frames"] = a.frames
        if a.quick:
            cfg["samples"], cfg["supersample"] = 16, 1

    if a.cmd == "materials":
        create_material_library(cfg.get("edge_highlights"), cfg.get("weathering"))
    elif a.cmd == "setup":
        setup_rig(bpy.context.scene, cfg)
    elif a.cmd == "render":
        if cfg.get("remnants") is not None:
            if a.save:
                raise SystemExit("a remnants render turns the model into its wreck: never --save it")
            wreck_scene(bpy.context.scene, cfg)
        render_entity(cfg, a.out, only=a.only.split(",") if a.only else None)
    if a.save:
        save_blend()
        log("saved", bpy.data.filepath)


if __name__ == "__main__":
    if "--" in sys.argv:
        _cli(sys.argv[sys.argv.index("--") + 1:])
    else:
        register()
