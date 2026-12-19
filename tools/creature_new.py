"""`creature_kit.py new`: a starter creature spec that renders, packs and builds a mod as written.

A creature starts at form and likeness, not at YAML plumbing. The starter is the kit's lofted
body (a domed, plated loft, no generated mesh) at biter size on a narrow stance, with legs sized so
every run pose reaches the ground, a brood nest about as big as a biter spawner (no creatures on
it), three tiers and the power-parasite behaviour. It asks for only what a concept decides first:
the walking leg pairs, the size against a small biter and the body's proportions. With
`--ref FOLDER` it takes the palette from FOLDER/build/reference.json (`kit.py ref IMAGE --out
FOLDER --creature`) and writes `reference:`, so `creature_kit.py look` compares each look with
the concept.

design() is pure Python (Blender's interpreter imports it in tests/blender_creature.py); the
palette from a reference card needs numpy (tools/concept.py).
"""

import json
import math
import os
from pathlib import Path

# The kit's lofted body (blender/fakit/creature.py DEFAULTS): the model stays at these units and
# render.size scales it, so the head, eye, palp and plate defaults keep their proportions.
BODY_LENGTH = 0.66
HEAD_LENGTH = 0.14
BELLY = 0.28                 # body.belly: the side margin sits this share of the height above the belly
PLAN, TAPER = 2.4, 0.12      # body.plan and body.taper
PLATE_FRONT = 0.80           # body.plates[0]: where the head begins
COXA, TROCHANTER = 0.025, 0.018
# The arc mite's small tier is 1.35 tiles head to tail, which the user matched to a small biter.
BITER_BODY_TILES = 1.35
NEST_RADIUS_TILES = 1.85     # the arc mite's nest: about a biter spawner's size
STANCE = 0.6                 # feet this share of the body's full width out from the midline
SPREAD = (40.0, -45.0)       # front and rear pair, degrees forward from straight out
LEG_ROOM = 0.06              # model units, at least, from the trochanter's end to the ankle
EXTENSION = 0.8              # the longest run pose straightens the leg to this share of its length
BRACE = 0.92                 # and bracing the front feet on the pole while feeding, to this share
SIPHON = 0.05                # head.probe: the siphon's reach (creature.py DEFAULTS)
FEED_PITCH = 9.0             # feed.pitch: the body rears this many degrees to feed
TIERS = (("small", 1.0, 30, 0.05, "300kW", "#d08850", 0.2, "#7fd8ff", 0.0),
         ("medium", 1.35, 120, 0.06, "1.2MW", "#5e9c88", 0.32, "#9ab8ff", 0.3),
         ("big", 1.8, 450, 0.07, "3.5MW", "#4a5878", 0.38, "#c7a8ff", 0.6))
PALETTE = {"copper_dark": "#3a2217", "copper": "#74432e", "copper_light": "#aa6c47",
           "tarnish": "#55544a", "belly": "#3a2419", "joint": "#22170f", "hair": "#b9ae96",
           "talon": "#1d120c"}
LIMITS = {"legs": (2, 6), "size": (0.4, 3.0), "width": (0.35, 1.0), "height": (0.12, 0.7),
          "clearance": (0.08, 0.5)}


def _lerp(a, b, t):
    return a + (b - a) * t


def _r(v, n=3):
    return round(v, n)


def model_length(body_length=BODY_LENGTH, head_length=HEAD_LENGTH):
    """Head tip to tail of the lofted body in model units: the head starts 0.02 behind the first
    plate's front edge and the body ends at t = -1 (creature.py Creature._head, Shape.y)."""
    return (PLATE_FRONT + 1) / 2 * body_length - 0.02 + head_length


def _half_width(t, W):
    return W / 2 * max(0.0, 1.0 - abs(t) ** PLAN) ** (1.0 / PLAN) * (1.0 - TAPER * max(-t, 0.0) ** 2)


def _norm(v):
    n = math.sqrt(sum(x * x for x in v))
    return tuple(x / n for x in v) if n > 1e-9 else v


def _ankle_distance(hip, foot, tarsus):
    """Distance from the trochanter's end to the ankle, as creature.py Creature.solve poses a leg
    without knee_spread or ankle_inset: the femur and shin must span it."""
    flat = _norm((foot[0] - hip[0], foot[1] - hip[1], 0.0))
    cdir = _norm((flat[0], flat[1], -0.1))
    c1 = tuple(h + c * COXA for h, c in zip(hip, cdir))
    ankle = (foot[0] - flat[0] * 0.75 * tarsus, foot[1] - flat[1] * 0.75 * tarsus, foot[2] + 0.65 * tarsus)
    toward = _norm(tuple(a - c for a, c in zip(ankle, c1)))
    turn = _norm(tuple(0.75 * c + 0.25 * t for c, t in zip(cdir, toward)))
    c2 = tuple(c + t * TROCHANTER for c, t in zip(c1, turn))
    return math.dist(c2, ankle)


