"""Factorio-kit part library.

Each builder takes (b, p): a geo.Builder for the part and the part's spec dict (with defaults
already applied by the compiler). It creates objects in the part's local frame:

    x = east, y = north, z = up; centred on x/y, bottom at z = 0, front facing south (-y).

Builders return a dict that may contain:
    "body":    (lo, hi) box other parts attach to (default: bounds of all objects)
    "motions": list of motion records the compiler keyframes (see motion.py)
    "notes":   strings for the build report

Sizes are in metres (1 m = 1 tile). Defaults are tuned so a part reads at 64 px per tile:
anything thinner than about 4 cm disappears, so trims and rivets are at least that big.
"""
import math
import random
import zlib

import bpy
import numpy as np
from mathutils import Vector
from . import living, wetlands, reclamation, understory, organics

from .geo import add_bevel, add_solidify, resolve_material, rrect, set_smooth


def resolve(b, key):
    return resolve_material(key, b.blockout, b.roles)

# ---------------------------------------------------------------------------------------------
# Defaults per part type. The compiler merges these under the spec's own keys.
# ---------------------------------------------------------------------------------------------
DEFAULTS = {
    "rotary_drum": {"radius": 1, "length": 2.84, "turns": -.125, "sectors": 8, "teeth": 48, "paint": "@paint"},
    "chipper": {"size": [1.6, 1.5, 1], "sticks": 12, "seed": 1, "turns": .5, "paint": "@paint"},
    "mulch_heap": {"size": [1.3, .9, .38], "clods": 175, "seed": 1},
    "granular_fall": {"width": .7, "height": .65, "reach": .48, "cycles": 3, "count": 46, "seed": 1},
    "plinth":    {"size": None, "height": 0.16, "paint": "@deck", "trim": "@trim", "bolts": True, "plates": 0.0,
                  "corner": 0.3},
    "housing":   {"size": [2.0, 2.0, 1.2], "paint": "@paint", "frame": "@frame", "roof_paint": "@paint", "panels": "riveted",
                  "roof": "lip", "louvres": [], "hatch": None, "mask": False, "greebles": 0, "corner": 0.15,
                  "corner_style": "round", "batter": 0.0},
    "tank":      {"radius": 0.7, "height": 1.6, "paint": "@light", "bands": 3, "top": "dome", "ladder": False,
                  "axis": "z"},
    "hopper":    {"top": [1.4, 1.4], "bottom": [0.5, 0.5], "height": 0.9, "legs": 0.5, "paint": "@frame",
                  "load": "@ore", "fill": 0.8, "chunks": 70, "heap": 0.0, "corner": 0.08},
    "chimney":   {"radius": 0.22, "height": 2.0, "paint": "@frame", "bands": 3, "cap": True, "glow": False},
    "pipe":      {"path": None, "radius": 0.25, "paint": "pipe", "flanges": True, "bend": None},
    "port":      {"side": "south", "offset": 0.0, "length": 0.85, "height": 0.33, "radius": 0.315},
    "beam":      {"from": None, "to": None, "size": 0.12, "paint": "@metal"},
    "lamp":      {"color": "green", "size": 0.16},
    "louvre":    {"size": [0.8, 0.5], "slats": 5, "paint": "@metal"},
    "motor":     {"radius": 0.28, "length": 0.75, "paint": "green"},
    "ladder":    {"height": 1.2, "width": 0.34, "paint": "@metal"},
    "railing":   {"length": 1.5, "height": 0.4, "posts": 4, "paint": "@trim"},
    "furnace_mouth": {"size": [0.7, 0.5], "color": "orange", "paint": "@metal"},
    "mask_panel": {"size": [0.8, 0.5]},
    "cable":     {"path": None, "radius": 0.025, "paint": "rubber", "shape": "drape", "slack": 0.04, "pin": "all",
                  "stiffness": 0.3},
    "ammo_belt": {"path": None, "radius": 0.022, "length": 0.11, "pitch": 0.055, "paint": "brass", "link": "@frame",
                  "tip": "copper#8c5434", "shape": "drape", "slack": 0.04, "pin": "all", "stiffness": 0.5,
                  "twist": 0.0, "belt": "links", "strap": None, "jitter": 1.0},
    "valve":     {"radius": 0.14, "paint": "@accent"},
    "greebles":  {"area": [1.0, 1.0], "count": 6, "seed": 1},
    "mesh":      {"file": None, "size": 1.0, "paint": "@metal", "fit": "height", "orient": [0, 0, 0],
                  "weld": 0.002, "smooth": 30.0},
    # generic blocks, for shapes the library has no part for
    "box":       {"size": [1.0, 1.0, 0.5], "paint": "@paint", "bevel": 0.02, "corner": 0.0, "batter": 0.0},
    "cylinder":  {"radius": 0.3, "height": 0.6, "axis": "z", "paint": "@paint", "top_radius": None,
                  "bands": 0, "rims": False, "bolts": 0, "top": "flat", "band_paint": "@metal"},
    "frustum":   {"top": [0.8, 0.8], "bottom": [1.0, 1.0], "height": 0.4, "paint": "@paint"},
    # turrets and vehicles
    "wheel":     {"radius": 0.32, "width": 0.24, "paint": "@metal", "bolts": 6},
    "barrel":    {"length": 1.0, "radius": 0.07, "jacket": 0.11, "paint": "@metal", "muzzle": True},
    "pedestal":  {"radius": 0.75, "height": 0.45, "paint": "@frame", "trim": "@trim", "legs": 4, "gear_ring": True},
    # moving parts -----------------------------------------------------------------------------
    "fan":       {"radius": 0.45, "blades": 6, "turns": 0.5, "paint": "@metal", "blade_paint": "@frame"},
    "flywheel":  {"radius": 0.7, "width": 0.16, "spokes": 6, "turns": 1, "paint": "@accent", "stand": True,
                  "crank": 0.0},
    "gears":     {"teeth": [24, 12], "module": 0.06, "width": 0.1, "turns": 0.25, "paint": "@frame",
                  "spokes": 4, "angle": 0.0, "plate": True},
    "crank_press": {"radius": 0.42, "stroke": 0.3, "rod": 0.9, "ram": [0.5, 0.35, 0.3], "turns": 1,
                    "paint": "@paint", "wheel_paint": "@accent", "height": 2.0, "width": 1.2},
    "piston":    {"radius": 0.14, "length": 0.8, "stroke": 0.25, "cycles": 1, "phase": 0.0,
                  "paint": "@metal"},
    "conveyor":  {"length": 2.0, "width": 0.55, "height": 0.3, "spacing": 0.25, "pitches": None, "load": "@ore",
                  "paint": "@metal"},
    "rocker":    {"length": 1.0, "angle": 18.0, "cycles": 1, "phase": 0.0, "paint": "@accent"},
}

MOVING_TYPES = {"fan", "flywheel", "gears", "crank_press", "piston", "conveyor", "rocker",
                "rotary_drum", "chipper", "granular_fall"}


def _rng(p):
    # crc32, not hash(): Python salts str hashes per process, which made every build different
    return random.Random(zlib.crc32(f"{p['id']}:{p.get('seed', 0)}".encode()))


# ---------------------------------------------------------------------------------------------
# Shared detail helpers
# ---------------------------------------------------------------------------------------------
def rivet_row(b, name, start, end, n, face, r=0.028, mat="@metal"):
    """n rivet heads from start to end, sticking out of a face with outward normal `face`."""
    start, end = Vector(start), Vector(end)
    axis = {"-y": "y", "+y": "y", "-x": "x", "+x": "x", "+z": "z"}[face]
    for i in range(n):
        t = 0.5 if n == 1 else i / (n - 1)
        c = start.lerp(end, t)
        b.cyl(f"{name}{i}", r, 0.03, tuple(c), mat, axis=axis, verts=8, bevel=0.0)


def bolt_ring(b, name, center, radius, n, axis, r=0.025, mat="@metal", parent=None):
    for i in range(n):
        a = 2 * math.pi * (i + 0.5) / n
        if axis == "y":
            off = Vector((math.cos(a) * radius, 0, math.sin(a) * radius))
        elif axis == "x":
            off = Vector((0, math.cos(a) * radius, math.sin(a) * radius))
        else:
            off = Vector((math.cos(a) * radius, math.sin(a) * radius, 0))
        b.cyl(f"{name}{i}", r, 0.035, tuple(Vector(center) + off), mat, axis=axis, verts=6, bevel=0.0,
              parent=parent)


def flange(b, name, center, axis, r, mat="@metal", bolts=6, k=1.45, width=0.07):
    b.cyl(name, r * k, width, center, mat, axis=axis, verts=24, bevel=0.008)
    if bolts:
        bolt_ring(b, name + "_bolt", center, r * (k + 1) / 2, bolts, axis, r=0.018, mat=mat)


def ore_chunks(b, name, lo, hi, n, rng, mat="@ore", parent=None):
    """Irregular rounded lumps (ore, coal) scattered in a box."""
    for i in range(n):
        s = rng.uniform(0.07, 0.13)
        c = (rng.uniform(lo[0], hi[0]), rng.uniform(lo[1], hi[1]), rng.uniform(lo[2], hi[2]))
        rot = (rng.uniform(-0.4, 0.4), rng.uniform(-0.4, 0.4), rng.uniform(0, 6.3))
        b.lump(f"{name}{i}", (s, s * rng.uniform(0.75, 1.1), s * rng.uniform(0.55, 0.8)), c, mat, rot=rot,
               seed=rng.randrange(1 << 30), parent=parent)


# ---------------------------------------------------------------------------------------------
# Static parts
# ---------------------------------------------------------------------------------------------
def plinth(b, p):
    w, d = p["size"]
    h = p["height"]
    c = max(0.0, min(float(p["corner"]), w / 2 - 0.1, d / 2 - 0.1))
    b.rbox("slab", (w, d, h), (0, 0, h / 2), p["paint"], corner=c, batter=0.04, bevel=0.02)
    if p["trim"]:
        # hazard strip along the south edge and short returns on east/west
        b.box("trim_s", (w - 0.3, 0.04, h * 0.55), (0, -d / 2 + 0.035, h * 0.45), p["trim"], bevel=0.006)
        for sx in (-1, 1):
            b.box(f"trim_{'e' if sx > 0 else 'w'}", (0.04, d * 0.4, h * 0.55),
                  (sx * (w / 2 - 0.035), -d * 0.28, h * 0.45), p["trim"], bevel=0.006)
    if p["plates"]:
        # tread-plate deck: a grid of slightly raised plates with gaps that read as seams
        ps = float(p["plates"])
        nx, ny = max(1, round((w - 0.3) / ps)), max(1, round((d - 0.3) / ps))
        pw, pd = (w - 0.3) / nx, (d - 0.3) / ny
        for i in range(nx):
            for j in range(ny):
                cx, cy = -w / 2 + 0.15 + pw * (i + 0.5), -d / 2 + 0.15 + pd * (j + 0.5)
                ox, oy = abs(cx) + pw / 2 - (w / 2 - c), abs(cy) + pd / 2 - (d / 2 - c)
                if c and ox > 0 and oy > 0 and math.hypot(ox, oy) > c - 0.12:
                    continue                        # this plate would cross the rounded corner
                b.box(f"plate{i}_{j}", (pw - 0.04, pd - 0.04, 0.03),
                      (-w / 2 + 0.15 + pw * (i + 0.5), -d / 2 + 0.15 + pd * (j + 0.5), h + 0.015),
                      p["paint"], bevel=0.008)
        h += 0.03
    if p["bolts"]:
        for sx in (-1, 1):
            for sy in (-1, 1):
                k = 0.16 + c * 0.3
                b.cyl(f"anchor{sx}{sy}", 0.06, 0.05, (sx * (w / 2 - k), sy * (d / 2 - k), h + 0.02),
                      "@metal", verts=6, bevel=0.0)
    return {"body": ((-w / 2 + 0.04, -d / 2 + 0.04, 0), (w / 2 - 0.04, d / 2 - 0.04, h))}


