"""Frozen pass: snow, hoarfrost, ice and icicles over a finished model.

Factorio draws a building's `frozen_patch` over its normal sprite while the building is frozen
(Space Age, on planets whose entities need heating). Vanilla patches are partly transparent:
snow lies on upward faces, hoarfrost speckles the sides, water turns to ice and icicles hang
from overhanging rims. The paint underneath still shows through everywhere else.

The rig renders the patch in two sub-passes of one `frozen` layer (blender/factorio_rig.py):

    frozen          the whole model with snow, frost, ice and icicles, lit like the main pass
    frozen__cover   how much of each pixel is frozen (0-1), as a flat emission

The packer keeps the first, processed like a main layer, with the second as its alpha.

Material roles. Every material is a `surface` (snow on top, frost on the sides) unless it says
otherwise in a custom property `fa_frost`:

    ice       water, fully covered by clear ice with a little snow on it
    foliage   leaves and moss: heavier frost, lighter snow
    skip      never frosted (lamps, mist, holdouts)

Kit materials get their role from their name (ROLE_PREFIXES); set `fa_frost` on a material of a
hand-made model to choose its role.

Moving water stops when the machine freezes. Effect objects (outside the Static collection)
made of ice-role materials are sorted by shape, or by an `fa_frost` property on the object:

    fall      a falling sheet or jet (taller than 0.3 m and than it is wide): it leaves the
              render, and a fringe of ice spikes hangs from its top edge, the last water
              frozen at the lip
    splash    foam, spray and glints (under 0.25 m): they leave the render
    keep      anything else, such as a pool's surface: it turns to ice
"""
import math
import random

import bpy
import bmesh
from mathutils import Vector

COLLECTION = "Frozen"
ROLE_KEY = "fa_frost"
ROLES = ("surface", "ice", "foliage", "skip")
WATER_FATES = ("fall", "splash", "keep")    # object-level fa_frost, for moving water

DEFAULTS = {
    "snow": 0.65,           # share of upward faces under snow, 0-1
    "frost": 0.3,           # hoarfrost speckle on every other face, 0-1
    "icicles": 1.0,         # icicle density multiplier, 0 = none
    "icicle_length": 0.24,  # metres (1 tile = 1 m) for an average icicle
    "max_icicles": 900,
    "wilt": 0.4,            # how far frozen leaves dull toward frost-bitten olive, 0-1
    "shelter": 0.6,         # 0-1: how much overhead cover keeps snow off a face
    "seed": 1,
    "debug": None,          # "up", "sky" or "frost": write that factor to the cover pass instead
}

# Kit materials (blender/fakit) by name prefix. A material's own fa_frost property wins.
ROLE_PREFIXES = {
    "ice": ("FA_Raw", "FA_Filtered", "FA_Ripple", "FA_Aerated", "FA_Spill", "FA_Pool",
            "FA_Reflection", "FA_Jet", "FA_Foam", "FA_Bubbles", "FA_Sky", "FA_Icicle"),
    "foliage": ("FA_Leaf", "FA_Frond", "FA_Bracken", "FA_Ivy", "FA_Velvet", "FA_Cushion",
                "FA_Lichen"),
    "skip": ("FA_Lamp", "FA_Mist", "FA_Aerosol", "FA_Holdout", "FA_MaskShade"),
}

SNOW_RGB = (0.27, 0.29, 0.33)      # linear; the look and exposure lift it toward vanilla's snow
SNOW_SHADE = (0.15, 0.17, 0.21)    # bluish hollows in the snow
ICE_RGB = (0.15, 0.26, 0.32)
ICE_DEEP = (0.05, 0.14, 0.20)
ICICLE_RGB = (0.20, 0.29, 0.35)
WILT_RGB = (0.11, 0.115, 0.075)


def settings_from(cfg):
    s = dict(DEFAULTS)
    s.update({k: v for k, v in (cfg or {}).items() if k in DEFAULTS})
    return s


def role_of(mat):
    if mat is None:
        return "skip"
    role = mat.get(ROLE_KEY)
    if role:
        if role not in ROLES:
            raise ValueError(f"material {mat.name}: {ROLE_KEY} must be one of {ROLES}, not {role!r}")
        return role
    if mat.get("fa_mask") or mat.name.upper().startswith("MASK"):
        return "surface"
    for role, prefixes in ROLE_PREFIXES.items():
        if mat.name.startswith(prefixes):
            return role
    return "surface"


