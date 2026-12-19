"""Compile a building spec (dict, from YAML/JSON) into a Blender scene ready for factorio_rig.

    result = compile_spec(spec, blockout=False)

Scene layout produced:
    FA_Rig          camera, sun, ground (factorio_rig.setup_rig)
    FA_Pivot        empty every part hangs from (rotated for 4-direction and 64-direction renders)
    Static          everything that never moves        -> base / shadow / mask layers
    Moving          animated objects and their children -> anim layer
    Base            turrets only: parts with `base: true`, hung from FA_Base, which never rotates

Kinds:
    building   footprint-anchored, 1 or 4 directions, base + anim layers
    turret     centred; a still pedestal (Base) plus a head rendered in N rotated directions
    vehicle    centred; the whole model rendered in N rotated directions
Turret heads and vehicles face north (+y) in the spec: direction 0 is north, then clockwise.

Coordinates in a spec: metres = tiles. Origin = centre of the footprint on the ground.
x = east, y = north, z = up. The camera looks north from the south, 45 degrees down.
"""
import math

import bpy
from mathutils import Euler, Matrix, Vector

from . import geo, layout, parts
# bounds and canvas fitting are shared with the Blender add-on (blender/addon)
from .layout import SIN45, world_bounds  # noqa: F401 (world_bounds is part of this module's API)
from .layout import aabb as _aabb
from .layout import box_corners as _box_corners

FACES = ("top", "south", "north", "east", "west")
FACE_ROT = {"south": 0.0, "north": math.pi, "east": math.pi / 2, "west": -math.pi / 2}


class SpecError(ValueError):
    pass


# ---------------------------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------------------------
def _descendants(obj):
    out = [obj]
    for c in obj.children:
        out += _descendants(c)
    return out


def _move_to(obj, coll):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    coll.objects.link(obj)


# ---------------------------------------------------------------------------------------------
# Compiler
# ---------------------------------------------------------------------------------------------
def effect_layer(part):
    """Keep vapor out of the sharp working layer shared by splashes and machinery."""
    mode = part.get("playback")
    if mode == "working" and part.get("type") == "mist" and part.get("profile") == "plume":
        return "vapor"
    return mode


