"""Raw resources in the kit's camera and light: ore pieces, the 8x8 resource sheet, item icons,
plates, molten-metal fluid icons and mining particles.

Wube's method (FFF-179, FFF-297): one master scene whose script randomises each piece's mesh,
displacement, rotation, scale and material, so no two frames repeat. Ore reads as its product, not
as real rock. Icons are arranged from the generated pieces with control over every pixel, which
here is the packer's job (tools/resource_kit.py crops, fits and builds the mipmaps).

Everything is rendered with factorio_rig's 45 degree orthographic camera and west sun, the same
as buildings, so a pile of gold ore lights like the drill standing on it. Units are tiles.
"""
import math
import random

import bmesh
import bpy
from mathutils import Euler, Vector, noise

import factorio_rig as fr

TILT = math.radians(fr.CAM_TILT_DEG)
DEPTH = 1.0 / math.cos(TILT)          # ground tiles north-south per screen tile
STAGES = 8
VARIATIONS = 8
FRAME = 2.0                           # a resource frame is 128 px at scale 0.5: 2 x 2 tiles


def log(*a):
    print("[resource]", *a, flush=True)


def lin(hexstr):
    return (*fr.hex_lin(hexstr), 1.0)


# ------------------------------------------------------------------------------------- nodes
class Nodes:
    """Tiny helper for building Cycles node trees by hand."""

    def __init__(self, mat):
        self.nt = fr.node_tree_of(mat)
        self.nt.nodes.clear()
        self.x = 0

    def new(self, kind, **props):
        n = self.nt.nodes.new(kind)
        for k, v in props.items():
            setattr(n, k, v)
        n.location = (self.x, 0)
        self.x += 180
        return n

    def link(self, a, b):
        self.nt.links.new(a, b)

    def set(self, node, name, value):
        fr.sock(node.inputs, name).default_value = value

    def math(self, op, a, b=None, clamp=False):
        m = self.new("ShaderNodeMath", operation=op, use_clamp=clamp)
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                m.inputs[i].default_value = v
            else:
                self.link(v, m.inputs[i])
        return m.outputs[0]

    def mix(self, fac, a, b, blend="MIX"):
        m = self.new("ShaderNodeMix", data_type="RGBA", blend_type=blend)
        for name, v in (("Factor", fac), ("A", a), ("B", b)):
            s = fr.sock(m.inputs, name)
            if isinstance(v, (int, float)) or (isinstance(v, tuple)):
                s.default_value = v
            else:
                self.link(v, s)
        return fr.sock(m.outputs, "Result")

    def ramp(self, fac, stops):
        r = self.new("ShaderNodeValToRGB")
        els = r.color_ramp.elements
        while len(els) > 1:
            els.remove(els[-1])
        els[0].position, els[0].color = stops[0]
        for pos, col in stops[1:]:
            e = els.new(pos)
            e.color = col
        self.link(fac, r.inputs["Fac"])
        return r.outputs["Color"]

    def noise4(self, vec, w, scale, detail=4.0, rough=0.55):
        n = self.new("ShaderNodeTexNoise", noise_dimensions="4D")
        self.link(vec, n.inputs["Vector"])
        if isinstance(w, (int, float)):
            n.inputs["W"].default_value = w
        else:
            self.link(w, n.inputs["W"])
        n.inputs["Scale"].default_value = scale
        n.inputs["Detail"].default_value = detail
        n.inputs["Roughness"].default_value = rough
        return n.outputs["Fac"]

    def map_range(self, v, a, b, lo=0.0, hi=1.0):
        m = self.new("ShaderNodeMapRange", clamp=True)
        self.link(v, m.inputs["Value"])
        m.inputs["From Min"].default_value = a
        m.inputs["From Max"].default_value = b
        m.inputs["To Min"].default_value = lo
        m.inputs["To Max"].default_value = hi
        return m.outputs["Result"]

    def bsdf(self):
        b = self.new("ShaderNodeBsdfPrincipled")
        out = self.new("ShaderNodeOutputMaterial")
        self.link(b.outputs["BSDF"], out.inputs["Surface"])
        return b

    def feed(self, node, name, v):
        s = fr.sock(node.inputs, name)
        if isinstance(v, (int, float, tuple)):
            s.default_value = v
        else:
            self.link(v, s)


