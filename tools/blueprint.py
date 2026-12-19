"""Measured drawings: a blockout, a proportions sheet and a comparison from two or three views.

    python tools/kit.py blueprint init    STUDY.yaml               # a drawing sheet to fill in
    python tools/kit.py blueprint make    STUDY.yaml [--tiles N]   # silhouettes, hull, proportions
    python tools/kit.py blueprint compare STUDY.yaml --spec SPEC.yaml   # a kit build against them
    python tools/kit.py blueprint compare STUDY.yaml --mesh FILE.glb
    python tools/kit.py blueprint sizes   [--measure]              # vanilla sizes the compression reads

STUDY.yaml names the views of one object and how big each is (docs/BLUEPRINTS.md):

    name: clarifier
    kind: building                  # building | turret | vehicle: the vanilla sizes to compress to
    views:
      front: {image: drawings/sheet-3.jpg, crop: [120, 1840, 2210, 2600], scale: "412 px = 20 ft"}
      side:  {image: drawings/sheet-3.jpg, crop: [2300, 1840, 3900, 2600], height: "32 ft", from: right}
      top:   {image: drawings/sheet-2.jpg, crop: [80, 90, 2100, 2200], px_per_m: 20.6}

Each view is a front elevation (the side the game camera sees, south), a side elevation (`from:
right`, the standard third-angle one, or `left`) or a plan (`front_edge:` bottom, top, left or
right). Its size is a scale bar (`scale: "PX px = LENGTH"`, PX measured in the image's own pixels),
`px_per_m`, or one known overall dimension of the object in that view (`width`, `depth` or
`length`, `height`). Lengths take m, cm, mm, ft (or '), in (or ") and yd: "12 ft 6 in", 12'-6".

make:
1. Each view becomes a filled silhouette. Line art: the lines are found (dark on light, or light
   on dark for a blueprint), gaps up to `close` px are closed, everything the border cannot reach
   is filled, and lines thinner than `open` px (dimension and leader lines, hatching outside the
   object) are opened away; parts under `keep` (0.05) of the largest go. A photo or rendering is
   cut out as `kit.py ref` cuts a concept (tools/concept.py). `mode:` lines | photo | auto.
2. Each view is calibrated to pixels a metre and the views are lined up on their shared axes:
   front width = plan width, front height = side height, side depth = plan depth. Every pair is
   printed with how far apart it is (a warning past 3 %); each view is stretched to the mean.
3. The views carve a visual hull from a voxel grid (--res voxels on the longest side), meshed by
   marching cubes and smoothed (--smooth), written as meshes/NAME-hull.glb in the kit's axes (up +z, the front elevation
   facing south, -y; y-up in the file, as tools/mesh_from_image.py writes it) and metres.
4. build/NAME-proportions.json and .png: overall size and ratios, the major masses as stacked
   boxes per height band (each as a kit part line), and a compression to a Factorio size that
   keeps the ratios, against vanilla's footprints and heights (docs/vanilla-sizes.json).
5. The hull is drawn back in the three views over the drawings: build/NAME-hull-vs-blueprint.png.

compare draws a kit build (the spec's build/NAME.blend, exported by blender/blueprint_export.py)
or any mesh the same way, with each view's silhouette overlap. A spec with `blueprint: STUDY.yaml`
gets this from every `kit.py look`. A visual hull is the most any set of silhouettes allows: a
dome on a drum drawn in plan and two elevations comes back as a cross vault (`revolve: true` in
the study turns a body of revolution about z instead), and hollows that no view sees through (a
bowl, a courtyard) are filled.

Needs requirements-mesh.txt (scipy, scikit-image, trimesh, fast-simplification); the photo
cut-out also wants requirements-concept.txt.
"""
import argparse
import json
import math
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageOps

ROOT = Path(__file__).resolve().parent.parent
SIZES = ROOT / "docs" / "vanilla-sizes.json"
EXPORT_PY = ROOT / "blender" / "blueprint_export.py"
SQRT2 = math.sqrt(2.0)
VIEWS = ("front", "side", "top")
AXES = {"front": ("x", "z"), "side": ("y", "z"), "top": ("x", "y")}   # (image right, image up)
AXIS_NAME = {"x": "width", "y": "depth", "z": "height"}
KNOWN = {"width": "x", "depth": "y", "length": "y", "height": "z"}
UNITS = {"mm": 0.001, "cm": 0.01, "m": 1.0, "km": 1000.0, "in": 0.0254, "inch": 0.0254, "inches": 0.0254,
         '"': 0.0254, "ft": 0.3048, "foot": 0.3048, "feet": 0.3048, "'": 0.3048, "yd": 0.9144}
MAX_SIDE = 2400            # a view is processed at most this many pixels on its long side
MISMATCH_WARN = 0.03       # shared axes further apart than this are flagged
CYAN, YELLOW = (60, 220, 240), (240, 210, 60)       # the drawing's outline, the model's: as kit.py look
# Compression: the longest side in game units is a * sqrt(longest real side in metres), clamped:
# bigger things stay bigger, but a refinery is not 20 times a car. Anchors: buildings, a 40 m plant
# comes to 5 tiles (the oil refinery's footprint) and a 12 m pump house to 3; vehicles (a body's
# length as its sprite measures, docs/vanilla-sizes.json), a 4.5 m car to the car's 2.7 and a
# 7.9 m tank hull to 3.5 (vanilla's tank, gun and all, is 3.6); turrets, a 4 m mount to 2 tiles.
# --tiles overrides it.
SIZE_RULE = {"building": (0.8, 2, 9), "vehicle": (1.25, 1, 7), "turret": (1.0, 1, 4)}
SIZE_KINDS = {
    "building": ["assembling-machine-2", "chemical-plant", "centrifuge", "oil-refinery", "electric-furnace",
                 "steel-furnace", "steam-engine", "steam-turbine", "boiler", "heat-exchanger", "lab", "radar",
                 "roboport", "beacon", "electric-mining-drill", "pumpjack", "nuclear-reactor", "storage-tank",
                 "offshore-pump", "accumulator", "rocket-silo", "foundry", "electromagnetic-plant",
                 "cryogenic-plant", "biochamber", "recycler", "crusher", "heating-tower", "fusion-reactor",
                 "fusion-generator", "agricultural-tower", "captive-biter-spawner"],
    "turret": ["gun-turret", "laser-turret", "flamethrower-turret", "artillery-turret", "rocket-turret",
               "tesla-turret", "railgun-turret"],
    "vehicle": ["car", "tank", "spidertron", "locomotive", "cargo-wagon", "fluid-wagon"],
}


# -- lengths and scales ---------------------------------------------------------------------------

_LEN = re.compile(r"(\d+(?:\.\d+)?|\.\d+)\s*(mm|cm|km|m|inches|inch|in|feet|foot|ft|yd|'|\")?", re.I)


def parse_length(text):
    """Metres from '4.5 m', '12 ft 6 in', 12'-6\", '30 feet' or a bare number (metres)."""
    if isinstance(text, (int, float)):
        return float(text)
    s = str(text).strip()
    parts = _LEN.findall(s)
    rest = _LEN.sub("", s).replace("-", "").replace(",", "").strip()
    if not parts or rest:
        raise ValueError(f"not a length: {text!r} (e.g. '4.5 m', '12 ft 6 in', 12'-6\")")
    if len(parts) > 1 and any(not u for _, u in parts):
        raise ValueError(f"{text!r}: give every number its unit")
    return sum(float(n) * UNITS[(u or "m").lower()] for n, u in parts)


def parse_scale(text):
    """Pixels a metre from a scale bar, 'PX px = LENGTH'."""
    left, sep, right = str(text).partition("=")
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*px\s*", left)
    if not sep or not m:
        if re.fullmatch(r"\s*1\s*[:/]\s*\d+\s*", str(text)):
            raise ValueError(f"scale {text!r}: a ratio needs the scan's resolution; measure the drawing's scale "
                             "bar in pixels instead: 'PX px = LENGTH'")
        raise ValueError(f"scale {text!r}: write it as 'PX px = LENGTH', e.g. '412 px = 20 ft'")
    metres = parse_length(right)
    if metres <= 0:
        raise ValueError(f"scale {text!r}: the length must be positive")
    return float(m.group(1)) / metres


# -- silhouettes ----------------------------------------------------------------------------------

def _border(a):
    return np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]])


def line_art(rgb):
    """True when a picture reads as line art: paper and ink, few tones between them."""
    g = np.asarray(rgb.convert("L"), dtype=np.float32)
    far = np.abs(g - float(np.median(_border(g))))
    return float(((far > 25) & (far < 90)).mean()) < 0.15 and float((far >= 90).mean()) < 0.45


def ink(gray, threshold=None, invert=None):
    """(lines as a bool array, inverted?): dark on light, or light on dark (a blueprint)."""
    g = gray.astype(np.float32)
    paper = float(np.median(_border(g)))
    if invert is None:
        invert = paper < 110
    if invert:
        g, paper = 255.0 - g, 255.0 - paper
    if threshold is None:
        from skimage.filters import threshold_otsu
        t = float(threshold_otsu(g)) if g.max() > g.min() else 128.0
        t = min(t, paper - 30.0)
    else:
        t = float(threshold) * 255.0
    return g < t, bool(invert)


