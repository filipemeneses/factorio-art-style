#!/usr/bin/env python3
"""Benchmark scorecard: how close is a kit-built entity to vanilla Factorio art?

    python tools/score.py examples/stamp-mill/stamp_mill.yaml --mod mods/fa-stamp-mill
    python tools/score.py SPEC.yaml --mod MOD --critique                 # + Gemini style critique
    python tools/score.py SPEC.yaml --mod MOD --blind PEER.png --rounds 6  # + Gemini blind test

It composites the packed sprites the game will draw (first frame, direction 0) and measures them
against vanilla peers read from your own game install (never sent anywhere):

  value mean / p95 / p99, bright pixels    light and highlight distribution (STYLE_GUIDE section 5)
  chroma, warmth                             colour (CIELAB C*, not HSV saturation: see STYLE_GUIDE)
  strong / cool colour                       % of lit pixels with C* >= 25 (accents: brass, orange
                                             rust, red paint) and % coloured green-to-blue (paint,
                                             glass): vanilla pairs a warm majority with both
  straight lines, straight outline           % of edges / outline on long straight runs: boxes,
                                             seams and rails read as a diagram; vanilla's forms
                                             are round, stacked and overlapping
  fine detail                                mean |Laplacian| of value: rivets, edges, grime
  shape contrast                             value spread at 16 px/tile: does it read zoomed out?
  mid detail                                 lightness detail 2-4 px across: parts, bolts, chips
  fine / coarse                              1 px detail over 8 px detail: noise or structure?
  colour grain                               local spread of hue/chroma: one-hue noise or paint,
                                             rust and grime of different colours
  hard edges                                 % of 1 px steps over 25 L*: over-sharpened outlines
  palette distance                           mean CIELAB distance from our 8 main colours to
                                             the peers' (lower = same palette)

Each metric gets a band from the peers (their range, widened by a tolerance) and passes or
warns. The kit build report adds structure checks (loop closure, validation issues).

--critique sends ONLY your sprite to a Gemini vision model and asks for a Factorio-style score
and concrete fixes. --blind sends your sprite AND the peer image you name (your responsibility:
use your own screenshots or art) and asks, with sides shuffled, which one is from the base game;
an indistinguishable sprite is picked about half the time.
Needs GEMINI_API_KEY for those two (sent in a header).
"""
import argparse
import base64
import io
import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

# vanilla peers: entity -> layers drawn bottom to top, each (sprite path under
# data/base/graphics/entity, frame size, shift in util.by_pixel units). Size and shift are None
# when the sprite has a .lua beside it. Frame 0 is direction 0 (north) for turrets and vehicles.
# Sizes and shifts are from the base game's prototypes (turrets.lua, entities.lua).
PEERS = {
    "assembling-machine-2": [("assembling-machine-2/assembling-machine-2-base", None, None)],
    "chemical-plant": [("chemical-plant/chemical-plant-east-base", None, None)],
    "centrifuge": [("centrifuge/centrifuge-ABC", None, None)],
    "oil-refinery": [("oil-refinery/north/oil-refinery-north", None, None)],
    "steam-engine": [("steam-engine/steam-engine-H", (352, 257), (0, 0))],
    "lab": [("lab/lab", (194, 174), (0, 0))],
    "electric-furnace": [("electric-furnace/electric-furnace", None, None)],
    "gun-turret": [("gun-turret/gun-turret-base", (150, 118), (0.5, -1)),
                   ("gun-turret/gun-turret-shooting-1", (132, 130), (0, -27.5))],
    "laser-turret": [("laser-turret/laser-turret-base", (138, 104), (-0.5, 2)),
                     ("laser-turret/laser-turret-shooting", (126, 120), (0, -35))],
    "car": [("car/car-1", (201, 172), (2, -3))],
    "tank": [("tank/tank-base-1", (270, 212), (0, -10)),
             ("tank/tank-turret", (179, 132), (0.25, -34.5))],
}
DEFAULT_PEERS = {
    "building": ["assembling-machine-2", "chemical-plant", "centrifuge", "oil-refinery", "steam-engine"],
    "turret": ["gun-turret", "laser-turret"],
    "vehicle": ["car", "tank"],
}
# metric -> (tolerance added to the peers' range, description)
TOL = {
    "value_mean": (0.03, "mean brightness"),
    "value_p95": (0.04, "bright end (p95)"),
    "value_p99": (0.04, "highlights (p99)"),
    "bright_pct": (1.0, "% pixels above 0.85"),
    "chroma": (0.5, "colour (chroma C*)"),
    "warmth": (0.03, "warmth (R-B)"),
    "detail": (0.02, "fine detail"),
    "shape_contrast": (0.02, "shape contrast @16px/tile"),
    "mid_detail": (0.004, "mid detail (2-4 px)"),
    "fine_coarse": (0.10, "fine / coarse detail"),
    "colour_grain": (0.5, "colour grain"),
    "hard_edges": (1.0, "% hard 1-px edges"),
    "strong_pct": (1.0, "% strong colour (accents)"),
    "cool_pct": (1.0, "% cool colour"),
    "straight_pct": (3.0, "% straight lines"),
    "outline_straight_pct": (5.0, "% straight outline"),
}
GEMINI = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
BG = (98, 82, 62)          # dirt-like backdrop for model-facing images


