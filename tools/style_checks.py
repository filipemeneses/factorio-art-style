"""Style checks for kit buildings: looks that were rejected in review, caught before any render.

`kit.py build` runs them on the spec and the compile report (every part's box, in model metres),
so they take no time and need no Blender. Each returns warnings in the report's issue format.
They are heuristics measured on accepted buildings, not rules of the game: read the message, and
leave a warning standing when the design calls for it.

- fluid connections: `fluid_boxes: keep` needs `directions: 4` and `layout: tiles`, and a `port`
  at each of the copied prototype's pipe connections (from the game's own data, when it is
  installed);
- a body over every port, so the game's pipe runs into the building instead of stopping on bare
  ground;
- little bare footprint: vanilla buildings fill their tile square with machinery;
- few large square-cornered boxes: grid-aligned boxes read as CAD, vanilla's bodies are rounded.

See docs/STYLE_GUIDE.md: "Pipes (measured)" and "Form (measured)".
"""

import math

SIDES = {0: "north", 4: "east", 8: "south", 12: "west"}
PORT_CLEAR = 0.15       # m: a body over a port rises at least this far above the stub
MACHINE_HEIGHT = 0.45   # m: lower parts (decks, slabs, plinths) read as base, not machinery
BARE_LIMIT = 0.30       # share of the footprint with no machinery over it (accepted: 16-24%)
SQUARE_SIZE = 0.5       # m, longest side: smaller square boxes are trim, not form
SQUARE_LIMIT = 3        # large square-cornered boxes before it reads as CAD (accepted: 0-2)
CORNERED = {"box": 0.0, "housing": 0.15, "plinth": 0.3, "hopper": 0.08}   # type: default corner


def footprint(spec, tiles):
    """(x0, y0, x1, y1) of the tile square in model metres. `layout: tiles` stretches depth by
    sqrt2 and keeps the front edge (fakit compiler.depth_y)."""
    W, D = tiles
    if spec.get("layout") == "tiles":
        s = math.sqrt(2)
        return -W / 2, -D / 2, W / 2, s * D / 2 + (s - 1) / 2 * D
    return -W / 2, -D / 2, W / 2, D / 2


def ports_of(spec):
    """{id: (side, offset)} of the spec's port parts."""
    return {p["id"]: (p.get("side", "south"), float(p.get("offset", 0.0)))
            for p in spec.get("parts", []) if p.get("type") == "port"}


def connections(proto):
    """Sorted [(side, offset, flow)] of a prototype's ordinary pipe connections, north facing.
    `offset` is the spec's: x along north and south sides, tiles north along east and west."""
    boxes = list(proto.get("fluid_boxes") or [])
    if isinstance(proto.get("fluid_boxes"), dict):
        boxes = list(proto["fluid_boxes"].values())
    boxes += [proto[k] for k in ("fluid_box", "input_fluid_box", "output_fluid_box")
              if isinstance(proto.get(k), dict)]
    out = set()
    for box in boxes:
        if not isinstance(box, dict):
            continue
        for c in box.get("pipe_connections") or []:
            side = SIDES.get(c.get("direction"))
            pos = c.get("position") or (c.get("positions") or [None])[0]     # positions: one per facing
            if side is None or c.get("connection_type", "normal") != "normal" or pos is None:
                continue
            x, y = (pos["x"], pos["y"]) if isinstance(pos, dict) else pos
            offset = float(x) if side in ("north", "south") else -float(y)
            out.add((side, offset, c.get("flow_direction", "input-output")))
    return sorted(out)


def _fmt(side, off):
    return f"{side} {off:g}"


def check_fluids(spec, game=None):
    """Facings, layout and ports against the copied prototype. `game(copy)` returns the
    prototype dict from the game's data, or None when it is not available."""
    out = []
    proto = spec.get("prototype") or {}
    keeps = proto.get("fluid_boxes", "none") != "none"
    ports = ports_of(spec)
    four = spec.get("directions") == 4 or "gfx" in spec          # kit.py builds facings as directions 1
    if keeps and not four:
        out.append(("warning", None, "fluid_boxes: keep with one facing: the game turns the connections "
                                     "and not the picture; add directions: 4 (and judge the facings sheet)"))
    if ports and spec.get("layout") != "tiles":
        out.append(("warning", None, "ports sit on the game's tile grid only with layout: tiles"))
    if ports and not keeps:
        out.append(("warning", None, "port parts but no fluid boxes: add fluid_boxes: keep under prototype, "
                                     "or the game's pipes will not join them"))
    north = spec.get("gfx", spec.get("name")) == spec.get("name")   # turned facings have turned ports
    if not (keeps and north and game):
        return out
    copy = proto.get("copy")
    target = game(copy) if copy else None
    if target is None:
        return out
    want = connections(target)
    have = {(s, o) for s, o in ports.values()}
    need = {(s, o) for s, o, _ in want}
    missing = [(s, o, f) for s, o, f in want if (s, o) not in have]
    if missing:
        lines = ", ".join(f"{_fmt(s, o)} ({f})" for s, o, f in missing)
        side, off, _ = missing[0]
        out.append(("warning", None, f"no port where {copy.split('/')[-1]} has a pipe connection: {lines}. "
                                     f"Add e.g. {{type: port, side: {side}, offset: {off:g}}} (ignore this "
                                     "if the mod's own Lua moves the fluid boxes)"))
    for pid, (s, o) in ports.items():
        if (s, o) not in need:
            where = ", ".join(_fmt(s2, o2) for s2, o2, _ in want) or "none"
            out.append(("warning", pid, f"port at {_fmt(s, o)} has no pipe connection in {copy.split('/')[-1]} "
                                        f"(it has: {where}; ignore this if the mod's own Lua moves them)"))
    return out