def housing(b, p):
    """A painted machine body: panel seams, rivets, roof lip, louvres, hatch. `corner` rounds the
    vertical corners and `batter` leans the walls in (metres inset at the top): vanilla's bodies
    are rounded and battered, not CAD boxes, and that breaks the long straight lines."""
    w, d, h = p["size"]
    paint, frame = p["paint"], p["frame"]
    c = max(0.0, min(float(p["corner"]), w / 2 - 0.05, d / 2 - 0.05))
    bt = max(0.0, min(float(p["batter"]), w / 4, d / 4))
    tw, td = w - 2 * bt, d - 2 * bt                       # the top outline
    kc = c * min(tw / w, td / d)                          # corner radius at the top
    a = math.atan2(bt, h)                                 # wall lean

    def inset(z):                                         # how far a wall has moved in at height z
        return bt * min(1.0, max(0.0, z / h))
    sg = 1 if p["corner_style"] == "chamfer" else 6       # chamfered corners, as on assembling machines

    b.rbox("shell", (w, d, h), (0, 0, h / 2), paint, corner=c, batter=bt, bevel=0.025, seg=sg)
    if c < 0.05 and bt == 0:
        # corner posts (frame) a bit proud of the shell
        post = min(0.14, w * 0.08, d * 0.08)
        for sx in (-1, 1):
            for sy in (-1, 1):
                b.box(f"post{sx}{sy}", (post, post, h + 0.04),
                      (sx * (w / 2 - post * 0.35), sy * (d / 2 - post * 0.35), (h + 0.04) / 2), frame, bevel=0.012)
    # base skirt and roof rail
    b.rbox("skirt", (w + 0.06, d + 0.06, 0.12), (0, 0, 0.06), frame, corner=c + 0.03 if c else 0, bevel=0.015,
           seg=sg)
    if p["roof"] == "lip":
        b.rbox("roof_rim", (tw + 0.08, td + 0.08, 0.07), (0, 0, h + 0.035), frame, corner=kc + 0.04 if c else 0,
               bevel=0.012, seg=sg)
        b.rbox("roof", (tw - 0.02, td - 0.02, 0.1), (0, 0, h + 0.1), p["roof_paint"], corner=kc, batter=0.1,
               bevel=0.012, seg=sg)
        top = h + 0.15
    elif p["roof"] == "flat":
        b.rbox("roof", (tw + 0.06, td + 0.06, 0.06), (0, 0, h + 0.03), p["roof_paint"],
               corner=kc + 0.03 if c else 0, bevel=0.012, seg=sg)
        top = h + 0.06
    else:
        top = h
    # roof panel seams: raised strips that break the big lit plane into plates
    if p["panels"] and p["roof"] in ("lip", "flat"):
        nx = max(1, round(tw / 0.95))
        for i in range(1, nx):
            x = -tw / 2 + tw * i / nx
            b.box(f"roofseam_x{i}", (0.05, td - 0.3, 0.035), (x, 0, top + 0.012), frame, bevel=0.008)
        ny = max(1, round(td / 1.1))
        for j in range(1, ny):
            y = -td / 2 + td * j / ny
            b.box(f"roofseam_y{j}", (tw - 0.3, 0.05, 0.035), (0, y, top + 0.012), frame, bevel=0.008)
    # panel seams on the south and side faces (the ones the camera and sun see best)
    if p["panels"]:
        zc = h / 2 + 0.02
        n = max(1, round(w / 0.9))
        for i in range(1, n):
            x = -w / 2 + w * i / n
            if abs(x) > w / 2 - c - 0.05:
                continue
            b.box(f"seam_s{i}", (0.05, 0.03, h - 0.2), (x, -d / 2 + inset(zc) - 0.012, zc), frame,
                  rot=(-a, 0, 0), bevel=0.008)
        nd = max(1, round(d / 0.9))
        for i in range(1, nd):
            y = -d / 2 + d * i / nd
            if abs(y) > d / 2 - c - 0.05:
                continue
            for sx in (-1, 1):
                b.box(f"seam_{'e' if sx > 0 else 'w'}{i}", (0.03, 0.05, h - 0.2),
                      (sx * (w / 2 - inset(zc) + 0.012), y, zc), frame, rot=(0, -sx * a, 0), bevel=0.008)
        # belt rail round the body, following the rounded corners
        zr = h * 0.62
        b.rbox("rail", (w - 2 * inset(zr) + 0.03, d - 2 * inset(zr) + 0.03, 0.07), (0, 0, zr), frame,
               corner=c * (w - 2 * inset(zr)) / w + 0.015 if c else 0, bevel=0.01, seg=sg)
        if p["panels"] == "riveted":
            span = w / 2 - max(c, 0.09) - 0.05
            rn = max(3, int(2 * span / 0.22))
            for nm, z in (("rv_s_hi", h - 0.1), ("rv_s_lo", 0.2)):
                y = -d / 2 + inset(z) - 0.03
                rivet_row(b, nm, (-span, y, z), (span, y, z), rn, "-y")
            rivet_row(b, "rv_top_s", (-tw / 2 + 0.14, -td / 2 + 0.06, top + 0.012),
                      (tw / 2 - 0.14, -td / 2 + 0.06, top + 0.012), max(3, int(tw / 0.22)), "+z")
    # louvres: list of {face, at:[u, v], size:[w, h]}
    for i, lv in enumerate(p["louvres"] or []):
        _louvre_on_face(b, f"louvre{i}", p, lv, inset, a)
    if p["hatch"]:
        hw, hh = p["hatch"] if isinstance(p["hatch"], (list, tuple)) else (0.55, 0.8)
        zc = hh / 2 + 0.16
        y = -d / 2 + inset(zc) - 0.02
        b.rbox("hatch", (hw, 0.04, hh), (w * 0.28, y, zc), frame, corner=0.0, rot=(-a, 0, 0), bevel=0.012)
        b.box("hatch_handle", (0.05, 0.05, 0.16), (w * 0.28 + hw / 2 - 0.1, y - 0.04, zc), "@metal",
              rot=(-a, 0, 0), bevel=0.006)
        for z in (0.3, hh - 0.0):
            b.box(f"hinge{z}", (0.05, 0.06, 0.09), (w * 0.28 - hw / 2, -d / 2 + inset(z) - 0.04, z), "@metal",
                  rot=(-a, 0, 0), bevel=0.006)
    if p["mask"]:
        mw = min(w * 0.6, 1.4)
        zm = h * 0.8
        b.box("mask_band", (mw, 0.035, 0.22), (-w * 0.12, -d / 2 + inset(zm) - 0.02, zm), "mask", rot=(-a, 0, 0),
              bevel=0.008)
        md = min(0.5, td * 0.22)
        b.box("mask_band_top", (min(mw, tw - 2 * kc), md, 0.035), (-w * 0.12, -td / 2 + 0.05 + md / 2, top + 0.015),
              "mask", bevel=0.008)
    if p["greebles"]:
        greeble_area(b, "gr", (-tw / 2 + 0.25, -td / 2 + 0.25, top), (tw / 2 - 0.25, td / 2 - 0.25, top),
                     int(p["greebles"]), _rng(p))
    return {"body": ((-w / 2, -d / 2, 0), (w / 2, d / 2, top)), "batter": bt}


def _louvre_on_face(b, name, p, lv, inset=lambda z: 0.0, lean=0.0):
    w, d, h = p["size"]
    face = lv.get("face", "south")
    u, v = lv.get("at", [0, h / 2])
    lw, lh = lv.get("size", [0.7, 0.45])
    slats = lv.get("slats", max(3, int(lh / 0.09)))
    if face == "top":
        frame_c = Vector((u, v, h + 0.02))
        b.box(name + "_frame", (lw + 0.08, lh + 0.08, 0.05), tuple(frame_c), "@metal", bevel=0.01)
        for i in range(slats):
            yy = v - lh / 2 + lh * (i + 0.5) / slats
            b.box(f"{name}_slat{i}", (lw, lh / slats * 0.55, 0.04), (u, yy, h + 0.06), "@frame",
                  rot=(math.radians(35), 0, 0), bevel=0.004)
        return
    # vertical faces: build as if on the south face, then map (moved in and leaning with the wall)
    def m(x, y_out, z):
        y_out -= inset(z)
        if face == "south":
            return (x, -d / 2 - y_out, z)
        if face == "north":
            return (-x, d / 2 + y_out, z)
        if face == "east":
            return (w / 2 + y_out, x, z)
        return (-w / 2 - y_out, -x, z)
    rz = {"south": 0, "north": math.pi, "east": math.pi / 2, "west": -math.pi / 2}[face]
    # a rounded frame, like vanilla's vents
    rc = min(lw, lh) * 0.3
    b.rbox(name + "_frame", (lw + 0.08, lh + 0.08, 0.05), m(u, 0.0, v), "@metal", corner=rc + 0.04,
           rot=(math.pi / 2 - lean, 0, rz), bevel=0.01)
    b.rbox(name + "_back", (lw, lh, 0.03), m(u, -0.01, v), "rubber", corner=rc, rot=(math.pi / 2 - lean, 0, rz),
           bevel=0.0)
    for i in range(slats):
        zz = v - lh / 2 + lh * (i + 0.5) / slats
        t = abs(zz - v) / (lh / 2)                  # slats shorten towards the rounded ends
        sw = lw - 2 * rc * (1 - math.sqrt(max(0.0, 1 - max(0.0, (t * lh / 2 - (lh / 2 - rc)) / rc) ** 2)))
        b.box(f"{name}_slat{i}", (sw, 0.03, lh / slats * 0.6), m(u, 0.03, zz), "@metal",
              rot=(math.radians(-30) - lean, 0, rz), bevel=0.004)


def greeble_area(b, name, lo, hi, n, rng):
    """Small boxes, junction boxes, drums, pipe stubs and valves scattered on a horizontal surface,
    turned to random angles: vanilla's machinery jumble is not aligned to the grid."""
    for i in range(n):
        x = rng.uniform(lo[0], hi[0])
        y = rng.uniform(lo[1], hi[1])
        z = lo[2]
        kind = rng.choice(["box", "drum", "stub", "jbox", "valve"])
        yaw = rng.uniform(0, math.pi)
        if kind == "box":
            s = (rng.uniform(0.15, 0.35), rng.uniform(0.12, 0.3), rng.uniform(0.08, 0.2))
            b.rbox(f"{name}{i}", s, (x, y, z + s[2] / 2), rng.choice(["@metal", "@frame"]), corner=0.03,
                   rot=(0, 0, yaw), bevel=0.012)
        elif kind == "drum":
            rr, ln = rng.uniform(0.05, 0.08), rng.uniform(0.14, 0.24)
            b.aligned_cyl(f"{name}{i}", rr, ln, (x, y, z + rr), (math.cos(yaw), math.sin(yaw), 0),
                          rng.choice(["@metal", "@light", "@frame"]), verts=20)
        elif kind == "stub":
            hh = rng.uniform(0.12, 0.3)
            b.cyl(f"{name}{i}", 0.06, hh, (x, y, z + hh / 2), "copper", verts=16)   # vanilla's brass/copper pipe cluster
            b.cyl(f"{name}{i}c", 0.085, 0.04, (x, y, z + hh), "@metal", verts=16)
        elif kind == "jbox":
            b.box(f"{name}{i}", (0.2, 0.14, 0.18), (x, y, z + 0.09), "green", rot=(0, 0, yaw * 0.3), bevel=0.012)
            b.box(f"{name}{i}l", (0.06, 0.03, 0.06), (x - 0.05, y - 0.075, z + 0.12), "lamp_green",
                  rot=(0, 0, yaw * 0.3), bevel=0.0)
        else:
            b.cyl(f"{name}{i}", 0.04, 0.16, (x, y, z + 0.08), "@metal", verts=12)
            b.torus(f"{name}{i}w", 0.08, 0.018, (x, y, z + 0.17), "@accent")


def greebles(b, p):
    aw, ad = p["area"]
    greeble_area(b, "g", (-aw / 2, -ad / 2, 0), (aw / 2, ad / 2, 0), int(p["count"]), _rng(p))
    return {"body": ((-aw / 2, -ad / 2, 0), (aw / 2, ad / 2, 0.2))}


