"""Remnants: the wreck a destroyed building leaves on the ground.

When an entity dies, Factorio replaces it with its `corpse`: a still sprite drawn on the
`remnants` render layer for 15 minutes (vanilla `*-remnants` prototypes). Vanilla remnants are a
low heap of the building's own recognisable pieces (broken tanks, bent pipes, slabs, gears)
inside about the footprint, darker and rustier than the working machine, with the shadow and a
radial blast mark baked into the one RGBA sprite.

The rig renders that sprite from the finished model in a Blender run that never saves
(blender/factorio_rig.py, a `remnants` config): wreck() turns the scene into the wreck first,
then the main and shadow passes render the Wreck collection. Steps:

    gather    every renderable object at the first frame, joined per kit part (objects under an
              `fa_part` empty). Parts that only dress their mount (moss, plants, lamps, louvres,
              stripes: CLASSES["attached"]) join the part named by their `fa_on`. A hand-made
              model is grouped by the top-level objects under the pivot.
    strip     moving water, mist and spray leave: the machine has stopped (material roles).
    break     masonry keeps a standing stump with rough, filled breaks and splits above it into
              Voronoi blocks; shells (tanks, housings) tear into hollow, dented plates; lines
              (pipes, beams) snap into bent lengths; small parts stay whole.
    collapse  every loose piece starts over the place it came from, tipped away from the blast
              and stacked above the pieces already placed there. Blender's rigid bodies drop
              them until they rest on the ground, the stumps and each other.
    rubble    chips of the building's own concrete and plate settle around the heap.
    scorch    soot, ash and rust on every surface, burnt foliage, a radial blast mark on the
              ground and dark wet stains where water stood.

Classes come from the kit part type (CLASSES) or an `fa_wreck` custom property on a part's
empty or a hand-made object: masonry, shell, line, piece, attached or remove. Material roles
come from the name (ROLE_PREFIXES) or an `fa_wreck` property on the material: water, foliage,
masonry, metal or skip.
"""
import math
import random

import bpy
import bmesh
from mathutils import Matrix, Vector, noise

COLLECTION = "Wreck"
KEY = "fa_wreck"

DEFAULTS = {
    "seed": 1,
    "stump": 0.45,      # metres of ground-standing masonry left standing, broken at the top
    "pieces": 1.0,      # break density: more, smaller pieces above 1
    "spread": -0.3,     # tiles past the footprint edge pieces land; settling carries them ~0.4 further
    "tilt": 1.0,        # how far loose pieces lean off their broad side as they land
    "crumble": 0.68,    # share of the masonry above the stumps that crumbles to rubble
    "rubble": 1.0,      # chips of concrete and plate around the heap
    "scorch": 0.7,      # soot, ash and rust on surfaces, 0-1
    "char": 0.8,        # burnt foliage: darkening and the share of leaves burnt away, 0-1
    "blast": 0.7,       # radial scorch mark on the ground, 0-1
    "stains": 1.0,      # wet stains where water stood, 0-1
    "frames": 220,      # rigid-body frames to let the heap settle
}

CLASSES = {
    "masonry": {"terrace", "plinth", "cistern", "basin", "planter", "pedestal", "furnace_mouth",
                "spillway"},
    "shell": {"housing", "kiosk", "hopper", "crank_press"},
    "vessel": {"tank", "pressure_vessel", "chimney", "cylinder", "frustum", "barrel"},
    "line": {"pipe", "sight_pipe", "cable", "ammo_belt", "beam", "railing", "conveyor", "port"},
    "piece": {"handwheel", "catwalk", "ladder", "solar", "motor", "valve", "flywheel", "gears", "wheel",
              "piston", "rocker", "mesh", "fan"},
    "attached": {"moss", "climber", "fern", "garden", "lamp", "louvre", "box", "mask_panel",
                 "greebles", "cascade", "mist", "steam"},
}
WRECK_CLASSES = tuple(CLASSES) + ("remove",)
ROLES = ("water", "foliage", "masonry", "metal", "skip")

# Kit materials by name prefix (blender/factorio_rig.py, blender/fakit). A material's own
# fa_wreck property wins; anything unlisted is painted or bare metal.
ROLE_PREFIXES = {
    "water": ("FA_Raw", "FA_Filtered", "FA_Ripple", "FA_Aerated", "FA_Spill", "FA_Pool",
              "FA_Reflection", "FA_Jet", "FA_Foam", "FA_Bubbles", "FA_Sky", "FA_Mist", "FA_Aerosol",
              "FA_Steam", "FA_Holdout", "FA_MaskShade"),
    "foliage": ("FA_Leaf", "FA_Frond", "FA_Bracken", "FA_Ivy", "FA_Velvet", "FA_Cushion", "FA_Lichen",
                "FA_Moss", "FA_Stem", "FA_Reed"),
}   # lamps scorch like metal: an unlit lens keeps its colour, and a wreck has no working lamps
MASONRY_WORDS = ("concrete", "limestone", "stone", "brick", "masonry", "cement", "rubble")

# Warm like vanilla wreckage (red minus blue +0.08 to +0.14 over the heap): grey soot and ash
# read cold on the game's ground.
SOOT_RGB = (0.022, 0.013, 0.007)     # linear, umber black
ASH_RGB = (0.10, 0.070, 0.042)       # dust and ash settled on the debris
RUST_RGB = (0.10, 0.035, 0.014)
CHAR_RGB = (0.022, 0.016, 0.010)     # burnt leaves
DRY_RGB = (0.085, 0.060, 0.025)      # scorched, dried leaves
BREAK_RGB = (0.14, 0.13, 0.115)      # broken concrete: lighter than its face, still sooty
MUD_RGB = (0.018, 0.015, 0.011)
BLAST_RGB = (0.010, 0.008, 0.006)

ROLL_DAMPING = {"vessel": 0.95, "line": 0.9, "piece": 0.85, "rubble": 0.85}
DENSITY = {"masonry": 2.2, "shell": 0.7, "vessel": 0.5, "line": 0.9, "piece": 1.2, "rubble": 1.6}


def log(*a):
    print("[wreck]", *a, flush=True)


def settings_from(cfg):
    s = dict(DEFAULTS)
    s.update({k: v for k, v in (cfg or {}).items() if k in DEFAULTS})
    return s


def role_of(mat):
    if mat is None:
        return "metal"
    role = mat.get(KEY)
    if role:
        if role not in ROLES:
            raise ValueError(f"material {mat.name}: {KEY} must be one of {ROLES}, not {role!r}")
        return role
    for role, prefixes in ROLE_PREFIXES.items():
        if mat.name.startswith(prefixes):
            return role
    base = mat.name.rsplit("/", 1)[-1].lower()            # "Wear/deck/casting/FA_Limestone"
    if any(w in base for w in MASONRY_WORDS):
        return "masonry"
    for role, prefixes in ROLE_PREFIXES.items():
        if base.startswith(tuple(p.lower() for p in prefixes)):
            return role
    return "metal"


# --------------------------------------------------------------------------------------------
# Gather
# --------------------------------------------------------------------------------------------
class Chunk:
    """One part of the building (joined mesh in world space) and what happens to it."""

    def __init__(self, name, cls):
        self.name, self.cls = name, cls
        self.meshes = []          # (mesh, [materials]) in world space
        self.bm = None
        self.mats = []

    def join(self):
        bm = bmesh.new()
        for me, slots in self.meshes:
            remap = []
            for m in slots or [None]:
                if m not in self.mats:
                    self.mats.append(m)
                remap.append(self.mats.index(m))
            idx = [0] * len(me.polygons)
            me.polygons.foreach_get("material_index", idx)
            me.polygons.foreach_set("material_index", [remap[min(i, len(remap) - 1)] for i in idx])
            bm.from_mesh(me)
            bpy.data.meshes.remove(me)
        self.meshes = []
        self.bm = bm
        return bm


