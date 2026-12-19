"""Scene conventions shared by the spec compiler (fakit.compiler) and the Blender add-on
(blender/addon): the collections that hold a model, the canvas that fits it, and the layers
rendered for each kind of entity. Pure geometry and dicts; the only Blender use is reading
evaluated bounds.

Collections:
    Static   everything that never moves                       -> base / shadow / mask layers
    Moving   animated parts                                    -> anim layer
    Base     turrets only: the pedestal, which never rotates   -> the "-pedestal" config
Kinds: building (footprint-anchored, 1 or 4 directions), turret (centred head in N rotated
directions over a still pedestal), vehicle (centred, N rotated directions).
"""
import math

import bpy
from mathutils import Matrix, Vector

STATIC, MOVING, BASE = "Static", "Moving", "Base"
KINDS = ("building", "turret", "vehicle")
SIN45 = math.sqrt(0.5)
SHADOW_COT = 1.0 / math.tan(math.radians(50.0))      # sun elevation 50 deg -> shadow length / height
CANVAS_MARGIN = 0.4                                     # tiles around the projected bounds
DEFAULT_DIRECTIONS = {"building": 1, "turret": 64, "vehicle": 64}


def box_corners(lo, hi):
    return [Vector((x, y, z)) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]


def aabb(points):
    xs, ys, zs = zip(*[(p.x, p.y, p.z) for p in points])
    return Vector((min(xs), min(ys), min(zs))), Vector((max(xs), max(ys), max(zs)))


def world_bounds(objs, depsgraph=None):
    """AABB of evaluated mesh/curve geometry of objs (modifiers applied), or None."""
    depsgraph = depsgraph or bpy.context.evaluated_depsgraph_get()
    pts = []
    for o in objs:
        if o.type not in {"MESH", "CURVE"}:
            continue
        ev = o.evaluated_get(depsgraph)
        mw = ev.matrix_world
        if o.type == "CURVE":
            # an evaluated curve's bound_box is padded by 1 m on every side: measure its mesh
            me = ev.to_mesh()
            if me is not None and len(me.vertices):
                vs = [mw @ v.co for v in me.vertices]
                pts += list(aabb(vs))
            ev.to_mesh_clear()
            continue
        if o.get("fa_vertex_bounds"):
            # A turned tapered mesh no longer occupies its rear box corners.
            pts.extend(mw @ v.co for v in ev.data.vertices)
        else:
            pts += [mw @ Vector(c) for c in ev.bound_box]
    return aabb(pts) if pts else None


# ---------------------------------------------------------------------------------------------
# Canvas
# ---------------------------------------------------------------------------------------------
def projected_bounds(boxes, kind, tiles, rotated=False):
    """Screen-space bounds (tiles) of boxes [(lo, hi), ...] and their shadows, relative to the
    camera target. rotated: the model spins about z (64-direction renders), so sweep the
    corners around."""
    ty = 0.0 if kind != "building" else (math.sqrt(2.0) - 1.0) / 2.0 * tiles[1]
    xs, ys = [], []
    corners = [c for lo, hi in boxes for c in box_corners(lo, hi)]
    if rotated:
        corners = [Matrix.Rotation(2 * math.pi * k / 16, 3, "Z") @ c for c in corners for k in range(16)]
    for c in corners:
        xs.append(c.x)
        ys.append((c.y - ty) * SIN45 + c.z * SIN45)
        xs.append(c.x + c.z * SHADOW_COT)                       # shadow on the ground, east
        ys.append((c.y + c.z * SHADOW_COT * 0.05 - ty) * SIN45)
    return min(xs), max(xs), min(ys), max(ys)


def fit_canvas(boxes, kind, tiles, rotated=False):
    """Smallest whole-tile canvas [w, h] centred on the entity that holds the boxes and their
    shadows, plus the bounds it was fitted to."""
    x0, x1, y0, y1 = projected_bounds(boxes, kind, tiles, rotated)
    hw = max(-x0, x1) + CANVAS_MARGIN
    hh = max(-y0, y1) + CANVAS_MARGIN
    return [math.ceil(hw * 2), math.ceil(hh * 2)], {"x": [round(x0, 2), round(x1, 2)],
                                                    "y": [round(y0, 2), round(y1, 2)]}