# --------------------------------------------------------------------------------- materials
def ore_material(name, ore):
    """Nugget metal by a per-piece noise ramp, darker in crevices (AO), with patches of raw rock."""
    pal = ore["palette"]
    rough_lo, rough_hi = ore.get("roughness", [0.3, 0.5])
    mat = bpy.data.materials.new(name)
    N = Nodes(mat)
    co = N.new("ShaderNodeTexCoord").outputs["Object"]
    rnd = N.new("ShaderNodeObjectInfo").outputs["Random"]
    w = N.math("MULTIPLY", rnd, 97.0)
    grain = N.noise4(co, w, 2.6, detail=6.0, rough=0.6)
    shade = N.map_range(grain, 0.30, 0.72)
    # each piece a little lighter or deeper than its neighbours
    tone = N.math("ADD", N.math("MULTIPLY", rnd, 0.3), -0.15)
    shade = N.math("ADD", shade, tone, clamp=True)
    metal = N.ramp(shade, [(0.0, lin(pal["deep"])), (0.5, lin(pal["mid"])), (1.0, lin(pal["bright"]))])
    # raw rock patches: a coarse noise thresholded to cover about `matrix_amount` of the surface
    amt = float(ore.get("matrix_amount", 0.0))
    rock_n = N.noise4(co, N.math("ADD", w, 31.0), 1.7, detail=3.0, rough=0.5)
    edge = 0.5 + 0.17 * (1.0 - 2.0 * amt)      # noise Fac sits around 0.5 +- 0.17
    rock = N.map_range(rock_n, edge - 0.02, edge + 0.02) if amt > 0 else 0.0
    if amt <= 0:
        rock = N.math("MULTIPLY", rock_n, 0.0)
    rock_col = N.mix(N.noise4(co, w, 9.0), lin(pal["matrix"]), lin(pal.get("dust_dark", pal["cavity"])))
    rock_col = N.mix(0.35, rock_col, lin(pal["matrix"]))
    base = N.mix(rock, metal, rock_col)
    # crevices: ambient occlusion over a short distance darkens toward the cavity colour
    ao = N.new("ShaderNodeAmbientOcclusion", samples=16, only_local=True)
    ao.inputs["Distance"].default_value = float(ore.get("ao_distance", 0.05))
    cav = N.map_range(ao.outputs["AO"], 0.35, 0.95)
    base = N.mix(cav, lin(pal["cavity"]), base)
    b = N.bsdf()
    N.feed(b, "Base Color", base)
    bump = N.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = float(ore.get("grain", 0.45))
    bump.inputs["Distance"].default_value = 0.02
    N.link(N.noise4(co, w, 11.0, detail=8.0, rough=0.7), bump.inputs["Height"])
    N.link(bump.outputs["Normal"], fr.sock(b.inputs, "Normal"))
    metallic = float(ore.get("metallic", 0.7))
    N.feed(b, "Metallic", N.math("MULTIPLY", N.math("SUBTRACT", 1.0, rock), metallic))
    r_metal = N.math("ADD", rough_lo, N.math("MULTIPLY", N.math("SUBTRACT", 1.0, cav), rough_hi - rough_lo))
    N.feed(b, "Roughness", N.math("ADD", r_metal, N.math("MULTIPLY", rock, 0.85 - rough_lo)))
    return mat


def flat_material(name, hexcol, rough=0.9, metallic=0.0):
    mat = bpy.data.materials.new(name)
    N = Nodes(mat)
    b = N.bsdf()
    N.feed(b, "Base Color", lin(hexcol))
    N.feed(b, "Roughness", rough)
    N.feed(b, "Metallic", metallic)
    return mat


def plate_material(name, plate):
    """Rolled metal: concentric brushing (radial tangent) gives the soft cross-shaped sheen of
    vanilla plates; a faint noise keeps it from looking like chrome."""
    mat = bpy.data.materials.new(name)
    N = Nodes(mat)
    co = N.new("ShaderNodeTexCoord").outputs["Object"]
    n = N.noise4(co, 3.0, 14.0, detail=4.0, rough=0.5)
    col = lin(plate["color"])
    darker = tuple(c * 0.88 for c in col[:3]) + (1.0,)
    base = N.mix(N.map_range(n, 0.3, 0.7), darker, col)
    # radial brushing: noise along (angle, radius) makes streaks running out from the centre
    sep = N.new("ShaderNodeSeparateXYZ")
    N.link(co, sep.inputs["Vector"])
    ang = N.math("ARCTAN2", sep.outputs["Y"], sep.outputs["X"])
    rad = N.math("SQRT", N.math("ADD", N.math("MULTIPLY", sep.outputs["X"], sep.outputs["X"]),
                                N.math("MULTIPLY", sep.outputs["Y"], sep.outputs["Y"])))
    polar = N.new("ShaderNodeCombineXYZ")
    N.link(N.math("MULTIPLY", ang, 9.0), polar.inputs["X"])
    N.link(N.math("MULTIPLY", rad, 0.6), polar.inputs["Y"])
    streak = N.map_range(N.noise4(polar.outputs["Vector"], 1.0, 4.0, detail=3.0, rough=0.5), 0.3, 0.7)
    base = N.mix(N.math("MULTIPLY", streak, float(plate.get("brushing", 0.35))), base,
                 tuple(min(1.0, c * 1.35) for c in col[:3]) + (1.0,))
    # faces by how much they look up: 1 on the top, 0 on the sides
    nz = N.new("ShaderNodeSeparateXYZ")
    N.link(N.new("ShaderNodeNewGeometry").outputs["Normal"], nz.inputs["Vector"])
    top = N.map_range(nz.outputs["Z"], 0.75, 0.97)
    shade = float(plate.get("side_shade", 0.0))
    if shade > 0:       # vanilla paints the plate's sides darker than the light alone makes them
        base = N.mix(top, N.mix(1.0 - shade, (0.0, 0.0, 0.0, 1.0), base), base)
    tan = N.new("ShaderNodeTangent", direction_type="RADIAL", axis="Z")
    b = N.bsdf()
    N.feed(b, "Base Color", base)
    N.feed(b, "Metallic", float(plate.get("metallic", 0.6)))
    N.feed(b, "Roughness", N.math("ADD", float(plate.get("roughness", 0.3)), N.math("MULTIPLY", n, 0.05)))
    N.feed(b, "Anisotropic", float(plate.get("anisotropic", 0.6)))
    N.link(tan.outputs["Tangent"], fr.sock(b.inputs, "Tangent"))
    glow = float(plate.get("glow", 0.0))
    if glow > 0:        # the top face glows warm; the sides stay in shadow, as vanilla's do
        N.feed(b, "Emission Color", base)
        N.feed(b, "Emission Strength", N.math("MULTIPLY", top, glow))
    return mat