class Compiler:
    def __init__(self, spec, blockout=False):
        self.spec = spec
        self.blockout = blockout
        self.name = spec.get("name") or "fa-entity"
        self.kind = spec.get("kind", "building")
        self.tiles = [float(v) for v in spec.get("tiles", [3, 3])]
        self.tile_layout = spec.get("layout") == "tiles"
        self.loop = int(spec.get("loop", 32))
        self.parts = {}        # id -> {"spec", "root", "lo", "hi", "objects", "motions", "face", ...}
        self.motions = []
        self.notes = []
        self.issues = []       # (level, part, message)
        self.smoke = []
        self.scene = bpy.context.scene

    # -- issues ---------------------------------------------------------------------------------
    def warn(self, part, msg):
        self.issues.append(("warning", part, msg))

    def error(self, part, msg):
        self.issues.append(("error", part, msg))

    # -- setup ----------------------------------------------------------------------------------
    def setup(self, fr):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.scene = scene = bpy.context.scene
        scene.frame_start, scene.frame_end = 1, self.loop
        scene.render.fps = 60
        bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"
        rs = self.spec.get("render") or {}
        fr.create_material_library(rs.get("edge_highlights"), rs.get("weathering"))
        self.static = fr.ensure_collection("Static", scene.collection)
        self.moving = fr.ensure_collection("Moving", scene.collection)
        self.effects = {}
        self.service_lights = None
        if any(part.get("type") == "worklight" for part in self.spec["parts"]):
            if self.kind != "building" or self.spec.get("directions", 1) != 1:
                raise SpecError("worklights require a single-facing building")
            self.service_lights = fr.ensure_collection("ServiceLights", scene.collection)
        for part in self.spec["parts"]:
            mode = part.get("playback")
            if mode is None:
                continue
            if mode not in ("ambient", "working") or self.kind != "building" or self.spec.get("directions", 1) != 1:
                raise SpecError("playback requires ambient or working on a single-facing building")
            layer = effect_layer(part)
            self.effects[layer] = fr.ensure_collection(layer.title(), scene.collection)
        if any(part.get("type") == "furnace_mouth" for part in self.spec["parts"]) and not self.blockout:
            # fakit/fire.py: animated flames need one facing and a loop to play in
            if self.kind == "building" and self.spec.get("directions", 1) == 1 and self.loop >= 2 \
                    and float(self.spec.get("animation_speed", .5)) > 0:
                self.effects["fire"] = fr.ensure_collection("Fire", scene.collection)
            else:
                self.notes.append("furnace_mouth: the fire animates only on a single-facing building with "
                                  "a loop; here it keeps its steady glow")
        if self.effects:
            speed = float(self.spec.get("animation_speed", .5))
            if speed <= 0 or self.loop < 2:
                raise SpecError("animated effects require positive animation_speed and at least two frames")
            # Match in-game playback at crafting speed 1 in the saved Blender scene.
            scene.render.fps_base = 1 / speed
        fr.setup_rig(scene, {"tiles": self.tiles, "anchor": "center" if self.kind != "building" else "footprint"})
        self.pivot = bpy.data.objects["FA_Pivot"]
        self.base_coll = self.base_root = None
        if self.kind == "turret":
            self.base_coll = fr.ensure_collection("Base", scene.collection)
            self.base_root = bpy.data.objects.new("FA_Base", None)
            scene.collection.objects.link(self.base_root)
        elif self.kind not in ("building", "vehicle"):
            raise SpecError(f"kind must be building, turret or vehicle, not '{self.kind}'")

    # -- anchors --------------------------------------------------------------------------------
    def part(self, pid, ctx):
        if pid not in self.parts:
            raise SpecError(f"{ctx}: unknown part '{pid}' (parts are placed in order; define it earlier)")
        return self.parts[pid]

    def assembly_transform(self, name):
        try:
            group = self.spec["assemblies"][name]
            x, north = group["pivot"]
            pivot = Vector((x, self.depth_y(north), 0))
            angle = math.radians(group["angle"])
        except (KeyError, TypeError, ValueError) as exc:
            raise SpecError(f"assembly '{name}' needs a numeric pivot [x, north] and angle") from exc
        return pivot, angle

    def assembly_matrix(self, name):
        if name is None:
            return Matrix.Identity(4)
        pivot, angle = self.assembly_transform(name)
        turn = Matrix.Rotation(angle, 4, "Z")
        return Matrix.Translation(pivot) @ turn @ Matrix.Translation(-pivot)

    def anchor_point(self, ref, ctx, assembly=None):
        """'id.face' -> centre of that face of the part's world box; [x, y, z] -> itself;
        {at: 'id.face', offset: [dx, dy, dz]} -> face centre + offset."""
        if isinstance(ref, (list, tuple)):
            return Vector((ref[0], self.depth_y(ref[1]), ref[2] if len(ref) == 3 else 0.0))
        off = Vector((0, 0, 0))
        if isinstance(ref, dict):
            off = Vector(ref.get("offset", (0, 0, 0)))
            ref = ref["at"]
        pid, _, face = str(ref).partition(".")
        P = self.part(pid, ctx)
        lo, hi = P["lo"], P["hi"]
        c = (lo + hi) / 2
        pt = {
            "top": Vector((c.x, c.y, hi.z)), "bottom": Vector((c.x, c.y, lo.z)),
            "south": Vector((c.x, lo.y, c.z)), "north": Vector((c.x, hi.y, c.z)),
            "east": Vector((hi.x, c.y, c.z)), "west": Vector((lo.x, c.y, c.z)),
            "center": c, "": c,
        }.get(face)
        if pt is None:
            raise SpecError(f"{ctx}: '{ref}': face must be one of top, south, north, east, west, center")
        source = P["spec"].get("assembly")
        if source == assembly:
            return pt + off
        # Named anchors follow their host, even across differently turned groups.
        return self.assembly_matrix(assembly).inverted() @ self.assembly_matrix(source) @ (pt + off)

    def depth_y(self, n):
        """Model y for a north position. `layout: tiles` reads it as the game's tile grid: the
        45 degree camera shows depth at sin 45, so a tile of the grid is sqrt2 m deep, with the
        front edge of the footprint staying put. That is how vanilla's buildings and the pipes
        that join them fill their whole tile square."""
        if not self.tile_layout:
            return n
        return math.sqrt(2) * n + (math.sqrt(2) - 1) / 2 * self.tiles[1]

    def placement(self, p, lo, hi):
        """Matrix that places a part whose local body box is (lo, hi)."""
        ctx = f"part '{p['id']}'"
        at = list(p.get("at") or [0, 0])
        dz = float(p.get("z", 0.0))
        extra = math.radians(float(p.get("rot", 0.0)))
        on = p.get("on", "ground")
        if p["type"] == "port":
            return self.port_placement(p)
        if on in (None, "ground"):
            return Matrix.Translation((at[0], self.depth_y(at[1]), dz)) @ Matrix.Rotation(extra, 4, "Z"), "ground"
        pid, _, face = str(on).partition(".")
        face = face or "top"
        if face not in FACES:
            raise SpecError(f"{ctx}: on: '{on}': face must be one of {', '.join(FACES)}")
        P = self.part(pid, ctx)
        plo, phi = P["lo"], P["hi"]
        c = (plo + phi) / 2
        if face == "top":
            if self.tile_layout and P["spec"]["type"] == "plinth":      # a deck is ground: tile position
                loc = Vector((at[0], self.depth_y(at[1]), phi.z + dz))
            else:
                loc = Vector((c.x + at[0], c.y + at[1], phi.z + dz))
            return Matrix.Translation(loc) @ Matrix.Rotation(extra, 4, "Z"), "top"
        u, v = at[0], at[1]
        back = hi[1] + float(p.get("out", 0.0))          # local back face touches the wall
        # battered (leaning) walls: move in to meet the wall at that height and lean with it
        tilt = 0.0
        if P.get("batter"):
            ph = max(phi.z - plo.z, 1e-3)
            back -= P["batter"] * min(1.0, max(0.0, (v + dz) / ph))
            tilt = math.atan2(P["batter"], ph)
        if face == "south":
            loc = Vector((c.x + u, plo.y - back, plo.z + v + dz))
        elif face == "north":
            loc = Vector((c.x - u, phi.y + back, plo.z + v + dz))
        elif face == "east":
            loc = Vector((phi.x + back, c.y + u, plo.z + v + dz))
        else:
            loc = Vector((plo.x - back, c.y - u, plo.z + v + dz))
        return (Matrix.Translation(loc) @ Matrix.Rotation(FACE_ROT[face] + extra, 4, "Z")
                @ Matrix.Rotation(-tilt, 4, "X")), face

    def port_placement(self, p):
        """A connection mouth: its end face on the edge of the tile square, its axis on the line
        the game's pipe takes there. `offset` is the tile position along that side."""
        W, D = self.tiles
        side = p.get("side", "south")
        off = float(p.get("offset", 0.0))
        if side not in FACE_ROT:
            raise SpecError(f"part '{p['id']}': port side must be south, north, east or west")
        x, n = {"south": (off, -D / 2), "north": (off, D / 2),
                "east": (W / 2, off), "west": (-W / 2, off)}[side]
        # screen height is y + z, so lifting the axis by z means standing that much further south
        y = math.sqrt(2) * n + (math.sqrt(2) - 1) / 2 * D - p["height"]
        return Matrix.Translation((x, y, 0)) @ Matrix.Rotation(FACE_ROT[side], 4, "Z"), "edge-" + side

    # -- parts ----------------------------------------------------------------------------------
    def resolve_paths(self, p):
        """Convert entity-space path points (or anchors) into the part's local frame (identity)."""
        ctx = f"part '{p['id']}'"
        for key in ("path",):
            if p.get(key) is not None:
                p[key] = [tuple(self.anchor_point(v, ctx, p.get("assembly"))) for v in p[key]]
        for key in ("from", "to"):
            if p.get(key) is not None:
                p[key] = tuple(self.anchor_point(p[key], ctx, p.get("assembly")))

    def resolve_drive(self, p):
        """driven_by: ID | {part: ID, index: k, ratio: r} -> this part's turns = that part's k-th
        spinning object's turns x ratio (index -1 = the last gear of a train)."""
        ref = p["driven_by"] if isinstance(p["driven_by"], dict) else {"part": p["driven_by"]}
        src = self.part(ref["part"], f"part '{p['id']}' driven_by")
        spins = [m for m in src["motions"] if "turns" in m]
        if not spins:
            raise SpecError(f"part '{p['id']}': driven_by '{ref['part']}', which does not turn")
        p["turns"] = spins[int(ref.get("index", 0))]["turns"] * float(ref.get("ratio", 1.0))

    def build_part(self, raw):
        if "id" not in raw or "type" not in raw:
            raise SpecError(f"every part needs an id and a type: {raw}")
        pid, ptype = raw["id"], raw["type"]
        if pid in self.parts:
            raise SpecError(f"duplicate part id '{pid}'")
        if ptype not in parts.BUILDERS:
            raise SpecError(f"part '{pid}': unknown type '{ptype}'. Known: {', '.join(sorted(parts.BUILDERS))}")
        p = {**parts.DEFAULTS.get(ptype, {}), **raw}
        # Mounts and their local offsets travel as a unit. Route in the common
        # unrotated frame, then turn the whole assembly before bounds checks.
        mount_id = str(p.get("on") or "ground").partition(".")[0]
        if mount_id in self.parts:
            group = self.parts[mount_id]["spec"].get("assembly")
            if p.setdefault("assembly", group) != group:
                raise SpecError(f"part '{pid}': mount and child must share an assembly")
        if p.get("assembly") is not None:
            if ptype == "port" or self.kind != "building":
                raise SpecError("assemblies are for buildings and cannot rotate grid ports")
            if p["assembly"] not in self.spec.get("assemblies", {}):
                raise SpecError(f"part '{pid}': unknown assembly '{p['assembly']}'")
        if ptype in ("spillway", "cascade") and "into" in p:
            from .hydraulics import route
            ctx = f"part '{pid}'"
            parent, _, face = p.get("on", "").partition(".")
            wall = self.part(parent, ctx)
            pool = self.part(p["into"], ctx)
            if pool["spec"].get("assembly") != p.get("assembly"):
                raise SpecError(f"{ctx}: basin must share the spillway assembly")
            if face not in ("", "top") or pool["spec"]["type"] not in ("basin", "cistern") or p.get("rot"):
                raise SpecError(f"{ctx}: use a top mount, no rotation and a basin target")
            if any(k in p for k in ("at", "z", "height")):
                raise SpecError(f"{ctx}: into computes at, z and height. Use offset and recess instead")
            p.update(route((wall["lo"], wall["hi"]), (pool["lo"], pool["hi"]),
                           p["width"], p.get("offset", 0), p.get("recess", .22),
                           wake=.5 if ptype == "cascade" else 0))
        if p.get("driven_by"):
            self.resolve_drive(p)
        if ptype == "plinth" and not p.get("size"):
            p["size"] = [self.tiles[0] - 0.2, self.tiles[1] - 0.2]
        if ptype in ("pipe", "cable", "ammo_belt") and not p.get("path"):
            raise SpecError(f"part '{pid}': {ptype} needs a path of points")
        if ptype == "beam" and (p.get("from") is None or p.get("to") is None):
            raise SpecError(f"part '{pid}': beam needs from and to")
        self.resolve_paths(p)

        in_base = bool(self.base_coll is not None and p.get("base"))
        coll = self.base_coll if in_base else self.static
        root = bpy.data.objects.new(pid, None)
        root.empty_display_size = 0.3
        coll.objects.link(root)
        root.parent = self.base_root if in_base else self.pivot
        root["fa_part"] = ptype
        if mount_id in self.parts:          # blender/wreck.py: dressings fall with their mount
            root["fa_on"] = mount_id
        b = geo.Builder(pid, root, coll, self.blockout, self.spec.get("palette"))
        if ptype in ("cable", "ammo_belt"):
            # a draped cable or belt rests on the parts built before it (a head's belt on the
            # head, not on the still pedestal under it, which it would cut through once turned)
            bpy.context.view_layer.update()
            b.obstacles = [o for rec in self.parts.values() if rec["base"] == in_base for o in rec["objects"]]
        out = parts.BUILDERS[ptype](b, p) or {}
        for light in out.get("lights", []):
            _move_to(light, self.service_lights)
        for flame in out.get("flames", []):
            if "fire" in self.effects:
                _move_to(flame, self.effects["fire"])
            else:
                b.objects.remove(flame)
                bpy.data.objects.remove(flame)
        if (p.get("wear") or p.get("burnish")) and not self.blockout:
            from .exposure import apply_wear
            apply_wear(b, p.get("wear", []), p.get("burnish", {}))
        bpy.context.view_layer.update()
        if "body" in out:
            lo, hi = Vector(out["body"][0]), Vector(out["body"][1])
        else:
            bb = world_bounds(b.objects)
            lo, hi = bb if bb else (Vector((0, 0, 0)), Vector((0, 0, 0)))
        if ptype in ("pipe", "cable", "ammo_belt", "beam"):
            M, mount = Matrix.Identity(4), "path"
        else:
            M, mount = self.placement(p, lo, hi)
        root.matrix_world = M
        if p.get("heat") and not self.blockout:
            # temper colours and soot, in the part's frame (fakit/exposure.py); the builder may name
            # its own hot spot (a chimney's foot, a furnace mouth's fire)
            from .exposure import apply_heat
            bpy.context.view_layer.update()
            apply_heat(b, p["heat"], out.get("hot"))
        motions = out.get("motions", [])
        if ptype in ("spillway", "cascade") and "into" in p and p.get("surface") == "physical":
            # Rings spread from where the fall lands. A working fall over an ambient pool runs
            # on the same constant clock: its rings go on a patch of the pool in its own layer,
            # so they stop with it. Otherwise (or when frozen_patch takes the ambient clock
            # away) they go in the pool's own waves.
            from .hydraulics import reach
            from .water import add_impact
            pool = self.parts[p["into"]]
            apart = (effect_layer(p) == "working" and effect_layer(pool["spec"]) == "ambient"
                     and not self.spec.get("frozen") and motions)
            if add_impact(pool["objects"], M @ Vector((0, -reach(p["height"]), 0)),
                          p["width"], seed=len(self.parts), holder=motions[0]["obj"] if apart else None) and apart:
                # The covered pool leaves the working layer's view (layout.cover_pools).
                pools = bpy.data.collections.get(layout.POOLS)
                if pools is None:
                    pools = bpy.data.collections.new(layout.POOLS)
                    self.scene.collection.children.link(pools)
                for mo in pool["motions"]:
                    for o in _descendants(mo["obj"]):
                        _move_to(o, pools)
        wlo, whi = _aabb([M @ c for c in _box_corners(lo, hi)])
        if p.get("playback") and not motions:
            raise SpecError(f"part '{pid}': playback needs an animated part")
        for mo in motions:
            mo["part"] = pid
            for o in _descendants(mo["obj"]):
                _move_to(o, self.effects.get(effect_layer(p), self.moving))
        if "smoke" in out:
            self.smoke.append((pid, Vector(out["smoke"])))
        if in_base and motions:
            raise SpecError(f"part '{pid}': a turret base cannot move (only the head is animated)")
        self.parts[pid] = {"spec": p, "root": root, "lo": wlo, "hi": whi, "objects": b.objects,
                           "motions": motions, "mount": mount, "base": in_base,
                           "batter": float(out.get("batter", 0.0))}
        self.motions += motions
        self.notes += [f"{pid}: {n}" for n in out.get("notes", [])]
        if mount == "north" and self.kind == "building":
            self.warn(pid, "mounted on a north face: the camera cannot see it")
        return self.parts[pid]

    # -- motions --------------------------------------------------------------------------------
    def keyframe_motions(self):
        N = self.loop
        axis_i = {"x": 0, "y": 1, "z": 2}
        for mo in self.motions:
            o = mo["obj"]
            base_rot = o.rotation_euler.copy()
            for f in range(1, N + 2):
                t = (f - 1) / N
                if mo["kind"] == "spin":
                    ang = math.radians(mo.get("phase", 0.0)) + mo.get("sign", 1) * 2 * math.pi * mo["turns"] * t
                    r = base_rot.copy()
                    r[axis_i[mo["axis"]]] = ang
                    o.rotation_euler = r
                    o.keyframe_insert("rotation_euler", index=axis_i[mo["axis"]], frame=f)
                else:
                    loc, rot = mo["fn"](t)
                    if "scale" in mo:
                        o.scale = (mo["scale"](t),) * 3
                        o.keyframe_insert("scale", frame=f)
                    o.location = loc
                    o.rotation_euler = Euler(rot, "XYZ")
                    o.keyframe_insert("location", frame=f)
                    o.keyframe_insert("rotation_euler", frame=f)
        self.scene.frame_set(1)

    # -- validation -----------------------------------------------------------------------------
    def check_loops(self):
        N = self.loop
        groups = {}
        rows = []
        for mo in self.motions:
            pid, name = mo["part"], mo["obj"].name
            if mo["kind"] == "spin":
                sym = max(1, int(mo.get("symmetry", 1)))
                steps = mo["turns"] * sym                      # symmetric steps per loop
                closes = abs(steps - round(steps)) < 1e-6
                per_frame = abs(mo["turns"]) / N               # turns per frame
                strobe = per_frame * sym                       # fraction of the symmetry period per frame
                rows.append({"object": name, "motion": f"spin {mo['turns']:g} turn(s) about {mo['axis']}",
                             "symmetry": sym, "closes": closes,
                             "per_frame_deg": round(per_frame * 360, 2), "period_fraction": round(strobe, 3)})
                if not closes:
                    self.error(pid, f"{name}: {mo['turns']:g} turns with {sym}-fold symmetry does not close "
                                    f"the loop (turns x symmetry must be a whole number)")
                if strobe >= 0.5:
                    self.error(pid, f"{name}: moves {strobe:.2f} of its symmetry period per frame: it will "
                                    f"strobe or look like it spins backwards (keep it under 0.5, ideally "
                                    f"under 0.25: fewer turns or a longer loop)")
                elif strobe > 0.25:
                    self.warn(pid, f"{name}: moves {strobe:.2f} of its symmetry period per frame; motion "
                                   f"reads better under 0.25")
            else:
                l0, r0 = mo["fn"](0.0)
                l1, r1 = mo["fn"](1.0)
                if mo.get("group"):
                    groups.setdefault(mo["group"], []).append((l0, l1))
                    continue
                dl = (Vector(l1) - Vector(l0)).length
                dr = max(abs(math.remainder(a - b_, 2 * math.pi)) for a, b_ in zip(r0, r1))
                closes = dl < 1e-5 and dr < 1e-5
                rows.append({"object": name, "motion": "keyed path", "closes": closes,
                             "max_step": round(self._max_step(mo), 4)})
                if not closes:
                    self.error(pid, f"{name}: end of loop differs from the start by {dl:.4f} m / "
                                    f"{math.degrees(dr):.2f} deg")
        for g, pairs in groups.items():
            a = sorted((round(p0.x, 4), round(p0.y, 4), round(p0.z, 4)) for p0, _ in pairs)
            b_ = sorted((round(p1.x, 4), round(p1.y, 4), round(p1.z, 4)) for _, p1 in pairs)
            closes = a == b_
            rows.append({"object": f"{g} (group of {len(pairs)})", "motion": "wrapping group", "closes": closes})
            if not closes:
                self.error(g, "wrapping group does not land on its own start positions at the end of the loop")
        return rows

    def _max_step(self, mo):
        N = self.loop
        prev = Vector(mo["fn"](0.0)[0])
        m = 0.0
        for f in range(1, N):
            cur = Vector(mo["fn"](f / N)[0])
            d = (cur - prev).length
            if d < 0.5:            # ignore wrap-around jumps
                m = max(m, d)
            prev = cur
        return m

    def check_layout(self):
        W, D = self.tiles
        tol = 0.06
        dg = bpy.context.evaluated_depsgraph_get()
        boxes = {}
        for pid, P in self.parts.items():
            bb = world_bounds([o for o in P["objects"]], dg)
            if bb is None:
                continue
            boxes[pid] = bb
            lo, hi = bb
            if self.kind == "building" or (self.kind == "turret" and self.parts[pid]["base"]):
                north = self.depth_y(D / 2) if self.kind == "building" else D / 2
                over = max(-W / 2 - lo.x, hi.x - W / 2, -D / 2 - lo.y, hi.y - north)
                if over > tol and self.parts[pid]["spec"]["type"] != "port":
                    self.error(pid, f"sticks out of the {W:g}x{D:g} footprint by {over:.2f} m")
        # floating: every part must touch the ground or another part
        for pid, (lo, hi) in boxes.items():
            if lo.z <= 0.03:
                continue
            touching = False
            for qid, (qlo, qhi) in boxes.items():
                if qid == pid:
                    continue
                if all(lo[i] <= qhi[i] + 0.03 and hi[i] >= qlo[i] - 0.03 for i in range(3)):
                    touching = True
                    break
            if not touching:
                self.error(pid, f"floats: its lowest point is {lo.z:.2f} m above the ground and it touches "
                                f"no other part")
        return boxes

    def check_visibility(self):
        if self.kind != "building":            # rotated renders see every side
            return
        view = Vector((0.0, SIN45, -SIN45))
        axis_v = {"x": Vector((1, 0, 0)), "y": Vector((0, 1, 0)), "z": Vector((0, 0, 1))}
        for mo in self.motions:
            if mo["kind"] != "spin":
                continue
            o = mo["obj"]
            mw = o.matrix_world.to_3x3()
            a = (mw @ axis_v[mo["axis"]]).normalized()
            if abs(a.dot(view)) < 0.35:
                self.warn(mo["part"], f"{o.name}: spins about an axis almost square to the camera, so it is "
                                      f"seen edge-on (mount wheels and gears on south faces, fans on top)")

    def check_materials(self):
        mats = {s.material.name for P in self.parts.values() for o in P["objects"]
                if o.type in {"MESH", "CURVE"} for s in o.material_slots if s.material}
        lamps = sorted(m for m in mats if m.startswith("FA_Lamp"))
        has_mask = "FA_Mask" in mats
        if self.kind == "building" and not lamps and self.service_lights is None:
            self.warn(None, "no lamps: working machines usually show a status light or glow")
        if self.spec.get("mask", True) and not has_mask:
            self.warn(None, "no mask material: nothing will take the runtime tint (add mask: true to a "
                            "housing or a mask_panel part)")
        return lamps, has_mask

    # -- canvas & config -----------------------------------------------------------------------
    def render_configs(self, boxes, lamps, has_mask):
        """{suffix: config}. Buildings and vehicles have one; turrets add a '-pedestal'.
        The layer plan and canvas fitting live in fakit.layout (shared with the add-on)."""
        head = [k for k in boxes if not self.parts[k]["base"]]
        base = [k for k in boxes if self.parts[k]["base"]]
        if self.kind == "turret" and not base:
            raise SpecError("a turret needs at least one part with base: true (the pedestal)")
        if self.kind == "building":
            glow, mask = bool(lamps), has_mask
        else:
            head_mats = self.materials_of(head)
            glow, mask = any(m.startswith("FA_Lamp") for m in head_mats), "FA_Mask" in head_mats
        return layout.render_configs(
            self.name, self.kind, self.tiles, [boxes[k] for k in head], [boxes[k] for k in base],
            animated=bool(self.moving.objects), frames=[1, self.loop], glow=glow, mask=mask,
            effects=tuple(self.effects) + (("service",) if self.service_lights is not None else ()),
            base_mask="FA_Mask" in self.materials_of(base), directions=self.spec.get("directions"),
            animation_speed=float(self.spec.get("animation_speed", 0.5)), overrides=self.spec.get("render"))

    def materials_of(self, pids):
        return {s.material.name for pid in pids for o in self.parts[pid]["objects"]
                if o.type in {"MESH", "CURVE"} for s in o.material_slots if s.material}

    def turn_assemblies(self):
        for name in self.spec.get("assemblies", {}):
            if self.kind != "building" or self.spec.get("directions", 1) != 1:
                raise SpecError("assemblies require a single-facing building")
            pivot, angle = self.assembly_transform(name)
            root = bpy.data.objects.new("Assembly/" + name, None)
            self.static.objects.link(root)
            root.parent = self.pivot
            root.location = pivot
            root.rotation_euler.z = angle
            for part in self.parts.values():
                if part["spec"].get("assembly") == name:
                    obj = part["root"]
                    obj.parent = root
                    obj.location -= pivot

    # -- main ----------------------------------------------------------------------------------
    def run(self, fr):
        self.setup(fr)
        for raw in self.spec.get("parts", []):
            try:
                self.build_part(dict(raw))
            except SpecError:
                raise
            except Exception as e:      # builder bug or bad parameter: name the part
                raise SpecError(f"part '{raw.get('id')}' ({raw.get('type')}): {type(e).__name__}: {e}") from e
        self.turn_assemblies()
        self.keyframe_motions()
        bpy.context.view_layer.update()
        loops = self.check_loops()
        boxes = self.check_layout()
        self.check_visibility()
        lamps, has_mask = self.check_materials()
        configs, bounds = self.render_configs(boxes, lamps, has_mask)
        if bpy.data.collections.get(layout.POOLS):
            layout.cover_pools(configs)
        try:        # Space Age frozen_patch (blender/frost.py), opt-in with the spec's frozen key
            layout.add_frozen(configs, self.kind, self.spec.get("frozen"),
                              animated=bool(self.moving.objects), effects=tuple(self.effects))
        except ValueError as e:
            raise SpecError(str(e)) from None
        if self.spec.get("remnants") not in (None, False) and self.spec.get("gfx", self.name) == self.name:
            # the corpse left when it is destroyed (blender/wreck.py); a four-facing building
            # has one, made from its north model (the other facings are named NAME-east...)
            W, D = self.tiles
            try:
                layout.add_remnants(configs, self.name, self.kind, self.tiles, self.spec["remnants"],
                                    footprint=[-W / 2, self.depth_y(-D / 2), W / 2, self.depth_y(D / 2)],
                                    depth_scale=math.sqrt(2) if self.tile_layout else 1.0,
                                    overrides=self.spec.get("render"))
            except ValueError as e:
                raise SpecError(str(e)) from None
        cfg = configs[""]
        canvas = cfg["canvas"]
        fr.setup_rig(self.scene, cfg)
        n_obj = sum(len(P["objects"]) for P in self.parts.values())
        top = max((hi.z for _, hi in boxes.values()), default=0.0)
        report = {
            "name": self.name,
            "kind": self.kind,
            "tiles": self.tiles,
            "loop": self.loop,
            "parts": len(self.parts),
            "objects": n_obj,
            "objects_per_tile": round(n_obj / (self.tiles[0] * self.tiles[1]), 1),
            "height_m": round(top, 2),
            "canvas": canvas,
            "configs": sorted(configs),
            "directions": cfg.get("directions", 1),
            "screen_bounds": bounds,
            "lamps": lamps,
            "mask": has_mask,
            "smoke": [[round(v, 3) for v in self.parts[pid]["root"].matrix_world @ point]
                      for pid, point in self.smoke],
            "loops": loops,
            "issues": [{"level": lv, "part": p, "message": m} for lv, p, m in self.issues],
            "notes": self.notes,
            "part_boxes": {pid: {"lo": [round(v, 3) for v in lo], "hi": [round(v, 3) for v in hi],
                                 "type": self.parts[pid]["spec"]["type"],
                                 "moving": bool(self.parts[pid]["motions"]),
                                 "base": self.parts[pid]["base"]}
                           for pid, (lo, hi) in boxes.items()},
        }
        return configs, report


def compile_spec(spec, fr, blockout=False):
    c = Compiler(spec, blockout)
    return c.run(fr)