# ---------------------------------------------------------------------------------------------
# Render configs (the JSON blender/factorio_rig.py renders from)
# ---------------------------------------------------------------------------------------------
def base_config(name, kind, tiles, canvas, layers, frames, animation_speed=0.5, overrides=None):
    cfg = {
        "name": name,
        "tiles": tiles,
        "canvas": canvas,
        "supersample": 2,
        "samples": 96,
        "anchor": "footprint" if kind == "building" else "center",
        "frames": list(frames),
        "animation_speed": float(animation_speed),
        "layers": layers,
    }
    for k, v in (overrides or {}).items():
        cfg[k] = v
    return cfg


def building_layers(animated, glow, mask, effects=()):
    """Still base, animated moving parts, shadow, glow, mask."""
    layers = [{"name": "base", "pass": "main", "collections": [STATIC], "frames": "still"}]
    if animated:
        layers.append({"name": "anim", "pass": "main", "collections": [MOVING], "holdout": [STATIC]})
    # Independent clocks must not cut holes in one another. Composite process
    # effects last and only use the fixed structure for occlusion.
    for mode in ("ambient", "working", "vapor"):
        if mode in effects:
            flags = {"working_visualisation": True, "constant_speed": True}
            flags["always_draw" if mode == "ambient" else "fadeout"] = True
            if mode == "vapor":
                flags["soften_px"] = 1.35
            layers.append({"name": mode, "pass": "main", "collections": [mode.title()],
                           "holdout": [STATIC], "flags": flags})
    solids = [STATIC, MOVING] + (["Ambient"] if "ambient" in effects else [])
    layers.append({"name": "shadow", "pass": "shadow", "collections": solids, "frames": "still"})
    if glow:
        layers.append({"name": "glow", "pass": "glow", "collections": solids, "frames": "still",
                       "flags": {"working_visualisation": True, "fadeout": True}})
    if "fire" in effects:   # furnace mouths' flames (fakit/fire.py), animated over the steady glow
        layers.append({"name": "fire", "pass": "glow", "collections": ["Fire"], "holdout": solids,
                       "flags": {"working_visualisation": True, "fadeout": True}})
    if "service" in effects:
        layers.append({"name": "service", "pass": "glow", "collections": solids + ["ServiceLights"],
                       "frames": "still", "lights_only": True,
                       "flags": {"working_visualisation": True, "fadeout": True, "draw_as_light": True}})
    if mask:
        layers.append({"name": "mask", "pass": "mask", "collections": [STATIC],
                       "holdout": [MOVING] if animated else [], "frames": "still"})
    return layers


POOLS = "Pools"


def cover_pools(configs):
    """Pools under a ring patch (fakit/water.py) sit in POOLS. Every pass that sees the ambient
    effects sees them, and the ambient layer draws them. The working layer, where the patch
    plays on the same constant clock, leaves them out and holds the ambient effects out: plants
    still shade the water under the patch, and hide it where they stand in front."""
    for cfg in configs.values():
        for layer in cfg["layers"]:
            if "Ambient" in (layer.get("collections") or []):
                layer["collections"] = layer["collections"] + [POOLS]
            if layer["name"] == "working":
                layer["holdout"] = list(layer.get("holdout") or []) + ["Ambient"]
    return configs