# ---------------------------------------------------------------------------------------------
# sprite loading
# ---------------------------------------------------------------------------------------------
def read_meta(base):
    """width/height/shift (HR px)/line_length/filenames/lines_per_file from a sprite .lua."""
    t = Path(base + ".lua").read_text(encoding="utf-8")
    num = lambda k, d=None: int(m.group(1)) if (m := re.search(rf"\b{k}\s*=\s*(\d+)", t)) else d
    sh = re.search(r"by_pixel\(\s*([-\d.]+)\s*,\s*([-\d.]+)\s*\)", t)
    sx, sy = (float(sh.group(1)), float(sh.group(2))) if sh else (0.0, 0.0)
    files = re.findall(r'"(-\d+\.png)"', t)
    return {"width": num("width"), "height": num("height"), "shift": (sx * 2, sy * 2),
            "line_length": num("line_length", 1) or 1, "lines_per_file": num("lines_per_file"),
            "filenames": files}


def frame(base, index=0, size=None):
    """Frame `index` of a sheet (base = path without .png) and its HR shift."""
    if Path(base + ".lua").exists():
        m = read_meta(base)
        w, h, L = m["width"], m["height"], m["line_length"]
        row, col = divmod(index, L)
        path = base + ".png"
        if m["filenames"]:
            per = m["lines_per_file"] or 1
            fi, row = divmod(row, per)
            path = base + m["filenames"][fi]
        im = Image.open(path).convert("RGBA")
        return im.crop((col * w, row * h, col * w + w, row * h + h)), m["shift"]
    im = Image.open(base + ".png").convert("RGBA")
    if size:
        return im.crop((0, 0, *size)), (0.0, 0.0)
    return im, (0.0, 0.0)


def composite(frames):
    """Stack (image, shift) pairs so their entity positions line up."""
    boxes = []
    for im, (sx, sy) in frames:
        cx, cy = im.width / 2 - sx, im.height / 2 - sy        # entity position inside the frame
        boxes.append((im, cx, cy))
    left = max(cx for _, cx, _ in boxes)
    top = max(cy for _, _, cy in boxes)
    W = int(max(left - cx + im.width for im, cx, _ in boxes)) + 1
    H = int(max(top - cy + im.height for im, _, cy in boxes)) + 1
    out = Image.new("RGBA", (W, H))
    for im, cx, cy in boxes:
        layer = Image.new("RGBA", (W, H))
        layer.paste(im, (int(round(left - cx)), int(round(top - cy))))
        out = Image.alpha_composite(out, layer)
    return out


