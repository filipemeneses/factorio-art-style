"""What the add-on knows about a hand-made scene: which objects render in which role, what is
wrong with it, its render configs, and the output folder tools/kit.py and tools/score.py read.

Output folder (default //factorio/ beside the .blend), the same layout tools/kit.py uses for a
spec, so NAME.json stands in for a spec:

    NAME.json                       entity file: name, kind, tiles, directions, handmade: true
    build/NAME.render.json          render config (NAME-pedestal.render.json for turrets)
    build/NAME.report.json          configs, canvas, checks
    build/NAME.blend                snapshot of the scene that was rendered
    build/renders/                  manifest.json + LAYER/DIRECTION/FRAME.png (renders-pedestal/)
    build/look/, build/NAME-look.png   the last preview
"""
import json
import math
import os
import re
import shutil

import bpy
from mathutils import Vector

from .deps import RIG_SCRIPT, fr, layout

ROLES = (layout.STATIC, layout.MOVING, layout.BASE)
RENDERABLE = {"MESH", "CURVE", "SURFACE", "META", "FONT"}
FOOTPRINT_TOL = 0.06               # m, as the kit's layout check
PREVIEW_IMAGE = "Factorio Preview"
PREVIEW_BG = (92 / 255, 82 / 255, 66 / 255)    # dirt, as tools/kit.py look
SHADOW_OPACITY = 0.5               # about how dark the engine draws draw_as_shadow sprites
AO_LEVELS, AO_STRENGTH = (0.02, 0.70), 0.85    # tools/spritesheet.py defaults for contact AO


class UserError(Exception):
    """Something the artist fixes in the scene or the panel; shown as an operator error."""


# ---------------------------------------------------------------------------------------------
# Settings, names, paths
# ---------------------------------------------------------------------------------------------
def entity_name(s):
    name = re.sub(r"[^a-z0-9_-]+", "-", s.entity_name.strip().lower()).strip("-")
    return name or "my-entity"


def tiles(s):
    return [int(s.tiles_w), int(s.tiles_d)]


def quality(s, draft):
    """Render overrides: the panel's quality, or the rig's --quick draft."""
    return {"samples": 16, "supersample": 1} if draft else {"samples": int(s.samples),
                                                              "supersample": int(s.supersample)}


class Paths:
    def __init__(self, s):
        raw = s.out_dir or "//factorio/"
        if raw.startswith("//") and not bpy.data.filepath:
            raise UserError("Save the .blend first, or pick an absolute output folder")
        self.name = entity_name(s)
        self.dir = os.path.abspath(bpy.path.abspath(raw))
        self.build = os.path.join(self.dir, "build")
        self.entity = os.path.join(self.dir, self.name + ".json")
        self.blend = os.path.join(self.build, self.name + ".blend")
        self.report = os.path.join(self.build, self.name + ".report.json")
        self.look = os.path.join(self.build, "look")
        self.look_png = os.path.join(self.build, self.name + "-look.png")

    def config(self, suffix):
        return os.path.join(self.build, f"{self.name}{suffix}.render.json")

    def renders(self, suffix):
        return os.path.join(self.build, "renders" + suffix)


def pack_command(entity_file):
    name = os.path.splitext(os.path.basename(entity_file))[0]
    return f'python tools/kit.py pack "{entity_file}" --mod mods/{name}'


# ---------------------------------------------------------------------------------------------
# Collections and objects
# ---------------------------------------------------------------------------------------------
def roles_for(kind):
    return ROLES if kind == "turret" else ROLES[:2]


def in_scene(scene, coll):
    return coll == scene.collection or coll in scene.collection.children_recursive


def ensure_collections(scene, kind):
    """Create the role collections the kind needs; returns the names it created."""
    made = []
    for role in roles_for(kind):
        coll = bpy.data.collections.get(role)
        if coll is None:
            coll = bpy.data.collections.new(role)
            made.append(role)
        if not in_scene(scene, coll):
            scene.collection.children.link(coll)
    return made


def role_collection(scene, role):
    coll = bpy.data.collections.get(role)
    return coll if coll is not None and in_scene(scene, coll) else None