def _world_points(o, depsgraph):
    if o.type != "MESH":
        return []
    ev = o.evaluated_get(depsgraph)
    me = ev.to_mesh()
    pts = [ev.matrix_world @ v.co for v in me.vertices] if me is not None else []
    ev.to_mesh_clear()
    return pts


def water_fate(o, depsgraph):
    """What happens to a moving-water object when the machine freezes: fall, splash or keep."""
    fate = o.get(ROLE_KEY)
    if fate:
        if fate not in WATER_FATES:
            raise ValueError(f"object {o.name}: {ROLE_KEY} must be one of {WATER_FATES}, not {fate!r}")
        return fate
    pts = _world_points(o, depsgraph)
    if not pts:
        return "keep"
    dx, dy, dz = (max(p[i] for p in pts) - min(p[i] for p in pts) for i in range(3))
    if dz >= 0.3 and dz >= 0.6 * max(dx, dy):
        return "fall"
    if max(dx, dy, dz) < 0.25:
        return "splash"
    return "keep"


# --------------------------------------------------------------------------------------------
# Icicles
# --------------------------------------------------------------------------------------------
def _rim_points(objs, depsgraph, density, rng):
    """Points along edges where a downward face meets a side face: the lower rims of slabs,
    tanks, ledges and housings, where melt water would drip and freeze."""
    pts = []
    for o in objs:
        if o.type not in {"MESH", "CURVE"}:
            continue
        ev = o.evaluated_get(depsgraph)
        me = ev.to_mesh()
        if me is None:
            continue
        mw = ev.matrix_world
        nm = mw.to_3x3().inverted_safe().transposed()
        roles = [role_of(slot.material) for slot in o.material_slots] or ["surface"]
        if "surface" not in roles:          # no icicles off leaves, water or lamps
            ev.to_mesh_clear()
            continue
        bm = bmesh.new()
        bm.from_mesh(me)
        for e in bm.edges:
            if len(e.link_faces) != 2:
                continue
            if any(roles[min(f.material_index, len(roles) - 1)] != "surface" for f in e.link_faces):
                continue
            n0, n1 = ((nm @ f.normal).normalized() for f in e.link_faces)
            low, high = (n0, n1) if n0.z < n1.z else (n1, n0)
            if low.z > -0.6 or high.z < -0.3 or high.z > 0.5:
                continue
            a, b = mw @ e.verts[0].co, mw @ e.verts[1].co
            if min(a.z, b.z) < 0.3:          # footings and plinths sit on the ground
                continue
            length = (b - a).length
            expect = length * density
            count = int(expect) + (rng.random() < expect - int(expect))
            for _ in range(count):
                p = a.lerp(b, rng.random())
                out = Vector((high.x, high.y, 0))
                out = out.normalized() * 0.004 if out.length > 1e-6 else Vector()
                pts.append(p + out)
        bm.free()
        ev.to_mesh_clear()
    return pts


def _fall_points(falls, depsgraph, density, rng):
    """(point, drop) pairs along the top edge of each falling sheet: where the water left the
    lip, nudged outward so the spikes hang in front of it. drop is the sheet's height."""
    out = []
    for o in falls:
        pts = _world_points(o, depsgraph)
        if not pts:
            continue
        top_z = max(p.z for p in pts)
        drop = top_z - min(p.z for p in pts)
        rim = [p for p in pts if p.z >= top_z - 0.03]
        c_all = sum(pts, Vector()) / len(pts)
        c_rim = sum(rim, Vector()) / len(rim)
        outward = Vector((c_all.x - c_rim.x, c_all.y - c_rim.y, 0))
        if outward.length > 1e-6:
            # the band near the top also holds the start of the arc: keep its upstream edge
            outward.normalize()
            t0 = min(p.dot(outward) for p in rim)
            rim = [p for p in rim if p.dot(outward) <= t0 + 0.04]
            outward *= 0.025
        else:
            outward = Vector()
        span = max(max(p.x for p in rim) - min(p.x for p in rim), max(p.y for p in rim) - min(p.y for p in rim))
        for _ in range(max(3, round(span * density))):
            p = rng.choice(rim)
            out.append((Vector((p.x, p.y, top_z)) + outward, drop))
    return out


