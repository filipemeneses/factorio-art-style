"""Physically shaded water that loops: Gerstner waves with foam, flowing and drifting textures.

Parts opt in with `surface: physical` (cistern, cascade, basin, spillway). Without it they keep
the painted water of wetlands.py and living.py, so older specs keep their look.

Every motion closes on the spec's loop of N frames (t = (frame - 1) / N):
- waves are Geometry Nodes on the scene frame. Each component's angular frequency is a whole
  multiple n of 2*pi per loop, its wavenumber follows the finite-depth dispersion relation, and
  n stays at or under N/4 so no crest moves more than a quarter wavelength a frame;
- flowing water shows two copies of a scrolling noise, each fading out while the other fades
  in, with a whole number of fade periods per loop;
- still water runs time around a circle in 4D noise space, so it never plays backwards: its
  visible motion is cat's paws, patches of roughness that come and go in place (CALM).

The water is transmissive (IOR 1.33) over a lit bed and absorbs with depth. Shadow rays pass the
surface: the sun reaches the bed and the water volume as refracted light does, without caustics.
"""
import json
import math
import random
from math import cos, sin, tau

import bmesh
import bpy
from mathutils import Vector

from .hydraulics import SURFACE

G, TENSION = 9.81, 7.3e-5           # gravity (m/s^2), surface tension over density (m^3/s^2)
IOR = 1.33
FOAM = (.58, .66, .62)              # linear albedo of foam and white water

# Per-metre absorption and scattering (linear RGB), bed colours (dark, mid, light) and surface
# roughness. Clear water is blue-teal like vanilla's lakes; raw water is turbid and olive, with
# algae that absorb blue, like vanilla's `water-green` (STYLE_GUIDE, Water (measured)).
# Roughness stands for ripples smaller than a pixel: Cox and Munk's mean square slope for a light
# breeze (.003 + .00512 * 1 m/s = .008) gives a GGX alpha near .13, roughness about .35.
WATERS = {
    "clear": dict(absorb=(14., 2.6, 1.1), scatter=(.2, .5, .75), bed=[(.15, .14, .105), (.27, .255, .2), (.4, .38, .31)],
                  roughness=.35),
    "raw": dict(absorb=(7.5, 3.6, 22.), scatter=(.45, 1.25, .1), bed=[(.075, .068, .038), (.15, .135, .075), (.27, .24, .15)],
                roughness=.15, film=((.034, .064, .005), .8)),
}

# How still water moves. Vanilla water (FFF-323) shows soft light and dark patches about a third
# of a tile across that change slowly in place. On a sheltered pool the same thing is cat's paws:
# gusts roughen patches of the surface with ripples finer than a pixel, and the patches come and
# go. Here they scale the surface roughness and evolve around a small circle in noise space, so
# no pattern travels. Gravity waves short enough to see would have to run at a metre a second to
# close a 2 s loop, so the mesh carries only the longest harmonics, low: a swell too gentle to see
# from above, which rings from a fall ride on.
CALM = dict(
    gust_scale=2.6,         # per metre: patches about .4 m across, vanilla's blotch size
    gust_drift=.12,         # radius of the noise-space circle the patches evolve around per loop
    lull=.25, gust=1.1,     # surface roughness in the lulls and in the gusts, times the water's
)
# Where water runs, its texture moves slower than the water would: at a fall's real speed (metres
# a second) streaks jump several pixels a frame and glitter. Speeds in m/s.
FLOW = dict(sheet=.35, wake=.12)
# A falling sheet: fresh water tints it (absorption per metre) and the bubbles a sluice entrains
# scatter light from the lip on (25 per metre: a fifth of the light in a centimetre). Turbulence
# keeps its faces from being glassy. It reads as water, not as clear glass over the dark recess.
SHEET = dict(absorb=(9., 2., 1.6), scatter=(25., 25., 25.), roughness=.18)
# Foam carried off where a fall lands: sizes (per metre) of its patches and of the grain in them,
# both several pixels across, and fade periods per loop.
WAKE = dict(froth=9., grain=22., detail=2., cycles=2)


