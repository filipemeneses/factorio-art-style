"""`kit.py parts` and `kit.py new`: the part catalogue in a page, and a starter spec that builds.

`parts` reads blender/fakit statically (no Blender needed): each part type's defaults from
parts.DEFAULTS plus every key its builder reads (`p["key"]`, `p.get("key", default)`), and the
first line of the builder's docstring. `parts TYPE` adds the notes from docs/SPEC.md.

`new SPEC.yaml --copy TYPE/NAME` writes a building spec around a vanilla prototype: its footprint,
the stats the mod writes back (crafting categories and speed, a drill's mining speed, a lab's
research speed...), and for each of its pipe connections a `port` with a vessel standing over the
stub, in all four facings. TYPE is one the mod writer ships (kit_mod.TYPES): crafting machines,
mining drills, storage tanks, labs, beacons, solar panels, accumulators and containers. It starts
from the kit's measured render settings, so `kit.py build` passes the style checks
(tools/style_checks.py) from the first run. It is a skeleton to reshape, not a design: keep the
ports and the vessels over them, and replace the rest.

`--copy ammo-turret/NAME` or `electric-turret/NAME` writes a turret instead (kind: turret, as
examples/autocannon-turret): a pedestal with `base: true` inside the footprint and a round head
on it that turns in 64 directions, barrels north. `--copy car/NAME` writes a vehicle (kind:
vehicle, as examples/ore-hauler): wheels, chassis, cab and rear body around the car's or tank's
collision box, in 64 directions. The mod keeps every stat of the copied turret or car, its
collision box included, so their `prototype` block is only `copy`.
"""

import ast
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FAKIT = ROOT / "blender" / "fakit"
SPEC_MD = ROOT / "docs" / "SPEC.md"
PLACEMENT = "id, type, at, on, z, rot, out, base, wear, burnish, assembly, playback, driven_by"
SQ2 = math.sqrt(2)
# Turret and vehicle types the starter writes, and their kind. The mod writer puts the head in every
# turret state and the body in a car's `animation`; these types share those fields. Left out:
# fluid-turret (its 2x3 base turns with its pipes, the mod gives it one pedestal picture),
# artillery-turret, spider-vehicle, locomotives and wagons (other picture fields).
ROTATED = {"ammo-turret": "turret", "electric-turret": "turret", "car": "vehicle"}


# ---------------------------------------------------------------------------------- catalogue

def _literal(node):
    try:
        return ast.literal_eval(node)
    except ValueError:
        return ast.unparse(node)


def _assigned(tree, name):
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
            return node.value
    return None


def _keys_read(fn):
    """{key: default or None} a builder reads from its part dict (its second argument)."""
    if len(fn.args.args) < 2:
        return {}
    p = fn.args.args[1].arg
    keys = {}
    for node in ast.walk(fn):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "get"
                and isinstance(node.func.value, ast.Name) and node.func.value.id == p and node.args
                and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
            keys.setdefault(node.args[0].value, _literal(node.args[1]) if len(node.args) > 1 else None)
        elif (isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and node.value.id == p
              and isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str)):
            keys.setdefault(node.slice.value, "required")
    return keys