def molten_material(name, hot, strength=4.0, cool=None, cool_edge=None):
    """Glowing metal: a noise ramp across the hot colours as emission. With `cool`, a spherical
    gradient (object space) turns the rim into solid, lit metal, like a cooling puddle."""
    mat = bpy.data.materials.new(name)
    N = Nodes(mat)
    co = N.new("ShaderNodeTexCoord").outputs["Object"]
    n = N.noise4(co, 5.0, 3.5, detail=5.0, rough=0.6)
    stops = [(0.25 + 0.5 * i / max(1, len(hot) - 1), lin(h)) for i, h in enumerate(hot)]
    glow = N.ramp(n, stops)
    b = N.bsdf()
    N.feed(b, "Base Color", glow)
    N.feed(b, "Roughness", 0.25)
    N.feed(b, "Emission Color", glow)
    if cool:
        # distance across the ground only: the top of a flattened puddle is not its edge
        flat_co = N.new("ShaderNodeVectorMath", operation="MULTIPLY")
        N.link(co, flat_co.inputs[0])
        flat_co.inputs[1].default_value = (1.0, 1.0, 0.0)
        g = N.new("ShaderNodeTexGradient", gradient_type="SPHERICAL")
        N.link(flat_co.outputs["Vector"], g.inputs["Vector"])
        # Fac is 1 at the centre, 0 at radius 1; break the boundary with noise
        f = N.math("ADD", g.outputs["Fac"], N.math("MULTIPLY", N.math("SUBTRACT", n, 0.5), 0.5))
        hotness = N.map_range(f, cool_edge[0], cool_edge[1])
        N.feed(b, "Emission Strength", N.math("MULTIPLY", hotness, strength))
        N.feed(b, "Base Color", N.mix(hotness, lin(cool), glow))
        N.feed(b, "Metallic", N.math("SUBTRACT", 1.0, hotness))
    else:
        N.feed(b, "Emission Strength", strength)
    return mat


def crucible_material(name, body, hot, height, rim_glow=1.6):
    """Painted vessel in the fluid's identity colour, glowing hot toward the mouth (local +Z)."""
    mat = bpy.data.materials.new(name)
    N = Nodes(mat)
    co = N.new("ShaderNodeTexCoord").outputs["Object"]
    sep = N.new("ShaderNodeSeparateXYZ")
    N.link(co, sep.inputs["Vector"])
    n = N.noise4(co, 1.0, 6.0, detail=6.0, rough=0.65)
    z = N.math("DIVIDE", sep.outputs["Z"], height)
    heat = N.map_range(N.math("ADD", z, N.math("MULTIPLY", n, 0.3)), 0.78, 1.15)
    col = lin(body)
    lo = tuple(c * 0.55 for c in col[:3]) + (1.0,)
    paint = N.mix(N.map_range(n, 0.3, 0.7), lo, col)
    b = N.bsdf()
    N.feed(b, "Base Color", paint)
    N.feed(b, "Roughness", 0.38)
    N.feed(b, "Metallic", 0.15)
    N.feed(b, "Emission Color", lin(hot))
    N.feed(b, "Emission Strength", N.math("MULTIPLY", heat, rim_glow))
    return mat