def role_objects(scene, role, types=RENDERABLE):
    coll = role_collection(scene, role)
    return [o for o in coll.all_objects if o.type in types] if coll else []


def is_rig_object(o):
    return o.name.startswith("FA_")


def loose_objects(scene):
    """Renderable objects in no role collection: they don't render."""
    placed = {o for role in ROLES for o in role_objects(scene, role)}
    return [o for o in scene.objects
            if o.type in RENDERABLE and not is_rig_object(o) and not o.hide_render and o not in placed]


def pivot():
    return bpy.data.objects.get(fr.DEFAULTS["pivot"])


def ensure_pivot(scene):
    """FA_Pivot, the empty the rig turns for multi-direction renders (setup_rig makes the same)."""
    pv = pivot()
    if pv is None:
        pv = bpy.data.objects.new(fr.DEFAULTS["pivot"], None)
        pv.empty_display_type = "ARROWS"
        scene.collection.objects.link(pv)
    return pv


def under(obj, ancestor):
    p = obj.parent
    while p is not None:
        if p == ancestor:
            return True
        p = p.parent
    return False


def with_descendants(objs):
    out = []
    for o in objs:
        for x in (o, *o.children_recursive):
            if x not in out:
                out.append(x)
    return out


def assign_role(scene, objs, role, kind):
    """Move objects (and their children) into the role's collection. Their top objects hang
    from FA_Pivot (Static, Moving: they turn for multi-direction renders) or are taken off it
    (Base: a turret's pedestal never turns). Returns the objects moved."""
    ensure_collections(scene, "turret" if role == layout.BASE else kind)
    coll = bpy.data.collections[role]
    objs = [o for o in with_descendants(objs) if not is_rig_object(o)]
    for o in objs:
        for c in list(o.users_collection):
            if c != coll:
                c.objects.unlink(o)
        if o.name not in coll.objects:
            coll.objects.link(o)
    fix_parenting(scene, objs, role)
    return objs


def fix_parenting(scene, objs, role):
    pv = ensure_pivot(scene)
    moved = set(objs)
    for o in objs:
        if o.parent is not None and o.parent in moved:
            continue                                   # follows its parent
        if role == layout.BASE:
            if under(o, pv):                           # detach it where it stands
                mw = o.matrix_world.copy()
                o.parent = None
                o.matrix_world = mw
        elif o.parent is None:
            o.parent = pv
            o.matrix_parent_inverse = pv.matrix_world.inverted()


# ---------------------------------------------------------------------------------------------
# Materials
# ---------------------------------------------------------------------------------------------
def materials_of(objs):
    return {s.material for o in objs for s in o.material_slots if s.material}


def _emissions(mat):
    """(strength socket, colour socket) of every Principled BSDF / Emission node."""
    if mat is None or not mat.node_tree:
        return
    for n in mat.node_tree.nodes:
        if n.bl_idname == "ShaderNodeBsdfPrincipled":
            yield n.inputs.get("Emission Strength"), n.inputs.get("Emission Color")
        elif n.bl_idname == "ShaderNodeEmission":
            yield n.inputs.get("Strength"), n.inputs.get("Color")


def glows(mat):
    """Does the material light up? (FA_Lamp_*, fa_glow, or any emission that is on)"""
    if mat is None:
        return False
    if mat.get("fa_glow") or mat.name.startswith("FA_Lamp"):
        return True
    for strength, color in _emissions(mat):
        if strength is None:
            continue
        lit = strength.is_linked or strength.default_value > 0
        coloured = color is None or color.is_linked or max(color.default_value[:3]) > 0
        if lit and coloured:
            return True
    return False


def emission_driven(mat):
    """Emission strength fed by nodes: the rig can't switch it off in the main sprite."""
    return any(s is not None and s.is_linked for s, _ in _emissions(mat))


# ---------------------------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------------------------
def object_bounds(o):
    """World AABB from the object's bound box (cheap: no depsgraph, fine for panel checks)."""
    pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
    return layout.aabb(pts)


def _names(objs, n=3):
    names = [o.name for o in objs[:n]]
    return ", ".join(names) + (f" and {len(objs) - n} more" if len(objs) > n else "")