def _part_root(o):
    p = o
    while p is not None:
        if p.get("fa_part"):
            return p
        p = p.parent
    return None


def _top_object(o, pivot):
    p = o
    while p.parent is not None and p.parent is not pivot and not p.parent.name.startswith("Assembly/"):
        p = p.parent
    return p


def class_of_part(root, fallback="piece"):
    cls = root.get(KEY)
    if cls:
        if cls not in WRECK_CLASSES:
            raise ValueError(f"{root.name}: {KEY} must be one of {WRECK_CLASSES}, not {cls!r}")
        return cls
    ptype = root.get("fa_part")
    for cls, types in CLASSES.items():
        if ptype in types:
            if cls == "attached" and not root.get("fa_on"):
                return "masonry" if ptype == "box" else "piece"
            return cls
    return fallback


def gather(scene, collections, pivot_name="FA_Pivot"):
    """{chunk name: Chunk} of everything renderable in `collections`, evaluated at this frame."""
    pivot = bpy.data.objects.get(pivot_name)
    dg = bpy.context.evaluated_depsgraph_get()
    objs, seen = [], set()
    for name in collections:
        c = bpy.data.collections.get(name)
        if c is None:
            continue
        for o in c.all_objects:
            if o.name in seen or o.name.startswith("FA_") or o.hide_render:
                continue
            seen.add(o.name)
            if o.type in {"MESH", "CURVE", "SURFACE", "FONT", "META"}:
                objs.append(o)
    roots = {o.name: o for o in bpy.data.objects if o.get("fa_part")}
    chunks = {}
    owner = {}
    for name, root in roots.items():                   # attached parts follow their mount
        target = root
        for _ in range(8):
            cls = class_of_part(target)
            mount = roots.get(target.get("fa_on") or "")
            if cls != "attached" or mount is None:
                break
            target = mount
        owner[name] = target.name
    for o in objs:
        root = _part_root(o)
        if root is not None:
            key = owner.get(root.name, root.name)
            cls = class_of_part(roots[key])
        else:                                          # hand-made: group by top-level object
            top = _top_object(o, pivot)
            key = top.name
            cls = top.get(KEY) or o.get(KEY)
        if key not in chunks:
            chunks[key] = Chunk(key, cls)
        ev = o.evaluated_get(dg)
        try:
            me = bpy.data.meshes.new_from_object(ev, preserve_all_data_layers=False, depsgraph=dg)
        except RuntimeError:
            continue
        if me is None or not len(me.polygons):
            if me is not None:
                bpy.data.meshes.remove(me)
            continue
        me.transform(ev.matrix_world)
        if ev.matrix_world.determinant() < 0:
            me.flip_normals()
        chunks[key].meshes.append((me, [s.material for s in o.material_slots]))
    return chunks


def strip_water(bm, mats):
    """Delete faces made of water, mist or spray; return how many went."""
    gone = {i for i, m in enumerate(mats) if role_of(m) == "water"}
    faces = [f for f in bm.faces if f.material_index in gone]
    if faces:
        bmesh.ops.delete(bm, geom=faces, context="FACES")
    loose = [v for v in bm.verts if not v.link_faces]
    if loose:
        bmesh.ops.delete(bm, geom=loose, context="VERTS")
    return len(faces)


def guess_class(bm, mats):
    """Hand-made objects without fa_wreck: masonry when most faces are stone, else a shell."""
    area = {"masonry": 0.0, "other": 0.0}
    for f in bm.faces:
        r = role_of(mats[f.material_index]) if f.material_index < len(mats) else "metal"
        area["masonry" if r == "masonry" else "other"] += f.calc_area()
    return "masonry" if area["masonry"] > area["other"] else "shell"


# --------------------------------------------------------------------------------------------
# Break
# --------------------------------------------------------------------------------------------
def _bounds(verts):
    xs = [v.co.x for v in verts]
    ys = [v.co.y for v in verts]
    zs = [v.co.z for v in verts]
    return Vector((min(xs), min(ys), min(zs))), Vector((max(xs), max(ys), max(zs)))


def _fillable(f, mats):
    m = mats[f.material_index] if f.material_index < len(mats) else None
    return role_of(m) in ("masonry", "metal")


def cut(bm, co, no, mats, *, keep="below", fill=False, fill_mat=0, jag=0.03, rng=None, seed=0):
    """Bisect bm by a plane and keep one side. The cut is made ragged: its boundary is split
    every few centimetres and pushed along the plane normal by noise. fill closes the holes
    (solid masonry); otherwise the break stays open (torn plate, snapped pipe).
    Returns the new fill faces."""
    no = Vector(no).normalized()
    geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
    res = bmesh.ops.bisect_plane(bm, geom=geom, dist=1e-5, plane_co=co, plane_no=no,
                                 clear_outer=keep == "below", clear_inner=keep != "below")
    on_plane = lambda v: abs((v.co - co).dot(no)) < 1e-4
    edges = [e for e in res["geom_cut"] if isinstance(e, bmesh.types.BMEdge) and e.is_valid
             and e.is_boundary]
    if not edges:
        return []
    step = max(0.012, jag * 0.9)
    by_cuts = {}
    for e in edges:
        k = min(12, int(e.calc_length() / step))
        if k:
            by_cuts.setdefault(k, []).append(e)
    for k, es in by_cuts.items():
        bmesh.ops.subdivide_edges(bm, edges=es, cuts=k, use_grid_fill=False)
    edges = [e for e in bm.edges if e.is_boundary and on_plane(e.verts[0]) and on_plane(e.verts[1])]
    new_faces = []
    if fill:
        solid = [e for e in edges if any(_fillable(f, mats) for f in e.link_faces)]
        if solid:
            res = bmesh.ops.holes_fill(bm, edges=solid, sides=0)
            new_faces = [f for f in res["faces"] if f.is_valid]
            for f in new_faces:
                f.material_index = fill_mat
    verts = {v for e in edges for v in e.verts}
    sgn = 1.0 if keep == "below" else -1.0
    for v in verts:
        n = noise.noise(v.co * 9.0 + Vector((seed * 1.7, 0.0, 0.0)))
        n2 = noise.noise(v.co * 31.0 + Vector((0.0, seed * 2.3, 0.0)))
        v.co += no * sgn * jag * (0.75 * n + 0.45 * n2 - 0.25)
    return new_faces


def roughen(bm, fill_mat, depth=0.05, step=0.09, seed=0):
    """Make the flat fills of a finished piece's cuts into fracture surfaces: small irregular
    facets pitted by noise. (A fill poked to its centre shades as a starburst.) Edges are
    visited in mesh order so a seed gives the same mesh every run."""
    def fill_faces():
        return [f for f in bm.faces if f.material_index == fill_mat]

    faces = fill_faces()
    if not faces:
        return
    bmesh.ops.triangulate(bm, faces=faces, quad_method="BEAUTY", ngon_method="BEAUTY")
    for _ in range(4):
        faces = fill_faces()
        inside, seen, longest = set(faces), set(), []
        for f in faces:
            for e in f.edges:
                if e in seen:
                    continue
                seen.add(e)
                if len(e.link_faces) == 2 and all(g in inside for g in e.link_faces) \
                        and e.calc_length() > step:
                    longest.append(e)
        if not longest:
            break
        bmesh.ops.subdivide_edges(bm, edges=longest, cuts=1, use_grid_fill=False)
        big = [f for f in fill_faces() if len(f.verts) > 3]
        if big:
            bmesh.ops.triangulate(bm, faces=big, quad_method="BEAUTY", ngon_method="BEAUTY")
    bm.normal_update()
    off = Vector((seed * 0.37, seed * 1.13, 0.0))
    for v in bm.verts:
        if v.link_faces and all(f.material_index == fill_mat for f in v.link_faces):
            n = 0.7 * noise.noise(v.co * 7.0 + off) + 0.3 * noise.noise(v.co * 23.0 - off)
            v.co -= v.normal * depth * (0.45 + 0.9 * n)


