"""Looping process details. Each motion lives in its part's local space."""
import math
import random

import bpy

from . import water as physical
from .hydraulics import reach, SURFACE


def pigment(name, rgb, roughness=.6):
    if name not in bpy.data.materials:
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        mat.diffuse_color = (*rgb, 1)
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        bsdf.inputs["Base Color"].default_value = mat.diffuse_color
        bsdf.inputs["Roughness"].default_value = roughness
    return name


def motion(obj, fn, **kwargs):
    return dict(obj=obj, kind="func", fn=fn, **kwargs)


def planter(b, p):
    """Rosettes and trailing ivy pivot at the stem, with staggered gusts."""
    rng = random.Random(p.get("seed", 0))
    width, drop = p.get("width", 1), p.get("drop", .65)
    greens = [pigment(f"FA_Leaf{i}", rgb) for i, rgb in enumerate(
        [(.054, .109, .016), (.15, .24, .035), (.31, .39, .063), (.094, .17, .023)])]
    motions = []
    count = max(2, round(width * 4))
    for i in range(count):
        x = width * ((i + .5) / count - .5)
        pivot = b.empty("root")
        phase = rng.uniform(-.6, .6) + x * 1.7
        length = drop * rng.uniform(.22, 1)
        for j in range(10):
            angle = j * 2.4
            r = rng.uniform(.06, .21)
            b.lump("blade", (r * 1.9, .109, .05),
                   (r * math.cos(angle), r * math.sin(angle), .055 + rng.random() * .09),
                   rng.choice(greens), (0, rng.uniform(-.85, .14), angle), j, pivot)
        for j in range(round(length / .073)):
            b.lump("ivy", (.18, .08, .16), ((-1)**j * .046, -.085, -.073 * j),
                   rng.choice(greens), (0, (-1)**j * .59, 0), j, pivot)

        def sway(t, x=x, phase=phase):
            a = math.tau * t + phase
            return (x, 0, 0), (.046 * math.cos(a), .106 * math.sin(a), .12 * math.sin(a))

        motions.append(motion(pivot, sway))
    return {"motions": motions}


def basin(b, p):
    if p.get("surface") == "physical":
        return physical.basin(b, p)
    w, d = p["size"]
    water = pigment("FA_Pool", (.026, .106, .077), .19)
    b.box("bed", (w, d, .12), (0, 0, .06), "concrete")
    b.box("surface", (w-.18, d-.18, .08), (0, 0, SURFACE-.04), water)
    for sign in (-1, 1):
        b.box("rim", (w, .12, .21), (0, sign*(d-.12)/2, .165), "concrete")
        b.box("side", (.12, d-.24, .21), (sign*(w-.12)/2, 0, .165), "concrete")
    rng = random.Random(13)
    for i in range(round(w*d*14)):
        b.lump("ripple", (rng.uniform(.07, .26), .044, .014),
               (rng.uniform(-1, 1)*(w/2-.17), rng.uniform(-1, 1)*(d/2-.17), .19),
               pigment("FA_Reflection", (.083, .245, .183), .26), seed=i)


def spillway(b, p):
    """Origin at lower pool level under lip. Tracers follow a ballistic arc."""
    if p.get("surface") == "physical":
        return physical.spillway(b, p)
    h, w = p["height"], p["width"]
    if min(w, h) <= 0:
        raise ValueError("spillway needs positive width and height")
    distance = reach(h)
    b.box("lip", (w+.14, .34, .09), (0, .16, h-.055), "iron")
    b.box("slot", (w+.06, .13, .23), (0, .23, h+.05), "rubber")
    rng = random.Random(17)
    foam = pigment("FA_Foam", (.55, .79, .69), .24)
    motions = []
    reflection = pigment("FA_Reflection", (.083, .245, .183), .26)
    n = max(3, round(w/.064))
    for i in range(n):
        x = w * ((i+.5)/n-.5)
        r = distance * rng.uniform(.91, 1.09)
        color = pigment("FA_Jet", (.049, .225, .18), .21) if i%3 else reflection
        b.curve("jet", [(x, -r*j/12, h*(1-(j/12)**2)) for j in range(13)], w/n*.61, color)
        phase = rng.random()
        fleck = b.lump("streak", (.048, .045, .14), mat=foam, seed=i)

        def fall(t, x=x, r=r, phase=phase):
            u = (phase + t * 2) % 1
            return (x, -r*u-.036, h*(1-u*u)), (-math.atan2(r, 2*h*u), 0, 0)

        motions.append(motion(fleck, fall))
        bubble = b.lump("froth", (.18, .2, .115), mat=foam, seed=i)

        def splash(t, x=x, r=r, phase=phase):
            a = math.tau * (3*t+phase)
            return (x, -r-.05*math.sin(a), .024+.042*math.cos(a)), (0, a, 0)

        motions.append(motion(bubble, splash))
    return {"motions": motions}


def steam(b, p):
    """Soft, translucent wisps. Size goes to zero at the phase wrap."""
    name = pigment("FA_Mist", (.82, .83, .77))
    mat = bpy.data.materials[name]
    tree = mat.node_tree
    if not tree.nodes.get("Mist noise"):
        noise = tree.nodes.new("ShaderNodeTexNoise")
        noise.name = "Mist noise"
        noise.inputs["Scale"].default_value = 3
        opacity = tree.nodes.new("ShaderNodeMath")
        opacity.operation = 'MULTIPLY'
        facing = tree.nodes.new("ShaderNodeLayerWeight")
        facing.inputs["Blend"].default_value = .25
        fade = tree.nodes.new("ShaderNodeMath")
        fade.operation = "SUBTRACT"
        fade.inputs[0].default_value = 1
        tree.links.new(facing.outputs["Facing"], fade.inputs[1])
        tree.links.new(fade.outputs[0], opacity.inputs[1])
        tree.links.new(noise.outputs["Fac"], opacity.inputs[0])
        tree.links.new(opacity.outputs[0], tree.nodes.get("Principled BSDF").inputs["Alpha"])
    motions = []
    for i in range(7):
        puff = b.lump("mist", (.52, .51, .61), mat=name, seed=i)
        puff.visible_shadow = False
        puff.modifiers.new("Diffuse edges", "SUBSURF").render_levels = 2
        for face in puff.data.polygons:
            face.use_smooth = True

        def drift(t, phase=i/7):
            u = (t+phase) % 1
            return (.42*u*u+.07*math.sin(9*u), .05*math.cos(13*u), u*p["height"]), (0, u, 3*u)

        def scale(t, phase=i/7):
            u = (t+phase) % 1
            return .001 + (.45 + u) * math.sin(math.pi*u)**.55

        motions.append(motion(puff, drift, scale=scale))
    return {"motions": motions}