def _pitched(x, y, z, pitch=FEED_PITCH, lift=0.02):
    """A point of the body reared by `pitch` degrees about x and raised by `lift` (clip_feed)."""
    c, s = math.cos(math.radians(pitch)), math.sin(math.radians(pitch))
    return (x, y * c - z * s, y * s + z * c + lift)


def run_feet(stride, duty=0.5, lift=0.045, frames=16):
    """Every foot target of the run clip relative to its rest position, (dy, dz) per frame
    (creature.py clip_run)."""
    stroke = stride * duty
    out = []
    for f in range(frames):
        p = f / frames
        if p < duty:
            out.append((stroke * (0.5 - p / duty), 0.0))
        else:
            q = (p - duty) / (1.0 - duty)
            s = q * q * (3 - 2 * q)
            out.append((stroke * (-0.5 + s), lift * math.sin(math.pi * q)))
    return out


def design(pairs=4, size=1.0, width=0.6, height=0.3, clearance=0.22):
    """The starter's numbers as a creature spec dict (the keys creature.py reads). size: the small
    tier against a small biter; width, height (the dome) and clearance (belly height): shares of
    the body length."""
    for key, v in (("legs", pairs), ("size", size), ("width", width), ("height", height),
                   ("clearance", clearance)):
        lo, hi = LIMITS[key]
        if not lo <= v <= hi:
            raise SystemExit(f"new: --{key} {v:g} is outside {lo:g} to {hi:g}")
    L = BODY_LENGTH
    W, H, C = width * L, height * L, clearance * L
    total = model_length()
    render_size = BITER_BODY_TILES * size / total
    y0 = -HEAD_LENGTH * 0.35
    margin = C + BELLY * H                          # Shape.z: the side margin the hips hang under
    hip_z = margin - 0.012
    tarsus = min(0.12, max(0.035, 0.3 * hip_z))
    stride = 0.4 * total
    # on a low body the foot must land out from the hip, or the ankle meets the hip and the leg
    # folds flat: at least LEG_ROOM between the trochanter's end and the ankle
    drop = hip_z - 0.65 * tarsus
    least = COXA + TROCHANTER + 0.75 * tarsus + math.sqrt(max(0.0, LEG_ROOM ** 2 - drop ** 2))
    at, spread, reach, hips = [], [], [], []
    for i in range(pairs):
        u = i / (pairs - 1)
        t = _lerp(0.62, -0.5, u)
        a = _lerp(*SPREAD, u)
        hip = (0.7 * _half_width(t, W), y0 + t * L / 2, hip_z)
        # a narrow stance: every foot a little outside the shell's edge, the front feet forward
        r = max((STANCE * W - hip[0]) / math.cos(math.radians(a)), least)
        at.append(_r(t, 2))
        spread.append(round(a))
        reach.append(_r(r))
        hips.append((hip, a, r))
    # one set of segment lengths for every pair: the longest run pose straightens a leg to
    # EXTENSION of femur plus shin, so no foot misses the ground and the knees stay bent
    far, near = 0.0, 1.0
    for hip, a, r in hips:
        rest = (hip[0] + math.cos(math.radians(a)) * r, hip[1] + math.sin(math.radians(a)) * r, 0.0)
        for dy, dz in run_feet(stride):
            dist = _ankle_distance(hip, (rest[0], rest[1] + dy, dz), tarsus)
            far, near = max(far, dist), min(near, dist)
    # feeding: the front pair braces on the pole the siphon reaches (creature.py clip_feed)
    head_tip_y = y0 + PLATE_FRONT * L / 2 - 0.02 + HEAD_LENGTH
    head_tip_z = margin + 0.004 - 0.01
    probe = (0.0, 0.92 * SIPHON * 0.9 / math.hypot(0.92, 0.38), -0.38 * SIPHON * 0.9 / math.hypot(0.92, 0.38))
    wall = _pitched(0.0, head_tip_y + probe[1], head_tip_z + probe[2])[1] + 0.012
    hip, _, _ = hips[0]
    brace = _ankle_distance(_pitched(*hip), (0.09, wall, 0.15), tarsus)
    span = max(far / EXTENSION, brace / BRACE)
    # the femur is 0.42 of the span, unless the closest pose folds the leg tighter than femur and
    # shin allow (a low body): then the two come closer to equal
    femur = max(0.42, 0.5 - 0.45 * near / span) * span
    lower = span - femur
    head_w, head_h = 0.7 * W, 0.7 * H
    top = margin + H
    return {
        "body": {"length": L, "width": _r(W), "height": _r(H), "clearance": _r(C)},
        "head": {"length": HEAD_LENGTH, "width": _r(head_w), "height": _r(head_h), "antenna": 0},
        "legs": {"pairs": pairs, "at": at, "spread": spread, "reach": reach,
                 "femur": _r(femur), "genu": _r(0.14 * lower), "tibia": _r(0.86 * lower),
                 "tarsus": _r(tarsus), "radius": _r(0.024 * total)},
        "filaments": {"plates": [], "tail": 0},
        "render": {"size": _r(render_size), "px_per_tile": 96, "samples": 24,
                   "canvas": [_r(1.4 + 2.2 * top, 2), _r(1.3 + 1.3 * top, 2)]},
        "gait": {"frames": 16, "stride": _r(stride)},
        "nest": {"form": "brood", "radius": _r(NEST_RADIUS_TILES / render_size),
                 "canvas": [_r(4.1 * NEST_RADIUS_TILES / render_size, 2),
                            _r(3.75 * NEST_RADIUS_TILES / render_size, 2)],
                 "health": 350},
    }