def _icicle(verts, faces, top, length, r, rng, sides=5, waist=(0.45, 0.45)):
    """A tapered cone hanging from top: waist = (fraction of the length, of the radius) of its
    middle ring."""
    base = len(verts)
    turn = rng.random() * math.tau
    for k in range(sides):
        a = turn + math.tau * k / sides
        verts.append(top + Vector((math.cos(a) * r, math.sin(a) * r, 0)))
    mid = top - Vector((rng.uniform(-.006, .006), rng.uniform(-.006, .006), length * waist[0]))
    for k in range(sides):
        a = turn + math.tau * (k + 0.5) / sides
        verts.append(mid + Vector((math.cos(a) * r * waist[1], math.sin(a) * r * waist[1], 0)))
    verts.append(top - Vector((rng.uniform(-.01, .01), rng.uniform(-.01, .01), length)))
    tip = len(verts) - 1
    for k in range(sides):
        k1 = (k + 1) % sides
        faces.append((base + k, base + k1, base + sides + k1, base + sides + k))
        faces.append((base + sides + k, base + sides + k1, tip))
    faces.append(tuple(base + k for k in reversed(range(sides))))


def _room_below(scene, dg, p, length, ignore):
    """How far an icicle hanging from p may reach: 70% of the gap to whatever is below it
    (objects in ignore, such as the water that stopped falling, are looked through)."""
    origin = p - Vector((0, 0, 0.004))
    for _ in range(8):
        hit, loc, _n, _i, obj, _m = scene.ray_cast(dg, origin, Vector((0, 0, -1)), distance=length * 1.4)
        if not hit:
            break
        if obj is not None and obj.name in ignore:
            origin = loc - Vector((0, 0, 0.002))
            continue
        length = min(length, (p.z - loc.z) * 0.7)
        break
    return min(length, (p.z - 0.06) * 0.7)       # the ground, in case nothing was hit


def build_icicles(scene, objs, s, collection, falls=()):
    """One mesh of tapered icicles under the rims of objs, and a fringe of ice spikes along the
    top edge of each falling sheet in falls (see water_fate), or None."""
    if s["icicles"] <= 0:
        return None
    rng = random.Random(s["seed"])
    dg = bpy.context.evaluated_depsgraph_get()
    pts = _rim_points(objs, dg, 16.0 * s["icicles"], rng)
    rng.shuffle(pts)
    pts = pts[: int(s["max_icicles"])]
    ignore = {o.name for o in falls}
    verts, faces = [], []
    sides = 5
    for p in pts:
        length = _room_below(scene, dg, p, s["icicle_length"] * rng.uniform(0.25, 1.0) ** 1.6 * 1.9, ignore)
        if length < 0.035:
            continue
        r = rng.uniform(0.016, 0.024) + 0.05 * length
        _icicle(verts, faces, p + Vector((0, 0, 0.012)), length, r, rng, sides)
    # Stopped water: close-set spikes whose wide tops touch, a frozen rim along the lip with a
    # ragged fringe below it, a few of them long.
    hung = _fall_points(falls, dg, 34.0 * s["icicles"], rng)
    for p, drop in hung:
        reach = min(0.6 * drop, 0.8) * max(0.5, s["icicle_length"] / DEFAULTS["icicle_length"])
        length = _room_below(scene, dg, p, reach * rng.uniform(0.15, 1.0) ** 1.2, ignore)
        if length < 0.03:
            continue
        r = rng.uniform(0.024, 0.034) + 0.035 * length
        _icicle(verts, faces, p + Vector((0, 0, rng.uniform(0.0, 0.014))), length, r, rng, sides,
                waist=(0.6, 0.62))         # fuller than a drip icicle, so the length reads
    if not faces:
        return None
    me = bpy.data.meshes.new("Icicles")
    me.from_pydata([tuple(v) for v in verts], [], faces)
    me.update()
    for poly in me.polygons:
        poly.use_smooth = True
    mat = bpy.data.materials.get("FA_Icicle") or bpy.data.materials.new("FA_Icicle")
    mat[ROLE_KEY] = "ice"
    mat.use_nodes = True
    me.materials.append(mat)
    obj = bpy.data.objects.new("Icicles", me)
    collection.objects.link(obj)
    print(f"[frost] {len(faces) // (2 * sides + 1)} icicles from {len(pts)} rim points"
          f" and {len(hung)} lip points of {len(falls)} falling sheet(s)", flush=True)
    return obj


