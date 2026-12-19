"""Build the four-blade helical rotor and framed solar-cell collectors for Solar Wind Power.

Run with Blender 5.x:
    blender -b --factory-startup --python examples/solar-wind/make_rotor.py

Outputs rotor.glb, rotor-cells.glb and rotor-meta.json in assets/. Coordinates are metres, Z up.
The metal rotor carries:
  - 4 sleek Darrieus/Gorlov helical airfoil blades with tapered thickness
  - top hub flange, bolt ring, spindle shoulder and 4 twin-rail radial spokes (flush with blade tops)
  - mid-height collar ring and 4 angled tie struts gripping the inner blade spines
  - lower bearing spider collar and 4 stout mounting arms anchoring the blade roots
  - raised bare-steel collector bezels for both the top wing-caps and upper outer solar bands
The separate cells mesh carries individual photovoltaic pads inside those bezels so the kit can
assign blue silicon paint while the blades and bezels keep brushed galvanized steel.
"""
import json
import math
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
ASSETS = HERE / "assets"
ASSETS.mkdir(exist_ok=True)

H = 2.48                 # rotor height, metres (world z = 0.66 .. 3.14)
BLADES = 4
TWIST = math.pi / 2.0    # 90 deg helical sweep = 1 symmetry period (1/4 turn)
THICKNESS_CENTER = 0.036
THICKNESS_EDGE = 0.018
U_CELL0 = 0.78           # lower edge of the upper outer solar band
U_CELL1 = 0.985          # upper edge of the upper outer solar band
U_MID_STAY = 0.48        # height fraction for intermediate structural stays
HUB_Z = H - 0.07         # centreline z of the top twin-rail spoke truss
CAP_R_IN = 0.315         # inner radius of the top horizontal solar wing-caps


def radius(u):
    """Centre-line radius of the helix: clean vertical barrel curve with no top flare."""
    return 0.57 + 0.060 * math.sin(math.pi * u)


def width(u):
    """Arc width of one blade in metres: sleek mid-section, generous crown for solar wing-caps."""
    return 0.28 + 0.07 * math.sin(math.pi * u) + 0.08 * (u ** 3)


def blade_thickness(s):
    """Airfoil-inspired thickness profile across s in [-0.5, 0.5]."""
    c = max(0.0, math.cos(math.pi * s))
    return THICKNESS_EDGE + (THICKNESS_CENTER - THICKNESS_EDGE) * c


def blade_angle(blade, u, s=0.0):
    theta = (2.0 * math.pi * blade / BLADES) + TWIST * u
    r = radius(u)
    return theta + s * width(u) / max(r, 0.1)


def blade_point(blade, u, s, radial_offset=0.0):
    """A point on blade surface. s is -0.5..0.5 across the chord."""
    theta = blade_angle(blade, u, s)
    camber = 0.018 * math.cos(math.pi * s)
    r = radius(u) + radial_offset + camber
    return (r * math.cos(theta), r * math.sin(theta), H * u)


def polar(r, theta, z):
    return (r * math.cos(theta), r * math.sin(theta), z)


