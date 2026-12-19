"""Creatures in the kit's camera and light: a jointed arthropod built from a creature spec, its
gait and poses keyframed in one scene, rendered through factorio_rig in 16 directions, and the
nest it spawns from.

What Wube does (FFF-268, 279, 424, 425), and how this follows it:
  * a modular shell that can be tinted per tier: the plates are mask material, so the `mask`
    layer tints them in game (vanilla biters and spitters share one sheet across tiers);
  * the walk loop matches the movement speed so feet don't slide: a foot in stance moves back
    exactly as far as the body moves forward, and the mod sets distance_per_frame to
    stride / frames;
  * legs bend at hip and knee and never stretch: every leg is a chain of rigid segments solved
    with two-bone inverse kinematics, the knee bending up and out;
  * anatomy that could have evolved on Earth: an isopod's overlapping plates, coxa / femur /
    tibia / tarsus, eyes and antennae, and no jaws.

One scene holds every clip on its own frame range (run, feed, death, nest). The model faces +Y
(north, direction 0); factorio_rig turns FA_Pivot clockwise for the other directions. Units
are tiles at tier scale 1. Everything is seeded: the same spec renders the same pixels.
Electric arcs are separate meshes, one set per frame, shown only on their frame: they are
pure light (transparent in the main pass) and land in the glow layer.

`render.size` scales the whole scene (creature and nest) from model units to tiles, so the
numbers in the spec keep their proportions: with size 1.6 a body 0.66 long is 1.06 tiles, about a
small biter. Lengths written to creature.json are in tiles.
"""
import json
import math
import os
import random
import zlib

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

import factorio_rig as fr
from fakit.resource import Nodes, lin

COLL = "FA_Creature"
SIZE = 1.0          # tiles per model unit (render.size), set by build_scene
NEST_COLL = "FA_Nest"
CLIP_START = {"run": 1, "feed": 101, "death": 201, "nest": 301}
UP = Vector((0.0, 0.0, 1.0))


def log(*a):
    print("[creature]", *a, flush=True)


def smooth(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3.0 - 2.0 * x)


def lerp(a, b, t):
    return a + (b - a) * t


# ------------------------------------------------------------------------------------ spec
DEFAULTS = {
    "body": {"length": 0.66, "width": 0.36, "height": 0.12, "clearance": 0.075, "belly": 0.28,
             "plan": 2.4, "taper": 0.12,
             "plates": [0.80, 0.56, 0.33, 0.11, -0.11, -0.33, -0.56, -0.80, -1.0],
             "plate_rise": 0.022, "plate_thickness": 0.014, "skirt": 0.032,
             # a generated shell replaces the lofted body, plates and head:
             # {file: shell.ply (tools/creature_mesh.py shell), length: overall, shift: along y}
             "mesh": None},
    "head": {"length": 0.14, "width": 0.27, "height": 0.10, "eye": 0.024, "antenna": 0.15,
             "antenna_segments": 7, "palp": 0.07, "probe": 0.05, "probe_radius": 0.007,
             "eye_at": [0.45, 0.55],    # on a generated shell: along the head, up its side
             "eyes": "side",            # or "front": a pair of small eyes on the face; or "fangs":
                                        # beads just outside the fangs' roots
             "mouth": "siphon",         # or "fangs": a pair of hooked chelicerae that stab
             "palp_claw": 0.0,          # a hooked claw on each palp's tip (its size; 0: none)
             "palp_style": "beads",     # or "armoured": four leg-like segments ending in a point
             "palp_radius": 0.0085,
             "palp_at": [0.028, 0.03]},  # their roots: out from the midline, back from the mouth
    "legs": {"pairs": 4, "at": [0.62, 0.25, -0.12, -0.48], "spread": [55, 15, -20, -52],
             "reach": [0.21, 0.20, 0.20, 0.22], "coxa": 0.025, "trochanter": 0.018, "femur": 0.13,
             "genu": 0.03, "tibia": 0.10, "tarsus": 0.07, "radius": 0.017, "knee_up": 0.45,
             "hair": 0.0,            # long pale bristles on every segment, in leg radii (0: none)
             "talon": 1.0,           # the talons' size
             "claw": "talons"},      # or "point": one long dark point with a spur
    "filaments": {"plates": [1, 2, 4, 5], "offset": 0.45, "length": 0.11, "radius": 0.0038,
                  "tail": 2, "per_plate": 2,      # spread evenly from -offset to +offset
                  "bulb": 2.2},                   # the glowing tip, times the radius (0: none)
    "arcs": {"run": [0, 2], "feed": [2, 4], "radius": 0.0035, "jitter": 0.18},
    "palette": {"copper_dark": "#3a2217", "copper": "#74432e", "copper_light": "#aa6c47",
                "tarnish": "#55544a", "belly": "#3a2419", "joint": "#22170f", "eye": "#0a0c0f",
                "filament": "#b9c6cf", "glow": "#8fd8ff", "probe": "#c88a5a",
                "verdigris": "#41695d", "verdigris_light": "#6f9a88", "hair": "#b9ae96",
                "talon": "#1d120c"},
    "tarnish": 0.55,         # how far the tarnish patches go toward palette.tarnish
    "crevice": 0.45,         # brightness left in the deepest crevices of the copper
    "crevice_reach": 0.03,   # model units the crevice shading looks for cover
    "verdigris": 0.0,        # how much of the copper is crusted blue-green (0 to 1)
    "wear": 0.0,             # bright worn copper on the raised edges (0 to 1)
    "roughen": 0.0,          # added roughness: less gloss, more weathered
    "glow_strength": 4.0,
    "whisker_glow": 0.6,
    "gait": {"frames": 16, "stride": 0.44, "lift": 0.045, "duty": 0.5, "wave": 0.06},
    "feed": {"frames": 16, "pitch": 9.0, "wall_gap": 0.012},
    "death": {"frames": 12},
    "nest": {"frames": 16, "variations": 4, "radius": 1.1, "eggs": [0.30, 0.42], "beads": 26,
             "splats": 8, "arcs": [2, 4], "cracked": 2, "canvas": [4.0, 4.0], "px_per_tile": 64,
             "mesh": None,          # {file: nest.ply (tools/creature_mesh.py mound), fit: 1.0}
             "palette": {"egg": "#363e47", "egg_light": "#5c6672", "crack": "#121417",
                         "hide": "#50242a", "hide_light": "#bc7950", "root": "#261a16", "root_light": "#805139",
                         "resin": "#3d1d07", "resin_light": "#b5651c", "bead": "#111712",
                         "cap": "#b06c44"}},
    "render": {"size": 1.0, "canvas": [1.7, 1.7], "px_per_tile": 128, "samples": 64, "directions": 16,
               "icon_direction": 0.40},
}


def merged(spec):
    out = {}
    for k, v in DEFAULTS.items():
        if isinstance(v, dict):
            out[k] = {**v, **(spec.get(k) or {})}
            if k == "nest":
                out[k]["palette"] = {**v["palette"], **((spec.get(k) or {}).get("palette") or {})}
        else:
            out[k] = spec.get(k, v)
    return out


# ------------------------------------------------------------------------------- geometry
def superellipse(phi, n):
    c, s = math.cos(phi), math.sin(phi)
    return math.copysign(abs(c) ** (2.0 / n), c), math.copysign(abs(s) ** (2.0 / n), s)


class Shape:
    """The body as a surface: t runs from -1 (rear) to 1 (front), phi around the section
    (0 = right margin, pi/2 = top). Long, nearly parallel sides like a woodlouse; a dome over
    a shallow belly."""

    def __init__(self, b, y0=0.0):
        self.L, self.W, self.H = b["length"], b["width"], b["height"]
        self.belly, self.p, self.taper = b["belly"], b["plan"], b["taper"]
        self.z = b["clearance"] + self.belly * self.H      # height of the side margin
        self.y0 = y0

    def hw(self, t):
        a = max(0.0, 1.0 - abs(t) ** self.p) ** (1.0 / self.p)
        return self.W / 2 * a * (1.0 - self.taper * max(-t, 0.0) ** 2)

    def top(self, t):
        return self.H * max(0.0, 1.0 - abs(t) ** 2.6) ** 0.5

    def bottom(self, t):
        return self.belly * self.H * max(0.0, 1.0 - abs(t) ** 2.6) ** 0.5

    def y(self, t):
        return self.y0 + t * self.L / 2

    def t_of(self, y):
        return (y - self.y0) / (self.L / 2)

    def point(self, t, phi, offset=0.0):
        c, s = superellipse(phi, 2.3)
        h = self.top(t) if s >= 0 else self.bottom(t)
        p = Vector((self.hw(t) * c, self.y(t), self.z + h * s))
        if offset:
            p += self.normal(t, phi) * offset
        return p

    def normal(self, t, phi):
        e = 1e-3
        dt = self.point(min(t + e, 0.999), phi) - self.point(max(t - e, -0.999), phi)
        dp = self.point(t, phi + e) - self.point(t, phi - e)
        n = dp.cross(dt)
        if n.length < 1e-9:
            return UP.copy()
        n.normalize()
        centre = Vector((0.0, self.y(t), self.z))
        return n if n.dot(self.point(t, phi) - centre) >= 0 else -n