def check(scene, s):
    """[(level, message, fix)] with level error | warning | info and fix = (operator, kwargs,
    label) or None. Errors stop a render."""
    kind = s.kind
    out = []
    static, moving = role_objects(scene, layout.STATIC), role_objects(scene, layout.MOVING)
    head = static + moving
    base = role_objects(scene, layout.BASE)
    if not head:
        out.append(("error", "Nothing to render: put the model in the Static collection "
                             "(animated parts in Moving)", None))
    if kind == "turret" and not base:
        out.append(("error", "A turret needs its pedestal in the Base collection", None))
    if kind != "turret" and base:
        out.append(("warning", f"Base only renders for turrets: {_names(base)} won't render", None))
    loose = loose_objects(scene)
    if loose:
        out.append(("warning", f"Outside Static/Moving, so not rendered: {_names(loose)}",
                    ("factorio_art.assign_role", {"role": layout.STATIC, "loose": True}, "Move them to Static")))
    n_dir = int(s.directions)
    if kind == "building" and n_dir not in (1, 2, 4):
        out.append(("error", "A building renders in 1 or 4 directions", None))
    pv = pivot()
    if n_dir > 1:
        off = [o for o in head if pv is None or not under(o, pv)]
        if off:
            out.append(("error", f"Not under FA_Pivot, so they won't turn: {_names(off)}",
                        ("factorio_art.fix_parenting", {}, "Parent to FA_Pivot")))
    if kind == "turret" and pv is not None:
        turning = [o for o in base if under(o, pv)]
        if turning:
            out.append(("error", f"Pedestal parts under FA_Pivot would turn with the head: {_names(turning)}",
                        ("factorio_art.fix_parenting", {}, "Take them off FA_Pivot")))
    if moving and scene.frame_end <= scene.frame_start:
        out.append(("warning", "Moving has objects but the scene's frame range is one frame", None))
    lights = [o for role in ROLES for o in role_objects(scene, role, {"LIGHT"})]
    if lights:
        out.append(("warning", f"Lights in the model change the measured lighting (the rig has its own "
                               f"sun): {_names(lights)}", None))
    mats = materials_of(head + base)
    driven = sorted(m.name for m in mats if emission_driven(m))
    if driven:
        out.append(("warning", f"Emission strength driven by nodes in {', '.join(driven[:3])}: it can't be "
                               "switched off, so it lights the main sprite too", None))
    if head and not any(fr.is_mask_material(m) for m in mats):
        out.append(("info", "No mask material (FA_Mask or a name starting with MASK): nothing takes the "
                            "player's tint", None))
    if kind == "building" and head:
        W, D = tiles(s)
        over = []
        for o in head:
            lo, hi = object_bounds(o)
            excess = max(-W / 2 - lo.x, hi.x - W / 2, -D / 2 - lo.y, hi.y - D / 2)
            if excess > FOOTPRINT_TOL:
                over.append((excess, o))
        if over:
            over.sort(key=lambda t: -t[0])
            out.append(("warning", f"Sticks out of the {W}x{D} footprint by up to {over[0][0]:.2f} m: "
                                   f"{_names([o for _, o in over])}", None))
    return out


# ---------------------------------------------------------------------------------------------
# Render configs
# ---------------------------------------------------------------------------------------------
def sample_frames(frames, n=8):
    a, b = frames
    if a >= b:
        return [a]
    return sorted({int(round(a + (b - a) * i / (n - 1))) for i in range(n)})


def boxes(scene, objs, frames):
    """One world box per object, grown over the sampled frames (animated parts move)."""
    if not objs:
        return []
    acc = {o.name: [] for o in objs}
    cur = scene.frame_current
    try:
        for f in frames:
            if scene.frame_current != f:
                scene.frame_set(f)
            dg = bpy.context.evaluated_depsgraph_get()
            for o in objs:
                bb = layout.world_bounds([o], dg) if o.type in {"MESH", "CURVE"} else object_bounds(o)
                if bb:
                    acc[o.name] += list(bb)
    finally:
        if scene.frame_current != cur:
            scene.frame_set(cur)
    return [layout.aabb(pts) for pts in acc.values() if pts]