# ----------------------------------------------------------------------------------- meshes
def rock_mesh(name, rng, roundness=0.6, lumps=0.12, points=14):
    """A random convex hull, dented by noise. Fewer pre-cuts before the subdivision surface makes
    a rounder nugget; more keeps the hull's facets (iron-like chunks)."""
    nugget = roundness >= 0.7
    if nugget:      # a fuller, even hull: the lumps would pull a sparse hull's corners into tips
        points = max(points, 24)
    bm = bmesh.new()
    for _ in range(points):
        d = Vector((rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1)))
        if d.length < 1e-6:
            d = Vector((1.0, 0.0, 0.0))
        d.normalize()
        bm.verts.new(d * rng.uniform(0.85 if nugget else 0.7, 1.0))
    bmesh.ops.convex_hull(bm, input=list(bm.verts))
    stray = [v for v in bm.verts if not v.link_faces]          # points inside the hull
    if stray:
        bmesh.ops.delete(bm, geom=stray, context="VERTS")
    cuts = 1 if roundness >= 0.5 else 2
    bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=cuts, use_grid_fill=True)
    bmesh.ops.triangulate(bm, faces=list(bm.faces))
    bm.normal_update()
    off = Vector((rng.uniform(-40, 40), rng.uniform(-40, 40), rng.uniform(-40, 40)))
    moves = []
    for v in bm.verts:
        broad = noise.noise(v.co * 1.5 + off)
        dent = noise.noise(v.co * 4.0 + off * 1.7)
        moves.append(v.normal * (lumps * broad + lumps * 0.4 * dent))
    for v, m in zip(bm.verts, moves):
        v.co += m
    # unit radius across the ground, so `piece_size` is the width in tiles whatever the hull;
    # then the base moves to z = 0, where the piece is placed
    k = 1.0 / max(math.hypot(v.co.x, v.co.y) for v in bm.verts)
    lo = min(v.co.z for v in bm.verts)
    for v in bm.verts:
        v.co = Vector((v.co.x * k, v.co.y * k, (v.co.z - lo) * k))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    return me


def piece(coll, mesh, mat, loc, size, flatten, rng, sink=0.18, subsurf=2, name="piece"):
    """Place a pool mesh as one ore piece: random spin and lean, non-uniform scale, base sunk a
    little into the ground (vanilla pieces never perch on their tips)."""
    ob = bpy.data.objects.new(name, mesh)
    coll.objects.link(ob)
    if mat is not None and not mesh.materials:
        mesh.materials.append(mat)
    h = size * flatten * rng.uniform(0.8, 1.15)
    ob.scale = (size / 2 * rng.uniform(0.85, 1.12), size / 2 * rng.uniform(0.8, 1.05), h / 2)
    ob.rotation_euler = Euler((rng.uniform(-0.25, 0.25), rng.uniform(-0.25, 0.25), rng.uniform(0, math.tau)))
    ob.location = (loc[0], loc[1], -h * sink)
    if subsurf:
        m = ob.modifiers.new("smooth", "SUBSURF")
        m.levels = m.render_levels = subsurf
    return ob


def dust_mesh(name, specks):
    """Tiny tetrahedra: (x, y, size, material index). They come out as the semi-transparent
    specks around vanilla piles."""
    bm = bmesh.new()
    for x, y, s, mi in specks:
        a = random.random() * math.tau
        vs = [bm.verts.new((x + s * math.cos(a + k * math.tau / 3), y + s * math.sin(a + k * math.tau / 3), 0.0))
              for k in range(3)]
        top = bm.verts.new((x, y, s * 0.7))
        for i in range(3):
            f = bm.faces.new((vs[i], vs[(i + 1) % 3], top))
            f.material_index = mi
        f = bm.faces.new(tuple(reversed(vs)))
        f.material_index = mi
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return me


def screen_to_ground(sx, sy):
    """Screen tiles (right, up) to ground tiles at z = 0."""
    return sx, sy * DEPTH


# ------------------------------------------------------------------------------------ scenes
def fresh_scene(cfg):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    rig = fr.setup_rig(scene, cfg)
    coll = bpy.data.collections.new("FA_Resource")
    scene.collection.children.link(coll)
    return scene, rig, coll


def studio_world(scene, dark=0.06, bright=1.0, toward=(-0.6, -0.35, 0.72), strength=0.55, low=-0.4):
    """A sky that is bright toward the sun's side and dark below the horizon. Metal reflects
    it, so plates and nuggets get a lit and a shaded side instead of one flat sky colour.
    `low` is where the dark end starts (the cosine to `toward`): higher darkens more of the sky."""
    world = scene.world
    nt = fr.node_tree_of(world)
    nt.nodes.clear()
    tc = nt.nodes.new("ShaderNodeTexCoord")
    dot = nt.nodes.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    nt.links.new(tc.outputs["Generated"], dot.inputs[0])
    dot.inputs[1].default_value = Vector(toward).normalized()
    mr = nt.nodes.new("ShaderNodeMapRange")
    nt.links.new(dot.outputs["Value"], mr.inputs["Value"])
    mr.inputs["From Min"].default_value = low
    mr.inputs["From Max"].default_value = 1.0
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    nt.links.new(mr.outputs["Result"], ramp.inputs["Fac"])
    ramp.color_ramp.elements[0].color = (dark, dark, dark * 1.1, 1.0)
    ramp.color_ramp.elements[1].color = (bright, bright * 0.98, bright * 0.94, 1.0)
    bg = nt.nodes.new("ShaderNodeBackground")
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = strength
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])