def stroke_width(lines):
    """Typical line width in pixels: twice the median distance to the paper along the skeleton."""
    from scipy import ndimage
    from skimage.morphology import skeletonize
    sk = skeletonize(lines)
    if not sk.any():
        return 1.0
    return float(2.0 * np.median(ndimage.distance_transform_edt(lines)[sk]))


def keep_parts(mask, keep=0.05):
    """Only pieces with at least `keep` of the largest one's area."""
    from scipy import ndimage
    lab, n = ndimage.label(mask, structure=np.ones((3, 3)))
    if n <= 1:
        return mask
    sizes = ndimage.sum(mask, lab, range(1, n + 1))
    return np.isin(lab, 1 + np.nonzero(sizes >= keep * sizes.max())[0])


def fill_lines(lines, close=None, open_=None, keep=0.05):
    """(silhouette, settings): everything the border cannot reach. The lines are thickened by
    `close` px first, so the flood from the border cannot leak through gaps up to twice that,
    and the outside it reaches grows back by as much, which returns the silhouette to the lines'
    outer edge and takes away lines thinner than 2 x close that have paper on both sides
    (dimension, extension and leader lines). An opening by `open_` px then takes the stubs.
    (A morphological closing would not do: it cannot bridge the gap between two line ends.)"""
    from scipy import ndimage
    stroke = stroke_width(lines)
    close = max(2, round(1.5 * stroke)) if close is None else int(close)
    open_ = max(1, round(stroke)) if open_ is None else int(open_)
    p = close + 2
    pad = np.pad(lines, p)
    thick = grow(pad, close)
    lab, _ = ndimage.label(~thick)
    outside = np.isin(lab, np.unique(_border(lab)[_border(~thick)]))
    filled = ~grow(outside, close)[p:-p, p:-p]
    if open_:
        filled = grow(~grow(~filled, open_), open_)       # an opening: erode, then dilate
    return keep_parts(filled, keep), {"stroke_px": round(stroke, 1), "close_px": close, "open_px": open_}


def grow(mask, r):
    """Dilation by a disk of radius r, through the distance transform: as fast for r = 200 as 2."""
    from scipy import ndimage
    if r <= 0 or not mask.any():
        return mask.copy()
    return ndimage.distance_transform_edt(~mask) <= r


def convex(mask):
    """The convex hull of a silhouette: a cut plan of a round kiln, tank or silo, whose wall ring
    the doors break, is the roof's outline from above."""
    from skimage.morphology import convex_hull_image
    return convex_hull_image(mask) if mask.any() else mask


def thickness(lines, most=8):
    """Per ink pixel, the side of the largest square whose opening keeps it (1 to `most`)."""
    from scipy import ndimage
    t = np.zeros(lines.shape, np.uint8)
    t[lines] = 1
    for s in range(2, most + 1):
        kept = ndimage.binary_opening(lines, np.ones((s, s), bool))
        if not kept.any():
            break
        t[kept] = s
    return t


def hairlines(lines):
    """The ink thinner than the drawing's object lines, or None when it has a single weight.
    Drafting draws outlines heavy and dimension, extension and leader lines thin, and those
    close loops against the object's edge that would fill as part of it."""
    t = thickness(lines)
    ink = t[lines]
    heavy = ink[ink >= 2]
    if not len(ink) or len(heavy) < 0.3 * len(ink) or (ink == 1).mean() < 0.05:
        return None
    cut = max(2, int(math.ceil(0.6 * float(np.median(heavy)))))
    return lines & (t < cut)


def silhouette_lines(gray, cfg=None):
    """(silhouette, settings) of line art. Hairlines go first (`hairlines: auto`), unless that
    loses more than 30 % of the area, which means part of the outline is drawn thin; `hairlines:
    keep` keeps them, `drop` drops them whatever it costs."""
    cfg = cfg or {}
    lines, inverted = ink(gray, cfg.get("threshold"), cfg.get("invert"))
    args = (cfg.get("close"), cfg.get("open"), float(cfg.get("keep", 0.05)))
    mode = str(cfg.get("hairlines", "auto")).lower()
    if mode not in ("auto", "keep", "drop"):
        raise ValueError(f"hairlines: {mode!r}, expected auto, keep or drop")
    full, how = fill_lines(lines, *args)
    how["inverted"] = inverted
    thin = hairlines(lines) if mode != "keep" else None
    if thin is None:
        how["hairlines"] = "kept" if mode == "keep" else "one line weight"
        return full, how
    heavy, how2 = fill_lines(lines & ~thin, *args)
    lost = 1.0 - heavy.sum() / max(full.sum(), 1)
    if mode == "drop" or lost <= 0.3:
        how2.update(inverted=inverted, hairlines=f"dropped (the silhouette lost {lost:.0%})")
        return heavy, how2
    how["hairlines"] = f"kept: dropping them lost {lost:.0%}, so the outline needs them"
    return full, how


class View:
    """One drawing of the object: a silhouette in its own pixels and their size in metres.
    u, v (image right, image up) are kit axes AXES[name]: front x, z; side y, z; top x, y."""

    def __init__(self, name, gray, mask, px_per_m, how, notes=()):
        self.name, self.gray, self.mask, self.px_per_m, self.how = name, gray, mask, px_per_m, how
        self.notes = list(notes)
        ys, xs = np.nonzero(mask)
        if not len(xs):
            raise ValueError(f"{name}: no silhouette found (check the crop, or set mode)")
        self.bbox = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
        if self.bbox[0] == 0 or self.bbox[1] == 0 or self.bbox[2] == mask.shape[1] or self.bbox[3] == mask.shape[0]:
            self.notes.append("the silhouette touches the crop's edge: widen the crop")

    @property
    def axes(self):
        return AXES[self.name]

    def extent_px(self):
        x0, y0, x1, y1 = self.bbox
        return x1 - x0, y1 - y0

    def extent(self):
        """{axis: metres} of the silhouette's box."""
        w, h = self.extent_px()
        return {self.axes[0]: w / self.px_per_m, self.axes[1]: h / self.px_per_m}

    def tight(self):
        x0, y0, x1, y1 = self.bbox
        return self.mask[y0:y1, x0:x1]


def _orient(name, im, cfg):
    """Turn a cropped drawing so that it reads as its view: rotate, flip, a left side elevation
    mirrored to a right one, a plan turned so the front edge is at the bottom."""
    if cfg.get("rotate"):
        im = im.rotate(float(cfg["rotate"]), expand=True, fillcolor=_paper(im))
    if cfg.get("flip"):
        im = ImageOps.mirror(im)
    if name == "side":
        side = str(cfg.get("from", "right")).lower()
        if side not in ("right", "left", "east", "west"):
            raise ValueError(f"side: from: {side!r}, expected right or left")
        if side in ("left", "west"):                    # seen from the west the front is on the right
            im = ImageOps.mirror(im)
    if name == "top":
        edge = str(cfg.get("front_edge", "bottom")).lower()
        turn = {"bottom": 0, "top": 180, "left": 90, "right": 270}
        if edge not in turn:
            raise ValueError(f"top: front_edge: {edge!r}, expected bottom, top, left or right")
        if turn[edge]:
            im = im.rotate(turn[edge], expand=True, fillcolor=_paper(im))
    return im


def _paper(im):
    a = np.asarray(im.convert("RGB"))
    return tuple(int(v) for v in np.median(np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]]), axis=0))


def load_view(name, cfg, base, model=None):
    """A View from one entry of the study's `views:`."""
    if name not in VIEWS:
        raise ValueError(f"views: unknown view {name!r} (front, side, top)")
    if not isinstance(cfg, dict) or not cfg.get("image"):
        raise ValueError(f"{name}: give image: and a scale")
    path = (Path(base) / cfg["image"]).resolve()
    if not path.is_file():
        raise ValueError(f"{name}: {path} not found")
    Image.MAX_IMAGE_PIXELS = max(Image.MAX_IMAGE_PIXELS or 0, 400_000_000)   # measured-drawing scans are big
    src = ImageOps.exif_transpose(Image.open(path))
    alpha = src.mode in ("RGBA", "LA") or (src.mode == "P" and "transparency" in src.info)
    im = src.convert("RGBA" if alpha else "RGB")
    if cfg.get("crop"):
        x0, y0, x1, y1 = (int(v) for v in cfg["crop"])
        if not (0 <= x0 < x1 <= im.width and 0 <= y0 < y1 <= im.height):
            raise ValueError(f"{name}: crop {cfg['crop']} is outside the {im.width}x{im.height} image")
        im = im.crop((x0, y0, x1, y1))
    factor = min(1.0, MAX_SIDE / max(im.size))
    if factor < 1.0:
        im = im.resize((max(1, round(im.width * factor)), max(1, round(im.height * factor))), Image.LANCZOS)
    im = _orient(name, im, cfg)
    mode = str(cfg.get("mode", "auto")).lower()
    if mode == "auto":
        if alpha and (np.asarray(im.getchannel("A")) < 250).mean() > 0.01:
            mode = "alpha"
        else:
            mode = "lines" if line_art(im) else "photo"
    notes, how = [], {"mode": mode}
    if mode == "alpha":
        mask = keep_parts(np.asarray(im.getchannel("A")) > 127, float(cfg.get("keep", 0.05)))
    elif mode == "lines":
        mask, settings = silhouette_lines(np.asarray(im.convert("L")), cfg)
        how.update(settings)
    elif mode == "photo":
        import concept                                  # the concept cut-out: isnet, or the border colour
        m, made = concept.segment(im.convert("RGB"), model)
        mask = keep_parts(m > 127, float(cfg.get("keep", 0.05)))
        how["cut_out"] = made
    else:
        raise ValueError(f"{name}: mode {mode!r}, expected auto, lines, photo or alpha")
    if cfg.get("ground") is not None:                   # foundations and flues drawn below grade
        if name == "top" or cfg.get("rotate"):
            raise ValueError(f"{name}: ground is a row of an unrotated elevation or section")
        row = (float(cfg["ground"]) - (int(cfg["crop"][1]) if cfg.get("crop") else 0)) * factor
        if not 0 < row <= mask.shape[0]:
            raise ValueError(f"{name}: ground {cfg['ground']} is outside the view")
        mask = mask.copy()
        mask[int(round(row)):] = False
        how["ground_px"] = cfg["ground"]
    if cfg.get("convex"):
        mask = convex(mask)
        how["convex"] = True
    gray = np.asarray(im.convert("L"))
    if mode == "lines" and how.get("inverted"):
        gray = 255 - gray
    view = View(name, gray, mask, 1.0, how, notes)
    view.px_per_m = calibrate(view, cfg, factor)
    return view