# ---------------------------------------------------------------------------- reference colours

def _chroma(c):
    return math.hypot(c["lab"][1], c["lab"][2])


def _same_family(a, b, degrees=30.0, grey=6.0):
    """Two colours of one material: hues within `degrees`, or both about as grey (chroma)."""
    ca, cb = _chroma(a), _chroma(b)
    if min(ca, cb) < grey:
        return abs(ca - cb) < grey
    d = abs(math.degrees(math.atan2(a["lab"][2], a["lab"][1]) - math.atan2(b["lab"][2], b["lab"][1]))) % 360
    return min(d, 360 - d) < degrees


def _shade(c, dl, chroma=1.0):
    import concept                                   # noqa: E402 (numpy; tools/ is on sys.path)
    L, a, b = c["lab"]
    return concept.lab_hex((min(100.0, max(0.0, L + dl)), a * chroma, b * chroma))


def palette_from(colours):
    """(palette, weathering, notes) from a reference card's colours [{hex, lab, share}]: the
    shell's ramp (copper_dark, copper, copper_light) from the largest colour, the darkest and the
    largest lighter tone of its hue; tarnish patches from a second colour of another hue (or grey),
    verdigris crust from a vivid accent. A suggestion to compare in `look`, not a match."""
    cols = [c for c in colours if c["share"] >= 0.02] or list(colours)
    if not cols:
        return dict(PALETTE), {}, ["the card has no colours: kept the kit's copper"]
    mids = [c for c in cols if 12 <= c["lab"][0] <= 85]     # not black shadow, not glare
    main = max(mids or cols, key=lambda c: c["share"])
    pal, weather, notes = {"copper": main["hex"]}, {}, [f"shell {main['hex']} ({main['share'] * 100:.0f}%)"]
    darks = [c for c in cols if c["lab"][0] < main["lab"][0] - 8]
    dark = min(darks, key=lambda c: c["lab"][0]) if darks else None
    pal["copper_dark"] = dark["hex"] if dark else _shade(main, -22, 0.7)
    lights = [c for c in cols if c["lab"][0] > main["lab"][0] + 8 and _same_family(c, main)]
    light = max(lights, key=lambda c: c["share"]) if lights else None     # a tone, not a glint
    pal["copper_light"] = light["hex"] if light else _shade(main, 20, 0.9)
    used = [main, dark, light]
    others = [c for c in cols if c not in used and not _same_family(c, main) and c["share"] >= 0.04]
    second = max(others, key=lambda c: c["share"]) if others else None
    pal["tarnish"] = second["hex"] if second else _shade(main, -10, 0.4)
    if second:
        notes.append(f"tarnish patches {second['hex']} ({second['share'] * 100:.0f}%)")
    vivid = [c for c in colours if c["share"] >= 0.015 and _chroma(c) >= 25 and not _same_family(c, main)
             and c not in used and c is not second]
    if vivid:
        accent = max(vivid, key=_chroma)
        pal["verdigris"], pal["verdigris_light"] = accent["hex"], _shade(accent, 15)
        weather["verdigris"] = _r(min(0.35, max(0.1, 2 * accent["share"])), 2)
        notes.append(f"crust {accent['hex']} ({accent['share'] * 100:.0f}%)")
    base = dark or {"lab": [max(0.0, main["lab"][0] - 22)] + main["lab"][1:]}
    pal["belly"] = _shade(base, -2, 0.9)
    pal["joint"] = _shade(base, -4, 0.7)
    pal["talon"] = pal["joint"]
    pale = [c for c in cols if c["lab"][0] >= 65 and _chroma(c) < 15]
    pal["hair"] = max(pale, key=lambda c: c["lab"][0])["hex"] if pale else PALETTE["hair"]
    glow = [c for c in colours if c["share"] >= 0.01 and c["lab"][0] >= 65 and _chroma(c) >= 30]
    if glow:
        pal["glow"] = max(glow, key=_chroma)["hex"]
    order = ("copper_dark", "copper", "copper_light", "tarnish", "verdigris", "verdigris_light",
             "belly", "joint", "hair", "talon", "glow")
    return {k: pal[k] for k in order if k in pal}, weather, notes