def icon_scene(cfg, studio=None):
    """Icons float on the GUI slot: the ground is invisible to the camera and casts nothing
    visible, but it still blocks sky light from below so undersides go dark like vanilla's.
    `studio` swaps the flat sky for a gradient one that metal can reflect."""
    cfg = {"world_strength": 0.4, **cfg}
    scene, rig, coll = fresh_scene(cfg)
    g = rig["ground"]
    g.is_shadow_catcher = False
    g.visible_camera = False
    if studio is not None:
        studio_world(scene, **studio)
    return scene, rig, coll


def render(scene, path):
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    log("wrote", path)


def rock_pool(ore, rng, count=40, prefix="rock"):
    rnd = float(ore.get("roundness", 0.6))
    lumps = float(ore.get("lumps", 0.12))
    blocky = float(ore.get("blocky", 0.25))
    pool = []
    for i in range(count):
        r = rnd if rng.random() >= blocky else max(0.0, rnd - 0.4)  # a few blockier pieces
        pool.append(rock_mesh(f"{prefix}{i}", rng, roundness=r, lumps=lumps * rng.uniform(0.7, 1.3),
                              points=rng.randint(10, 18)))
    return pool


def scatter(rng, n, radius, sizes, min_gap=0.62, tries=400):
    """Piece centres in screen tiles, denser in the middle, overlapping a little."""
    out = []
    for size in sorted(sizes, reverse=True):
        for _ in range(tries):
            r = radius * math.sqrt(rng.random()) * rng.uniform(0.55, 1.0)
            a = rng.uniform(0, math.tau)
            x, y = r * math.cos(a), r * math.sin(a) * 0.92
            # whole piece inside its 2 x 2 frame: half a width sideways, its height upward
            if abs(x) + size * 0.55 > 0.86 or y + size * 0.9 > 0.82 or -y + size * 0.45 > 0.86:
                continue
            if all(math.hypot(x - ox, y - oy) > min_gap * (size + os_) / 2 for ox, oy, os_ in out):
                out.append((x, y, size))
                break
    return out


def build_sheet(spec, out, quick=False):
    ore = spec["ore"]
    cfg = {"name": spec["name"], "tiles": [16, 16], "canvas": [16, 16], "anchor": "center",
           "supersample": 2, "samples": 48 if quick else 256, "denoise": False}
    scene, rig, coll = fresh_scene(cfg)
    rng = random.Random(int(spec.get("seed", 1)))
    mat = ore_material("FA_Ore", ore)
    pool = rock_pool(ore, rng)
    pal = ore["palette"]
    dust_mats = [flat_material("FA_DustOre", pal["mid"], rough=0.6, metallic=0.0),
                 flat_material("FA_DustDark", pal.get("dust_dark", pal["cavity"]), rough=1.0)]
    counts = ore.get("stage_pieces", [20, 17, 14, 12, 9, 7, 5, 3])
    smin, smax = ore.get("piece_size", [0.16, 0.36])
    flatten = float(ore.get("flatten", 0.6))
    specks = []
    for r in range(STAGES):
        shrink = 1.0 - 0.25 * r / (STAGES - 1)            # leaner stages have smaller pieces too
        for c in range(VARIATIONS):
            cx, cy = -7.0 + FRAME * c, 7.0 - FRAME * r
            n = max(1, counts[r] + rng.randint(-1, 1))
            sizes = [rng.uniform(smin, smax) * shrink for _ in range(n)]
            # the richest stages pile pieces against each other, as vanilla's do
            placed = scatter(rng, n, 0.70, sizes, min_gap=0.62 - 0.1 * max(0, 2 - r))
            for x, y, s in placed:
                gx, gy = screen_to_ground(cx + x, cy + y)
                piece(coll, rng.choice(pool), mat, (gx, gy), s, flatten, rng)
            for _ in range(int(ore.get("pebbles", 10) * (1.0 - 0.4 * r / (STAGES - 1)))):
                rr, a = 0.8 * math.sqrt(rng.random()), rng.uniform(0, math.tau)
                gx, gy = screen_to_ground(cx + rr * math.cos(a), cy + rr * math.sin(a) * 0.9)
                piece(coll, rng.choice(pool), mat, (gx, gy), rng.uniform(0.05, 0.11), flatten, rng,
                      sink=0.25, subsurf=1)
            for _ in range(int(ore.get("dust", 260) * (1.0 - 0.25 * r / (STAGES - 1)))):
                while True:
                    if placed and rng.random() < 0.7:      # debris gathers around the chunks
                        px, py, ps = rng.choice(placed)
                        x, y = px + rng.gauss(0, ps * 0.5 + 0.05), py + rng.gauss(0, ps * 0.45 + 0.05)
                    else:
                        x, y = rng.gauss(0, 0.46), rng.gauss(0, 0.42)
                    if x * x + y * y < 0.88 ** 2:
                        break
                gx, gy = screen_to_ground(cx + x, cy + y)
                specks.append((gx, gy, rng.uniform(0.004, 0.015), 0 if rng.random() < 0.6 else 1))
    me = dust_mesh("FA_Dust", specks)
    for m in dust_mats:
        me.materials.append(m)
    ob = bpy.data.objects.new("FA_Dust", me)
    coll.objects.link(ob)
    # two passes, composited by the packer at vanilla's shadow strength: the pieces over a
    # ground that bounces light but is not drawn, then the sun's shadow alone (no sky
    # occlusion: a shadow catcher under the sky darkens a wide halo vanilla does not have)
    ground = rig["ground"]
    ground.is_shadow_catcher = False
    ground.visible_camera = False
    render(scene, f"{out}/sheet.png")
    ground.is_shadow_catcher = True
    ground.visible_camera = True
    for o in coll.objects:
        o.visible_camera = False
    bg = scene.world.node_tree.nodes.get("Background")
    bg.inputs["Strength"].default_value = 0.0
    scene.cycles.samples = min(scene.cycles.samples, 64)
    render(scene, f"{out}/sheet-shadow.png")