def render_configs(name, kind, tiles, head_boxes, base_boxes=(), *, animated, frames, glow, mask,
                   base_mask=False, directions=None, animation_speed=0.5, overrides=None, effects=()):
    """{suffix: config}, bounds. Buildings and vehicles have one config (suffix ''); turrets add
    '-pedestal' for the Base collection.

    head_boxes: [(lo, hi)] of everything that renders in the main config (for a turret, the
    head only). glow / mask: whether those boxes carry emissive or mask materials; base_mask the
    same for a turret's pedestal. frames: [first, last] of the animation loop."""
    if kind not in KINDS:
        raise ValueError(f"kind must be building, turret or vehicle, not '{kind}'")
    if kind == "building":
        canvas, bounds = fit_canvas(head_boxes, kind, tiles)
        cfg = base_config(name, kind, tiles, canvas, building_layers(animated, glow, mask, effects), frames,
                          animation_speed, overrides)
        cfg["directions"] = int(directions or DEFAULT_DIRECTIONS[kind])
        return {"": cfg}, bounds
    n_dir = int(directions or DEFAULT_DIRECTIONS[kind])
    canvas, bounds = fit_canvas(head_boxes, kind, tiles, rotated=True)
    cols = [STATIC, MOVING] if animated else [STATIC]
    layers = [{"name": "main", "pass": "main", "collections": cols}]
    if kind == "turret":
        layers[0]["holdout"] = [BASE]
    layers.append({"name": "shadow", "pass": "shadow", "collections": cols, "frames": "still"})
    if glow:
        layers.append({"name": "glow", "pass": "glow", "collections": cols, "frames": "still"})
    if mask:
        layers.append({"name": "mask", "pass": "mask", "collections": cols, "frames": "still"})
    cfg = base_config(name, kind, tiles, canvas, layers, frames, animation_speed, overrides)
    cfg.update({"directions": n_dir, "direction_mode": "rotated"})
    out = {"": cfg}
    if kind == "turret":
        if not base_boxes:
            raise ValueError("a turret needs a pedestal (the Base collection) under its head")
        bcanvas, _ = fit_canvas(base_boxes, kind, tiles)
        blayers = [{"name": "base", "pass": "main", "collections": [BASE], "frames": "still"},
                   {"name": "shadow", "pass": "shadow", "collections": [BASE], "frames": "still"}]
        if base_mask:
            blayers.append({"name": "mask", "pass": "mask", "collections": [BASE], "frames": "still"})
        bcfg = base_config(name, kind, tiles, bcanvas, blayers, frames, animation_speed, overrides)
        bcfg.update({"name": name + "-pedestal", "directions": 1, "frames": [1, 1]})
        out["-pedestal"] = bcfg
    return out, bounds


# ---------------------------------------------------------------------------------------------
# Frozen patch (Space Age): drawn over the whole building while it is frozen
# ---------------------------------------------------------------------------------------------
FROZEN = "Frozen"
FROZEN_KEYS = {"snow", "frost", "icicles", "icicle_length", "max_icicles", "shelter", "wilt", "seed",
               "debug", "heating"}


def frozen_settings(value):
    """The spec's `frozen:` value as a dict ({} for true), or None when it is absent or false."""
    if value in (None, False):
        return None
    if value is True:
        return {}
    if not isinstance(value, dict):
        raise ValueError("frozen must be true or a mapping of settings")
    unknown = set(value) - FROZEN_KEYS
    if unknown:
        raise ValueError(f"frozen: unknown setting(s) {sorted(unknown)}; use {sorted(FROZEN_KEYS)}")
    for key, v in value.items():
        if key in ("snow", "frost", "shelter", "wilt") and not 0 <= float(v) <= 1:
            raise ValueError(f"frozen.{key} must be between 0 and 1")
    return dict(value)


def add_frozen(configs, kind, value, *, animated=False, effects=()):
    """Append a still 'frozen' layer (blender/frost.py) to a building's config. It renders the
    structure as the game shows it frozen, from the first frame. Production effects come along
    so falling water can freeze in place; spray, steam and lamps (frost role 'skip') stay out.

    Always-drawn layers lose constant_speed, as in vanilla: they then follow the machine's own
    clock, which reset_animation_when_frozen puts back to the first frame, the one the patch
    is drawn from. With constant_speed they keep moving under the patch (seen on Aquilo)."""
    settings = frozen_settings(value)
    if settings is None:
        return configs
    if kind != "building":
        raise ValueError("frozen patches are wired for buildings only (turrets and vehicles have "
                         "no frozen_patch in the game)")
    cols = [STATIC] + ([MOVING] if animated else []) + [m.title() for m in ("ambient", "working")
                                                         if m in effects]
    for cfg in configs.values():
        for layer in cfg["layers"]:
            flags = layer.get("flags") or {}
            if flags.get("always_draw"):
                flags.pop("constant_speed", None)
        cfg["layers"].append({"name": "frozen", "pass": "frozen", "collections": cols + [FROZEN],
                              "frames": "still"})
        cfg["frozen"] = {k: v for k, v in settings.items() if k != "heating"}
    return configs


