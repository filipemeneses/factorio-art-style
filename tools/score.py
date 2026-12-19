#!/usr/bin/env python3
"""Style audit: does a Factorio entity sprite follow the vanilla art style?

Audit a standalone PNG, a packed kit spec or a game entity.

    python tools/score.py --image SPRITE.png --kind building --tiles 3x3 [--shadow SHADOW.png]
    python tools/score.py --mod path/to/my-mod --entity my-machine
    python tools/score.py examples/chemical-works/chemical_works.yaml --mod mods/fa-chemical-works   # kit output
    python tools/score.py --entity assembling-machine-2        # a game entity, scored against the others

--image takes one frame at 64 px per tile (vanilla's high-resolution scale) on a transparent
background, without a baked-in shadow (give the shadow as its own image, same canvas, with
--shadow). PNG audits use the bundled peer measurements unless --factorio or --enable is given.
--mod reads the game's data dump (tools/gamedata.py). It composites common layouts at frame 0,
north by default, excluding glow, light and tint passes. Inspect unusual prototypes.

  Rules (proxies for STYLE_GUIDE sections 2-4):
    west light                  brightness balance, shading and silhouette edges
    separate shadow             black, solid inside and cast east
    size and placement          width and bottom edge relative to the footprint

  Metrics: against vanilla peers of the same family (buildings and turrets: 26 entities; vehicles:
  6), measured on game sprites
    value mean / p95 / p99, bright pixels    light and highlight distribution
    chroma, warmth                             colour (CIELAB C*, not HSV saturation), red - blue
    strong / cool colour                       % of lit pixels with C* >= 25 (brass, orange rust,
                                               red paint) and % coloured green-to-blue
    straight lines, straight outline           % of edges / outline on long straight runs: boxes
                                               read as a diagram; vanilla's forms are round, stacked
    fine detail                                mean |Laplacian| of value: rivets, edges, grime
    shape contrast                             value spread at 16 px/tile: does it read zoomed out?
    mid detail                                 lightness detail 2-4 px across: parts, bolts, chips
    fine / coarse                              1 px detail over 8 px detail: noise or structure?
    colour grain                               local spread of hue and chroma: paint, rust and grime
                                               of different colours side by side
    hard edges                                 % of 1 px steps over 25 L*: over-sharpened outlines
    palette distance                           CIELAB distance from our 8 main colours to the peers'

  The starting band extends the peer range by half the pooled robust spread. The default vehicle
  group shares evidence on shape and detail with the larger pool, limits colour tolerances using
  vehicle variation and accounts for highlight headroom. See docs/WORKFLOW.md for the formulas.
  The scorecard says
  how many metrics vanilla sprites themselves miss when scored against the other peers, so "2 off"
  can be read against what vanilla does. tools/calibrate.py tests the bands on vanilla and on
  deliberately off-style edits of it.

Outputs (in --out): scorecard.md and .json, the audited frame, and where.png: maps of where the
sprite has straight runs, hard edges, highlights, strong and cool colour, fine detail and a zoomed-out view.

--critique sends your sprite and brief to a Gemini vision model and asks for a Factorio-style score
and concrete fixes. --blind sends your sprite AND the peer image you name (your responsibility:
use your own screenshots or art) and asks, with sides shuffled, which one is from the base game;
an indistinguishable sprite is picked about half the time. Needs GEMINI_API_KEY (sent in a header).
"""
import argparse
import base64
import io
import json
import os
import random
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gamedata  # noqa: E402

REFERENCE = ROOT / "docs" / "peers.json"
METRICS_VERSION = 2        # bump when a metric changes: invalidates the cached peer measurements
SPREAD = 0.5               # band = peers' range +- SPREAD x vanilla's robust spread
VEHICLE_PROFILE = "vehicle-v1"
OUTLINE_PROFILE = "vehicle-direction-v1"
DIRECTION_PROFILE = "vehicle-direction-v2"
HEADINGS = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")
STANDARD_PROFILE = "range-v1"
MIN_VEHICLES = 5  # The paired edit tests use six vehicles with one held out.
DETAIL = {"detail", "mid_detail", "fine_coarse", "hard_edges"}
STRUCTURE = DETAIL | {"shape_contrast", "straight_pct", "outline_straight_pct"}
COLOUR = {"chroma", "warmth", "colour_grain", "strong_pct", "cool_pct"}
# the peers a kind is scored against: turrets measure like buildings (they stand among them)
FAMILY = {"building": ("building", "turret"), "turret": ("building", "turret"), "vehicle": ("vehicle",)}
METRICS = {
    "value_mean": "mean brightness",
    "value_p95": "bright end (p95)",
    "value_p99": "highlights (p99)",
    "bright_pct": "% pixels above 0.85",
    "chroma": "colour (chroma C*)",
    "warmth": "warmth (R-B)",
    "detail": "fine detail",
    "shape_contrast": "shape contrast @16px/tile",
    "mid_detail": "mid detail (2-4 px)",
    "fine_coarse": "fine / coarse detail",
    "colour_grain": "colour grain",
    "hard_edges": "% hard 1-px edges",
    "strong_pct": "% strong colour (accents)",
    "cool_pct": "% cool colour",
    "straight_pct": "% straight lines",
    "outline_straight_pct": "% straight outline",
}
# metric -> (what to change when it is low, when it is high). Generic first; kit options in
# backticks (docs/SPEC.md, the skill's levers table has more).
FIX = {
    "value_mean": ("Lighter materials on the big areas the camera sees (roofs, tanks, decks); less dark "
                   "steel. Kit: `roof_paint`, `deck: concrete`, `metal: bare_steel`.",
                   "Darken or break up the biggest light area: a light roof often dominates."),
    "value_p95": ("Light top faces and bare metal facing up.",
                  "Fewer large surfaces facing the sun, or less exposure."),
    "value_p99": ("Rounded bare metal facing the sun (drums, rims, domes) for real highlights. Kit: "
                  "`pack: {highlights}`.", "Highlights are blown out: less exposure or highlight boost."),
    "bright_pct": ("Rounded bare metal facing the sun (drums, rims, domes). Kit: `pack: {highlights}`.",
                   "Reduce exposure or break up large, light surfaces facing up."),
    "chroma": ("Add colour areas: a warm majority (iron, cream, rust), a second family (olive or blue "
               "paint) and a few strong accents (brass, copper, red). Weathering cannot supply them.",
               "Keep colour in the accents: a plainer body, less rust and hazard trim. Kit: "
               "`trim: null`, `weathering: {rust_tones}` down."),
    "warmth": ("Warmer materials: iron, rust, brass, copper, cream; less blue-grey.",
               "Less orange rust and hazard yellow over big areas."),
    "detail": ("More small parts and texture: rivets, panels, louvres, greebles.",
               "Fewer tiny parts and stripes: noise reads as grit, not machinery."),
    "shape_contrast": ("Stronger value steps between big masses (light tops, darker walls) and a tall "
                       "element; check it zoomed out (16 px per tile).",
                       "Harsh contrast between big masses: soften the darkest or lightest area."),
    "mid_detail": ("Parts 4-8 cm across: bolts, brackets, small pipes, hatches, chips; occlusion in "
                   "crevices. Kit: `pack: {cavity, edges}`.",
                   "Fewer thin parallel rims and frames; less edge and cavity accent."),
    "fine_coarse": ("Fine texture (grime, chips) on the big parts.",
                    "The detail is 1 px noise: no sharpening, fewer and bigger parts, less grit."),
    "colour_grain": ("Parts of contrasting materials next to each other: brass on dark steel, copper "
                     "on cream, rust on bare metal. Texture alone doesn't get there.",
                     "Fewer competing hues side by side: group colours into larger areas."),
    "hard_edges": ("Crisper part silhouettes, a light edge highlight. Kit: `pack: {edges}`.",
                   "Thin bright rims and sharpening make hard 1 px steps: soften them. Kit: "
                   "`pack: {edges}` down, `sharpen: 0`."),
    "strong_pct": ("Brass, copper or red accents the camera sees: gears, rims, pipes, lamps.",
                   "Fewer saturated areas: keep strong colour to small accents."),
    "cool_pct": ("One olive-green or blue part of some size: a motor, a drum, a panel.",
                 "Fewer green or blue areas; keep blue to walls in shade."),
    "straight_pct": ("Add some straight structure with frames, seams or rails.",
                     "Round or chamfer housings, lean the walls inward and run pipes diagonally. "
                     "In the kit, try `corner_style: chamfer`, `corner` and `batter`."),
    "outline_straight_pct": ("Some straight structure on the silhouette.",
                             "Let pipes, tanks and wheels form the outline. Keep the base inside the footprint."),
    "palette": (None, "Colours outside vanilla's palette: iron, steel, brass, copper, cream, olive, "
                      "blue paint and rust tones."),
}
# rule -> (description, fix)
RULES = {
    "light": ("lit from the west (west faces lighter)",
              "Light comes from the west, the top left of the screen: put the sun there (the rig's "
              "light, blender/factorio_rig.py). Don't mirror the finished sprite."),
    "shadow_layer": ("shadow is its own layer",
                     "Render the shadow on its own and give it `draw_as_shadow = true`; never bake it "
                     "into the sprite."),
    "shadow_east": ("shadow cast east, past the right edge",
                    "Shadows fall to the east (right) with the sun in the west."),
    "shadow_black": ("shadow pixels are black",
                     "Use black RGB for the shadow. The game applies the tint."),
    "shadow_solid": ("opaque shadow interior",
                     "Keep the interior opaque. The game applies the shadow opacity."),
    "size": ("width relative to footprint",
             "Render at 64 px per tile and use `scale = 0.5`; the sprite should be about as wide as "
             "the footprint."),
    "footprint": ("bottom edge on the footprint",
                  "Fix the sprite's `shift` so its base sits on the footprint (bottom edge within "
                  "-0.8 to +0.45 tiles of the south edge)."),
}
GEMINI = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
BG = (98, 82, 62)          # dirt-like backdrop for model-facing images