# icon layouts in screen tiles: (x, y, width); the packer fits the result to the icon square
ICON_LAYOUTS = [
    [(-0.18, 0.15, 0.50), (0.18, 0.17, 0.44), (-0.17, -0.14, 0.48), (0.16, -0.11, 0.60)],
    [(-0.13, 0.17, 0.62), (0.21, 0.07, 0.46), (-0.21, -0.15, 0.42), (0.08, -0.17, 0.56)],
    [(-0.19, 0.07, 0.60), (0.13, 0.19, 0.50), (0.21, -0.13, 0.46), (-0.08, -0.19, 0.40)],
    [(-0.17, 0.17, 0.46), (0.14, 0.14, 0.58), (-0.15, -0.13, 0.56), (0.21, -0.17, 0.36)],
]


def build_icons(spec, out, quick=False):
    ore = spec["ore"]
    cfg = {"name": spec["name"], "tiles": [1, 1], "canvas": [1.5, 1.5], "anchor": "center",
           "supersample": 4, "samples": 64 if quick else 256, "denoise": False}
    if ore.get("icon_bounce"):      # the hidden ground as a coloured bounce card for the undersides
        cfg["ground_color"] = list(fr.hex_lin(ore["icon_bounce"]))
    scene, rig, coll = icon_scene(cfg)
    rng = random.Random(int(spec.get("seed", 1)) + 101)
    mat = ore_material("FA_Ore", ore)
    flatten = float(ore.get("flatten", 0.6))
    for v, layout in enumerate(ICON_LAYOUTS):
        for ob in list(coll.objects):
            bpy.data.objects.remove(ob)
        pool = rock_pool(ore, rng, count=len(layout), prefix=f"icon{v}_")
        tight = float(ore.get("icon_spread", 0.85))
        for (x, y, s), me in zip(layout, pool):
            jx, jy = rng.uniform(-0.02, 0.02), rng.uniform(-0.02, 0.02)
            gx, gy = screen_to_ground(x * tight + jx, y * tight + jy)
            piece(coll, me, mat, (gx, gy), s * 1.05, flatten * 1.1, rng, sink=0.05)
        render(scene, f"{out}/icon-ore-{v}.png")


def build_particles(spec, out, quick=False):
    ore = spec["ore"]
    cfg = {"name": spec["name"], "tiles": [1, 1], "canvas": [0.5, 0.5], "anchor": "center",
           "supersample": 4, "samples": 64 if quick else 192, "denoise": False}
    scene, rig, coll = icon_scene(cfg)
    rng = random.Random(int(spec.get("seed", 1)) + 202)
    mat = ore_material("FA_Ore", ore)
    pool = rock_pool(ore, rng, count=4, prefix="chip")
    for i, me in enumerate(pool):
        for ob in list(coll.objects):
            bpy.data.objects.remove(ob)
        piece(coll, me, mat, (0.0, -0.05), rng.uniform(0.2, 0.26), 0.8, rng, sink=0.0)
        render(scene, f"{out}/particle-{i}.png")


def build_plate(spec, out, quick=False):
    plate = spec["plate"]
    cfg = {"name": spec["name"], "tiles": [1, 1], "canvas": [1.2, 1.2], "anchor": "center",
           "supersample": 4, "samples": 64 if quick else 256, "denoise": False}
    scene, rig, coll = icon_scene(cfg, studio=plate.get("studio", {}))
    side, t = 0.69, float(plate.get("thickness", 0.075))
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= side
        v.co.y *= side
        v.co.z = (v.co.z + 0.5) * t
    # a very shallow pyramid on top: the four facets meet in the faint cross vanilla plates show
    top = [f for f in bm.faces if f.normal.z > 0.9][0]
    res = bmesh.ops.poke(bm, faces=[top])
    for v in res["verts"]:
        v.co.z += t * float(plate.get("crown", 0.45))
    me = bpy.data.meshes.new("plate")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(plate_material("FA_Plate", plate))
    ob = bpy.data.objects.new("plate", me)
    coll.objects.link(ob)
    bev = ob.modifiers.new("bevel", "BEVEL")
    bev.width = t * 0.28
    bev.segments = 3
    bev.limit_method = "ANGLE"
    bev.angle_limit = math.radians(40)
    ob.rotation_euler = Euler((0, 0, math.radians(plate.get("turn_deg", 45.0 - 4.0))))
    ob.location = (0.0, 0.0, 0.0)
    render(scene, f"{out}/icon-plate.png")