def configs(scene, s, draft=False):
    """({suffix: render config}, info) for the scene as it is now."""
    kind = s.kind
    static, moving = role_objects(scene, layout.STATIC), role_objects(scene, layout.MOVING)
    base = role_objects(scene, layout.BASE) if kind == "turret" else []
    if not static and not moving:
        raise UserError("Nothing to render: put the model in the Static collection")
    animated = bool(moving)
    frames = [scene.frame_start, scene.frame_end if animated else scene.frame_start]
    head_boxes = boxes(scene, static, [frames[0]]) + boxes(scene, moving, sample_frames(frames))
    base_boxes = boxes(scene, base, [frames[0]])
    head_mats, base_mats = materials_of(static + moving), materials_of(base)
    lamps = sorted(m.name for m in head_mats if glows(m))
    mask = any(fr.is_mask_material(m) for m in head_mats)
    base_mask = any(fr.is_mask_material(m) for m in base_mats)
    n_obj = len(static) + len(moving) + len(base)
    top = max((hi.z for _, hi in head_boxes + base_boxes), default=0.0)
    try:
        cfgs, bounds = layout.render_configs(
            entity_name(s), kind, tiles(s), head_boxes, base_boxes, animated=animated, frames=frames,
            glow=bool(lamps), mask=mask, base_mask=base_mask, directions=int(s.directions),
            animation_speed=float(s.animation_speed), overrides=quality(s, draft))
        if kind == "building" and s.frozen:
            layout.add_frozen(cfgs, kind, True, animated=animated)
        if kind == "building" and s.remnants:
            w, d = tiles(s)
            layout.add_remnants(cfgs, entity_name(s), kind, tiles(s), True,
                                footprint=[-w / 2, -d / 2, w / 2, d / 2], overrides=quality(s, draft))
    except ValueError as e:
        raise UserError(str(e)) from e
    if not s.canvas_auto:
        cfgs[""]["canvas"] = [int(s.canvas_w), int(s.canvas_h)]
    return cfgs, {"bounds": bounds, "lamps": lamps, "mask": mask or base_mask, "frames": frames,
                  "animated": animated, "objects": n_obj, "height_m": round(top, 2)}


def rig_config(scene, s):
    """Config for (re)building the rig in the viewport: the main render config when there is
    a model, else just the footprint."""
    try:
        return configs(scene, s, draft=False)[0][""]
    except UserError:
        return {"tiles": tiles(s), "anchor": "footprint" if s.kind == "building" else "center",
                **quality(s, False)}


# ---------------------------------------------------------------------------------------------
# Output folder
# ---------------------------------------------------------------------------------------------
def _read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")


def write_outputs(scene, s, paths, cfgs, info, issues):
    for suffix, cfg in cfgs.items():
        _write_json(paths.config(suffix), cfg)
    main = cfgs[""]
    entity = _read_json(paths.entity)      # keep what the artist added: title, pack, prototype ...
    entity.update({
        "name": paths.name,
        "kind": s.kind,
        "tiles": tiles(s),
        "directions": int(main.get("directions", 1)),
        "loop": info["frames"][1] - info["frames"][0] + 1,
        "animation_speed": float(s.animation_speed),
        "handmade": True,
    })
    if any(L["pass"] == "frozen" for L in main["layers"]):
        entity.setdefault("frozen", True)       # the mod then gives it heating_energy
    else:
        entity.pop("frozen", None)
    if layout.REMNANTS_SUFFIX in cfgs:
        entity.setdefault("remnants", True)     # the mod then gets its own corpse
    else:
        entity.pop("remnants", None)
    _write_json(paths.entity, entity)
    _write_json(paths.report, {
        "name": paths.name,
        "kind": s.kind,
        "tiles": tiles(s),
        "source": "factorio_art add-on",
        "blend": bpy.data.filepath,
        "loop": entity["loop"],
        "objects": info["objects"],
        "objects_per_tile": round(info["objects"] / (s.tiles_w * s.tiles_d), 1),
        "height_m": info["height_m"],
        "canvas": main["canvas"],
        "configs": sorted(cfgs),
        "directions": entity["directions"],
        "screen_bounds": info["bounds"],
        "lamps": info["lamps"],
        "mask": info["mask"],
        "loops": [],
        "issues": [{"level": lv, "part": None, "message": m} for lv, m, _ in issues if lv != "info"],
        "notes": [m for lv, m, _ in issues if lv == "info"],
    })


