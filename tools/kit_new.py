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
    if ptype not in kit_mod.TYPES:
        raise SystemExit(f"new: --copy TYPE/NAME takes a type the kit's mod writer ships: "
                         f"{', '.join(kit_mod.TYPES)}; not {ptype}")
    proto = game(copy) if game else None
    if proto is None and not tiles:
        raise SystemExit(f"new: no game data for {copy}: pass --tiles WxD (and add ports by hand)")
    if tiles is None:
        import gamedata                              # noqa: E402
        tiles = list(gamedata.footprint(proto))
    stem = path.stem.replace("_", "-")
    name = stem if stem.startswith("fa-") else f"fa-{stem}"
    title = title or stem.replace("-", " ").capitalize()
    conns = [(sd, off + 0.0, flow) for sd, off, flow in style_checks.connections(proto)] if proto else []
    fields = {k: proto.get(k) for k in kit_mod.TYPES[ptype]["fields"]} if proto else None
    facings = kit_mod.TYPES[ptype]["facings"]
    four = facings == 4 or (facings == "pipes" and bool(conns))
    text = starter(name, title, copy, tiles, conns, fields, four=four, still=ptype in kit_mod.STILL_TYPES,
                   notes=type_notes(ptype, proto))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return text