def crumple(bm, amount, freq, seed):
    """Dents and bends: displace every vertex by smooth 3D noise."""
    if amount <= 0:
        return
    off = Vector((seed * 3.1, seed * 1.3, seed * 2.7))
    for v in bm.verts:
        v.co += noise.noise_vector(v.co * freq + off) * amount


def slab(bm, mats, fill_mat, thick, rng, seed, fill=True):
    """Keep only the outer `thick` metres behind the cell's largest face from the model (its
    weathered skin, with the moss and stains on it): a wall or deck fragment, not a solid block."""
    acc = {}
    for f in bm.faces:
        if f.material_index == fill_mat:
            continue
        n = f.normal
        ax = max(range(3), key=lambda i: abs(n[i]))
        key = (ax, n[ax] > 0)
        acc[key] = acc.get(key, 0.0) + f.calc_area()
    if not acc:
        return
    ax, positive = max(acc, key=acc.get)
    n = Vector((0.0, 0.0, 0.0))
    n[ax] = 1.0 if positive else -1.0
    dots = [v.co.dot(n) for v in bm.verts]
    top, depth = max(dots), max(dots) - min(dots)
    if depth > thick * 1.4:
        cut(bm, n * (top - thick), n, mats, keep="above", fill=fill, fill_mat=fill_mat, jag=0.03,
            rng=rng, seed=seed)


def _seeds(bm, n, rng, axis_only=False):
    verts = bm.verts[:]
    if not verts:
        return []
    if axis_only:          # lines: seeds spread along the longest axis cut across it
        lo, hi = _bounds(verts)
        size = hi - lo
        ax = max(range(3), key=lambda i: size[i])
        pts = []
        for i in range(n):
            t = (i + 0.5 + 0.35 * (rng.random() - 0.5)) / n
            v = rng.choice(verts).co.copy()
            v[ax] = lo[ax] + t * size[ax]
            pts.append(v)
        return pts
    return [rng.choice(verts).co.copy() + Vector([rng.uniform(-0.05, 0.05) for _ in range(3)])
            for _ in range(n)]


def voronoi(bm, seeds, mats, *, fill, fill_mat, jag, rng, seed):
    """Split bm into one bmesh per Voronoi cell of seeds (empty cells dropped)."""
    if len(seeds) < 2:
        return [bm.copy()]
    out = []
    for i, s in enumerate(seeds):
        cell = bm.copy()
        for j, t in enumerate(seeds):
            if i == j or (t - s).length < 1e-4:
                continue
            cut(cell, (s + t) / 2, t - s, mats, keep="below", fill=fill, fill_mat=fill_mat, jag=jag,
                rng=rng, seed=seed + 17 * i + j)
            if not cell.faces:
                break
        if cell.faces:
            out.append(cell)
        else:
            cell.free()
    return out


def break_chunk(ch, s, rng, idx, fill_mat):
    """[(bmesh, role)] where role is 'stump' (stays) or 'loose' (falls)."""
    bm, mats = ch.bm, ch.mats
    if not bm.verts:
        return []
    lo, hi = _bounds(bm.verts)
    size = hi - lo
    vol = max(size.x, 0.05) * max(size.y, 0.05) * max(size.z, 0.05)
    out = []
    seed = s["seed"] * 101 + idx
    if ch.cls == "masonry":
        body = bm
        if lo.z < 0.05 and size.z > 0.25:
            h = min(s["stump"] * rng.uniform(0.6, 1.3), 0.6 * size.z)
            tilt = Euler_like(rng, math.radians(14))
            co = Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z + h))
            stump = bm.copy()
            cut(stump, co, tilt, mats, keep="below", fill=True, fill_mat=fill_mat, jag=0.05, rng=rng, seed=seed)
            body = bm.copy()
            cut(body, co, tilt, mats, keep="above", fill=True, fill_mat=fill_mat, jag=0.05, rng=rng, seed=seed)
            if stump.faces:
                out.append((stump, "stump"))
            vol *= max(0.0, 1.0 - h / size.z)
        n = max(1, min(9, round(s["pieces"] * vol / 0.45)))
        cells = voronoi(body, _seeds(body, n, rng), mats, fill=True, fill_mat=fill_mat, jag=0.045,
                        rng=rng, seed=seed)
        # Kit masonry is solid; a real structure is mostly hollow and its walls crumble.
        # Keep the bigger blocks (they read as slabs), let a share of the rest go to rubble.
        cells.sort(key=lambda c: -len(c.verts))
        keep = max(1, round(len(cells) * (1.0 - float(s["crumble"]))))
        for i, cell in enumerate(cells):
            if i < keep:
                slab(cell, mats, fill_mat, rng.uniform(0.14, 0.3), rng, seed + 7 * i)
                if cell.faces:
                    out.append((cell, "loose"))
                    continue
            cell.free()
        if body is not bm:
            body.free()
    elif ch.cls == "shell":
        # sheet housings tear into panels; each keeps a bent lip of the panels beside it
        n = max(2, min(6, round(s["pieces"] * vol / 0.8)))
        for i, cell in enumerate(voronoi(bm, _seeds(bm, n, rng), mats, fill=False, fill_mat=fill_mat,
                                          jag=0.035, rng=rng, seed=seed)):
            slab(cell, mats, fill_mat, rng.uniform(0.1, 0.22), rng, seed + 5 * i, fill=False)
            if cell.faces:
                crumple(cell, 0.035, 2.2, seed + i)
                out.append((cell, "loose"))
            else:
                cell.free()
    elif ch.cls == "vessel":
        # round vessels break across their length and stay recognisable, dented and crushed
        n = 2 if vol > 0.4 * s["pieces"] else 1
        for i, cell in enumerate(voronoi(bm, _seeds(bm, n, rng, axis_only=True), mats, fill=False,
                                          fill_mat=fill_mat, jag=0.04, rng=rng, seed=seed)):
            crumple(cell, 0.05, 1.6, seed + i)
            out.append((cell, "crushed"))
    elif ch.cls == "line":
        length = max(size)
        n = max(1, min(6, round(s["pieces"] * length / 0.8)))
        for cell in voronoi(bm, _seeds(bm, n, rng, axis_only=True), mats, fill=False, fill_mat=fill_mat,
                            jag=0.03, rng=rng, seed=seed):
            crumple(cell, 0.045, 1.1, seed)
            out.append((cell, "loose"))
    else:                                              # piece
        n = 2 if vol > 1.2 else 1
        for cell in voronoi(bm, _seeds(bm, n, rng), mats, fill=False, fill_mat=fill_mat, jag=0.03,
                            rng=rng, seed=seed):
            crumple(cell, 0.02, 2.5, seed)
            out.append((cell, "loose"))
    bm.free()
    return out