def _lying_tank(b, p):
    """Tank on its side, along x or y (`height` is its length): domed ends, bands, two saddles and
    a manway on top. Vanilla machines lay tanks across their roofs and beside their bodies."""
    r, L, ax = p["radius"], p["height"], p["axis"]
    zc = r + 0.12
    along = (1, 0, 0) if ax == "x" else (0, 1, 0)

    def at(t, z=zc):                                # point t metres along the axis
        return (along[0] * t, along[1] * t, z)
    b.aligned_cyl("shell", r, L, at(0), along, p["paint"], verts=48, bevel=0.01)
    for s in (-1, 1):
        b.aligned_cyl(f"end{s}", r * 0.97, r * 0.3, at(s * (L / 2 + r * 0.15)), along, p["paint"], verts=48,
                      bevel=0.0)
        o = b.objects[-1]
        me = o.data                                 # taper the end cap into a shallow dome
        for v in me.vertices:
            if v.co.z * s > 0:
                v.co.x *= 0.45
                v.co.y *= 0.45
        b.aligned_cyl(f"endring{s}", r + 0.02, 0.05, at(s * L / 2), along, "@metal", verts=48, bevel=0.006)
    for i in range(p["bands"]):
        t = -L / 2 + L * (i + 1) / (p["bands"] + 1)
        b.aligned_cyl(f"band{i}", r + 0.022, 0.06, at(t), along, "@metal", verts=48, bevel=0.006)
    for k, s in enumerate((-1, 1)):                 # saddles
        t = s * L * 0.3
        sw = (0.14, r * 1.6) if ax == "x" else (r * 1.6, 0.14)
        b.rbox(f"saddle{k}", (sw[0], sw[1], zc), (along[0] * t, along[1] * t, zc / 2), "@frame", corner=0.03,
               bevel=0.01)
    b.cyl("manway", 0.14, 0.1, (0, 0, zc + r + 0.03), "@metal", verts=24)
    bolt_ring(b, "manway_bolt", (0, 0, zc + r + 0.08), 0.1, 8, "z", r=0.014)
    ext = L / 2 + r * 0.3
    hx, hy = (ext, r) if ax == "x" else (r, ext)
    return {"body": ((-hx, -hy, 0), (hx, hy, zc + r + 0.08))}


def tank(b, p):
    if p["axis"] in ("x", "y"):
        return _lying_tank(b, p)
    r, h = p["radius"], p["height"]
    b.cyl("base_ring", r + 0.06, 0.1, (0, 0, 0.05), "@metal", verts=48)
    b.cyl("shell", r, h, (0, 0, h / 2 + 0.05), p["paint"], verts=48, bevel=0.01)
    for i in range(p["bands"]):
        z = 0.05 + h * (i + 1) / (p["bands"] + 1)
        b.cyl(f"band{i}", r + 0.025, 0.06, (0, 0, z), "@metal", verts=48, bevel=0.006)
    top = h + 0.05
    if p["top"] == "dome":
        b.cyl("dome", r * 0.97, r * 0.35, (0, 0, top + r * 0.175), p["paint"], r2=r * 0.35, verts=48, bevel=0.0)
        b.cyl("manway", 0.16, 0.12, (0, 0, top + r * 0.35 + 0.06), "@metal", verts=24)
        bolt_ring(b, "manway_bolt", (0, 0, top + r * 0.35 + 0.12), 0.12, 8, "z", r=0.015)
        top += r * 0.35 + 0.12
    else:
        b.cyl("lid", r + 0.03, 0.06, (0, 0, top + 0.03), "@metal", verts=48)
        top += 0.06
    if p["ladder"]:
        _ladder(b, "ladder", h, 0.3, (0.0, -r - 0.06, 0.05))
    return {"body": ((-r, -r, 0), (r, r, top))}


def _ladder(b, name, h, width, base):
    x0, y0, z0 = base
    for sx in (-1, 1):
        b.box(f"{name}_rail{sx}", (0.04, 0.04, h), (x0 + sx * width / 2, y0, z0 + h / 2), "@metal", bevel=0.006)
    n = max(3, int(h / 0.22))
    for i in range(n):
        b.box(f"{name}_rung{i}", (width, 0.03, 0.03), (x0, y0, z0 + 0.15 + (h - 0.25) * i / (n - 1)), "@metal",
              bevel=0.0)


def ladder(b, p):
    _ladder(b, "l", p["height"], p["width"], (0, -0.05, 0))
    return {"body": ((-p["width"] / 2, -0.1, 0), (p["width"] / 2, 0.0, p["height"]))}


def railing(b, p):
    L, h = p["length"], p["height"]
    for i in range(p["posts"]):
        x = -L / 2 + L * i / max(1, p["posts"] - 1)
        b.box(f"post{i}", (0.04, 0.04, h), (x, 0, h / 2), "@metal", bevel=0.006)
    b.box("top", (L + 0.04, 0.045, 0.045), (0, 0, h), p["paint"], bevel=0.008)
    b.box("mid", (L, 0.03, 0.03), (0, 0, h * 0.5), "@metal", bevel=0.0)
    return {"body": ((-L / 2, -0.03, 0), (L / 2, 0.03, h))}


def hopper(b, p):
    tw, td = p["top"]
    bw, bd = p["bottom"]
    h, legs = p["height"], p["legs"]
    c = max(0.0, min(float(p["corner"]), bw / 2 - 0.02, bd / 2 - 0.02))
    o = b.rbox("bin", (bw, bd, h), (0, 0, legs + h / 2), p["paint"], corner=c, top=(tw, td), open_top=True)
    add_solidify(o, 0.04)
    if not b.blockout:
        add_bevel(o, 0.012)
    fill = p.get("fill", 0.8)                       # how full: 0 = empty, 1 = to the rim
    if p["load"] and fill > 0:
        zf = legs + h * fill
        k = fill                                    # walls taper: interpolate the size at that height
        fw, fd = bw + (tw - bw) * k - 0.1, bd + (td - bd) * k - 0.1
        b.rbox("fill", (fw, fd, 0.04), (0, 0, zf - 0.02), p["load"], corner=c * fw / bw, bevel=0.01)
        if p["heap"] > 0:                            # a mound of load above the fill line
            b.frustum("heap", (fw * 0.45, fd * 0.55), (fw, fd), p["heap"], (0, 0, zf), p["load"], bevel=0.0)
    zr = legs + h                                   # rim: a rolled lip round the open top
    kc = c * min(tw / bw, td / bd)
    b.curve("rim", [(x, y, zr) for x, y in rrect(tw + 0.04, td + 0.04, kc + 0.02, 4)], 0.04, "@metal",
            caps=False, cyclic=True)
    b.rbox("throat", (bw + 0.08, bd + 0.08, 0.12), (0, 0, legs + 0.02), "@metal", corner=c + 0.04 if c else 0,
           bevel=0.01)
    if legs > 0:
        for sx in (-1, 1):
            for sy in (-1, 1):
                b.box(f"leg{sx}{sy}", (0.08, 0.08, legs + h * 0.6),
                      (sx * (tw / 2 - 0.05), sy * (td / 2 - 0.05), (legs + h * 0.6) / 2), "@metal", bevel=0.01)
    if p["load"] and fill > 0:
        rng = _rng(p)
        zf = legs + h * fill
        hp = p["heap"]
        if hp > 0:                                  # lumps on the mound's slopes and top
            for i in range(int(fw * fd * p["chunks"])):
                u, v = rng.uniform(-0.92, 0.92), rng.uniform(-0.92, 0.92)
                # surface height: flat top inside the plateau, linear slope down to the rim
                t = max((abs(u) - 0.45) / 0.55, (abs(v) - 0.55) / 0.45, 0.0)
                sz = rng.uniform(0.07, 0.13)
                b.lump(f"ore{i}", (sz, sz * rng.uniform(0.75, 1.1), sz * rng.uniform(0.55, 0.8)),
                       (u * fw / 2, v * fd / 2, zf + hp * (1 - t)), p["load"],
                       rot=(rng.uniform(-0.4, 0.4), rng.uniform(-0.4, 0.4), rng.uniform(0, 6.3)),
                       seed=rng.randrange(1 << 30))
        else:
            ore_chunks(b, "ore", (-fw / 2 + 0.06, -fd / 2 + 0.06, zf), (fw / 2 - 0.06, fd / 2 - 0.06, zf + 0.04),
                       int(fw * fd * p["chunks"]), rng, mat=p["load"])
    top = legs + h + 0.04 + (max(0.0, h * fill + p["heap"] - h) if p["load"] else 0.0)
    return {"body": ((-tw / 2, -td / 2, 0), (tw / 2, td / 2, top))}


def chimney(b, p):
    r, h = p["radius"], p["height"]
    b.cyl("foot", r * 1.5, 0.12, (0, 0, 0.06), "@metal", verts=32)
    bolt_ring(b, "foot_bolt", (0, 0, 0.12), r * 1.3, 8, "z", r=0.02)
    b.cyl("stack", r, h, (0, 0, h / 2), p["paint"], verts=32, r2=r * 0.9, bevel=0.0)
    for i in range(p["bands"]):
        z = h * (i + 1) / (p["bands"] + 1)
        rr = r - (r * 0.1) * z / h
        b.cyl(f"band{i}", rr + 0.025, 0.05, (0, 0, z), "@metal", verts=32, bevel=0.004)
    top = h
    if p["cap"]:
        b.ring("cap", r * 0.9 + 0.05, 0.05, 0.12, (0, 0, h + 0.02), "@metal", verts=32)
        b.cyl("soot", r * 0.82, 0.02, (0, 0, h - 0.05), "rubber", verts=24, bevel=0.0)
        top = h + 0.08
    if p["glow"]:
        b.cyl("ember", r * 0.7, 0.02, (0, 0, h - 0.02), "lamp_orange", verts=24, bevel=0.0)
    return {"body": ((-r * 1.5, -r * 1.5, 0), (r * 1.5, r * 1.5, top)),
            "smoke": (0.0, 0.0, top), "hot": {"at": "bottom"}}


def bend_path(pts, bend, seg=6, runs=None):
    """Round every corner of a polyline with an arc of radius `bend` (shrunk where the legs are
    short). Returns the new points and, per corner, the two points where the arc starts and ends
    with their directions (for collars)."""
    out, joints = [pts[0]], []
    for i in range(1, len(pts) - 1):
        a, p, c = pts[i - 1], pts[i], pts[i + 1]
        d1, d2 = (p - a), (c - p)
        l1, l2 = d1.length, d2.length
        if l1 < 1e-6 or l2 < 1e-6:
            continue
        d1, d2 = d1 / l1, d2 / l2
        cosang = max(-1.0, min(1.0, d1.dot(d2)))
        theta = math.acos(cosang)                    # turning angle
        if theta < math.radians(5):
            out.append(p)
            continue
        t = min(bend * math.tan(theta / 2), 0.45 * l1, 0.45 * l2)
        t1, t2 = p - d1 * t, p + d2 * t
        if runs is not None:
            runs[i-1][1], runs[i][0] = t1, t2
        for k in range(seg + 1):                     # quadratic Bezier through the corner: close to an arc
            s = k / seg
            out.append(t1 * (1 - s) ** 2 + p * 2 * s * (1 - s) + t2 * s * s)
        joints += [(t1, d1), (t2, d2)]
    out.append(pts[-1])
    return out, joints


def pipe_joint(b, name, center, direction, r, ring, k, width=0.055, rust=False):
    """A bolted flange across a pipe: a ring with a bolt head standing on it every few pixels, and
    on a vanilla-coloured pipe a rust-brown sleeve either side, as the game's pipes carry."""
    d = Vector(direction).normalized()
    c = Vector(center)
    b.aligned_cyl(name, r * k, width, tuple(c), tuple(d), ring, verts=24, bevel=0.008)
    u = d.orthogonal().normalized()
    v = d.cross(u)
    n = max(6, int(round(r * 40)))
    stud = max(0.016, min(0.026, r * 0.09))
    for i in range(n):
        a = 2 * math.pi * (i + 0.5) / n
        off = (u * math.cos(a) + v * math.sin(a)) * (r * (k + 1) / 2)
        b.aligned_cyl(f"{name}b{i}", stud, width + 0.035, tuple(c + off), tuple(d), "bare_steel", verts=6,
                      bevel=0.0)
    if rust:
        for side in (-1, 1):
            b.aligned_cyl(f"{name}r{side}", r * 1.025, r * 0.4, tuple(c + d * side * (width / 2 + r * 0.2)),
                          tuple(d), "rust", verts=24, bevel=0.0)