# ---------------------------------------------------------------------------------------------
# metrics
# ---------------------------------------------------------------------------------------------
def palette(rgb, k=8, iters=12, seed=0):
    """k-means in CIELAB: (centres, weights)."""
    from spritesheet import lab as to_lab
    lab = to_lab(rgb.astype(np.float64) / 255)
    rng = np.random.default_rng(seed)
    if len(lab) > 20000:
        lab = lab[rng.choice(len(lab), 20000, replace=False)]
    cen = lab[rng.choice(len(lab), k, replace=False)]
    for _ in range(iters):
        lab_i = np.argmin(((lab[:, None, :] - cen[None]) ** 2).sum(-1), axis=1)
        for j in range(k):
            if (lab_i == j).any():
                cen[j] = lab[lab_i == j].mean(0)
    w = np.bincount(lab_i, minlength=k) / len(lab)
    return cen, w


def _erode(mask, n=1):
    m = mask
    for _ in range(n):
        p = np.pad(m, 1, constant_values=False)
        m = p[1:-1, 1:-1] & p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:]
    return m


def pixel_feel(c, op, maps=None):
    """How the pixels are made, measured in CIELAB inside the silhouette (3 px in from the edge).
    Blurs are normalised by the opaque mask, so the transparent outside doesn't count as detail.

    mid_detail    mean |G(0.7) - G(2.8)| of L*/100: detail 2-4 px across (parts, bolts, chips)
    fine_coarse   mean |L - G(0.7)| over mean |G(2.8) - G(5.6)|: 1 px detail against 8 px
                  detail. Vanilla is below 1: its detail is structure, not pixel noise.
    colour_grain  mean local std (sigma 1 px) of a* plus b*: rust, primer, grime and paint of
                  different hues next to each other. One-hue speckle scores low.
    hard_edges    % of pixels with a 1 px step of more than 25 L*: crisp outlines and sharpening
    """
    from spritesheet import gaussian
    inner = _erode(op, 3)
    if not inner.any():
        return {"mid_detail": 0.0, "fine_coarse": 0.0, "colour_grain": 0.0, "hard_edges": 0.0}
    lab = c.astype(np.float32)
    w = op.astype(np.float32)

    def blur(x, s):
        return gaussian(x * w, s) / np.maximum(gaussian(w, s), 1e-4)

    L = lab[..., 0] / 100.0
    g07, g28, g56 = blur(L, 0.7), blur(L, 2.8), blur(L, 5.6)
    residual = np.abs(L - g07)
    fine = residual[inner].mean()
    coarse = np.abs(g28 - g56)[inner].mean()

    def local_std(x):
        m = blur(x, 1.0)
        return np.sqrt(np.maximum(blur(x * x, 1.0) - m * m, 0))

    grain = (local_std(lab[..., 1]) + local_std(lab[..., 2]))[inner].mean()
    step = np.maximum(np.abs(L[:-1, 1:] - L[:-1, :-1]), np.abs(L[1:, :-1] - L[:-1, :-1]))
    if maps is not None:
        hard = np.zeros_like(op)
        hard[:-1, :-1] = (step > 0.25) & inner[:-1, :-1]
        maps["hard_edges"] = hard
        maps["fine_coarse"] = inner & (residual > 0.1)
    return {"mid_detail": float(np.abs(g07 - g28)[inner].mean()),
            "fine_coarse": float(fine / max(coarse, 1e-6)),
            "colour_grain": float(grain),
            "hard_edges": float((step[inner[:-1, :-1]] > 0.25).mean() * 100)}


def composition(c, opaque, maps=None):
    """Strong warm accents and cooler colours as shares of lit, opaque pixels."""
    lit = opaque & (c[..., 0] > 15)
    C = np.hypot(c[..., 1], c[..., 2])
    h = np.degrees(np.arctan2(c[..., 2], c[..., 1])) % 360
    cool = lit & (C >= 12) & (h >= 90) & (h < 330)
    strong = lit & (C >= 25) & ~cool
    if maps is not None:
        maps.update(strong_pct=strong, cool_pct=cool)
    n = max(lit.sum(), 1)
    return {"strong_pct": float(strong.sum() / n * 100), "cool_pct": float(cool.sum() / n * 100)}


def _runs(e, n):
    """Pixels of boolean image e that lie in horizontal runs of at least n pixels."""
    z = np.zeros((e.shape[0], 1), np.int8)
    d = np.diff(np.concatenate([z, e.astype(np.int8), z], axis=1), axis=1)
    rs, cs = np.nonzero(d == 1)
    _, ce = np.nonzero(d == -1)
    out = np.zeros(e.shape, bool)
    for r, a, b in zip(rs, cs, ce):
        if b - a >= n:
            out[r, a:b] = True
    return out


def _diag_runs(e, n):
    """Pixels of e in runs of at least n along either diagonal."""
    H, W = e.shape
    out = np.zeros(e.shape, bool)
    for flip in (False, True):
        a = e[:, ::-1] if flip else e
        o = np.zeros(e.shape, bool)
        for k in range(-H + 1, W):
            d = np.diagonal(a, k)
            if d.sum() < n:
                continue
            m = _runs(d[None, :], n)[0]
            idx = np.nonzero(m)[0]
            o[idx + max(0, -k), idx + max(0, k)] = True
        out |= o[:, ::-1] if flip else o
    return out