def Euler_like(rng, max_angle):
    """A unit vector within max_angle of straight up."""
    a = rng.uniform(0, 2 * math.pi)
    t = rng.uniform(0, max_angle)
    return Vector((math.sin(t) * math.cos(a), math.sin(t) * math.sin(a), math.cos(t)))


# --------------------------------------------------------------------------------------------
# Objects
# --------------------------------------------------------------------------------------------
def _burn_leaves(bm, mats, share, rng):
    """Burn away a share of the leaf islands (whole leaves, not single triangles)."""
    if share <= 0:
        return
    leafy = {i for i, m in enumerate(mats) if role_of(m) == "foliage"}
    faces = [f for f in bm.faces if f.material_index in leafy]
    todo = set(faces)
    gone = []
    for f0 in faces:            # in mesh order: a set pops by address, and the seed would not hold
        if f0 not in todo:
            continue
        todo.discard(f0)
        island, stack = [f0], [f0]
        while stack:
            f = stack.pop()
            for e in f.edges:
                for g in e.link_faces:
                    if g in todo:
                        todo.discard(g)
                        island.append(g)
                        stack.append(g)
        if rng.random() < share:
            gone += island
    if gone:
        bmesh.ops.delete(bm, geom=gone, context="FACES")
        loose = [v for v in bm.verts if not v.link_faces]
        if loose:
            bmesh.ops.delete(bm, geom=loose, context="VERTS")


def to_object(bm, mats, name, coll):
    """Mesh object with its origin at the centroid of bm."""
    c = sum((v.co for v in bm.verts), Vector()) / max(1, len(bm.verts))
    bmesh.ops.translate(bm, vec=-c, verts=bm.verts[:])
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    for p in me.polygons:
        p.use_smooth = False
    obj = bpy.data.objects.new(name, me)
    obj.matrix_world = Matrix.Translation(c)
    coll.objects.link(obj)
    return obj


def hull_proxy(obj, mats, coll, max_verts=1500, rng=None):
    """Convex hull of the solid (non-foliage) vertices: the collision shape of a piece."""
    me = obj.data
    solid = {i for i, m in enumerate(mats) if role_of(m) not in ("foliage", "water")}
    pts = {me.vertices[v].co.copy().freeze() for p in me.polygons if p.material_index in solid
           for v in p.vertices}
    if len(pts) < 4:
        pts = {v.co.copy().freeze() for v in me.vertices}
    pts = list(pts)
    if len(pts) > max_verts:
        pts = rng.sample(pts, max_verts)
    bm = bmesh.new()
    for p in pts:
        bm.verts.new(p)
    try:
        bmesh.ops.convex_hull(bm, input=bm.verts[:])
    except RuntimeError:
        pass
    loose = [v for v in bm.verts if not v.link_faces]
    if loose:
        bmesh.ops.delete(bm, geom=loose, context="VERTS")
    hme = bpy.data.meshes.new(obj.name + "/hull")
    bm.to_mesh(hme)
    vol = abs(bm.calc_volume()) if bm.faces else 0.0
    bm.free()
    proxy = bpy.data.objects.new(obj.name + "/hull", hme)
    proxy.matrix_world = obj.matrix_world.copy()
    proxy.hide_render = True
    coll.objects.link(proxy)
    return proxy, vol


# --------------------------------------------------------------------------------------------
# Collapse (rigid bodies)
# --------------------------------------------------------------------------------------------
def _aabb(obj):
    """World box from the mesh itself: bound_box stays empty until the depsgraph evaluates a
    new object, and proxies are only a few hundred hull vertices."""
    mw = obj.matrix_world
    pts = [mw @ v.co for v in obj.data.vertices] or [mw.translation.copy()]
    return (Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))),
            Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))))


ROUNDNESS = 3.0     # heap outline: |u|^p + |v|^p <= 1 over the limits, a rounded square


def _outline(x, y, limits, pad=0.0, pad_y=None):
    """Superellipse measure of points against the heap outline (<= 1 inside)."""
    cx, cy = (limits[0] + limits[2]) / 2, (limits[1] + limits[3]) / 2
    ax = (limits[2] - limits[0]) / 2 + pad
    ay = (limits[3] - limits[1]) / 2 + (pad if pad_y is None else pad_y)
    return abs((x - cx) / ax) ** ROUNDNESS + abs((y - cy) / ay) ** ROUNDNESS


def _pull_inside(obj, limits):
    """Shift toward the heap centre that brings all of obj inside the rounded outline (or as
    far in as it goes when it is wider): vanilla heaps are rounded, a box clamp leaves walls."""
    import numpy as np
    me = obj.data
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    mw = np.array(obj.matrix_world)
    xy = co @ mw[:2, :3].T + mw[:2, 3]
    centre = np.array([(limits[0] + limits[2]) / 2, (limits[1] + limits[3]) / 2])
    to_c = centre - np.array(obj.matrix_world.translation.xy)

    def worst(t):
        q = xy + t * to_c
        return float(np.max(_outline(q[:, 0], q[:, 1], limits))) if len(q) else 0.0

    if worst(0.0) <= 1.0:
        return (0.0, 0.0, 0.0)
    lo, hi = 0.0, 1.0
    if worst(1.0) > 1.0:
        lo = 1.0
    else:
        for _ in range(10):
            mid = (lo + hi) / 2
            lo, hi = (lo, mid) if worst(mid) <= 1.0 else (mid, hi)
        lo = hi
    return (float(to_c[0] * lo), float(to_c[1] * lo), 0.0)


def _overlap_xy(a, b, pad=0.0):
    return a[0].x - pad < b[1].x and b[0].x - pad < a[1].x and a[0].y - pad < b[1].y and b[0].y - pad < a[1].y


class Heap:
    """The pieces placed so far, as convex hulls in world space. drop() lowers a new piece
    straight down until it touches the ground or a placed hull: rays down from its vertices
    onto the hulls below, and rays up from their vertices onto it. Starting every piece at
    rest keeps Bullet's job to settling (tipping onto its supports), not catching falls."""

    def __init__(self):
        self.items = []         # (lo, hi, bvh, world verts)

    @staticmethod
    def _hull(obj):
        from mathutils.bvhtree import BVHTree
        mw = obj.matrix_world
        verts = [mw @ v.co for v in obj.data.vertices]
        polys = [tuple(p.vertices) for p in obj.data.polygons]
        return verts, BVHTree.FromPolygons(verts, polys) if polys else None

    def add(self, obj):
        verts, bvh = self._hull(obj)
        lo, hi = _aabb(obj)
        self.items.append((lo, hi, bvh, verts))

    def _rest(self, obj):
        """Lower obj onto the ground or the hulls under it; return its new bottom height."""
        lo, hi = _aabb(obj)
        under = [it for it in self.items if _overlap_xy((lo, hi), (it[0], it[1]), 0.01)]
        start = max([0.0] + [it[1].z for it in under]) + 0.02
        obj.matrix_world = Matrix.Translation((0, 0, start - lo.z)) @ obj.matrix_world
        verts, bvh = self._hull(obj)
        lo, hi = _aabb(obj)
        gap = lo.z                                    # to the ground
        down, up = Vector((0, 0, -1)), Vector((0, 0, 1))
        for ilo, ihi, ibvh, iverts in under:
            if ibvh is not None:
                for v in verts:
                    hit = ibvh.ray_cast(v, down, gap + 1e-3)
                    if hit[0] is not None:
                        gap = min(gap, hit[3])
            if bvh is not None:
                for w in iverts:
                    if lo.x <= w.x <= hi.x and lo.y <= w.y <= hi.y:
                        hit = bvh.ray_cast(w, up, gap + 1e-3)
                        if hit[0] is not None:
                            gap = min(gap, hit[3])
        drop = max(0.0, gap - 0.004)
        obj.matrix_world = Matrix.Translation((0, 0, -drop)) @ obj.matrix_world
        return lo.z - drop

    def drop(self, obj, rng=None, tries=1, radius=0.0, limits=None):
        """Rest obj in the lowest of `tries` spots within `radius` of where it is (the first
        spot is where it is): debris slides off high points into the hollows around them."""
        base = obj.matrix_world.copy()
        best = None
        for k in range(max(1, tries)):
            m = base.copy()
            if k:
                a, r = rng.uniform(0, 2 * math.pi), radius * math.sqrt(rng.random())
                m = Matrix.Translation((r * math.cos(a), r * math.sin(a), 0.0)) @ m
            obj.matrix_world = m
            if limits:                  # keep the whole piece inside, not just its centre
                m = Matrix.Translation(_pull_inside(obj, limits)) @ m
                obj.matrix_world = m
            z = self._rest(obj)
            shift = (obj.matrix_world.translation.xy - base.translation.xy).length
            score = z + 0.25 * shift
            if best is None or score < best[0]:
                best = (score, obj.matrix_world.copy())
        obj.matrix_world = best[1]
        self.add(obj)