def calibrate(view, cfg, factor=1.0):
    """Pixels a metre of the processed view: a scale bar, px_per_m (both in the source image's
    pixels) or one known overall dimension of the object in this view."""
    given = [k for k in ("scale", "px_per_m", *KNOWN) if cfg.get(k) is not None]
    if len(given) != 1:
        raise ValueError(f"{view.name}: give exactly one of scale, px_per_m, width, depth (length), height"
                         + (f" (got {', '.join(given)})" if given else ""))
    key = given[0]
    if key == "scale":
        view.how["scale"] = str(cfg["scale"])
        return parse_scale(cfg["scale"]) * factor
    if key == "px_per_m":
        view.how["scale"] = f"{cfg['px_per_m']} px/m"
        return float(cfg["px_per_m"]) * factor
    axis = KNOWN[key]
    if axis not in view.axes:
        raise ValueError(f"{view.name}: {key} does not show in this view ("
                         + ", ".join(AXIS_NAME[a] for a in view.axes) + ")")
    metres = parse_length(cfg[key])
    view.how["scale"] = f"{key} {cfg[key]}"
    return view.extent_px()[view.axes.index(axis)] / metres


# -- the study ------------------------------------------------------------------------------------

class Study:
    """The views of one object, lined up: `extent` is the mean size on each axis (metres)."""

    def __init__(self, path, model=None):
        import yaml
        self.path = Path(path).resolve()
        cfg = yaml.safe_load(self.path.read_text(encoding="utf-8")) or {}
        self.cfg = cfg
        self.name = str(cfg.get("name") or self.path.stem)
        self.kind = str(cfg.get("kind", "building"))
        if self.kind not in SIZE_RULE:
            raise ValueError(f"kind: {self.kind!r}, expected one of {', '.join(SIZE_RULE)}")
        views = cfg.get("views") or {}
        self.views = {n: load_view(n, views[n], self.path.parent, model) for n in VIEWS if n in views}
        unknown = set(views) - set(VIEWS)
        if unknown:
            raise ValueError(f"views: unknown {', '.join(sorted(unknown))} (front, side, top)")
        if len(self.views) < 2:
            raise ValueError("give at least two views (front, side, top)")
        self.extent, self.pairs = align(self.views)

    @property
    def dir(self):
        return self.path.parent


def align(views):
    """(mean size per axis, [(axis, {view: metres}, apart)]): the shared axes of the views."""
    extent, pairs = {}, []
    for axis in "xyz":
        seen = {n: v.extent()[axis] for n, v in views.items() if axis in v.axes}
        if not seen:
            raise ValueError(f"no view shows the {AXIS_NAME[axis]}")
        extent[axis] = float(np.mean(list(seen.values())))
        if len(seen) > 1:
            pairs.append((axis, seen, (max(seen.values()) - min(seen.values())) / extent[axis]))
    return extent, pairs


def mismatch_lines(study):
    out = []
    for axis, seen, apart in study.pairs:
        flag = (f"  WARNING: more than {MISMATCH_WARN:.0%} apart; check the scales and crops"
                if apart > MISMATCH_WARN else "")
        out.append(f"  {AXIS_NAME[axis]}: " + ", ".join(f"{n} {m:.2f} m" for n, m in seen.items())
                   + f": {apart:.1%} apart{flag}")
    return out


# -- the hull -------------------------------------------------------------------------------------

def _resample(mask, n_u, n_v):
    """A tight silhouette on an n_u x n_v grid indexed [u, v], v counted up from the bottom."""
    im = Image.fromarray(mask.astype(np.float32))
    a = np.asarray(im.resize((n_u, n_v), Image.BOX), dtype=np.float32) >= 0.5
    return a[::-1].T


def carve(study, res=128):
    """(occupancy [x, y, z], pitch, lower corner): voxels every view sees as solid, the box
    centred on x and y with its floor at z = 0. With `revolve: true` in the study (a body of
    revolution about a vertical axis: a kiln, tank, silo, cooling tower, clarifier), each height
    is also cut to a disc of the elevations' half-width there, which the views alone cannot see:
    without it a dome between two elevations and a round plan comes back as a cross vault."""
    ext = study.extent
    pitch = max(ext.values()) / res
    n = {a: max(1, int(round(ext[a] / pitch))) for a in "xyz"}
    occ = np.ones((n["x"], n["y"], n["z"]), bool)
    radius = np.full(n["z"], np.inf)
    for name, view in study.views.items():
        u, v = view.axes
        s = _resample(view.tight(), n[u], n[v])
        if name == "front":
            occ &= s[:, None, :]
        elif name == "side":
            occ &= s[None, :, :]
        else:
            occ &= s[:, :, None]
        if name != "top":                               # the profile's half-width at each height
            idx = np.arange(n[u])[:, None]
            lo_i = np.where(s.any(axis=0), np.where(s, idx, n[u]).min(axis=0), 0)
            hi_i = np.where(s.any(axis=0), np.where(s, idx, -1).max(axis=0) + 1, 0)
            radius = np.minimum(radius, (hi_i - lo_i) * pitch / 2)
    lo = np.array([-n["x"] * pitch / 2, -n["y"] * pitch / 2, 0.0])
    if study.cfg.get("revolve"):
        if not any(name != "top" for name in study.views):
            raise ValueError("revolve: needs an elevation for the profile")
        x = lo[0] + (np.arange(n["x"]) + 0.5) * pitch
        y = lo[1] + (np.arange(n["y"]) + 0.5) * pitch
        r = np.hypot(x[:, None], y[None, :])
        occ &= r[:, :, None] <= radius[None, None, :] + pitch / 2
    return occ, pitch, lo


def hull_mesh(occ, pitch, lo, faces=10000, smooth=6):
    """Marching cubes over the voxels: a closed surface, decimated to about `faces`. With
    `smooth`, the voxels are blurred (0.8 of a voxel) before meshing and the surface is relaxed
    by that many Taubin steps after, which keeps its volume: unsmoothed, every voxel layer of a
    dome or a wall's hoops reads as a terrace in the render."""
    import trimesh
    from scipy import ndimage
    from skimage import measure
    from trimesh import smoothing
    import creature_mesh as cm
    vol = np.pad(occ.astype(np.float32), 2)
    if smooth:
        vol = ndimage.gaussian_filter(vol, 0.8)
    v, f, _, _ = measure.marching_cubes(vol, 0.5)
    v = (v - 2) * pitch + lo + 0.5 * pitch
    m = trimesh.Trimesh(v, f[:, ::-1], process=True)
    if m.volume < 0:
        m.invert()
    if smooth:
        smoothing.filter_taubin(m, lamb=0.5, nu=-0.53, iterations=int(smooth))
    d = cm.decimate(m, faces)
    d.update_faces(d.nondegenerate_faces())          # the decimator leaves a few doubled faces
    d.update_faces(d.unique_faces())
    d.merge_vertices()
    d.remove_unreferenced_vertices()
    return d if d.is_watertight else m


def write_glb(m, out):
    import mesh_from_image as mfi
    mfi.write(m, Path(out))


def profile(study, smooth_px=2.0):
    """(z, r), metres from the floor up: the elevations' half-width at each height, at the study's
    mean scale (each view stretched to the mean, as the hull is). Two elevations are averaged. A
    row's half-width is taken about its own middle, so a vent set off the axis still counts."""
    from scipy import ndimage
    height = study.extent["z"]
    rows = []
    for name, view in study.views.items():
        if name == "top":
            continue
        s = view.tight()[::-1]                               # rows from the bottom up
        n_rows, n_cols = s.shape
        idx = np.arange(n_cols)[None, :]
        filled = s.any(axis=1)
        lo = np.where(filled, np.where(s, idx, n_cols).min(axis=1), 0)
        hi = np.where(filled, np.where(s, idx, -1).max(axis=1) + 1, 0)
        half = (hi - lo) / 2.0 * (study.extent[view.axes[0]] / n_cols)
        if smooth_px:
            half = ndimage.gaussian_filter1d(half.astype(float), smooth_px, mode="nearest")
        rows.append(((np.arange(n_rows) + 0.5) * (height / n_rows), half))
    if not rows:
        raise ValueError("lathe: needs an elevation (front or side) for the profile")
    z = rows[0][0] if len(rows) == 1 else np.linspace(0, height, max(len(zz) for zz, _ in rows))
    return z, np.mean([np.interp(z, zz, hh) for zz, hh in rows], axis=0)