def save_snapshot(paths):
    """Save a copy of the scene as build/NAME.blend: what background renders and
    `tools/kit.py render NAME.json` read. The open file and its path stay as they are."""
    os.makedirs(paths.build, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=paths.blend, copy=True, compress=True)


def clear_render_dir(path):
    """Remove an earlier render (stale frames would be packed). Only folders of layer
    subfolders and a manifest are removed; anything else means the folder isn't ours."""
    if not os.path.isdir(path):
        return
    for entry in os.listdir(path):
        if entry != "manifest.json" and not os.path.isdir(os.path.join(path, entry)):
            raise UserError(f"{path} holds files the add-on didn't write ({entry}): pick another output folder")
    shutil.rmtree(path)


def render_count(cfg):
    """Renders (sub-passes x directions) the rig logs for a config, for progress."""
    m = fr.merged_config(cfg)
    return sum((2 if fr.wants_contact_ao(m, layer) else 1) * int(m["directions"]) for layer in m["layers"])


def rig_command(paths, suffix):
    """The command tools/kit.py runs to render a config."""
    return [bpy.app.binary_path, paths.blend, "-b", "--python-exit-code", "1", "--python", RIG_SCRIPT,
            "--", "render", "--config", paths.config(suffix), "--out", paths.renders(suffix)]


def prepare_render(scene, s):
    """Check the scene, write the entity file, configs and report, set the rig up and save the
    snapshot. Returns (paths, configs); raises UserError on the first error."""
    issues = check(scene, s)
    errors = [m for lv, m, _ in issues if lv == "error"]
    if errors:
        raise UserError(errors[0])
    paths = Paths(s)
    ensure_collections(scene, s.kind)
    cfgs, info = configs(scene, s, draft=s.draft)
    write_outputs(scene, s, paths, cfgs, info, issues)
    fr.setup_rig(scene, cfgs[""])
    save_snapshot(paths)
    return paths, cfgs


def render_inline(scene, paths, cfgs):
    """Render every config in this Blender (blocks until done). The remnants render breaks the
    model apart, so it runs on the saved snapshot in a background Blender instead."""
    import subprocess
    for suffix, cfg in cfgs.items():
        out = paths.renders(suffix)
        clear_render_dir(out)
        if cfg.get("remnants") is not None:
            done = subprocess.run(rig_command(paths, suffix), capture_output=True, text=True, errors="replace")
            if done.returncode:
                tail = "\n".join((done.stdout + done.stderr).strip().splitlines()[-8:])
                raise UserError(f"remnants render failed:\n{tail}")
            continue
        fr.render_entity(cfg, out, scene=scene)
    fr.setup_rig(scene, cfgs[""])


def background_steps(paths, cfgs):
    """([(label, command)], expected renders) for rendering the snapshot in a background
    Blender, after clearing the earlier frames."""
    steps = []
    for suffix in cfgs:
        clear_render_dir(paths.renders(suffix))
        steps.append((f"rendering {paths.name}{suffix}", rig_command(paths, suffix)))
    return steps, sum(render_count(c) for c in cfgs.values())