def simulate(scene, bodies, passives, frames, coll):
    """Drop `bodies` onto the ground and `passives` with Bullet; leave them where they rest.
    frames 0 skips the physics: the heap as placed (for inspection)."""
    if not bodies or frames <= 0:
        for o, _ in bodies + passives:
            for k in list(o.children):
                kmw = k.matrix_world.copy()
                k.parent = None
                k.matrix_world = kmw
            me = o.data
            bpy.data.objects.remove(o)
            bpy.data.meshes.remove(me)
        return 0.0
    # Bullet centres a BOX shape on the object's origin: centre the mesh, lower the object.
    ground_me = bpy.data.meshes.new("FA_WreckGround")
    ground_me.from_pydata([(x, y, z) for z in (-1.0, 1.0) for y in (-40.0, 40.0) for x in (-40.0, 40.0)], [],
                          [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
    ground = bpy.data.objects.new("FA_WreckGround", ground_me)
    ground.matrix_world = Matrix.Translation((0.0, 0.0, -1.0))         # top face at z = 0
    ground.hide_render = True
    coll.objects.link(ground)
    view_layer = bpy.context.view_layer
    created_world = scene.rigidbody_world is None
    if created_world:
        with bpy.context.temp_override(scene=scene):
            bpy.ops.rigidbody.world_add()
    world = scene.rigidbody_world
    world.enabled = True
    if world.collection is None:
        world.collection = bpy.data.collections.new("FA_WreckBodies")
    world.substeps_per_frame = 12
    world.solver_iterations = 24

    world.time_scale = scene.render.fps / 60.0     # Bullet steps 1/fps per frame, fps_base aside
    world.point_cache.frame_start = 1
    world.point_cache.frame_end = frames + 1
    frame_end0 = scene.frame_end
    scene.frame_end = max(scene.frame_end, frames + 1)

    def add(objs, kind):
        for o in objs:
            view_layer.objects.active = o
            with bpy.context.temp_override(object=o, active_object=o, selected_objects=[o],
                                           selected_editable_objects=[o]):
                bpy.ops.rigidbody.object_add(type=kind)

    add([ground] + [p for p, _ in passives], "PASSIVE")
    add([p for p, _ in bodies], "ACTIVE")
    for o, cls in passives + [(ground, "masonry")]:
        rb = o.rigid_body
        rb.collision_shape = "CONVEX_HULL" if o is not ground else "BOX"
        rb.friction, rb.restitution = 1.0, 0.0
        rb.use_margin, rb.collision_margin = True, 0.002
    for o, (cls, vol) in bodies:
        rb = o.rigid_body
        rb.collision_shape = "CONVEX_HULL"
        rb.mass = min(400.0, max(5.0, vol * DENSITY.get(cls, 1.0) * 1000.0))
        rb.friction, rb.restitution = 1.0, 0.0
        # round things (tanks, pipes, wheels) would roll off the heap: damp their spin harder
        rb.linear_damping, rb.angular_damping = 0.85, ROLL_DAMPING.get(cls, 0.75)
        rb.use_margin, rb.collision_margin = True, 0.002
        rb.use_deactivation = True
    start = {o.name: o.matrix_world.translation.copy() for o, _ in bodies}
    last = {}
    for f in range(1, frames + 2):
        scene.frame_set(f)
        if f == frames - 9:
            last = {o.name: o.matrix_world.translation.copy() for o, _ in bodies}
    final = {o.name: o.matrix_world.copy() for o, _ in bodies}
    settle = max(((final[n].translation - last[n]).length for n in last), default=0.0)
    fall = max(((final[n].translation - start[n]).length for n in start), default=0.0)
    # Freeze the result before the rig sets the frame back (which would rewind the sim). The sim
    # writes the bodies' matrices back, not their children's: compose those by hand.
    for o, _ in bodies + passives:
        mw = final.get(o.name, o.matrix_world.copy())
        for k in list(o.children):
            kmw = mw @ k.matrix_parent_inverse @ k.matrix_basis
            k.parent = None
            k.matrix_world = kmw
    with bpy.context.temp_override(scene=scene):
        bpy.ops.rigidbody.world_remove()
    scene.frame_end = frame_end0
    for o in [ground] + [p for p, _ in bodies] + [p for p, _ in passives]:
        me = o.data
        bpy.data.objects.remove(o)
        if me.users == 0:
            bpy.data.meshes.remove(me)
    log(f"settled {len(bodies)} pieces on {len(passives)} stumps in {frames} frames: "
        f"largest fall {fall:.2f} m, last 10 frames moved {settle * 1000:.1f} mm")
    return settle


def lay(obj, rng, tilt, fill_mat=None, skin_up=0.7):
    """Turn obj (about its origin) to lie on its broad side, as fallen debris comes to rest:
    its thinnest principal axis upright, the face from the model (not the break) up with
    probability skin_up, then a random heading and up to `tilt` radians of lean."""
    import numpy as np
    me = obj.data
    mw = obj.matrix_world
    pts = np.array([tuple(mw @ v.co) for v in me.vertices]) if len(me.vertices) else np.zeros((1, 3))
    c = pts.mean(axis=0)
    w, vecs = np.linalg.eigh(np.cov((pts - c).T) + np.eye(3) * 1e-9)
    thin = Vector(vecs[:, 0])
    rot = thin.rotation_difference(Vector((0, 0, 1))).to_matrix().to_4x4()
    skin = Vector()
    for poly in me.polygons:
        if fill_mat is None or poly.material_index != fill_mat:
            skin += (mw.to_3x3() @ poly.normal) * poly.area
    if (rot.to_3x3() @ skin).z < 0 and rng.random() < skin_up:
        rot = Matrix.Rotation(math.pi, 4, "X") @ rot
    rot = Matrix.Rotation(rng.uniform(-math.pi, math.pi), 4, "Z") @ rot
    a = rng.uniform(0, 2 * math.pi)
    axis = Vector((math.cos(a), math.sin(a), 0.0))
    rot = Matrix.Rotation(rng.uniform(0.0, tilt), 4, axis) @ rot
    loc = mw.translation.copy()
    obj.matrix_world = Matrix.Translation(loc) @ rot @ Matrix.Translation(-loc) @ mw


# --------------------------------------------------------------------------------------------
# Rubble
# --------------------------------------------------------------------------------------------
def chip(rng, r, plate=False):
    bm = bmesh.new()
    if plate:
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=(r * 2.4, r * 1.5, 0.012), verts=bm.verts[:])
        bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=3, use_grid_fill=True)
        crumple(bm, r * 0.35, 4.0, rng.randint(0, 999))
    else:
        ico = bmesh.new()
        bmesh.ops.create_icosphere(ico, subdivisions=1, radius=r)
        sx, sy, sz = rng.uniform(0.7, 1.4), rng.uniform(0.6, 1.2), rng.uniform(0.35, 0.8)
        for v in ico.verts:
            bm.verts.new(Vector((v.co.x * sx, v.co.y * sy, v.co.z * sz)) * rng.uniform(0.78, 1.15))
        ico.free()
        bmesh.ops.convex_hull(bm, input=bm.verts[:])
        loose = [v for v in bm.verts if not v.link_faces]
        if loose:
            bmesh.ops.delete(bm, geom=loose, context="VERTS")
    return bm