def pipe(b, p):
    """Pipe along `path`: list of [x, y, z] in the part's local frame (the compiler converts
    entity coordinates). Corners are bent with radius `bend` (default 2.5 x the pipe radius), as
    vanilla's pipes curve rather than meet at mitred elbows. As on vanilla's machines, the bends are
    separate segments: a bolted flange at both ends of each, and at both ends of the pipe."""
    pts = [Vector(v) for v in p["path"]]
    r = p["radius"]
    bend = p["bend"] if p["bend"] is not None else r * 2.5
    runs = [[a,c] for a,c in zip(pts, pts[1:])]
    path, joints = bend_path(pts, bend, runs=runs) if bend > 0 else (pts, [])
    b.curve("pipe", [tuple(v) for v in path], r, p["paint"])
    # Fractions refer to the remaining straight pipe after trimming both bends.
    used = set()
    for joint in p.get("unions", []):
        i = joint["segment"]
        at = joint.get("at", .5)
        if type(i) is not int or not 0 <= i < len(runs) or i in used or not 0 < at < 1:
            raise ValueError("one union per valid segment at a fraction strictly between 0 and 1")
        used.add(i)
        a,c = runs[i]
        if min(at, 1-at)*(c-a).length < .115 + r*.39:
            raise ValueError("union too close to a bend or flange")
        axis = (c-a).normalized()
        center = a.lerp(c, at)
        b.aligned_cyl("gasket", r*1.22, .056, tuple(center), tuple(axis), "rubber")
        for side in (-1,1):
            pipe_joint(b, "union", center+axis*side*.049, axis, r,
                       joint.get("paint","iron"), 1.31, width=.055)
    if p["flanges"]:
        vanilla = p["paint"] == "pipe"
        ring = "pipe_flange" if vanilla else "@metal"
        k_ring = 1.27 if r >= 0.2 else 1.4
        # A welded elbow keeps its end flanges without two extra bolted rings.
        collars = p.get("collars", True)
        if not isinstance(collars, bool) and (not isinstance(collars, list) or
                any(type(i) is not int or not 0 <= i < len(joints) for i in collars)):
            raise ValueError("collars needs a boolean or indices of rounded bend ends")
        for k, (v, d) in enumerate(joints):
            if collars is False or (isinstance(collars, list) and k not in collars):
                continue
            pipe_joint(b, f"collar{k}", v, d, r, ring, k_ring - 0.05, rust=vanilla)
        for i, v in enumerate(pts):
            if 0 < i < len(pts) - 1:
                if bend <= 0:
                    b.cyl(f"elbow{i}", r * 1.2, r * 2.4, tuple(v), "@metal", axis="z", verts=20)
                continue
            d = ((pts[1] if i == 0 else pts[-2]) - v).normalized()
            pipe_joint(b, f"flange{i}", v + d * 0.05, d, r, ring, k_ring, width=0.07, rust=vanilla)
    lo = Vector((min(v.x for v in pts), min(v.y for v in pts), min(v.z for v in pts))) - Vector((r, r, r))
    hi = Vector((max(v.x for v in pts), max(v.y for v in pts), max(v.z for v in pts))) + Vector((r, r, r))
    return {"body": (tuple(lo), tuple(hi))}


PATH_SHAPES = ("drape", "polyline")


def _check_shape(p):
    if p.get("shape", "drape") not in PATH_SHAPES:
        raise ValueError(f"part '{p['id']}': shape must be {' or '.join(PATH_SHAPES)}, not {p['shape']!r}")
    pin = p.get("pin", "all")
    if not (pin in ("all", "ends") or isinstance(pin, (list, tuple))):
        raise ValueError(f"part '{p['id']}': pin is all, ends or a list of path indices, not {pin!r}")
    return p.get("shape", "drape")


def _drape(b, p, radius, spacing):
    """Solve a cable's or belt's path (rope.py) through its points, resting on the parts built
    before it: it sags between held points by `slack` and keeps `stiffness` against bending."""
    from . import rope
    obstacles = getattr(b, "obstacles", None)
    collide = rope.bvh_collider(obstacles) if (p.get("collide", True) and obstacles) else None
    return rope.solve([tuple(v) for v in p["path"]], slack=float(p["slack"]), spacing=spacing, pin=p["pin"],
                      stiffness=float(p["stiffness"]), collide=collide, radius=radius,
                      twist=float(p.get("twist", 0.0)), seed=rope.seed_of(f"{p['id']}:{p.get('seed', 0)}"))


def _rope_body(points, pad):
    lo = tuple(float(points[:, i].min()) - pad for i in range(3))
    hi = tuple(float(points[:, i].max()) + pad for i in range(3))
    return lo, hi


def cable(b, p):
    """A hose or cable through its points. shape: drape (the default) hangs it between them with
    `slack`, clear of the parts built before it, drawn as a smooth curve; polyline is the old
    straight-segment look that specs written before 2026-12-19 pin."""
    if _check_shape(p) == "drape":
        r = p["radius"]
        rp = _drape(b, p, r, min(0.03, max(0.012, 1.2 * r)))
        b.curve("cable", [tuple(v) for v in rp.points], r, p["paint"], smooth=True)
        return {"body": _rope_body(rp.points, r), "notes": [f"draped {rp.length:.2f} m, "
                                                            f"{int(rp.contact.sum())} nodes resting on parts"]}
    b.curve("cable", [tuple(v) for v in p["path"]], p["radius"], p["paint"])
    pts = [Vector(v) for v in p["path"]]
    lo = tuple(min(v[i] for v in pts) for i in range(3))
    hi = tuple(max(v[i] for v in pts) for i in range(3))
    return {"body": (lo, hi)}


def _metal_tones(b, key, jitter):
    """Tones of a metal (or any) paint for per-cartridge polish and tarnish: [(key, weight)].
    A library name or hex gives four (polished, as is, dull, tarnished); anything else just itself."""
    import factorio_rig as fr
    from .geo import PALETTE, ROLES
    k = str(key)
    for _ in range(4):
        if not k.startswith("@"):
            break
        k = str({**ROLES, **(b.roles or {})}.get(k[1:], k))
    hx = fr.parse_hex(k)
    if hx:
        h, base = hx[0], (PALETTE.get(hx[1], hx[1]) if hx[1] else None)
    elif PALETTE.get(k, k) in fr.MATERIALS:
        base = PALETTE.get(k, k)
        h = fr.MATERIALS[base][0]
    else:
        return [(key, 1.0)]
    if jitter <= 0 or (base is not None and base not in fr.HEX_BASES):
        return [(key, 1.0)]
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    tarnish = (0.42, 0.38, 0.24)

    def tone(f, t):
        f = 1 + (f - 1) * jitter
        t = t * jitter
        rgb = [min(1.0, max(0.0, (x * f) * (1 - t) + y * t)) for x, y in zip(c, tarnish)]
        return f"{base or ''}#" + "".join("%02x" % round(v * 255) for v in rgb)
    return [(tone(1.10, 0.0), 0.2), (key, 0.4), (tone(0.88, 0.0), 0.2), (tone(0.97, 0.35), 0.2)]


def _cartridges(b, p, P, T, N, W, rng):
    """All cartridges of a belt in one mesh: a case of the belt's paint (in seeded tones) and a
    darker bullet, each on its own frame from the solved belt, nudged a little so the row does not
    repeat perfectly."""
    import bmesh
    from mathutils import Matrix
    from .geo import resolve_material
    r, ln, jit = p["radius"], p["length"], float(p["jitter"])
    tones = _metal_tones(b, p["paint"], jit)
    keys, weights = [k for k, _ in tones], [w for _, w in tones]
    lc, lt = 0.70 * ln, 0.30 * ln                              # case, then bullet
    bm = bmesh.new()
    for k in range(len(P)):
        t, n, w = Vector(T[k]), Vector(N[k]), Vector(W[k])
        roll = math.radians(rng.uniform(-4, 4) * jit)          # about the belt, in the belt's plane
        yaw = math.radians(rng.uniform(-3, 3) * jit)           # cartridge not quite square to the belt
        axis = (Matrix.Rotation(roll, 3, t) @ Matrix.Rotation(yaw, 3, n) @ w).normalized()
        y = n - axis * n.dot(axis)
        y.normalize()
        x = y.cross(axis)
        c = Vector(P[k]) + axis * (rng.uniform(-0.04, 0.04) * ln * jit)
        frame = Matrix((x, y, axis)).transposed().to_4x4()
        frame.translation = c
        tone = rng.choices(range(len(keys)), weights)[0]
        for rad1, rad2, depth, z, mi in ((r, r, lc, -ln / 2 + lc / 2, tone),
                                         (0.82 * r, 0.3 * r, lt, -ln / 2 + lc + lt / 2, len(keys))):
            made = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=10, radius1=rad1,
                                         radius2=rad2, depth=depth,
                                         matrix=frame @ Matrix.Translation((0, 0, z)))
            for f in {f for v in made["verts"] for f in v.link_faces}:
                f.material_index = mi
    me = bpy.data.meshes.new("cartridges")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    set_smooth(me, 50)
    o = b.add("cartridges", me, None)
    for key in keys + [p["tip"]]:
        me.materials.append(resolve_material(key, b.blockout, b.roles))
    return o


def _profile(half_w, half_t, chamfer, v0=0.0):
    a, t, c = half_w, half_t, min(chamfer, half_w * 0.5, half_t * 0.5)
    return [(-a, v0 - t + c), (-a + c, v0 - t), (a - c, v0 - t), (a, v0 - t + c),
            (a, v0 + t - c), (a - c, v0 + t), (-a + c, v0 + t), (-a, v0 + t - c)]


# Strap materials for ammo-belt webbing, by belt kind: (material name prefix, default strap colour).
STRAPS = {"webbing": ("FA_Leather", "#4b3423"), "canvas": ("FA_Canvas", "#69643f")}