# ---------------------------------------------------------------------------------------------
# Remnants: the corpse the game leaves when the building is destroyed
# ---------------------------------------------------------------------------------------------
WRECK = "Wreck"
REMNANTS_SUFFIX = "-remnants"
REMNANTS_KEYS = {"seed", "stump", "pieces", "spread", "tilt", "crumble", "rubble", "scorch", "char",
                 "blast", "stains", "frames", "height"}
UNIT_KEYS = ("crumble", "scorch", "char", "blast", "stains")


def remnants_settings(value):
    """The spec's `remnants:` value as a dict ({} for true), or None when absent or false."""
    if value in (None, False):
        return None
    if value is True:
        return {}
    if not isinstance(value, dict):
        raise ValueError("remnants must be true or a mapping of settings")
    unknown = set(value) - REMNANTS_KEYS
    if unknown:
        raise ValueError(f"remnants: unknown setting(s) {sorted(unknown)}; use {sorted(REMNANTS_KEYS)}")
    for key, v in value.items():
        if key == "seed":
            continue
        if not isinstance(v, (int, float)) or isinstance(v, bool):
            raise ValueError(f"remnants.{key} must be a number")
        if key == "spread":
            if not -1 <= v <= 3:        # negative: an outline inside the footprint
                raise ValueError("remnants.spread must be between -1 and 3 tiles")
        elif v < 0:
            raise ValueError(f"remnants.{key} must be a number of at least 0")
        if key in UNIT_KEYS and v > 1:
            raise ValueError(f"remnants.{key} must be between 0 and 1")
    if "frames" in value and int(value["frames"]) and int(value["frames"]) < 30:
        raise ValueError("remnants.frames: give the heap at least 30 frames to settle (0 skips physics)")
    return dict(value)


def add_remnants(configs, name, kind, tiles, value, *, footprint, depth_scale=1.0, overrides=None):
    """Add a '-remnants' config: the still corpse sprite of the destroyed building, rendered by
    blender/wreck.py from the same model. footprint: [x0, y0, x1, y1] of the tile footprint in
    model metres; depth_scale: metres per tile north-south (sqrt 2 with `layout: tiles`).

    Its canvas holds the footprint, the spread of the heap, the blast mark around it and a
    heap up to `height` metres (2.5 by default) with its shadow."""
    settings = remnants_settings(value)
    if settings is None:
        return configs
    if kind != "building":
        raise ValueError("remnants are wired for buildings only (turret and vehicle corpses need "
                         "their own layout)")
    # the heap's spread, what slides past it as it settles and the blast halo around it
    spread = max(0.0, float(settings.get("spread", -0.3))) + 1.6
    x0, y0, x1, y1 = footprint
    lo = Vector((x0 - spread, y0 - spread * depth_scale, 0.0))
    hi = Vector((x1 + spread, y1 + spread * depth_scale, float(settings.get("height", 2.5))))
    canvas, _ = fit_canvas([(lo, hi)], kind, tiles)
    layers = [{"name": "remnants", "pass": "main", "collections": [WRECK], "frames": "still"},
              {"name": "shadow", "pass": "shadow", "collections": [WRECK], "frames": "still"}]
    cfg = base_config(name + REMNANTS_SUFFIX, kind, tiles, canvas, layers, [1, 1], 0.5, overrides)
    cfg["directions"] = 1
    cfg["remnants"] = {**{k: v for k, v in settings.items() if k != "height"},
                       "footprint": [round(v, 4) for v in footprint], "depth_scale": depth_scale}
    configs[REMNANTS_SUFFIX] = cfg
    return configs