def _sweep(name, path, radii, flat=1.0, ring=12):
    """A tube along `path` (list of Vectors) with a radius per point; `flat` < 1 squashes the
    section toward the path's sideways direction (a sheet of metal pouring over a lip)."""
    bm = bmesh.new()
    rings = []
    for i, (p, r) in enumerate(zip(path, radii)):
        t = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
        side = t.cross(Vector((0, 1, 0)))
        if side.length < 1e-4:
            side = Vector((1, 0, 0))
        side.normalize()
        up = side.cross(t).normalized()
        f = flat if isinstance(flat, (int, float)) else flat[i]
        rings.append([bm.verts.new(p + side * (r * math.cos(a)) + up * (r * f * math.sin(a)))
                      for a in (k * math.tau / ring for k in range(ring))])
    for a, b in zip(rings, rings[1:]):
        for k in range(ring):
            bm.faces.new((a[k], a[(k + 1) % ring], b[(k + 1) % ring], b[k]))
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[-1])
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    return me


def _bezier(pts, n):
    """Points along a Catmull-Rom spline through pts."""
    out = []
    P = [pts[0]] + pts + [pts[-1]]
    for i in range(1, len(P) - 2):
        for k in range(n):
            t = k / n
            p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t * t * t))
    out.append(pts[-1])
    return out


def _torus(name, R, r, seg=48, ring=10):
    bm = bmesh.new()
    rings = []
    for i in range(seg):
        a = i * math.tau / seg
        c, s = math.cos(a), math.sin(a)
        rings.append([bm.verts.new(((R + r * math.cos(b)) * c, (R + r * math.cos(b)) * s, r * math.sin(b)))
                      for b in (k * math.tau / ring for k in range(ring))])
    for i in range(seg):
        a, b = rings[i], rings[(i + 1) % seg]
        for k in range(ring):
            bm.faces.new((a[k], b[k], b[(k + 1) % ring], a[(k + 1) % ring]))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    return me