def form(L, op, maps=None, min_len=10, step=8.0):
    """How box-like the drawing is. straight_pct: share of lightness steps (> `step` L*) between
    neighbouring pixels that lie on horizontal or vertical runs of `min_len` px or more (box edges,
    seams, rails and frames in this camera). outline_straight_pct: share of the outline on straight
    runs, diagonals included. Vanilla's round, stacked forms keep both low."""
    inner = _erode(op, 2)
    eh = np.zeros(op.shape, bool)
    ev = np.zeros(op.shape, bool)
    eh[:-1] = (np.abs(L[1:] - L[:-1]) > step) & inner[:-1] & inner[1:]
    ev[:, :-1] = (np.abs(L[:, 1:] - L[:, :-1]) > step) & inner[:, :-1] & inner[:, 1:]
    edges = eh | ev
    straight = _runs(eh, min_len) | _runs(ev.T, min_len).T
    rim = op & ~_erode(op, 1)
    rim_straight = _runs(rim, min_len) | _runs(rim.T, min_len).T | _diag_runs(rim, min_len)
    if maps is not None:
        maps.update(straight_pct=straight, outline_straight_pct=rim_straight)
    return {"straight_pct": float(straight.sum() / max(edges.sum(), 1) * 100),
            "outline_straight_pct": float(rim_straight.sum() / max(rim.sum(), 1) * 100)}


FORM = ("straight_pct", "outline_straight_pct")


def form_numbers(im):
    """The form metrics of one RGBA frame at 64 px per tile."""
    from spritesheet import lab
    a = np.asarray(im.convert("RGBA"), dtype=np.float32) / 255.0
    return form(lab(a[..., :3].astype(np.float64))[..., 0], a[..., 3] > 0.5)


def reference_bands(kind="building"):
    """{metric: (lo, hi, median)} for a kind's default peers from the bundled vanilla
    measurements (docs/peers.json): no game needed."""
    ref = json.loads(REFERENCE.read_text(encoding="utf-8"))
    if ref["metrics_version"] != METRICS_VERSION:
        raise ValueError("stale peer reference. Regenerate it with tools/calibrate.py --export docs/peers.json")
    default = [n for group in gamedata.PEER_SETS.values() for n in group]
    pool = {n: ref["peers"][n] for n in default if n in ref["peers"]}
    peers = {n: pool[n] for f in FAMILY[kind] for n in gamedata.PEER_SETS[f] if n in pool}
    return make_bands(peers, pool, profile=VEHICLE_PROFILE if kind == "vehicle" else STANDARD_PROFILE)


