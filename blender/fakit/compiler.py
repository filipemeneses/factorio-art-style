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

from . import geo, parts

FACES = ("top", "south", "north", "east", "west")
FACE_ROT = {"south": 0.0, "north": math.pi, "east": math.pi / 2, "west": -math.pi / 2}
SIN45 = math.sqrt(0.5)
SHADOW_COT = 1.0 / math.tan(math.radians(50.0))      # sun elevation 50 deg -> shadow length / height
CANVAS_MARGIN = 0.4                                     # tiles around the projected bounds


class SpecError(ValueError):
    pass


# ---------------------------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------------------------
def _box_corners(lo, hi):
    return [Vector((x, y, z)) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]


def _aabb(points):
    xs, ys, zs = zip(*[(p.x, p.y, p.z) for p in points])
    return Vector((min(xs), min(ys), min(zs))), Vector((max(xs), max(ys), max(zs)))


def _descendants(obj):
    out = [obj]
    for c in obj.children:
        out += _descendants(c)
    return out


def _move_to(obj, coll):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    coll.objects.link(obj)


def world_bounds(objs, depsgraph=None):
    """AABB of evaluated mesh/curve geometry of objs (modifiers applied)."""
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
                pts += list(_aabb(vs))
            ev.to_mesh_clear()
            continue
        pts += [mw @ Vector(c) for c in ev.bound_box]
    return _aabb(pts) if pts else None