def build_molten(spec, out, quick=False):
    """A pail in the fluid's identity colour lies on its side and pours a broad ribbon of glowing
    metal onto a wide puddle whose edges have cooled back to solid metal: the vanilla convention
    for molten iron and copper, re-modelled."""
    mol = spec["molten"]
    cfg = {"name": spec["name"], "tiles": [1, 1], "canvas": [1.6, 1.6], "anchor": "center",
           "supersample": 4, "samples": 64 if quick else 256, "denoise": False}
    if mol.get("bounce"):           # the glowing puddle lights the pail from below
        cfg["ground_color"] = list(fr.hex_lin(mol["bounce"]))
    scene, rig, coll = icon_scene(cfg)
    hot = mol["hot"]
    glow = float(mol.get("glow", 1.8))
    rng = random.Random(int(spec.get("seed", 1)) + 303)
    sin45 = math.sin(TILT)

    # puddle: a flat splash with lobes; the lobes reach past radius 1, where the metal has cooled
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=64, v_segments=16, radius=1.0)
    off = Vector((rng.uniform(-9, 9), rng.uniform(-9, 9), 0))
    lobes = float(mol.get("lobes", 0.16))
    for v in bm.verts:
        a = math.atan2(v.co.y, v.co.x)
        k = 1.0 + lobes * noise.noise(Vector((v.co.x * 1.6, v.co.y * 1.6, 0)) + off) \
            + lobes * 0.45 * math.sin(5 * a + off.x)
        v.co.x *= k
        v.co.y *= k
        v.co.z = max(v.co.z, -0.1)
    pm = bpy.data.meshes.new("puddle")
    bm.to_mesh(pm)
    bm.free()
    for p in pm.polygons:
        p.use_smooth = True
    pm.materials.append(molten_material("FA_Puddle", hot, strength=glow,
                                        cool=mol.get("crust", spec["plate"]["color"]),
                                        cool_edge=tuple(mol.get("crust_edge", [0.05, 0.32]))))
    puddle = bpy.data.objects.new("puddle", pm)
    coll.objects.link(puddle)
    pud = mol.get("puddle", [-0.02, -0.30])               # screen position
    sx, sy, sz = (list(mol.get("puddle_size", [0.44, 0.34])) + [0.07])[:3]    # ground tiles
    puddle.scale = (sx, sy, sz)
    puddle.location = (pud[0], pud[1] * DEPTH, 0.0)

    # pail: wider than tall, near-straight sides, a thick dark rolled rim
    cup_h, r_top, r_bot = mol.get("bucket", [0.36, 0.31, 0.28])
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=48, radius1=r_bot, radius2=r_top, depth=cup_h)
    top = [f for f in bm.faces if f.normal.z > 0.9][0]
    bmesh.ops.delete(bm, geom=[top], context="FACES")
    for v in bm.verts:
        v.co.z += cup_h / 2
    cm = bpy.data.meshes.new("crucible")
    bm.to_mesh(cm)
    bm.free()
    for p in cm.polygons:
        p.use_smooth = True
    cm.materials.append(crucible_material("FA_Crucible", mol["crucible"], hot[0], height=cup_h))
    cup = bpy.data.objects.new("crucible", cm)
    coll.objects.link(cup)
    sol = cup.modifiers.new("wall", "SOLIDIFY")
    sol.thickness = 0.03
    sol.offset = -1.0
    rim_r = float(mol.get("rim_width", 0.042))
    rim = bpy.data.objects.new("rim", _torus("rim", r_top - 0.006, rim_r))
    coll.objects.link(rim)
    rim.data.materials.append(flat_material("FA_Rim", mol["rim"], rough=0.35, metallic=0.5))
    rim.parent = cup
    rim.location = (0, 0, cup_h)
    surf_bm = bmesh.new()
    fill = float(mol.get("fill", 0.9))     # the molten surface sits a little inside: the inner wall shows
    bmesh.ops.create_circle(surf_bm, cap_ends=True, segments=48,
                            radius=(r_bot + (r_top - r_bot) * fill) * 0.96)
    sm = bpy.data.meshes.new("surface")
    surf_bm.to_mesh(sm)
    surf_bm.free()
    sm.materials.append(molten_material("FA_MoltenSurface", hot, strength=glow * 1.2))
    surf = bpy.data.objects.new("surface", sm)
    coll.objects.link(surf)
    surf.parent = cup
    surf.location = (0, 0, cup_h * fill)
    tilt = math.radians(mol.get("pour_deg", 96))
    turn = math.radians(mol.get("turn_deg", 35))
    cup.rotation_euler = Euler((0.0, -tilt, turn), "XYZ")
    # place by the mouth, in the puddle's row, high enough to sit at its screen position
    mouth_screen = mol.get("mouth", [-0.10, 0.12])
    mz = (mouth_screen[1] - pud[1]) / sin45
    mouth = Vector((mouth_screen[0], pud[1] * DEPTH + 0.02, mz))
    bpy.context.view_layer.update()
    axis = cup.rotation_euler.to_matrix() @ Vector((0, 0, cup_h))
    cup.location = mouth - axis
    bpy.context.view_layer.update()
    rim_pts = [cup.matrix_world @ Vector((r_top * math.cos(a), r_top * math.sin(a), cup_h))
               for a in (k * math.tau / 96 for k in range(96))]
    # the metal spills over the lower-left of the rim, as vanilla's does
    spill = Vector(mol.get("spill", [-0.6, -0.3, -1.0])).normalized()
    lip = max(rim_pts, key=lambda q: (q - mouth).dot(spill))
    out_dir = Vector((lip.x - mouth.x, lip.y - mouth.y, 0.0))
    out_dir = out_dir.normalized() if out_dir.length > 1e-6 else Vector((-1, 0, 0))
    ls = mol.get("land", [-0.20, -0.24])                  # screen position of the landing
    lz = sz * 0.8                                         # on the puddle's surface
    land = Vector((ls[0], ls[1] * DEPTH - lz, lz))        # screen y counts height as well as depth
    # a thick tongue over the lip curls outward, then hooks back in to land in the puddle
    arc = lip + out_dir * 0.08 + Vector((0, 0, -0.12))
    # it starts inside the mouth, so the metal runs over the rim rather than out from under it
    path = _bezier([lip - out_dir * 0.07 + Vector((0.0, 0.0, 0.04)),
                    lip + out_dir * 0.05 + Vector((0, 0, -0.03)),
                    arc,
                    Vector(((arc.x + land.x) / 2, (arc.y + land.y) / 2, land.z + 0.10)),
                    land], 8)
    n = len(path) - 1
    w0 = float(mol.get("stream_width", 0.11))
    radii, flat = [], []
    for i in range(n + 1):
        t = i / n
        # wide over the lip, a narrow waist as it falls, a flare where it meets the puddle
        waist = math.exp(-((t - 0.6) / 0.25) ** 2)
        radii.append(w0 * (1.0 - 0.3 * t - 0.4 * waist) + w0 * 0.6 * max(0.0, (t - 0.82) / 0.18))
        flat.append(0.4 + 0.6 * min(1.0, t / 0.5) - 0.4 * max(0.0, (t - 0.82) / 0.18))
    st = bpy.data.objects.new("stream", _sweep("stream", path, radii, flat))
    coll.objects.link(st)
    st.data.materials.append(molten_material("FA_Stream", hot, strength=glow))
    render(scene, f"{out}/icon-molten.png")


TARGETS = {
    "sheet": build_sheet,
    "icons": build_icons,
    "plate": build_plate,
    "molten": build_molten,
    "particles": build_particles,
}