def metrics(im, maps=None):
    from spritesheet import lab
    a = np.asarray(im.convert("RGBA"), dtype=np.float32) / 255.0
    op = a[..., 3] > 0.5
    rgb = a[..., :3]
    v = rgb.max(axis=2)
    vo = v[op]
    if len(vo) < 8:
        raise ValueError("too few visible pixels. Supply a frame with at least 8 pixels above half opacity.")
    c = lab(rgb.astype(np.float64))
    lap = np.abs(4 * v[1:-1, 1:-1] - v[:-2, 1:-1] - v[2:, 1:-1] - v[1:-1, :-2] - v[1:-1, 2:])
    inner = op[1:-1, 1:-1] & op[:-2, 1:-1] & op[2:, 1:-1] & op[1:-1, :-2] & op[1:-1, 2:]
    small = im.convert("RGBA").resize((max(1, im.width // 4), max(1, im.height // 4)), Image.BOX)
    sa = np.asarray(small, dtype=np.float32) / 255.0
    sop = sa[..., 3] > 0.9
    sv = sa[..., :3].max(axis=2)[sop]  # Pillow has already unpremultiplied the resized RGBA
    if maps is not None:
        maps.update(bright_pct=op & (v > 0.85), shape_contrast=small.resize(im.size, Image.NEAREST))
    return {
        "value_mean": float(vo.mean()),
        "value_p95": float(np.percentile(vo, 95)),
        "value_p99": float(np.percentile(vo, 99)),
        "bright_pct": float((vo > 0.85).mean() * 100),
        "chroma": float(np.hypot(c[..., 1][op], c[..., 2][op]).mean()),
        "warmth": float((rgb[..., 0] - rgb[..., 2])[op].mean()),
        "detail": float(lap[inner].mean()) if inner.any() else 0.0,
        "shape_contrast": float(sv.std()) if sv.size else 0.0,
        **pixel_feel(c, op, maps),
        **composition(c, a[..., 3] > 0.95, maps),
        **form(c[..., 0], op, maps),
        "pixels": int(op.sum()),
        "_palette": palette((rgb[op] * 255).astype(np.float64)),
    }


def palette_distance(p_ours, p_peers):
    """Weighted mean distance (CIELAB) from each of our colours to the nearest peer colour."""
    cen, w = p_ours
    allc = np.concatenate([c for c, _ in p_peers])
    d = np.sqrt(((cen[:, None] - allc[None]) ** 2).sum(-1)).min(axis=1)
    return float((d * w).sum())


# ---------------------------------------------------------------------------------------------
# Gemini critique / blind test
# ---------------------------------------------------------------------------------------------
def on_bg(im, pad=24):
    out = Image.new("RGBA", (im.width + pad * 2, im.height + pad * 2), BG + (255,))
    out.alpha_composite(im, (pad, pad))
    return out.convert("RGB")


def gemini(model, prompt, images, key, json_out=True):
    parts = [{"text": prompt}]
    for im in images:
        buf = io.BytesIO()
        im.save(buf, "PNG")
        parts.append({"inline_data": {"mime_type": "image/png", "data": base64.b64encode(buf.getvalue()).decode()}})
    body = {"contents": [{"role": "user", "parts": parts}]}
    if json_out:
        body["generationConfig"] = {"responseMimeType": "application/json"}
    data = json.dumps(body).encode()
    for attempt in range(5):                       # free-tier keys allow only a few calls a minute
        req = urllib.request.Request(GEMINI.format(model=model), data=data,
                                     headers={"x-goog-api-key": key, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                res = json.load(r)
            break
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="replace")[:300]
            if e.code not in (429, 500, 503) or attempt == 4:
                raise RuntimeError(f"Gemini HTTP {e.code}: {msg}") from None
            wait = 15 * (attempt + 1)
            print(f"  Gemini HTTP {e.code}, retrying in {wait}s", file=sys.stderr)
            time.sleep(wait)
    text = "".join(p.get("text", "") for p in res["candidates"][0]["content"]["parts"])
    return (json.loads(text) if json_out else text), res.get("usageMetadata", {})


CRITIQUE = """You are an art director at Wube Software reviewing a fan-made sprite for Factorio \
(2.0, high-resolution, 64 px per tile, orthographic camera 45 degrees from the south, sun from the \
west). It is a {kind} described as: {brief}.
Judge only how well it matches the base game's art style: lighting, materials and weathering, edge \
highlights, detail density and scale, colour palette, readability when zoomed out, silhouette.
Answer as JSON: {{"style_score": 1-10 (10 = indistinguishable from base-game art), \
"strengths": [short strings], "differences": [the most important differences from base-game art, \
most important first], "fixes": [concrete changes to the 3D model, materials or render that would \
close those differences]}}"""

BLIND = """One of these two images is a sprite from the base game Factorio. The other is fan-made \
in the same style. Which one is from the base game? Answer as JSON: {"base_game": "first" or \
"second", "confidence": 0-1, "reason": short string}"""


def ingame_pairs(folder):
    """(subject crop, compare crop, label) from an ingame_shot.py folder, equal-sized crops."""
    lay = json.loads((folder / "layout.json").read_text(encoding="utf-8"))
    shot = Image.open(folder / "day.png").convert("RGB")
    ppt, (cx, cy), (rw, rh) = lay["ppt"], lay["center"], lay["resolution"]
    ents = [e for e in lay["entities"] if e.get("placed")]
    subj = [e for e in ents if e["role"] == "subject"]
    comp = [e for e in ents if e["role"] == "compare"]
    if not subj or not comp:
        sys.exit(f"{folder}: needs a subject and a compare entity")
    w = max(e["box"][2] - e["box"][0] for e in subj + comp) + 2.5       # tiles, incl. shadow room
    h = max(e["box"][3] - e["box"][1] for e in subj + comp) + 3.5       # incl. tall parts above

    def crop(e):
        x0, y0, x1, y1 = e["box"]
        mx = ((x0 + x1) / 2 - cx) * ppt + rw / 2
        bottom = (y1 - cy) * ppt + rh / 2 + 0.5 * ppt
        top = max(0.0, bottom - h * ppt)                 # stay inside the shot: no black band
        bottom = min(float(shot.height), top + h * ppt)
        box = (mx - w * ppt / 2 + 0.6 * ppt, top, mx + w * ppt / 2 + 0.6 * ppt, bottom)
        return shot.crop(tuple(int(round(v)) for v in box))

    return [(crop(s_), crop(c), f"{c['name']} (in-game, {s_['direction']})") for s_ in subj for c in comp[:1]]


# ---------------------------------------------------------------------------------------------
# rules (STYLE_GUIDE sections 2-4)
# ---------------------------------------------------------------------------------------------
def light_measures(v, op, k=4):
    """Is the sprite lit from the west? Three views of it, each positive when the west is lighter:
    light_halves  value of the left 40 % minus the right 40 % (big masses; the layout can fool it)
    light_shading mean value step from a pixel to the one 2 px east, x100 (shading on every surface)
    light_runs    value at the west end of each horizontal run of the silhouette minus the east end
                  (sunlit west faces, shaded east faces)
    light         their mean, each in units of its typical vanilla size: > 0 for every vanilla
                  Nauvis entity, < 0 for every one of them mirrored."""
    _, xs = np.nonzero(op)
    if not xs.size or xs.min() == xs.max():
        return {}
    x0, x1 = xs.min(), xs.max()
    cols = np.arange(op.shape[1])[None]
    left, right = op & (cols < x0 + 0.4 * (x1 - x0)), op & (cols > x1 - 0.4 * (x1 - x0))
    halves = float(v[left].mean() - v[right].mean())
    pairs = (v[:, :-2] - v[:, 2:])[op[:, :-2] & op[:, 2:]]
    shading = float(pairs.mean() * 100) if pairs.size else 0.0
    lv, rv = [], []
    for y in range(op.shape[0]):
        d = np.diff(np.concatenate([[0], op[y].astype(np.int8), [0]]))
        for s, e in zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]):
            if e - s >= 3 * k:
                lv.append(v[y, s:s + k].mean())
                rv.append(v[y, e - k:e].mean())
    runs = float(np.mean(lv) - np.mean(rv)) if lv else 0.0
    return {"light": (halves / 0.1 + shading / 0.5 + runs / 0.15) / 3, "light_halves": halves,
            "light_shading": shading, "light_runs": runs}


def rule_measures(main, shadow=None, tiles=None):
    """main, shadow: (image, origin) with origin the entity position in px (None when unknown;
    a shadow from the same canvas as the main image shares its origin). tiles: (w, h) or None."""
    im, origin = main
    a = np.asarray(im.convert("RGBA"), dtype=np.float32) / 255.0
    op = a[..., 3] > 0.9
    v = a[..., :3].max(axis=2)
    out = light_measures(v, op)
    al = a[..., 3] > 0.5
    ays, axs = np.nonzero(al)
    if tiles:
        out["size"] = float((axs.max() - axs.min() + 1) / (tiles[0] * gamedata.PPT))
        if origin is not None:
            out["footprint"] = float((ays.max() + 1 - origin[1]) / gamedata.PPT - tiles[1] / 2)
    if shadow is not None:
        sim, so = shadow
        sa = np.asarray(sim.convert("RGBA"), dtype=np.float32) / 255.0
        sm = sa[..., 3] > 0.08
        if sm.any():
            o = origin if origin is not None else (0.0, 0.0)
            so = so if so is not None else (0.0, 0.0)
            sy, sx = np.nonzero(sm)
            out["shadow_dx"] = float(((sx.mean() - so[0]) - (axs.mean() - o[0])) / gamedata.PPT)
            out["shadow_right"] = float(((sx.max() - so[0]) - (axs.max() - o[0])) / gamedata.PPT)
            out["shadow_value"] = float(sa[..., :3][sm].max())
            out["shadow_alpha"] = float(np.percentile(sa[..., 3][sm], 90))
    return out


def check_rules(r, shadow_known):
    """rule -> (value shown, ok or None when it can't be checked)."""
    res = {"light": ((f"{r['light']:+.2f}", r["light"] > 0) if "light" in r else ("too little opaque area", None))}
    if "shadow_dx" in r:
        res["shadow_layer"] = ("yes", True)
        res["shadow_east"] = (f"{r['shadow_dx']:+.2f} / {r['shadow_right']:+.2f} tiles",
                              r["shadow_dx"] >= 0.1 and r["shadow_right"] >= 0.1)
        res["shadow_black"] = (f"max {r['shadow_value']:.3f}", round(r["shadow_value"] * 255) <= 3)
        res["shadow_solid"] = (f"p90 {r['shadow_alpha']:.2f}", r["shadow_alpha"] >= 0.95)
    elif shadow_known:
        res["shadow_layer"] = ("none", False)
    else:
        res["shadow_layer"] = ("not given (--shadow)", None)
    for key in ("shadow_east", "shadow_black", "shadow_solid"):
        res.setdefault(key, ("no visible shadow", None))
    res["size"] = ((f"{r['size']:.2f} x", 0.75 <= r["size"] <= 1.35) if "size" in r
                   else ("no footprint (--tiles)", None))
    res["footprint"] = ((f"{r['footprint']:+.2f} tiles", -0.8 <= r["footprint"] <= 0.45) if "footprint" in r
                        else ("no origin or footprint", None))
    return res


# ---------------------------------------------------------------------------------------------
# peers, bands, calibration
# ---------------------------------------------------------------------------------------------
def measure(sprites, maps=None):
    """Everything the audit needs from gamedata.entity_sprites() output (or the same shape)."""
    m = metrics(sprites["main"][0], maps)
    cen, w = m.pop("_palette")
    return {"kind": sprites["kind"], "metrics": m, "palette": [cen.tolist(), w.tolist()],
            "rules": rule_measures(sprites["main"], sprites.get("shadow"), sprites.get("tiles"))}


def peer_records(names, enable=None, exe=None):
    """Measurements of vanilla entities, cached per game version: read from a dump without any
    user mod (a mod can restyle vanilla)."""
    _, data_dir = gamedata.find_game(exe)
    enabled = gamedata.enabled_mods(data_dir, enable, [])
    key = f"{gamedata.game_version(data_dir)}-{'+'.join(sorted(enabled))}-m{METRICS_VERSION}"
    path = gamedata.CACHE / f"peers-{key}.json"
    recs = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    missing = [n for n in names if n not in recs]
    if missing:
        print(f"measuring {len(missing)} vanilla peers (cached afterwards)...", file=sys.stderr)
        data = gamedata.dump((), enable, exe)
        files = gamedata.Files(data_dir)
        for n in missing:
            recs[n] = measure(gamedata.entity_sprites(data, n, files))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(recs), encoding="utf-8")
    return {n: recs[n] for n in names}


def _rstd(v):
    q1, q3 = np.percentile(np.asarray(v, dtype=float), [25, 75])
    return max((q3 - q1) / 1.349, 1e-9)


def _pal(rec):
    return np.asarray(rec["palette"][0]), np.asarray(rec["palette"][1])


def _vehicle_limits(k, values, pooled, lo, hi):
    """Regularise the small vehicle sample using only the training fold."""
    if k in COLOUR:
        # Buildings span far more colour than vehicles. Limit how much of that
        # spread can enter a vehicle band, even when the family range is small.
        pad = 2 * values.std(ddof=1)
        return max(lo, values.min() - pad), min(hi, values.max() + pad)

    if k not in STRUCTURE and k not in ("value_p95", "value_p99"):
        return lo, hi

    # Don't extrapolate past the ordinary band of the entire training pool.
    pad = SPREAD * _rstd(pooled)
    floor, ceiling = pooled.min() - pad, pooled.max() + pad
    if k in STRUCTURE:
        # At fixed px/tile, detail and shape vary by factors. Estimate their
        # central range on the log scale, retaining the observed vehicle tails.
        positive = pooled[pooled > 0]
        if len(positive) >= 2:
            logs = np.log(positive)
            centre, radius = np.median(logs), 2 * _rstd(logs)
            # Keep the vehicle floor on detail. Lowering it can hide mild blur.
            if k not in DETAIL:
                lo = min(lo, max(floor, np.exp(centre - radius)))
            hi = max(hi, min(ceiling, np.exp(centre + radius)))
    else:
        # Near white, distribution of the gap to clipping is asymmetric. Allow
        # for dimmer highlights without relaxing the upper exposure limit.
        gap = np.maximum(1 - pooled, 1 / 255)
        lower = 1 - (1 - values.min()) * np.exp(SPREAD * _rstd(np.log(gap)))
        lo = min(lo, max(floor, lower))
    return lo, hi


def make_bands(peers, pool, exclude=(), *, profile=None):
    """metric -> (lo, hi, median); plus 'palette' -> (0, hi, median) from the peers' own
    leave-one-out palette distances."""
    fam = {n: p for n, p in peers.items() if n not in exclude}
    allp = [p for n, p in pool.items() if n not in exclude]
    if profile is None:
        profile = (VEHICLE_PROFILE if all(p["kind"] == "vehicle" for p in fam.values())
                   else STANDARD_PROFILE)
    vehicle = profile == VEHICLE_PROFILE and len(fam) >= MIN_VEHICLES
    out = {}
    for k in METRICS:
        a = np.array([p["metrics"][k] for p in fam.values()])
        pooled = np.array([p["metrics"][k] for p in allp])
        pad = SPREAD * _rstd(pooled)
        lo, hi = a.min() - pad, a.max() + pad
        if vehicle:
            lo, hi = _vehicle_limits(k, a, pooled, lo, hi)
        if k.startswith("value_"):
            hi = min(hi, 1.0)
        out[k] = (float(lo) if k == "warmth" else max(0.0, float(lo)), float(hi), float(np.median(a)))
    if vehicle and out["value_p99"][0] <= 0.85:
        # An allowed p99 below the highlight threshold cannot require >1% above it.
        out["bright_pct"] = (0.0, *out["bright_pct"][1:])
    if len(fam) >= 2:
        d = [palette_distance(_pal(p), [_pal(q) for m, q in fam.items() if m != n]) for n, p in fam.items()]
        # Removing one of just six palettes can remove a whole colour family.
        margin = 1.0 if vehicle else SPREAD
        out["palette"] = (0.0, float(max(d) + margin * _rstd(d)), float(np.median(d)))
    return out


def direction_reference(version):
    ref = json.loads(REFERENCE.with_name("vehicle-directions.json").read_text(encoding="utf-8"))
    if ref["metrics_version"] != METRICS_VERSION or ref["game_version"] != version:
        raise ValueError("direction reference mismatch. Regenerate with tools/calibrate_directions.py")
    return ref["vehicles"]


def diagonal_values(peers, heading, vehicles, k):
    """One interpolated value per training design, including half-turn sheets."""
    octant = HEADINGS.index(heading)
    for name in peers:
        ref = vehicles[name]
        centre = (8 * octant) % ref["period"]
        yield sum(ref["samples"][str(centre + offset)][k] for offset in (-1, 1)) / 2


def direction_bands(bands, peers, heading, vehicles):
    """The v1 outline adjustment is independent of subject contrast and detail."""
    if HEADINGS.index(heading) % 2 == 0 or len(peers) < MIN_VEHICLES:
        return bands
    k = "outline_straight_pct"
    values = list(diagonal_values(peers, heading, vehicles, k))
    lo, hi, _ = bands[k]
    return {**bands, k: (min(lo, min(values)), hi, float(np.median(values)))}


def interior_step(im):
    """Strongest one-pixel brightness step with both endpoints inside the eroded body."""
    a = np.asarray(im.convert("RGBA"))
    inside = _erode(a[..., 3] > 127, 2)
    v = a[..., :3].max(axis=2).astype(np.int16)
    dx = np.abs(np.diff(v, axis=1))[inside[:, :-1] & inside[:, 1:]]
    dy = np.abs(np.diff(v, axis=0))[inside[:-1] & inside[1:]]
    return int(max(dx.max(initial=0), dy.max(initial=0))) / 255


def interior_limits(peers, heading, vehicles):
    """Interpolate the interior geometry independently of the image being scored."""
    if heading not in HEADINGS[1::2] or len(peers) < MIN_VEHICLES:
        return None
    values = list(diagonal_values(peers, heading, vehicles, "straight_pct"))
    return {"min_step": 0.8, "floor": min(values), "median": float(np.median(values))}


def interior_bands(bands, limits, rec):
    """A global 0.8 contrast reduction cannot leave a step above 80% of full scale."""
    if not limits or rec["interior_step"] <= limits["min_step"]:
        return bands
    lo, hi, _ = bands["straight_pct"]
    return {**bands, "straight_pct": (min(lo, limits["floor"]), hi, limits["median"])}


def off_metrics(rec, bands, peers):
    off = [k for k in METRICS if not (bands[k][0] <= rec["metrics"][k] <= bands[k][1])]
    if "palette" in bands:
        d = palette_distance(_pal(rec), [_pal(p) for p in peers.values()])
        if d > bands["palette"][1]:
            off.append("palette")
    return off


def calibration(peers, pool, *, profile=None):
    """How many metrics each vanilla peer misses against the others (leave one out)."""
    if len(peers) < 3:  # fewer than two remaining palettes after holding one out
        return None
    counts = {}
    for n, p in peers.items():
        others = {m: q for m, q in peers.items() if m != n}
        bands = make_bands(others, pool, exclude=(n,), profile=profile)
        counts[n] = len(off_metrics(p, bands, others))
    c = np.array(list(counts.values()))
    return {"counts": counts, "none": float(np.mean(c == 0)), "le1": float(np.mean(c <= 1)),
            "le2": float(np.mean(c <= 2)), "p90": int(np.percentile(c, 90, method="inverted_cdf")), "max": int(c.max())}


def closest(rec, peers, pool, k=3):
    """The k peers nearest in metric space (each metric in units of vanilla's robust spread)."""
    keys = list(METRICS)
    s = np.array([_rstd([p["metrics"][m] for p in pool.values()]) for m in keys])
    x = np.array([rec["metrics"][m] for m in keys]) / s
    d = {n: float(np.sqrt(((np.array([p["metrics"][m] for m in keys]) / s - x) ** 2).mean()))
         for n, p in peers.items()}
    return sorted(d, key=d.get)[:k]


# ---------------------------------------------------------------------------------------------
# where-maps
# ---------------------------------------------------------------------------------------------
PANELS = [
    ("straight_pct", "Straight lines", (255, 80, 62)),
    ("outline_straight_pct", "Straight outline", (78, 237, 154)),
    ("hard_edges", "Hard edges", (255, 90, 229)),
    ("bright_pct", "Highlights", (255, 235, 60)),
    ("fine_coarse", "Fine detail / coarse detail", (177, 144, 255)),
    ("strong_pct", "Strong warm colour", (255, 140, 0)),
    ("cool_pct", "Cool colour", (40, 220, 255)),
    ("shape_contrast", "Zoomed out (16 px/tile)", None),
]


def where_png(im, maps, rows, summary, path):
    """Draw the same masks used to compute the metrics, with room for labels on small sprites."""
    from PIL import ImageFont
    try:
        font = ImageFont.load_default(size=14)
        small = ImageFont.load_default(size=12)
    except TypeError:  # Pillow 10.0
        font = small = ImageFont.load_default()
    w, h = im.size
    scale = max(1, min(3, 260 // max(w, h)))
    width, height = max(250, int(small.getlength(summary)) + 20, w * scale), max(128, h * scale)
    pad, head = 10, 48
    sheet = Image.new("RGB", (3 * (width + pad) + pad, 3 * (height + head + pad) + pad), "#111419")
    d = ImageDraw.Draw(sheet)
    base = Image.new("RGB", im.size, "#232830")
    base.paste(im, mask=im.getchannel("A"))
    grey = base.convert("L").point(lambda v: 15 + v * 0.43).convert("RGB")
    for i, (key, title, colour) in enumerate([(None, "Audited frame", None), *PANELS]):
        x = pad + (i % 3) * (width + pad)
        y = pad + (i // 3) * (height + head + pad)
        d.rectangle((x, y, x + width - 1, y + height + head - 1), fill="#232830")
        d.text((x + 9, y + 5), title, font=font, fill=colour or "#ffffff")
        label, ink = summary, "#ccd6df"
        if key:
            value, lo, hi, ok = rows[key]
            suffix = "%" if key.endswith("_pct") or key == "hard_edges" else ""
            status = "in band" if ok else "low" if value < lo else "high"
            label = f"{value:.2f}{suffix}   {status}   [{lo:.2f}, {hi:.2f}]"
            ink = "#b7d2c3" if ok else "#ff987d"
        d.text((x + 9, y + 25), label, font=small, fill=ink)
        tile = base.copy()
        if colour:
            tile = grey.copy()
            if key in maps:
                tile.paste(colour, (0, 0, w, h), Image.fromarray(maps[key]))
        elif key:
            tile = Image.new("RGB", im.size, "#232830")
            tile.paste(maps[key], mask=maps[key].getchannel("A"))
        if scale > 1:
            tile = tile.resize((w * scale, h * scale), Image.NEAREST)
        sheet.paste(tile, (x + (width - tile.width) // 2, y + head + (height - tile.height) // 2))
    sheet.save(path)


def parse_tiles(value):
    try:
        dims = [int(v) for v in value.lower().split("x")]
        if len(dims) in (1, 2) and min(dims) > 0:
            return dims[0], dims[-1]
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("expected a positive footprint such as 3x3")


def read_frame(path):
    with Image.open(path) as im:
        if max(im.size) > 4096:
            raise ValueError(f"{path}: supply one frame up to 4096 px per side")
        return im.convert("RGBA")


def load_subject(a):
    """(sprites dict, name, spec or None)."""
    spec = None
    if a.spec:
        import kit
        spec = kit.load_spec(a.spec)
    if a.image:
        im = read_frame(a.image)
        sh = (read_frame(a.shadow), None) if a.shadow else None
        if sh and sh[0].size != im.size:
            raise ValueError("--shadow and --image must share the same canvas dimensions")
        tiles = a.tiles
        if not tiles and spec and spec.get("tiles"):
            t = spec["tiles"]
            tiles = tuple(t) if isinstance(t, (list, tuple)) else (t, t)
        kind = a.kind or (spec or {}).get("kind", "building")
        return {"main": (im, None), "shadow": sh, "kind": kind, "tiles": tiles,
                "shadow_known": bool(a.shadow)}, Path(a.image).stem, spec
    name = a.entity or (spec or {}).get("name")
    if not name:
        sys.exit("give --image, --entity (with --mod for a mod's entity) or a kit SPEC with --mod")
    if spec and not a.mod:
        packed = ROOT / "mods" / name
        if not (packed / "info.json").is_file():
            raise ValueError("a spec needs its packed mod. Use --mod PATH or --image FRAME.png")
        a.mod = [packed]
    data = gamedata.dump(a.mod, a.enable, a.factorio)
    _, data_dir = gamedata.find_game(a.factorio)
    s = gamedata.entity_sprites(data, name, gamedata.Files(data_dir, a.mod),
                                octant=HEADINGS.index(a.heading))
    s["kind"] = a.kind or (spec or {}).get("kind") or s["kind"]
    s["shadow_known"] = True
    return s, name, spec


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec", nargs="?", help="kit spec (YAML), or the NAME.json the Blender add-on writes "
                    "for a hand-made model: name, kind and title come from it")
    ap.add_argument("--image", help="sprite PNG: one frame at 64 px per tile, transparent background")
    ap.add_argument("--heading", type=str.upper, choices=HEADINGS, default="N",
                    help="vehicle sheet direction to extract, or the supplied PNG's heading (default N)")
    ap.add_argument("--shadow", help="the sprite's shadow PNG (same canvas as --image)")
    ap.add_argument("--kind", choices=sorted(FAMILY), help="building, turret or vehicle (default: from the "
                    "prototype type, the spec, or building)")
    ap.add_argument("--tiles", type=parse_tiles, help="footprint in tiles for --image, e.g. 3x3")
    ap.add_argument("--mod", action="append", default=[], help="mod folder or zip to load (repeat it for "
                    "the mod's dependencies)")
    ap.add_argument("--entity", help="entity to audit: from --mod, or any game entity")
    ap.add_argument("--enable", action="append", help="built-in mod to enable, e.g. space-age (default base)")
    ap.add_argument("--peer", action="append", help="peer entities instead of the family defaults "
                    f"(defaults: python tools/gamedata.py --list KIND)")
    ap.add_argument("--brief", help="what it is, for --critique (default: the spec's title or the name)")
    ap.add_argument("--factorio", help="factorio executable")
    ap.add_argument("--out", help="scorecard folder (default SPEC_DIR/score, else score/NAME)")
    ap.add_argument("--critique", action="store_true", help="Gemini style critique of your sprite")
    ap.add_argument("--blind", action="append", default=[], help="peer image for the Gemini blind test")
    ap.add_argument("--blind-ingame", metavar="DIR",
                    help="blind test on an ingame_shot.py folder: the subject and the compare entity are "
                         "cropped from the same day.png, so ground and light are identical")
    ap.add_argument("--rounds", type=int, default=6, help="blind-test rounds (sides shuffled)")
    ap.add_argument("--model", default="gemini-3.5-flash", help="Gemini vision model for critique/blind test")
    ap.add_argument("--full", action="store_true", help="print the full scorecard markdown to stdout")
    a = ap.parse_args(argv)
    if a.image and (a.entity or a.mod):
        ap.error("--image cannot be combined with --entity or --mod")
    if not a.image and (a.shadow or a.tiles):
        ap.error("--shadow and --tiles require --image")
    if a.entity and a.spec:
        ap.error("choose --entity or a spec")
    try:
        audit(a)
    except (ValueError, OSError) as e:
        ap.error(str(e))


def audit(a):
    sub, name, spec = load_subject(a)
    kind = sub["kind"]
    if a.heading != "N":
        if kind != "vehicle":
            raise ValueError("--heading requires a vehicle")
        sub["tiles"] = None  # the north collision box does not describe this view
    if kind not in FAMILY:
        raise ValueError(f"unknown kind {kind!r}. Use --kind to choose a comparison group")
    if Path(name).name != name or name in ("", ".", ".."):
        raise ValueError("invalid entity name for output")
    out_dir = (Path(a.out).resolve() if a.out else
               Path(a.spec).resolve().parent / "score" if a.spec else Path.cwd() / "score" / name)
    mine = sub["main"][0]
    maps = {}
    rec = measure(sub, maps)

    default = [n for group in gamedata.PEER_SETS.values() for n in group]
    names = list(dict.fromkeys(a.peer or [n for f in FAMILY[kind] for n in gamedata.PEER_SETS[f]]))
    bundled = bool(a.image and not a.factorio and not a.enable and set(names) <= set(default))
    if bundled:
        ref = json.loads(REFERENCE.read_text(encoding="utf-8"))
        if ref["metrics_version"] != METRICS_VERSION:
            raise ValueError("stale peer reference. Regenerate it with tools/calibrate.py --export docs/peers.json")
        pool, version = ref["peers"], ref["game_version"]
    else:
        pool = peer_records(sorted(set(default + names)), a.enable, a.factorio)
        version = gamedata.game_version(gamedata.find_game(a.factorio)[1])
    profile = VEHICLE_PROFILE if kind == "vehicle" and not a.peer else STANDARD_PROFILE
    # For a vanilla vehicle, use the same six leave-one-out folds as calibrate.py.
    # Dropping it before forming the folds would hold out two vehicles per test.
    vanilla_vehicle = profile == VEHICLE_PROFILE and not a.mod and not a.image and name in names
    cal = None
    if vanilla_vehicle and a.heading == "N":
        cal = calibration({n: pool[n] for n in names}, pool, profile=profile)
    if not a.mod and not a.image:
        pool.pop(name, None)   # hold out the subject from both the range and the robust spread
        names = [n for n in names if n != name]
    if not names:
        raise ValueError("no peers remain after excluding the subject. Choose another --peer")
    peers = {n: pool[n] for n in names}
    pool = {n: pool[n] for n in default if n in pool}
    out_dir.mkdir(parents=True, exist_ok=True)
    mine.save(out_dir / f"{name}-scored.png")
    bands = make_bands(peers, pool, profile=profile)
    directional = profile == VEHICLE_PROFILE and HEADINGS.index(a.heading) % 2 == 1
    if directional:
        vehicles = direction_reference(version)
        outline = direction_bands(bands, peers, a.heading, vehicles)
        limits = interior_limits(peers, a.heading, vehicles)
        rec["interior_step"] = interior_step(mine)
        bands = interior_bands(outline, limits, rec)
    off = off_metrics(rec, bands, peers)
    if not vanilla_vehicle and a.heading == "N":
        cal = calibration(peers, pool, profile=profile)
    near = closest(rec, peers, pool)
    pal = palette_distance(_pal(rec), [_pal(p) for p in peers.values()])
    rules = check_rules(rec["rules"], sub.get("shadow_known", True))
    n_metrics = len(METRICS) + ("palette" in bands)
    rules_bad = [k for k, (_, ok) in rules.items() if ok is False]
    rules_na = [k for k, (_, ok) in rules.items() if ok is None]
    checked = len(rules) - len(rules_na)
    rule_summary = f"{checked - len(rules_bad)}/{checked} rules passed" if checked else "No rules tested"
    summary = f"{rule_summary}, {n_metrics - len(off)}/{n_metrics} metrics in band"
    source = "Supplied PNG" if a.image else f"Frame 0, direction 0 ({sub['type']})"
    if a.heading != "N":
        source = (source if a.image else f"Frame 0 ({sub['type']})") + f", heading {a.heading}"
    dims = " x ".join(map(str, sub["tiles"])) if sub.get("tiles") else None
    size = f", {dims} tiles" if dims else ""
    if not a.image and dims:
        size += " from prototype"
    reference = "bundled" if bundled else "local"
    peer_label = "peer" if len(peers) == 1 else "peers"
    matches = "The closest match is" if len(near) == 1 else "The closest matches are"
    lines = [f"# Style audit of {name}", "", f"**{summary}**"
             + (f" ({len(rules_na)} rules untested)" if rules_na else ""), "",
             f"{source}. Kind {kind}{size}. Compared with {len(peers)} {reference} vanilla {peer_label} "
             f"from Factorio {version}. {matches} {', '.join(near)}.", ""]
    if a.image and mine.getchannel("A").getextrema()[0] == 255:
        lines += ["**Opaque canvas.** The audit includes the entire background. Use a transparent "
                  "frame for reliable edge and colour measurements.", ""]
    if spec and not a.image and dims and spec.get("tiles") and spec["tiles"] != list(sub["tiles"]):
        lines += [f"The spec gives `tiles: {spec['tiles']}`. Placement checks use the prototype footprint.", ""]
    if cal:
        cohort = ("Each of the six vehicles, including this one, was scored against the other five."
                  if vanilla_vehicle else "Each peer was scored against the remaining group.")
        lines += [f"{cohort} The median number of metrics "
                  f"outside the bands was {np.median(list(cal['counts'].values())):g} and the maximum "
                  f"was {cal['max']}. This sprite had {len(off)} outside the bands.", ""]
    elif a.heading != "N":
        lines += ["Footprint checks and north-only calibration counts are omitted for this heading.", ""]
    else:
        lines += ["Leave-one-out comparisons need at least three peers.", ""]
    lines += ["## Style guide checks", "",
              "| Rule | Measured | Target | Result | Suggested change |", "|---|---|---|---|---|"]
    targets = {"light": "west-light index > 0", "shadow_layer": "visible separate layer",
               "shadow_east": "centre and right edge both >= +0.10 tiles",
               "shadow_black": "max RGB <= 3/255", "shadow_solid": "alpha p90 >= 0.95",
               "size": "0.75 to 1.35 x width", "footprint": "-0.80 to +0.45 tiles"}
    for k, (val, ok) in rules.items():
        lines.append(f"| {RULES[k][0]} | {val} | {targets[k]} | {'ok' if ok else '**off**' if ok is False else 'n/a'} | "
                     f"{RULES[k][1] if ok is False else ''} |")
    band_note = ("The vehicle bands draw on the full reference pool for shape, detail and dim highlights. "
                 "Vehicle colour variation limits the colour bands. Palette distance uses one robust "
                 "spread above the largest peer distance."
                 if profile == VEHICLE_PROFILE else
                 "Bands extend the observed peer range by half the robust spread of the reference pool. "
                 "Palette distance uses distances within the peer group.")
    if directional:
        band_note += (" The outline uses nearby diagonal views. Interior lines use the diagonal floor "
                      f"only for an interior brightness step above {limits['min_step']:.2f} "
                      f"in one pixel (measured {rec['interior_step']:.3f}). This view uses the "
                      f"{'north' if bands is outline else 'diagonal'} interior floor.")
    lines += ["", "## Metrics", "", band_note, "",
              "| Metric | Measured | Band | Peer median | Result | Suggested change |", "|---|---|---|---|---|---|"]
    rows = {}
    for k, desc in METRICS.items():
        lo, hi, med = bands[k]
        v = rec["metrics"][k]
        state = "ok" if k not in off else ("**low**" if v < lo else "**high**")
        fix = FIX[k][0 if v < lo else 1] if k in off else ""
        rows[k] = [v, lo, hi, k not in off]
        lines.append(f"| {desc} | {v:.3f} | {lo:.3f} to {hi:.3f} | {med:.3f} | {state} | {fix} |")
    if "palette" in bands:
        hi = bands["palette"][1]
        lines.append(f"| palette distance (CIELAB) | {pal:.1f} | up to {hi:.1f} | {bands['palette'][2]:.1f} | "
                     f"{'ok' if pal <= hi else '**high**'} | {FIX['palette'][1] if pal > hi else ''} |")
    else:
        lines += ["", "Palette distance needs at least two peers to set a band."]
    lines += ["", "## Where to look", "",
              "The overlays mark pixels contributing to each measurement. Purple marks 1 px lightness "
              "residuals above 10 L*. The ratio compares fine and coarse detail across the whole sprite. "
              "The last panel enlarges the 16 px/tile preview.", "",
              "![Sprite and diagnostic overlays](where.png)", "",
              "## Comparison group", "", ", ".join(names) + "."]
    where_png(mine, maps, rows, summary, out_dir / "where.png")

    result = {"entity": name, "kind": kind, "tiles": sub.get("tiles"), "peers": names, "closest": near,
              "source": source, "game_version": version, "reference": reference,
              "spec_tiles": spec.get("tiles") if spec else None,
              "metrics_version": METRICS_VERSION, "band_profile": DIRECTION_PROFILE if directional else profile,
              "enabled": ref["enabled"] if bundled else a.enable or ["base"],
              "metrics": rec["metrics"], "rule_measures": rec["rules"],
              "rules": {k: {"value": v, "ok": ok, "target": targets[k]} for k, (v, ok) in rules.items()},
              "bands": {METRICS[k]: rows[k][1:] for k in METRICS},
              "palette_distance": pal, "palette_band": bands.get("palette"),
              "palette_ok": "palette" not in off if "palette" in bands else None, "off": off,
              "in_band": n_metrics - len(off), "of": n_metrics, "rules_failed": rules_bad,
              "rules_untested": rules_na, "calibration": cal}
    if kind == "vehicle":
        result["heading"] = a.heading
    if directional:
        result["interior_calibration"] = {**limits, "step": rec["interior_step"], "applied": bands is not outline}

    if spec and not a.image:
        P = Path(a.spec).resolve().parent / "build" / f"{spec['name']}.report.json"
        kitrep = json.loads(P.read_text(encoding="utf-8")) if P.exists() else {}
        if kitrep:
            loops_ok = all(r["closes"] for r in kitrep.get("loops", []))
            errors = [i for i in kitrep.get("issues", []) if i["level"] == "error"]
            warns = [i for i in kitrep.get("issues", []) if i["level"] == "warning"]
            lines += ["", "## Structure (kit build report)", "",
                      f"* loops close: {'yes' if loops_ok else '**no**'} ({len(kitrep.get('loops', []))} moving objects)",
                      f"* validation: {len(errors)} error(s), {len(warns)} warning(s)",
                      f"* {kitrep.get('objects', '?')} objects, {kitrep.get('objects_per_tile', '?')} per tile, "
                      f"height {kitrep.get('height_m', '?')} m"]
            result.update(loops_close=loops_ok, errors=len(errors))

    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if (a.critique or a.blind or a.blind_ingame) and not key:
        sys.exit("--critique / --blind need GEMINI_API_KEY")
    if a.critique:
        brief = a.brief or (spec or {}).get("title") or name
        if spec and spec.get("keywords"):
            brief += " (" + ", ".join(spec["keywords"]) + ")"
        c, usage = gemini(a.model, CRITIQUE.format(kind=kind, brief=brief), [on_bg(mine)], key)
        result["critique"] = c
        lines += ["", f"## Critique ({a.model})", "", f"Style score: **{c.get('style_score')} / 10**", "",
                  "Differences:", *[f"* {d}" for d in c.get("differences", [])], "",
                  "Suggested fixes:", *[f"* {f}" for f in c.get("fixes", [])], "",
                  "Strengths:", *[f"* {s}" for s in c.get("strengths", [])]]
    pairs = [(on_bg(mine), on_bg(Image.open(p).convert("RGBA")), Path(p).name) for p in a.blind]
    if a.blind_ingame:
        pairs += ingame_pairs(Path(a.blind_ingame))
    if pairs:
        rng = random.Random(1)
        picked_ours, n = 0, 0
        for me, other, label in pairs:
            me.save(out_dir / "blind-ours.png")
            other.save(out_dir / "blind-peer.png")
            for r in range(a.rounds):
                first_is_ours = rng.random() < 0.5
                imgs = [me, other] if first_is_ours else [other, me]
                ans, _ = gemini(a.model, BLIND, imgs, key)
                said_first = str(ans.get("base_game", "")).lower().startswith("f")
                picked_ours += said_first == first_is_ours
                n += 1
        rate = picked_ours / max(n, 1)
        result["blind"] = {"rounds": n, "picked_ours_as_vanilla": picked_ours, "rate": rate,
                           "against": [p[2] for p in pairs]}
        lines += ["", f"## Blind test ({a.model})", "",
                  f"Against {', '.join(p[2] for p in pairs)}. "
                  f"Asked {n} times which image is from the base game (sides shuffled): it picked ours "
                  f"**{picked_ours}/{n}** ({rate:.0%}). Indistinguishable is about 50 %; 0 % means "
                  f"it always spots the fan-made one."]
    (out_dir / "scorecard.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    payload = json.dumps(result, indent=2, default=float, allow_nan=False)
    (out_dir / "scorecard.json").write_text(payload + "\n", encoding="utf-8")
    if a.full:
        print("\n".join(lines))
    else:
        brief_lines = [
            f"# Style audit of {name}",
            f"{summary}" + (f" ({len(rules_na)} rules untested)" if rules_na else ""),
            f"{source}. Kind {kind}{size}. {len(peers)} {reference} {peer_label} (Factorio {version}). Closest: {', '.join(near)}.",
        ]
        if a.image and mine.getchannel("A").getextrema()[0] == 255:
            brief_lines.append("WARNING: Opaque canvas — use a transparent frame for reliable measurements.")
        if rules_bad:
            brief_lines.append("Failed rules:")
            for k in rules_bad:
                val, _ = rules[k]
                brief_lines.append(f"  - {RULES[k][0]}: {val} (target {targets[k]}) — {RULES[k][1]}")
        if off:
            brief_lines.append("Off metrics:")
            for k in off:
                if k == "palette":
                    hi = bands["palette"][1]
                    brief_lines.append(f"  - palette distance: {pal:.1f} (max {hi:.1f}) — {FIX['palette'][1]}")
                else:
                    lo, hi, _ = bands[k]
                    v = rec["metrics"][k]
                    state = "low" if v < lo else "high"
                    brief_lines.append(f"  - {METRICS[k]}: {v:.3f} ({state}, band {lo:.3f} to {hi:.3f}) — {FIX[k][0 if v < lo else 1]}")
        if spec and not a.image and kitrep:
            brief_lines.append(
                f"Structure: loops {'ok' if loops_ok else 'BAD'} ({len(kitrep.get('loops', []))}), "
                f"{len(errors)} error(s), {len(warns)} warning(s), {kitrep.get('objects', '?')} objects"
            )
        if a.critique:
            brief_lines.append(f"Critique ({a.model}): {c.get('style_score')} / 10")
        if pairs:
            brief_lines.append(f"Blind test ({a.model}): {picked_ours}/{n} ({rate:.0%})")
        print("\n".join(brief_lines))
    print(f"\nwrote {out_dir / 'scorecard.md'}, scorecard.json, and where.png" + ("" if a.full else " (pass --full for full report)"))


if __name__ == "__main__":
    main()