# ---------------------------------------------------------------------------------------------
# Node building
# ---------------------------------------------------------------------------------------------
class Nodes:
    """Terse node building, shared by shader and geometry node trees."""

    def __init__(self, tree):
        self.tree, self.nodes, self.links = tree, tree.nodes, tree.links

    def new(self, kind, **props):
        node = self.nodes.new(kind)
        for key, value in props.items():
            setattr(node, key, value)
        return node

    def feed(self, socket, value):
        if value is None:
            return
        if isinstance(value, bpy.types.NodeSocket):
            self.links.new(value, socket)
        elif socket.type == "VECTOR" and isinstance(value, (int, float)):
            socket.default_value = (value,) * 3
        else:
            socket.default_value = value

    def math(self, op, a, b=None, c=None):
        node = self.new("ShaderNodeMath", operation=op)
        for i, value in enumerate((a, b, c)):
            self.feed(node.inputs[i], value)
        return node.outputs[0]

    def vec(self, op, a, b=None, c=None, scale=None):
        node = self.new("ShaderNodeVectorMath", operation=op)
        for i, value in enumerate((a, b, c)):
            self.feed(node.inputs[i], value)
        if scale is not None:
            self.feed(node.inputs["Scale"], scale)
        return node.outputs["Value" if op in ("DOT_PRODUCT", "LENGTH", "DISTANCE") else "Vector"]

    def xyz(self, x=0, y=0, z=0):
        node = self.new("ShaderNodeCombineXYZ")
        for name, value in zip("XYZ", (x, y, z)):
            self.feed(node.inputs[name], value)
        return node.outputs[0]

    def split(self, vector):
        node = self.new("ShaderNodeSeparateXYZ")
        self.feed(node.inputs[0], vector)
        return node.outputs["X"], node.outputs["Y"], node.outputs["Z"]

    def remap(self, value, lo, hi, to_lo=0., to_hi=1., smooth=False):
        node = self.new("ShaderNodeMapRange", clamp=True,
                        interpolation_type="SMOOTHSTEP" if smooth else "LINEAR")
        for name, v in (("Value", value), ("From Min", lo), ("From Max", hi), ("To Min", to_lo), ("To Max", to_hi)):
            self.feed(node.inputs[name], v)
        return node.outputs["Result"]

    def mix(self, fac, a, b):
        node = self.new("ShaderNodeMixShader")
        self.feed(node.inputs[0], fac)
        self.links.new(a, node.inputs[1])
        self.links.new(b, node.inputs[2])
        return node.outputs[0]

    def noise(self, vector, w=None, detail=3., roughness=.55, distortion=0.):
        node = self.new("ShaderNodeTexNoise", noise_dimensions="4D" if w is not None else "3D")
        self.feed(node.inputs["Vector"], vector)
        if w is not None:
            self.feed(node.inputs["W"], w)
        node.inputs["Scale"].default_value = 1
        node.inputs["Detail"].default_value = detail
        node.inputs["Roughness"].default_value = roughness
        node.inputs["Distortion"].default_value = distortion
        return node.outputs["Fac"]

    # Single-lobe BSDFs: Cycles budgets 12 closures for every Principled BSDF in a material.
    def glass(self, color, roughness, normal=None, ior=IOR):
        """Dielectric interface: Fresnel reflection and refraction (the water surface)."""
        node = self.new("ShaderNodeBsdfGlass")
        self.feed(node.inputs["Color"], (*color, 1))
        self.feed(node.inputs["Roughness"], roughness)
        node.inputs["IOR"].default_value = ior
        self.feed(node.inputs["Normal"], normal)
        return node.outputs[0]

    def matte(self, color, roughness=.5, normal=None):
        """Diffuse foam, aerated water and scum."""
        node = self.new("ShaderNodeBsdfDiffuse")
        self.feed(node.inputs["Color"], color if isinstance(color, bpy.types.NodeSocket) else (*color, 1))
        node.inputs["Roughness"].default_value = roughness
        self.feed(node.inputs["Normal"], normal)
        return node.outputs[0]


def loop_frames():
    return bpy.context.scene.frame_end


def loop_seconds():
    scene = bpy.context.scene
    return scene.frame_end * scene.render.fps_base / scene.render.fps


def clock(n):
    """Value node keyed to t = (frame - 1) / loop on every frame of the loop and one past it."""
    node = n.new("ShaderNodeValue")
    node.name = node.label = "Clock"
    socket, loop = node.outputs[0], loop_frames()
    for f in range(1, loop + 2):
        socket.default_value = (f - 1) / loop
        socket.keyframe_insert("default_value", frame=f)
    return socket


def drifting(n, coord, t, scale, radius, seed=0., detail=3., roughness=.55):
    """Noise that evolves in place: time runs around a circle of `radius` noise units in the
    plane of the vector's Z and W, so a still pool changes without drifting or rocking."""
    angle = n.math("MULTIPLY", t, tau)
    p = n.vec("ADD", n.vec("SCALE", coord, scale=scale), n.xyz(z=n.math("MULTIPLY", n.math("COSINE", angle), radius)))
    w = n.math("MULTIPLY_ADD", n.math("SINE", angle), radius, seed)
    return n.noise(p, w, detail, roughness)