def _leather(b, h, kind="webbing"):
    """A webbing strap's material. The strap carries `edge` (0 centre, 1 edge) and `crease` (0-1)
    point attributes.
    webbing: dark leather with a slight gloss, worn paler on its edges and where it bends (the
    grain stretches and the finish cracks there: leather wears lighter, unlike paint), rougher on
    scuffs. canvas: matte cotton webbing, olive drab by default, frayed and dusty at its edges and
    dirt-dark in its folds, with no sheen."""
    if b.blockout:
        return resolve_material("@frame", True, b.roles)
    import factorio_rig as fr
    prefix, default = STRAPS[kind]
    h = h or default
    name = f"{prefix}{h}"
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    base = fr.hex_lin(h)
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    Nd, L = nt.nodes, nt.links
    bsdf = next(n for n in Nd if n.bl_idname == "ShaderNodeBsdfPrincipled")
    crease, edge = Nd.new("ShaderNodeAttribute"), Nd.new("ShaderNodeAttribute")
    crease.attribute_name, edge.attribute_name = "crease", "edge"
    wear = Nd.new("ShaderNodeTexNoise")
    wear.inputs["Scale"].default_value = 45.0
    wear.inputs["Detail"].default_value = 6.0
    handled = Nd.new("ShaderNodeTexNoise")
    handled.inputs["Scale"].default_value = 6.0

    def math_node(op, a, b_, clamp=True):
        m = Nd.new("ShaderNodeMath")
        m.operation, m.use_clamp = op, clamp
        for i, v in enumerate((a, b_)):
            if isinstance(v, (int, float)):
                m.inputs[i].default_value = v
            else:
                L.new(v, m.inputs[i])
        return m.outputs[0]

    def mix(fac, a, b_, blend="MIX"):
        m = Nd.new("ShaderNodeMix")
        m.data_type, m.blend_type, m.clamp_result = "RGBA", blend, True
        for key, v in (("A", a), ("B", b_)):
            if isinstance(v, tuple):
                fr.sock(m.inputs, key).default_value = (*v, 1.0)
            else:
                L.new(v, fr.sock(m.inputs, key))
        L.new(fac, m.inputs[0])
        return fr.sock(m.outputs, "Result")
    # scuff: edges (squared, so it hugs them) plus worn specks
    scuff = math_node("ADD", math_node("POWER", edge.outputs["Fac"], 2.0),
                      math_node("MULTIPLY", math_node("SUBTRACT", wear.outputs["Fac"], 0.55), 1.2))
    bend = math_node("MULTIPLY", crease.outputs["Fac"], 1.6)
    if kind == "canvas":
        grey = sum(base) / 3
        frayed = tuple(min(1.0, (0.6 * x + 0.4 * grey) * 1.9 + 0.03) for x in base)     # paler, dustier
        col = mix(math_node("MULTIPLY", scuff, 0.6), base, frayed)
        col = mix(math_node("MULTIPLY", bend, 0.7), col, (0.5, 0.47, 0.42), blend="MULTIPLY")   # dirt in folds
        dirt = Nd.new("ShaderNodeTexNoise")
        dirt.inputs["Scale"].default_value = 14.0
        col = mix(math_node("MULTIPLY", math_node("SUBTRACT", dirt.outputs["Fac"], 0.5), 0.8), col,
                  (0.62, 0.58, 0.5), blend="MULTIPLY")
        L.new(col, bsdf.inputs["Base Color"])
        L.new(math_node("ADD", math_node("MULTIPLY", wear.outputs["Fac"], 0.08), 0.88), bsdf.inputs["Roughness"])
        bsdf.inputs["Specular IOR Level"].default_value = 0.25
        relief = 0.25
    else:
        pale = tuple(min(1.0, x * 2.4 + 0.02) for x in base)
        col = mix(math_node("MULTIPLY", scuff, 0.75), base, pale)
        col = mix(math_node("MULTIPLY", bend, 0.55), col, tuple(min(1.0, x * 2.0 + 0.02) for x in base))
        L.new(col, bsdf.inputs["Base Color"])
        rough = math_node("ADD", math_node("MULTIPLY", wear.outputs["Fac"], 0.3), 0.36)
        rough = math_node("ADD", rough, math_node("MULTIPLY", math_node("ADD", scuff, bend), 0.15))
        L.new(rough, bsdf.inputs["Roughness"])
        # a waxed, handled sheen, dull where it is scuffed or bent
        coat = math_node("ADD", 0.18, math_node("MULTIPLY", math_node("SUBTRACT", handled.outputs["Fac"], 0.45), 0.5))
        L.new(math_node("MULTIPLY", coat, math_node("SUBTRACT", 1.0, math_node("ADD", scuff, bend))),
              bsdf.inputs["Coat Weight"])
        bsdf.inputs["Coat Roughness"].default_value = 0.3
        bsdf.inputs["Specular IOR Level"].default_value = 0.45
        relief = 0.5
    bump = Nd.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = relief
    L.new(math_node("SUBTRACT", 1.0, crease.outputs["Fac"]), bump.inputs["Height"])
    L.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    mat.use_fake_user = True
    return mat


def _webbing(b, p, rp, P, N, W, rng):
    """A strap under the cartridges and a loop round each one's middle: leather (belt: webbing) or
    cotton (belt: canvas)."""
    import bmesh
    from mathutils import Matrix
    r, ln = p["radius"], p["length"]
    a, th = 0.36 * ln, 0.009
    prof = _profile(a, th, 0.004, -(r + th * 0.6))
    sm = rp.smooth(2)
    S = np.concatenate(([0.0], np.cumsum(np.linalg.norm(np.diff(sm, axis=0), axis=1))))
    _, t, n, w = rp.sample(S * (rp.length / max(S[-1], 1e-9)))
    bend = np.interp(S * (rp.length / max(S[-1], 1e-9)), rp.s, rp.bend)
    # creases across the strap where it curls: ridges every ~2 cm, as deep as the bend is tight
    phase = rng.uniform(0, 2 * math.pi)
    ridges = (0.5 + 0.5 * np.cos(2 * math.pi * S / 0.021 + phase + 0.8 * np.sin(S * 37))) ** 6
    crease = np.clip(np.abs(bend) * 0.12, 0, 1) * ridges
    edge = [abs(u) / a for u, _ in prof]
    attrs = {"crease": np.repeat(crease, len(prof)), "edge": np.tile(edge, len(sm))}
    leather = _leather(b, p.get("strap"), p["belt"])
    strap = b.sweep("strap", sm, w, n, prof, None, attrs=attrs)
    strap.data.materials.append(leather)
    bm = bmesh.new()
    for k in range(len(P)):
        axis = Vector(W[k])
        y = Vector(N[k])
        frame = Matrix((y.cross(axis), y, axis)).transposed().to_4x4()
        frame.translation = Vector(P[k])
        bmesh.ops.create_cone(bm, cap_ends=False, segments=12, radius1=1.2 * r, radius2=1.2 * r, depth=0.28 * ln,
                              matrix=frame)
    me = bpy.data.meshes.new("loops")
    bm.to_mesh(me)
    bm.free()
    me.attributes.new("edge", "FLOAT", "POINT").data.foreach_set("value", [0.6] * len(me.vertices))
    set_smooth(me, 50)
    b.add("loops", me, None).data.materials.append(leather)


def ammo_belt(b, p):
    """Belt of cartridges along a path (an ammo feed): brass cases with darker bullets across a dark
    link strip (belt: links) or held in loops of a leather strap (belt: webbing) or a canvas one
    (belt: canvas). Vanilla's gun
    turret gets most of its strong colour from such a belt. shape: drape (the default) hangs it
    between its points, resting on the parts built before it, each cartridge on the solved belt's
    frame; polyline is the old rigid ladder that specs written before 2026-12-19 pin."""
    if _check_shape(p) == "polyline":
        return _ammo_belt_polyline(b, p)
    if p.get("belt", "links") not in ("links", *STRAPS):
        raise ValueError(f"part '{p['id']}': belt must be links, webbing or canvas, not {p['belt']!r}")
    r, ln, pitch = p["radius"], p["length"], p["pitch"]
    rng = _rng(p)
    rp = _drape(b, p, r, min(0.03, pitch / 2))
    jit = float(p["jitter"])
    n = max(1, int(rp.length / pitch))
    s = (rp.length - (n - 1) * pitch) / 2 + pitch * np.arange(n)
    s = s + np.array([rng.uniform(-0.06, 0.06) * pitch * jit for _ in range(n)])
    P, T, N, W = rp.sample(s)
    _cartridges(b, p, P, T, N, W, rng)
    if p["belt"] in STRAPS:
        _webbing(b, p, rp, P, N, W, rng)
    else:
        sm = rp.smooth(2)
        S = np.concatenate(([0.0], np.cumsum(np.linalg.norm(np.diff(sm, axis=0), axis=1))))
        _, t, nn, w = rp.sample(S * (rp.length / max(S[-1], 1e-9)))
        # under the cases' axes and thinner than them: brass on top, dark between the cartridges
        b.sweep("link", sm, w, nn, _profile(0.31 * ln, 0.5 * r, 0.006, -0.35 * r), p["link"])
    return {"body": _rope_body(rp.points, ln / 2 + r),
            "notes": [f"{n} cartridges on {rp.length:.2f} m of belt, {int(rp.contact.sum())} nodes resting on parts"]}


def _ammo_belt_polyline(b, p):
    pts = [Vector(v) for v in p["path"]]
    r, ln, pitch = p["radius"], p["length"], p["pitch"]
    b.curve("link", [tuple(v) for v in pts], r * 0.55, p["link"])
    k, carry = 0, pitch / 2
    for a, c in zip(pts, pts[1:]):
        d = c - a
        seg = d.length
        if seg < 1e-6:
            continue
        across = d.normalized().cross(Vector((0, 0, 1)))
        if across.length < 0.3:                      # a vertical run: lay cases along x
            across = Vector((1, 0, 0))
        t = carry
        while t <= seg:
            b.aligned_cyl(f"case{k}", r, ln, tuple(a + d * (t / seg)), tuple(across.normalized()), p["paint"],
                          verts=10, bevel=0.0)
            k += 1
            t += pitch
        carry = t - seg
    lo = tuple(min(v[i] for v in pts) - ln / 2 for i in range(3))
    hi = tuple(max(v[i] for v in pts) + ln / 2 for i in range(3))
    return {"body": (lo, hi)}


def port(b, p):
    """Fluid connection mouth, as vanilla's machines have them: a short length of the game's pipe
    coming out from under a vessel to the edge of the tile square, where the game's pipe carries on
    (or its pipe cover caps it). Keep it plain: the game's sprite brings its own flange. Put a body
    over its inner end. Built running north from the end face at the origin; the compiler turns it
    to `side` and puts it where the game's pipe arrives.

    It casts nothing in the shadow layer (the rig honours `fa_no_ground_shadow`). The compiler
    stands it south of where it shows by its axis height, so its ground shadow would land past the
    tile edge, under the game's pipe: a hard strip beside each front connection with lit ground
    between them. Vanilla's shadows end at the tile edge under their mouths, and the game's pipes
    bring no shadow of their own. It still darkens the contact AO, which seats it on the ground."""
    L, r, h = p["length"], p["radius"], p["height"]
    paint = "pipe_ew" if p["side"] in ("east", "west") else "pipe_ns"     # lit like the game's pipe
    o = b.cyl("mouth", r, L + 0.1, (0, (L - 0.1) / 2, h), paint, axis="y", verts=48)     # 0.1 laps the joint
    o["fa_no_ground_shadow"] = True
    return {"body": ((-r * 1.2, -0.1, 0), (r * 1.2, L, h + r * 1.2))}


def beam(b, p):
    a, c = Vector(p["from"]), Vector(p["to"])
    s = p["size"]
    d = c - a
    b.aligned_cyl("beam", s / 2, d.length, tuple((a + c) / 2), tuple(d), p["paint"], verts=8, bevel=0.0)
    lo = tuple(min(a[i], c[i]) - s for i in range(3))
    hi = tuple(max(a[i], c[i]) + s for i in range(3))
    return {"body": (lo, hi)}


def lamp(b, p):
    s = p["size"]
    b.box("housing", (s * 1.5, s * 0.8, s * 1.5), (0, s * 0.1, s * 0.75), "@metal", bevel=0.01)
    b.cyl("lens", s * 0.5, s * 0.3, (0, -s * 0.35, s * 0.75), "lamp_" + p["color"], axis="y", verts=16,
          bevel=0.0)
    b.cyl("hood", s * 0.62, s * 0.12, (0, -s * 0.45, s * 0.75), "@metal", axis="y", verts=16, caps=False)
    return {"body": ((-s * 0.75, -s * 0.5, 0), (s * 0.75, s * 0.5, s * 1.5))}


def louvre(b, p):
    lw, lh = p["size"]
    n = p["slats"]
    b.box("frame", (lw + 0.08, 0.06, lh + 0.08), (0, 0, (lh + 0.08) / 2), p["paint"], bevel=0.01)
    b.box("back", (lw, 0.03, lh), (0, -0.01, (lh + 0.08) / 2), "rubber", bevel=0.0)
    for i in range(n):
        z = 0.04 + lh * (i + 0.5) / n
        b.box(f"slat{i}", (lw, 0.03, lh / n * 0.6), (0, -0.04, z), "@metal", rot=(math.radians(-30), 0, 0),
              bevel=0.004)
    return {"body": ((-lw / 2 - 0.04, -0.06, 0), (lw / 2 + 0.04, 0.03, lh + 0.08))}


def motor(b, p):
    """Electric motor lying along local x: finned body, end bell, junction box, feet."""
    r, L = p["radius"], p["length"]
    zc = r + 0.06
    b.cyl("body", r, L, (0, 0, zc), p["paint"], axis="x", verts=32)
    for i in range(7):
        x = -L / 2 + 0.08 + (L - 0.16) * i / 6
        b.cyl(f"fin{i}", r + 0.035, 0.03, (x, 0, zc), p["paint"], axis="x", verts=32, bevel=0.0)
    b.cyl("bell", r * 0.85, 0.12, (L / 2 + 0.06, 0, zc), "@metal", axis="x", verts=32)
    b.cyl("shaft", 0.05, 0.16, (L / 2 + 0.18, 0, zc), "@metal", axis="x", verts=12)
    b.box("jbox", (0.22, 0.18, 0.16), (-L * 0.1, 0, zc + r + 0.06), p["paint"], bevel=0.012)
    b.box("feet", (L * 0.8, r * 1.6, 0.08), (0, 0, 0.04), "@metal", bevel=0.01)
    return {"body": ((-L / 2, -r, 0), (L / 2 + 0.26, r, zc + r + 0.14))}


