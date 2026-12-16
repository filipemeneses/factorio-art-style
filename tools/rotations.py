"""Turn a `layout: tiles` building spec to another facing.

In that layout `at` and path points are tile positions as the game sees them (x east, n north, in
tiles from the centre), so a facing is a quarter turn of the ground plan, the same turn the game
gives the fluid connections. The camera and sun stay put: parts keep facing south, lying tanks and
boxes swap their sides, and each rotation is a real render, not a turned sprite.
"""
import copy

DIRECTIONS = ("north", "east", "south", "west")
SIDES = ("north", "east", "south", "west")          # in clockwise order


def turn(x, n, k):
    """(x, n) after k clockwise quarter turns, seen from above."""
    for _ in range(k % 4):
        x, n = n, -x
    return x, n


def _turn_list(v, k):
    x, n = turn(float(v[0]), float(v[1]), k)
    return [x + 0.0, n + 0.0] + list(v[2:])


def _turn_point(pt, k):
    """A path point: [x, n, z], 'id.face' or {at: 'id.face', offset: [dx, dn, dz]}."""
    if isinstance(pt, (list, tuple)):
        return _turn_list(pt, k)
    if isinstance(pt, dict):
        out = dict(pt, at=_turn_point(pt["at"], k))
        if "offset" in pt:
            out["offset"] = _turn_list(pt["offset"], k)
        return out
    pid, dot, face = str(pt).partition(".")
    if face in SIDES:
        face = SIDES[(SIDES.index(face) + k) % 4]
    return pid + dot + face


def _turn_port(p, k):
    side, off = p.get("side", "south"), float(p.get("offset", 0.0))
    edge = {"north": (off, 1.0), "south": (off, -1.0), "east": (1.0, off), "west": (-1.0, off)}
    x, n = edge[side]
    side = SIDES[(SIDES.index(side) + k) % 4]
    x, n = turn(x, n, k)
    p["side"], p["offset"] = side, (x if side in ("north", "south") else n) + 0.0


def rotate_spec(spec, direction):
    """The spec for one facing (an index into DIRECTIONS). North is the spec as written."""
    k = DIRECTIONS.index(direction)
    s = copy.deepcopy(spec)
    s["directions"] = 1
    s["gfx"] = spec["name"]
    if k == 0:
        return s
    s["name"] = f"{spec['name']}-{direction}"
    for p in s.get("parts", []):
        if p.get("type") == "port":
            _turn_port(p, k)
            continue
        mount = str(p.get("on", "ground")).partition(".")[2]
        if p.get("at") is not None and mount in ("", "top"):
            p["at"] = _turn_list(p["at"], k)
        if p.get("path") is not None:
            p["path"] = [_turn_point(v, k) for v in p["path"]]
        if k % 2:
            if p.get("axis") in ("x", "y"):
                p["axis"] = "y" if p["axis"] == "x" else "x"
            if p.get("type") in ("housing", "box", "hopper", "greebles"):
                for key in ("size", "area", "top", "bottom"):
                    if isinstance(p.get(key), list):
                        p[key] = [p[key][1], p[key][0]] + p[key][2:]
    return s