def flowing(n, coord, flow, t, cycles, travel, stretch, seed=0., detail=3., roughness=.55):
    """Noise carried downstream. Two copies scroll along `flow` (a unit vector, constant or
    socket) by `travel` metres in each of `cycles` periods per loop, each copy fading out as it
    wraps while the other is at full strength. The blend keeps the noise's spread constant, so
    the cross-fade does not pulse in contrast."""
    phases = [n.math("FRACT", n.math("MULTIPLY_ADD", t, cycles, shift)) for shift in (0., .5)]
    blend, weights = None, []
    for phase, offset in zip(phases, ((seed, 0, 0), (seed + 19.7, 7.3, 3.1))):
        moved = n.vec("SUBTRACT", coord, n.vec("SCALE", flow, scale=n.math("MULTIPLY", phase, travel)))
        q = n.vec("ADD", n.vec("MULTIPLY", moved, stretch), offset)
        value = n.math("SUBTRACT", n.noise(q, None, detail, roughness), .5)
        weight = n.math("SUBTRACT", 1, n.math("ABSOLUTE", n.math("MULTIPLY_ADD", phase, 2, -1)))
        weights.append(weight)
        term = n.math("MULTIPLY", value, weight)
        blend = term if blend is None else n.math("ADD", blend, term)
    norm = n.math("SQRT", n.math("ADD", n.math("MULTIPLY", weights[0], weights[0]),
                                  n.math("MULTIPLY", weights[1], weights[1])))
    return n.math("ADD", n.math("DIVIDE", blend, norm), .5)


def shadow_pass(n, surface, transmit):
    """Shadow rays see the surface as `transmit` (a socket or value): light reaches what lies
    under or behind the water, where refraction would carry it, without caustics."""
    clear = n.new("ShaderNodeBsdfTransparent")
    n.feed(clear.inputs["Color"], transmit if isinstance(transmit, bpy.types.NodeSocket) else (transmit,) * 3 + (1,))
    path = n.new("ShaderNodeLightPath")
    return n.mix(path.outputs["Is Shadow Ray"], surface, clear.outputs[0])


def water_volume(n, absorb, scatter, scale=1.):
    """Homogeneous absorption plus a little in-scatter, from per-metre coefficients, in one
    closure (Cycles budgets 32 closures for each volume node, against a limit of 64)."""
    v = n.new("ShaderNodeVolumeCoefficients")
    n.feed(v.inputs["Absorption Coefficients"], tuple(c * scale for c in absorb))
    n.feed(v.inputs["Scatter Coefficients"], tuple(c * scale for c in scatter))
    v.inputs["Anisotropy"].default_value = .3
    return v.outputs[0]


def new_material(name, **props):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.node_tree.nodes.clear()
    for key, value in props.items():
        mat[key] = value
    return mat, Nodes(mat.node_tree)


# ---------------------------------------------------------------------------------------------
# Materials
# ---------------------------------------------------------------------------------------------
def pool_material(kind="clear"):
    """Transmissive pool surface: cat's paws evolving in place (CALM), foam where the waves
    fold (the `foam` attribute of the wave modifier) and depth absorption in the volume
    beneath."""
    name = "FA_Pool" + kind.title()
    if name in bpy.data.materials:
        return name
    preset, look = WATERS[kind], CALM
    mat, n = new_material(name)
    mat.diffuse_color = (*[.4 * math.exp(-a * .3) for a in preset["absorb"]], 1)
    out = n.new("ShaderNodeOutputMaterial")
    t = clock(n)
    coord = n.new("ShaderNodeTexCoord").outputs["Object"]
    # Cat's paws: rougher where a gust ruffles the surface, smoother in the lulls.
    gusts = n.remap(drifting(n, coord, t, look["gust_scale"], look["gust_drift"], seed=7., detail=2), .38, .62,
                    smooth=True)
    roughness = n.remap(gusts, 0, 1, look["lull"] * preset["roughness"], look["gust"] * preset["roughness"])
    foam = n.new("ShaderNodeAttribute", attribute_name="foam").outputs["Fac"]
    # Foam is broken up by its own drifting texture, so folding crests look aerated.
    froth = n.math("MULTIPLY", foam, n.remap(drifting(n, coord, t, 22, .5, seed=11.), .35, .6))
    film = None
    if preset.get("film"):
        # Raw water carries a drifting scum of algae and silt. Like an oil slick, the film damps
        # the capillary ripples, so the water under it is smoother.
        film = n.math("MULTIPLY", n.remap(drifting(n, coord, t, 3.2, .35, seed=21., detail=2.5), .5, .68, smooth=True),
                      preset["film"][1])
        roughness = n.math("MULTIPLY", roughness, n.math("SUBTRACT", 1, n.math("MULTIPLY", film, .6)))
    water = n.glass((1, 1, 1), roughness)
    white = n.matte(FOAM, .5)
    block = n.math("MULTIPLY", froth, .8)
    if film:
        water = n.mix(film, water, n.matte(preset["film"][0], .7))
        block = n.math("MULTIPLY_ADD", film, .7, block)
    surface = n.mix(froth, water, white)
    n.links.new(shadow_pass(n, surface, n.math("SUBTRACT", 1, block)), out.inputs["Surface"])
    n.links.new(water_volume(n, preset["absorb"], preset["scatter"]), out.inputs["Volume"])
    return name