def lathe(z, r, z0=None, z1=None, segments=64, rings=48, stretch=1.0):
    """A closed surface of revolution about z through the profile (z, r) between heights z0 and
    z1, its floor moved to z = 0. The profile is resampled evenly along its length, so a step (a
    vent cap's shoulder, a ring) keeps its rings, and both ends are capped: watertight. `stretch`
    scales the heights and keeps the radii: a shallow crown raised to read in the game's view."""
    import trimesh
    z0 = float(z[0]) if z0 is None else float(z0)
    z1 = float(z[-1]) if z1 is None else float(z1)
    keep = (z >= z0) & (z <= z1) & (r > 1e-6)
    if keep.sum() < 2:
        raise ValueError(f"lathe: no profile between {z0:.2f} and {z1:.2f} m")
    pz, pr = z[keep], r[keep]
    dz = float(pz[1] - pz[0])
    bottom, top = max(z0, pz[0] - dz / 2), min(z1, pz[-1] + dz / 2)
    pz = np.concatenate([[bottom], pz, [top]])
    pr = np.concatenate([[pr[0]], pr, [pr[-1]]])
    run = np.concatenate([[0.0], np.cumsum(np.hypot(np.diff(pr), np.diff(pz)))])
    at = np.linspace(0, run[-1], max(2, rings))
    rr, zz = np.interp(at, run, pr), (np.interp(at, run, pz) - bottom) * float(stretch)
    a = np.linspace(0, 2 * np.pi, segments, endpoint=False)
    ring = np.stack([np.cos(a), np.sin(a)], axis=1)
    V = [np.column_stack([ring * rk, np.full(segments, zk)]) for rk, zk in zip(rr, zz)]
    V = np.concatenate(V + [[[0, 0, 0]], [[0, 0, zz[-1]]]])
    n, S = len(rr), segments
    j = np.arange(S)
    F = []
    for k in range(n - 1):
        a_, b_ = k * S + j, k * S + (j + 1) % S
        c_, d_ = (k + 1) * S + (j + 1) % S, (k + 1) * S + j
        F += [np.stack([a_, b_, c_], 1), np.stack([a_, c_, d_], 1)]
    lo_c, hi_c = n * S, n * S + 1
    F += [np.stack([np.full(S, lo_c), (j + 1) % S, j], 1),
          np.stack([np.full(S, hi_c), (n - 1) * S + j, (n - 1) * S + (j + 1) % S], 1)]
    m = trimesh.Trimesh(V, np.concatenate(F), process=True)
    m.fix_normals()
    return m


def load_mesh(path):
    """A mesh file in kit axes (the y-up formats turned as Blender imports them)."""
    import trimesh
    import mesh_from_image as mfi
    m = trimesh.load(str(path), force="mesh")
    return mfi.to_kit(m, Path(path).suffix.lower())


# -- proportions ----------------------------------------------------------------------------------

def _iou(a, b):
    u = (a | b).sum()
    return float((a & b).sum() / u) if u else 1.0


def bands(occ, same=0.8, min_band=0.05, most=6):
    """[k0, k1) height bands of the voxels whose plans stay alike (IoU >= same with the band's
    first slice). Bands thinner than min_band of the height go into their likest neighbour, and
    the likest neighbours merge until at most `most` are left."""
    nz = occ.shape[2]
    full = [bool(occ[:, :, k].any()) for k in range(nz)]
    out, k = [], 0
    while k < nz:
        if not full[k]:
            k += 1
            continue
        k0, ref = k, occ[:, :, k]
        k += 1
        while k < nz and full[k] and _iou(occ[:, :, k], ref) >= same:
            k += 1
        out.append([k0, k])
    if not out:
        return out

    def plan(b):
        return occ[:, :, b[0]:b[1]].any(axis=2)
    thin = max(1, int(round(min_band * (out[-1][1] - out[0][0]))))
    while len(out) > 1:
        small = [i for i, b in enumerate(out) if b[1] - b[0] < thin]
        if small:
            i = min(small, key=lambda i: out[i][1] - out[i][0])
            nb = [j for j in (i - 1, i + 1) if 0 <= j < len(out)]
            j = max(nb, key=lambda j: _iou(plan(out[i]), plan(out[j])))
        elif len(out) > most:
            i = max(range(len(out) - 1), key=lambda i: _iou(plan(out[i]), plan(out[i + 1])))
            j = i + 1
        else:
            break
        a, b = sorted((i, j))
        out[a] = [out[a][0], out[b][1]]
        del out[b]
    return out


ROUND_FILL = 0.06          # a section is round when it fills pi/4 of its box, give or take this
ROUND_LABEL = {False: "", "z": ", round", "x": ", lying round along x", "y": ", lying round along y"}


def _is_round(section):
    a, b = section.shape
    return abs(float(section.mean()) - math.pi / 4) < ROUND_FILL and 0.85 < a / b < 1.18


def _lying(occ, pieces):
    """Runs of stacked bands of one piece each that keep their length along x (or y) and whose
    section across it is round: a tank or drum lying down, which the bands cut into slices.
    Returns [(first, last, axis)] over `pieces` (indices), longest runs first from the bottom."""
    runs, s = [], 0
    while s < len(pieces):
        best = None
        for axis in (0, 1):
            e = s
            while (e + 1 < len(pieces) and pieces[e + 1]["band"] == pieces[e]["band"] + 1
                   and pieces[e + 1]["single"] and pieces[s]["single"]
                   and all(abs(pieces[e + 1]["box"][2 * axis + q] - pieces[s]["box"][2 * axis + q]) <= 1
                           for q in (0, 1))):
                e += 1
            for last in range(e, s, -1):
                i0, i1, j0, j1 = _union_box(pieces[s:last + 1])
                k0, k1 = pieces[s]["k"][0], pieces[last]["k"][1]
                section = occ[i0:i1, j0:j1, k0:k1].any(axis=axis)
                if _is_round(section):
                    if best is None or last > best[1]:
                        best = (s, last, "xy"[axis])
                    break
        if best:
            runs.append(best)
            s = best[1] + 1
        else:
            s += 1
    return runs


def _union_box(ps):
    return (min(p["box"][0] for p in ps), max(p["box"][1] for p in ps),
            min(p["box"][2] for p in ps), max(p["box"][3] for p in ps))


def masses(occ, pitch, lo, **kw):
    """The major masses: per height band, each separate piece of its plan as a box (metres),
    with how much of the box it fills and whether it is round: "z" standing (a round plan), "x"
    or "y" lying along that axis (a round section, from several bands), or false."""
    from scipy import ndimage
    pieces = []
    for b, (k0, k1) in enumerate(bands(occ, **kw)):
        plan = occ[:, :, k0:k1].any(axis=2)
        lab, n = ndimage.label(plan, structure=np.ones((3, 3)))
        sizes = ndimage.sum(plan, lab, range(1, n + 1)) if n else []
        big = [i for i in np.argsort(sizes)[::-1] if sizes[i] >= 0.03 * plan.sum()]
        for i in big:
            piece = lab == i + 1
            xs, ys = np.nonzero(piece)
            pieces.append({"band": b, "k": [k0, k1], "plan": piece, "single": len(big) == 1,
                           "box": (int(xs.min()), int(xs.max()) + 1, int(ys.min()), int(ys.max()) + 1)})
    groups, used = [], set()
    for first, last, axis in _lying(occ, pieces):
        groups.append((pieces[first:last + 1], axis))
        used.update(range(first, last + 1))
    groups += [([p], None) for i, p in enumerate(pieces) if i not in used]
    found = []
    for ps, axis in groups:
        i0, i1, j0, j1 = _union_box(ps)
        k0, k1 = ps[0]["k"][0], ps[-1]["k"][1]
        vol = sum(int(occ[:, :, p["k"][0]:p["k"][1]][p["plan"]].sum()) for p in ps)
        box = (i1 - i0) * (j1 - j0)
        plan_fill = float(sum(p["plan"].sum() for p in ps) / len(ps) / box)
        if axis is None:
            axis = "z" if (abs(plan_fill - math.pi / 4) < ROUND_FILL and 0.85 < (i1 - i0) / (j1 - j0) < 1.18) else False
        found.append({
            "x": [round(float(lo[0] + i0 * pitch), 3), round(float(lo[0] + i1 * pitch), 3)],
            "y": [round(float(lo[1] + j0 * pitch), 3), round(float(lo[1] + j1 * pitch), 3)],
            "z": [round(float(lo[2] + k0 * pitch), 3), round(float(lo[2] + k1 * pitch), 3)],
            "fill": round(vol / (box * (k1 - k0)), 3), "plan_fill": round(plan_fill, 3), "round": axis,
        })
    found.sort(key=lambda m: (m["z"][0], -(m["x"][1] - m["x"][0]) * (m["y"][1] - m["y"][0])))
    for i, m in enumerate(found):
        m["id"] = f"mass-{i + 1}"
    return found