def read_reference(folder):
    """The card `kit.py ref IMAGE --out FOLDER --creature` wrote: FOLDER/build/reference.json."""
    path = Path(folder) / "build" / "reference.json"
    if not path.exists():
        raise SystemExit(f"new: no {path}: run `python tools/kit.py ref IMAGE --out {folder} --creature` first")
    return json.loads(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------------------- text

def _yaml(v):
    if isinstance(v, str):
        return f'"{v}"' if v[:1] in "#@*&!%{[" or ":" in v or v in ("", "yes", "no", "on", "off") else v
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(_yaml(x) for x in v) + "]"
    if isinstance(v, float):
        return f"{v:g}"
    return str(v)


def _block(key, d, notes=None, indent="  "):
    """A YAML mapping with an optional comment after some of its keys."""
    notes = notes or {}
    lines = [f"{key}:"]
    for k, v in d.items():
        line = f"{indent}{k}: {_yaml(v)}"
        if k in notes:
            line = f"{line:<33} # {notes[k]}"
        lines.append(line)
    return lines


def starter(name, title, d, palette=None, weather=None, reference=None, ref_notes=()):
    """The YAML text of a starter spec from design() d, a palette and a `reference:`."""
    pal = palette or PALETTE
    size = d["render"]["size"]
    body, legs = d["body"], d["legs"]
    biter = d["render"]["size"] * model_length() / BITER_BODY_TILES
    L = body["length"]
    lines = [
        f"# {title}: a starter from `creature_kit.py new` ({legs['pairs']} walking leg pairs, about "
        f"{biter:.2g} small biter).",
        "# It renders, packs and builds a mod as written: reshape it toward the concept, form first.",
        "# Lengths are model units; render.size turns them into tiles. Keys left out take the defaults",
        "# in blender/fakit/creature.py (DEFAULTS); docs/CREATURES.md lists every key.",
        "#",
        f"#   python tools/creature_kit.py all  THIS.yaml --mod mods/fa-{name} --quick   # 4 directions",
        f"#   python tools/creature_kit.py look THIS.yaml --mod mods/fa-{name}           # build/look.png",
        f"name: {name}",
        f"title: {title}",
        "concept: |",
        f"  {title}: what it is and does, its body, legs, mouth and colours, its mood.",
        "  Peers: small biter (size, gait speed), small wriggler (a small pest), biter spawner (the nest).",
    ]
    if reference:
        lines += ["# The concept, compared with each look (creature_kit.py look, build/look-vs-reference.png).",
                  "# features: 3-6 things the design must keep: masses, silhouette, moving parts, colours."]
        lines += [f"# card: {n}" for n in ref_notes]
        lines += ["reference:", f"  image: {_yaml(reference['image'])}",
                  "  features: [" + ", ".join(json.dumps(str(f)) for f in reference.get("features", [])) + "]"]
    lines += ["",
              "# The body: a domed loft under shingled plates, the tintable shell (mask layer). Fit length,",
              "# width, height and clearance to the concept before the legs. For a shell from local",
              "# image-to-3D, set body.mesh (docs/CREATURES.md, Generated parts)."]
    lines += _block("body", body, {"width": f"{body['width'] / L:.2g} of the length",
                                   "height": "the dome over the side margin",
                                   "clearance": "belly height: the shins show below the plates"})
    lines += _block("head", d["head"], {"antenna": "none; beaded antennae: their length (0.15)"})
    lines += ["  # mouth: siphon (a needle into the pole) or fangs (probe, probe_radius); palp, palp_style:",
              "  # beads or armoured; eyes, eye"]
    lines += _block("legs", legs, {
        "pairs": "walking pairs only: palps and fangs are the head's",
        "at": "hips along the body, front 1 to rear -1",
        "spread": "degrees forward from straight out",
        "reach": "hip to foot in plan: feet just outside the shell",
        "femur": "femur + genu + tibia span every run pose",
        "radius": "the femur's"})
    lines += ["  # claw: talons or point; hair: bristles in leg radii; knee_spread, ankle_inset: a tucked stance"]
    lines += ["filaments: {plates: [], tail: 0}  # none; glowing filaments with arcs: plates [1, 2, 3, 4], "
              "per_plate 3"]
    lines += ["", "# Colours " + ("from the concept's card (kit.py ref --creature): compare them in `look`. The packer\n"
                                  "# checks value and chroma against vanilla's units: a darker or greyer concept shows LOW."
                                  if reference else "of the kit's copper chitin: take them from the concept's card.")]
    lines += _block("palette", pal)
    for k, v in (weather or {}).items():
        lines.append(f"{k}: {_yaml(v)}" + ("              # how much of the shell is crusted" if k == "verdigris"
                                           else ""))
    lines += ["",
              f"# size {size:g}: the small tier is {BITER_BODY_TILES * biter:.2f} tiles head to tail, "
              f"{biter:.2g} small biter. canvas is in model units.",
              "render: {" + ", ".join(f"{k}: {_yaml(v)}" for k, v in d["render"].items()) + "}",
              "gait: {" + ", ".join(f"{k}: {_yaml(v)}" for k, v in d["gait"].items()) + "}"
              + "   # stride: model units a loop; shorten it if a foot misses the ground",
              "",
              "# The nest: a living brood dome about a biter spawner's size, no creatures on it. Leave out",
              "# form for resin-bound eggs; nest.palette: hide, hide_light, root, root_light, egg, egg_light, cap."]
    n = d["nest"]
    lines += _block("nest", n, {"radius": f"model units: {n['radius'] * size:.2f} tiles at size {size:g}"})
    lines += ["",
              "# Tiers share the sheets, like vanilla's biters: scale, health, speed (tiles per tick) and tints.",
              "tiers:"]
    shell0 = (palette or {}).get("copper_light")
    for i, (tier, scale, health, speed, drain, tint, alpha, glow, evo) in enumerate(TIERS):
        if i == 0 and shell0:
            tint = shell0
        lines += [f"  - name: {tier}-{name}", f"    scale: {scale:g}", f"    health: {health}",
                  f"    speed: {speed:g}", f"    drain: {drain}", f'    shell_tint: "{tint}"',
                  f"    shell_alpha: {alpha:g}", f'    glow_tint: "{glow}"']
        if evo:
            lines.append(f"    min_evolution: {evo:g}")
    lines += ["",
              "# The mod's script: tools/creature_behaviors/power-parasite.lua (the kit's only behaviour so far).",
              "behavior: {type: power-parasite}"]
    return "\n".join(lines) + "\n"


def new_spec(path, *, title=None, pairs=4, size=1.0, width=0.6, height=0.3, clearance=0.22,
             ref=None, features=None):
    """Write a starter creature spec at `path` (never over an existing file). ref: the folder
    `kit.py ref IMAGE --out FOLDER --creature` wrote. Returns the YAML text."""
    path = Path(path)
    if path.exists():
        raise SystemExit(f"new: {path} exists: pick another name or delete it first")
    stem = path.stem.replace("_", "-").lower()
    name = stem[3:] if stem.startswith("fa-") else stem
    title = title or name.replace("-", " ").capitalize()
    d = design(pairs, size, width, height, clearance)
    palette = weather = reference = None
    notes = []
    if ref:
        card = read_reference(ref)
        palette, weather, notes = palette_from(card.get("colours") or [])
        image = Path(ref) / "reference.png"
        rel = os.path.relpath(image.resolve(), path.resolve().parent)
        reference = {"image": Path(rel).as_posix(), "features": list(features or [])}
        notes = [f"subject height / width {card.get('aspect', 0):.2f} (any angle: judge proportions, "
                 f"not the view), cut by {str(card.get('cut', '?')).split(' ')[0]}"] + notes
    text = starter(name, title, d, palette, weather, reference, notes)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return text