# ---------------------------------------------------------------------------------------------
# Preview: one direction, first frame, composited like the game (shadow, contact AO, body)
# ---------------------------------------------------------------------------------------------
def preview(scene, s, paths, direction=0, draft=True):
    cfgs, _ = configs(scene, s, draft)
    main = cfgs[""]
    n = int(main.get("directions", 1))
    k = int(direction) % n
    mode = fr.direction_mode(fr.merged_config(main))
    pv = pivot()
    rot0 = pv.rotation_euler.z if pv else 0.0
    outs = []
    try:
        for suffix in sorted(cfgs, reverse=True):          # '-pedestal' first: it is drawn under the head
            if cfgs[suffix].get("remnants") is not None:   # a separate sprite, not part of the look
                continue
            c = json.loads(json.dumps(cfgs[suffix]))
            c["layers"] = [dict(layer, frames="still") for layer in c["layers"] if layer["pass"] in ("main", "shadow")]
            c["directions"] = 1
            c.pop("direction_mode", None)
            turn = suffix == "" and n > 1
            if turn and mode == "4way" and k % 2:
                c["tiles"] = [c["tiles"][1], c["tiles"][0]]
            out = os.path.join(paths.look, "r" + suffix)
            clear_render_dir(out)
            if pv is not None:
                pv.rotation_euler.z = rot0 - 2.0 * math.pi * k / n if turn else rot0
            fr.render_entity(c, out, scene=scene)
            outs.append(out)
    finally:
        if pv is not None:
            pv.rotation_euler.z = rot0
        fr.setup_rig(scene, dict(main, **quality(s, s.draft)))
    return composite_preview(outs, paths.look_png)


def _load_rgba(path):
    import numpy as np
    img = bpy.data.images.load(path, check_existing=False)
    try:
        w, h = img.size
        px = np.empty(w * h * 4, np.float32)
        img.pixels.foreach_get(px)
    finally:
        bpy.data.images.remove(img)
    return px.reshape(h, w, 4)


def composite_preview(render_dirs, png_path):
    """Composite the first frame of the rendered layers over dirt and save png_path. Returns
    the Blender image. Close to what the packer's preview shows, without its contrast pass."""
    import numpy as np
    shadows, bodies, ss = [], [], 1
    for d in render_dirs:
        man = _read_json(os.path.join(d, "manifest.json"))
        ss = int(man.get("supersample", 1))
        for layer in man.get("layers", []):
            frame = os.path.join(d, layer["path"], "0", "0000.png")
            if not os.path.exists(frame):
                continue
            if layer["pass"] == "shadow":
                shadows.append(_load_rgba(frame))
            elif layer["pass"] == "main":
                if layer.get("ao_path"):
                    bodies.append(("ao", _load_rgba(os.path.join(d, layer["ao_path"], "0", "0000.png"))))
                bodies.append(("body", _load_rgba(frame)))
    imgs = [im for im in shadows] + [im for _, im in bodies]
    if not imgs:
        raise UserError("The preview rendered nothing visible")
    H, W = max(im.shape[0] for im in imgs), max(im.shape[1] for im in imgs)
    out = np.empty((H, W, 3), np.float32)
    out[:] = PREVIEW_BG

    def centred(im):
        full = np.zeros((H, W, 4), np.float32)
        y, x = (H - im.shape[0]) // 2, (W - im.shape[1]) // 2
        full[y:y + im.shape[0], x:x + im.shape[1]] = im
        return full

    for im in shadows:
        a = centred(im)[..., 3:4] * SHADOW_OPACITY
        out *= 1 - a
    for kind, im in bodies:
        im = centred(im)
        if kind == "ao":
            lo, hi = AO_LEVELS
            a = np.clip((im[..., 3:4] - lo) / (hi - lo), 0, 1) * AO_STRENGTH
            out *= 1 - a
        else:
            a = im[..., 3:4]
            out = out * (1 - a) + im[..., :3] * a
    if ss > 1:
        H2, W2 = H // ss, W // ss
        out = out[:H2 * ss, :W2 * ss].reshape(H2, ss, W2, ss, 3).mean(axis=(1, 3))
        H, W = H2, W2
    rgba = np.concatenate([out, np.ones((H, W, 1), np.float32)], axis=2)
    img = bpy.data.images.get(PREVIEW_IMAGE)
    if img is not None and tuple(img.size) != (W, H):
        bpy.data.images.remove(img)
        img = None
    if img is None:
        img = bpy.data.images.new(PREVIEW_IMAGE, W, H, alpha=False)
    img.pixels.foreach_set(rgba.ravel())
    img.update()
    os.makedirs(os.path.dirname(png_path), exist_ok=True)
    img.filepath_raw = png_path
    img.file_format = "PNG"
    img.save()
    return img