def load_sizes(path=SIZES):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def compression(extent, kind, sizes=None, tiles=None):
    """A uniform scale to a Factorio size: {k (game units a metre), tiles, size, rule, peers}.
    Buildings and turrets: the footprint in tiles from the plan; vehicles: the body's length
    (the drawing's depth) in game units, as the vanilla vehicles' collision boxes measure."""
    a, lo, hi = SIZE_RULE[kind]
    W, D, H = extent["x"], extent["y"], extent["z"]
    longest = D if kind == "vehicle" else max(W, D)
    if tiles:
        target, rule = float(tiles), f"--tiles {tiles:g}"
    else:
        raw = a * math.sqrt(longest)
        step = 0.1 if kind == "vehicle" else 1.0         # a vehicle has no grid to fill
        rounded = round(raw / step) * step
        target = float(min(hi, max(lo, rounded)))
        rule = f"{a:g} x sqrt({longest:.1f} m) = {raw:.2f}, rounded" + (" and clamped" if target != rounded else "")
    k = target / longest
    size = {"width": W * k, "depth": D * k, "height": H * k}
    out = {"k": round(k, 5), "rule": rule, "kind": kind,
           "size": {key: round(v, 3) for key, v in size.items()}}
    if kind != "vehicle":
        out["tiles"] = [max(1, int(round(W * k))), max(1, int(round(D * k)))]
    peers = (sizes or {}).get("entities", [])
    peers = [p for p in peers if p.get("kind") == kind]
    if peers:
        if kind == "vehicle":
            near = sorted(peers, key=lambda p: abs(p["length"] - size["depth"]))[:4]
        else:
            n = max(out["tiles"])                          # the same footprint, else the nearest ones
            near = [p for p in peers if max(p["tiles"]) == n]
            if len(near) < 2:
                near = sorted(peers, key=lambda p: (abs(max(p["tiles"]) - n), abs(p["height"] - size["height"])))[:6]
            near = sorted(near, key=lambda p: abs(p["height"] - size["height"]))[:6]
        hs = sorted(p["height"] for p in near)
        out["peers"] = [{key: p[key] for key in ("name", "tiles", "length", "width", "height") if key in p}
                        for p in near]
        out["peer_height"] = {"min": hs[0], "median": float(np.median(hs)), "max": hs[-1]}
        h = size["height"]
        out["height_vs_peers"] = ("lower than all of them" if h < hs[0] else "taller than all of them"
                                  if h > hs[-1] else "within their range")
    return out


def tile_n(y, depth_tiles):
    """The `at` north value (layout: tiles) that puts a part's centre at model y: the inverse of
    the compiler's depth_y (blender/fakit/compiler.py)."""
    return (y - (SQRT2 - 1) / 2 * depth_tiles) / SQRT2


def spec_lines(study, found, comp, mesh_file):
    """Kit part lines for the hull and the masses, at the compression, keeping the drawing's
    true proportions: kit parts never stretch (a mesh's `fit: box` is a uniform fit). A building
    is written for the default `layout: tiles`, whose `at` north values the compiler spreads by
    sqrt2: they are converted back (tile_n), so each part lands where the drawing has it, with the
    front of the drawing on the front edge of the footprint, as vanilla's buildings sit
    (docs/STYLE_GUIDE.md, section 2). Turrets and vehicles are centred, in metres, and a
    vehicle is turned to face north, as kit vehicles do."""
    k, kind = comp["k"], comp["kind"]
    W, D, H = (study.extent[a] * k for a in "xyz")
    building = kind == "building"
    flip = -1.0 if kind == "vehicle" else 1.0
    if building:
        depth = float(comp["tiles"][1])
        shift = D / 2 - depth / 2                        # the drawing's front on the footprint's front

        def north(y):
            return tile_n(y + shift, depth)
    else:
        def north(y):
            return y * flip

    def at(x, y):
        return f"[{x * flip:.2f}, {north(y):.2f}]"
    lines = [f"- {{id: hull, type: mesh, file: {mesh_file}, at: {at(0.0, 0.0)}, fit: box, "
             f"size: [{W:.2f}, {D:.2f}, {H:.2f}], paint: \"@metal\""
             + (", orient: [0, 0, 180]" if kind == "vehicle" else "") + "}"]
    for m in found:
        w, d, h = ((m[a][1] - m[a][0]) * k for a in "xyz")
        x = (m["x"][0] + m["x"][1]) / 2 * k
        y = (m["y"][0] + m["y"][1]) / 2 * k
        z = m["z"][0] * k
        if m["round"] == "z":
            body = f"type: cylinder, at: {at(x, y)}, radius: {(w + d) / 4:.2f}, height: {h:.2f}"
        elif m["round"] in ("x", "y"):                   # lying: height is its length
            across, length = (d, w) if m["round"] == "x" else (w, d)
            body = (f"type: cylinder, axis: {m['round']}, at: {at(x, y)}, radius: {(across + h) / 4:.2f}, "
                    f"height: {length:.2f}")
        else:
            body = f"type: box, at: {at(x, y)}, size: [{w:.2f}, {d:.2f}, {h:.2f}]"
        lines.append(f"- {{id: {m['id']}, {body}" + (f", z: {z:.2f}" if z > 0.005 else "") + "}")
    return lines


# -- drawing it back --------------------------------------------------------------------------------

def project(V, F, view, mpp):
    """A mesh's silhouette in a view: (mask, (u0, v0)) at mpp model units a pixel. Triangles a
    pixel or larger are filled; smaller ones mark their corners and centre, then a 1 px closing
    seals the pinholes."""
    from scipy import ndimage
    iu, iv = ("xyz".index(a) for a in AXES[view])
    P = np.c_[V[:, iu], V[:, iv]].astype(np.float64)
    u0, v0 = P.min(axis=0)
    u1, v1 = P.max(axis=0)
    w, h = int(math.ceil((u1 - u0) / mpp)) + 3, int(math.ceil((v1 - v0) / mpp)) + 3
    px = np.c_[(P[:, 0] - u0) / mpp + 1, (v1 - P[:, 1]) / mpp + 1]
    tri = px[np.asarray(F)]
    e1, e2 = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    area = 0.5 * np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0])
    big = area >= 0.5
    im = Image.new("L", (w, h))
    draw = ImageDraw.Draw(im)
    for t in tri[big]:
        draw.polygon([(float(t[0, 0]), float(t[0, 1])), (float(t[1, 0]), float(t[1, 1])),
                      (float(t[2, 0]), float(t[2, 1]))], fill=255)
    mask = np.asarray(im) > 127
    small = tri[~big]
    pts = np.concatenate([small.reshape(-1, 2), small.mean(axis=1)]) if len(small) else np.zeros((0, 2))
    if len(pts):
        c = np.clip(np.floor(pts).astype(int), 0, [w - 1, h - 1])
        mask = mask.copy()
        mask[c[:, 1], c[:, 0]] = True
        mask = ndimage.binary_closing(mask, np.ones((3, 3)))
    return mask, (u0, v0)


def _tight(mask):
    ys, xs = np.nonzero(mask)
    return mask[ys.min():ys.max() + 1, xs.min():xs.max() + 1], (int(xs.min()), int(ys.min()))


def _place(canvas_shape, mask, x, y):
    out = np.zeros(canvas_shape, bool)
    out[y:y + mask.shape[0], x:x + mask.shape[1]] = mask
    return out


def _outline(mask):
    m = mask
    edge = m & ~(np.roll(m, 1, 0) & np.roll(m, -1, 0) & np.roll(m, 1, 1) & np.roll(m, -1, 1))
    return edge | np.roll(edge, 1, 0) | np.roll(edge, 1, 1)


def compare(study, V, F, label="model"):
    """The model's silhouettes against the drawings': (numbers, picture). V, F in kit axes with
    the front facing south, at any uniform scale: the scale that best fits the three overall
    sizes is taken out first, and what is left per axis is the model's change of proportion.
    Each view is lined up on its box: centred across, elevations on their bottom edges."""
    V = np.asarray(V, dtype=np.float64)
    em = V.max(axis=0) - V.min(axis=0)
    eb = np.array([study.extent[a] for a in "xyz"])
    k = float((em * eb).sum() / (eb * eb).sum())
    nums = {"label": label, "scale": round(k, 5),
            "proportions": {AXIS_NAME[a]: round(float(em[i] / k / eb[i] - 1), 4) + 0.0 for i, a in enumerate("xyz")},
            "views": {}}
    panels = []
    for name, view in study.views.items():
        b, (bx, by) = _tight(view.mask)
        m, _ = project(V, F, name, k / view.px_per_m)
        m, _ = _tight(m)
        pad = 12
        Hc, Wc = max(b.shape[0], m.shape[0]) + 2 * pad, max(b.shape[1], m.shape[1]) + 2 * pad

        def spot(a):
            x = (Wc - a.shape[1]) // 2
            y = Hc - pad - a.shape[0] if name != "top" else (Hc - a.shape[0]) // 2
            return x, y
        (xb, yb), (xm, ym) = spot(b), spot(m)
        B, M = _place((Hc, Wc), b, xb, yb), _place((Hc, Wc), m, xm, ym)
        iou = _iou(B, M)
        nums["views"][name] = {"overlap": round(iou, 4), "drawing_px": [int(b.shape[1]), int(b.shape[0])],
                               "model_px": [int(m.shape[1]), int(m.shape[0])]}
        bg = np.full((Hc, Wc), 255, np.uint8)               # the drawing under both outlines
        g = view.gray
        x0, y0 = bx - xb, by - yb
        sx0, sy0 = max(0, x0), max(0, y0)
        sx1, sy1 = min(g.shape[1], x0 + Wc), min(g.shape[0], y0 + Hc)
        bg[sy0 - y0:sy1 - y0, sx0 - x0:sx1 - x0] = g[sy0:sy1, sx0:sx1]
        panels.append((name, iou, bg, B, M))
    nums["overlap"] = round(float(np.mean([v["overlap"] for v in nums["views"].values()])), 4)
    return nums, _compare_picture(panels, label, nums)