def ours(spec, mod):
    name, kind = spec["name"], spec.get("kind", "building")
    g = Path(mod).resolve() / "graphics" / "entity" / name
    if kind == "building":
        bases = [g / f"{name}-base", g / f"{name}-anim"]
    elif kind == "turret":
        bases = [g / f"{name}-pedestal-base", g / f"{name}-main"]
    else:
        bases = [g / f"{name}-main"]
    frames = [frame(str(b)) for b in bases if Path(str(b) + ".png").exists() or Path(str(b) + "-1.png").exists()]
    if not frames:
        sys.exit(f"no packed sprites for {name} in {g}: run tools/kit.py all first")
    return composite(frames)


def peer_image(entity, data_dir):
    frames = []
    for rel, size, shift in PEERS[entity]:
        im, sh = frame(str(Path(data_dir) / "base" / "graphics" / "entity" / rel), 0, size)
        if shift is not None:
            sh = (shift[0] * 2, shift[1] * 2)                       # by_pixel -> HR pixels
        frames.append((im, sh))
    return composite(frames)


# ---------------------------------------------------------------------------------------------
# metrics
# ---------------------------------------------------------------------------------------------
def _lab(rgb):
    c = rgb / 255.0
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    xyz = c @ np.array([[0.4124, 0.2126, 0.0193], [0.3576, 0.7152, 0.1192], [0.1805, 0.0722, 0.9505]])
    xyz /= np.array([0.9505, 1.0, 1.089])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[:, 1] - 16, 500 * (f[:, 0] - f[:, 1]), 200 * (f[:, 1] - f[:, 2])], axis=1)


def palette(rgb, k=8, iters=12, seed=0):
    """k-means in CIELAB: (centres, weights)."""
    lab = _lab(rgb.astype(np.float64))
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


def pixel_feel(rgb, op):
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
    lab = _lab(rgb.reshape(-1, 3).astype(np.float64) * 255.0).reshape(rgb.shape).astype(np.float32)
    w = op.astype(np.float32)

    def blur(x, s):
        return gaussian(x * w, s) / np.maximum(gaussian(w, s), 1e-4)

    L = lab[..., 0] / 100.0
    g07, g28, g56 = blur(L, 0.7), blur(L, 2.8), blur(L, 5.6)
    fine = np.abs(L - g07)[inner].mean()
    coarse = np.abs(g28 - g56)[inner].mean()

    def local_std(x):
        m = blur(x, 1.0)
        return np.sqrt(np.maximum(blur(x * x, 1.0) - m * m, 0))

    grain = (local_std(lab[..., 1]) + local_std(lab[..., 2]))[inner].mean()
    step = np.maximum(np.abs(L[:-1, 1:] - L[:-1, :-1]), np.abs(L[1:, :-1] - L[:-1, :-1]))
    return {"mid_detail": float(np.abs(g07 - g28)[inner].mean()),
            "fine_coarse": float(fine / max(coarse, 1e-6)),
            "colour_grain": float(grain),
            "hard_edges": float((step[inner[:-1, :-1]] > 0.25).mean() * 100)}


def composition(rgb):
    """Colour composition of opaque pixels (N x 3, sRGB 0..1). Near-black pixels (L* <= 15) are
    left out: their hue is noise. Strong = C* >= 25 and not cool; cool = C* >= 12, hue 90-330 deg
    (green, teal, blue)."""
    from spritesheet import lab
    c = lab(np.asarray(rgb, dtype=np.float64))
    lit = c[:, 0] > 15
    if lit.sum() < 50:
        return {"strong_pct": 0.0, "cool_pct": 0.0}
    C = np.hypot(c[:, 1], c[:, 2])
    h = np.degrees(np.arctan2(c[:, 2], c[:, 1])) % 360
    cool = lit & (C >= 12) & (h >= 90) & (h < 330)
    strong = lit & (C >= 25) & ~cool
    n = lit.sum()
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