# ---------------------------------------------------------------------------------------------
# Compiler
# ---------------------------------------------------------------------------------------------
class Compiler:
    def __init__(self, spec, blockout=False):
        self.spec = spec
        self.blockout = blockout
        self.name = spec.get("name") or "fa-entity"
        self.kind = spec.get("kind", "building")
        self.tiles = [float(v) for v in spec.get("tiles", [3, 3])]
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

    def anchor_point(self, ref, ctx):
        """'id.face' -> centre of that face of the part's world box; [x, y, z] -> itself;
        {at: 'id.face', offset: [dx, dy, dz]} -> face centre + offset."""
        if isinstance(ref, (list, tuple)):
            return Vector(ref) if len(ref) == 3 else Vector((ref[0], ref[1], 0.0))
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
        return pt + off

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
            return Matrix.Translation((at[0], at[1], dz)) @ Matrix.Rotation(extra, 4, "Z"), "ground"
        pid, _, face = str(on).partition(".")
        face = face or "top"
        if face not in FACES:
            raise SpecError(f"{ctx}: on: '{on}': face must be one of {', '.join(FACES)}")
        P = self.part(pid, ctx)
        plo, phi = P["lo"], P["hi"]
        c = (plo + phi) / 2
        if face == "top":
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
        W, D = self.tiles
        side = p.get("side", "south")
        off = float(p.get("offset", 0.0))
        if side not in FACE_ROT:
            raise SpecError(f"part '{p['id']}': port side must be south, north, east or west")
        L = p["length"]
        if side == "south":
            loc = (off, -D / 2 + L, 0)
        elif side == "north":
            loc = (-off, D / 2 - L, 0)
        elif side == "east":
            loc = (W / 2 - L, off, 0)
        else:
            loc = (-W / 2 + L, -off, 0)
        return Matrix.Translation(loc) @ Matrix.Rotation(FACE_ROT[side], 4, "Z"), "edge-" + side

    # -- parts ----------------------------------------------------------------------------------
    def resolve_paths(self, p):
        """Convert entity-space path points (or anchors) into the part's local frame (identity)."""
        ctx = f"part '{p['id']}'"
        for key in ("path",):
            if p.get(key) is not None:
                p[key] = [tuple(self.anchor_point(v, ctx)) for v in p[key]]
        for key in ("from", "to"):
            if p.get(key) is not None:
                p[key] = tuple(self.anchor_point(p[key], ctx))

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
        b = geo.Builder(pid, root, coll, self.blockout, self.spec.get("palette"))
        out = parts.BUILDERS[ptype](b, p) or {}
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
        wlo, whi = _aabb([M @ c for c in _box_corners(lo, hi)])
        motions = out.get("motions", [])
        for mo in motions:
            mo["part"] = pid
            for o in _descendants(mo["obj"]):
                _move_to(o, self.moving)
        if "smoke" in out:
            self.smoke.append(tuple(M @ Vector(out["smoke"])))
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
                over = max(-W / 2 - lo.x, hi.x - W / 2, -D / 2 - lo.y, hi.y - D / 2)
                if over > tol:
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
        if self.kind == "building" and not lamps:
            self.warn(None, "no lamps: working machines usually show a status light or glow")
        if self.spec.get("mask", True) and not has_mask:
            self.warn(None, "no mask material: nothing will take the runtime tint (add mask: true to a "
                            "housing or a mask_panel part)")
        return lamps, has_mask

    # -- canvas & config -----------------------------------------------------------------------
    def projected_bounds(self, boxes, rotated=False):
        """Screen-space bounds (tiles) of the model and its shadow, relative to the camera target.
        rotated: the model spins about z (64-direction renders), so sweep the corners around."""
        D = self.tiles[1]
        ty = 0.0 if self.kind != "building" else (math.sqrt(2.0) - 1.0) / 2.0 * D
        xs, ys = [], []
        corners = [c for lo, hi in boxes.values() for c in _box_corners(lo, hi)]
        if rotated:
            corners = [Matrix.Rotation(2 * math.pi * k / 16, 3, "Z") @ c for c in corners for k in range(16)]
        for c in corners:
            xs.append(c.x)
            ys.append((c.y - ty) * SIN45 + c.z * SIN45)
            xs.append(c.x + c.z * SHADOW_COT)                       # shadow on the ground, east
            ys.append((c.y + c.z * SHADOW_COT * 0.05 - ty) * SIN45)
        return min(xs), max(xs), min(ys), max(ys)

    def canvas(self, boxes, rotated=False):
        x0, x1, y0, y1 = self.projected_bounds(boxes, rotated)
        hw = max(-x0, x1) + CANVAS_MARGIN
        hh = max(-y0, y1) + CANVAS_MARGIN
        return [math.ceil(hw * 2), math.ceil(hh * 2)], {"x": [round(x0, 2), round(x1, 2)],
                                                        "y": [round(y0, 2), round(y1, 2)]}

    def render_configs(self, boxes, lamps, has_mask):
        """{suffix: config}. Buildings and vehicles have one; turrets add a '-pedestal'."""
        if self.kind == "building":
            canvas, bounds = self.canvas(boxes)
            return {"": self.render_config(canvas, lamps, has_mask)}, bounds
        n_dir = int(self.spec.get("directions", 64))
        head = {k: v for k, v in boxes.items() if not self.parts[k]["base"]}
        canvas, bounds = self.canvas(head, rotated=True)
        cols = ["Static", "Moving"] if self.motions else ["Static"]
        layers = [{"name": "main", "pass": "main", "collections": cols}]
        if self.kind == "turret":
            layers[0]["holdout"] = ["Base"]
        layers.append({"name": "shadow", "pass": "shadow", "collections": cols, "frames": "still"})
        head_mats = self.materials_of([k for k in head])
        if any(m.startswith("FA_Lamp") for m in head_mats):
            layers.append({"name": "glow", "pass": "glow", "collections": cols, "frames": "still"})
        if "FA_Mask" in head_mats:
            layers.append({"name": "mask", "pass": "mask", "collections": cols, "frames": "still"})
        cfg = self.base_config(canvas, layers)
        cfg.update({"directions": n_dir, "direction_mode": "rotated"})
        out = {"": cfg}
        if self.kind == "turret":
            base = {k: v for k, v in boxes.items() if self.parts[k]["base"]}
            if not base:
                raise SpecError("a turret needs at least one part with base: true (the pedestal)")
            bcanvas, _ = self.canvas(base)
            bmats = self.materials_of(list(base))
            blayers = [{"name": "base", "pass": "main", "collections": ["Base"], "frames": "still"},
                       {"name": "shadow", "pass": "shadow", "collections": ["Base"], "frames": "still"}]
            if "FA_Mask" in bmats:
                blayers.append({"name": "mask", "pass": "mask", "collections": ["Base"], "frames": "still"})
            bcfg = self.base_config(bcanvas, blayers)
            bcfg.update({"name": self.name + "-pedestal", "directions": 1, "frames": [1, 1]})
            out["-pedestal"] = bcfg
        return out, bounds

    def materials_of(self, pids):
        return {s.material.name for pid in pids for o in self.parts[pid]["objects"]
                if o.type in {"MESH", "CURVE"} for s in o.material_slots if s.material}

    def base_config(self, canvas, layers):
        cfg = {
            "name": self.name,
            "tiles": self.tiles,
            "canvas": canvas,
            "supersample": 2,
            "samples": 96,
            "anchor": "footprint" if self.kind == "building" else "center",
            "frames": [1, self.loop],
            "animation_speed": float(self.spec.get("animation_speed", 0.5)),
            "layers": layers,
        }
        for k, v in (self.spec.get("render") or {}).items():
            cfg[k] = v
        return cfg

    def render_config(self, canvas, lamps, has_mask):
        """Building layers: still base, animated moving parts, shadow, glow, mask."""
        has_anim = bool(self.motions)
        layers = [{"name": "base", "pass": "main", "collections": ["Static"], "frames": "still"}]
        if has_anim:
            layers.append({"name": "anim", "pass": "main", "collections": ["Moving"], "holdout": ["Static"]})
        layers.append({"name": "shadow", "pass": "shadow", "collections": ["Static", "Moving"], "frames": "still"})
        if lamps:
            layers.append({"name": "glow", "pass": "glow", "collections": ["Static", "Moving"], "frames": "still",
                           "flags": {"working_visualisation": True, "fadeout": True}})
        if has_mask:
            layers.append({"name": "mask", "pass": "mask", "collections": ["Static"],
                           "holdout": ["Moving"] if has_anim else [], "frames": "still"})
        cfg = self.base_config(canvas, layers)
        cfg["directions"] = int(self.spec.get("directions", 1))
        return cfg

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
        self.keyframe_motions()
        bpy.context.view_layer.update()
        loops = self.check_loops()
        boxes = self.check_layout()
        self.check_visibility()
        lamps, has_mask = self.check_materials()
        configs, bounds = self.render_configs(boxes, lamps, has_mask)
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
            "smoke": [[round(v, 3) for v in s] for s in self.smoke],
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