def _compare_picture(panels, label, nums, height=360):
    import concept
    font = concept._font(15)
    tiles = []
    for name, iou, bg, B, M in panels:
        k = min(height / bg.shape[0], 520 / bg.shape[1])
        size = (max(1, round(bg.shape[1] * k)), max(1, round(bg.shape[0] * k)))
        base = Image.fromarray(bg).resize(size, Image.LANCZOS)
        rgb = np.asarray(Image.eval(base, lambda v: int(80 + v * 0.55)).convert("RGB")).copy()
        bm = np.asarray(Image.fromarray(B).resize(size, Image.NEAREST))
        mm = np.asarray(Image.fromarray(M).resize(size, Image.NEAREST))
        rgb[mm & ~bm] = (rgb[mm & ~bm] * 0.6 + np.array(YELLOW) * 0.4).astype(np.uint8)
        rgb[bm & ~mm] = (rgb[bm & ~mm] * 0.6 + np.array(CYAN) * 0.4).astype(np.uint8)
        rgb[_outline(bm)] = CYAN
        rgb[_outline(mm)] = YELLOW
        tiles.append((f"{name}: overlap {iou:.0%}", Image.fromarray(rgb)))
    head = 48
    W = sum(t.width for _, t in tiles) + 10 * (len(tiles) + 1)
    H = max(t.height for _, t in tiles) + head + 10
    pic = Image.new("RGB", (W, H), (24, 24, 24))
    d = ImageDraw.Draw(pic)
    p = nums["proportions"]
    d.text((10, 5), f"{label} vs the drawings: drawing cyan, {label} yellow; mean overlap {nums['overlap']:.0%}; "
                    "proportions after a uniform scale: " + ", ".join(f"{a} {_pct(v)}" for a, v in p.items()),
           fill=(230, 220, 200), font=font)
    x = 10
    for text, t in tiles:
        d.text((x, 26), text, fill=(230, 220, 200), font=font)
        pic.paste(t, (x, head))
        x += t.width + 10
    return pic


def _pct(v):
    return f"{v:+.0%}" if abs(v) >= 0.005 else "+0%"


def describe(nums):
    views = ", ".join(f"{n} {v['overlap']:.0%}" for n, v in nums["views"].items())
    worst = max(nums["proportions"].items(), key=lambda kv: abs(kv[1]))
    tail = (f"; proportions within 3%" if abs(worst[1]) < 0.03 else
            f"; {worst[0]} {_pct(worst[1])} against the drawings at the same scale")
    return f"silhouette overlap {views} (mean {nums['overlap']:.0%}){tail}"


# -- the card -------------------------------------------------------------------------------------

MASS_COLOURS = [(240, 140, 60), (120, 200, 110), (200, 120, 220), (240, 210, 60), (90, 170, 240),
                (230, 90, 90), (160, 160, 160), (60, 220, 200)]


def card(study, found, comp, nums, out, scale_px=None):
    """One picture: the three silhouettes at one scale with the masses over them, the sizes,
    ratios, the compression and the overlap of the hull."""
    import concept
    font, small = concept._font(15), concept._font(13)
    ext = study.extent
    span = {"front": (ext["x"], ext["z"]), "side": (ext["y"], ext["z"]), "top": (ext["x"], ext["y"])}
    total_w = sum(span[n][0] for n in study.views)
    s = scale_px or min(900 / max(total_w, 1e-6), 300 / max(ext["z"], ext["y"], 1e-6))   # px a metre
    pad, gap = 30, 30
    w = int(sum(span[n][0] * s for n in study.views) + gap * (len(study.views) - 1) + 2 * pad)
    hv = int(max(span[n][1] * s for n in study.views))
    text_h = 22 * (4 + len(found) + len(study.pairs))
    pic = Image.new("RGB", (max(w, 980), hv + 2 * pad + 40 + text_h), (28, 28, 28))
    d = ImageDraw.Draw(pic)
    d.text((pad, 8), f"{study.name}: {ext['x']:.1f} wide x {ext['y']:.1f} deep x {ext['z']:.1f} high (m)",
           fill=(235, 225, 200), font=font)
    x = pad
    top = pad + 20
    for n, view in study.views.items():
        uw, vh = span[n]
        size = (max(1, round(uw * s)), max(1, round(vh * s)))
        sil = Image.fromarray(view.tight().astype(np.uint8) * 200).resize(size, Image.NEAREST)
        y = top + hv - size[1] if n != "top" else top + (hv - size[1]) // 2
        pic.paste(Image.merge("RGB", (sil, sil, sil)), (x, y))
        dd = ImageDraw.Draw(pic)
        iu, iv = ("xyz".index(a) for a in AXES[n])
        lo_u = -[ext["x"], ext["y"], ext["z"]][iu] / 2
        lo_v = 0.0 if n != "top" else -ext["y"] / 2
        for i, m in enumerate(found):
            c = MASS_COLOURS[i % len(MASS_COLOURS)]
            r = [m["xyz"[iu]], m["xyz"[iv]]]
            box = (x + (r[0][0] - lo_u) * s, y + size[1] - (r[1][1] - lo_v) * s,
                   x + (r[0][1] - lo_u) * s, y + size[1] - (r[1][0] - lo_v) * s)
            dd.rectangle(box, outline=c, width=2)
        label = f"{n} ({view.how['mode']})"
        if nums and n in nums["views"]:
            label += f", hull overlap {nums['views'][n]['overlap']:.0%}"
        dd.text((x, y + size[1] + 4), label, fill=(200, 200, 200), font=small)
        x += size[0] + gap
    ty = top + hv + 30
    rows = [f"ratios: depth/width {ext['y'] / ext['x']:.2f}, height/width {ext['z'] / ext['x']:.2f}, "
            f"height/depth {ext['z'] / ext['y']:.2f}"]
    rows += [r.strip() for r in mismatch_lines(study)]
    sz = comp["size"]
    rows.append(f"compression: {comp['k']:.4f} game units a metre ({comp['rule']}): "
                + (f"{comp['tiles'][0]}x{comp['tiles'][1]} tiles, " if "tiles" in comp else "")
                + f"{sz['width']:.2f} x {sz['depth']:.2f} x {sz['height']:.2f}")
    if comp.get("peers"):
        rows.append("vanilla near it: " + ", ".join(
            f"{p['name']} {'x'.join(str(t) for t in p['tiles']) if 'tiles' in p else p['length']} h {p['height']:.1f}"
            for p in comp["peers"][:5]) + f": height {comp['height_vs_peers']}")
    for i, m in enumerate(found):
        dims = " x ".join(f"{m[a][1] - m[a][0]:.1f}" for a in "xyz")
        rows.append((f"{m['id']}: z {m['z'][0]:.1f}-{m['z'][1]:.1f} m, {dims} m, fills {m['fill']:.0%}"
                     + ROUND_LABEL[m["round"]], MASS_COLOURS[i % len(MASS_COLOURS)]))
    for r in rows:
        text, colour = (r, (220, 215, 200)) if isinstance(r, str) else r
        d.text((pad, ty), text, fill=colour, font=small)
        ty += 22
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    pic.save(out)
    return out


# -- commands -------------------------------------------------------------------------------------

TEMPLATE = """\
# Measured drawings for tools/blueprint.py (docs/BLUEPRINTS.md). Paths are relative to this file.
# Keep the drawings in drawings/ next to it: they are not committed.
name: {name}
kind: building              # building | turret | vehicle: the vanilla sizes the compression reads
# revolve: true             # a body of revolution about a vertical axis (kiln, tank, silo, tower)
views:
  front:                    # front elevation: the side the game camera sees (south)
    image: drawings/sheet-1.jpg
    crop: [0, 0, 1000, 800]           # x0, y0, x1, y1 in the image's pixels: leave a margin
    scale: "412 px = 20 ft"           # a scale bar: its length in the image's pixels = what it reads
  side:                     # side elevation
    image: drawings/sheet-1.jpg
    crop: [1000, 0, 2000, 800]
    from: right             # right: seen from the east, the front on the left (third angle); or left
    height: "32 ft"                   # or one known overall dimension: width, depth (length), height
  top:                      # plan
    image: drawings/sheet-2.jpg
    crop: [0, 0, 1000, 1000]
    front_edge: bottom      # where the front is in the plan: bottom, top, left or right
    px_per_m: 20.6
# per view, when the silhouette needs help: mode (auto, lines, photo, alpha), rotate (degrees,
# counter-clockwise), flip, close and open (px), keep (0.05), threshold (0-1), invert
"""


def cmd_init(a):
    out = Path(a.study)
    if out.exists() and not a.force:
        sys.exit(f"{out} exists (pass --force to overwrite)")
    out.parent.mkdir(parents=True, exist_ok=True)
    (out.parent / "drawings").mkdir(exist_ok=True)
    out.write_text(TEMPLATE.format(name=out.stem), encoding="utf-8")
    print(f"wrote {out}; put the drawings in {out.parent / 'drawings'} and fill in the crops and scales")
    print(f"next: python tools/kit.py blueprint make {out}")


