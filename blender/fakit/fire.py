"""Animated fire for furnace mouths: flame tongues that rise and boil, looping on the spec's loop.

A furnace_mouth puts a card of flame over its dark opening, in the Fire collection. The compiler
renders that collection as an animated glow layer (draw_as_glow), a working visualisation like
vanilla's furnace fire, held out by the solids so masonry in front still hides it. The flame is
emission colour on black: the glow pass adds it, the lit passes never see it, and the mouth's
steady ember glow stays in the still glow layer under it.

Time is water.py's loop clock, t = (frame - 1) / loop. The tongues are noise carried upward
(`flowing`: a whole number of cross-fades per loop) and boiling in place (`drifting`: time runs
round a circle in 4D noise), so the last frame leads into the first.
"""
import zlib

import bpy

from .water import Nodes, clock, drifting, flowing

# Colour by flame intensity (linear RGB): deep red at the tips, orange, then the yellow core over
# the coals. Little blue even in the core: it adds onto the mouth's steady orange embers, and in
# game vanilla's furnace fire stays a saturated yellow-orange (about 0.9, 0.67, 0.21 in sRGB).
RAMP = ((0.0, (0.0, 0.0, 0.0)), (0.12, (0.2, 0.01, 0.0)), (0.35, (0.75, 0.12, 0.008)),
        (0.6, (0.95, 0.33, 0.025)), (0.85, (1.0, 0.55, 0.08)), (1.0, (1.0, 0.75, 0.18)))
STRENGTH = 1.2          # emission: the core reaches about 1.0 in the glow pass
RISE = 4.0              # opening heights the tongues climb in one loop
CYCLES = 1              # cross-fades of the rising noise per loop (its pattern repeats every one)
TONGUES = 3.2           # tongues across the opening


def flame_material(name, width, height, seed=0.0):
    """Looping flame on a card `width` x `height` m, in the card's own x (across) and z (up)."""
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    n = Nodes(nt)
    t = clock(n)
    coord = n.new("ShaderNodeTexCoord").outputs["Object"]
    x, _, z = n.split(coord)
    u = n.math("ADD", n.math("DIVIDE", x, width), 0.5)            # 0 .. 1 across the opening
    h = n.math("ADD", n.math("DIVIDE", z, height), 0.5)           # 0 at the coals .. 1 at the top
    rise = flowing(n, coord, (0.0, 0.0, 1.0), t, CYCLES, RISE * height / CYCLES,
                   (TONGUES / width, 1.0, 1.6 / height), seed=seed, detail=2.0)
    boil = drifting(n, coord, t, 4.0 / height, 1.2, seed=seed + 5.3, detail=2.0)
    field = n.math("MULTIPLY_ADD", rise, 0.75, n.math("MULTIPLY", boil, 0.25))     # about 0.5 +- 0.15
    # bright over the coals, thinning into separate tongues toward the top
    lift = n.math("MULTIPLY_ADD", n.math("SUBTRACT", field, 0.5), 2.0, n.math("MULTIPLY_ADD", h, -0.95, 1.05))
    side = n.remap(n.math("MINIMUM", u, n.math("SUBTRACT", 1.0, u)), 0.0, 0.14, smooth=True)
    level = n.math("MULTIPLY", n.remap(lift, 0.35, 0.85), side)
    ramp = n.new("ShaderNodeValToRGB")
    n.feed(ramp.inputs["Fac"], level)
    els = ramp.color_ramp.elements
    while len(els) < len(RAMP):
        els.new(0.5)
    for el, (pos, col) in zip(els, RAMP):
        el.position, el.color = pos, (*col, 1.0)
    emit = n.new("ShaderNodeEmission")
    n.feed(emit.inputs["Color"], ramp.outputs["Color"])
    emit.inputs["Strength"].default_value = STRENGTH                  # unlinked: the rig scales it per pass
    out = n.new("ShaderNodeOutputMaterial")
    n.feed(out.inputs["Surface"], emit.outputs[0])
    mat["fa_glow"] = True
    mat.diffuse_color = (*RAMP[-2][1], 1.0)
    return mat


def flame_card(b, name, width, height, loc):
    """A flame card facing the camera (-y) in front of an opening; its material is seeded by part."""
    me = bpy.data.meshes.new(f"{b.part_id}/{name}")
    w, h = width / 2, height / 2
    me.from_pydata([(-w, 0, -h), (w, 0, -h), (w, 0, h), (-w, 0, h)], [], [(0, 1, 2, 3)])
    o = b.add(name, me, None, loc)
    seed = (zlib.crc32(b.part_id.encode()) % 997) * 0.731
    me.materials.append(flame_material(f"FA_Flame/{b.part_id}", width, height, seed))
    return o