def uncovered_ports(spec, boxes):
    """[(port id, side)] with no body standing over the stub's inner end."""
    out = []
    for pid, (side, _) in ports_of(spec).items():
        b = boxes.get(pid)
        if not b:
            continue
        lo, hi = b["lo"], b["hi"]
        along = 1 if side in ("north", "south") else 0           # the stub's axis
        across = 1 - along
        inner = {"south": hi[1], "north": lo[1], "west": hi[0], "east": lo[0]}[side]
        point = [0.0, 0.0]
        point[along] = inner
        point[across] = (lo[across] + hi[across]) / 2
        width = hi[across] - lo[across]
        covered = False
        for qid, q in boxes.items():
            if qid == pid or q.get("type") in ("port", "pipe"):
                continue
            ql, qh = q["lo"], q["hi"]
            if ql[2] > hi[2] or qh[2] < hi[2] + PORT_CLEAR:
                continue                                         # off the ground, or no taller than the stub
            if qh[across] - ql[across] < 0.9 * width:
                continue                                         # a post, not a body
            if all(ql[i] - 0.02 <= point[i] <= qh[i] + 0.02 for i in (0, 1)):
                covered = True
                break
        if not covered:
            out.append((pid, side))
    return out


def bare_share(spec, report, step=0.05):
    """Share of the footprint with no part at least MACHINE_HEIGHT tall over it (part boxes)."""
    x0, y0, x1, y1 = footprint(spec, report["tiles"])
    tall = [(b["lo"], b["hi"]) for b in report.get("part_boxes", {}).values()
            if b.get("type") != "port" and b["hi"][2] >= MACHINE_HEIGHT]
    nx, ny = max(1, round((x1 - x0) / step)), max(1, round((y1 - y0) / step))
    bare = 0
    for i in range(nx):
        x = x0 + (i + 0.5) * (x1 - x0) / nx
        cols = [(lo, hi) for lo, hi in tall if lo[0] <= x <= hi[0]]
        for j in range(ny):
            y = y0 + (j + 0.5) * (y1 - y0) / ny
            if not any(lo[1] <= y <= hi[1] for lo, hi in cols):
                bare += 1
    return bare / (nx * ny)


def square_boxes(spec):
    """Ids of large parts with square vertical corners."""
    out = []
    for p in spec.get("parts", []):
        t = p.get("type")
        if t not in CORNERED or float(p.get("corner", CORNERED[t])) > 0:
            continue
        size = p.get("size") or [1.0, 1.0]
        if max(float(size[0]), float(size[1])) >= SQUARE_SIZE:
            out.append(p.get("id", t))
    return out


def check(spec, report, game=None):
    """Style warnings for one compiled facing, as (level, part, message)."""
    if spec.get("kind", "building") != "building" or not report.get("part_boxes"):
        return []
    out = check_fluids(spec, game)
    for pid, side in uncovered_ports(spec, report["part_boxes"]):
        out.append(("warning", pid, f"nothing stands over this {side} port, so the game's pipe stops on bare "
                                    "ground: stand a vessel over the stub's inner end, about 0.3 tiles in"))
    bare = bare_share(spec, report)
    if bare > BARE_LIMIT:
        out.append(("warning", None, f"{bare:.0%} of the footprint has no machinery over it (limit "
                                     f"{BARE_LIMIT:.0%}): vanilla buildings fill their tile square"))
    square = square_boxes(spec)
    if len(square) > SQUARE_LIMIT:
        names = ", ".join(square[:6]) + (f" and {len(square) - 6} more" if len(square) > 6 else "")
        out.append(("warning", None, f"{len(square)} large square-cornered boxes ({names}): give them a "
                                     "corner (0.08-0.15) or use housing; grid-aligned boxes read as CAD"))
    return out