def view_lines(study):
    out = []
    for n, v in study.views.items():
        e = v.extent()
        how = v.how
        extra = ""
        if how["mode"] == "lines":
            extra = f", lines {how['stroke_px']} px, closed {how['close_px']}, opened {how['open_px']}" + (
                ", inverted" if how.get("inverted") else "")
        elif how["mode"] == "photo":
            extra = f", cut out by {how['cut_out']}"
        out.append(f"  {n}: {how['mode']}{extra}; {v.px_per_m:.2f} px/m ({how['scale']}); "
                   + " x ".join(f"{e[a]:.2f}" for a in v.axes) + " m")
        out += [f"    {note}" for note in v.notes]
    return out


def make(study, res=128, tiles=None, faces=10000, out_dir=None, smooth=6):
    """Hull, proportions and the hull's comparison for a study. Returns the saved numbers."""
    base = Path(out_dir) if out_dir else study.dir
    build = base / "build"
    occ, pitch, lo = carve(study, res)
    m = hull_mesh(occ, pitch, lo, faces, smooth)
    mesh_path = base / "meshes" / f"{study.name}-hull.glb"
    write_glb(m, mesh_path)
    found = masses(occ, pitch, lo)
    comp = compression(study.extent, study.kind, load_sizes(), tiles)
    nums, pic = compare(study, m.vertices, m.faces, "hull")
    build.mkdir(parents=True, exist_ok=True)
    pic.save(build / f"{study.name}-hull-vs-blueprint.png")
    mesh_file = Path(mesh_path.relative_to(base)).as_posix()
    lines = spec_lines(study, found, comp, mesh_file)
    ext = study.extent
    saved = {
        "name": study.name, "kind": study.kind,
        "views": {n: {"px_per_m": round(v.px_per_m, 4), "extent_m": [round(v.extent()[a], 3) for a in v.axes],
                      "how": v.how, "notes": v.notes} for n, v in study.views.items()},
        "shared_axes": [{"axis": AXIS_NAME[a], "views": {n: round(x, 3) for n, x in seen.items()},
                         "apart": round(apart, 4)} for a, seen, apart in study.pairs],
        "overall_m": {AXIS_NAME[a]: round(ext[a], 3) for a in "xyz"},
        "ratios": {"depth/width": round(ext["y"] / ext["x"], 3), "height/width": round(ext["z"] / ext["x"], 3),
                   "height/depth": round(ext["z"] / ext["y"], 3)},
        "hull": {"voxels": list(occ.shape), "pitch_m": round(pitch, 4), "volume_m3": round(float(occ.sum()) * pitch ** 3, 2),
                 "fills_box": round(float(occ.mean()), 3), "faces": int(len(m.faces)),
                 "watertight": bool(m.is_watertight), "revolve": bool(study.cfg.get("revolve")), "file": mesh_file},
        "masses": found, "compression": comp, "spec_lines": lines, "hull_vs_drawings": nums,
    }
    (build / f"{study.name}-proportions.json").write_text(json.dumps(saved, indent=1), encoding="utf-8")
    card(study, found, comp, nums, build / f"{study.name}-proportions.png")
    return saved


def report(study, saved, base):
    ext, comp, hull = study.extent, saved["compression"], saved["hull"]
    r = saved["ratios"]
    out = [f"blueprint {study.name}: {len(study.views)} views"] + view_lines(study) + mismatch_lines(study)
    out.append(f"hull: {hull['voxels'][0]}x{hull['voxels'][1]}x{hull['voxels'][2]} voxels of {hull['pitch_m']:.3f} m, "
               f"{hull['volume_m3']:.0f} m3 ({hull['fills_box']:.0%} of its box), {hull['faces']} faces"
               + (", turned about z (revolve)" if hull["revolve"] else "")
               + ("" if hull["watertight"] else ", NOT watertight"))
    out.append(f"proportions: {ext['x']:.2f} wide x {ext['y']:.2f} deep x {ext['z']:.2f} high (m); "
               f"depth/width {r['depth/width']:.2f}, height/width {r['height/width']:.2f}, "
               f"height/depth {r['height/depth']:.2f}")
    for m in saved["masses"]:
        out.append(f"  {m['id']}: z {m['z'][0]:.1f}-{m['z'][1]:.1f} m, "
                   + " x ".join(f"{m[a][1] - m[a][0]:.1f}" for a in "xy") + f" m in plan, fills {m['fill']:.0%}"
                   + ROUND_LABEL[m["round"]])
    sz = comp["size"]
    out.append(f"compression: {comp['k']:.4f} game units a metre ({comp['rule']}): "
               + (f"{comp['tiles'][0]}x{comp['tiles'][1]} tiles, " if "tiles" in comp else "body ")
               + f"{sz['width']:.2f} wide x {sz['depth']:.2f} deep x {sz['height']:.2f} high")
    if comp.get("peers"):
        ph = comp["peer_height"]
        out.append(f"  vanilla near it: " + ", ".join(p["name"] for p in comp["peers"])
                   + f"; heights {ph['min']:.1f}-{ph['max']:.1f} m, median {ph['median']:.1f}: "
                   + f"this one's {sz['height']:.2f} m is {comp['height_vs_peers']}")
    elif load_sizes() is None:
        out.append(f"  no vanilla sizes: {SIZES.relative_to(ROOT).as_posix()} is missing (blueprint sizes --measure)")
    nums = saved["hull_vs_drawings"]
    out.append(f"hull vs drawings: {describe(nums)}")
    rel = lambda p: Path(p).as_posix()                    # noqa: E731
    out.append(f"wrote {rel(base / hull['file'])}, build/{study.name}-proportions.json and .png, "
               f"build/{study.name}-hull-vs-blueprint.png")
    out.append("parts at this compression, true to the drawing (a building's `at` in layout: tiles):")
    out += ["  " + line for line in saved["spec_lines"]]
    return out


def cmd_make(a):
    study = Study(a.study, a.model)
    if a.kind:
        study.kind = a.kind
    saved = make(study, a.res, a.tiles, a.faces, a.out, a.smooth)
    print("\n".join(report(study, saved, Path(a.out) if a.out else study.dir)))


def cmd_lathe(a):
    study = Study(a.study, a.model)
    z, r = profile(study)
    m = lathe(z, r, a.z_from, a.z_to, a.segments, a.rings, a.stretch)
    out = Path(a.out) if a.out else study.dir / "meshes" / f"{study.name}-lathe.glb"
    write_glb(m, out)
    ext = m.extents
    comp = compression(study.extent, a.kind or study.kind, load_sizes(), a.tiles)
    k = comp["k"]
    try:
        rel = out.resolve().relative_to(study.dir).as_posix()
    except ValueError:
        rel = out.as_posix()
    print(f"lathe: {ext[0]:.2f} m across, {ext[2]:.2f} m high, {len(m.faces)} faces, "
          f"{'watertight' if m.is_watertight else 'NOT watertight'} -> {out.as_posix()}")
    print(f"at the study's compression ({k:.4f} game units a metre), for a spec beside the study "
          "(paths are the study folder's):")
    print(f"  - {{id: lathe, type: mesh, file: {rel}, fit: box, "
          f"size: [{ext[0] * k:.2f}, {ext[1] * k:.2f}, {ext[2] * k:.2f}], paint: \"@paint\"}}")


def spec_paths(spec_path):
    sys.path.insert(0, str(ROOT / "tools"))
    import kit
    spec = kit.load_spec(spec_path)
    return kit, spec, kit.Paths(spec_path, spec)


def export_build(blend, out, collections=(), blender=None, skip=()):
    """The built model's triangles in kit axes, from Blender: (V, F). `skip` leaves out those part ids."""
    cmd = [blender, "--factory-startup", str(blend), "-b", "--python", str(EXPORT_PY), "--", str(out), *collections]
    if skip:
        cmd.append("--skip=" + ",".join(skip))
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode or not Path(out).is_file():
        tail = "\n".join((r.stdout + r.stderr).strip().splitlines()[-15:])
        raise RuntimeError(f"blueprint_export failed (exit {r.returncode}):\n{tail}")
    data = np.load(out)
    return data["v"], data["f"]