# --------------------------------------------------------------------------------------------
# Materials
# --------------------------------------------------------------------------------------------
class _Graph:
    def __init__(self, nt, x0, y0):
        self.nt, self.x, self.y = nt, x0, y0

    def node(self, kind, **inputs):
        n = self.nt.nodes.new(kind)
        n.location = (self.x, self.y)
        self.y -= 180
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

    def ramp(self, src, lo, hi):
        n = self.node("ShaderNodeMapRange")
        n.clamp = True
        n.interpolation_type = "SMOOTHSTEP"
        self.nt.links.new(src, n.inputs["Value"])
        n.inputs["From Min"].default_value, n.inputs["From Max"].default_value = lo, hi
        return n.outputs["Result"]

    def bsdf(self, rgb, rough, **kw):
        n = self.node("ShaderNodeBsdfPrincipled", Roughness=rough, **kw)
        n.inputs["Base Color"].default_value = (*rgb, 1)
        return n.outputs[0]

    def mix(self, fac, a, b):
        n = self.node("ShaderNodeMixShader")
        if isinstance(fac, bpy.types.NodeSocket):
            self.nt.links.new(fac, n.inputs["Fac"])
        else:
            n.inputs["Fac"].default_value = fac
        if a is not None:
            self.nt.links.new(a, n.inputs[1])
        self.nt.links.new(b, n.inputs[2])
        return n.outputs[0]


def _output_node(nt):
    outs = [n for n in nt.nodes if n.bl_idname == "ShaderNodeOutputMaterial"]
    for n in outs:
        if n.is_active_output:
            return n
    return outs[0] if outs else None


