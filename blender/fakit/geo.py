"""Geometry helpers for the part library: bmesh primitives, modifiers, materials.

Every part is modelled in its own local frame: centred on X/Y, bottom at z = 0, front facing -Y.
All objects of a part are parented to the part's root empty, which sits at the origin while the
part is built and is moved into place afterwards by the compiler.
"""
import math
import zlib

import bmesh
import bpy
from mathutils import Euler, Vector

# Short names the spec may use instead of the FA_* material names.
PALETTE = {
    "cream": "FA_Paint_Cream", "blue": "FA_Paint_Blue", "green": "FA_Paint_Green",
    "red": "FA_Paint_RustRed", "rustred": "FA_Paint_RustRed",
    "steel": "FA_Steel_Dark", "bare_steel": "FA_Steel_Bare", "iron": "FA_Iron_Rusty", "rust": "FA_Iron_Rusty",
    "pipe": "FA_Pipe", "pipe_flange": "FA_Pipe_Flange", "pipe_ns": "FA_Pipe_NS", "pipe_ew": "FA_Pipe_EW",
    "copper": "FA_Copper", "brass": "FA_Brass", "concrete": "FA_Concrete",
    "rubber": "FA_Rubber", "hazard": "FA_Hazard", "mask": "FA_Mask",
    "lamp_green": "FA_Lamp_Green", "lamp_orange": "FA_Lamp_Orange",
    "lamp_blue": "FA_Lamp_Blue", "lamp_red": "FA_Lamp_Red",
    "glass": "FA_Glass", "ore_iron": "FA_Ore_Iron", "ore_copper": "FA_Ore_Copper", "coal": "FA_Coal", "stone": "FA_Stone",
    "brick": "FA_Brick",
}
# Palette roles. Parts default to "@role" materials, so one `palette:` block in a spec re-themes
# the whole entity. These defaults are the Nauvis-industrial look: blue-grey paint, cream
# tanks, rusty iron structure, dark steel fittings, red accents.
ROLES = {"paint": "blue", "light": "cream", "accent": "red", "frame": "iron", "metal": "steel",
         "deck": "steel", "trim": "hazard", "ore": "ore_iron"}
CLAY = "FA_Clay"


def clay_material():
    mat = bpy.data.materials.get(CLAY)
    if mat is None:
        mat = bpy.data.materials.new(CLAY)
        try:
            mat.use_nodes = True
        except Exception:
            pass
        bsdf = next(n for n in mat.node_tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled")
        bsdf.inputs["Base Color"].default_value = (0.42, 0.42, 0.42, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.7
        mat.diffuse_color = (0.55, 0.55, 0.55, 1.0)
    return mat


EMPTY = "is empty: quote a hex colour (\"#4f6b3a\"), as an unquoted # starts a YAML comment"


def resolve_material(key, blockout=False, roles=None):
    if key is None:
        raise ValueError(f"a material {EMPTY}")
    key = str(key)
    for _ in range(4):                                      # roles may point at roles
        if not key.startswith("@"):
            break
        role = key[1:]
        r = {**ROLES, **(roles or {})}
        if role not in r:
            raise ValueError(f"unknown palette role '{key}'. Roles: {', '.join(sorted(r))}")
        if r[role] is None:
            raise ValueError(f"palette role '{role}' {EMPTY}")
        key = str(r[role])
    if blockout and not (str(key).startswith("lamp") or key == "mask"):   # blockouts keep lights and mask
        return clay_material()
    if "#" in key:                                          # "#4f6b3a" or "brass#c49a50"
        import factorio_rig as fr
        hx = fr.parse_hex(key)
        if hx is None:
            raise ValueError(f"'{key}': a colour is six hex digits, as '#4f6b3a' or 'brass#c49a50'")
        base = PALETTE.get(hx[1], hx[1]) if hx[1] else None
        return fr.hex_material(hx[0], base)
    name = PALETTE.get(key, key)
    mat = bpy.data.materials.get(name)
    if mat is None:
        raise ValueError(f"unknown material '{key}'. Use one of: {', '.join(sorted(PALETTE))}, "
                         f"an FA_* material name or a hex colour ('#4f6b3a', 'brass#c49a50')")
    return mat


def _mesh(name, bm):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return me


def mesh_box(name, sx, sy, sz):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=bm.verts)
    return _mesh(name, bm)


def mesh_cyl(name, r1, r2, h, verts=32, caps=True):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=caps, cap_tris=False, segments=verts, radius1=r1, radius2=r2, depth=h)
    return _mesh(name, bm)