class MeshShape:
    """Shape's answers measured on a generated shell (tools/creature_mesh.py shell): the head
    toward +Y, the floor (a flat belly) at the clearance. t runs from -1 at the rear to 1 at
    the neck, so leg positions mean the same as on the lofted body."""

    def __init__(self, co, clearance, bvh):
        import numpy as np
        self.bvh = bvh
        ys = co[:, 1]
        self.y_rear, self.y_front = float(ys.min()), float(ys.max())
        self.floor = clearance
        bins = 96
        idx = np.clip(((ys - self.y_rear) / (self.y_front - self.y_rear) * bins).astype(int), 0, bins - 1)
        hw, side = np.zeros(bins), np.full(bins, np.nan)
        for i in range(bins):
            sel = co[idx == i]
            if len(sel):
                j = np.argmax(np.abs(sel[:, 0]))
                hw[i], side[i] = abs(sel[j, 0]), sel[j, 2]
        self._ys = self.y_rear + (np.arange(bins) + 0.5) * (self.y_front - self.y_rear) / bins
        self._hw = hw
        # the neck: coming from the front, where the shell first gets 70 % as wide as it will be
        wide = np.nonzero(hw >= 0.7 * hw.max())[0]
        self.neck = float(self._ys[wide.max()])
        mid = (self._ys > self.y_rear + 0.25 * (self.neck - self.y_rear)) & (self._ys < self.neck - 0.1 * (self.neck - self.y_rear))
        self.z = float(np.nanmedian(side[mid]))          # height of the side margin (the skirt)
        self.L = self.neck - self.y_rear
        self.W = 2.0 * float(hw.max())
        self.y0 = (self.neck + self.y_rear) / 2

    def hw(self, t):
        import numpy as np
        return float(np.interp(self.y(t), self._ys, self._hw))

    def y(self, t):
        return self.y0 + t * self.L / 2

    def t_of(self, y):
        return (y - self.y0) / (self.L / 2)

    def bottom(self, t):
        return self.z - self.floor

    def cast(self, origin, direction):
        """First hit on the shell from `origin` along `direction`: (point, normal) or None."""
        hit, n, _, _ = self.bvh.ray_cast(Vector(origin), Vector(direction).normalized())
        return (hit, n) if hit is not None else None

    def surface_down(self, x, y):
        return self.cast((x, y, 10.0), (0.0, 0.0, -1.0))

    def top_profile(self, n=240):
        """Height of the top along the midline (averaged with two parallel lines), sampled over
        the body: plate seams are its sharp dips."""
        out = []
        for i in range(n):
            y = self.y_rear + (i + 0.5) * self.L / n
            zs = [h[0].z for h in (self.surface_down(dx * self.W * 0.12, y) for dx in (-1, 0, 1)) if h]
            out.append((y, sum(zs) / len(zs) if zs else float("nan")))
        return out

    def seams(self, min_gap):
        """Plate seams from the top profile, front to back."""
        import numpy as np
        prof = np.array(self.top_profile())
        y, z = prof[:, 0], prof[:, 1]
        ok = np.isfinite(z)
        y, z = y[ok], z[ok]
        w = max(3, int(len(z) * 0.06) | 1)
        trend = np.convolve(np.pad(z, w // 2, mode="edge"), np.ones(w) / w, mode="valid")
        r = z - trend
        cut = -0.6 * np.std(r)
        found = []
        for i in range(1, len(r) - 1):
            if r[i] < cut and r[i] <= r[i - 1] and r[i] <= r[i + 1]:
                if found and y[i] - found[-1][0] < min_gap:
                    if r[i] < found[-1][1]:
                        found[-1] = (y[i], r[i])
                    continue
                found.append((y[i], r[i]))
        return sorted((float(s[0]) for s in found), reverse=True)


def import_ply(path, name, coll, parent):
    """A PLY from tools/creature_mesh.py, already in the creature frame, as one object."""
    if not path or not os.path.isfile(path):
        raise ValueError(f"mesh file not found: {path}")
    before = set(bpy.data.objects)
    bpy.ops.wm.ply_import(filepath=path)
    obj = next(o for o in bpy.data.objects if o not in before and o.type == "MESH")
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    obj.name = obj.data.name = name
    obj.matrix_world = Matrix.Identity(4)
    return link(obj, coll, parent)


def mesh_coords(me):
    import numpy as np
    co = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", co)
    return co.reshape(-1, 3).astype(np.float64)


def set_coords(me, co):
    me.vertices.foreach_set("co", co.astype("float32").ravel())
    me.update()


def mesh_from(name, verts, faces, smooth_shade=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    me.validate()
    me.update()
    for p in me.polygons:
        p.use_smooth = smooth_shade
    return me


def loft(name, rings, closed=True, cap=True):
    """Quads between consecutive rings (same vertex count). Rings go rear to front and each
    ring runs counter-clockwise seen from the rear, which makes the normals point outward."""
    return mesh_from(name, *loft_data(rings, closed, cap))


def loft_data(rings, closed=True, cap=True):
    """loft's vertices and faces, to combine several lofts into one mesh."""
    verts, faces = [], []
    m = len(rings[0])
    for ring in rings:
        verts.extend(ring)
    span = range(m) if closed else range(m - 1)
    for i in range(len(rings) - 1):
        a, b = i * m, (i + 1) * m
        for k in span:
            k2 = (k + 1) % m
            faces.append((b + k, b + k2, a + k2, a + k))
    if cap and closed:
        for i, rev in ((0, False), (len(rings) - 1, True)):
            c = len(verts)
            verts.append(sum(rings[i], Vector()) / m)
            for k in range(m):
                f = (i * m + k, i * m + (k + 1) % m, c)
                faces.append(f[::-1] if rev else f)
    return verts, faces


def tube(name, path, radii, ring=8, ref=UP):
    """A closed tube along `path` with a radius per point."""
    return loft(name, tube_rings(path, radii, ring, ref))


def tube_rings(path, radii, ring=8, ref=UP):
    rings = []
    for i, p in enumerate(path):
        t = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
        side = t.cross(ref)
        if side.length < 1e-4:
            side = t.cross(Vector((1.0, 0.0, 0.0)))
        side.normalize()
        up = side.cross(t).normalized()
        rings.append([p + (side * math.cos(a) + up * math.sin(a)) * radii[i]
                      for a in (k * math.tau / ring for k in range(ring))])
    return rings


def segment_mesh(name, r0, r1, ring=10, rows=11, band=0.12):
    """A leg segment of unit length along +Z (scaled to length per frame): tapered, with a
    flared band at each end like the joints of a woodlouse's leg."""
    rings = []
    for j in range(rows):
        z = j / (rows - 1)
        r = lerp(r0, r1, z) * (1.0 + band * math.exp(-((z - 0.06) / 0.07) ** 2)
                               + 0.6 * band * math.exp(-((z - 0.94) / 0.06) ** 2)
                               + 0.06 * math.sin(math.pi * z))
        rings.append([Vector((r * math.cos(a), r * math.sin(a), z))
                      for a in (k * math.tau / ring for k in range(ring))])
    return loft(name, rings)


def mesh_parts(name, parts):
    """One mesh from several closed lofts (each a list of rings, or (rings, material index)),
    normals made consistent."""
    verts, faces, slots = [], [], []
    for p in parts:
        rings, slot = p if isinstance(p, tuple) else (p, 0)
        v, f = loft_data(rings)
        n = len(verts)
        verts.extend(v)
        faces.extend(tuple(i + n for i in face) for face in f)
        slots.extend([slot] * len(f))
    me = fix_normals(mesh_from(name, verts, faces))
    if any(slots):
        me.polygons.foreach_set("material_index", slots)
    return me


def fix_normals(me):
    """Normals pointing out of each closed piece, whatever order the faces were built in."""
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    return me


def ellipsoid_rings(center, radii, ring=8, rows=6):
    """Rings of an ellipsoid along +Z, for mesh_parts."""
    out = []
    for j in range(1, rows):
        v = math.pi * j / rows
        z, w = -math.cos(v), math.sin(v)
        out.append([center + Vector((radii[0] * w * math.cos(a), radii[1] * w * math.sin(a), radii[2] * z))
                    for a in (k * math.tau / ring for k in range(ring))])
    return out


def torus_mesh(name, center, normal, R, r, seg=16, ring=6):
    """A ring of tube radius r around `center`, radius R, lying across `normal`."""
    n = Vector(normal).normalized()
    u = n.orthogonal().normalized()
    v = n.cross(u)
    rings = []
    for i in range(seg):
        a = math.tau * i / seg
        radial = u * math.cos(a) + v * math.sin(a)
        c = Vector(center) + radial * R
        rings.append([c + (radial * math.cos(b) + n * math.sin(b)) * r
                      for b in (k * math.tau / ring for k in range(ring))])
    verts, faces = loft_data(rings + [rings[0]], cap=False)
    return fix_normals(mesh_from(name, verts, faces))


def fangs_mesh(name, length, radius):
    """A pair of chelicerae along +Z (local +Y up), side by side: each a thick armoured base
    tapering into a fang that hooks down and in at the tip. Slot 0 armour, 2 the fang tips,
    1 a few bristles."""
    parts = []
    for side in (-1, 1):
        x0 = side * radius * 1.15
        # a rounded knuckle at the root, swelling, then narrowing over the fang's root
        parts.append(ellipsoid_rings(Vector((x0, 0.0, 0.0)), (radius, radius, radius * 0.9), ring=14, rows=8))
        base = [Vector((x0, 0.0, 0.0)), Vector((x0, 0.0, length * 0.15)), Vector((x0 * 1.05, 0.0, length * 0.32)),
                Vector((x0, -radius * 0.1, length * 0.5)), Vector((x0 * 0.98, -radius * 0.2, length * 0.62))]
        parts.append(tube_rings(base, [radius * k for k in (0.97, 1.3, 1.25, 1.0, 0.82)], 14))
        hook = []
        for t in (0.0, 0.25, 0.5, 0.75, 1.0):      # in toward the other, the tips crossing
            hook.append(Vector((x0 * (1.0 - 1.1 * t), -radius * (0.1 + 1.6 * t * t),
                                length * (0.5 + 0.47 * (1.0 - (1.0 - t) ** 2)))))
        parts.append((tube_rings(hook, [radius * k for k in (0.85, 0.7, 0.5, 0.28, 0.03)], 8), 2))
        for k in range(4):                    # bristles along the inner edge
            z = length * (0.15 + 0.1 * k)
            b = Vector((x0 - side * radius * 0.9, -radius * 0.3, z))
            parts.append((tube_rings([b, b + Vector((-side * 0.4, -0.5, 0.7)).normalized() * radius * 1.6],
                                     [radius * 0.07, 0.0003], 4), 1))
    return mesh_parts(name, parts)


def bead_chain(start, dirs, lens, radii, ring=7):
    """Rings for a chain of beads (an antenna or a palp): each bead pinched at both ends, so the
    segments read one by one. dirs and lens per bead, radii as (first, last)."""
    parts, p = [], Vector(start)
    n = len(lens)
    for i, (d, l) in enumerate(zip(dirs, lens)):
        d = Vector(d).normalized()
        r = lerp(radii[0], radii[1], i / max(n - 1, 1))
        prof = ((0.0, 0.7), (0.15, 1.0), (0.55, 1.08), (0.88, 0.95), (1.0, 0.68))
        path = [p + d * (l * u) for u, _ in prof]
        parts.append(tube_rings(path, [r * k for _, k in prof], ring))
        p = p + d * l
    return parts, p


HAIRS = {"coxa": 3, "trochanter": 2, "femur": 12, "genu": 4, "tibia": 12, "tarsus": 7}


def leg_segment(name, kind, length, r0, r1, ring=14, hair=0.0, talon=1.0, claw="talons", parts_only=False):
    """An armoured leg segment `length` long along +Z, local +Y on top (seg_matrix's frame),
    after the reference and a mite's leg: a neck that sits in the previous segment's cuff, a
    slightly swollen shaft, a flared cuff with a hard lip at the far end and short spines. The
    genu (the knee) carries a knuckle; the trochanter is a short ring. The tarsus is two short
    beads, then a pair of big hooked talons and a small one between them, whose tips end at
    z = length, the foot. `hair` sets long pale bristles along the segment (their length, in
    radii; 0: none), material slot 1; the talons (`talon`: their size) are slot 2. With
    `claw="point"` the tarsus instead tapers to one long dark point, with a small spur under it,
    as a spider's or a tick's leg does."""
    def bead(u0, u1, neck, cuff):
        d = u1 - u0
        return [(u0, neck), (u0 + 0.08 * d, neck), (u0 + 0.2 * d, 1.0), (u0 + 0.5 * d, 1.07),
                (u1 - 0.22 * d, 1.03), (u1 - 0.1 * d, cuff), (u1 - 0.03 * d, cuff * 1.03), (u1, 0.78)]

    knuckle = (0.0, 0.0)
    if kind == "coxa":                           # rounded where it leaves the shell
        rows = [(0.0, 0.35), (0.06, 0.8), (0.16, 1.0)] + bead(0.0, 1.0, 1.0, 1.1)[3:]
    elif kind == "trochanter":
        rows = [(0.0, 0.8), (0.18, 0.95), (0.5, 1.05), (0.8, 1.08), (0.94, 1.1), (1.0, 0.8)]
    elif kind == "genu":
        rows = bead(0.0, 1.0, 0.86, 1.1)
        knuckle = (0.3, 0.3)                     # the knee cap, over the bend
    elif kind == "tarsus" and claw == "point":
        rows = bead(0.0, 0.42, 0.82, 1.14) + [(0.46, 0.92), (0.58, 0.82), (0.7, 0.66), (0.8, 0.5), (0.84, 0.36)]
    elif kind == "tarsus":
        rows = bead(0.0, 0.38, 0.82, 1.14) + bead(0.4, 0.72, 0.86, 1.12) + [(0.76, 0.75), (0.8, 0.5)]
    else:
        rows = bead(0.0, 1.0, 0.82, 1.18)
        if kind == "femur":
            knuckle = (0.9, 0.1)

    def radius(u):
        for (ua, ka), (ub, kb) in zip(rows, rows[1:]):
            if ua <= u <= ub:
                return lerp(r0, r1, u) * lerp(ka, kb, (u - ua) / max(ub - ua, 1e-6))
        return lerp(r0, r1, u) * rows[-1][1]

    def section(u, k, a):
        bump = knuckle[1] * math.exp(-((u - knuckle[0]) / 0.22) ** 2) * max(0.0, math.sin(a)) ** 2
        rr = lerp(r0, r1, u) * k * (1.0 + bump)
        return Vector((rr * 0.94 * math.cos(a), rr * 1.06 * math.sin(a), u * length))

    angles = [i * math.tau / ring for i in range(ring)]
    parts = [[[section(u, k, a) for a in angles] for u, k in rows]]

    def spine(u, a, size, lean=0.65):
        # a thorn from the surface at (u, angle a), leaning toward the far end
        n = Vector((math.cos(a), math.sin(a), 0.0))
        base = section(u, radius(u) / lerp(r0, r1, u), a) - n * 0.2 * radius(u)
        d = (n * math.cos(lean) + Vector((0.0, 0.0, 1.0)) * math.sin(lean)).normalized()
        parts.append(tube_rings([base, base + d * size * 0.5, base + d * size],
                                [size * 0.24, size * 0.13, 0.0006], 5))

    below = -math.pi / 2
    if kind == "femur":
        spine(0.55, below - 0.7, 0.9 * r0)
        spine(0.75, below + 0.7, 0.9 * r0)
    elif kind == "genu":
        spine(0.7, below + 0.4, 0.6 * r0)
    elif kind == "tibia":
        spine(0.5, below + 0.5, 0.7 * r0)
        spine(0.86, -0.35, 1.1 * r0)
        spine(0.86, math.pi + 0.35, 1.1 * r0)
    elif kind == "tarsus" and claw == "point":
        spine(0.33, below, 0.7 * r0)
        rc = r1 * talon
        # the point: a dark tapering spike to the ground (z = length), and a small hooked spur
        # under it
        tip = [Vector((0.0, 0.0, length * z)) for z in (0.76, 0.86, 0.94, 1.0)]
        tip[-1].y -= rc * 0.15
        parts.append((tube_rings(tip, [rc * 0.62, rc * 0.42, rc * 0.2, 0.0006], 8), 2))
        spur = [Vector((0.0, -rc * (0.3 + 0.9 * t), length * (0.8 + 0.09 * t - 0.02 * t * t))) for t in (0.0, 0.5, 1.0)]
        parts.append((tube_rings(spur, [rc * 0.22, rc * 0.14, 0.0005], 5), 2))
    elif kind == "tarsus":
        spine(0.33, below, 0.7 * r0)
        rc = r1 * talon
        z0 = 0.62
        # two big talons, up over the tip and hooked down to the ground (z = length), and a
        # smaller one between them, as in the reference
        for sx, big in ((-1, 1.0), (1, 1.0), (0, 0.62)):
            path = []
            for t in (0.0, 0.2, 0.4, 0.6, 0.8, 1.0):
                lift = rc * big * (0.25 + 1.9 * t - 3.1 * t * t)
                path.append(Vector((sx * rc * (0.3 + 0.25 * t), lift,
                                    length * (z0 + (1.0 - z0) * big * (1.0 - (1.0 - t) ** 2)))))
            radii = [rc * big * k for k in (0.55, 0.5, 0.42, 0.3, 0.16)] + [0.0008]
            parts.append((tube_rings(path, radii, 6, ref=Vector((1.0, 0.0, 0.0))), 2))
    if hair > 0.0:
        # long pale bristles, mostly under and to the sides, leaning toward the far end; the
        # same on every leg of a kind, which nobody sees, and stable from run to run
        rng = random.Random(zlib.crc32(kind.encode()))
        top = 0.62 if kind == "tarsus" else 0.95
        for _ in range(HAIRS.get(kind, 0)):
            u = rng.uniform(0.12, top)
            a = rng.choice((below, below, -0.2, math.pi + 0.2, math.pi / 2)) + rng.uniform(-0.6, 0.6)
            rr = radius(u)
            n = Vector((math.cos(a), math.sin(a), 0.0))
            base = section(u, rr / lerp(r0, r1, u), a) - n * 0.25 * rr
            lean = rng.uniform(0.35, 0.8)
            d = (n * math.cos(lean) + Vector((0.0, 0.0, 1.0)) * math.sin(lean)).normalized()
            size = hair * r0 * rng.uniform(0.7, 1.2)
            mid = base + d * size * 0.5 + Vector((0.0, 0.0, size * 0.08))
            parts.append((tube_rings([base, mid, base + d * size + Vector((0.0, 0.0, size * 0.18))],
                                     [r0 * 0.05, r0 * 0.035, 0.0004], 4), 1))
    return parts if parts_only else mesh_parts(name, parts)


def sphere_mesh(name, r, seg=12, rings=8, squash=1.0):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=rings, radius=r)
    for v in bm.verts:
        v.co.z *= squash
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    return me


def seg_matrix(a, b, unit=1.0):
    """Object matrix for a segment mesh `unit` long along +Z, from a to b."""
    d = b - a
    length = max(d.length, 1e-6)
    z = d / length
    ref = UP if abs(z.z) < 0.95 else Vector((1.0, 0.0, 0.0))
    x = ref.cross(z).normalized()
    y = z.cross(x)
    m = Matrix((x, y, z)).transposed().to_4x4()
    m.translation = a
    return m @ Matrix.Diagonal((1.0, 1.0, length / unit, 1.0))


def ik2(a, b, l1, l2, pole):
    """Knee of a two-segment limb from a to b, bending toward `pole`. Never stretches."""
    d = b - a
    dist = min(max(d.length, abs(l1 - l2) + 1e-4), l1 + l2 - 1e-4)
    u = d.normalized()
    cos_a = (l1 * l1 + dist * dist - l2 * l2) / (2 * l1 * dist)
    ang = math.acos(min(max(cos_a, -1.0), 1.0))
    w = pole - u * pole.dot(u)
    if w.length < 1e-6:
        w = u.orthogonal()
    w.normalize()
    return a + (u * math.cos(ang) + w * math.sin(ang)) * l1, d.length > l1 + l2


def bolt(a, b, rng, jitter, depth=4, lift=0.0):
    """A jagged arc from a to b: midpoint displacement, sideways and up, `jitter` times the
    span at the first level and halving each level. `lift` arches it off the surface."""
    pts = [a.copy(), b.copy()]
    span = (b - a).length
    axis = (b - a).normalized()
    amp = jitter * span
    for _ in range(depth):
        out = [pts[0]]
        for p, q in zip(pts, pts[1:]):
            m = (p + q) / 2
            side = axis.cross(UP)
            if side.length < 1e-4:
                side = Vector((1.0, 0.0, 0.0))
            side.normalize()
            m += side * rng.uniform(-amp, amp) + UP * rng.uniform(-amp, amp) * 0.6
            out += [m, q]
        pts = out
        amp *= 0.5
    n = len(pts) - 1
    for i, p in enumerate(pts):
        p += UP * (lift * math.sin(math.pi * i / n))
    return pts


# ------------------------------------------------------------------------------ materials
def grey(N, value):
    """A colour socket with `value` in all three channels."""
    comb = N.new("ShaderNodeCombineColor")
    for ch in ("Red", "Green", "Blue"):
        N.link(value, comb.inputs[ch])
    return comb.outputs[0]


def crevices(N, base, distance=0.03, low=0.45):
    ao = N.new("ShaderNodeAmbientOcclusion", samples=16, only_local=False)
    ao.inputs["Distance"].default_value = distance * SIZE
    return N.mix(1.0, base, grey(N, N.map_range(ao.outputs["AO"], 0.3, 0.95, low, 1.0)), blend="MULTIPLY")


def voronoi(N, co, scale, feature="F1", w=0.0):
    v = N.new("ShaderNodeTexVoronoi", feature=feature, voronoi_dimensions="4D")
    N.link(co, v.inputs["Vector"])
    v.inputs["Scale"].default_value = scale
    v.inputs["W"].default_value = w
    return v


def hammered_copper(name, pal, pits=1.0, seed=0.0, mask=False, metallic=0.6, tarnish=0.55, crevice=0.45,
                    reach=0.03, verdigris=0.0, wear=0.0, roughen=0.0):
    """Chitin that reads as hammered copper: dimpled, pitted, with dull tarnish patches
    (`tarnish`: how far they go toward the tarnish colour) and the darkest tone in its crevices
    (`crevice`: how bright the deepest stays; `reach`: how far it looks for cover). `verdigris`
    crusts patches matt blue-green, most in the recesses where it would collect; `wear` brightens
    the raised edges to bare copper; `roughen` takes gloss away."""
    mat = bpy.data.materials.new(name)
    N = Nodes(mat)
    co = N.new("ShaderNodeTexCoord").outputs["Object"]
    n1 = N.noise4(co, seed, 9.0, detail=4.0, rough=0.6)
    base = N.ramp(n1, [(0.30, lin(pal["copper_dark"])), (0.52, lin(pal["copper"])),
                       (0.78, lin(pal["copper_light"]))])
    tar = N.map_range(N.noise4(co, seed + 5.0, 4.5, detail=3.0), 0.54, 0.66)
    base = N.mix(N.math("MULTIPLY", tar, tarnish), base, lin(pal["tarnish"]))
    # sparse pits: a quarter of the voronoi cells, dark at their centre
    vp = voronoi(N, co, 38.0, w=seed)
    sep = N.new("ShaderNodeSeparateColor")
    N.link(vp.outputs["Color"], sep.inputs[0])
    chosen = N.map_range(sep.outputs[0], 0.74, 0.76)
    pit = N.math("MULTIPLY", N.map_range(vp.outputs["Distance"], 0.0, 0.32, 1.0, 0.0), chosen)
    pit = N.math("MULTIPLY", pit, pits)
    base = N.mix(N.math("MULTIPLY", pit, 0.75), base, lin(pal["copper_dark"]))
    green = None
    if verdigris > 0.0 and pal.get("verdigris"):
        patch = N.map_range(N.noise4(co, seed + 11.0, 8.0, detail=5.0, rough=0.62), 0.45, 0.58)
        occ = N.new("ShaderNodeAmbientOcclusion", samples=8, only_local=False)
        occ.inputs["Distance"].default_value = 0.05 * SIZE
        hollow = N.map_range(occ.outputs["AO"], 0.45, 0.9, 0.45, 0.0)
        green = N.math("MULTIPLY", N.math("ADD", patch, hollow, clamp=True), verdigris)
        vcol = N.mix(N.map_range(N.noise4(co, seed + 13.0, 22.0, detail=3.0), 0.35, 0.65),
                     lin(pal["verdigris"]), lin(pal.get("verdigris_light", pal["verdigris"])))
    edge = None
    if wear > 0.0:
        bev = N.new("ShaderNodeBevel", samples=6)
        bev.inputs["Radius"].default_value = 0.012 * SIZE
        geo = N.new("ShaderNodeNewGeometry")
        dot = N.new("ShaderNodeVectorMath", operation="DOT_PRODUCT")
        N.link(bev.outputs["Normal"], dot.inputs[0])
        N.link(geo.outputs["Normal"], dot.inputs[1])
        occ2 = N.new("ShaderNodeAmbientOcclusion", samples=8, only_local=True)
        occ2.inputs["Distance"].default_value = 0.02 * SIZE
        convex = N.map_range(occ2.outputs["AO"], 0.85, 0.98)       # raised, not a seam
        edge = N.math("MULTIPLY", N.math("MULTIPLY", N.map_range(dot.outputs["Value"], 0.985, 0.9), convex), wear)
    if green is not None:
        if edge is not None:                 # worn edges are rubbed clean
            green = N.math("MULTIPLY", green, N.math("SUBTRACT", 1.0, edge))
        base = N.mix(green, base, vcol)
    if edge is not None:
        base = N.mix(edge, base, lin(pal["copper_light"]))
    base = crevices(N, base, distance=reach, low=crevice)
    # hammer dimples: every cell of a coarser voronoi is a shallow dish
    vh = voronoi(N, co, 21.0, feature="SMOOTH_F1", w=seed + 2.0)
    height = N.math("SUBTRACT", N.math("MULTIPLY", vh.outputs["Distance"], 0.6), N.math("MULTIPLY", pit, 0.5))
    bump = N.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.35
    bump.inputs["Distance"].default_value = 0.004 * SIZE
    N.link(height, bump.inputs["Height"])
    b = N.bsdf()
    N.link(bump.outputs["Normal"], fr.sock(b.inputs, "Normal"))
    N.feed(b, "Base Color", base)
    metal = N.math("MULTIPLY", N.math("SUBTRACT", 1.0, N.math("MULTIPLY", tar, 0.6)), metallic)
    rough = N.map_range(n1, 0.3, 0.8, 0.52 + roughen, 0.34 + roughen)
    if green is not None:                    # the crust is a matt mineral, not metal
        metal = N.math("MULTIPLY", metal, N.math("SUBTRACT", 1.0, green))
        rough = N.mix(green, rough, (0.85, 0.85, 0.85, 1.0))
    if edge is not None:
        metal = N.math("ADD", metal, N.math("MULTIPLY", edge, 0.3), clamp=True)
    N.feed(b, "Metallic", metal)
    N.feed(b, "Roughness", rough)
    N.feed(b, "Coat Weight", max(0.0, 0.15 - roughen))
    N.feed(b, "Coat Roughness", 0.3)
    if mask:
        mat["fa_mask"] = True
    return mat


def plain(name, hexcol, rough=0.5, metallic=0.0, coat=0.0):
    mat = bpy.data.materials.new(name)
    N = Nodes(mat)
    b = N.bsdf()
    N.feed(b, "Base Color", crevices(N, lin(hexcol)))
    N.feed(b, "Roughness", rough)
    N.feed(b, "Metallic", metallic)
    N.feed(b, "Coat Weight", coat)
    N.feed(b, "Coat Roughness", 0.1)
    return mat


def glow_material(name, base_hex, glow_hex, strength):
    """Pale in daylight; the glow pass lights it. The object colour scales the glow per frame,
    while the emission strength stays a plain value factorio_rig switches off in the main pass."""
    mat = bpy.data.materials.new(name)
    N = Nodes(mat)
    info = N.new("ShaderNodeObjectInfo")
    col = N.mix(1.0, lin(glow_hex), info.outputs["Color"], blend="MULTIPLY")
    b = N.bsdf()
    N.feed(b, "Base Color", lin(base_hex))
    N.feed(b, "Roughness", 0.35)
    N.feed(b, "Emission Color", col)
    N.feed(b, "Emission Strength", float(strength))
    mat["fa_glow"] = True
    no_light(mat)
    return mat


def arc_material(name, glow_hex, strength):
    """Pure light: transparent in the main and shadow passes, bright in the glow pass."""
    mat = bpy.data.materials.new(name)
    N = Nodes(mat)
    info = N.new("ShaderNodeObjectInfo")
    col = N.mix(1.0, lin(glow_hex), info.outputs["Color"], blend="MULTIPLY")
    tr = N.new("ShaderNodeBsdfTransparent")
    em = N.new("ShaderNodeEmission")
    N.link(col, em.inputs["Color"])
    em.inputs["Strength"].default_value = float(strength)
    add = N.new("ShaderNodeAddShader")
    N.link(tr.outputs[0], add.inputs[0])
    N.link(em.outputs[0], add.inputs[1])
    out = N.new("ShaderNodeOutputMaterial")
    N.link(add.outputs[0], out.inputs["Surface"])
    mat["fa_glow"] = True
    no_light(mat)
    return mat


def no_light(mat):
    try:
        mat.emission_sampling = "NONE"     # light the sprite's own pixels, not the shell
    except AttributeError:
        pass


def no_spill(obj):
    """A glowing part that lights nothing else: in the glow pass the shell stays black, so the
    additive layer holds the light alone, not a wash over the whole back."""
    obj.visible_diffuse = obj.visible_glossy = obj.visible_transmission = False
    return obj


def materials(spec):
    pal = spec["palette"]
    t, c, r = spec["tarnish"], spec["crevice"], spec["crevice_reach"]
    weather = {"verdigris": spec["verdigris"], "wear": spec["wear"], "roughen": spec["roughen"]}
    return {
        "plate": hammered_copper("CR_Plate", pal, pits=1.0, seed=1.0, mask=True, tarnish=t, crevice=c, reach=r,
                                 **weather),
        "head": hammered_copper("CR_HeadMat", pal, pits=0.6, seed=2.0, tarnish=t, crevice=c, reach=r, **weather),
        "leg": hammered_copper("CR_Leg", pal, pits=0.7, seed=5.0, metallic=0.5, tarnish=t, crevice=c, reach=r,
                               **weather),
        "belly": plain("CR_Belly", pal["belly"], rough=0.6),
        "joint": plain("CR_Joint", pal["joint"], rough=0.5),
        "eye": plain("CR_Eye", pal["eye"], rough=0.12, coat=1.0),
        "probe": plain("CR_Probe", pal["probe"], rough=0.3, metallic=0.6),
        "hair": plain("CR_Hair", pal["hair"], rough=0.6),
        "talon": plain("CR_Talon", pal["talon"], rough=0.3, metallic=0.4, coat=0.3),
        "whisker": glow_material("CR_Whisker", pal["filament"], pal["glow"], spec["whisker_glow"]),
        "arc": arc_material("CR_Arc", pal["glow"], spec["glow_strength"]),
    }


# ---------------------------------------------------------------------------------- model
def link(obj, coll, parent=None):
    coll.objects.link(obj)
    if parent is not None:
        obj.parent = parent
        obj.matrix_parent_inverse = Matrix.Identity(4)
    return obj


def new_obj(name, data, mat, coll, parent):
    obj = bpy.data.objects.new(name, data)
    if mat is not None:
        for m in (mat if isinstance(mat, (list, tuple)) else [mat]):
            data.materials.append(m)
    return link(obj, coll, parent)


def empty(name, coll, parent):
    obj = bpy.data.objects.new(name, None)
    obj.empty_display_size = 0.05
    return link(obj, coll, parent)


def subsurf(obj, levels=1):
    m = obj.modifiers.new("sub", "SUBSURF")
    m.levels = m.render_levels = levels
    return obj


def key_visible_on(obj, frame):
    """Show an object on one frame only (arcs: a fresh bolt every frame)."""
    for f, hidden in ((frame - 1, True), (frame, False), (frame + 1, True)):
        obj.hide_render = hidden
        obj.keyframe_insert("hide_render", frame=f)


class Creature:
    """The model and its rig: a body root (keyframed bob, pitch, roll), plates hinged at their
    front edge, whiskers rooted on the plates, and legs as rigid segments posed per frame."""

    def __init__(self, spec, coll, pivot):
        self.s = spec
        self.coll, self.pivot = coll, pivot
        self.mat = materials(spec)
        b, h = spec["body"], spec["head"]
        self.root = empty("CR_Root", coll, pivot)
        self.root.rotation_mode = "XYZ"
        self.plates, self.whiskers, self.roots, self.tips, self.glows = [], [], [], [], []
        self.arc_n = 0
        if b.get("mesh"):
            self._shell(b["mesh"])
            self._mesh_whiskers()
            self._mesh_head()
        else:
            self.shape = Shape(b, y0=-h["length"] * 0.35)
            self._body()
            self._plates()
            self._head()
        self._legs()
        for o in self.coll.all_objects:
            if o.type == "MESH":
                o.color = (1.0, 1.0, 1.0, 1.0)
        for o in self.whiskers:
            no_spill(o)

    # -- body ------------------------------------------------------------------------------
    def _body(self):
        sh = self.shape
        front = self.s["body"]["plates"][0] + 0.04      # the head covers the rest
        ts = [lerp(-0.995, front, (math.sin(math.pi / 2 * (-1 + 2 * i / 28)) + 1) / 2) for i in range(29)]
        phis = [math.tau * k / 32 for k in range(32)]
        me = loft("CR_Body", [[sh.point(t, p) for p in phis] for t in ts])
        me.materials.append(self.mat["belly"])
        subsurf(new_obj("CR_Body", me, None, self.coll, self.root))

    def _offset(self, t, rear, last):
        if last:
            return 0.004
        return 0.004 + self.s["body"]["plate_rise"] * (1.0 - smooth((t - rear) / 0.22))

    def _section(self, t, off, skirt):
        """A plate's cross-section: over the dome from the right margin to the left, then a
        skirt on each side that flares out and down over the legs."""
        sh = self.shape
        dome = [sh.point(t, math.pi * k / 22, off) for k in range(23)]
        def flare(p, side):
            o = Vector((side, 0.0, 0.0))
            return [p + o * (skirt * 0.55) + Vector((0, 0, -skirt * 0.22)),
                    p + o * skirt + Vector((0, 0, -skirt * 0.75))]
        return flare(dome[0], 1)[::-1] + dome + flare(dome[-1], -1)

    def _plates(self):
        sh, b = self.shape, self.s["body"]
        bounds = b["plates"]
        for i in range(len(bounds) - 1):
            front, rear = bounds[i], max(bounds[i + 1], -0.995)
            last = i == len(bounds) - 2
            front_ext = min(front + 0.13, 0.97) if i > 0 else front
            n_rows = 14
            ts = [lerp(rear, front_ext, (j / (n_rows - 1)) ** 1.5) for j in range(n_rows)]
            hinge = sh.point(front, math.pi / 2, self._offset(front, rear, last))
            hinge.x = 0.0
            rings = []
            for t in ts:
                u = (t - rear) / max(front - rear, 1e-3)
                # each plate's skirt juts most at its rear corner: a scalloped side
                lobe = (1.0 - 0.55 * smooth(u)) if t <= front else 0.3
                tip = 0.4 + 0.6 * smooth(t - rear) if last else 1.0
                rings.append([p - hinge for p in self._section(t, self._offset(t, rear, last),
                                                               b["skirt"] * lobe * tip)])
            me = loft(f"CR_Plate{i}", rings, closed=False, cap=False)
            obj = new_obj(f"CR_Plate{i}", me, self.mat["plate"], self.coll, self.root)
            obj.location = hinge
            sol = obj.modifiers.new("solid", "SOLIDIFY")
            sol.thickness = b["plate_thickness"]
            sol.offset = -1.0
            sol.use_even_offset = True
            bev = obj.modifiers.new("bevel", "BEVEL")
            bev.width = 0.005
            bev.segments = 3
            bev.limit_method = "ANGLE"
            subsurf(obj)
            obj.rotation_mode = "XYZ"
            self.plates.append(obj)
            self._whiskers(i, obj, hinge, rear, front, last)

    def _whiskers(self, i, plate, hinge, rear, front, last):
        f = self.s["filaments"]
        sh = self.shape
        rng = random.Random(100 + i)
        spots = []
        if i in f["plates"]:
            t = lerp(rear, front, 0.42)
            spots += [(t, math.pi / 2 - side * f["offset"] * math.pi / 2, side) for side in (-1, 1)]
        if last:
            t = lerp(rear, front, 0.35)
            spots += [(t, math.pi / 2 - side * 0.85 * math.pi / 2, side) for side in (-1, 1)][:f["tail"]]
        for k, (t, phi, side) in enumerate(spots):
            off = self._offset(t, rear, last)
            root = sh.point(t, phi, off + 0.002) - hinge
            tip = self._whisker(f"{i}_{k}", root, sh.normal(t, phi), side, last, rng, plate)
            self.roots.append(root + hinge)
            self.tips.append(root + hinge + tip)

    def _whisker(self, tag, root, n, side, last, rng, parent, curl=1.0):
        """A filament from `root` (in the parent's space): up off the surface normal `n`, then
        curving back and out to `side` (`curl`: how far out, 0 for one on the midline), with a
        glowing bulb at its tip, rising from a copper socket ring. Returns the tip's offset."""
        f = self.s["filaments"]
        out = Vector((side, 0.0, 0.0))
        back = Vector((0.0, -1.0, 0.0))
        length = f["length"] * rng.uniform(0.8, 1.15) * (1.25 if last else 1.0)
        pts = []
        bend = rng.uniform(0.8, 1.1)
        for j in range(8):
            u = j / 7
            # up off the plate, then arching back (and out at the row's ends), as in the reference
            d = n * (0.62 * u - 0.3 * u * u) + out * (0.4 * curl * u * u) + back * (0.85 * bend * u * u)
            pts.append(d * length)
        radii = [lerp(f["radius"], f["radius"] * 0.45, j / 7) for j in range(8)]
        parts = [tube_rings(pts, radii, ring=6, ref=Vector((0.0, 1.0, 0.0)))]
        if f.get("bulb", 0.0) > 0.0:
            rb = f["radius"] * f["bulb"]
            parts.append(ellipsoid_rings(pts[-1], (rb, rb, rb), ring=8, rows=6))
        name = f"CR_Whisker{tag}"
        w = new_obj(name, mesh_parts(name, parts), self.mat["whisker"], self.coll, parent)
        w.location = root
        w.rotation_mode = "XYZ"
        w["phase"] = rng.uniform(0, math.tau)
        node = new_obj(f"CR_Node{tag}", sphere_mesh(f"CR_Node{tag}", f["radius"] * 2.0, 10, 6, squash=0.6),
                       self.mat["head"], self.coll, parent)
        node.location = root
        ring = torus_mesh(f"CR_Socket{tag}", root, n, f["radius"] * 2.9, f["radius"] * 0.9)
        new_obj(f"CR_Socket{tag}", ring, self.mat["head"], self.coll, parent)
        self.whiskers.append(w)
        return pts[-1]

    # -- a generated shell (tools/creature_mesh.py shell) instead of the lofted body ---------
    def _shell(self, m):
        """Import the shell, fit its length, set its floor at the clearance. The flat floor is
        belly, the rest is the tintable shell; the rig, whiskers and head parts measure it."""
        import numpy as np
        from mathutils.bvhtree import BVHTree
        b = self.s["body"]
        obj = import_ply(m["file"], "CR_Shell", self.coll, self.root)
        me = obj.data
        for a in list(me.color_attributes):
            me.color_attributes.remove(a)
        co = mesh_coords(me)
        lo, hi = co.min(axis=0), co.max(axis=0)
        k = m["length"] / (hi[1] - lo[1])
        scale = [m["width"] / (hi[0] - lo[0]) if "width" in m else k, k,
                 m["height"] / (hi[2] - lo[2]) if "height" in m else k]
        co = (co - [(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2]]) * scale + [0.0, m.get("shift", 0.0), b["clearance"]]
        set_coords(me, co)
        me.materials.append(self.mat["plate"])
        me.materials.append(self.mat["belly"])
        n = len(me.polygons)
        nrm, ctr = np.empty(n * 3, np.float32), np.empty(n * 3, np.float32)
        me.polygons.foreach_get("normal", nrm)
        me.polygons.foreach_get("center", ctr)
        floor = (nrm.reshape(-1, 3)[:, 2] < -0.6) & (ctr.reshape(-1, 3)[:, 2] < b["clearance"] + 0.01 * m["length"])
        me.polygons.foreach_set("material_index", floor.astype(np.int32))
        me.shade_smooth()
        bvh = BVHTree.FromPolygons([tuple(v) for v in co], [tuple(p.vertices) for p in me.polygons])
        self.shape = MeshShape(co, b["clearance"], bvh)
        self.shell = obj

    def _mesh_whiskers(self):
        """Whiskers rooted on the shell's plates. Plates come from the seams in the shell's top
        profile (front to back); without enough seams, from body.plates."""
        f, sh = self.s["filaments"], self.shape
        seams = [s for s in sh.seams(min_gap=sh.L * 0.07) if sh.y_rear + 0.03 * sh.L < s < sh.neck - 0.03 * sh.L]
        edges = [sh.neck] + seams + [sh.y_rear]
        if len(edges) < 6:
            edges = [sh.y(t) for t in self.s["body"]["plates"]]
        log(f"shell: {len(edges) - 1} plates, seams at y = {[round(e, 3) for e in edges]}")
        n = int(f.get("per_plate", 2))
        across = [lerp(-1.0, 1.0, j / (n - 1)) for j in range(n)] if n > 1 else [0.0]
        for i, (front, rear) in enumerate(zip(edges[:-1], edges[1:])):
            last = i == len(edges) - 2
            rng = random.Random(100 + i)
            spots = []
            if i in f["plates"]:
                for j, a in enumerate(across):     # a row across the plate, staggered a little
                    y = lerp(rear, front, 0.45 + (0.08 if (j + i) % 2 else -0.04))
                    spots.append((y, a * f["offset"], 1.0 if a >= 0 else -1.0, abs(a)))
            if last:
                spots += [(lerp(rear, front, 0.55), side * 0.75, side, 1.0) for side in (-1, 1)][:f["tail"]]
            for k, (y, xf, side, curl) in enumerate(spots):
                hit = sh.surface_down(xf * sh.hw(sh.t_of(y)), y)
                if hit:
                    tip = self._whisker(f"{i}_{k}", hit[0], hit[1], side, last, rng, self.root, curl=curl)
                    self.roots.append(hit[0].copy())
                    self.tips.append(hit[0] + tip)

    def _mesh_head(self):
        """Eyes, antennae and siphon on the shell's head, found by casting rays at it."""
        sh, h = self.shape, self.s["head"]
        head_len = sh.y_front - sh.neck
        # the front of the head at skirt height: the siphon comes out from under it; fangs hang
        # from the bottom of the face
        zm = sh.floor + 0.012 if h["mouth"] == "fangs" else sh.z + 0.01
        hit = sh.cast((0.0, sh.y_front + 1.0, zm), (0.0, -1.0, 0.0))
        tip = hit[0] if hit else Vector((0.0, sh.y_front, zm))
        self.head_tip = tip + Vector((0.0, -0.006, -0.008))
        if h["eyes"] == "front":
            # the face: what a ray from in front meets first, its height from the floor up to the
            # hood. eye_at: across it (share of the half width there), up it
            yf = tip.y - 0.04
            top = sh.surface_down(0.0, yf)
            ze = sh.floor + h["eye_at"][1] * ((top[0].z if top else sh.z + h["height"]) - sh.floor)
            edge = sh.cast((5.0, yf, ze), (-1.0, 0.0, 0.0))
            hw = abs(edge[0].x) if edge else sh.hw(sh.t_of(yf))
        else:
            ye = sh.neck + h["eye_at"][0] * head_len
            top = sh.surface_down(0.0, ye)
            ze = sh.floor + h["eye_at"][1] * ((top[0].z if top else sh.z + h["height"]) - sh.floor)
        log(f"head: front {sh.y_front:.3f}, neck {sh.neck:.3f}, mouth at {tuple(round(c, 3) for c in self.head_tip)}")
        for side in (-1, 1):
            if h["eyes"] == "fangs":     # beside the fangs' roots, where the face meets them
                x = side * h["probe_radius"] * 2.75
                z = self.head_tip.z + h["probe_radius"] * 0.6
                hit = sh.cast((x, sh.y_front + 1.0, z), (0.0, -1.0, 0.0))
                at = hit[0] if hit and hit[0].y > self.head_tip.y - 0.08 else Vector((x, self.head_tip.y - 0.01, z))
                self._eye(side, at, Vector((side * 0.8, 0.8, 0.2)).normalized(), self.mat["plate"])
                continue
            if h["eyes"] == "front":     # on the face: cast back from in front, looking out and ahead
                hit = sh.cast((side * h["eye_at"][0] * hw, sh.y_front + 1.0, ze), (0.0, -1.0, 0.0))
                if hit:
                    hit = (hit[0], (hit[1] + Vector((side * 0.8, 0.8, 0.15))).normalized())
            else:
                hit = sh.cast((side * 5.0, ye, ze), (-side, 0.0, 0.0))
            if not hit:
                continue
            self._eye(side, hit[0], hit[1], self.mat["plate"])
        if h["antenna"] > 0.0:
            ya = sh.y_front - 0.16 * head_len
            anchors = []
            for side in (-1, 1):
                hit = sh.surface_down(side * 0.3 * sh.hw(sh.t_of(ya)), ya)
                anchors.append(hit[0] + hit[1] * 0.004 if hit else Vector((side * 0.03, ya, sh.z + 0.03)))
            self._antennae(anchors)
        else:
            self.antennae = []
        self._probe()
        self._palps()

    # -- head: eyes, antennae, a siphon tucked underneath; no jaws -------------------------
    def _head(self):
        sh, h = self.shape, self.s["head"]
        t0 = self.s["body"]["plates"][0]
        base_y = sh.y(t0) - 0.02
        cz = sh.z + 0.004
        rings = []
        for j in range(12):
            u = j / 11
            y = base_y + u * h["length"]
            w = h["width"] / 2 * (1.0 - 0.55 * u ** 2.2) * (0.85 + 0.15 * math.sin(math.pi * min(u * 1.4, 1)))
            top = h["height"] * (1.0 - 0.8 * u ** 2.4)
            bot = h["height"] * 0.35 * (1.0 - 0.7 * u ** 2)
            ring = []
            for k in range(20):
                a = math.tau * k / 20
                c, s = superellipse(a, 2.4)
                ring.append(Vector((w * c, y, cz + (top if s >= 0 else bot) * s)))
            rings.append(ring)
        head = subsurf(new_obj("CR_Head", loft("CR_Head", rings), self.mat["head"], self.coll, self.root))
        front = Vector((0.0, base_y + h["length"], cz))
        self.head_tip = front + Vector((0.0, 0.0, -0.01))
        # eyes: dark and glossy, set into the sides of the head
        for side in (-1, 1):
            p = Vector((side * h["width"] * 0.36, base_y + h["length"] * 0.42, cz + h["height"] * 0.42))
            self._eye(side, p, Vector((side, 0.25, 0.45)).normalized(), self.mat["head"])
        self._antennae([Vector((side * h["width"] * 0.2, base_y + h["length"] * 0.88, cz + h["height"] * 0.45))
                        for side in (-1, 1)])
        self._probe()
        self._palps()

    def _antennae(self, anchors):
        """Beaded, as in the reference (a woodlouse's are elbowed): two longer base segments up
        and out, then the rest forward and down, from anchors[0] (left) and [1] (right)."""
        h = self.s["head"]
        n = int(h.get("antenna_segments", 7))
        w = [1.5, 1.25] + [1.0] * (n - 2)
        lens = [h["antenna"] * x / sum(w) for x in w]
        self.antennae = []
        for side, a0 in zip((-1, 1), anchors):
            dirs = []
            for i in range(n):
                u = 0.0 if i < 2 else (i - 1) / (n - 2)          # the elbow after the base
                dirs.append(Vector((side * lerp(0.55, 0.3, u), lerp(0.7, 0.8, u), lerp(0.4, -0.55, u))))
            parts, _ = bead_chain(Vector(), dirs, lens, (0.0105, 0.0055))
            name = f"CR_Antenna{side}"
            ant = new_obj(name, mesh_parts(name, parts), self.mat["leg"], self.coll, self.root)
            ant.location = a0
            ant.rotation_mode = "XYZ"
            ant["phase"] = 0.0 if side > 0 else 1.7
            self.antennae.append(ant)

    def _palps(self):
        """A pair of short beaded palps hanging under the front of the head, either side of the
        siphon, as in the reference and a mite's gnathosoma. They feel; they are not jaws."""
        h = self.s["head"]
        n = 5
        lens = [h["palp"] / n] * n
        px, py = h["palp_at"]
        for side in (-1, 1):
            a0 = self.head_tip + Vector((side * px, -py, -0.004))
            if isinstance(self.shape, MeshShape):     # on a generated head: from its underside
                hit = self.shape.cast((side * px, self.head_tip.y - py, -1.0), (0.0, 0.0, 1.0))
                if hit:
                    a0 = hit[0] + Vector((0.0, 0.0, -0.003))
            dirs = [Vector((side * lerp(0.35, 0.05, i / (n - 1)), lerp(0.75, 0.3, i / (n - 1)),
                            lerp(-0.55, -0.95, i / (n - 1)))) for i in range(n)]
            if h["palp_style"] == "armoured":
                self._armoured_palp(side, a0)
                continue
            parts, end = bead_chain(Vector(), dirs, lens, (0.0085, 0.005), ring=6)
            claw = h["palp_claw"]
            if claw > 0.0:                           # a hooked claw off the tip, curling in
                d = dirs[-1].normalized()
                inward = Vector((-side, 0.0, 0.0))
                path = [end + d * claw * t + inward * claw * 0.35 * t * t + Vector((0.0, 0.25, 0.0)) * claw * t * t
                        for t in (0.0, 0.25, 0.5, 0.75, 1.0)]
                parts.append((tube_rings(path, [0.0048, 0.0042, 0.0032, 0.0018, 0.0004], 6), 2))
            hair = self.s["legs"]["hair"]
            if hair > 0.0:                           # bristles off the beads, out and forward
                rng = random.Random(7 + side)
                p0 = Vector()
                for i, (d, ln) in enumerate(zip(dirs, lens)):
                    d = d.normalized()
                    for _ in range(2):
                        b = p0 + d * ln * rng.uniform(0.3, 0.8)
                        o = (Matrix.Rotation(rng.uniform(0, math.tau), 3, d) @ d.orthogonal()).normalized()
                        tip = b + (o * 0.8 + d * 0.6).normalized() * hair * 0.006 * rng.uniform(0.8, 1.2)
                        parts.append((tube_rings([b, tip], [0.0005, 0.0002], 4), 1))
                    p0 = p0 + d * ln
            name = f"CR_Palp{side}"
            p = new_obj(name, mesh_parts(name, parts), [self.mat["leg"], self.mat["hair"], self.mat["talon"]],
                        self.coll, self.root)
            p.location = a0
            p.rotation_mode = "XYZ"
            p["phase"] = 0.6 if side > 0 else 2.3
            self.antennae.append(p)                  # they sway with the antennae

    def _armoured_palp(self, side, a0):
        """A palp like a short leg, as in the reference: four armoured segments, out and forward
        from under the face, then down beside the fangs, ending in a dark point."""
        h, L = self.s["head"], self.s["legs"]
        r = h["palp_radius"]
        kinds = (("trochanter", 0.2, 1.1, 1.05), ("femur", 0.32, 1.05, 0.95), ("tibia", 0.26, 0.95, 0.85),
                 ("tarsus", 0.22, 0.8, 0.62))
        dirs = [Vector((side * 0.45, 0.75, -0.15)), Vector((side * 0.25, 0.85, -0.45)),
                Vector((side * 0.08, 0.5, -0.86)), Vector((side * -0.05, 0.25, -0.97))]
        bm = bmesh.new()
        p = Vector()
        for (kind, share, k0, k1), d in zip(kinds, dirs):
            ln = h["palp"] * share
            q = p + d.normalized() * ln
            name = f"CR_PalpSeg{side}{kind}"
            me = mesh_parts(name, leg_segment(name, kind, ln, r * k0, r * k1, ring=10, hair=L["hair"] * 0.8,
                                              talon=1.0, claw="point", parts_only=True))
            me.transform(seg_matrix(p, q, ln))
            bm.from_mesh(me)
            bpy.data.meshes.remove(me)
            p = q
        name = f"CR_Palp{side}"
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        for poly in me.polygons:
            poly.use_smooth = True
        o = new_obj(name, me, [self.mat["leg"], self.mat["hair"], self.mat["talon"]], self.coll, self.root)
        o.location = a0
        o.rotation_mode = "XYZ"
        o["phase"] = 0.6 if side > 0 else 2.3
        self.antennae.append(o)

    def _eye(self, side, at, normal, rim_mat):
        """A dark glossy eye flattened into the head's surface, in a socket with a raised rim
        (the reference's eyes sit under the head shield, a woodlouse's lie flush)."""
        e_r = self.s["head"]["eye"]
        n = Vector(normal).normalized()
        e = new_obj(f"CR_Eye{side}", sphere_mesh(f"CR_Eye{side}", e_r, 16, 10, squash=0.6),
                    self.mat["eye"], self.coll, self.root)
        e.rotation_mode = "QUATERNION"
        e.rotation_quaternion = Vector((0.0, 0.0, 1.0)).rotation_difference(n)
        e.location = at - n * (e_r * 0.22)
        rim = torus_mesh(f"CR_EyeRim{side}", at, n, e_r * 1.02, e_r * 0.2, seg=18, ring=8)
        new_obj(f"CR_EyeRim{side}", rim, rim_mat, self.coll, self.root)

    def _probe(self):
        """What feeds: the siphon, a short copper needle under the head tip keyframed out, or the
        fangs: a pair of thick chelicerae with hooked tips under the face, thrust forward to stab."""
        h = self.s["head"]
        self.probe_dir = Vector((0.0, 0.92, -0.38)).normalized()
        if h["mouth"] == "fangs":
            self.probe = new_obj("CR_Fangs", fangs_mesh("CR_Fangs", h["probe"], h["probe_radius"]),
                                 [self.mat["leg"], self.mat["hair"], self.mat["talon"]], self.coll, self.root)
            self.probe["fangs"] = True
        else:
            me = segment_mesh("CR_Probe", h["probe_radius"], h["probe_radius"] * 0.35, band=0.0, ring=8)
            self.probe = new_obj("CR_Probe", me, self.mat["probe"], self.coll, self.root)
        self.probe.rotation_mode = "QUATERNION"

    # -- legs ------------------------------------------------------------------------------
    def _legs(self):
        L, sh = self.s["legs"], self.shape
        r = L["radius"]
        # a mite's six segments: coxa, trochanter, femur, genu (the knee), tibia, tarsus
        specs = [("coxa", r * 1.2, r * 1.1), ("trochanter", r * 1.05, r * 1.0), ("femur", r * 1.1, r * 0.95),
                 ("genu", r * 0.98, r * 0.92), ("tibia", r * 0.9, r * 0.75), ("tarsus", r * 0.62, r * 0.42)]
        self.legs = []
        for i in range(L["pairs"]):
            t = L["at"][i]
            for side in (-1, 1):
                tag = f"{i}{'R' if side > 0 else 'L'}"
                hip = Vector((side * sh.hw(t) * 0.7, sh.y(t), sh.z - 0.012))
                if "knee_spread" in L and isinstance(sh, MeshShape):
                    surface = sh.cast((hip.x, hip.y, -1.0), (0, 0, 1))
                    if surface:
                        hip.z = surface[0].z + 0.012
                ang = math.radians(L["spread"][i])
                out = Vector((side * math.cos(ang), math.sin(ang), 0.0))
                rest = Vector((hip.x, hip.y, 0.0)) + out * L["reach"][i]
                segs = []
                for name, r0, r1 in specs:
                    # built at its own length and barely scaled when posed: a unit segment
                    # stretched to length squeezes the copper's noise into bands
                    me = leg_segment(f"CR_L{tag}_{name}", name, L[name], r0, r1,
                                     hair=L["hair"], talon=L["talon"], claw=L["claw"])
                    o = new_obj(f"CR_L{tag}_{name}", me, [self.mat["leg"], self.mat["hair"], self.mat["talon"]],
                                self.coll, self.pivot)
                    o.rotation_mode = "QUATERNION"
                    o["unit"] = L[name]
                    segs.append(o)
                joints = []
                # the dark membrane in each joint, a little wider than the necks so it shows as a
                # ring; between femur and genu (the bend) a rounded copper knuckle, as in the reference
                rings = ((r * 0.9, "joint"), (r * 0.85, "joint"), (r * 0.92, "leg"), (r * 0.74, "joint"), (r * 0.5, "joint"))
                for j, (rad, mat) in enumerate(rings):
                    o = new_obj(f"CR_L{tag}_joint{j}", sphere_mesh(f"CR_L{tag}_joint{j}", rad, 12, 8),
                                self.mat[mat], self.coll, self.pivot)
                    joints.append(o)
                self.legs.append({"pair": i, "side": side, "hip": hip, "rest": rest, "out": out,
                                  "segs": segs, "joints": joints})

    def solve(self, leg, root_m, foot, pole_bias=0.0, knee_up=None):
        L = self.s["legs"]
        hip = root_m @ leg["hip"]
        flat = Vector((foot.x - hip.x, foot.y - hip.y, 0.0))
        out = flat.normalized() if flat.length > 1e-5 else leg["out"]
        # A tucked stance needs a stable bend plane independent of the
        # hip-to-foot bearing, which can reverse during a stride.
        i = leg["pair"]
        bend = out
        if "knee_spread" in L:
            angle = math.radians(L["knee_spread"][i])
            bend = Vector((leg["side"] * math.cos(angle), math.sin(angle), 0))
        cdir = (bend + Vector((0.0, 0.0, -0.65 if "knee_spread" in L else -0.1))).normalized()
        c1 = hip + cdir * L["coxa"]
        tl = L["tarsus"]
        if "ankle_inset" in L:
            inset = L["ankle_inset"][i]
            ankle = foot + Vector((leg["side"] * inset, 0, math.sqrt(tl * tl - inset * inset)))
        else:
            ankle = foot - out * (0.75 * tl) + Vector((0.0, 0.0, 0.65 * tl))
        # the trochanter turns a little from the coxa's line toward the foot
        c2 = c1 + (cdir * 0.75 + (ankle - c1).normalized() * 0.25).normalized() * L["trochanter"]
        pole = UP * (L["knee_up"] if knee_up is None else knee_up) + bend * (1.0 + pole_bias)
        # two bones: the femur, and genu plus tibia in line; the bend is at the knee cap
        lower = L["genu"] + L["tibia"]
        knee, short = ik2(c2, ankle, L["femur"], lower, pole)
        d = (ankle - knee).normalized()
        reached = knee + d * lower
        # out of reach (too far, or folded tighter than femur and shin allow): the tarsus keeps
        # its length and angle from the ankle the limb did reach, and the foot misses its mark
        foot = foot + (reached - ankle)
        return [hip, c1, c2, knee, knee + d * L["genu"], reached, foot], short

    def key_leg(self, leg, chain, frame):
        """Each segment from one joint to the next at its own length (no squeezing: the neck
        and cuff show the joint), the membranes and knee cap at the joints."""
        for o, a, b in zip(leg["segs"], chain[:-1], chain[1:]):
            key_matrix(o, seg_matrix(a, b, o.get("unit", 1.0)), frame)
        for o, p in zip(leg["joints"], chain[1:-1]):
            key_matrix(o, Matrix.Translation(p), frame)

    def key_root(self, frame, z=0.0, pitch=0.0, roll=0.0, yaw=0.0):
        r = self.root
        r.location = (0.0, 0.0, z)
        r.rotation_euler = (math.radians(pitch), math.radians(roll), math.radians(yaw))
        r.keyframe_insert("location", frame=frame)
        r.keyframe_insert("rotation_euler", frame=frame)
        return Matrix.Translation(r.location) @ r.rotation_euler.to_matrix().to_4x4()

    def key_plates(self, frame, lifts):
        for p, a in zip(self.plates, lifts):
            p.rotation_euler = (math.radians(-a), 0.0, 0.0)
            p.keyframe_insert("rotation_euler", frame=frame)

    def key_whiskers(self, frame, bristle, sway_t, sway_amp=4.0):
        for w in self.whiskers:
            ph = w["phase"]
            w.rotation_euler = (math.radians(-bristle + sway_amp * math.sin(sway_t + ph)),
                                math.radians(sway_amp * 0.6 * math.cos(sway_t * 1.5 + ph)), 0.0)
            w.keyframe_insert("rotation_euler", frame=frame)
        for a in self.antennae:
            ph = a["phase"]
            a.rotation_euler = (math.radians(5.0 * math.sin(sway_t * 0.5 + ph)),
                                0.0, math.radians(6.0 * math.sin(sway_t * 0.5 + ph + 1.0)))
            a.keyframe_insert("rotation_euler", frame=frame)

    def key_glow(self, frame, value):
        for o in self.whiskers:
            o.color = (value, value, value, 1.0)
            o.keyframe_insert("color", frame=frame)

    def key_probe(self, frame, extend):
        h = self.s["head"]
        if self.probe.get("fangs"):
            # built at full length: hanging under the face at rest (extend 0.2), swung forward and
            # thrust out along probe_dir to stab (1)
            u = min(max((extend - 0.2) / 0.8, 0.0), 1.0)
            d = Vector((0.0, 0.35, -0.94)).lerp(self.probe_dir, u).normalized()
            base = self.head_tip - d * (h["probe"] * 0.3 * (1.0 - u))
            key_matrix(self.probe, seg_matrix(base, base + d * h["probe"], h["probe"]), frame)
            return
        a = self.head_tip - self.probe_dir * 0.02
        key_matrix(self.probe, seg_matrix(a, self.head_tip + self.probe_dir * (h["probe"] * extend)), frame)

    def arcs(self, frame, count, rng, brightness=1.0):
        """Fresh bolts jumping between nearby filament tips, shown on `frame` only."""
        a = self.s["arcs"]
        # The bolt is parented to the body. Follow both the bending filament
        # and its hinged plate in body coordinates, before Blender evaluates keys.
        ends = []
        for w, root, tip in zip(self.whiskers, self.roots, self.tips):
            p = w.location + w.rotation_euler.to_matrix() @ (tip - root)
            if w.parent != self.root:
                p = w.parent.location + w.parent.rotation_euler.to_matrix() @ p
            ends.append(p)
        pairs = [(p, q) for i, p in enumerate(ends) for q in ends[i + 1:]
                 if 0.04 < (p - q).length < 0.25]
        for _ in range(count):
            if not pairs:
                return
            p, q = pairs.pop(rng.randrange(len(pairs)))
            pts = bolt(p, q, rng, a["jitter"], depth=4, lift=0.018)
            radii = [a["radius"] * rng.uniform(0.7, 1.2)] * len(pts)
            name = f"CR_Arc{self.arc_n}"
            self.arc_n += 1
            o = new_obj(name, tube(name, pts, radii, ring=5), self.mat["arc"], self.coll, self.root)
            no_spill(o)
            o.color = (brightness, brightness, brightness, 1.0)
            o.visible_shadow = False
            key_visible_on(o, frame)


def key_matrix(obj, m, frame):
    loc, rot, sca = m.decompose()
    obj.location = loc
    if obj.rotation_mode == "QUATERNION":
        obj.rotation_quaternion = rot
        obj.keyframe_insert("rotation_quaternion", frame=frame)
    else:
        obj.rotation_euler = rot.to_euler(obj.rotation_mode)
        obj.keyframe_insert("rotation_euler", frame=frame)
    obj.scale = sca
    obj.keyframe_insert("location", frame=frame)
    obj.keyframe_insert("scale", frame=frame)


# ---------------------------------------------------------------------------------- clips
def clip_run(cr, start):
    """Alternating diagonal groups (tetrapod with four pairs, tripod with three), a small wave
    from front to back. The body stays at the origin
    (the game moves it): a planted foot slides back exactly one stride per loop."""
    g = cr.s["gait"]
    n, stride, duty, lift = g["frames"], g["stride"], g["duty"], g["lift"]
    stroke = stride * duty
    short = 0
    rng = random.Random(1)
    lo, hi = cr.s["arcs"]["run"]
    for f in range(n):
        u = f / n
        frame = start + f
        rm = cr.key_root(frame, z=0.006 * math.cos(2 * math.tau * u),
                         roll=1.6 * math.sin(math.tau * u), yaw=1.4 * math.sin(math.tau * u + 0.6),
                         pitch=0.8 * math.cos(2 * math.tau * u))
        for leg in cr.legs:
            group = (leg["pair"] + (0 if leg["side"] > 0 else 1)) % 2
            p = (u + 0.5 * group + g["wave"] * leg["pair"]) % 1.0
            if p < duty:                       # stance: planted, moving back under the body
                dy, dz = stroke * (0.5 - p / duty), 0.0
            else:                              # swing: lifted forward
                q = (p - duty) / (1.0 - duty)
                dy, dz = stroke * (-0.5 + smooth(q)), lift * math.sin(math.pi * q)
            chain, s = cr.solve(leg, rm, leg["rest"] + Vector((0.0, dy, dz)))
            short += s
            cr.key_leg(leg, chain, frame)
        cr.key_plates(frame, [0.0] * len(cr.plates))
        cr.key_whiskers(frame, 0.0, math.tau * u * 2, 4.0)
        cr.key_glow(frame, 1.0)
        cr.key_probe(frame, 0.2)
        cr.arcs(frame, rng.randint(lo, hi), rng)
    if short:
        log(f"WARNING: run: {short} leg pose(s) out of reach; lengthen femur/tibia or cut the stride")
    return {"frames": n, "distance_per_frame": stride / n}


def clip_feed(cr, start):
    """Latched at the foot of a pole: the front pair braced on it, the siphon in, the plates
    pumping in a wave from front to back, whiskers bristling and arcs crackling over the back."""
    fd = cr.s["feed"]
    n = fd["frames"]
    pitch = fd["pitch"]
    rm0 = Matrix.Translation((0, 0, 0.02)) @ Matrix.Rotation(math.radians(pitch), 4, "X")
    tip = rm0 @ (cr.head_tip + cr.probe_dir * cr.s["head"]["probe"] * 0.9)
    wall = tip.y + fd["wall_gap"]
    rng = random.Random(2)
    lo, hi = cr.s["arcs"]["feed"]
    for f in range(n):
        u = f / n
        frame = start + f
        breathe = math.sin(math.tau * u * 2)
        rm = cr.key_root(frame, z=0.02 + 0.004 * breathe, pitch=pitch + 0.8 * breathe,
                         roll=0.6 * math.sin(math.tau * u))
        for leg in cr.legs:
            i, side = leg["pair"], leg["side"]
            if i == 0:     # braced on the pole
                foot = Vector((side * 0.09, wall, 0.15 + 0.008 * math.sin(math.tau * u + side)))
            else:
                foot = leg["rest"] + Vector((leg["out"].x * 0.03, -0.02 * i, 0.0))
            chain, _ = cr.solve(leg, rm, foot, pole_bias=0.25 if i == 0 else 0.0)
            cr.key_leg(leg, chain, frame)
        k = len(cr.plates)
        cr.key_plates(frame, [2.0 * max(0.0, math.sin(math.tau * (u * 2 - j / k))) for j in range(k)])
        # Tips trail towards -Y, so a negative X rotation raises them.
        cr.key_whiskers(frame, 18.0 + 7.0 * breathe, math.tau * u * 4, 5.0)
        cr.key_glow(frame, 1.4 + 0.5 * math.sin(math.tau * u * 2 - 0.6))
        cr.key_probe(frame, 1.0)
        cr.arcs(frame, rng.randint(lo, hi), rng, brightness=1.2)
    return {"frames": n, "wall": wall}


def clip_death(cr, start):
    """Spasm with a last burst of arcs, drop onto the belly, legs curl under, the light goes
    out. The last frame is the corpse."""
    n = cr.s["death"]["frames"]
    sh = cr.shape
    drop = -(sh.z - sh.bottom(0.0)) + 0.004
    rng = random.Random(3)
    for f in range(n):
        u = f / (n - 1)
        frame = start + f
        spasm = math.sin(math.pi * min(u / 0.25, 1.0)) if u < 0.25 else 0.0
        fall = smooth((u - 0.2) / 0.5)
        rm = cr.key_root(frame, z=0.02 * spasm + drop * fall, roll=14.0 * fall,
                         pitch=-3.0 * spasm + 3.0 * fall, yaw=6.0 * fall)
        curl = smooth((u - 0.15) / 0.65)
        for leg in cr.legs:
            hip = rm @ leg["hip"]
            out_foot = leg["rest"] + leg["out"] * (0.05 * spasm) + Vector((0, 0, 0.03 * spasm))
            # folded under the body, knees out and low, as a dead woodlouse lies
            tucked = Vector((hip.x * 1.25, hip.y + 0.03 * (1.5 - leg["pair"]), 0.02 + 0.01 * leg["side"] * fall))
            chain, _ = cr.solve(leg, rm, out_foot.lerp(tucked, curl), pole_bias=0.4 * curl,
                                knee_up=lerp(cr.s["legs"]["knee_up"], -0.35, curl))
            cr.key_leg(leg, chain, frame)
        cr.key_plates(frame, [1.5 * spasm] * len(cr.plates))
        cr.key_whiskers(frame, -15.0 * fall, 0.0, 0.0)
        cr.key_glow(frame, max(0.0, 1.0 - u * 1.6))
        cr.key_probe(frame, 0.2)
        if u < 0.45:
            cr.arcs(frame, 3 if u < 0.25 else 1, rng, brightness=1.4 - u)
    return {"frames": n}


# ------------------------------------------------------------------------------------ nest
def nest_materials(nd, glow_hex, strength, arc):
    pal = nd["palette"]
    out = {}
    # eggs: dark slate with lighter mottling and fine cracks, under an amber membrane that
    # thickens toward the ground and runs over the top as veins
    mat = bpy.data.materials.new("CR_Egg")
    N = Nodes(mat)
    tc = N.new("ShaderNodeTexCoord")
    co = tc.outputs["Object"]
    mott = N.noise4(co, 3.0, 6.0, detail=5.0, rough=0.6)
    stone = N.ramp(mott, [(0.35, lin(pal["egg"])), (0.7, lin(pal["egg_light"]))])
    crack = voronoi(N, co, 7.0, feature="DISTANCE_TO_EDGE", w=1.0)
    crack_m = N.map_range(crack.outputs["Distance"], 0.0, 0.035, 1.0, 0.0)
    stone = N.mix(N.math("MULTIPLY", crack_m, 0.8), stone, lin(pal["crack"]))
    warp = N.new("ShaderNodeVectorMath", operation="ADD")
    N.link(co, warp.inputs[0])
    wn = N.new("ShaderNodeTexNoise", noise_dimensions="3D")
    N.link(co, wn.inputs["Vector"])
    wn.inputs["Scale"].default_value = 4.0
    N.link(wn.outputs["Color"], warp.inputs[1])
    veins = voronoi(N, warp.outputs[0], 2.6, feature="DISTANCE_TO_EDGE", w=4.0)
    vein_m = N.map_range(veins.outputs["Distance"], 0.0, 0.055, 1.0, 0.0)
    sep = N.new("ShaderNodeSeparateXYZ")
    N.link(co, sep.inputs[0])
    low = N.map_range(sep.outputs["Z"], -0.12, -0.3, 0.0, 1.0)       # thicker toward the ground
    sheet = N.map_range(N.noise4(co, 9.0, 3.0, detail=3.0), 0.55, 0.61)
    cover = N.math("MAXIMUM", vein_m, N.math("MAXIMUM", N.math("MULTIPLY", sheet, 0.85), low), clamp=True)
    resin = N.ramp(N.noise4(co, 2.0, 8.0), [(0.3, lin(pal["resin"])), (0.75, lin(pal["resin_light"]))])
    base = crevices(N, N.mix(cover, stone, resin), distance=0.08, low=0.35)
    b = N.bsdf()
    N.feed(b, "Base Color", base)
    N.feed(b, "Roughness", N.mix(cover, (0.65, 0.65, 0.65, 1.0), (0.12, 0.12, 0.12, 1.0)))
    N.feed(b, "Coat Weight", N.math("MULTIPLY", cover, 0.8))
    N.feed(b, "Coat Roughness", 0.08)
    out["egg"] = mat
    # resin goo and splats: glossy amber, a little translucent
    mat = bpy.data.materials.new("CR_Resin")
    N = Nodes(mat)
    co = N.new("ShaderNodeTexCoord").outputs["Object"]
    resin = N.ramp(N.noise4(co, 5.0, 5.0, detail=4.0), [(0.3, lin(pal["resin"])), (0.8, lin(pal["resin_light"]))])
    b = N.bsdf()
    N.feed(b, "Base Color", crevices(N, resin, distance=0.06, low=0.3))
    N.feed(b, "Roughness", 0.14)
    N.feed(b, "Coat Weight", 0.9)
    N.feed(b, "Coat Roughness", 0.06)
    N.feed(b, "Subsurface Weight", 0.25)
    out["resin"] = mat
    out["cap"] = hammered_copper("CR_Cap", {"copper_dark": "#5a3420", "copper": pal["cap"],
                                            "copper_light": "#d89268", "tarnish": "#6a5a48"},
                                 pits=0.3, seed=8.0, metallic=0.9)
    out["bead"] = plain("CR_Bead", pal["bead"], rough=0.08, coat=1.0)
    out["crack"] = glow_material("CR_Crack", "#bfe8ff", glow_hex, strength * 0.8)
    out["arc"] = arc
    return out


def resin_blobs(coll, root, mat, name="CR_Goo"):
    """One metaball body for resin: blobs merge into a single glossy mass."""
    mb = bpy.data.metaballs.new(name)
    mb.resolution = mb.render_resolution = 0.025
    mb.threshold = 0.6
    new_obj(name, mb, mat, coll, root)

    def blob(co, radius, sx=1.0, sy=1.0, sz=1.0, rot=0.0):
        el = mb.elements.new()
        el.co = co
        el.radius = radius
        el.type = "ELLIPSOID"
        el.size_x, el.size_y, el.size_z = sx, sy, sz
        el.rotation = Euler((0.0, 0.0, rot)).to_quaternion()
        return el
    return blob


def build_nest_mesh(spec, coll, root, mats, rng):
    """The mound from a generated mesh (tools/creature_mesh.py mound): its labels pick egg,
    resin or bead material per face; the kit's copper caps and resin rims sit on the egg tips
    it found, the front eggs crack open with light, and resin splats ring it on the ground."""
    import numpy as np
    from mathutils.bvhtree import BVHTree
    nd = spec["nest"]
    m = nd["mesh"]
    obj = import_ply(m["file"], "CR_Mound", coll, root)
    me = obj.data
    meta_path = os.path.splitext(m["file"])[0] + ".json"
    with open(meta_path, encoding="utf-8") as f:
        meta = json.load(f)
    co = mesh_coords(me)
    lo, hi = co.min(axis=0), co.max(axis=0)
    k = nd["radius"] * m.get("fit", 1.0) / (max(hi[0] - lo[0], hi[1] - lo[1]) / 2)
    shift = np.array([(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2]])
    set_coords(me, (co - shift) * k)
    # per face: the label most of its corners carry (G resin, B bead, else egg shell)
    lab = np.zeros((len(me.vertices), 4), np.float32)
    ca = me.color_attributes[0]
    if ca.domain == "POINT":
        flat = np.empty(len(me.vertices) * 4, np.float32)
        ca.data.foreach_get("color", flat)
        lab = flat.reshape(-1, 4)
    me.color_attributes.remove(ca)
    for mat in (mats["egg"], mats["resin"], mats["bead"]):
        me.materials.append(mat)
    loops = np.empty(len(me.loops), np.int32)
    me.loops.foreach_get("vertex_index", loops)
    starts = np.empty(len(me.polygons), np.int32)
    me.polygons.foreach_get("loop_start", starts)
    per_face = np.add.reduceat(lab[loops], starts, axis=0) / np.diff(np.r_[starts, len(loops)])[:, None]
    idx = np.where(per_face[:, 2] > 0.5, 2, np.where(per_face[:, 1] > 0.5, 1, 0)).astype(np.int32)
    me.polygons.foreach_set("material_index", idx)
    me.shade_smooth()
    verts = mesh_coords(me)
    bvh = BVHTree.FromPolygons([tuple(v) for v in verts], [tuple(p.vertices) for p in me.polygons])

    def on_surface(p, lift=0.0):
        hit, n, _, _ = bvh.find_nearest(p)
        return (hit + n * lift, n) if hit is not None else (p, UP)

    tips = [(Vector((np.array(t["at"]) - shift) * k), Vector(t["normal"]).normalized()) for t in meta["tips"]]
    shells, glows = [], []
    for i, (p, n) in enumerate(tips):
        gaps = [(p - q).length for j, (q, _) in enumerate(tips) if j != i]
        r = min(max(0.5 * min(gaps) if gaps else nd["eggs"][1], nd["eggs"][0]), nd["eggs"][1])
        axis = (n + UP).normalized()                  # caps sit up, leaning with the egg
        rot = axis.to_track_quat("Z", "Y").to_matrix().to_4x4()
        # set into the tip (the generated egg has its own cap bump there): crown level with it
        for name, rad, sq, mat, sink in (("CR_Cap", 0.38, 0.5, mats["cap"], 0.46), ("CR_CapRim", 0.44, 0.28, mats["resin"], 0.5)):
            o = new_obj(f"{name}{i}", sphere_mesh(f"{name}{i}", r * rad, 20, 10, squash=sq), mat, coll, root)
            o.matrix_basis = Matrix.Translation(p - axis * (r * rad * sink)) @ rot     # in root space
        shells.append((obj, p - n * r, r))
    # cracks with light inside: down the faces of the eggs nearest the camera (south)
    for i in sorted(range(len(tips)), key=lambda j: tips[j][0].y)[:nd["cracked"]]:
        p, n = tips[i]
        r = shells[i][2]
        rk = random.Random(500 + i)
        side = Vector((rk.uniform(-0.35, 0.35), -1.0, 0.0)).normalized()
        pts = []
        for j in range(10):
            u = j / 9
            q = p + side * (r * (0.3 + 0.9 * u)) - n * (r * 0.9 * u * u) \
                + Vector((rk.uniform(-1, 1), 0.0, rk.uniform(-1, 1))) * (r * 0.06)
            pts.append(on_surface(q, r * 0.01)[0])
        c = new_obj(f"CR_Crack{i}", tube(f"CR_Crack{i}", pts, [r * 0.035] * len(pts), ring=6),
                    mats["crack"], coll, root)
        glows.append(no_spill(c))
    blob = resin_blobs(coll, root, mats["resin"], "CR_Splats")
    R = nd["radius"]
    for j in range(nd["splats"]):                 # flat puddles and drips just off the heap
        a = math.tau * j / nd["splats"] + rng.uniform(-0.3, 0.3)
        d = R * rng.uniform(0.72, 0.92)
        for b in range(2):
            o = Vector((math.cos(a), math.sin(a), 0.0)) * (d + 0.07 * b) + Vector((rng.uniform(-0.03, 0.03), rng.uniform(-0.03, 0.03), 0.004))
            blob(o, 0.16, rng.uniform(0.6, 1.0), 0.35, 0.07, a + rng.uniform(-0.5, 0.5))
    return shells, glows, on_surface


def brood_skin(name, dark, light, gloss):
    """Mottled tissue with fine wrinkles and darker folds at contact points."""
    mat = bpy.data.materials.new(name)
    N = Nodes(mat)
    co = N.new("ShaderNodeTexCoord").outputs["Object"]
    grain = N.noise4(co, 2.7, 24, detail=3)
    shade = N.noise4(co, 4.3, 4.5, detail=5, rough=0.62)
    base = N.ramp(shade, [(0.36, lin(dark)), (0.64, lin(light))])
    noise = N.new("ShaderNodeTexNoise")
    N.link(co, noise.inputs["Vector"])
    noise.inputs["Scale"].default_value = 6.0
    warp = N.new("ShaderNodeVectorMath", operation="SCALE")
    N.link(noise.outputs["Color"], warp.inputs[0])
    warp.inputs["Scale"].default_value = 0.23
    warped = N.new("ShaderNodeVectorMath", operation="ADD")
    N.link(co, warped.inputs[0])
    N.link(warp.outputs[0], warped.inputs[1])
    cells = voronoi(N, warped.outputs[0], 5.4, feature="DISTANCE_TO_EDGE")
    folds = N.map_range(cells.outputs["Distance"], 0.0, 0.047, 0.63, 0)
    base = N.mix(folds, base, lin(dark))
    b = N.bsdf()
    N.feed(b, "Base Color", crevices(N, base, distance=0.11, low=0.22))
    N.feed(b, "Roughness", 0.55 - gloss)
    N.feed(b, "Coat Weight", gloss)
    N.feed(b, "Coat Roughness", 0.28)
    bump = N.new("ShaderNodeBump")
    N.feed(bump, "Height", N.math("SUBTRACT", grain, N.math("MULTIPLY", folds, 0.35)))
    N.feed(bump, "Strength", 0.51)
    N.feed(bump, "Distance", 0.024 * SIZE)
    N.feed(b, "Normal", bump.outputs["Normal"])
    return mat


def build_brood(spec, coll, root, mats):
    """One breathing mantle over a fixed bed of fleshy roots. All positions are
    fractions of the nest radius, including the live ends of the conductors."""
    nd = spec["nest"]
    pal = nd["palette"]
    rng = random.Random(413)
    skin = brood_skin("CR_Hide", pal["hide"], pal["hide_light"], 0.10)
    sinew = brood_skin("CR_Sinew", pal["root"], pal["root_light"], 0.06)
    sac = brood_skin("CR_Sac", pal["egg"], pal["egg_light"], 0.22)
    blood = brood_skin("CR_Fold", "#34191b", pal["hide"], 0.16)
    nerve = glow_material("CR_Nerve", "#33545a", spec["palette"]["glow"], spec["glow_strength"] * 0.55)
    root.scale = (nd["radius"],) * 3
    lung = empty("CR_Mantle", coll, root)
    sacs, glows, tips = [], [], []

    def part(name, me, mat, parent=lung):
        return new_obj(name, fix_normals(me), mat, coll, parent)

    def cord(name, path, radii, mat, parent=lung):
        return part(name, tube(name, path, radii, ring=10), mat, parent)

    def radial(a):
        return Vector((math.cos(a), math.sin(a), 0))

    def surface(a, v):
        # Irregular skirt flutes grow deeper at the foot of the dome.
        r = math.sin(v) * (0.94 + 0.054 * math.sin(3*a + v) + 0.031 * math.sin(5*a - 2*v)
                           + 0.025 * v * math.cos(12*a + v) + 0.012 * math.sin(21*a - v))
        return Vector((r * math.cos(a) + 0.09 * math.cos(v), 0.89 * r * math.sin(a),
                       0.155 + 0.84 * math.cos(v) + r * 0.038 * math.sin(4*a + 2*v)))

    rings = [[surface(math.tau * j / 144, 1.73 - i * 1.72 / 64) for j in range(144)] for i in range(65)]
    part("CR_Brood", loft("CR_Brood", rings), skin)
    # Keep the outer tips on the ground while the upper ribs ride the mantle.
    for i in range(27):
        a = math.tau * (i + rng.uniform(-0.23, 0.23)) / 27
        d, side = radial(a), radial(a + math.pi / 2)
        major = i in (1, 6, 12, 16, 23)
        length = rng.uniform(1.38, 1.57) if major else rng.uniform(1.02, 1.29)
        w = 0.195 if major else rng.uniform(0.08, 0.14)
        bend = rng.uniform(-0.27, 0.27)
        path, radii = [], []
        for j in range(18):
            t = j / 17
            r = w * (1 - t**(1.8 if major else 3.6)) * (1 + 0.14 * math.sin(26*t + a)) + 0.009
            p = d * lerp(0.64, length, t) + side * (bend * t*t + 0.04 * math.sin(t * 6 + a))
            p.y *= 0.91
            p.z = r * 0.76 + 0.27 * (1-t)**3
            path.append(p)
            radii.append(r)
        cord("CR_Root", path, radii, sac if major else (sinew if i % 3 else blood), root)
        if major:
            cord("CR_Sheath", path[:11], [r * (1.2 - 0.018*j) for j, r in enumerate(radii[:11])], blood, root)
        # Buried nodules close gaps between the large roots.
        for k in range(3):
            size = rng.uniform(0.055, 0.122)
            pos = d * rng.uniform(0.94, 1.16) + side * (0.075*k)
            pos.y *= 0.91
            pos.z = 0.35*size
            part("CR_Nodule", sphere_mesh("CR_Nodule", size, 14, 9, squash=0.78),
                 sinew if k else blood, root).location = pos
        if i % 3 == 1:
            spur = [p + side * (0.02*j) - UP * (0.06 * (1-j/9)) for j, p in enumerate(path[5:15])]
            cord("CR_Rootlet", spur, [0.065 * (1 - j/10) for j in range(10)], blood, root)

    # Uneven clutches emerge through folded lips. Cracks follow the swelling sacs.
    sites = [(0.0, 0.08, 0.235), (0.32, 0.66, 0.195), (1.66, 0.73, 0.24),
             (2.81, 0.64, 0.19), (4.08, 0.72, 0.255), (5.35, 0.69, 0.175)]
    for j in range(7):
        sites.append((0.65 + j * math.tau/7 + rng.uniform(-0.11, 0.11),
                      rng.uniform(1.15, 1.37), rng.uniform(0.125, 0.205)))
    for i, (a, v, r) in enumerate(sites):
        p = surface(a, v)
        n = radial(a) * math.sin(v) + UP * math.cos(v)
        node = empty("CR_Follicle", coll, lung)
        node.location = p - n * (r * 0.18)
        node.rotation_euler = (n.to_track_quat("Z", "Y").to_matrix() @
                               Matrix.Rotation(rng.uniform(-0.6, 0.6), 3, "Z")).to_euler()
        # Roll the lip back into the dome instead of laying a ring on top.
        rings = []
        for width, z in [(1.46, -0.86), (1.33, -0.34), (1.18, 0.11), (1.01, 0.23),
                         (0.91, 0.24), (0.83, 0.16), (0.79, -0.18)]:
            row = []
            for j in range(36):
                t = math.tau * j/36
                w = r * width * (1 + 0.055 * math.cos(3*t+a) + 0.035 * math.sin(5*t-v))
                row.append(Vector((0.82*w*math.cos(t), w*math.sin(t), r*(z+0.105*math.sin(2*t+a)))))
            rings.append(row)
        lip = loft("CR_Lip", rings, cap=False)
        for poly in lip.polygons:
            poly.material_index = int(poly.index >= 4*36)
        new_obj("CR_Lip", lip, [skin, blood], coll, node)
        egg = part("CR_BroodSac", loft("CR_BroodSac", ellipsoid_rings(Vector(), (r*0.735, r*0.91, r*0.67),
                                                                  32, 18)), sac if i % 4 else sinew, node)
        sacs.append(egg)
        if i in (1, 3, 4, 7, 11):
            for angle in (0.0, 2.25, 4.45):
                seam = []
                for j in range(7):
                    t = 0.14*j
                    theta = angle + rng.uniform(-0.22, 0.22)
                    seam.append(Vector((0.735*t*math.cos(theta), 0.91*t*math.sin(theta),
                                        0.67*math.sqrt(1-t*t))) * r)
                line = cord("CR_SacSeam", seam, [r * (0.051 - 0.006*j) for j in range(7)], nerve, egg)
                glows.append(no_spill(line))

    # Pairs of curved copper spines on vascular ridges conduct the discharges.
    for i, a in enumerate((1.02, 2.24, 3.45, 4.80, 5.98)):
        path = [surface(a + 0.105*math.sin(j*0.46+a), 1.64 - 0.068*j) for j in range(19)]
        cord("CR_Ridge", path, [0.067 - j*0.0028 for j in range(19)], blood)
        vein = [p + (p - UP*0.15).normalized() * (0.063 - j*0.0028) for j, p in enumerate(path)]
        glows.append(no_spill(cord("CR_Channel", vein, [0.010] * len(vein), nerve)))
        if i in (0, 2, 3):
            pair = []
            for j, sign in ((10, 1), (17, -1)):
                p = path[j]
                n = (p - UP*0.15).normalized()
                spine = [p + n*(0.23*t) + radial(a)*(sign*0.105*t*t) for t in (0, .2, .5, .8, 1)]
                cord("CR_Conductor", spine, [0.10, 0.092, 0.063, 0.037, 0.014], mats["cap"])
                pair.append(spine[-1])
            tips.append(pair)
    mats["brood"] = lung, tips
    return root, sacs, glows, mats


def pulse_brood(nd, sacs, glows, mats, coll, start):
    lung, tips = mats["brood"]
    rng = random.Random(59)
    for f in range(nd["frames"]):
        frame = start + f
        phase = math.tau * f / nd["frames"]
        breath = math.sin(phase) - 0.18 * math.sin(2 * phase)
        lung.scale = (1 + 0.008*breath, 1 + 0.012*breath, 1 + 0.055*breath)
        lung.keyframe_insert("scale", frame=frame)
        for j, egg in enumerate(sacs):
            egg.scale.z = 1 + 0.19 * math.sin(phase - j*0.67)
            egg.keyframe_insert("scale", frame=frame)
        for j, line in enumerate(glows):
            charge = 0.045 + 0.72 * (0.5 + 0.5 * math.cos(phase - j*1.1))**4
            line.color = (charge, charge, charge, 1)
            line.keyframe_insert("color", frame=frame)
        for j, (a, b) in enumerate(tips):
            if (f - round(j * nd["frames"] / len(tips))) % nd["frames"] >= 2:
                continue
            path = bolt(a, b, rng, 0.15, lift=0.075)
            arc = new_obj("CR_NestArc", tube("CR_NestArc", path, [0.008]*len(path), ring=5),
                          mats["arc"], coll, lung)
            no_spill(arc)
            arc.visible_shadow = False
            key_visible_on(arc, frame)
    return {"frames": nd["frames"]}


def build_nest(spec, coll, pivot, arc_mat):
    """Build a living brood dome, imported mound or cluster of resin-bound eggs."""
    nd = spec["nest"]
    mats = nest_materials(nd, spec["palette"]["glow"], spec["glow_strength"], arc_mat)
    if nd.get("form") == "brood":
        return build_brood(spec, coll, empty("CR_NestRoot", coll, pivot), mats)
    if nd.get("mesh"):
        root = empty("CR_NestRoot", coll, pivot)
        shells, glows, snap = build_nest_mesh(spec, coll, root, mats, random.Random(42))
        mats["snap"] = snap
        return root, shells, glows, mats
    rng = random.Random(42)
    root = empty("CR_NestRoot", coll, pivot)
    R = nd["radius"]
    lo, hi = nd["eggs"]
    eggs = []
    ring = 6
    for k in range(ring):                       # bottom layer: a ring around a hollow
        a = math.tau * k / ring + rng.uniform(-0.2, 0.2)
        r = rng.uniform(lo, hi)
        d = R - r * 1.05 + rng.uniform(-0.06, 0.04)
        eggs.append((Vector((math.cos(a) * d, math.sin(a) * d, r * 0.82)), r))
    for a, d in ((0.6, 0.22), (3.5, 0.28), (4.9, 0.3)):     # top layer: resting in the hollows
        r = rng.uniform(hi * 0.9, hi * 1.05)
        eggs.append((Vector((math.cos(a) * d, math.sin(a) * d, r * 1.45)), r))
    centre = Vector((0.0, 0.0, 0.0))
    shells = []
    glows = []
    for k, (p, r) in enumerate(eggs):
        me = sphere_mesh(f"CR_Egg{k}", r, 24, 14)
        for v in me.vertices:
            v.co.z *= 1.12
        egg = new_obj(f"CR_Egg{k}", me, mats["egg"], coll, root)
        egg.location = p
        lean = Vector((p.x, p.y, 0.0))
        tilt = 0.35 * min(lean.length / R, 1.0)
        egg.rotation_euler = (-tilt * (lean.y / max(lean.length, 1e-4)), tilt * (lean.x / max(lean.length, 1e-4)),
                              rng.uniform(0, math.tau))
        subsurf(egg)
        cap = new_obj(f"CR_Cap{k}", sphere_mesh(f"CR_Cap{k}", r * 0.42, 20, 10, squash=0.5),
                      mats["cap"], coll, egg)
        cap.location = (0.0, 0.0, r * 1.12 * 0.93)
        rim = new_obj(f"CR_CapRim{k}", sphere_mesh(f"CR_CapRim{k}", r * 0.47, 20, 8, squash=0.28),
                      mats["resin"], coll, egg)
        rim.location = (0.0, 0.0, r * 1.12 * 0.9)
        shells.append((egg, p, r))
        if k < nd["cracked"]:
            # a jagged split down the side with light inside
            rk = random.Random(500 + k)
            pts = []
            for j in range(9):
                th = 0.35 + 0.9 * j / 8
                ph = 1.2 + rk.uniform(-0.18, 0.18)
                pts.append(Vector((math.sin(th) * math.cos(ph), math.sin(th) * math.sin(ph), math.cos(th) * 1.12))
                           * (r * 1.005))
            c = new_obj(f"CR_Crack{k}", tube(f"CR_Crack{k}", pts, [r * 0.035] * len(pts), ring=6),
                        mats["crack"], coll, egg)
            glows.append(no_spill(c))
    # resin: one low metaball body that fills the hollows at the base and runs out onto the
    # ground as drips, so puddles and goo are one glossy mass
    blob = resin_blobs(coll, root, mats["resin"])
    for i, (pa, ra) in enumerate(eggs[:ring]):
        pb, rb = eggs[(i + 1) % ring]
        m = pa.lerp(pb, 0.5)
        out = Vector((m.x, m.y, 0.0)).normalized()
        blob(m + out * 0.05 + Vector((0, 0, 0.12)), 0.30, 1.0, 1.0, 0.6)
    for k in range(18):                       # a continuous skirt of resin around the base
        a = math.tau * k / 18
        blob(Vector((math.cos(a) * R * 0.86, math.sin(a) * R * 0.86, 0.04)), 0.32, 1.0, 1.0, 0.38)
    blob(Vector((0, 0, 0.3)), 0.5, 1.0, 1.0, 0.7)
    for k in range(nd["splats"]):
        a = math.tau * k / nd["splats"] + rng.uniform(-0.3, 0.3)
        d = R * rng.uniform(0.95, 1.2)
        length = rng.uniform(0.6, 1.0)
        blob(Vector((math.cos(a) * d, math.sin(a) * d, 0.012)), 0.24, length, 0.4, 0.2,
             a + rng.uniform(-0.35, 0.35))
    # beads in the outer hollows between neighbouring eggs
    for k in range(nd["beads"]):
        i = rng.randrange(ring)
        (pa, ra), (pb, rb) = eggs[i], eggs[(i + 1) % ring]
        m = pa.lerp(pb, rng.uniform(0.35, 0.65))
        out = Vector((m.x, m.y, 0.0)).normalized()
        m += out * ((ra + rb) * 0.3) + Vector((rng.uniform(-0.05, 0.05), rng.uniform(-0.05, 0.05), 0.0))
        m.z = rng.uniform(0.1, 0.45)
        r = rng.uniform(0.025, 0.05)
        b = new_obj(f"CR_Bead{k}", sphere_mesh(f"CR_Bead{k}", r, 12, 8), mats["bead"], coll, root)
        b.location = m
    return root, shells, glows, mats


def clip_nest(nd, shells, glows, mats, coll, root, start):
    if "brood" in mats:
        return pulse_brood(nd, shells, glows, mats, coll, start)
    n = nd["frames"]
    rng = random.Random(9)
    lo, hi = nd["arcs"]
    count = 0
    for f in range(n):
        u = f / n
        frame = start + f
        for k, o in enumerate(glows):
            v = 0.75 + 0.35 * math.sin(math.tau * u + k * 1.3)
            o.color = (v, v, v, 1.0)
            o.keyframe_insert("color", frame=frame)
        for _ in range(rng.randint(lo, hi)):
            (ea, pa, ra), (eb, pb, rb) = rng.sample(shells, 2)
            if (pa - pb).length > ra + rb + 0.35:
                continue
            # from high on one egg to high on its neighbour, arching over the gap
            def surf(p, r, toward):
                d = (toward - p)
                d.z = 0
                d = d.normalized() * 0.55 + Vector((rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3), 0.75))
                return p + d.normalized() * (r * 1.04)
            a, b = surf(pa, ra, pb), surf(pb, rb, pa)
            if "snap" in mats:                      # a generated heap: start and end on it
                a, b = mats["snap"](a, 0.012)[0], mats["snap"](b, 0.012)[0]
            pts = bolt(a, b, rng, 0.10, depth=5, lift=0.08)
            paths = [pts]
            if rng.random() < 0.6:            # a fork off the middle, toward the ground
                j = rng.randrange(len(pts) // 3, 2 * len(pts) // 3)
                end = pts[j] + Vector((rng.uniform(-0.25, 0.25), rng.uniform(-0.25, 0.25), -0.2))
                paths.append(bolt(pts[j], end, rng, 0.12, depth=4))
            for path in paths:
                name = f"CR_NestArc{count}"
                count += 1
                o = new_obj(name, tube(name, path, [0.006 * rng.uniform(0.8, 1.2)] * len(path), ring=5),
                            mats["arc"], coll, root)
                no_spill(o)
                o.visible_shadow = False
                o.color = (1.0, 1.0, 1.0, 1.0)
                key_visible_on(o, frame)
    return {"frames": n}


# --------------------------------------------------------------------------------- render
def base_config(spec, name, quick):
    r = spec["render"]
    return {
        "name": name, "tiles": [1, 1], "canvas": [c * r["size"] for c in r["canvas"]], "anchor": "center",
        "supersample": 2, "px_per_tile": r["px_per_tile"], "samples": 24 if quick else r["samples"],
        "denoise": True, "contact_ao": False, "directions": 4 if quick else r["directions"],
        "direction_mode": "rotated",
        "passes": False,        # creatures keep the image's contrast masks (tools/creature_kit.py)
    }


def layers(coll, glow=True, mask=True):
    out = [{"name": "main", "pass": "main", "collections": [coll]},
           {"name": "shadow", "pass": "shadow", "collections": [coll]}]
    if glow:
        out.append({"name": "glow", "pass": "glow", "collections": [coll]})
    if mask:
        out.append({"name": "mask", "pass": "mask", "collections": [coll]})
    return out


def build_scene(spec):
    global SIZE
    SIZE = float(spec["render"].get("size", 1.0))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    fr.setup_rig(scene, base_config(spec, spec.get("name", "creature"), True))
    pivot = bpy.data.objects[fr.DEFAULTS["pivot"]]
    pivot.scale = (SIZE, SIZE, SIZE)          # model units to tiles; the rig only turns the pivot
    coll = bpy.data.collections.new(COLL)
    scene.collection.children.link(coll)
    cr = Creature(spec, coll, pivot)
    info = {"run": clip_run(cr, CLIP_START["run"]),
            "feed": clip_feed(cr, CLIP_START["feed"]),
            "death": clip_death(cr, CLIP_START["death"])}
    nest = bpy.data.collections.new(NEST_COLL)
    scene.collection.children.link(nest)
    root, shells, glows, mats = build_nest(spec, nest, pivot, cr.mat["arc"])
    for o in nest.all_objects:
        if o.type in ("MESH", "META"):
            o.color = (1.0, 1.0, 1.0, 1.0)
    info["nest"] = clip_nest(spec["nest"], shells, glows, mats, nest, root, CLIP_START["nest"])
    info["nest"]["radius"] = spec["nest"]["radius"] * SIZE
    info["run"]["distance_per_frame"] *= SIZE
    info["feed"]["wall"] *= SIZE
    sh = cr.shape
    length = sh.y_front - sh.y_rear if isinstance(sh, MeshShape) else sh.L + spec["head"]["length"]
    info["body"] = {k: v * SIZE for k, v in {"length": length, "width": sh.W,
                                              "front": cr.head_tip.y, "rear": sh.y(-1.0)}.items()}
    info["size"] = SIZE
    scene.frame_start, scene.frame_end = 1, CLIP_START["nest"] + spec["nest"]["frames"]
    return scene, cr, info


def clip_frames(spec, clip):
    return spec[{"run": "gait"}.get(clip, clip)]["frames"]


def render_clip(spec, clip, out, quick):
    n = clip_frames(spec, clip)
    s = CLIP_START[clip]
    cfg = base_config(spec, f"{spec['name']}-{clip}", quick)
    cfg["frames"] = [s, s + n - 1]
    if clip == "nest":
        nd = spec["nest"]
        cfg.update(directions=nd["variations"], canvas=[c * spec["render"]["size"] for c in nd["canvas"]],
                   px_per_tile=nd["px_per_tile"],
                   contact_ao=True, layers=layers(NEST_COLL, mask=False))
    else:
        cfg["layers"] = layers(COLL)
    fr.render_entity(cfg, os.path.join(out, clip))


def render_icons(spec, out, quick):
    """Icons: the creature mid-stride turned toward the viewer, its corpse and the nest; main
    and glow passes (tools/creature_kit.py adds the glow and fits the 64 px icon)."""
    pivot = bpy.data.objects[fr.DEFAULTS["pivot"]]
    turn = spec["render"]["icon_direction"]
    # Keep the whole silhouette, including tall filaments. The packer crops
    # transparent margins before fitting each icon into its mip chain.
    canvas = spec["render"]["canvas"]
    shots = {"icon": (CLIP_START["run"] + 2, COLL, turn, canvas, 192),
             "icon-corpse": (CLIP_START["death"] + spec["death"]["frames"] - 1, COLL, turn, canvas, 192),
             "icon-nest": (CLIP_START["nest"], NEST_COLL, 0.1, spec["nest"]["canvas"], 128)}
    for name, (frame, coll, t, canvas, ppt) in shots.items():
        cfg = base_config(spec, name, quick)
        cfg.update(directions=1, direction_mode="single", frames=[frame, frame],
                   canvas=[c * spec["render"]["size"] for c in canvas],
                   px_per_tile=ppt, layers=[layers(coll)[0], layers(coll)[2]])
        rot0 = pivot.rotation_euler.z
        pivot.rotation_euler.z = -math.tau * t
        try:
            fr.render_entity(cfg, os.path.join(out, name))
        finally:
            pivot.rotation_euler.z = rot0


TARGETS = ("run", "feed", "death", "nest", "icons")


def build(spec_in, out, only=TARGETS, quick=False, blend=None):
    spec = merged(spec_in)
    spec["name"] = spec_in.get("name", "creature")
    scene, cr, info = build_scene(spec)
    os.makedirs(out, exist_ok=True)
    info["px_per_tile"] = spec["render"]["px_per_tile"]
    info["nest"]["px_per_tile"] = spec["nest"]["px_per_tile"]
    info["quick"] = quick
    path = os.path.join(out, "creature.json")
    old = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            old = json.load(f)
    old.update(info)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(old, f, indent=2)
    if blend:
        fr.save_blend(blend, compress=True)
    for t in only:
        if t == "icons":
            render_icons(spec, out, quick)
        else:
            render_clip(spec, t, out, quick)
    return info