def form(rgb, op, min_len=10, step=8.0):
    """How box-like the drawing is. straight_pct: share of lightness steps (> `step` L*) between
    neighbouring pixels that lie on horizontal or vertical runs of `min_len` px or more (box edges,
    seams, rails and frames in this camera). outline_straight_pct: share of the outline on straight
    runs, diagonals included. Vanilla's round, stacked forms keep both low."""
    from spritesheet import lab
    inner = _erode(op, 2)
    if inner.sum() < 50:
        return {"straight_pct": 0.0, "outline_straight_pct": 0.0}
    L = lab(rgb.astype(np.float64))[..., 0]
    eh = np.zeros(op.shape, bool)
    ev = np.zeros(op.shape, bool)
    eh[:-1] = (np.abs(L[1:] - L[:-1]) > step) & inner[:-1] & inner[1:]
    ev[:, :-1] = (np.abs(L[:, 1:] - L[:, :-1]) > step) & inner[:, :-1] & inner[:, 1:]
    edges = eh | ev
    straight = _runs(eh, min_len) | _runs(ev.T, min_len).T
    rim = op & ~_erode(op, 1)
    rim_straight = _runs(rim, min_len) | _runs(rim.T, min_len).T | _diag_runs(rim, min_len)
    return {"straight_pct": float(straight.sum() / max(edges.sum(), 1) * 100),
            "outline_straight_pct": float(rim_straight.sum() / max(rim.sum(), 1) * 100)}