def scorch_material(mat, role, s):
    """Layer soot, ash and rust (or char, on foliage) over a material's own surface."""
    if mat is None or role == "skip" or mat.get("fa_wreck_scorched"):
        return
    mat.use_nodes = True
    nt = mat.node_tree
    out = _output_node(nt)
    if out is None:
        return
    surf = out.inputs["Surface"]
    orig = surf.links[0].from_socket if surf.is_linked else None
    g = _Graph(nt, out.location.x - 1500, out.location.y - 900)
    geo = g.node("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    big = g.node("ShaderNodeTexNoise", Vector=pos, Scale=1.6, Detail=3.0, Roughness=0.6)
    fine = g.node("ShaderNodeTexNoise", Vector=pos, Scale=13.0, Detail=2.0, Roughness=0.7)
    field = g.math("ADD", g.math("MULTIPLY", big.outputs["Fac"], 0.7), g.math("MULTIPLY", fine.outputs["Fac"], 0.3))
    k = float(s["scorch"])
    if role == "foliage":
        c = float(s["char"])
        burnt = g.mix(g.ramp(fine.outputs["Fac"], 0.35, 0.65), g.bsdf(CHAR_RGB, 0.9), g.bsdf(DRY_RGB, 0.85))
        look = g.mix(min(1.0, 0.55 + 0.45 * c), orig, burnt)
    else:
        sep = g.node("ShaderNodeSeparateXYZ", Vector=geo.outputs["Normal"])
        up = g.ramp(sep.outputs["Z"], 0.35, 0.9)
        # Soot as a soft gradient over the whole piece: a hard threshold on the noise reads as
        # camouflage blotches. Masonry takes more: pale concrete outshines vanilla wreckage.
        # Metal keeps more of its own surface, so its worn edges still catch the light as
        # vanilla wreckage does.
        base = (0.65 if role == "masonry" else 0.2) * k
        top_up = (0.55 if role == "masonry" else 0.45) * k
        soot = g.math("ADD", base, g.math("MULTIPLY", g.ramp(field, 0.3, 0.75), min(1.0 - base, top_up)))
        look = orig
        if role == "metal":
            rust = g.math("MULTIPLY", g.ramp(fine.outputs["Fac"], 0.56 - 0.12 * k, 0.66 - 0.12 * k), 0.8 * k)
            look = g.mix(rust, look, g.bsdf(RUST_RGB, 0.85))
        elif mat.get("fa_wreck_break"):
            pass
        look = g.mix(soot, look, g.bsdf(SOOT_RGB, 0.92))
        ash = g.math("MULTIPLY", g.math("MULTIPLY", up, g.ramp(big.outputs["Fac"], 0.3, 0.7)),
                     (0.65 if role == "masonry" else 0.45) * k)
        look = g.mix(ash, look, g.bsdf(ASH_RGB, 1.0))
    for link in list(surf.links):
        nt.links.remove(link)
    nt.links.new(look, surf)
    mat["fa_wreck_scorched"] = True


def break_material():
    mat = bpy.data.materials.get("FA_WreckBreak") or bpy.data.materials.new("FA_WreckBreak")
    mat[KEY] = "masonry"
    mat["fa_wreck_break"] = True
    mat.use_nodes = True
    nt = mat.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    g = _Graph(nt, -900, 300)
    geo = g.node("ShaderNodeNewGeometry")
    grit = g.node("ShaderNodeTexNoise", Vector=geo.outputs["Position"], Scale=40.0, Detail=4.0, Roughness=0.8)
    tone = g.node("ShaderNodeMapRange", Value=grit.outputs["Fac"])
    bump = g.node("ShaderNodeBump", Strength=0.6, Distance=0.02, Height=grit.outputs["Fac"])
    b = g.node("ShaderNodeBsdfPrincipled", Roughness=0.97, Normal=bump.outputs["Normal"])
    mix = g.node("ShaderNodeMix")
    mix.data_type = "RGBA"
    ins = {sk.identifier: sk for sk in mix.inputs}
    nt.links.new(tone.outputs["Result"], ins["Factor_Float"])
    ins["A_Color"].default_value = (*[c * 0.7 for c in BREAK_RGB], 1)
    ins["B_Color"].default_value = (*BREAK_RGB, 1)
    nt.links.new(next(sk for sk in mix.outputs if sk.identifier == "Result_Color"), b.inputs["Base Color"])
    nt.links.new(b.outputs[0], out.inputs["Surface"])
    return mat


def decal(name, coll, center, size, build):
    """A flat, partly transparent mark lying on the ground (no shadow, no collision)."""
    me = bpy.data.meshes.new(name)
    me.from_pydata([(-0.5, -0.5, 0), (0.5, -0.5, 0), (0.5, 0.5, 0), (-0.5, 0.5, 0)], [], [(0, 1, 2, 3)])
    mat = bpy.data.materials.new(name)
    mat[KEY] = "skip"
    mat.use_nodes = True
    nt = mat.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    g = _Graph(nt, -1200, 300)
    tex = g.node("ShaderNodeTexCoord")
    alpha, shader = build(g, tex.outputs["Object"])
    clear = g.node("ShaderNodeBsdfTransparent")
    nt.links.new(g.mix(alpha, clear.outputs[0], shader), out.inputs["Surface"])
    me.materials.append(mat)
    obj = bpy.data.objects.new(name, me)
    obj.matrix_world = Matrix.Translation((center[0], center[1], 0.002)) @ Matrix.Diagonal(
        (size[0], size[1], 1.0, 1.0))
    obj.visible_shadow = False
    coll.objects.link(obj)
    return obj


def blast_mark(g, co, strength, seed):
    """A soft dark halo around the heap with faint radial streaks. Vanilla remnants keep it
    subtle: it should read as soot and contact shadow, not a starburst."""
    sep = g.node("ShaderNodeSeparateXYZ", Vector=co)
    ang = g.math("ARCTAN2", sep.outputs["Y"], sep.outputs["X"], clamp=False)
    r = g.node("ShaderNodeVectorMath", Vector=co)
    r.operation = "LENGTH"
    rr = r.outputs["Value"]
    cos = g.math("COSINE", ang, clamp=False)
    sin = g.math("SINE", ang, clamp=False)
    comb = g.node("ShaderNodeCombineXYZ", X=g.math("MULTIPLY", cos, 1.8, clamp=False),
                  Y=g.math("MULTIPLY", sin, 1.8, clamp=False),
                  Z=g.math("ADD", g.math("MULTIPLY", rr, 0.9, clamp=False), float(seed % 97), clamp=False))
    streak = g.node("ShaderNodeTexNoise", Vector=comb.outputs["Vector"], Scale=2.2, Detail=2.0, Roughness=0.55)
    rays = g.math("ADD", 0.6, g.math("MULTIPLY", g.ramp(streak.outputs["Fac"], 0.4, 0.62), 0.4))
    fade = g.math("SUBTRACT", 1.0, g.ramp(rr, 0.3, 0.5))        # object space: 0.5 = plane edge
    core = g.math("SUBTRACT", 1.0, g.ramp(rr, 0.2, 0.34))
    a = g.math("MAXIMUM", g.math("MULTIPLY", rays, fade), g.math("MULTIPLY", core, 0.85))
    alpha = g.math("MULTIPLY", a, strength)
    soot = g.node("ShaderNodeEmission", Strength=1.0)
    soot.inputs["Color"].default_value = (*BLAST_RGB, 1)
    return alpha, soot.outputs[0]


def stain_mark(g, co, strength, seed):
    """An irregular wet patch with a soft rim, a little glossy."""
    r = g.node("ShaderNodeVectorMath", Vector=co)
    r.operation = "LENGTH"
    warp = g.node("ShaderNodeTexNoise", Scale=4.0, Detail=3.0, Roughness=0.6)
    warp.noise_dimensions = "4D"
    g.nt.links.new(co, warp.inputs["Vector"])
    warp.inputs["W"].default_value = float(seed % 89)
    field = g.math("ADD", r.outputs["Value"], g.math("MULTIPLY", warp.outputs["Fac"], 0.32, clamp=False), clamp=False)
    alpha = g.math("MULTIPLY", g.math("SUBTRACT", 1.0, g.ramp(field, 0.34, 0.52)), 0.85 * strength)
    return alpha, g.bsdf(MUD_RGB, 0.32)


# --------------------------------------------------------------------------------------------
# Driver
# --------------------------------------------------------------------------------------------
def _exclude(names):
    """Leave the source collections out of the view layer: the physics run never evaluates
    the original model (its plants and water keep animating) and the render never sees it."""
    def walk(lc):
        if lc.collection.name in names:
            lc.exclude = True
        for c in lc.children:
            walk(c)
    walk(bpy.context.view_layer.layer_collection)


def wreck(scene, cfg):
    """Turn the scene's model into its wreck in the Wreck collection. cfg: the render config;
    cfg['remnants'] holds the settings, the footprint [x0, y0, x1, y1] in model metres and
    depth_scale (metres per tile north-south: sqrt 2 with `layout: tiles`)."""
    rcfg = cfg.get("remnants") or {}
    s = settings_from(rcfg)
    rng = random.Random(int(s["seed"]))
    noise.seed_set(int(s["seed"]))
    W, D = cfg["tiles"]
    x0, y0, x1, y1 = rcfg.get("footprint") or [-W / 2, -D / 2, W / 2, D / 2]
    depth_scale = float(rcfg.get("depth_scale", 1.0))
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    frame = (cfg.get("frames") or [scene.frame_start])[0]
    scene.frame_set(int(frame))
    coll = bpy.data.collections.get(COLLECTION) or bpy.data.collections.new(COLLECTION)
    if coll.name not in scene.collection.children:
        scene.collection.children.link(coll)
    sources = rcfg.get("collections") or ["Static", "Moving", "Ambient", "Pools", "Working"]
    chunks = gather(scene, sources, cfg.get("pivot", "FA_Pivot"))
    _exclude(set(sources))
    fill = break_material()

    # where water stood (for the stains), before it goes
    wet = []
    for ch in chunks.values():
        ch.join()
        wmats = {i for i, m in enumerate(ch.mats) if role_of(m) == "water"
                 and not (m and m.name.startswith(("FA_Mist", "FA_Aerosol", "FA_Steam", "FA_Holdout")))}
        wverts = [v for f in ch.bm.faces if f.material_index in wmats for v in f.verts]
        if len(wverts) > 8:
            wet.append(_bounds(wverts))
    stripped = 0
    for ch in chunks.values():
        stripped += strip_water(ch.bm, ch.mats)
        if ch.cls is None:
            ch.cls = guess_class(ch.bm, ch.mats)
        if ch.cls == "attached":                         # mount missing: fall as a piece
            ch.cls = "piece"
        _burn_leaves(ch.bm, ch.mats, 0.5 * float(s["char"]), rng)
        if fill not in ch.mats:
            ch.mats.append(fill)
    top = max((v.co.z for ch in chunks.values() for v in ch.bm.verts), default=1.0)

    blast = Vector((cx + rng.uniform(-0.12, 0.12) * (x1 - x0), cy + rng.uniform(-0.12, 0.12) * (y1 - y0), 0.0))
    pad_x, pad_y = float(s["spread"]), float(s["spread"]) * depth_scale
    lim = (x0 - pad_x, y0 - pad_y, x1 + pad_x, y1 + pad_y)
    clamp_x = lambda x: max(lim[0], min(lim[2], x))
    clamp_y = lambda y: max(lim[1], min(lim[3], y))
    pieces, stumps = [], []
    for idx, (name, ch) in enumerate(sorted(chunks.items())):
        if ch.cls == "remove" or not ch.bm.faces:
            ch.bm.free()
            continue
        for k, (bm, role) in enumerate(break_chunk(ch, s, rng, idx, ch.mats.index(fill))):
            if len(bm.verts) < 4:
                bm.free()
                continue
            lo, hi = _bounds(bm.verts)
            if max(hi - lo) < 0.03:
                bm.free()
                continue
            roughen(bm, ch.mats.index(fill), depth=0.05 if ch.cls == "masonry" else 0.02, seed=idx * 31 + k)
            obj = to_object(bm, ch.mats, f"{name}/{k}", coll)
            obj[KEY] = ch.cls
            if role == "crushed":
                obj["fa_wreck_crushed"] = True
            (stumps if role == "stump" else pieces).append((obj, ch.cls, lo.z))

    def ride(obj, proxy):
        """Parent obj to its collision proxy without moving it."""
        obj.parent = proxy
        obj.matrix_parent_inverse = proxy.matrix_world.inverted()
        obj.matrix_world = proxy.matrix_world.copy()

    # Collapse: low pieces land first; each starts over where it was, pushed out and tipped.
    pieces.sort(key=lambda p: p[2])
    heap, passives, bodies = Heap(), [], []
    for obj, cls, _ in stumps:
        proxy, _ = hull_proxy(obj, list(obj.data.materials), coll, rng=rng)
        ride(obj, proxy)
        passives.append((proxy, cls))
        heap.add(proxy)
    lean = {"masonry": 12, "shell": 30, "vessel": 10, "line": 18, "piece": 25}   # degrees of lean
    for obj, cls, z0 in pieces:
        c = obj.matrix_world.translation.copy()
        away = Vector((c.x - blast.x, c.y - blast.y, 0.0))
        if away.length < 1e-3:
            away = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), 0.0))
        away.normalize()
        lift = max(0.0, min(1.0, c.z / max(top, 0.5)))
        d = max(0.1, 0.3 + float(s["spread"])) * (lift ** 0.7) * rng.uniform(0.35, 1.0) + rng.uniform(0.0, 0.1)
        tx, ty = clamp_x(c.x + away.x * d), clamp_y(c.y + away.y * d * depth_scale)
        obj.matrix_world = Matrix.Translation((tx - c.x, ty - c.y, 0.0)) @ obj.matrix_world
        mats_ = list(obj.data.materials)
        lay(obj, rng, math.radians(lean[cls]) * float(s["tilt"]),
            mats_.index(fill) if fill in mats_ else None)
        if obj.get("fa_wreck_crushed"):
            mw = obj.matrix_world
            loc = mw.translation
            squash = Matrix.Translation(loc) @ Matrix.Diagonal((1.0, 1.0, rng.uniform(0.45, 0.7), 1.0)) \
                @ Matrix.Translation(-loc)
            obj.data.transform(mw.inverted() @ squash @ mw)
        proxy, vol = hull_proxy(obj, list(obj.data.materials), coll, rng=rng)
        heap.drop(proxy, rng, tries=8, radius=0.7, limits=lim)
        ride(obj, proxy)
        bodies.append((proxy, (cls, vol)))

    # Rubble: chips of the building's own concrete and plate, dropped around the heap.
    masonry = sorted({m for ch in chunks.values() for m in ch.mats if role_of(m) == "masonry" and m is not fill},
                     key=lambda m: m.name)
    metal = sorted({m for ch in chunks.values() for m in ch.mats if m is not None and role_of(m) == "metal"
                    and not m.get("fa_glow")},                     # no chips of lamp lens
                   key=lambda m: m.name)
    n_rubble = int(round(float(s["rubble"]) * W * D * 5.0))
    anchors = [p.matrix_world.translation.copy() for p, _ in bodies] or [Vector((cx, cy, 0))]
    for i in range(n_rubble):
        plate = bool(metal) and (rng.random() < 0.3 or not masonry)
        if not plate and not masonry:
            break
        bm = chip(rng, rng.uniform(0.045, 0.14), plate=plate)
        a = rng.choice(anchors)
        loc = (clamp_x(a.x + rng.gauss(0, 0.55)), clamp_y(a.y + rng.gauss(0, 0.55) * depth_scale), 0.0)
        mats = [rng.choice(metal if plate else masonry), fill]
        if not plate and rng.random() < 0.45:
            for f in bm.faces:
                if rng.random() < 0.5:
                    f.material_index = 1
        obj = to_object(bm, mats, f"rubble/{i}", coll)
        rot = Matrix.Rotation(rng.uniform(0, 6.3), 4, "Z") @ Matrix.Rotation(rng.uniform(0, 6.3), 4, "X")
        obj.matrix_world = Matrix.Translation(loc) @ rot
        proxy, vol = hull_proxy(obj, mats, coll, rng=rng)
        heap.drop(proxy, rng, tries=4, radius=0.3, limits=lim)
        ride(obj, proxy)
        bodies.append((proxy, ("rubble", vol)))

    bpy.context.view_layer.update()
    simulate(scene, bodies, passives, int(s["frames"]), coll)

    # Strays that rolled out of the heap leave the sprite: a corpse stays on its own footprint,
    # off its neighbours (vanilla heaps span 0.9-1.0 of it).
    strays, stray_pieces = 0, 0
    for obj in list(coll.objects):
        if obj.type != "MESH":
            continue
        p = obj.matrix_world.translation
        if _outline(p.x, p.y, lim, 0.4, 0.4 * depth_scale) > 1.0:
            stray_pieces += not obj.name.startswith("rubble/")
            me = obj.data
            bpy.data.objects.remove(obj)
            if me.users == 0:
                bpy.data.meshes.remove(me)
            strays += 1

    # Soot, ash, rust and char.
    mats = {sl.material for o in coll.objects for sl in o.material_slots if sl.material}
    for m in sorted(mats, key=lambda m: m.name):
        scorch_material(m, role_of(m), s)

    # Ground marks: the blast mark is centred on the settled heap and reaches past its edge
    # by about a tile, where its streaks show (vanilla remnants); the heap hides the rest.
    meshes = [o for o in coll.objects if o.type == "MESH"]
    if s["blast"] > 0 and meshes:
        boxes = [_aabb(o) for o in meshes]
        hx0, hx1 = min(b[0].x for b in boxes), max(b[1].x for b in boxes)
        hy0, hy1 = min(b[0].y for b in boxes), max(b[1].y for b in boxes)
        # It fades out about a tenth of the footprint past the heap (half a tile on a 5x5, as
        # vanilla's): a fixed reach would swamp a small building's heap.
        reach = max(0.3, min(0.6, 0.1 * max(W, D)))
        size = (hx1 - hx0 + 2 * reach, hy1 - hy0 + 2 * reach * depth_scale)
        decal("Blast", coll, ((hx0 + hx1) / 2, (hy0 + hy1) / 2), size,
              lambda g, co: blast_mark(g, co, float(s["blast"]), int(s["seed"])))
    if s["stains"] > 0:
        for i, (lo, hi) in enumerate(wet):
            w = max(0.6, (hi.x - lo.x) * 1.4)
            dpt = max(0.6 * depth_scale, (hi.y - lo.y) * 1.4)
            decal(f"Stain/{i}", coll, ((lo.x + hi.x) / 2, (lo.y + hi.y) / 2), (w, dpt),
                  lambda g, co, i=i: stain_mark(g, co, float(s["stains"]), int(s["seed"]) + i))

    meshes = [o for o in coll.objects if o.type == "MESH" and not o.name.startswith(("Blast", "Stain"))]
    height = max(((o.matrix_world @ Vector(c)).z for o in meshes for c in o.bound_box), default=0.0)
    stats = {"parts": len(chunks), "stumps": len(stumps), "pieces": len(pieces), "rubble": n_rubble,
             "height": round(height, 3), "strays": strays, "stray_pieces": stray_pieces,
             "water_faces": stripped, "objects": len(meshes)}
    log(f"{stats['parts']} parts -> {stats['stumps']} stumps, {stats['pieces']} pieces, {n_rubble} chips "
        f"({stripped} water faces removed, {strays} strays dropped, {stray_pieces} of them pieces); "
        f"heap {height:.2f} m high")
    return stats