# --------------------------------------------------------------------------------------------
# Materials
# --------------------------------------------------------------------------------------------
class _Graph:
    def __init__(self, nt, x0, y0):
        self.nt, self.x, self.y, self.added = nt, x0, y0, []

    def node(self, kind, **inputs):
        n = self.nt.nodes.new(kind)
        n.location = (self.x, self.y)
        self.y -= 180
        self.added.append(n)
        for key, v in inputs.items():
            if isinstance(v, bpy.types.NodeSocket):
                self.nt.links.new(v, n.inputs[key])
            else:
                n.inputs[key].default_value = v
        return n

    def math(self, op, a, b=0.0, clamp=True):
        n = self.node("ShaderNodeMath")
        n.operation, n.use_clamp = op, clamp
        for sock, v in zip(n.inputs, (a, b)):
            if isinstance(v, bpy.types.NodeSocket):
                self.nt.links.new(v, sock)
            else:
                sock.default_value = v
        return n.outputs[0]

    def mix_rgb(self, fac, a, b):
        """Colour a..b by fac; sockets by identifier, which stay put across Blender versions."""
        n = self.node("ShaderNodeMix")
        n.data_type = "RGBA"
        ins = {s.identifier: s for s in n.inputs}
        self.nt.links.new(fac, ins["Factor_Float"])
        ins["A_Color"].default_value = (*a, 1)
        ins["B_Color"].default_value = (*b, 1)
        return next(s for s in n.outputs if s.identifier == "Result_Color")

    def ramp(self, src, lo, hi):
        n = self.node("ShaderNodeMapRange")
        n.clamp = True
        n.interpolation_type = "SMOOTHSTEP"
        self.nt.links.new(src, n.inputs["Value"])
        n.inputs["From Min"].default_value, n.inputs["From Max"].default_value = lo, hi
        return n.outputs["Result"]


def _output_node(nt):
    outs = [n for n in nt.nodes if n.bl_idname == "ShaderNodeOutputMaterial"]
    for n in outs:
        if n.is_active_output:
            return n
    return outs[0] if outs else None