def sheet_material(length, flow_cycles=2):
    """Falling sheet: glassy at the lip, streaked white with fall distance, breaking into strands
    at the bottom. UV 'flow' is (across, down the sheet) in metres; the streaks move downstream."""
    name = f"FA_SpillSheet_{length:.2f}"
    if name in bpy.data.materials:
        return name
    mat, n = new_material(name)
    mat.diffuse_color = (.25, .36, .33, 1)
    out = n.new("ShaderNodeOutputMaterial")
    t = clock(n)
    uv = n.new("ShaderNodeUVMap", uv_map="flow").outputs["UV"]
    u, v, _ = n.split(uv)
    down = n.math("DIVIDE", v, length)                       # 0 at the lip, 1 at the pool
    coord = n.xyz(u, v)
    travel = FLOW["sheet"] * loop_seconds() / flow_cycles   # metres per fade period
    streaks = flowing(n, coord, (0, 1, 0), t, flow_cycles, travel, (40, 1.8, 1), seed=5., detail=4)
    fine = flowing(n, coord, (0, 1, 0), t, flow_cycles * 2, travel * .55, (90, 6, 1), seed=9., detail=2)
    texture = n.math("MULTIPLY_ADD", fine, .35, n.math("MULTIPLY", streaks, .65))
    aerated = n.remap(down, 0., 1., .0, 1., smooth=True)
    # Air enters along the brightest streaks first; the threshold falls with fall distance and
    # the edge stays soft, so white water feathers into the clear sheet instead of spiking.
    threshold = n.math("SUBTRACT", .66, n.math("MULTIPLY", aerated, .38))
    white = n.remap(texture, n.math("SUBTRACT", threshold, .1), n.math("ADD", threshold, .14), smooth=True)
    white = n.math("MULTIPLY", white, n.math("MULTIPLY_ADD", aerated, .45, .4))
    bump = n.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = .7
    bump.inputs["Distance"].default_value = .02
    n.feed(bump.inputs["Height"], texture)
    glass = n.glass((.9, .97, .95), SHEET["roughness"], bump.outputs["Normal"])
    foam = n.matte((.5, .6, .57), .5, bump.outputs["Normal"])
    surface = n.mix(white, glass, foam)
    # The sheet thins into strands near the pool: low streak values open into gaps.
    gaps = n.math("MULTIPLY", n.remap(down, .6, .98, smooth=True),
                  n.remap(texture, .4, .3, smooth=True))
    hole = n.new("ShaderNodeBsdfTransparent").outputs[0]
    surface = n.mix(gaps, surface, hole)
    transmit = n.math("SUBTRACT", 1, n.math("MULTIPLY", n.math("MULTIPLY", white, .85),
                                             n.math("SUBTRACT", 1, gaps)))
    n.links.new(shadow_pass(n, surface, transmit), out.inputs["Surface"])
    n.links.new(water_volume(n, SHEET["absorb"], SHEET["scatter"]), out.inputs["Volume"])
    return name


def foam_material(half_width, reach):
    """Churned water where a fall lands: foam carried outward from the impact line (from
    -half_width to half_width along X, at Y = 0), thinning with distance. Alpha is the foam."""
    name = f"FA_FoamWake_{half_width:.2f}_{reach:.2f}"
    if name in bpy.data.materials:
        return name
    mat, n = new_material(name)
    mat.diffuse_color = (*FOAM, 1)
    out = n.new("ShaderNodeOutputMaterial")
    t = clock(n)
    p = n.new("ShaderNodeTexCoord").outputs["Object"]
    x, y, _ = n.split(p)
    nearest = n.xyz(n.math("MINIMUM", n.math("MAXIMUM", x, -half_width), half_width), 0, 0)
    rel = n.vec("MULTIPLY", n.vec("SUBTRACT", p, nearest), (1, 1, 0))
    dist = n.vec("LENGTH", rel)
    flow = n.vec("NORMALIZE", n.vec("ADD", rel, (0, -1e-3, 0)))
    cycles = WAKE["cycles"]
    travel = FLOW["wake"] * loop_seconds() / cycles
    froth = flowing(n, p, flow, t, cycles, travel, (WAKE["froth"],) * 3, seed=2., detail=WAKE["detail"], roughness=.6)
    grain = flowing(n, p, flow, t, cycles * 2, travel * .6, (WAKE["grain"],) * 3, seed=7., detail=2)
    texture = n.math("MULTIPLY_ADD", grain, .3, n.math("MULTIPLY", froth, .7))
    near = n.remap(dist, .02, reach, 0., 1.)                 # 0 at the impact, 1 at the edge
    edge = n.math("MULTIPLY_ADD", near, .38, .42)            # threshold rises with distance
    cover = n.remap(texture, edge, n.math("ADD", edge, .16), smooth=True)
    cover = n.math("MULTIPLY", cover, n.math("MULTIPLY", n.remap(near, 1., .55, smooth=True), .9))
    tint = n.vec("SCALE", FOAM, scale=n.remap(texture, .35, .85, .62, 1.))
    foam = n.matte(tint, .5)
    hole = n.new("ShaderNodeBsdfTransparent").outputs[0]
    n.links.new(n.mix(cover, hole, foam), out.inputs["Surface"])
    return name