def catalogue(fakit=FAKIT):
    """[(section, type, defaults, summary, moving)] in the order of parts.DEFAULTS, then the rest
    of BUILDERS."""
    src = (fakit / "parts.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    defaults = {k.value: _literal(v) for k, v in zip(_assigned(tree, "DEFAULTS").keys, _assigned(tree, "DEFAULTS").values)}
    moving = set(_literal(_assigned(tree, "MOVING_TYPES")))
    trees = {"parts": tree}
    funcs, homes = {}, {}
    for key, ref in zip(_assigned(tree, "BUILDERS").keys, _assigned(tree, "BUILDERS").values):
        mod, fname = (ref.value.id, ref.attr) if isinstance(ref, ast.Attribute) else ("parts", ref.id)
        if mod not in trees:
            trees[mod] = ast.parse((fakit / f"{mod}.py").read_text(encoding="utf-8"))
        homes[key.value] = mod
        funcs[key.value] = next((n for n in trees[mod].body if isinstance(n, ast.FunctionDef) and n.name == fname),
                                None)
    # section headings: the comments between the DEFAULTS entries
    section, sections = "building blocks", {}
    start = _assigned(tree, "DEFAULTS").lineno
    for line in src.splitlines()[start:_assigned(tree, "DEFAULTS").end_lineno]:
        m = re.match(r"\s*#\s*(.+?)\s*-*\s*$", line)
        if m:
            section = m.group(1).rstrip(" -")
        m = re.match(r'\s*"(\w+)":', line)
        if m:
            sections[m.group(1)] = section
    out = []
    for t in list(defaults) + [k for k in funcs if k not in defaults]:
        fn = funcs.get(t)
        keys = dict(defaults.get(t, {}))
        keys.update((k, v) for k, v in (_keys_read(fn) if fn else {}).items() if k not in keys)
        for k in ("id", "type", "at", "on", "z", "rot", "out", "base", "wear", "burnish", "seed"):
            keys.pop(k, None)
        doc = (ast.get_docstring(fn) or "").strip() if fn else ""
        summary = re.split(r"(?<=\.)\s", doc.replace("\n", " "), maxsplit=1)[0] if doc else ""
        out.append((sections.get(t, f"{homes.get(t, 'other')}.py parts"), t, keys, summary, t in moving))
    return out


def _value(v):
    if isinstance(v, str):
        return v
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(_value(x) for x in v) + "]"
    if v is None:
        return "-"
    return f"{v:g}" if isinstance(v, float) else str(v)


def spec_note(ptype, spec_md=SPEC_MD):
    """The notes column of docs/SPEC.md's row for this part type, or ''."""
    if not Path(spec_md).exists():
        return ""
    for line in Path(spec_md).read_text(encoding="utf-8").splitlines():
        if line.startswith(f"| `{ptype}` |"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            return cells[-1] if len(cells) >= 3 else ""
    return ""


def parts_text(ptype=None, width=150):
    """The catalogue as text: one line per type, or everything about one type."""
    cat = catalogue()
    if ptype:
        hit = next((c for c in cat if c[1] == ptype), None)
        if not hit:
            near = [c[1] for c in cat if ptype in c[1] or c[1] in ptype]
            raise SystemExit(f"no part type {ptype!r}" + (f" (did you mean {', '.join(near)}?)" if near else ""))
        section, t, keys, summary, moving = hit
        lines = [f"{t} ({section}{', moving' if moving else ''})", summary, ""]
        lines += [f"  {k}: {_value(v)}" for k, v in keys.items()]
        note = spec_note(t)
        lines += ["", f"Every part also takes: {PLACEMENT} (docs/SPEC.md, Parts)."]
        if note:
            lines += ["", "docs/SPEC.md: " + note]
        return "\n".join(lines)
    lines = [f"Part types (kit.py parts TYPE for one in full). Every part also takes {PLACEMENT}.",
             "Values are defaults; 'required' must be given."]
    section = None
    for sec, t, keys, summary, moving in cat:
        if sec != section:
            section = sec
            lines += ["", f"## {sec}"]
        head = f"{t}{'*' if moving else ''}: " + " ".join(f"{k}={_value(v)}" for k, v in keys.items())
        if summary:
            head += f"  - {summary}"
        lines.append(head if len(head) <= width else head[:width - 3] + "...")
    lines += ["", "* moves (animated)"]
    return "\n".join(lines)


# ---------------------------------------------------------------------------------- starter

def model_y(n, D):
    """Model y (metres) of tile position n north, `layout: tiles` (fakit compiler.depth_y)."""
    return SQ2 * n + (SQ2 - 1) / 2 * D


def tile_n(y, D):
    return (y - (SQ2 - 1) / 2 * D) / SQ2


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def vessel_at(side, off, W, D, r):
    """[x, n] for a vessel of radius r standing over the stub of a port on `side` at `off`: it
    covers the stub's inner end and stays inside the tile square. A port stub runs 0.85 m in from
    the edge and stands 0.33 m south of its connection (fakit compiler.port_placement)."""
    e, back = 0.06, model_y(D / 2, D)
    if side in ("south", "north"):
        x = _clamp(off, -(W / 2 - e - r), W / 2 - e - r)
        y = -D / 2 + 0.3 + r if side == "south" else back - 0.35 - r
    else:
        x = (W / 2 - 0.15 - r) * (1 if side == "east" else -1)
        y = _clamp(model_y(off, D) - 0.33, -D / 2 + e + r, back - e - r)
    return [round(x, 2), round(tile_n(y, D), 2)]


def row_fillers(vessels, W, D, least=0.8, r_max=0.45):
    """[(side, at, radius)]: a drum in each gap of 0.8 m or more along a side that has vessels.
    vessels: [((x, y) model metres, radius, side)]. A gap is measured against every round part
    near the row, the other sides' included, so two rows never both put a drum in a corner."""
    back = model_y(D / 2, D)
    circles = [(c, r) for c, r, _ in vessels]
    out = []
    for side in ("south", "north", "west", "east"):
        if not any(sd == side for _, _, sd in vessels):
            continue
        ns = side in ("south", "north")
        lo, hi = (-W / 2, W / 2) if ns else (-D / 2, back)
        row = {"south": -D / 2 + 0.3 + r_max, "north": back - 0.35 - r_max,
               "west": -(W / 2 - 0.15 - r_max), "east": W / 2 - 0.15 - r_max}[side]
        near = [(c, r) for c, r in circles if abs((c[1] if ns else c[0]) - row) < r + r_max]
        taken = sorted(((c[0] if ns else c[1]) - r, (c[0] if ns else c[1]) + r) for c, r in near)
        free, start = [], lo + 0.06
        for a, b in taken:
            if a > start:
                free.append((start, a))
            start = max(start, b)
        if hi - 0.06 > start:
            free.append((start, hi - 0.06))
        for a, b in free:
            if b - a < least:
                continue
            r = round(min(r_max, (b - a) / 2 - 0.03), 2)
            mid = (a + b) / 2
            if ns:
                at = vessel_at(side, mid, W, D, r)
                xy = (at[0], model_y(at[1], D))
            else:
                x = vessel_at(side, 0, W, D, r)[0]
                y = _clamp(mid, -D / 2 + 0.06 + r, back - 0.06 - r)
                at, xy = [x, round(tile_n(y, D), 2)], (x, y)
            out.append((side, at, r))
            circles.append((xy, r))
    return out


def _yaml(v):
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, str):
        return f'"{v}"' if v[:1] in "@*&!%" or v in ("", "yes", "no", "on", "off") else v
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(_yaml(x) for x in v) + "]"
    return f"{v:g}" if isinstance(v, float) else str(v)


def _part(d):
    return "  - {" + ", ".join(f"{k}: {_yaml(v)}" for k, v in d.items()) + "}"


def starter(name, title, copy, tiles, connections=(), fields=None, *, four=None, still=False, notes=()):
    """The YAML text of a starter spec. connections: [(side, offset, flow)] from the prototype
    (tools/style_checks.connections); fields: the prototype's stats to keep, {key: value}
    (crafting_categories, crafting_speed, mining_speed...). four: one model per facing (default:
    with connections). still: the type shows one still picture, so the starter has no fan.
    notes: comment lines about the type."""
    W, D = tiles
    s = _clamp(min(W, D) / 5, 0.7, 1.2)                 # height scale: a 3x3 is lower than a 5x5
    ports = bool(connections)
    four = ports if four is None else four
    lines = [
        f"# {title}: a starter from `kit.py new`, around {copy}. Reshape it: keep each port and",
        "# the vessel over it (the game's pipe runs in under it), replace the body, add parts",
        "# (`kit.py parts` lists them). Positions are [x east, n north] in tiles on the game's grid,",
        f"# from -{W / 2:g} to {W / 2:g} across and -{D / 2:g} to {D / 2:g} north; heights and sizes are metres.",
        *(f"# {n}" for n in notes),
        "#",
        "#   python tools/kit.py look   THIS.yaml --blockout    # grey model, every facing",
        "#   python tools/kit.py all    THIS.yaml --mod mods/NAME",
        "#   python tools/kit.py verify THIS.yaml --mod mods/NAME",
        f"name: {name}",
        f"title: {title}",
        "kind: building",
        f"tiles: [{W}, {D}]",
        "layout: tiles",
    ]
    if four:
        lines.append("directions: 4                  # one model per facing: "
                     + ("the connections turn with it" if ports else "it turns in the game"))
    lines += ["loop: 32", "animation_speed: 0.5",
              "palette: {paint: green, light: cream, accent: red, frame: iron, metal: steel, deck: steel}",
              "prototype:", f"  copy: {copy}"]
    for k, v in (fields or {}).items():
        if v is not None:
            lines.append(f"  {k}: {_yaml(v)}")
    if ports:
        lines.append("  fluid_boxes: keep")
    lines += ["", "parts:"]
    vessels = []
    if ports:
        lines.append("  # the copied prototype's pipe connections, and a vessel over each (about 0.3 tiles in)")
        counts = {}
        for side, off, flow in connections:
            kind = "in" if flow == "input" else "out" if flow == "output" else "io"
            counts[kind] = counts.get(kind, 0) + 1
            pid = f"{kind}-{counts[kind]}"
            along = [o for sd, o, _ in connections if sd == side and o != off]
            gap = min([abs(o - off) for o in along] + [2.0])
            r = round(_clamp(gap / 2 - 0.08, 0.45, 0.58), 2)
            h = round(max(1.0, (1.0 if side == "south" else 1.5 if side == "north" else 1.2) * s), 2)
            at = vessel_at(side, off, W, D, r)
            vessels.append(((at[0], model_y(at[1], D)), r, side))
            lines.append(_part({"id": pid, "type": "port", "side": side, "offset": off}))
            lines.append(_part({"id": f"{pid}-vessel", "type": "cylinder", "at": at, "radius": r, "height": h,
                                "paint": "@frame" if side in ("north", "south") else "@paint", "bands": 2,
                                "rims": True, "bolts": 10, "top": "dome" if side == "north" else "flat"}))
        drums = row_fillers(vessels, W, D)
        if drums:
            lines.append("  # drums in the rest of each row, so the machinery fills the tile square")
        for i, (side, at, r) in enumerate(drums, 1):
            vessels.append(((at[0], model_y(at[1], D)), r, side))
            lines.append(_part({"id": f"drum-{i}", "type": "tank", "at": at, "radius": r,
                                "height": round(max(1.0, 1.1 * s), 2), "bands": 2}))
    # the body sits between the vessels, lapping them by 0.25 m
    back = model_y(D / 2, D)
    x0, x1, y0, y1 = -W / 2 + 0.12, W / 2 - 0.12, -D / 2 + 0.15, back - 0.2
    for (vx, vy), r, side in vessels:
        if side == "south":
            y0 = max(y0, vy + r - 0.25)
        elif side == "north":
            y1 = min(y1, vy - r + 0.25)
        elif side == "west":
            x0 = max(x0, vx + r - 0.25)
        else:
            x1 = min(x1, vx - r + 0.25)
    # square in plan: sizes turn with the facings but depth does not stretch, so a long, flat
    # body would leave the east and west facings bare (one facing fills the rectangle)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    if four:
        # a quarter turn makes an offset north one east: ports on three sides push the body off
        # centre, and it must still fit across in every facing (0.15 m spare for its leaning walls)
        off = max(abs(cx), abs(tile_n(cy, D)))
        bw = bd = round(min(max(x1 - x0, y1 - y0), W - 0.4, D - 0.4, min(W, D) - 0.3 - 2 * off), 2)
    else:
        bw, bd = round(x1 - x0, 2), round(y1 - y0, 2)
    L = min(bw, bd)
    up = round(0.55 * L, 2)
    # Round corners, leaning walls and a house turned off the grid: on the grey model the chemical
    # plant, assembling machine and oil refinery starters read 33-45 % straight lines with square,
    # upright boxes and 25-32 with these (vanilla's grey-model median is 25)
    lines += ["", "  # the body: replace it with the machine's own forms (vanilla packs round, stacked shapes).",
              "  # A low base between the vessels, a smaller house on it turned off the grid, a drum beside",
              "  # the house" + ("" if still else ", a fan on its roof"),
              _part({"id": "body", "type": "housing", "at": [round(cx, 2), round(tile_n(cy, D), 2)],
                     "size": [bw, bd, round(max(0.5, 0.6 * s), 2)], "corner": round(min(0.6, L / 4), 2),
                     "batter": 0.08, "roof": "flat", "greebles": 3}),
              _part({"id": "house", "type": "housing", "on": "body.top", "at": [round(0.15 * L, 2), round(0.12 * L, 2)],
                     "size": [up, up, round(0.9 * s, 2)], "corner": round(min(0.6, up / 2.6), 2), "batter": 0.1,
                     "rot": 25, "mask": True}),
              _part({"id": "drum", "type": "tank", "on": "body.top", "at": [round(-0.3 * L, 2), round(-0.05 * L, 2)],
                     "radius": round(_clamp(0.17 * L, 0.25, 0.7), 2), "height": round(1.3 * s, 2), "bands": 3}),
              *([] if still else [_part({"id": "fan", "type": "fan", "on": "house.top",
                                         "radius": round(_clamp(0.18 * up, 0.18, 0.5), 2), "blades": 6, "turns": 1})]),
              _part({"id": "status", "type": "lamp", "on": "drum.top", "color": "green"})]
    return "\n".join(lines) + "\n"


def _commands(what):
    return ["#", f"#   python tools/kit.py look   THIS.yaml --blockout    # grey model, {what}",
            "#   python tools/kit.py all    THIS.yaml --mod mods/NAME",
            "#   python tools/kit.py verify THIS.yaml --mod mods/NAME"]


def turret_starter(name, title, copy, tiles, ptype="ammo-turret"):
    """The YAML text of a turret starter, shaped as examples/autocannon-turret (accepted): a
    pedestal with `base: true` inside the footprint, which never turns, and a round domed head on
    it with a cupola, a mantlet and the guns pointing north, a drum on its side, a tint panel and a
    louvre. An electric turret gets one thick emitter in place of the two guns."""
    W, D = tiles
    s = min(W, D) / 2                                # 1 for the 2x2 gun and laser turrets
    laser = ptype == "electric-turret"
    m = lambda v: round(v * s, 2)                    # noqa: E731 (the autocannon's sizes, scaled)
    lines = [
        f"# {title}: a turret starter from `kit.py new`, around {copy}. Reshape it: keep a pedestal",
        f"# with `base: true` (it never turns and stays inside the {W:g}x{D:g} tiles) and a head on it, which",
        "# the game turns in 64 directions with its guns north. Positions are [x east, y north] in metres",
        "# from the turret's centre (`kit.py parts` lists the part types). Vanilla turrets are round, bare,",
        "# worn metal, with their colour in a few accents (brass rims, an ammo belt), not painted boxes.",
        *_commands("8 directions"),
        f"name: {name}", f"title: {title}", "kind: turret", f"tiles: [{W}, {D}]",
        "directions: 64                 # the head's; the pedestal is one still picture",
        "loop: 1",
        "palette: {paint: steel, light: cream, accent: red, frame: steel, metal: bare_steel}",
        f"prototype: {{copy: {copy}}}    # the mod keeps every stat of it",
        "", "parts:",
        "  # pedestal: never turns (base: true)",
        _part({"id": "pedestal", "type": "pedestal", "base": True, "radius": round(0.4 * min(W, D), 2),
               "height": m(0.42), "trim": None}),
        "", "  # head: everything else turns with the aim. A drum with a domed top, not a box",
        _part({"id": "head", "type": "cylinder", "on": "pedestal.top", "radius": m(0.46), "height": m(0.4),
               "rims": True, "bolts": 12, "top": "dome", "band_paint": "brass"}),
        _part({"id": "cupola", "type": "cylinder", "on": "head.top", "at": [m(-0.12), m(-0.08)], "radius": m(0.13),
               "height": m(0.12), "rims": True, "paint": "@metal", "band_paint": "@frame"}),
        _part({"id": "mantlet", "type": "box", "on": "head.north", "at": [0, m(0.06)], "out": m(-0.12),
               "size": [m(0.6 if laser else 0.7), m(0.2), m(0.36)], "paint": "@metal", "corner": m(0.06)}),
    ]
    if laser:
        lines.append(_part({"id": "emitter", "type": "barrel", "on": "mantlet.north", "at": [0, m(0.08)],
                            "length": m(0.75), "radius": m(0.09), "jacket": m(0.15)}))
    else:
        lines += [_part({"id": f"gun-{side}", "type": "barrel", "on": "mantlet.north", "at": [m(x), m(0.08)],
                         "length": m(0.95), "radius": m(0.06), "jacket": m(0.1)})
                  for side, x in (("left", -0.18), ("right", 0.18))]
    lines += [
        _part({"id": "capacitor" if laser else "ammo-drum", "type": "cylinder", "on": "head.east",
               "at": [m(0.05), m(0.02)], "out": m(-0.06), "radius": m(0.17), "height": m(0.5), "axis": "y",
               "bands": 2, "rims": True, "paint": "green", "band_paint": "@frame"}),
        _part({"id": "tint", "type": "mask_panel", "on": "head.south", "at": [0, m(0.12)], "out": m(-0.05),
               "size": [m(0.4), m(0.14)]}),
        _part({"id": "vent", "type": "louvre", "on": "head.west", "at": [0, m(0.1)], "out": m(-0.08),
               "size": [m(0.36), m(0.22)], "slats": 4}),
    ]
    return "\n".join(lines) + "\n"


def vehicle_starter(name, title, copy, tiles, box):
    """The YAML text of a vehicle starter, shaped as examples/ore-hauler (accepted) without its
    ore bed: four wheels astride the sides of the copied vehicle's collision box (box: [width,
    length] in tiles), a chassis with rounded corners, fenders, a cab at the front that narrows
    to its roof, windows, bumper and lamps facing north, a lying drum behind it and tail lamps."""
    W, D = tiles
    cw, cl = box
    k = cw / 1.4                                     # widths scale from the car's 1.4 tiles
    h = _clamp(cl / 2, 1.0, 1.3)                     # heights from its 2 tiles of length
    L = round(1.15 * cl, 2)                          # the ore hauler is 2.3 m long around the car
    r = round(_clamp(0.13 * L, 0.25, 0.36), 2)
    wx, fy, ry = round(cw / 2 - 0.04, 2), round(0.34 * L, 2), round(-0.31 * L, 2)
    body_w = round(cw - 0.32, 2)
    lines = [
        f"# {title}: a vehicle starter from `kit.py new`, around {copy}. Reshape it: the game turns it",
        f"# in 64 directions and keeps the {copy.partition('/')[2]}'s collision box, {cw:g} x {cl:g} tiles: the wheels",
        "# stand astride its sides. Its front faces north. Positions are [x east, y north] in metres from its",
        "# centre (`kit.py parts` lists the part types). Vanilla vehicles have rounded corners and cabs",
        "# that narrow to the roof: no CAD boxes.",
        *(["# The mod draws no turret on it (turret_animation = nil): model one on the body if it needs one."]
          if "tank" in copy else []),
        *_commands("8 directions"),
        f"name: {name}", f"title: {title}", "kind: vehicle", f"tiles: [{W}, {D}]",
        "directions: 64",
        "loop: 1",
        "palette: {paint: steel, light: cream, accent: red, frame: iron, metal: steel}",
        f"prototype: {{copy: {copy}}}    # the mod keeps every stat of it, its collision box too",
        "", "parts:",
    ]
    lines += [_part({"id": f"wheel-{a}{b}", "type": "wheel", "at": [sx * wx, y], "radius": r, "width": round(0.24 * k, 2)})
              for a, y in (("f", fy), ("r", ry)) for b, sx in (("l", -1), ("r", 1))]
    lines += [
        "  # rounded corners and a cab that narrows to the roof",
        _part({"id": "chassis", "type": "box", "at": [0, round(0.01 * L, 2)], "z": round(0.73 * r, 2),
               "size": [body_w, L, 0.2], "paint": "@metal", "bevel": 0.03, "corner": 0.1}),
        *[_part({"id": f"fender-{a}{b}", "type": "box", "on": "chassis.top", "at": [sx * round(cw / 2 - 0.08, 2), y],
                 "z": -0.02, "size": [round(0.3 * k, 2), round(0.3 * L, 2), 0.16], "paint": "@paint", "corner": 0.1,
                 "batter": 0.04})
          for a, y in (("f", fy), ("r", ry)) for b, sx in (("l", -1), ("r", 1))],
        "", "  # cab at the front, windscreen facing north",
        _part({"id": "cab", "type": "housing", "on": "chassis.top", "at": [0, round(0.27 * L, 2)],
               "size": [round(cw - 0.4, 2), round(0.33 * L, 2), round(0.58 * h, 2)], "panels": True, "roof": "flat",
               "roof_paint": "bare_steel", "greebles": 3, "mask": True, "corner": 0.18, "batter": 0.08}),
        _part({"id": "windscreen", "type": "box", "on": "cab.north", "at": [0, round(0.22 * h, 2)],
               "size": [round(cw - 0.6, 2), 0.04, round(0.26 * h, 2)], "paint": "glass", "bevel": 0.0}),
        *[_part({"id": f"side-window-{b}", "type": "box", "on": f"cab.{face}", "at": [x, round(0.25 * h, 2)],
                 "size": [round(0.18 * L, 2), 0.03, round(0.22 * h, 2)], "paint": "glass", "bevel": 0.0})
          for b, face, x in (("l", "west", 0.05), ("r", "east", -0.05))],
        _part({"id": "bumper", "type": "box", "on": "chassis.north", "at": [0, 0.0], "size": [round(cw - 0.2, 2), 0.12, 0.16],
               "paint": "bare_steel", "bevel": 0.02, "corner": 0.05}),
        *[_part({"id": f"lamp-{b}", "type": "lamp", "on": "cab.north", "at": [sx * round(0.38 * k, 2), 0.04],
                 "color": "orange", "size": 0.1}) for b, sx in (("l", -1), ("r", 1))],
        "", "  # rear body: what it carries or what drives it. A lying drum: seen from behind (the scored",
        "  # view) a flat-roofed box there read 51 % straight lines on the car's grey model, this 44. No rims:",
        "  # their ends lie flush with the drum's and render black. Steel with iron bands: a rusty-iron",
        "  # drum this size put chroma, warmth and strong colour over the car's and tank's",
        _part({"id": "rear", "type": "cylinder", "on": "chassis.top", "at": [0, round(-0.22 * L, 2)],
               "radius": round(min(0.36 * h, body_w / 2 - 0.05), 2), "height": round(0.48 * L, 2), "axis": "y",
               "bands": 3, "paint": "@paint", "band_paint": "@frame"}),
        *[_part({"id": f"tail-{b}", "type": "lamp", "on": "chassis.south", "at": [sx * round(cw / 2 - 0.22, 2), 0.1],
                 "color": "red", "size": 0.08}) for b, sx in (("l", -1), ("r", 1))],
    ]
    return "\n".join(lines) + "\n"


def collision_size(proto):
    """[width, length] in tiles of a prototype's collision box."""
    box = proto["collision_box"]
    if isinstance(box, dict):
        box = [box["left_top"], box["right_bottom"]]
    (x0, y0), (x1, y1) = ((p["x"], p["y"]) if isinstance(p, dict) else p for p in box)
    return [round(x1 - x0, 2), round(y1 - y0, 2)]


def type_notes(ptype, proto):
    """Comment lines for the starter about what the copied type shows in the game."""
    import kit_mod                                   # noqa: E402
    notes = []
    if ptype == "mining-drill" and proto and proto.get("vector_to_place_result"):
        x, y = proto["vector_to_place_result"]
        notes.append(f"It drops what it mines at [{x + 0.0:g}, {-y + 0.0:g}] (north facing): give it a chute there.")
    if ptype in kit_mod.STILL_TYPES:
        notes.append(f"A {ptype} shows one still picture (the first frame): moving parts stand still.")
    if ptype == "storage-tank":
        notes.append("The mod ships it without the fluid window vanilla's tank has.")
    return notes


def new_spec(path, copy, *, title=None, tiles=None, game=None, force=False):
    """Write a starter spec at `path`. game(copy) gives the prototype from the game's data (or None):
    its footprint and pipe connections. Returns the YAML text."""
    import style_checks                              # noqa: E402 (tools/ is on sys.path)
    path = Path(path)
    if path.exists() and not force:
        raise SystemExit(f"{path} exists: pass --force to overwrite it")
    import kit_mod                                   # noqa: E402
    ptype = copy.partition("/")[0]
    kind = ROTATED.get(ptype, "building")
    if kind == "building" and ptype not in kit_mod.TYPES:
        turrets = ", ".join(t for t, k in ROTATED.items() if k == "turret")
        raise SystemExit(f"new: --copy TYPE/NAME takes a type the kit's mod writer ships: "
                         f"{', '.join(kit_mod.TYPES)} (buildings), {turrets} (turrets), car (vehicles, "
                         f"the car or tank); not {ptype}")
    proto = game(copy) if game else None
    if proto is None and not tiles:
        raise SystemExit(f"new: no game data for {copy}: pass --tiles WxD"
                         + (" (and add ports by hand)" if kind == "building" else ""))
    if tiles is None:
        import gamedata                              # noqa: E402
        tiles = list(gamedata.footprint(proto))
    stem = path.stem.replace("_", "-")
    name = stem if stem.startswith("fa-") else f"fa-{stem}"
    title = title or stem.replace("-", " ").capitalize()
    if kind != "building":
        if kind == "turret":
            text = turret_starter(name, title, copy, tiles, ptype)
        else:                                        # without game data: the car's margins on WxD
            box = collision_size(proto) if proto else [round(tiles[0] - 0.6, 2), tiles[1]]
            text = vehicle_starter(name, title, copy, tiles, box)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return text
    conns = [(sd, off + 0.0, flow) for sd, off, flow in style_checks.connections(proto)] if proto else []
    fields = {k: proto.get(k) for k in kit_mod.TYPES[ptype]["fields"]} if proto else None
    facings = kit_mod.TYPES[ptype]["facings"]
    four = facings == 4 or (facings == "pipes" and bool(conns))
    text = starter(name, title, copy, tiles, conns, fields, four=four, still=ptype in kit_mod.STILL_TYPES,
                   notes=type_notes(ptype, proto))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return text