def model_collections(config):
    """The collections the main render draws (and holds out: a turret's pedestal)."""
    try:
        cfg = json.loads(Path(config).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    names = []
    for L in cfg.get("layers", []):
        if L.get("pass") == "main":
            for n in (L.get("collections") or []) + (L.get("holdout") or []):
                if n not in names:
                    names.append(n)
    return names


def kit_view(V, F, spec, min_z=0.03):
    """A kit build turned to the drawings' convention, its front to the south (turrets and
    vehicles face north), with flat ground cover under min_z dropped. It is measured as built: a
    building whose parts sit at spread tile positions (layout: tiles) reads deeper than the
    drawing, which is what it is in 3D."""
    V = np.asarray(V, dtype=np.float64).copy()
    F = np.asarray(F)
    keep = V[F][:, :, 2].max(axis=1) > min_z
    F = F[keep]
    kind = spec.get("kind", "building")
    if kind in ("turret", "vehicle"):
        V[:, :2] *= -1
    return V, F


def blueprint_ref(spec):
    """A spec's `blueprint:` as (study file, part ids to leave out): `blueprint: STUDY.yaml`, or
    `{file: STUDY.yaml, skip: [ID, ...]}` for parts the drawings do not show (a stack added beside)."""
    ref = spec.get("blueprint")
    if isinstance(ref, dict):
        skip = ref.get("skip") or []
        if isinstance(skip, str):
            skip = [skip]
        return ref.get("file"), [str(s) for s in skip]
    return ref, []


def look_blueprint(spec, P, blender, min_z=0.03):
    """kit.py look's hook: with `blueprint: STUDY.yaml` in the spec, the build against the
    drawings. Prints a line and writes build/NAME-vs-blueprint.png and .json."""
    ref, skip = blueprint_ref(spec)
    if not ref:
        return None
    path = P.dir / ref
    if not path.is_file():
        print(f"blueprint: {path} not found")
        return None
    try:
        study = Study(path)
        npz = P.build / f"{P.name}-triangles.npz"
        V, F = export_build(P.blend, npz, model_collections(P.config), blender, skip)
        V, F = kit_view(V, F, spec, min_z)
        nums, pic = compare(study, V, F, "build")
    except (ValueError, RuntimeError, OSError) as e:
        print(f"blueprint: {e}")
        return None
    out = P.build / f"{P.name}-vs-blueprint.png"
    pic.save(out)
    out.with_suffix(".json").write_text(json.dumps(nums, indent=1), encoding="utf-8")
    lines = [f"blueprint: {describe(nums)}", f"  picture: {out.as_posix()}"]
    print("\n".join(lines))
    return lines


def cmd_compare(a):
    study = Study(a.study, a.model)
    if bool(a.spec) == bool(a.mesh):
        sys.exit("compare: give --spec SPEC.yaml or --mesh FILE")
    if a.mesh:
        m = load_mesh(a.mesh)
        V, F, label, out = m.vertices, m.faces, Path(a.mesh).stem, study.dir / "build" / f"{Path(a.mesh).stem}-vs-blueprint.png"
    else:
        kit, spec, P = spec_paths(a.spec)
        if not P.blend.exists():
            sys.exit(f"{P.blend} is missing: run python tools/kit.py look {a.spec} --blockout first")
        V, F = export_build(P.blend, P.build / f"{P.name}-triangles.npz", model_collections(P.config),
                            kit.find_blender(a.blender), blueprint_ref(spec)[1])
        V, F = kit_view(V, F, spec, a.min_z)
        label, out = "build", P.build / f"{P.name}-vs-blueprint.png"
    nums, pic = compare(study, V, F, label)
    out.parent.mkdir(parents=True, exist_ok=True)
    pic.save(out)
    out.with_suffix(".json").write_text(json.dumps(nums, indent=1), encoding="utf-8")
    print(f"{label} vs {study.name}: {describe(nums)}")
    print(f"  picture: {out.as_posix()}")


# -- vanilla sizes --------------------------------------------------------------------------------

def measure_vanilla(out=SIZES, factorio=None):
    """Footprints and heights of vanilla entities from the game's data and sprites: a building's or
    turret's height is how far its sprite reaches above the front edge of its footprint, less the
    footprint's depth (both at 45.25 px a metre: 64 px a tile at sin 45); a vehicle's length and
    width are its sprite's facing east and north, its height the east sprite's less its width."""
    import gamedata
    data = gamedata.dump(enable=["space-age"], exe=factorio)
    _, data_dir = gamedata.find_game(factorio)
    files = gamedata.Files(data_dir)
    rows = []
    up = gamedata.PPT * SQRT2 / 2
    for kind, names in SIZE_KINDS.items():
        for name in names:
            try:
                ptype, proto = gamedata.find_entity(data, name)
                north = gamedata.entity_sprites(data, name, files)
                im, (ox, oy) = north["main"]
                ys, xs = np.nonzero(np.asarray(im.getchannel("A")) > 127)
                row = {"name": name, "kind": kind, "type": ptype}
                if kind == "vehicle":
                    east, _ = gamedata.entity_sprites(data, name, files, octant=2)["main"]
                    ye, xe = np.nonzero(np.asarray(east.getchannel("A")) > 127)
                    width = (xs.max() + 1 - xs.min()) / gamedata.PPT
                    row.update(length=round((xe.max() + 1 - xe.min()) / gamedata.PPT, 2), width=round(width, 2),
                               height=round((ye.max() + 1 - ye.min()) / up - width, 2))
                    box = proto["collision_box"]
                    if isinstance(box, dict):
                        box = [box["left_top"], box["right_bottom"]]
                    (x0, y0), (x1, y1) = (gamedata._xy(p) for p in box)
                    row["collision"] = [round(x1 - x0, 2), round(y1 - y0, 2)]
                else:
                    w, dpt = gamedata.footprint(proto)
                    front = oy + dpt * gamedata.PPT / 2
                    row.update(tiles=[w, dpt], height=round(max(0.0, (front - ys.min()) / up - dpt), 2),
                               sprite_tiles=[round((xs.max() + 1 - xs.min()) / gamedata.PPT, 2),
                                             round((ys.max() + 1 - ys.min()) / gamedata.PPT, 2)])
                rows.append(row)
            except (ValueError, KeyError, OSError, SystemExit) as e:
                print(f"  skipped {name}: {e}")
    saved = {"game_version": gamedata.game_version(data_dir),
             "how": measure_vanilla.__doc__.split("\n\n")[0].replace("\n    ", " "),
             "entities": rows}
    body = ",\n  ".join(json.dumps(r) for r in rows)          # one entity a line
    head = json.dumps({k: v for k, v in saved.items() if k != "entities"}, indent=1)[:-2]
    Path(out).write_text(f'{head},\n "entities": [\n  {body}\n ]\n}}\n', encoding="utf-8")
    return saved


def cmd_sizes(a):
    sizes = measure_vanilla(factorio=a.factorio) if a.measure else load_sizes()
    if sizes is None:
        sys.exit(f"{SIZES} is missing: run with --measure (needs the game)")
    print(f"vanilla sizes (game {sizes['game_version']}): {sizes['how']}")
    for kind in SIZE_RULE:
        rows = [r for r in sizes["entities"] if r["kind"] == kind]
        if not rows:
            continue
        print(f"{kind}:")
        for r in sorted(rows, key=lambda r: (r.get("tiles") and max(r["tiles"]) or r.get("length"), r["height"])):
            size = (f"{r['tiles'][0]}x{r['tiles'][1]} tiles" if "tiles" in r
                    else f"{r['length']:.1f} long x {r['width']:.1f} wide")
            print(f"  {r['name']:24s} {size:22s} height {r['height']:.1f}")


def parser():
    p = argparse.ArgumentParser(prog="kit.py blueprint", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("init", help="write a study file to fill in")
    s.add_argument("study")
    s.add_argument("--force", action="store_true")
    s = sub.add_parser("make", help="silhouettes, hull, proportions and the hull against the drawings")
    s.add_argument("study")
    s.add_argument("--res", type=int, default=128, help="voxels on the longest side (default 128)")
    s.add_argument("--tiles", type=float, help="the longest side in game units (default: the kind's rule)")
    s.add_argument("--kind", choices=list(SIZE_RULE), help="override the study's kind")
    s.add_argument("--faces", type=int, default=10000, help="decimate the hull to about this many faces")
    s.add_argument("--smooth", type=int, default=6, help="Taubin steps over the hull, 0 for raw voxels (default 6)")
    s.add_argument("--out", help="folder for meshes/ and build/ (default: the study's)")
    s.add_argument("--model", help="segmentation model for photo views (tools/concept.py)")
    s = sub.add_parser("lathe", help="a surface of revolution through the elevations' profile")
    s.add_argument("study")
    s.add_argument("--from", dest="z_from", type=float, help="lowest height, metres at the drawing's scale")
    s.add_argument("--to", dest="z_to", type=float, help="highest height, metres at the drawing's scale")
    s.add_argument("--segments", type=int, default=64, help="steps around (default 64)")
    s.add_argument("--rings", type=int, default=48, help="steps along the profile (default 48)")
    s.add_argument("--stretch", type=float, default=1.0, help="scale the heights, keep the radii (default 1)")
    s.add_argument("--tiles", type=float, help="the longest side in game units, for the printed size")
    s.add_argument("--kind", choices=list(SIZE_RULE), help="override the study's kind")
    s.add_argument("--out", help="the .glb to write (default: meshes/NAME-lathe.glb beside the study)")
    s.add_argument("--model")
    s = sub.add_parser("compare", help="a kit build or a mesh against the drawings")
    s.add_argument("study")
    s.add_argument("--spec", help="a spec built with kit.py build or look")
    s.add_argument("--mesh", help="a mesh file in kit axes (.glb as this tool writes it, .ply, .stl...)")
    s.add_argument("--min-z", type=float, default=0.03, help="drop triangles lower than this (ground cover)")
    s.add_argument("--blender")
    s.add_argument("--model")
    s = sub.add_parser("sizes", help="print the vanilla sizes table")
    s.add_argument("--measure", action="store_true", help="measure it again from the game")
    s.add_argument("--factorio")
    return p


def main(argv=None):
    a = parser().parse_args(argv)
    try:
        {"init": cmd_init, "make": cmd_make, "lathe": cmd_lathe, "compare": cmd_compare,
         "sizes": cmd_sizes}[a.command](a)
    except ValueError as e:
        sys.exit(f"blueprint: {e}")


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    main()