def furnace_mouth(b, p):
    """Glowing opening on a wall: frame, dark cavity, orange glow inside (glow layer)."""
    mw, mh = p["size"]
    b.box("frame", (mw + 0.16, 0.12, mh + 0.16), (0, -0.02, (mh + 0.16) / 2), p["paint"], bevel=0.015)
    b.box("cavity", (mw, 0.04, mh), (0, -0.07, (mh + 0.16) / 2), "rubber", bevel=0.0)
    b.box("fire", (mw * 0.8, 0.02, mh * 0.45), (0, -0.09, mh * 0.3 + 0.08), "lamp_" + p["color"], bevel=0.0)
    b.box("lintel", (mw + 0.26, 0.16, 0.08), (0, -0.04, mh + 0.2), "@metal", bevel=0.012)
    out = {"body": ((-mw / 2 - 0.08, -0.1, 0), (mw / 2 + 0.08, 0.04, mh + 0.24)),
           # heat: true tempers the frame round the fire, blue at the opening, and soots the lintel
           "hot": {"at": [0.0, -0.08, (mh + 0.16) / 2], "reach": round(1.6 * max(mw, mh), 3)}}
    if not b.blockout:      # flames over the embers: the compiler animates them (fakit/fire.py)
        from .fire import flame_card
        out["flames"] = [flame_card(b, "flame", mw, mh, (0, -0.102, (mh + 0.16) / 2))]
    return out


def mask_panel(b, p):
    mw, mh = p["size"]
    b.box("panel", (mw, 0.035, mh), (0, -0.018, mh / 2), "mask", bevel=0.008)
    return {"body": ((-mw / 2, -0.035, 0), (mw / 2, 0.0, mh))}


def valve(b, p):
    r = p["radius"]
    b.cyl("body", r * 0.6, r * 1.6, (0, 0, r * 0.8), "@metal", verts=16)
    b.cyl("stem", 0.025, r * 1.2, (0, 0, r * 2.2), "@metal", verts=8)
    b.torus("wheel", r, 0.022, (0, 0, r * 2.8), p["paint"])
    return {"body": ((-r, -r, 0), (r, r, r * 2.9))}


# ---------------------------------------------------------------------------------------------
# Moving parts. Motion records:
#   {"obj": object, "kind": "spin", "axis": "x|y|z", "turns": T, "symmetry": n, "phase": deg}
#   {"obj": object, "kind": "func", "fn": callable(t) -> (loc Vector, rot Euler tuple)}
#     t runs 0..1 over the loop; fn(1) must equal fn(0) (validated).
# ---------------------------------------------------------------------------------------------
def fan(b, p):
    """Horizontal fan in a round shroud, seen from above (mount on a top face)."""
    r = p["radius"]
    b.ring("shroud", r + 0.08, 0.06, 0.22, (0, 0, 0.11), p["paint"], verts=48)
    b.cyl("shroud_lip", r + 0.12, 0.05, (0, 0, 0.215), p["paint"], verts=48, caps=False)
    b.cyl("well", r + 0.02, 0.03, (0, 0, 0.02), "rubber", verts=48, bevel=0.0)
    for i in range(4):
        a = math.pi / 4 + i * math.pi / 2
        b.box(f"strut{i}", (r * 2, 0.04, 0.03), (0, 0, 0.19), "@metal", rot=(0, 0, a), bevel=0.0)
    rotor = b.empty("rotor", (0, 0, 0.12))
    b.cyl("hub", r * 0.2, 0.1, (0, 0, 0), "@metal", verts=16, parent=rotor)
    n = p["blades"]
    for i in range(n):
        a = 2 * math.pi * i / n
        b.box(f"blade{i}", (r * 0.78, r * 0.32, 0.02), (math.cos(a) * r * 0.55, math.sin(a) * r * 0.55, 0),
              p["blade_paint"], rot=(math.radians(28), 0, a), bevel=0.004, parent=rotor)
    return {"body": ((-r - 0.12, -r - 0.12, 0), (r + 0.12, r + 0.12, 0.24)),
            "motions": [{"obj": rotor, "kind": "spin", "axis": "z", "turns": p["turns"], "symmetry": n}]}


def flywheel(b, p):
    """Spoked wheel facing south (axis along y), on an A-frame stand."""
    r, wd = p["radius"], p["width"]
    zc = r + 0.12
    if p["stand"]:
        for sx in (-1, 1):
            b.box(f"leg{sx}", (0.1, 0.16, zc + 0.05), (sx * r * 0.45, 0.16, zc / 2), "@metal", bevel=0.012,
                  rot=(0, sx * 0.32, 0))
        b.box("bearing", (0.26, 0.2, 0.24), (0, 0.16, zc), "@metal", bevel=0.02)
        b.box("foot", (r * 1.4, 0.3, 0.08), (0, 0.16, 0.04), "@metal", bevel=0.012)
    wheel = b.empty("wheel", (0, 0, zc))
    b.ring("rim", r, 0.09, wd, (0, 0, 0), p["paint"], axis="y", verts=48, parent=wheel)
    b.ring("rim_in", r - 0.08, 0.025, wd * 0.6, (0, 0, 0), "@metal", axis="y", verts=48, parent=wheel)
    b.cyl("hub", r * 0.16, wd * 1.5, (0, 0, 0), "@metal", axis="y", verts=20, parent=wheel)
    b.cyl("cap", r * 0.09, 0.05, (0, -wd * 0.8, 0), "brass", axis="y", verts=12, parent=wheel)
    n = p["spokes"]
    for i in range(n):
        a = 2 * math.pi * i / n
        L = r - 0.1
        b.box(f"spoke{i}", (L, wd * 0.45, 0.06), (math.cos(a) * L / 2, 0, math.sin(a) * L / 2), p["paint"],
              rot=(0, -a, 0), bevel=0.008, parent=wheel)
    sym = n
    if p["crank"]:
        b.cyl("crankpin", 0.05, wd + 0.12, (p["crank"], -wd * 0.5, 0), "brass", axis="y", verts=12, parent=wheel)
        sym = 1
    return {"body": ((-r, -wd, 0), (r, 0.3, zc + r)),
            "motions": [{"obj": wheel, "kind": "spin", "axis": "y", "turns": p["turns"], "symmetry": sym,
                         "sign": -1}]}


def gears(b, p):
    """Meshing spur-gear train facing south, mounted on a back plate. teeth: [driver, ...]."""
    teeth = list(p["teeth"])
    m, wd = p["module"], p["width"]
    radii = [m * t / 2 for t in teeth]
    # chain the gears left to right at `angle` degrees from horizontal
    ang = math.radians(p["angle"])
    centres = [Vector((0, 0, 0))]
    for i in range(1, len(teeth)):
        dist = radii[i - 1] + radii[i]
        centres.append(centres[-1] + Vector((math.cos(ang) * dist, 0, math.sin(ang) * dist)))
    xs = [c.x for c in centres]
    zs = [c.z for c in centres]
    x_mid = (min(x - r for x, r in zip(xs, radii)) + max(x + r for x, r in zip(xs, radii))) / 2
    z_lo = min(z - r for z, r in zip(zs, radii)) - m * 1.5
    shift = Vector((-x_mid, 0, -z_lo + 0.08))
    centres = [c + shift for c in centres]
    lo_x = min(c.x - r for c, r in zip(centres, radii)) - 0.12
    hi_x = max(c.x + r for c, r in zip(centres, radii)) + 0.12
    hi_z = max(c.z + r for c, r in zip(centres, radii)) + 0.12
    if p["plate"]:
        b.box("plate", (hi_x - lo_x, 0.06, hi_z), ((lo_x + hi_x) / 2, 0.05, hi_z / 2), "@metal", bevel=0.015)
    # Mesh phasing. psi = angle of tooth 0 in the x-z plane (rotation_euler.y = -psi). The
    # contact phase s = (angle - psi) / pitch, in pitches (0 = tooth centre, 0.5 = gap), of two
    # meshing gears must add up to 0.5 at the contact point; rotation keeps the sum constant.
    motions = []
    turns = p["turns"]
    psi = [0.0]
    for i in range(1, len(teeth)):
        P0, P1 = 2 * math.pi / teeth[i - 1], 2 * math.pi / teeth[i]
        s0 = (ang - psi[i - 1]) / P0
        psi.append(ang + math.pi - P1 * (0.5 - s0))
    for i, (c, t, r) in enumerate(zip(centres, teeth, radii)):
        g = b.empty(f"gear{i}", tuple(c))
        b.gear(f"gear{i}_teeth", t, m, wd, (0, 0, 0), p["paint"], parent=g)
        b.cyl(f"gear{i}_hub", max(0.05, r * 0.25), wd * 1.6, (0, 0, 0), "@metal", axis="y", verts=16, parent=g)
        b.cyl(f"gear{i}_cap", max(0.03, r * 0.12), 0.04, (0, -wd * 0.85, 0), "brass", axis="y", verts=12,
              parent=g)
        spokes = p["spokes"] if r > 0.22 else 0
        for k in range(spokes):
            a = 2 * math.pi * k / spokes
            b.cyl(f"gear{i}_hole{k}", r * 0.22, wd * 1.05, (math.cos(a) * r * 0.52, 0, math.sin(a) * r * 0.52),
                  "rubber", axis="y", verts=12, bevel=0.0, parent=g)
        sym = math.gcd(t, spokes) if spokes else t
        # driver turns `turns`; each next gear turns the other way, scaled by the tooth ratio
        motions.append({"obj": g, "kind": "spin", "axis": "y", "turns": turns * teeth[0] / t, "symmetry": sym,
                        "sign": 1 if i % 2 == 0 else -1, "phase": math.degrees(-psi[i]), "teeth": t})
    return {"body": ((lo_x, -wd, 0), (hi_x, 0.08, hi_z)), "motions": motions,
            "notes": [f"gear ratio {teeth[0]}:{'/'.join(str(t) for t in teeth[1:])}"]}