def mesh_frustum(name, top, bottom, h, open_top=False):
    """Box whose top is top=(w, d) and bottom is bottom=(w, d), from z=0 to z=h.
    open_top drops the lid (give the object a Solidify modifier for wall thickness)."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        w, d = top if v.co.z > 0 else bottom
        v.co = Vector((v.co.x * w, v.co.y * d, (v.co.z + 0.5) * h))
    if open_top:
        bm.faces.ensure_lookup_table()
        lid = [f for f in bm.faces if all(v.co.z > h * 0.999 for v in f.verts)]
        bmesh.ops.delete(bm, geom=lid, context="FACES_ONLY")
    return _mesh(name, bm)


def rrect(w, d, r, seg=6):
    """Outline of a w x d rectangle with corners rounded to radius r, counter-clockwise."""
    r = max(0.0, min(r, w / 2 - 1e-4, d / 2 - 1e-4))
    if r <= 1e-4:
        return [(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)]
    pts = []
    for cx, cy, a0 in ((w / 2 - r, -d / 2 + r, -90), (w / 2 - r, d / 2 - r, 0), (-w / 2 + r, d / 2 - r, 90),
                       (-w / 2 + r, -d / 2 + r, 180)):
        for i in range(seg + 1):
            a = math.radians(a0 + 90 * i / seg)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def mesh_rbox(name, bottom, top, h, r, seg=6, open_top=False):
    """Box with rounded vertical corners (radius r at the bottom) whose sides may lean in: the
    bottom outline is bottom=(w, d), the top outline top=(w, d), z from -h/2 to h/2. Vanilla's
    machine bodies are rounded and battered rather than CAD boxes; the corner arcs shade smoothly
    and the rims stay sharp enough for the bevel."""
    bw, bd = bottom
    tw, td = top
    k = min(tw / bw, td / bd)
    lo = rrect(bw, bd, r, seg)
    hi = rrect(tw, td, r * k, seg)
    bm = bmesh.new()
    vb = [bm.verts.new((x, y, -h / 2)) for x, y in lo]
    vt = [bm.verts.new((x, y, h / 2)) for x, y in hi]
    n = len(vb)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((vb[i], vb[j], vt[j], vt[i]))
    bm.faces.new(list(reversed(vb)))
    if not open_top:
        bm.faces.new(vt)
    me = _mesh(name, bm)
    set_smooth(me, 30.0)
    return me


def mesh_lump(name, size, seed, rough=0.28):
    """Irregular rock (ore, coal, stone): an icosphere with every vertex pushed in or out and the
    underside flattened, so it sits in a pile. Faceted enough to catch light like vanilla ore,
    without the straight edges (and 1 px edge lines) of a box."""
    import random
    rng = random.Random(seed)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.5)
    for v in bm.verts:
        v.co *= 1.0 + rng.uniform(-rough, rough)
        if v.co.z < -0.15:
            v.co.z = -0.15 + (v.co.z + 0.15) * 0.4
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    return _mesh(name, bm)


def mesh_torus(name, major, minor, seg=32, ring=10):
    verts, faces = [], []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        for j in range(ring):
            b = 2 * math.pi * j / ring
            r = major + minor * math.cos(b)
            verts.append((r * math.cos(a), r * math.sin(a), minor * math.sin(b)))
    for i in range(seg):
        for j in range(ring):
            a, b = i * ring + j, ((i + 1) % seg) * ring + j
            c, d = ((i + 1) % seg) * ring + (j + 1) % ring, i * ring + (j + 1) % ring
            faces.append((a, b, c, d))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    return me


def mesh_gear(name, teeth, module, thick):
    """Spur gear in the X-Z plane (axis = Y), tooth k centred at angle 2*pi*k/teeth from +X,
    counter-clockwise as seen from the front (-Y)."""
    r = module * teeth / 2
    rt, rr = r + module, r - 1.25 * module
    P = 2 * math.pi / teeth
    prof = []
    for k in range(teeth):
        c = k * P
        prof += [(c - 0.25 * P, rr), (c - 0.12 * P, rt), (c + 0.12 * P, rt), (c + 0.25 * P, rr),
                 (c + 0.42 * P, rr), (c + 0.58 * P, rr)]
    bm = bmesh.new()
    front = [bm.verts.new((rad * math.cos(a), -thick / 2, rad * math.sin(a))) for a, rad in prof]
    back = [bm.verts.new((rad * math.cos(a), thick / 2, rad * math.sin(a))) for a, rad in prof]
    bm.faces.new(front)
    bm.faces.new(list(reversed(back)))
    n = len(prof)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((front[i], back[i], back[j], front[j]))
    return _mesh(name, bm)


def set_smooth(me, sharp_deg=35.0):
    for p in me.polygons:
        p.use_smooth = True
    try:
        me.set_sharp_from_angle(angle=math.radians(sharp_deg))
    except Exception:
        pass


def add_bevel(obj, width, segments=2):
    if width <= 0:
        return
    m = obj.modifiers.new("Bevel", "BEVEL")
    m.width = width
    m.segments = segments
    m.limit_method = "ANGLE"
    m.harden_normals = False


def add_array(obj, count, offset):
    m = obj.modifiers.new("Array", "ARRAY")
    m.count = int(count)
    m.use_relative_offset = False
    m.use_constant_offset = True
    m.constant_offset_displace = offset
    return obj


def add_solidify(obj, thickness, offset=-1.0):
    m = obj.modifiers.new("Solidify", "SOLIDIFY")
    m.thickness = thickness
    m.offset = offset
    return obj


def part_tone(part_id):
    """(value, warmth, 0), each in -1..1 and fixed per part id: the per-part tone jitter of the kit's
    materials (WEATHERING part_tone in factorio_rig.py) reads it as the object attribute `fa_tone`."""
    h = zlib.crc32(str(part_id).encode("utf-8"))
    return ((h & 0xFFFF) / 32767.5 - 1.0, (h >> 16) / 32767.5 - 1.0, 0.0)


AXIS_ROT = {"z": (0.0, 0.0, 0.0), "y": (math.pi / 2, 0.0, 0.0), "x": (0.0, math.pi / 2, 0.0)}


class Builder:
    """Creates objects for one part, parented to its root empty."""

    def __init__(self, part_id, root, coll, blockout=False, roles=None):
        self.part_id = part_id
        self.roles = roles or {}
        self.root = root
        self.coll = coll
        self.blockout = blockout
        self.objects = []
        self.body = None           # (min, max) local box used for placing children; default: all objects

    # -- core --------------------------------------------------------------------------------
    def add(self, name, data, mat=None, loc=(0, 0, 0), rot=(0, 0, 0), parent=None, bevel=0.0):
        o = bpy.data.objects.new(f"{self.part_id}/{name}", data)
        o["fa_tone"] = part_tone(self.part_id)
        self.coll.objects.link(o)
        o.location = loc
        o.rotation_euler = Euler(rot, "XYZ")
        o.parent = parent or self.root
        if mat is not None and hasattr(data, "materials"):
            data.materials.clear()
            data.materials.append(resolve_material(mat, self.blockout, self.roles))
        if not self.blockout:
            add_bevel(o, bevel)
        self.objects.append(o)
        return o

    def empty(self, name, loc=(0, 0, 0), parent=None):
        o = bpy.data.objects.new(f"{self.part_id}/{name}", None)
        o.empty_display_size = 0.2
        self.coll.objects.link(o)
        o.location = loc
        o.parent = parent or self.root
        return o

    # -- primitives (loc = centre of the primitive) -------------------------------------------
    def box(self, name, size, loc=(0, 0, 0), mat="@metal", rot=(0, 0, 0), bevel=0.012, parent=None):
        return self.add(name, mesh_box(name, *size), mat, loc, rot, parent, bevel)

    def rbox(self, name, size, loc=(0, 0, 0), mat="@metal", corner=0.1, batter=0.0, rot=(0, 0, 0), bevel=0.012,
             parent=None, open_top=False, top=None, seg=6):
        """Box centred at loc with rounded vertical corners (seg=1: chamfered); batter insets the
        top on every side (or give the top outline as top=(w, d))."""
        w, d, h = size
        if corner <= 1e-4 and batter == 0 and top is None and not open_top:
            return self.box(name, size, loc, mat, rot, bevel, parent)
        top = top or (max(0.02, w - 2 * batter), max(0.02, d - 2 * batter))
        me = mesh_rbox(name, (w, d), top, h, corner, seg=seg, open_top=open_top)
        return self.add(name, me, mat, loc, rot, parent, 0.0 if open_top else bevel)

    def cyl(self, name, r, h, loc=(0, 0, 0), mat="@metal", axis="z", verts=32, bevel=0.006,
            caps=True, r2=None, parent=None, smooth=True):
        me = mesh_cyl(name, r, r if r2 is None else r2, h, verts, caps)
        if smooth:
            set_smooth(me)
        return self.add(name, me, mat, loc, AXIS_ROT[axis], parent, bevel)

    def ring(self, name, r_out, thickness, h, loc=(0, 0, 0), mat="@metal", axis="z", verts=48, parent=None):
        """Open tube of outer radius r_out and wall thickness (inward)."""
        me = mesh_cyl(name, r_out, r_out, h, verts, caps=False)
        set_smooth(me)
        o = self.add(name, me, mat, loc, AXIS_ROT[axis], parent, 0.0)
        add_solidify(o, thickness)
        return o

    def lump(self, name, size, loc=(0, 0, 0), mat="@ore", rot=(0, 0, 0), seed=0, parent=None):
        me = mesh_lump(name, size, seed)
        set_smooth(me, 55)
        return self.add(name, me, mat, loc, rot, parent, 0.0)

    def torus(self, name, major, minor, loc=(0, 0, 0), mat="@accent", axis="z", parent=None):
        me = mesh_torus(name, major, minor)
        set_smooth(me, 80)
        return self.add(name, me, mat, loc, AXIS_ROT[axis], parent, 0.0)

    def frustum(self, name, top, bottom, h, loc=(0, 0, 0), mat="@metal", bevel=0.015, parent=None, wall=0.0):
        """wall > 0: open-topped shell with that wall thickness (bins, hoppers, truck beds)."""
        o = self.add(name, mesh_frustum(name, top, bottom, h, open_top=wall > 0), mat, loc, (0, 0, 0), parent,
                     0.0 if wall > 0 else bevel)
        if wall > 0:
            add_solidify(o, wall)
            if not self.blockout:
                add_bevel(o, min(bevel, wall * 0.4))
        return o

    def gear(self, name, teeth, module, thick, loc=(0, 0, 0), mat="@frame", parent=None):
        return self.add(name, mesh_gear(name, teeth, module, thick), mat, loc, (0, 0, 0), parent, 0.004)

    def curve(self, name, points, radius, mat="@frame", parent=None, caps=True, cyclic=False, smooth=False):
        """A round tube along points: straight segments (POLY), or with smooth=True a Bezier
        through every point with automatic handles, so a solved rope bends without kinks."""
        cu = bpy.data.curves.new(name, "CURVE")
        cu.dimensions = "3D"
        cu.bevel_depth = radius
        cu.bevel_resolution = 4
        cu.use_fill_caps = caps
        if smooth:
            cu.resolution_u = 4
            sp = cu.splines.new("BEZIER")
            sp.use_cyclic_u = cyclic
            sp.bezier_points.add(len(points) - 1)
            for p, co in zip(sp.bezier_points, points):
                p.co = co
                p.handle_left_type = p.handle_right_type = "AUTO"
        else:
            sp = cu.splines.new("POLY")
            sp.use_cyclic_u = cyclic
            sp.points.add(len(points) - 1)
            for p, co in zip(sp.points, points):
                p.co = (*co, 1.0)
        return self.add(name, cu, mat, (0, 0, 0), (0, 0, 0), parent, 0.0)

    def sweep(self, name, points, across, up, profile, mat="@frame", caps=True, attrs=None, parent=None,
              sharp_deg=50.0):
        """A ribbon or strap: the 2D profile [(u, v), ...] (u along `across`, v along `up`) carried
        through points with a frame per point. attrs: {name: one float per profile vertex per point}
        stored as point attributes for the material."""
        bm = bmesh.new()
        n = len(profile)
        rings = []
        for P, W, N in zip(points, across, up):
            P, W, N = Vector(P), Vector(W), Vector(N)
            rings.append([bm.verts.new(P + W * u + N * v) for u, v in profile])
        for a, c in zip(rings, rings[1:]):
            for k in range(n):
                bm.faces.new((a[k], a[(k + 1) % n], c[(k + 1) % n], c[k]))
        if caps:
            bm.faces.new(list(reversed(rings[0])))
            bm.faces.new(rings[-1])
        me = _mesh(name, bm)
        for key, vals in (attrs or {}).items():
            at = me.attributes.new(key, "FLOAT", "POINT")
            at.data.foreach_set("value", [float(x) for x in vals])
        set_smooth(me, sharp_deg)
        return self.add(name, me, mat, (0, 0, 0), (0, 0, 0), parent, 0.0)

    def aligned_cyl(self, name, r, h, center, direction, mat="@metal", verts=24, bevel=0.004, parent=None):
        """Cylinder centred at `center` whose axis points along `direction`."""
        me = mesh_cyl(name, r, r, h, verts, True)
        set_smooth(me)
        rot = Vector((0, 0, 1)).rotation_difference(Vector(direction).normalized()).to_euler()
        return self.add(name, me, mat, center, tuple(rot), parent, bevel)

    def set_body(self, lo, hi):
        self.body = (Vector(lo), Vector(hi))