class FrostState:
    """Adds the frozen look to the scene for one layer, switches between the look and the cover
    sub-passes, and takes everything away again on restore()."""

    def __init__(self, scene, collections, cfg):
        self.s = s = settings_from(cfg)
        self.scene = scene
        self.collection = bpy.data.collections.get(COLLECTION) or bpy.data.collections.new(COLLECTION)
        if self.collection.name not in scene.collection.children:
            scene.collection.children.link(self.collection)
        objs = []
        for name in collections:
            c = bpy.data.collections.get(name)
            if c is not None and c is not self.collection:
                objs += [o for o in c.all_objects if not o.name.startswith("FA_")]
        # Effects stop with the machine: steam and spray leave the frozen render, falling water
        # leaves spikes of ice at its lip (water_fate), pools freeze where they are.
        static = bpy.data.collections.get("Static")
        dg = bpy.context.evaluated_depsgraph_get()
        moving = [o for o in objs if not o.hide_render and o.material_slots
                  and (static is None or o.name not in static.all_objects)]
        falls, self.hidden = [], []
        for o in moving:
            roles = {role_of(slot.material) for slot in o.material_slots}
            if roles == {"skip"}:
                self.hidden.append(o)
            elif roles == {"ice"}:
                fate = water_fate(o, dg)
                if fate != "keep":
                    self.hidden.append(o)
                if fate == "fall":
                    falls.append(o)
        self.icicles = build_icicles(scene, [o for o in objs if o not in self.hidden], s,
                                     self.collection, falls)
        for o in self.hidden:
            o.hide_render = True
        objs = [o for o in objs if o not in self.hidden]
        if self.icicles is not None:
            objs.append(self.icicles)
        mats = {slot.material for o in objs for slot in o.material_slots if slot.material}
        self.graphs = {}
        for mat in mats:
            role = role_of(mat)
            g = self._inject(mat, role)
            if g:
                self.graphs[mat.name] = g

    # each material keeps: its tree, output node, original surface socket, look and cover sockets
    def _inject(self, mat, role):
        if not mat.use_nodes:
            mat.use_nodes = True
        nt = mat.node_tree
        out = _output_node(nt)
        if out is None:
            return None
        surf = out.inputs["Surface"]
        orig = surf.links[0].from_socket if surf.is_linked else None
        if role == "skip":
            g = _Graph(nt, out.location.x - 1400, out.location.y - 900)
            black = g.node("ShaderNodeEmission", Strength=1.0)
            black.inputs["Color"].default_value = (0, 0, 0, 1)
            return {"tree": nt, "out": out, "orig": orig, "look": orig, "cover": black.outputs[0], "graph": g}
        s = self.s
        g = _Graph(nt, out.location.x - 1400, out.location.y - 900)
        geo = g.node("ShaderNodeNewGeometry")
        # Some lathed and swept meshes face inward; they shade the same, but "up" must not
        # depend on it. Flip the normal of any face the camera sees from behind.
        flip = g.math("SUBTRACT", 1.0, g.math("MULTIPLY", geo.outputs["Backfacing"], 2.0), clamp=False)
        normal = g.node("ShaderNodeVectorMath")
        normal.operation = "SCALE"
        g.nt.links.new(geo.outputs["Normal"], normal.inputs[0])
        g.nt.links.new(flip, normal.inputs["Scale"])
        normal = normal.outputs["Vector"]
        sep = g.node("ShaderNodeSeparateXYZ", Vector=normal)
        up = g.ramp(sep.outputs["Z"], 0.5, 0.92)
        # Overhead cover keeps snow off: sky visibility from an AO probe along the normal.
        ao = g.node("ShaderNodeAmbientOcclusion", Distance=2.5, Normal=normal)
        ao.only_local = False
        sky = g.ramp(ao.outputs["AO"], 0.2, 0.75)
        sky = g.math("ADD", g.math("MULTIPLY", sky, s["shelter"]), 1.0 - s["shelter"])
        drift = g.node("ShaderNodeTexNoise", Vector=geo.outputs["Position"], Scale=3.2, Detail=1.5,
                       Roughness=0.5)
        amount = s["snow"] * {"surface": 1.0, "ice": 0.3, "foliage": 0.6}[role]
        # Exposure (facing up, open to the sky) and drift noise add up to one field with a
        # sharp threshold: snow lies in crisp patches, never as a translucent wash.
        exposed = g.math("MULTIPLY", up, sky)
        field = g.math("ADD", g.math("MULTIPLY", drift.outputs["Fac"], 0.65), g.math("MULTIPLY", exposed, 0.35))
        thr = 0.72 - 0.2 * amount
        snow = g.math("MULTIPLY", g.ramp(field, thr - 0.02, thr + 0.02), g.ramp(exposed, 0.05, 0.2))
        speck = g.node("ShaderNodeTexNoise", Vector=geo.outputs["Position"], Scale=34.0, Detail=2.0,
                       Roughness=0.7)
        frost_amt = s["frost"] * (1.6 if role == "foliage" else 1.0)
        fthr = 0.72 - 0.16 * min(frost_amt, 1.5)
        frost = g.math("MULTIPLY", g.ramp(speck.outputs["Fac"], fthr - 0.05, fthr + 0.05),
                       min(1.0, 0.55 * frost_amt + 0.15))
        cover = g.math("MAXIMUM", snow, frost)

        # snow: bright, rough, a little blue in its hollows
        shade = g.mix_rgb(drift.outputs["Fac"], SNOW_SHADE, SNOW_RGB)
        bump = g.node("ShaderNodeBump", Strength=0.35, Distance=0.02, Height=speck.outputs["Fac"], Normal=normal)
        snow_bsdf = g.node("ShaderNodeBsdfPrincipled", Roughness=0.62, Normal=bump.outputs["Normal"])
        g.nt.links.new(shade, snow_bsdf.inputs["Base Color"])
        snow_bsdf.inputs["Specular IOR Level"].default_value = 0.3

        if role == "ice" and mat.name.startswith("FA_Icicle"):
            # icicles: pale and glossy
            ice = g.node("ShaderNodeBsdfPrincipled", Roughness=0.25, Metallic=0.0)
            ice.inputs["Base Color"].default_value = (*ICICLE_RGB, 1)
            ice.inputs["Coat Weight"].default_value = 0.8
            look, cover_value = ice, 1.0
        elif role == "ice":
            veins = g.node("ShaderNodeTexVoronoi", Vector=geo.outputs["Position"], Scale=7.0)
            veins.feature = "DISTANCE_TO_EDGE"
            crack = g.ramp(veins.outputs["Distance"], 0.0, 0.05)
            tone = g.mix_rgb(crack, ICE_DEEP, ICE_RGB)
            ice = g.node("ShaderNodeBsdfPrincipled", Roughness=0.34, Metallic=0.0)
            g.nt.links.new(tone, ice.inputs["Base Color"])
            ice.inputs["Coat Weight"].default_value = 0.6
            look = g.node("ShaderNodeMixShader", Fac=g.math("MAXIMUM", snow, g.math("MULTIPLY", frost, 0.5)))
            g.nt.links.new(ice.outputs[0], look.inputs[1])
            g.nt.links.new(snow_bsdf.outputs[0], look.inputs[2])
            cover_value = 1.0
        elif role == "foliage":
            # Frost-bitten leaves: the patch carries a dull olive at `wilt` opacity, so the
            # living colours underneath still vary the result. Snow and frost sit on top.
            dull = g.node("ShaderNodeBsdfPrincipled", Roughness=0.85)
            dull.inputs["Base Color"].default_value = (*WILT_RGB, 1)
            look = g.node("ShaderNodeMixShader", Fac=cover)
            g.nt.links.new(dull.outputs[0], look.inputs[1])
            g.nt.links.new(snow_bsdf.outputs[0], look.inputs[2])
            cover_value = g.math("MAXIMUM", cover, s["wilt"])
        else:
            look = g.node("ShaderNodeMixShader", Fac=cover)
            if orig is not None:
                g.nt.links.new(orig, look.inputs[1])
            g.nt.links.new(snow_bsdf.outputs[0], look.inputs[2])
            cover_value = cover
        probe = {"up": up, "sky": sky, "frost": frost}.get(s["debug"])
        if probe is not None:
            cover_value = probe
        em = g.node("ShaderNodeEmission", Strength=1.0)
        if isinstance(cover_value, float):
            em.inputs["Color"].default_value = (cover_value,) * 3 + (1,)
        else:
            g.nt.links.new(cover_value, em.inputs["Color"])
        return {"tree": nt, "out": out, "orig": orig, "look": look.outputs[0], "cover": em.outputs[0], "graph": g}

    def mode(self, which):
        """'look' renders the frozen model, 'cover' how frozen each pixel is."""
        for g in self.graphs.values():
            sock = g[which]
            surf = g["out"].inputs["Surface"]
            for link in list(surf.links):
                g["tree"].links.remove(link)
            if sock is not None:
                g["tree"].links.new(sock, surf)

    def restore(self):
        for g in self.graphs.values():
            surf = g["out"].inputs["Surface"]
            for link in list(surf.links):
                g["tree"].links.remove(link)
            if g["orig"] is not None:
                g["tree"].links.new(g["orig"], surf)
            for n in g["graph"].added:
                g["tree"].nodes.remove(n)
        self.graphs = {}
        for o in self.hidden:
            o.hide_render = False
        self.hidden = []
        if self.icicles is not None:
            me = self.icicles.data
            bpy.data.objects.remove(self.icicles)
            bpy.data.meshes.remove(me)
            self.icicles = None
        mat = bpy.data.materials.get("FA_Icicle")
        if mat is not None and mat.users == 0:
            bpy.data.materials.remove(mat)
        if self.collection.name in self.scene.collection.children:
            self.scene.collection.children.unlink(self.collection)