def crank_press(b, p):
    """Crank press facing south: frame with a crank wheel on top, a connecting rod and a ram
    sliding in vertical guides, striking a die block. The exact crank-slider kinematics are
    keyframed per frame, so the loop always closes."""
    R, stroke = p["radius"], p["stroke"]
    crank = stroke / 2
    rod = p["rod"]
    H, W = p["height"], p["width"]
    rw, rd, rh = p["ram"]
    zc = H                                   # crank axle height
    # frame: two uprights, cross head, base block, die
    for sx in (-1, 1):
        b.box(f"upright{sx}", (0.16, 0.36, H + 0.1), (sx * W / 2, 0.08, (H + 0.1) / 2), p["paint"], bevel=0.02)
        b.box(f"guide{sx}", (0.06, 0.12, H * 0.55), (sx * (rw / 2 + 0.05), -0.08, H * 0.42), "@metal", bevel=0.008)
        b.box(f"bearing{sx}", (0.22, 0.3, 0.24), (sx * W / 2, 0.08, zc), "@metal", bevel=0.02)
    b.box("crown", (W + 0.16, 0.36, 0.12), (0, 0.08, zc + 0.24), p["paint"], bevel=0.02)
    b.box("bed", (W + 0.3, 0.5, 0.22), (0, 0.0, 0.11), "@metal", bevel=0.02)
    die_top = 0.22 + 0.14
    b.box("die", (rw + 0.1, rd + 0.05, 0.14), (0, -0.05, 0.22 + 0.07), "@frame", bevel=0.012)
    b.cyl("axle", 0.06, W + 0.3, (0, 0.08, zc), "@metal", axis="x", verts=16)
    # crank disk (moving): faces south, axis along y; crank pin at radius `crank`
    disk = b.empty("crank", (0, -0.16, zc))
    b.cyl("disk", R, 0.1, (0, 0, 0), p["wheel_paint"], axis="y", verts=40, parent=disk)
    b.cyl("disk_rim", R + 0.02, 0.06, (0, 0, 0), "@metal", axis="y", verts=40, parent=disk)
    for k in range(4):
        a = 2 * math.pi * k / 4 + math.pi / 4
        b.cyl(f"lighten{k}", R * 0.2, 0.11, (math.cos(a) * R * 0.55, 0, math.sin(a) * R * 0.55), "rubber",
              axis="y", verts=12, bevel=0.0, parent=disk)
    b.cyl("pin", 0.05, 0.2, (0, -0.1, crank), "brass", axis="y", verts=12, parent=disk)
    # ram (moving, vertical) and rod (moving)
    ram_bottom_lo = die_top + 0.04       # lowest point of the ram (bottom dead centre)
    # ram top (wrist pin) height at angle th: zc + crank*cos(th) - sqrt(rod^2 - (crank*sin th)^2)
    pin_lo = zc - crank - rod            # wrist pin height at bottom dead centre
    ram_off = pin_lo - ram_bottom_lo     # ram bottom sits this far below the wrist pin
    if ram_off < 0.05:
        raise ValueError(f"crank_press: rod {rod} m is too long for height {H} m: the ram would hit the die "
                         f"(raise height or shorten rod/stroke)")
    ram = b.empty("ram", (0, -0.22, pin_lo))
    head = 0.08
    b.box("ram_head", (rw * 0.85, rd * 0.85, head), (0, 0, -ram_off + head / 2), "@frame", bevel=0.01, parent=ram)
    b.box("ram_body", (rw, rd, rh - head), (0, 0, -ram_off + head + (rh - head) / 2), "@metal", bevel=0.015,
          parent=ram)
    b.box("ram_hazard", (rw + 0.01, rd + 0.01, 0.06), (0, 0, -ram_off + rh - 0.08), "@trim", bevel=0.006,
          parent=ram)
    if ram_off > rh:
        b.box("ram_neck", (0.14, 0.14, ram_off - rh + 0.06), (0, 0, (-ram_off + rh) / 2 + 0.03), "@metal",
              bevel=0.01, parent=ram)
    rod_obj = b.empty("rod", (0, -0.3, 0))
    b.box("rod_bar", (0.08, 0.06, rod), (0, 0, -rod / 2), "@metal", bevel=0.01, parent=rod_obj)
    b.cyl("rod_big", 0.09, 0.08, (0, 0, 0), "@metal", axis="y", verts=16, parent=rod_obj)
    b.cyl("rod_small", 0.07, 0.08, (0, 0, -rod), "@metal", axis="y", verts=16, parent=rod_obj)

    turns = p["turns"]
    zc_l, y_disk = zc, -0.16

    def crank_state(t):
        th = 2 * math.pi * turns * t
        px, pz = crank * math.sin(th), crank * math.cos(th)
        wrist_z = zc_l + pz - math.sqrt(rod * rod - px * px)
        return th, px, pz, wrist_z

    def f_disk(t):
        th, *_ = crank_state(t)
        return Vector((0, y_disk, zc_l)), (0.0, th, 0.0)

    def f_ram(t):
        *_, wz = crank_state(t)
        return Vector((0, -0.22, wz)), (0.0, 0.0, 0.0)

    def f_rod(t):
        th, px, pz, wz = crank_state(t)
        top = Vector((px, -0.3, zc_l + pz))
        bot = Vector((0, -0.3, wz))
        d = top - bot
        ang = math.atan2(d.x, d.z)          # tilt about y
        return top, (0.0, ang, 0.0)

    return {"body": ((-W / 2 - 0.15, -0.3, 0), (W / 2 + 0.15, 0.26, zc + 0.3)),
            "motions": [{"obj": disk, "kind": "func", "fn": f_disk, "symmetry": 1, "turns": turns},
                        {"obj": ram, "kind": "func", "fn": f_ram},
                        {"obj": rod_obj, "kind": "func", "fn": f_rod}],
            "notes": [f"press stroke {stroke:.2f} m, {turns} stroke(s) per loop"]}


def piston(b, p):
    """Hydraulic cylinder: barrel (static) with a rod that extends `stroke` along its axis."""
    r, L, s = p["radius"], p["length"], p["stroke"]
    b.cyl("barrel", r, L, (0, 0, L / 2), p["paint"], verts=24)
    b.cyl("gland", r * 0.8, 0.06, (0, 0, L + 0.03), "@metal", verts=24)
    b.cyl("foot", r * 1.3, 0.06, (0, 0, 0.03), "@metal", verts=24)
    rod = b.empty("rod", (0, 0, L))
    b.cyl("rod", r * 0.4, L * 0.8, (0, 0, L * 0.4 - L * 0.3), "brass", verts=16, parent=rod)
    b.cyl("eye", r * 0.6, 0.08, (0, 0, L * 0.5 + 0.04), "@metal", verts=16, parent=rod)
    cyc, ph = int(p["cycles"]), p["phase"]

    def f(t):
        e = s * 0.5 * (1 - math.cos(2 * math.pi * (cyc * t + ph)))
        return Vector((0, 0, L + e)), (0.0, 0.0, 0.0)

    return {"body": ((-r * 1.3, -r * 1.3, 0), (r * 1.3, r * 1.3, L + L * 0.5 + 0.1)),
            "motions": [{"obj": rod, "kind": "func", "fn": f}]}


def conveyor(b, p):
    """Belt conveyor running along local x toward +x, with side frames, rollers, cleats and ore.
    Cleats and ore move `pitches` cleat spacings per loop, so the loop closes."""
    L, wd, h = p["length"], p["width"], p["height"]
    sp = p["spacing"]
    for sy in (-1, 1):
        b.box(f"side{sy}", (L, 0.05, 0.14), (0, sy * (wd / 2 + 0.03), h - 0.02), p["paint"], bevel=0.01)
    nleg = max(2, int(L / 0.8) + 1)
    for i in range(nleg):
        x = -L / 2 + 0.1 + (L - 0.2) * i / (nleg - 1)
        for sy in (-1, 1):
            b.box(f"leg{i}{sy}", (0.06, 0.06, h), (x, sy * (wd / 2 + 0.03), h / 2), "@metal", bevel=0.008)
    b.box("bed", (L, wd, 0.04), (0, 0, h - 0.06), "rubber", bevel=0.0)
    for sx in (-1, 1):
        b.cyl(f"drum{sx}", 0.07, wd, (sx * L / 2, 0, h - 0.06), "@metal", axis="y", verts=20)
    # moving belt: n segments (cleat + ore), each wrapping from the head drum back to the tail.
    # pitches = segments moved per loop; the default (all of them) moves every segment once
    # around, so each one returns to its own start and the loop closes per object.
    n = max(2, int(round(L / sp)))
    sp = L / n
    pitches = int(p["pitches"] or n)
    same = pitches % n != 0            # segments trade places: they must look identical
    motions = []
    for i in range(n):
        seg = b.empty(f"seg{i}", (0, 0, h - 0.035))
        b.box(f"cleat{i}", (0.035, wd - 0.04, 0.035), (0, 0, 0.0), "@metal", bevel=0.0, parent=seg)
        if p["load"]:
            rng = random.Random(7 if same else zlib.crc32(f"{p['id']}:{i}".encode()))
            ore_chunks(b, f"ore{i}_", (sp * 0.2, -wd * 0.32, 0.02), (sp * 0.8, wd * 0.32, 0.05), 4, rng,
                       mat=p["load"], parent=seg)
        x0 = i * sp

        def f(t, x0=x0):
            x = (x0 + sp * pitches * t) % L - L / 2 - sp / 2
            return Vector((x, 0, h - 0.035)), (0.0, 0.0, 0.0)

        motions.append({"obj": seg, "kind": "func", "fn": f, "group": p["id"] if same else None})
    return {"body": ((-L / 2, -wd / 2 - 0.06, 0), (L / 2, wd / 2 + 0.06, h + 0.06)), "motions": motions,
            "notes": [f"belt {n} segments of {sp:.3f} m, {pitches} per loop"]}


def rocker(b, p):
    """Walking beam on a post, oscillating around y."""
    L = p["length"]
    b.box("post", (0.14, 0.14, 0.6), (0, 0.1, 0.3), "@metal", bevel=0.012)
    b.box("pivot_block", (0.2, 0.2, 0.16), (0, 0.1, 0.62), "@metal", bevel=0.015)
    beam_o = b.empty("beam", (0, -0.04, 0.66))
    b.box("beam", (L, 0.1, 0.12), (0, 0, 0), p["paint"], bevel=0.012, parent=beam_o)
    b.cyl("weight", 0.1, 0.14, (L / 2 - 0.08, 0, -0.04), "@metal", axis="y", verts=16, parent=beam_o)
    amp = math.radians(p["angle"])
    cyc, ph = int(p["cycles"]), p["phase"]

    def f(t):
        return Vector((0, -0.04, 0.66)), (0.0, amp * math.sin(2 * math.pi * (cyc * t + ph)), 0.0)

    return {"body": ((-L / 2, -0.1, 0), (L / 2, 0.2, 0.8)),
            "motions": [{"obj": beam_o, "kind": "func", "fn": f}]}


# ---------------------------------------------------------------------------------------------
# Generic blocks
# ---------------------------------------------------------------------------------------------
def box_part(b, p):
    w, d, h = p["size"]
    b.rbox("box", (w, d, h), (0, 0, h / 2), p["paint"], corner=float(p["corner"]), batter=float(p["batter"]),
           bevel=p["bevel"])
    return {"body": ((-w / 2, -d / 2, 0), (w / 2, d / 2, h)), "batter": float(p["batter"])}


def cylinder_part(b, p):
    """Plain or banded cylinder. Rounded bodies read less boxy and catch the sun the way vanilla's
    drums, turret bodies and tanks do: `bands` adds raised rings, `rims` adds lips at both ends,
    `bolts` puts a bolt ring on the top rim, `top: dome` (upright only) adds a shallow cone whose
    slope catches a sun highlight."""
    r, h, ax = p["radius"], p["height"], p["axis"]
    r2 = p["top_radius"] if p["top_radius"] is not None else r
    bp, n = p["band_paint"], int(p["bands"])
    # A rim is a capped 5 cm disc a little wider than the drum. Its outer cap sits 4 mm inside the
    # drum's end: flush, the two caps share one plane, and Cycles renders that end black or mottled
    # (a ray leaving one cap hits the other at once, so the end reads as fully shadowed).
    rim_c = 0.025 + 0.004               # rim centre, in from the end it caps
    if ax == "z":
        b.cyl("cyl", r, h, (0, 0, h / 2), p["paint"], r2=r2, verts=40)
        for i in range(n):
            t = (i + 1) / (n + 1)
            b.cyl(f"band{i}", r + (r2 - r) * t + 0.018, 0.04, (0, 0, h * t), bp, r2=r + (r2 - r) * t + 0.018,
                  verts=40, bevel=0.006)
        top = h
        if p["rims"]:
            b.cyl("rim_lo", r + 0.025, 0.05, (0, 0, 0.025), bp, verts=40, bevel=0.008)   # on the ground, unseen
            b.cyl("rim_hi", r2 + 0.025, 0.05, (0, 0, h - rim_c), bp, verts=40, bevel=0.008)
        if p["bolts"]:
            bolt_ring(b, "bolt", (0, 0, h), max(r2 - 0.04, r2 * 0.85), int(p["bolts"]), "z", r=0.018)
        if p["top"] == "dome":
            dh = r2 * 0.32
            b.cyl("dome", r2 * 0.98, dh, (0, 0, h + dh / 2), p["paint"], r2=r2 * 0.4, verts=40, bevel=0.0)
            b.cyl("hub", r2 * 0.4, 0.04, (0, 0, h + dh + 0.02), bp, verts=24)
            top = h + dh + 0.04
        ribs = int(p.get("ribs", 0))
        for i in range(ribs):
            a = math.tau * (i + .5) / ribs
            start = Vector((r*math.cos(a), r*math.sin(a), 0))
            end = Vector((r2*math.cos(a), r2*math.sin(a), h))
            b.aligned_cyl("rib", .043, (end-start).length, (start+end)/2, end-start,
                          bp, verts=8, bevel=.006)
            b.cyl("nut", .056, .065, end, "bare_steel", verts=6)
        R = max(r, r2) + (.056 if ribs else .025 if p["rims"] else 0)
        return {"body": ((-R, -R, 0), (R, R, top))}
    # lying cylinder: axis along x or y, resting on the ground
    b.cyl("cyl", r, h, (0, 0, r), p["paint"], axis=ax, r2=r2, verts=40)
    def along(u):                      # point on the axis, u from -h/2 to h/2
        return (u, 0, r) if ax == "x" else (0, u, r)
    for i in range(n):
        u = -h / 2 + h * (i + 1) / (n + 1)
        b.cyl(f"band{i}", r + 0.018, 0.04, along(u), bp, axis=ax, verts=40, bevel=0.006)
    if p["rims"]:
        for k, u in (("a", -h / 2 + rim_c), ("b", h / 2 - rim_c)):
            b.cyl(f"rim_{k}", r + 0.025, 0.05, along(u), bp, axis=ax, verts=40, bevel=0.008)
    R = r + (0.025 if p["rims"] else 0)
    ext = (h / 2, R) if ax == "x" else (R, h / 2)
    return {"body": ((-ext[0], -ext[1], 0), (ext[0], ext[1], 2 * r))}