def metrics(im):
    from spritesheet import chroma
    a = np.asarray(im.convert("RGBA"), dtype=np.float32) / 255.0
    op = a[..., 3] > 0.5
    rgb = a[..., :3]
    v = rgb.max(axis=2)
    vo = v[op]
    lap = np.abs(4 * v[1:-1, 1:-1] - v[:-2, 1:-1] - v[2:, 1:-1] - v[1:-1, :-2] - v[1:-1, 2:])
    inner = op[1:-1, 1:-1] & op[:-2, 1:-1] & op[2:, 1:-1] & op[1:-1, :-2] & op[1:-1, 2:]
    small = im.convert("RGBA").resize((max(1, im.width // 4), max(1, im.height // 4)), Image.BOX)
    sa = np.asarray(small, dtype=np.float32) / 255.0
    sop = sa[..., 3] > 0.9
    sv = sa[..., :3].max(axis=2)[sop] / np.maximum(sa[..., 3][sop], 1e-4)
    return {
        "value_mean": float(vo.mean()),
        "value_p95": float(np.percentile(vo, 95)),
        "value_p99": float(np.percentile(vo, 99)),
        "bright_pct": float((vo > 0.85).mean() * 100),
        "chroma": float(chroma(rgb[op]).mean()),
        "warmth": float((rgb[..., 0] - rgb[..., 2])[op].mean()),
        "detail": float(lap[inner].mean()) if inner.any() else 0.0,
        "shape_contrast": float(sv.std()) if sv.size else 0.0,
        **pixel_feel(rgb, op),
        **composition(rgb[a[..., 3] > 0.95]),
        **form(rgb, op),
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
def band(name, peers_vals):
    tol = TOL[name][0]
    return min(peers_vals) - tol, max(peers_vals) + tol


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec")
    ap.add_argument("--mod", required=True)
    ap.add_argument("--peer", action="append", help=f"vanilla peer entity (known: {', '.join(PEERS)})")
    ap.add_argument("--factorio", help="factorio executable (to find the game data folder)")
    ap.add_argument("--out", help="scorecard folder (default SPEC_DIR/score)")
    ap.add_argument("--critique", action="store_true", help="Gemini style critique of your sprite")
    ap.add_argument("--blind", action="append", default=[], help="peer image for the Gemini blind test")
    ap.add_argument("--blind-ingame", metavar="DIR",
                    help="blind test on an ingame_shot.py folder: the subject and the compare entity are "
                         "cropped from the same day.png, so ground and light are identical")
    ap.add_argument("--rounds", type=int, default=6, help="blind-test rounds (sides shuffled)")
    ap.add_argument("--model", default="gemini-3.5-flash", help="Gemini vision model for critique/blind test")
    a = ap.parse_args(argv)

    import kit
    import ingame_shot
    spec = kit.load_spec(a.spec)
    spec_dir = Path(a.spec).resolve().parent
    kind = spec.get("kind", "building")
    out_dir = Path(a.out).resolve() if a.out else spec_dir / "score"
    out_dir.mkdir(parents=True, exist_ok=True)
    data_dir = ingame_shot.find_data_dir(ingame_shot.find_factorio(a.factorio))

    mine = ours(spec, a.mod)
    mine.save(out_dir / f"{spec['name']}-scored.png")
    m = metrics(mine)
    peer_names = a.peer or DEFAULT_PEERS[kind]
    peers = {n: metrics(peer_image(n, data_dir)) for n in peer_names}

    rows, fails = [], 0
    for key, (tol, desc) in TOL.items():
        lo, hi = band(key, [p[key] for p in peers.values()])
        ok = lo <= m[key] <= hi
        fails += not ok
        rows.append((desc, m[key], lo, hi, ok, {n: p[key] for n, p in peers.items()}))
    pal = palette_distance(m["_palette"], [p["_palette"] for p in peers.values()])
    peer_pal = [palette_distance(p["_palette"], [q["_palette"] for n2, q in peers.items() if n2 != n])
                for n, p in peers.items()] if len(peers) > 1 else [pal]
    pal_hi = max(peer_pal) + 3.0
    pal_ok = pal <= pal_hi
    fails += not pal_ok

    P = spec_dir / "build" / f"{spec['name']}.report.json"
    kitrep = json.loads(P.read_text(encoding="utf-8")) if P.exists() else {}
    loops_ok = all(r["closes"] for r in kitrep.get("loops", []))
    errors = [i for i in kitrep.get("issues", []) if i["level"] == "error"]
    warns = [i for i in kitrep.get("issues", []) if i["level"] == "warning"]

    lines = [f"# Scorecard: {spec['name']}", "",
             f"{kind}, {spec.get('tiles')} tiles. Compared with vanilla: {', '.join(peer_names)} "
             f"(first frame, direction 0, opaque pixels). Band = peers' range plus a tolerance.", "",
             "| Metric | Ours | Band | | " + " | ".join(peer_names) + " |",
             "|---|---|---|---|" + "---|" * len(peer_names)]
    for desc, v, lo, hi, ok, pv in rows:
        lines.append(f"| {desc} | {v:.3f} | {lo:.3f} to {hi:.3f} | {'ok' if ok else '**off**'} | "
                     + " | ".join(f"{pv[n]:.3f}" for n in peer_names) + " |")
    lines.append(f"| palette distance (CIELAB) | {pal:.1f} | up to {pal_hi:.1f} | {'ok' if pal_ok else '**off**'} | "
                 + " | ".join(f"{d:.1f}" for d in peer_pal) + " |")
    lines += ["", f"Metrics in band: **{len(rows) + 1 - fails} / {len(rows) + 1}**", "",
              "## Structure (kit build report)", "",
              f"* loops close: {'yes' if loops_ok else '**no**'} ({len(kitrep.get('loops', []))} moving objects)",
              f"* validation: {len(errors)} error(s), {len(warns)} warning(s)",
              f"* {kitrep.get('objects', '?')} objects, {kitrep.get('objects_per_tile', '?')} per tile, "
              f"height {kitrep.get('height_m', '?')} m"]
    result = {"entity": spec["name"], "kind": kind, "peers": peer_names,
              "metrics": {k: v for k, v in m.items() if not k.startswith("_")},
              "bands": {r[0]: [r[2], r[3], r[4]] for r in rows},
              "palette_distance": pal, "palette_ok": pal_ok, "in_band": len(rows) + 1 - fails,
              "of": len(rows) + 1, "loops_close": loops_ok, "errors": len(errors)}

    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if (a.critique or a.blind or a.blind_ingame) and not key:
        sys.exit("--critique / --blind need GEMINI_API_KEY")
    if a.critique:
        brief = spec.get("title") or spec["name"]
        if spec.get("keywords"):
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
    (out_dir / "scorecard.json").write_text(json.dumps(result, indent=2, default=float), encoding="utf-8")
    print("\n".join(lines))
    print(f"\nwrote {out_dir / 'scorecard.md'}")


if __name__ == "__main__":
    main()