class Geometry:
    def __init__(self):
        self.vertices = []
        self.faces = []

    def add(self, vertices, faces):
        base = len(self.vertices)
        self.vertices.extend(vertices)
        self.faces.extend(tuple(base + i for i in face) for face in faces)

    def cylinder(self, centre, rad, height, segments=32, top_scale=1.0):
        cx, cy, cz = centre
        verts, faces = [], []
        for k, scale in ((0, 1.0), (1, top_scale)):
            for i in range(segments):
                a = 2.0 * math.pi * i / segments
                verts.append((cx + rad * scale * math.cos(a), cy + rad * scale * math.sin(a), cz + height * k))
        for i in range(segments):
            j = (i + 1) % segments
            faces.append((i, j, segments + j, segments + i))
        faces.append(tuple(reversed(range(segments))))
        faces.append(tuple(range(segments, 2 * segments)))
        self.add(verts, faces)

    def ring(self, z0, z1, r_in, r_out, segments=36):
        verts, faces = [], []
        for z in (z0, z1):
            for r in (r_in, r_out):
                for i in range(segments):
                    a = 2.0 * math.pi * i / segments
                    verts.append((r * math.cos(a), r * math.sin(a), z))
        # offsets: 0=bot_in, 1=bot_out, 2=top_in, 3=top_out
        s = segments
        for i in range(s):
            j = (i + 1) % s
            # outer wall
            faces.append((s + i, s + j, 3 * s + j, 3 * s + i))
            # inner wall
            faces.append((j, i, 2 * s + i, 2 * s + j))
            # top face
            faces.append((2 * s + i, 3 * s + i, 3 * s + j, 2 * s + j))
            # bottom face
            faces.append((s + i, i, j, s + j))
        self.add(verts, faces)

    def box(self, centre, size, rotation=0.0):
        cx, cy, cz = centre
        sx, sy, sz = size
        c, s = math.cos(rotation), math.sin(rotation)
        verts = []
        for z in (-0.5, 0.5):
            for x, y in ((-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)):
                lx, ly = x * sx, y * sy
                verts.append((cx + lx * c - ly * s, cy + lx * s + ly * c, cz + z * sz))
        faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
        self.add(verts, faces)

    def beam(self, p0, p1, half_w, half_h):
        """Oriented rectangular bar between 3D points p0 and p1."""
        dx, dy, dz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
        length = math.sqrt(dx * dx + dy * dy + dz * dz)
        if length < 1e-6:
            return
        ux, uy, uz = dx / length, dy / length, dz / length
        # side vector perpendicular to beam and global Z (fallback X if vertical)
        ref = (0.0, 0.0, 1.0) if abs(uz) < 0.95 else (1.0, 0.0, 0.0)
        sx = uy * ref[2] - uz * ref[1]
        sy = uz * ref[0] - ux * ref[2]
        sz = ux * ref[1] - uy * ref[0]
        sl = math.sqrt(sx * sx + sy * sy + sz * sz)
        sx, sy, sz = sx / sl, sy / sl, sz / sl
        nx = sy * uz - sz * uy
        ny = sz * ux - sx * uz
        nz = sx * uy - sy * ux
        verts = []
        for p in (p0, p1):
            for a, b in ((-half_w, -half_h), (half_w, -half_h), (half_w, half_h), (-half_w, half_h)):
                verts.append((p[0] + a * sx + b * nx, p[1] + a * sy + b * ny, p[2] + a * sz + b * nz))
        faces = [
            (0, 3, 2, 1), (4, 5, 6, 7),
            (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
        ]
        self.add(verts, faces)

    def quad_prism(self, outer, inner, nu, ns):
        """Closed solid sheet from two (nu+1) x (ns+1) grids (outer, inner)."""
        n = len(outer)
        verts = outer + inner
        faces = []
        w = ns + 1
        for i in range(nu):
            for j in range(ns):
                a = i * w + j
                b = a + 1
                c = a + w + 1
                d = a + w
                faces.append((a, b, c, d))
                faces.append((d + n, c + n, b + n, a + n))
        for i in range(nu):
            a = i * w
            d = a + w
            faces.append((a, d, d + n, a + n))
            b = a + ns
            c = b + w
            faces.append((c, b, b + n, c + n))
        for j in range(ns):
            a = j
            b = j + 1
            faces.append((b, a, a + n, b + n))
            a = nu * w + j
            b = a + 1
            faces.append((a, b, b + n, a + n))
        self.add(verts, faces)

    def object(self, name, material_name, color):
        mesh = bpy.data.meshes.new(name + "Mesh")
        mesh.from_pydata(self.vertices, [], self.faces)
        mesh.validate(verbose=False)
        mesh.update()
        for p in mesh.polygons:
            p.use_smooth = True
        mat = bpy.data.materials.get(material_name) or bpy.data.materials.new(material_name)
        mat.diffuse_color = color
        mesh.materials.append(mat)
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.collection.objects.link(obj)
        return obj


def build_blades():
    geo = Geometry()
    nu, ns = 44, 10
    for blade in range(BLADES):
        outer, inner = [], []
        for i in range(nu + 1):
            u = i / nu
            for j in range(ns + 1):
                s = -0.5 + j / ns
                half_t = blade_thickness(s) / 2.0
                outer.append(blade_point(blade, u, s, half_t))
                inner.append(blade_point(blade, u, s, -half_t))
        geo.quad_prism(outer, inner, nu, ns)
    return geo


def build_hub_and_structure():
    geo = Geometry()

    # ── Top bolted flange hub sitting cleanly at the blade crown ──
    geo.cylinder((0, 0, HUB_Z - 0.08), 0.34, 0.08, 36)        # main bearing flange
    geo.cylinder((0, 0, HUB_Z), 0.285, 0.045, 32)             # upper collar step
    geo.cylinder((0, 0, HUB_Z + 0.045), 0.195, 0.04, 28)      # top hub plate
    geo.cylinder((0, 0, HUB_Z + 0.085), 0.085, 0.055, 20)     # central spindle cap
    # 8 flange bolts around the hub ring
    for k in range(8):
        a = 2.0 * math.pi * k / 8.0 + math.pi / 8.0
        geo.cylinder((0.305 * math.cos(a), 0.305 * math.sin(a), HUB_Z - 0.005), 0.018, 0.032, 8)

    # ── 4 radial twin-rail spokes reaching FLUSH into each blade top ──
    r_top = radius(1.0)
    for blade in range(BLADES):
        a = blade_angle(blade, 1.0, 0.0)
        r0, r1 = 0.26, r_top + 0.022
        mid = (r0 + r1) / 2.0
        for tangent in (-0.036, 0.036):
            p = (mid * math.cos(a) - tangent * math.sin(a),
                 mid * math.sin(a) + tangent * math.cos(a), HUB_Z)
            geo.box(p, (r1 - r0, 0.026, 0.044), a)
        # Truss cross-rungs between twin rails
        for r in (0.35, 0.44, 0.52):
            p = (r * math.cos(a), r * math.sin(a), HUB_Z + 0.002)
            geo.box(p, (0.026, 0.092, 0.032), a)
        # Welded blade-root bracket shoe at outer spoke end
        shoe_r = r_top - 0.008
        geo.box((shoe_r * math.cos(a), shoe_r * math.sin(a), HUB_Z - 0.005), (0.055, 0.18, 0.072), a)
        # Inner hub gusset block
        geo.box((0.30 * math.cos(a), 0.30 * math.sin(a), HUB_Z - 0.005), (0.06, 0.155, 0.068), a)

    # ── Intermediate collar ring and 4 structural tie-struts ──
    z_mid = H * U_MID_STAY
    r_mid = radius(U_MID_STAY)
    geo.ring(z_mid - 0.028, z_mid + 0.028, 0.285, 0.335, 32)
    for blade in range(BLADES):
        a = blade_angle(blade, U_MID_STAY, 0.0)
        p0 = polar(0.32, a, z_mid)
        p1 = polar(r_mid + 0.005, a, z_mid)
        geo.beam(p0, p1, 0.022, 0.024)
        # Small saddle clamp where the strut meets the inner blade spine
        geo.box(polar(r_mid - 0.006, a, z_mid), (0.044, 0.105, 0.065), a)

    # ── Lower mounting spider anchoring the blade bottoms above the bearing race ──
    geo.ring(0.0, 0.095, 0.295, 0.375, 36)
    r_bot = radius(0.02)
    for blade in range(BLADES):
        a = blade_angle(blade, 0.02, 0.0)
        p0 = polar(0.34, a, 0.048)
        p1 = polar(r_bot + 0.015, a, 0.048)
        geo.beam(p0, p1, 0.036, 0.036)
        geo.box(polar(r_bot - 0.002, a, 0.052), (0.055, 0.165, 0.088), a)

    return geo


def build_top_collector_trays_and_cells():
    """Build angled top-facing collector wing-caps (metal bezel trays + recessed blue cells).

    Each blade gets a sleek framed solar fan pocket flush with its top edge, echoing the
    concept image's top photovoltaic panels so they catch the 45 deg overhead sunlight.
    """
    trays = Geometry()
    cells = Geometry()

    r_blade = radius(1.0)
    z_base = H - 0.032

    for blade in range(BLADES):
        # Span the upper pocket on both sides of the central twin-rail spoke,
        # leaving clear steel framing around the spoke rails and blade top edge.
        a_mid = blade_angle(blade, 1.0, 0.0)
        w_half = width(1.0) * 0.48 / r_blade  # angular half-width of blade top chord
        for side in (-1.0, 1.0):
            # Each half-wing sits beside the narrower twin-rail spoke and fans out to the blade top edge
            a_spoke = a_mid + side * (0.052 / ((CAP_R_IN + r_blade) * 0.5))
            a_wing = a_mid + side * (w_half + 0.045)
            a0, a1 = (a_spoke, a_wing) if side > 0 else (a_wing, a_spoke)
            r0, r1 = CAP_R_IN + 0.008, r_blade + 0.010

            # Metal backing bezel tray (tilted slightly up toward outer rim for specular read)
            nr, na = 2, 4
            outer, inner = [], []
            for ir in range(nr + 1):
                fr = ir / nr
                r = r0 + (r1 - r0) * fr
                zt = z_base + 0.032 * fr
                for ia in range(na + 1):
                    fa = ia / na
                    a = a0 + (a1 - a0) * fa
                    outer.append(polar(r, a, zt))
                    inner.append(polar(r, a, zt - 0.026))
            trays.quad_prism(outer, inner, nr, na)

            # Outer bezel rim bars flanking the tray
            for r_edge in (r0, r1):
                zt = z_base + 0.032 * ((r_edge - r0) / (r1 - r0)) + 0.009
                trays.beam(polar(r_edge, a0, zt), polar(r_edge, a1, zt), 0.010, 0.010)
            for a_edge in (a0, a1):
                trays.beam(polar(r0, a_edge, z_base + 0.009), polar(r1, a_edge, z_base + 0.041), 0.010, 0.010)

            # Recessed blue silicon cell grid (2 radial rows x 3 arc columns per wing)
            rows, cols = 2, 3
            for row in range(rows):
                fr0 = (row + 0.08) / rows
                fr1 = (row + 0.92) / rows
                for col in range(cols):
                    fa0 = (col + 0.07) / cols
                    fa1 = (col + 0.93) / cols
                    co, ci = [], []
                    for fr in (fr0, fr1):
                        r = r0 + (r1 - r0) * fr
                        zt = z_base + 0.032 * fr
                        for fa in (fa0, fa1):
                            a = a0 + (a1 - a0) * fa
                            co.append(polar(r, a, zt + 0.012))
                            ci.append(polar(r, a, zt + 0.001))
                    cells.quad_prism(co, ci, 1, 1)

    return trays, cells


def build_outer_band_cells():
    """Slim framed solar-cell strip on the upper outer face of each blade (visible from side)."""
    geo = Geometry()
    rows, cols = 3, 4
    for blade in range(BLADES):
        for row in range(rows):
            u0 = U_CELL0 + (U_CELL1 - U_CELL0) * (row + 0.10) / rows
            u1 = U_CELL0 + (U_CELL1 - U_CELL0) * (row + 0.90) / rows
            for col in range(cols):
                s0 = -0.45 + 0.90 * (col + 0.06) / cols
                s1 = -0.45 + 0.90 * (col + 0.94) / cols
                sub_u, sub_s = 2, 2
                outer, inner = [], []
                for i in range(sub_u + 1):
                    u = u0 + (u1 - u0) * i / sub_u
                    for j in range(sub_s + 1):
                        s = s0 + (s1 - s0) * j / sub_s
                        ht = blade_thickness(s) / 2.0
                        outer.append(blade_point(blade, u, s, ht + 0.008))
                        inner.append(blade_point(blade, u, s, ht + 0.001))
                geo.quad_prism(outer, inner, sub_u, sub_s)
    return geo


def export(objects, filename):
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.export_scene.gltf(filepath=str(ASSETS / filename), export_format="GLB", use_selection=True)


def bounds(geo):
    xs, ys, zs = zip(*geo.vertices)
    return {"min": [min(xs), min(ys), min(zs)], "max": [max(xs), max(ys), max(zs)],
            "size": [max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs)]}


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    metal = build_blades()
    hub = build_hub_and_structure()
    metal.add(hub.vertices, hub.faces)
    trays, top_cells = build_top_collector_trays_and_cells()
    metal.add(trays.vertices, trays.faces)

    cells = build_outer_band_cells()
    cells.add(top_cells.vertices, top_cells.faces)

    m = bounds(metal)
    c = bounds(cells)
    mcx, mcy = (m["min"][0] + m["max"][0]) / 2.0, (m["min"][1] + m["max"][1]) / 2.0
    ccx, ccy = (c["min"][0] + c["max"][0]) / 2.0, (c["min"][1] + c["max"][1]) / 2.0
    cells.vertices = [(x + mcx - ccx, y + mcy - ccy, z) for x, y, z in cells.vertices]

    metal_obj = metal.object("rotor-metal", "FA_RotorSteelPreview", (0.68, 0.68, 0.66, 1.0))
    cells_obj = cells.object("rotor-cells", "FA_RotorCellsPreview", (0.12, 0.30, 0.48, 1.0))
    export([metal_obj], "rotor.glb")
    export([cells_obj], "rotor-cells.glb")

    meta = {
        "h": H, "blades": BLADES, "twist": TWIST, "cell_u0": U_CELL0,
        "metal_bounds": bounds(metal), "cells_bounds": bounds(cells),
        "bbox_centre": [mcx, mcy], "spin_pivot": [-mcx, -mcy, 0],
        "cells_spec_z_offset": min(v[2] for v in cells.vertices),
        "cells_height": bounds(cells)["size"][2],
    }
    (ASSETS / "rotor-meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print("ROTOR_META", json.dumps(meta))


if __name__ == "__main__":
    main()