def frustum_part(b, p):
    (tw, td), (bw, bd), h = p["top"], p["bottom"], p["height"]
    b.frustum("frustum", (tw, td), (bw, bd), h, (0, 0, 0), p["paint"])
    return {"body": ((-max(tw, bw) / 2, -max(td, bd) / 2, 0), (max(tw, bw) / 2, max(td, bd) / 2, h))}


# ---------------------------------------------------------------------------------------------
# Imported meshes (sculpts, kitbash pieces, image-to-3D output such as TRELLIS or Hunyuan3D)
# ---------------------------------------------------------------------------------------------
def mesh(b, p):
    """Import a .glb/.gltf/.obj/.stl/.ply/.fbx file as one part. Its own materials and textures are
    dropped and the kit material `paint` is applied: the weathering is procedural, so it needs no
    UVs and the part matches the rest of the entity. The mesh is rotated by `orient` (degrees),
    welded, smoothed by angle, then scaled uniformly so its height (`fit: height`), its larger
    footprint side (`fit: width`) or its whole box (`fit: box`, size [w, d, h]) matches `size`,
    centred on x/y with its bottom at z = 0. `spin: {axis, turns, symmetry}` animates it."""
    import os

    import bpy
    from mathutils import Euler, Matrix

    path = p["file"]
    if not path or not os.path.isfile(path):
        raise ValueError(f"mesh file not found: {path}")
    ext = os.path.splitext(path)[1].lower()
    before = set(bpy.data.objects)
    if ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=path)
    elif ext == ".obj":
        bpy.ops.wm.obj_import(filepath=path)
    elif ext == ".stl":
        bpy.ops.wm.stl_import(filepath=path)
    elif ext == ".ply":
        bpy.ops.wm.ply_import(filepath=path)
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=path)
    else:
        raise ValueError(f"unsupported mesh format {ext}")
    new = [o for o in bpy.data.objects if o not in before]
    meshes = [o for o in new if o.type == "MESH"]
    if not meshes:
        raise ValueError(f"{path}: no mesh objects")
    # bake every imported transform into its mesh, then join into one object
    for o in meshes:
        me = o.data.copy()
        me.transform(o.matrix_world)
        o.data = me
    target = meshes[0]
    me = target.data
    if len(meshes) > 1:
        import bmesh
        bm = bmesh.new()
        for o in meshes:
            bm.from_mesh(o.data)
        bm.to_mesh(me)
        bm.free()
    for o in new:
        if o is not target:
            bpy.data.objects.remove(o, do_unlink=True)
    target.parent = None
    target.matrix_world = Matrix.Identity(4)
    me.transform(Euler([math.radians(v) for v in p["orient"]], "XYZ").to_matrix().to_4x4())
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(me)
    if p["weld"]:
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=float(p["weld"]))
    bm.to_mesh(me)
    bm.free()
    xs, ys, zs = zip(*[tuple(v.co) for v in me.vertices])
    size = p["size"]
    dims = (max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs))
    if p["fit"] == "box":
        k = min(size[i] / max(dims[i], 1e-6) for i in range(3))
    elif p["fit"] == "width":
        k = float(size) / max(dims[0], dims[1], 1e-6)
    else:
        k = float(size) / max(dims[2], 1e-6)
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    me.transform(Matrix.Scale(k, 4) @ Matrix.Translation((-cx, -cy, -min(zs))))
    me.materials.clear()
    set_smooth(me, p["smooth"])
    for c in list(target.users_collection):
        c.objects.unlink(target)
    target.name = f"{b.part_id}/mesh"
    b.coll.objects.link(target)
    me.materials.append(resolve(b, p["paint"]))
    w, d, h = dims[0] * k, dims[1] * k, dims[2] * k
    out = {"body": ((-w / 2, -d / 2, 0), (w / 2, d / 2, h)),
           "notes": [f"imported {os.path.basename(path)}: {len(me.polygons)} faces, scaled x{k:.3f}"]}
    spin = p.get("spin")
    if spin:
        # `pivot: center` spins about the middle of the mesh (a wheel standing on its edge); a
        # list is a point in the part's own frame; the default is the foot of the part.
        pv = spin.get("pivot", (0, 0, 0))
        pv = (0, 0, h / 2) if pv == "center" else tuple(float(v) for v in pv)
        pivot = b.empty("spin", pv)
        target.parent = pivot
        target.location = (-pv[0], -pv[1], -pv[2])
        out["motions"] = [{"obj": pivot, "kind": "spin", "axis": spin.get("axis", "z"),
                           "turns": spin.get("turns", 1), "symmetry": spin.get("symmetry", 1)}]
    else:
        target.parent = b.root
    b.objects.append(target)
    return out


# ---------------------------------------------------------------------------------------------
# Turret and vehicle parts
# ---------------------------------------------------------------------------------------------
def wheel(b, p):
    """Road wheel standing on the ground, axle along x: tyre, rim, hub, wheel nuts."""
    r, w = p["radius"], p["width"]
    b.cyl("tyre", r, w, (0, 0, r), "rubber", axis="x", verts=40, bevel=0.03)
    for sx in (-1, 1):
        b.cyl(f"rim{sx}", r * 0.62, 0.03, (sx * w / 2, 0, r), p["paint"], axis="x", verts=32)
        b.cyl(f"hub{sx}", r * 0.24, 0.06, (sx * (w / 2 + 0.02), 0, r), "@metal", axis="x", verts=16)
        if p["bolts"]:
            bolt_ring(b, f"nut{sx}_", (sx * (w / 2 + 0.02), 0, r), r * 0.36, int(p["bolts"]), "x", r=0.018)
    for k in range(14):                      # tread blocks, staggered left and right like a tyre's
        for side in (-1, 1):
            a = 2 * math.pi * (k + (0.5 if side > 0 else 0.0)) / 14
            b.box(f"tread{k}{side}", (w * 0.44, 0.05, 0.03), (side * w * 0.24, math.cos(a) * r, r + math.sin(a) * r),
                  "rubber", rot=(a + math.pi / 2, 0, 0), bevel=0.0)
    return {"body": ((-w / 2 - 0.05, -r, 0), (w / 2 + 0.05, r, 2 * r))}


def barrel(b, p):
    """Gun barrel pointing to the part's front (-y; mount it on a north face to aim north)."""
    L, r, j = p["length"], p["radius"], p["jacket"]
    zc = j
    b.cyl("mount", j * 1.25, 0.08, (0, 0.0, zc), "@metal", axis="y", verts=24)
    b.cyl("jacket", j, L * 0.45, (0, -L * 0.225 - 0.04, zc), p["paint"], axis="y", verts=24)
    for k in range(3):
        b.cyl(f"ring{k}", j * 1.12, 0.03, (0, -0.08 - k * L * 0.15, zc), "@metal", axis="y", verts=24)
    b.cyl("tube", r, L, (0, -L / 2 - 0.04, zc), "@metal", axis="y", verts=20)
    if p["muzzle"]:
        b.cyl("muzzle", r * 1.6, 0.12, (0, -L - 0.02, zc), "@metal", axis="y", verts=8)
        b.cyl("bore", r * 0.6, 0.02, (0, -L - 0.09, zc), "rubber", axis="y", verts=12, bevel=0.0)
    # heat: true blues the muzzle end (its own -y); no soot along the barrel
    return {"body": ((-j * 1.25, -L - 0.1, 0), (j * 1.25, 0.04, 2 * j)), "hot": {"at": "south", "soot": 0.0}}


def pedestal(b, p):
    """Turret pedestal: round footing, splayed legs out to bolted feet (`legs`, 0 for an
    octagonal slab instead), bolted column and a toothed slewing ring (`gear_ring`) on top.
    Vanilla's turrets stand on legs and a geared ring, not a slab."""
    R, h = p["radius"], p["height"]
    n = int(p["legs"])
    if n:
        b.cyl("footing", R * 0.84, 0.1, (0, 0, 0.05), "concrete", r2=R * 0.76, verts=32, bevel=0.015)
        for k in range(n):
            a = math.pi / 4 + 2 * math.pi * k / n
            ca, sa = math.cos(a), math.sin(a)
            ln = R * 0.62
            b.rbox(f"leg{k}", (ln, 0.15, 0.13), (ca * R * 0.6, sa * R * 0.6, 0.1), p["paint"], corner=0.04,
                   batter=0.02, rot=(0, math.radians(8), a), bevel=0.012)
            # feet in the leg's paint: small bright discs and bolts read as pixel noise
            b.cyl(f"foot{k}", 0.11, 0.06, (ca * R * 0.9, sa * R * 0.9, 0.03), p["paint"], r2=0.09, verts=16)
    else:
        b.cyl("footing", R, 0.14, (0, 0, 0.07), "concrete", r2=R * 0.92, verts=8, bevel=0.015)
        bolt_ring(b, "foot_bolt", (0, 0, 0.17), R * 0.78, 8, "z", r=0.025)
    if p["trim"]:
        b.cyl("trim", R * (0.6 if n else 0.93), 0.035, (0, 0, 0.135 if n else 0.155), p["trim"],
              verts=32 if n else 8, bevel=0.0)
    b.cyl("column", R * 0.62, h - 0.14, (0, 0, 0.14 + (h - 0.14) / 2), p["paint"], r2=R * 0.55, verts=32)
    if p["gear_ring"]:
        rr = R * 0.66
        teeth = max(12, int(rr * 26))               # chunky teeth: 1 px teeth read as noise
        o = b.gear("ring", teeth, 2 * rr / teeth, 0.1, (0, 0, h - 0.05), "@frame")
        o.rotation_euler = (math.pi / 2, 0, 0)          # gears are built axis-Y; lay it flat
    else:
        b.cyl("ring", R * 0.62, 0.07, (0, 0, h), "@metal", verts=32)
    bolt_ring(b, "ring_bolt", (0, 0, h + 0.035), R * 0.5, 12, "z", r=0.018)
    return {"body": ((-R, -R, 0), (R, R, h + 0.035))}


BUILDERS = {
    "rotary_drum": organics.rotary_drum, "chipper": organics.chipper,
    "mulch_heap": organics.mulch_heap, "granular_fall": organics.granular_fall,
    "pressure_vessel": reclamation.pressure_vessel, "catwalk": reclamation.catwalk,
    "climber": reclamation.climber, "handwheel": reclamation.handwheel,
    "sight_pipe": reclamation.sight_pipe, "kiosk": reclamation.kiosk,
    "fern": understory.fern, "moss": understory.moss,
    "worklight": reclamation.worklight,
    "terrace": wetlands.terrace, "garden": wetlands.garden, "cistern": wetlands.cistern,
    "cascade": wetlands.cascade, "mist": wetlands.mist, "solar": wetlands.solar,
    "planter": living.planter, "basin": living.basin, "spillway": living.spillway, "steam": living.steam,
    "plinth": plinth, "housing": housing, "tank": tank, "hopper": hopper, "chimney": chimney,
    "pipe": pipe, "port": port, "beam": beam, "lamp": lamp, "louvre": louvre, "motor": motor,
    "ladder": ladder, "railing": railing, "furnace_mouth": furnace_mouth, "mask_panel": mask_panel,
    "cable": cable, "ammo_belt": ammo_belt, "valve": valve, "greebles": greebles,
    "fan": fan, "flywheel": flywheel, "gears": gears, "crank_press": crank_press, "piston": piston,
    "conveyor": conveyor, "rocker": rocker,
    "box": box_part, "cylinder": cylinder_part, "frustum": frustum_part, "mesh": mesh,
    "wheel": wheel, "barrel": barrel, "pedestal": pedestal,
}