# ---------------------------------------------------------------------------------------------
# Waves
# ---------------------------------------------------------------------------------------------
def wavenumber(omega, depth):
    """k (rad/m) for omega^2 = (g k + sigma k^3) tanh(k depth), by bisection."""
    lo, hi = 1e-4, 1e4
    for _ in range(90):
        k = (lo * hi) ** .5
        if (G * k + TENSION * k ** 3) * math.tanh(k * depth) < omega * omega:
            lo = k
        else:
            hi = k
    return k


def harmonics(top=6):
    """Whole cycles per loop a wave may make: at most a quarter period per frame."""
    return [n for n in range(1, min(top, loop_frames() // 4) + 1)]


def wind_waves(seed, depth, steepness=.012, wind=.6, spread=1.1, chop=.8, per=3, lowest=1, top=2):
    """A seeded directional spectrum: `per` components on each allowed harmonic from `lowest`
    to `top`, travelling within `spread` radians of `wind`, with total slope near `steepness`
    per harmonic. The defaults keep a sheltered pool's long, low swell."""
    rng = random.Random(seed)
    seconds = loop_seconds()
    waves = []
    for n in [h for h in harmonics(top) if h >= lowest] or harmonics(top)[-1:]:
        k = wavenumber(tau * n / seconds, depth)
        for _ in range(per):
            angle = wind + rng.uniform(-spread, spread)
            waves.append(dict(n=n, k=k, dir=(cos(angle), sin(angle)), chop=chop,
                              amp=steepness / k * rng.uniform(.55, 1) / per ** .5, phase=rng.uniform(0, tau)))
    return waves


def impact_rings(center, depth, seed, steepness=.06, decay=.3, core=.12, chop=.9, orders=(3, 4)):
    """Rings spreading from where a fall lands, on the harmonics `orders` (or the highest the
    loop allows): long and low, so they rock the view of the bed near the impact instead of
    glittering."""
    rng = random.Random(seed)
    seconds = loop_seconds()
    allowed = harmonics()
    rings = []
    for n in sorted({min(o, allowed[-1]) for o in orders}):
        k = wavenumber(tau * n / seconds, depth)
        rings.append(dict(center=list(center), n=n, k=k, amp=steepness / k, decay=decay, core=core,
                          chop=chop, phase=rng.uniform(0, tau)))
    return rings


def wave_group(name, waves, rings=(), fold=.45, fold_width=.3):
    """Geometry Nodes: Gerstner displacement on the frame clock and a `foam` point attribute
    from the Jacobian determinant of the horizontal displacement (foam where it folds)."""
    group = bpy.data.node_groups.new(name, "GeometryNodeTree")
    group.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    group.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    n = Nodes(group)
    gin, gout = n.new("NodeGroupInput"), n.new("NodeGroupOutput")
    pos = n.new("GeometryNodeInputPosition").outputs[0]
    frame = n.new("GeometryNodeInputSceneTime").outputs["Frame"]
    t = n.math("DIVIDE", n.math("SUBTRACT", frame, 1), loop_frames())
    disp, jac = (0, 0, 0), (0, 0, 0)            # displacement and (Jxx, Jyy, Jxy)
    for w in waves:
        dx, dy = w["dir"]
        k, a, q = w["k"], w["amp"], w["chop"]
        theta = n.math("ADD", n.math("MULTIPLY_ADD", t, -tau * w["n"], n.vec("DOT_PRODUCT", pos, (k * dx, k * dy, 0))),
                       w["phase"])
        s, c = n.math("SINE", theta), n.math("COSINE", theta)
        disp = n.vec("MULTIPLY_ADD", s, (-q * a * dx, -q * a * dy, 0), disp)
        disp = n.vec("MULTIPLY_ADD", c, (0, 0, a), disp)
        jac = n.vec("MULTIPLY_ADD", c, (-q * k * a * dx * dx, -q * k * a * dy * dy, -q * k * a * dx * dy), jac)
    for r in rings:
        k, q, decay = r["k"], r["chop"], r["decay"]
        rel = n.vec("MULTIPLY", n.vec("SUBTRACT", pos, (*r["center"], 0)), (1, 1, 0))
        dist = n.math("MAXIMUM", n.vec("LENGTH", rel), .01)
        unit = n.vec("SCALE", rel, scale=n.math("DIVIDE", 1, dist))
        ux, uy, _ = n.split(unit)
        theta = n.math("ADD", n.math("MULTIPLY_ADD", t, -tau * r["n"], n.math("MULTIPLY", dist, k)), r["phase"])
        s, c = n.math("SINE", theta), n.math("COSINE", theta)
        # Amplitude decays outward and tapers inside the core, under the falling sheet.
        amp = n.math("MULTIPLY", n.math("EXPONENT", n.math("MULTIPLY", dist, -1 / decay)),
                     n.math("MULTIPLY", n.remap(dist, 0, r["core"], smooth=True), r["amp"]))
        f = n.math("MULTIPLY", n.math("MULTIPLY", amp, s), -q)                    # radial shift
        fp = n.math("MULTIPLY", n.math("MULTIPLY", amp, n.math("MULTIPLY_ADD", c, k, n.math("MULTIPLY", s, -1 / decay))), -q)
        disp = n.vec("MULTIPLY_ADD", f, unit, disp)
        disp = n.vec("MULTIPLY_ADD", n.math("MULTIPLY", amp, c), (0, 0, 1), disp)
        # d(f r^)/dx: f' r^ r^T + (f / r)(I - r^ r^T)
        fr = n.math("DIVIDE", f, dist)
        d = n.math("SUBTRACT", fp, fr)
        jxx = n.math("MULTIPLY_ADD", d, n.math("MULTIPLY", ux, ux), fr)
        jyy = n.math("MULTIPLY_ADD", d, n.math("MULTIPLY", uy, uy), fr)
        jxy = n.math("MULTIPLY", d, n.math("MULTIPLY", ux, uy))
        jac = n.vec("ADD", jac, n.xyz(jxx, jyy, jxy))
    jxx, jyy, jxy = n.split(jac)
    det = n.math("MULTIPLY_ADD", n.math("ADD", jxx, 1), n.math("ADD", jyy, 1), n.math("MULTIPLY", n.math("MULTIPLY", jxy, jxy), -1))
    foam = n.remap(det, fold, fold - fold_width)
    store = n.new("GeometryNodeStoreNamedAttribute", data_type="FLOAT", domain="POINT")
    n.links.new(gin.outputs[0], store.inputs["Geometry"])
    store.inputs["Name"].default_value = "foam"
    n.links.new(foam, store.inputs["Value"])
    move = n.new("GeometryNodeSetPosition")
    n.links.new(store.outputs[0], move.inputs["Geometry"])
    n.feed(move.inputs["Offset"], disp)
    n.links.new(move.outputs[0], gout.inputs[0])
    return group


def set_waves(obj, waves, rings=()):
    """(Re)build the object's wave modifier and keep its components on the object as JSON."""
    obj["fa_waves"] = json.dumps({"waves": waves, "rings": list(rings)})
    old = obj.modifiers.get("Waves")
    if old is not None:
        group = old.node_group
        obj.modifiers.remove(old)
        if group is not None and not group.users:
            bpy.data.node_groups.remove(group)
    mod = obj.modifiers.new("Waves", "NODES")
    mod.node_group = wave_group(obj.name + " waves", waves, rings)
    return mod


def ring_patch(pool, holder, rings, reach=4.):
    """The pool's surface where rings run, with the pool's waves and the rings, under `holder`
    (the fall's moving root): it plays in the fall's layer over the pool, so the rings stop with
    the fall. Faces past `reach` decay lengths of every ring stay out: rings there are under 2%
    of their height, so the patch's edge matches the pool it covers."""
    name = holder.name.split("/")[0] + "/rings"
    patch = bpy.data.objects.get(name)
    if patch is None:
        patch = bpy.data.objects.new(name, pool.data.copy())
        holder.users_collection[0].objects.link(patch)
        patch.parent = holder
        patch["fa_depth"] = pool["fa_depth"]
        patch["fa_ring_patch"] = pool.name
    bm = bmesh.new()
    bm.from_mesh(pool.data)
    far = [f for f in bm.faces if all((f.calc_center_median().xy - Vector(r["center"])).length > reach * r["decay"]
                                      for r in rings)]
    bmesh.ops.delete(bm, geom=far, context="FACES")
    bm.to_mesh(patch.data)
    bm.free()
    patch.matrix_world = pool.matrix_world.copy()
    set_waves(patch, json.loads(pool["fa_waves"])["waves"], rings)
    return patch


def add_impact(objects, world_point, width, seed=0, holder=None):
    """A fall lands in a physical pool: rings centred on the impact. With a holder (the fall's
    moving root, when the fall shares the pool's clock in another layer) they go on a patch of
    the pool that plays with the fall; without one, into the pool's own waves."""
    bpy.context.view_layer.update()
    for obj in objects:
        if "fa_waves" not in obj:
            continue
        local = obj.matrix_world.inverted() @ world_point
        patch = bpy.data.objects.get(holder.name.split("/")[0] + "/rings") if holder else None
        data = json.loads((patch or obj)["fa_waves"])
        depth = obj.get("fa_depth", .15)
        rings = data["rings"] + impact_rings((local.x, local.y), depth, seed + len(data["rings"]),
                                             core=max(.08, width * .18))
        if holder is None:
            set_waves(obj, data["waves"], rings)
        else:
            ring_patch(obj, holder, rings)
        return True
    return False


def grid(name, size, spacing, z):
    """A flat grid of quads, centred, at height z."""
    w, d = size
    nx, ny = max(2, round(w / spacing)), max(2, round(d / spacing))
    verts = [((i / nx - .5) * w, (j / ny - .5) * d, z) for j in range(ny + 1) for i in range(nx + 1)]
    faces = [(k, k + 1, k + nx + 2, k + nx + 1) for j in range(ny) for i in range(nx) for k in [j * (nx + 1) + i]]
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts, [], faces)
    data.update()
    for poly in data.polygons:
        poly.use_smooth = True
    return data


# ---------------------------------------------------------------------------------------------
# Parts
# ---------------------------------------------------------------------------------------------
def still(t):
    return (0, 0, 0), (0, 0, 0)


def sediment(b, kind, w, d, z, seed):
    """Bed material and a scatter of pebbles under the water."""
    from .wetlands import mottled
    colors = WATERS[kind]["bed"]
    bed = mottled("FA_Silt" + kind.title(), colors, 9, .85)
    rng = random.Random(seed)
    stone = "concrete"
    for i in range(round(w * d * 4)):
        size = rng.uniform(.035, .085)
        b.lump("pebble", (size * 1.3, size, size * .3),
               (rng.uniform(-.5, .5) * (w - .3), rng.uniform(-.5, .5) * (d - .3), z + size * .12),
               stone if i % 3 else bed, (0, 0, rng.uniform(0, tau)), seed=seed * 31 + i)
    return bed


def pool_surface(b, size, depth, kind, seed, steepness=None, wind=.6):
    """The moving water: a dense grid with Gerstner waves and the pool's water material."""
    root = b.empty("water")
    data = grid("water surface", size, .022, SURFACE)
    obj = b.add("water surface", data, "concrete" if b.blockout else pool_material(kind), parent=root)
    obj["fa_depth"] = depth
    if not b.blockout:
        set_waves(obj, wind_waves(seed, depth, wind=wind, **({} if steepness is None else dict(steepness=steepness))))
    return root


def cistern(b, p):
    """Open-channel settling pool with a sediment bed seen through transmissive water."""
    from .wetlands import mottled
    w, d = p["size"]
    if min(w, d) < .52:
        raise ValueError("cistern needs at least .52 m across both axes")
    kind = "raw" if p.get("raw") else "clear"
    floor = .04
    wet = mottled("FA_Tidemark", [(.018, .023, .008), (.062, .073, .034), (.16, .14, .087)], 8, .75)
    bed = "concrete" if b.blockout else sediment(b, kind, w - .24, d - .24, floor, p.get("seed", 17))
    b.rbox("bed", (w, d, floor), (0, 0, floor / 2), bed, .12)
    top = .225
    for s in (-1, 1):
        for a, c, x, y in [(w, .12, 0, s * (d - .12) / 2), (.12, d - .24, s * (w - .12) / 2, 0)]:
            b.box("lining", (a, c, top - floor), (x, y, (top + floor) / 2), wet)
            b.box("coping", (a, c, .065), (x, y, .238), "concrete")
    root = pool_surface(b, (w - .19, d - .19), SURFACE - floor, kind, p.get("seed", 17),
                        p.get("chop"), p.get("wind", .6))
    return {"body": ((-w / 2, -d / 2, 0), (w / 2, d / 2, .27)), "motions": [dict(obj=root, kind="func", fn=still)]}


def basin(b, p):
    """The older open basin, with physical water: concrete rims and a pebbled bed."""
    w, d = p["size"]
    floor = .05
    kind = "raw" if p.get("raw") else "clear"
    bed = "concrete" if b.blockout else sediment(b, kind, w - .24, d - .24, floor, p.get("seed", 13))
    b.box("bed", (w, d, floor), (0, 0, floor / 2), bed)
    for sign in (-1, 1):
        b.box("rim", (w, .12, .27 - floor), (0, sign * (d - .12) / 2, (.27 + floor) / 2), "concrete")
        b.box("side", (.12, d - .24, .27 - floor), (sign * (w - .12) / 2, 0, (.27 + floor) / 2), "concrete")
    root = pool_surface(b, (w - .19, d - .19), SURFACE - floor, kind, p.get("seed", 13), p.get("chop"))
    return {"motions": [dict(obj=root, kind="func", fn=still)]}


def sheet_mesh(name, width, height, reach_, across=None, steps=30):
    """Ballistic sheet from the lip (y = 0, z = height) to the pool (y = -reach, z = 0), with a
    'flow' UV: across the sheet and down its arc, both in metres."""
    across = across or max(8, round(width * 24))
    pts = []
    for j in range(steps + 1):
        s = j / steps
        pts.append((-reach_ * s, height * (1 - s * s)))
    arc = [0.]
    for (y0, z0), (y1, z1) in zip(pts, pts[1:]):
        arc.append(arc[-1] + math.hypot(y1 - y0, z1 - z0))
    verts, uvs = [], []
    for j, (y, z) in enumerate(pts):
        s = j / steps
        span = width * (1 - .07 * math.sin(math.pi * s))     # gathers a little as it falls
        for i in range(across + 1):
            u = i / across - .5
            verts.append((u * span, y, z))
            uvs.append((u * width, arc[j]))
    faces = [(k, k + across + 1, k + across + 2, k + 1) for j in range(steps) for i in range(across)
             for k in [j * (across + 1) + i]]
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts, [], faces)
    data.update()
    layer = data.uv_layers.new(name="flow")
    for loop in data.loops:
        layer.data[loop.index].uv = uvs[loop.vertex_index]
    for poly in data.polygons:
        poly.use_smooth = True
    return data, arc[-1]


def falling_water(b, root, width, height, reach_, thickness=.025):
    """A transmissive falling sheet and the churned foam where it lands, both under root."""
    data, length = sheet_mesh("sheet", width, height, reach_)
    sheet = b.add("sheet", data, "concrete" if b.blockout else sheet_material(length), parent=root)
    solid = sheet.modifiers.new("Thickness", "SOLIDIFY")
    solid.thickness, solid.offset = thickness, 0
    sheet["fa_frost"] = "fall"
    half, reach_out = width / 2, .5
    foam = grid("wake", (width + 2 * reach_out, reach_out + .25), .05, 0)
    for v in foam.vertices:
        v.co.y += -reach_out / 2 + .125                        # from .25 upstream to reach downstream
    wake = b.add("wake", foam, "concrete" if b.blockout else foam_material(half, reach_out), parent=root)
    wake.location = (0, -reach_, .012)
    wake["fa_frost"] = "splash"
    wake.visible_shadow = False
    return sheet, wake


def cascade(b, p):
    """Physical fall over a sill: a streaked transmissive sheet and foam drawn at the impact."""
    from .hydraulics import reach
    h, w = p["height"], p["width"]
    if min(h, w) <= 0:
        raise ValueError("cascade needs positive width and height")
    r = reach(h)
    b.box("sluice", (w + .18, .28, .23), (0, .2, h + .042), "steel")
    b.box("sill", (w + .13, .31, .064), (0, .14, h - .05), "copper")
    for side in (-1, 1):
        b.box("cheek", (.065, .32, .14), (side * (w + .06) / 2, .14, h), "iron")
    root = b.empty("flow")
    falling_water(b, root, w, h, r)
    return {"motions": [dict(obj=root, kind="func", fn=still)]}


def spillway(b, p):
    """The older spillway lip with a physical sheet in place of separate jets."""
    from .hydraulics import reach
    h, w = p["height"], p["width"]
    if min(w, h) <= 0:
        raise ValueError("spillway needs positive width and height")
    b.box("lip", (w + .14, .34, .09), (0, .16, h - .055), "iron")
    b.box("slot", (w + .06, .13, .23), (0, .23, h + .05), "rubber")
    root = b.empty("flow")
    falling_water(b, root, w, h, reach(h), thickness=.02)
    return {"motions": [dict(obj=root, kind="func", fn=still)]}
