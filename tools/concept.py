"""Concept images: a reference card before modelling, and the concept beside the render after.

    python tools/kit.py ref IMAGE --out examples/NAME [--creature]

cuts the subject out of the concept and writes, in the output folder:
  reference.png                the concept (at most 1600 px), unless it is already there
  reference-cut.png            the subject on transparency, cropped: what `look` compares against
  build/reference-card.png     one picture: the subject, its colours with the nearest kit
                               materials, and detail crops at the source's resolution
  build/reference.json         the numbers
It prints the colours, a suggested palette, the height the subject's proportions imply for a few
footprints, and the `reference:` lines to put in the spec. With them in the spec, `kit.py look`
writes build/NAME-vs-reference.png (concept and render at the same width, outlines overlaid) and
prints the silhouette overlap, the height difference and the colours the render lacks or adds;
`kit.py verify` does the same on the final sprite, and `creature_kit.py look` on the run direction
whose outline comes closest.

The cut-out uses a local segmentation model, isnet-general-use (ONNX, 170 MB: the model rembg
uses), run with onnxruntime (`pip install -r requirements-concept.txt`). The model is looked up in
--model, FA_SEGMENT_MODEL, .cache/models/ in the repo, then U2NET_HOME, and never downloaded:
fetch it yourself into .cache/models/ from
https://github.com/danielgatis/rembg/releases/download/v0.0.0/isnet-general-use.onnx
Without it the cut-out uses the image's own transparency, then a background estimated from the
image's border, which works on plain backgrounds only.
"""

import ast
import json
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parent.parent
MODEL_NAME = "isnet-general-use.onnx"
GROUND = (92, 82, 66)                     # the look's ground colour
SOURCE_MAX = 1600                         # longest side of the copy kept beside the spec
# library names that are not a colour choice
NOT_COLOURS = {"mask", "hazard", "pipe_ns", "pipe_ew", "lamp_green", "lamp_orange", "lamp_blue",
               "lamp_red", "rust", "rustred"}
TILE_PER_METRE_UP = 0.71                  # a metre of height or depth shows as 0.71 tiles at 45 degrees


# -- segmentation -----------------------------------------------------------------------------------

def find_model(explicit=None):
    """The segmentation model's path, or None. Never looks in the user's home folder."""
    cands = [explicit, os.environ.get("FA_SEGMENT_MODEL"), ROOT / ".cache" / "models" / MODEL_NAME]
    if os.environ.get("U2NET_HOME"):
        cands.append(Path(os.environ["U2NET_HOME"]) / MODEL_NAME)
    for c in cands:
        if c and Path(c).is_file():
            return Path(c)
    return None


_SESSIONS = {}


def _isnet(im, model):
    import onnxruntime as ort
    key = str(model)
    if key not in _SESSIONS:
        _SESSIONS[key] = ort.InferenceSession(key, providers=["CPUExecutionProvider"])
    sess = _SESSIONS[key]
    a = np.asarray(im.convert("RGB").resize((1024, 1024), Image.LANCZOS), dtype=np.float32)
    a = a / max(float(a.max()), 1e-6) - 0.5                 # rembg's normalisation for isnet
    out = sess.run(None, {sess.get_inputs()[0].name: a.transpose(2, 0, 1)[None]})[0][0, 0]
    out = (out - out.min()) / max(float(out.max() - out.min()), 1e-6)
    m = Image.fromarray((out * 255).astype(np.uint8)).resize(im.size, Image.LANCZOS)
    return np.asarray(m)


def _border_mask(im):
    """Foreground where colours differ from the border's: plain backgrounds only."""
    from spritesheet import lab
    small = im.convert("RGB")
    small.thumbnail((512, 512))
    L = lab(np.asarray(small, dtype=np.float64) / 255)
    edge = np.concatenate([L[0], L[-1], L[:, 0], L[:, -1]])
    centres = _kmeans(edge, 3, iters=10)[0]
    d = np.min(np.linalg.norm(L[..., None, :] - centres[None, None], axis=-1), axis=-1)
    m = Image.fromarray(((d > 14) * 255).astype(np.uint8)).resize(im.size, Image.NEAREST)
    return np.asarray(m)


def _tidy(mask):
    """Fill enclosed holes (a dark basin, a bin's inside) and drop specks, when scipy is there."""
    try:
        from scipy import ndimage
    except ImportError:
        return mask
    m = mask > 127
    lab_, n = ndimage.label(m)
    if n > 1:
        sizes = ndimage.sum(m, lab_, range(1, n + 1))
        keep = np.isin(lab_, 1 + np.nonzero(sizes >= 0.02 * sizes.max())[0])
        m &= keep
    filled = ndimage.binary_fill_holes(m)
    out = mask.copy()
    out[filled & ~m] = 255
    out[~m & ~filled] = np.minimum(out[~m & ~filled], 127)
    return out


def segment(im, model=None):
    """(mask as uint8 HxW, how it was made): the image's alpha, the isnet model or the border."""
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        a = np.asarray(im.convert("RGBA").getchannel("A"))
        if (a < 250).mean() > 0.01:
            return a, "alpha"
    path = find_model(model)
    if path is not None:
        try:
            return _tidy(_isnet(im, path)), "isnet"
        except ImportError:
            pass
    return _tidy(_border_mask(im)), "border colour (no segmentation model: see tools/concept.py)"


def cut(im, mask, margin=4):
    """The subject on transparency, cropped to it."""
    rgba = im.convert("RGBA")
    rgba.putalpha(Image.fromarray(mask))
    ys, xs = np.nonzero(mask > 127)
    if not len(xs):
        raise ValueError("no subject found in the image")
    box = (max(0, int(xs.min()) - margin), max(0, int(ys.min()) - margin),
           min(im.width, int(xs.max()) + 1 + margin), min(im.height, int(ys.max()) + 1 + margin))
    return rgba.crop(box), box


# -- colours ----------------------------------------------------------------------------------------

def _kmeans(x, k, iters=20, seed=0):
    rng = np.random.default_rng(seed)
    k = min(k, len(x))
    centres = [x[rng.integers(len(x))]]
    for _ in range(k - 1):                                  # k-means++ start
        d = np.min(((x[:, None] - np.array(centres)[None]) ** 2).sum(-1), axis=1)
        centres.append(x[rng.choice(len(x), p=d / d.sum())] if d.sum() > 0 else x[rng.integers(len(x))])
    c = np.array(centres, dtype=np.float64)
    for _ in range(iters):
        lab_ = np.argmin(((x[:, None] - c[None]) ** 2).sum(-1), axis=1)
        new = np.array([x[lab_ == i].mean(0) if np.any(lab_ == i) else c[i] for i in range(k)])
        if np.allclose(new, c):
            break
        c = new
    return c, lab_


def _weighted(d_lab):
    """Colour distance with lightness at half weight: a concept is lit differently from the game."""
    return np.sqrt((0.5 * d_lab[..., 0]) ** 2 + d_lab[..., 1] ** 2 + d_lab[..., 2] ** 2)


# Clustering with lightness at about a third of the weight separates hues (an olive frame, brass
# rails, rust) that plain Lab k-means merges into shading levels; near clusters are then merged.
CLUSTER_L_WEIGHT = 0.35
CLUSTER_MERGE = 7.0


def clusters(rgba, k=8, sample=30000, seed=0):
    """The subject's main colours: [{hex, rgb, lab, share}], largest first."""
    from spritesheet import lab
    im = rgba.copy()
    im.thumbnail((768, 768))
    a = np.asarray(im.convert("RGBA"), dtype=np.float64) / 255
    px = a[a[..., 3] > 0.5][:, :3]
    if not len(px):
        return []
    rng = np.random.default_rng(seed)
    if len(px) > sample:
        px = px[rng.choice(len(px), sample, replace=False)]
    L = lab(px)
    w = np.array([CLUSTER_L_WEIGHT, 1.0, 1.0])
    _, which = _kmeans(L * w, k, seed=seed)
    groups = [[L[which == i].mean(0), px[which == i].mean(0), float((which == i).mean())]
              for i in range(k) if np.any(which == i)]
    merged = []
    for g in sorted(groups, key=lambda g: -g[2]):
        for m in merged:
            if np.linalg.norm((m[0] - g[0]) * w) < CLUSTER_MERGE:
                t = m[2] + g[2]
                m[0], m[1], m[2] = (m[0] * m[2] + g[0] * g[2]) / t, (m[1] * m[2] + g[1] * g[2]) / t, t
                break
        else:
            merged.append(list(g))
    out = []
    for lab_mean, rgb_mean, share in merged:
        rgb = tuple(int(round(v * 255)) for v in rgb_mean)
        out.append({"hex": "#%02x%02x%02x" % rgb, "rgb": rgb, "lab": [round(float(v), 1) for v in lab_mean],
                    "share": round(share, 3)})
    return sorted(out, key=lambda c: -c["share"])


def _dict_literal(path, name):
    tree = ast.parse(Path(path).read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == name for t in node.targets):
            return ast.literal_eval(node.value)
    raise KeyError(f"{name} not found in {path}")


_MATERIALS = {}


def materials():
    """{spec material name: (hex, Lab)} for the library colours a palette can use."""
    if not _MATERIALS:
        from spritesheet import lab
        names = _dict_literal(ROOT / "blender" / "fakit" / "geo.py", "PALETTE")
        table = _dict_literal(ROOT / "blender" / "factorio_rig.py", "MATERIALS")
        for short, full in names.items():
            if short in NOT_COLOURS or full not in table:
                continue
            h = table[full][0]
            rgb = np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], dtype=np.float64) / 255
            _MATERIALS[short] = (h, lab(rgb))
    return _MATERIALS


def nearest_material(lab_, among=None):
    mats = materials()
    names = [n for n in (among or mats) if n in mats]
    d = {n: float(_weighted(np.asarray(lab_) - mats[n][1])) for n in names}
    best = min(d, key=d.get)
    return best, d[best]


def _chroma(c):
    return float(np.hypot(c["lab"][1], c["lab"][2]))


# How a paint renders in a look, measured on five single-colour test buildings (#3d3725, #6f6d48,
# #b5a07f, #2e5a82, #9a4a2c): the mean over all their faces comes out at L = (L_albedo + 6.9) / 1.29
# with about 0.72 of the chroma, as weathering dust and chips grey it. albedo_for() inverts that.
ALBEDO_L = (1.29, -6.9)
ALBEDO_CHROMA = 0.72
HEX_CLOSE = 6.0          # within this (dE, lightness at half weight) of a library paint, name it


def lab_hex(lab_):
    """CIELAB (D65) to an sRGB hex, clipped into gamut."""
    L, a, b = (float(v) for v in lab_)
    fy = (L + 16) / 116
    f = np.array([fy + a / 500, fy, fy - b / 200])
    xyz = np.where(f ** 3 > 216 / 24389, f ** 3, (116 * f - 16) / (24389 / 27)) * np.array([0.95047, 1.0, 1.08883])
    lin = np.array([[3.2406, -1.5372, -0.4986], [-0.9689, 1.8758, 0.0415], [0.0557, -0.2040, 1.0570]]) @ xyz
    lin = np.clip(lin, 0, 1)
    srgb = np.where(lin <= 0.0031308, 12.92 * lin, 1.055 * lin ** (1 / 2.4) - 0.055)
    return "#" + "".join("%02x" % int(round(v * 255)) for v in np.clip(srgb, 0, 1))


def albedo_for(lab_):
    """The paint colour whose look comes out at this colour, as hex."""
    L, a, b = (float(v) for v in lab_)
    return lab_hex((np.clip(ALBEDO_L[0] * L + ALBEDO_L[1], 0, 100), a / ALBEDO_CHROMA, b / ALBEDO_CHROMA))


def family(cols, c, hue=8.0, light=25.0):
    """Share-weighted mean colour of the clusters of c's hue and near its lightness: one material
    over its lit and shaded faces, as the albedo measurement took it."""
    near = [x for x in cols if np.hypot(x["lab"][1] - c["lab"][1], x["lab"][2] - c["lab"][2]) < hue
            and abs(x["lab"][0] - c["lab"][0]) < light] or [c]
    w = np.array([x["share"] for x in near])
    return (np.array([x["lab"] for x in near]) * w[:, None]).sum(0) / w.sum()


def as_paint(cols, c, among):
    """A library name when the albedo that renders as c's colour is close to one, else its hex."""
    from spritesheet import lab
    h = albedo_for(family(cols, c))
    target = lab(np.array([[int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]]))[0]
    name, d = nearest_material(target, among)
    return name if d < HEX_CLOSE else h


def palette_text(pal):
    return "{" + ", ".join(f'{k}: "{v}"' if str(v).startswith("#") else f"{k}: {v}" for k, v in pal.items()) + "}"


def suggest_palette(cols):
    """A building `palette:` from the concept's colours. A suggestion: the agent decides. Paint,
    light and accent are hex where no library paint renders close to the concept."""
    paints = ["green", "blue", "cream", "red", "copper", "brass", "concrete", "bare_steel", "steel", "iron"]
    pal = {"paint": "green", "light": "cream", "accent": "red", "frame": "iron", "metal": "steel", "deck": "steel"}
    big = [c for c in cols if c["share"] >= 0.04]
    if not big:
        return pal
    mid = [c for c in big if 25 <= c["lab"][0] <= 80 and c["share"] >= 0.06]   # not shadow, not glare
    coloured = [c for c in mid if _chroma(c) >= 10 and c["share"] >= 0.10]
    main = (coloured or mid or [None])[0]    # the biggest mid-tone, unless a colourful one covers 10 %
    if main:
        pal["paint"] = as_paint(cols, main, paints)

    def other(c):                            # not the paint's own lit or shaded faces
        return main is None or np.hypot(c["lab"][1] - main["lab"][1], c["lab"][2] - main["lab"][2]) >= 8 \
            or abs(c["lab"][0] - main["lab"][0]) >= 25
    lights = [c for c in big if other(c) and c["lab"][0] >= 40 and _chroma(c) < 20]   # pale, not vivid
    if lights:
        pal["light"] = as_paint(cols, max(lights, key=lambda c: c["lab"][0]),
                                ["cream", "bare_steel", "concrete", "pipe", "brass", "copper"])
    dark = [c for c in big if c["lab"][0] < 30]               # frames and shade, not the paint
    if dark:
        warm = [c for c in dark if _chroma(c) >= 8]
        pal["frame"] = "iron" if warm else "steel"
    vivid = [c for c in cols if c["share"] >= 0.015 and _chroma(c) >= 20 and other(c)]
    if vivid:
        pal["accent"] = as_paint(cols, max(vivid, key=_chroma), ["red", "copper", "brass", "blue", "green", "cream"])
    concrete = [c for c in big if 40 <= c["lab"][0] <= 70 and _chroma(c) < 12 and c["share"] >= 0.15]
    if concrete:
        pal["deck"] = "concrete"
    return pal


# -- size and details ---------------------------------------------------------------------------------

def height_for(aspect, tiles):
    """Height in metres that a square footprint of `tiles` needs to match the subject's height /
    width on screen: sprite height = depth (one tile a tile) + 0.71 x height in metres."""
    return max(0.0, tiles * (aspect - 1) / TILE_PER_METRE_UP)


def detail_crops(im, mask, n=4, side=None):
    """Boxes of the most detailed squares of the subject, at the source's resolution."""
    from spritesheet import lab
    ys, xs = np.nonzero(mask > 127)
    x0, x1, y0, y1 = int(xs.min()), int(xs.max()) + 1, int(ys.min()), int(ys.max()) + 1
    s = side or int(np.clip(min(x1 - x0, y1 - y0) / 3, 64, 512))
    small_scale = min(1.0, 1024 / max(im.size))
    sm = im.convert("RGB").resize((max(1, int(im.width * small_scale)), max(1, int(im.height * small_scale))))
    L = lab(np.asarray(sm, dtype=np.float64) / 255)[..., 0]
    g = np.abs(np.diff(L, axis=0))[:, :-1] + np.abs(np.diff(L, axis=1))[:-1]
    mk = np.asarray(Image.fromarray(mask).resize(sm.size)) > 127
    cands = []
    step = max(16, s // 2)
    for y in range(int(y0), int(max(y0 + 1, y1 - s + 1)), step):
        for x in range(int(x0), int(max(x0 + 1, x1 - s + 1)), step):
            a, b = int(y * small_scale), int((y + s) * small_scale)
            c, d = int(x * small_scale), int((x + s) * small_scale)
            cover = mk[a:b, c:d].mean() if b > a and d > c else 0
            if cover < 0.6:
                continue
            cands.append((float(g[a:b - 1, c:d - 1].mean()) * cover, (x, y, x + s, y + s)))
    picked = []
    for _, box in sorted(cands, reverse=True):
        if all(_iou(box, p) < 0.15 for p in picked):
            picked.append(box)
        if len(picked) == n:
            break
    return picked


def _iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    return inter / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter)


# -- pictures ------------------------------------------------------------------------------------------

def _font(size):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:                                       # Pillow 10.0
        return ImageFont.load_default()


def _on_ground(rgba, size=None):
    im = rgba if size is None else rgba.resize(size, Image.LANCZOS)
    bg = Image.new("RGBA", im.size, GROUND + (255,))
    return Image.alpha_composite(bg, im).convert("RGB")


def _swatches(cols, width, height=26):
    strip = Image.new("RGB", (width, height), (24, 24, 24))
    d = ImageDraw.Draw(strip)
    x = 0
    total = sum(c["share"] for c in cols) or 1
    for c in cols:
        w = int(round(width * c["share"] / total))
        d.rectangle((x, 0, x + w, height), fill=tuple(c["rgb"]))
        x += w
    return strip


def card_image(subject, cols, crops_src, src, title):
    font, small = _font(18), _font(14)
    sub = subject.copy()
    sub.thumbnail((640, 640), Image.LANCZOS)
    left = _on_ground(sub)
    rows = 34
    right_w = 330
    crop_side = 300
    top = 32
    h = top + max(left.height, rows * len(cols) + 10) + (crop_side + 16 if crops_src else 0)
    w = max(left.width + right_w + 30, (crop_side + 10) * len(crops_src) + 10)
    card = Image.new("RGB", (w, h), (24, 24, 24))
    d = ImageDraw.Draw(card)
    d.text((10, 8), title, fill=(235, 225, 200), font=font)
    card.paste(left, (10, top))
    x = left.width + 20
    for i, c in enumerate(cols):
        y = top + i * rows
        d.rectangle((x, y, x + 44, y + rows - 8), fill=tuple(c["rgb"]))
        mat, de = nearest_material(c["lab"])
        d.text((x + 54, y + 6), f"{c['hex']}  {c['share'] * 100:4.1f}%   {mat} (dE {de:.0f})",
               fill=(220, 220, 220), font=small)
    y = top + max(left.height, rows * len(cols)) + 10
    for i, box in enumerate(crops_src):
        tile = src.crop(box).convert("RGB").resize((crop_side, crop_side), Image.LANCZOS)
        card.paste(tile, (10 + i * (crop_side + 10), y))
    return card


# -- kit.py ref ---------------------------------------------------------------------------------------

def make_reference(image, out_dir, creature=False, model=None):
    """Write the reference files for a concept and return the summary (also printed)."""
    image, out_dir = Path(image), Path(out_dir)
    src = ImageOps.exif_transpose(Image.open(image))
    src.load()
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "build").mkdir(exist_ok=True)
    keep = out_dir / "reference.png"
    if image.resolve() != keep.resolve():
        copy = src.copy()
        if max(copy.size) > SOURCE_MAX:
            copy.thumbnail((SOURCE_MAX, SOURCE_MAX), Image.LANCZOS)
        copy.save(keep)
    mask, method = segment(src, model)
    subject, box = cut(src, mask)
    sub_small = subject.copy()
    if max(sub_small.size) > 1024:
        sub_small.thumbnail((1024, 1024), Image.LANCZOS)
    sub_small.save(out_dir / "reference-cut.png")
    cols = clusters(subject)
    w, h = box[2] - box[0], box[3] - box[1]
    aspect = h / w
    crops = detail_crops(src, mask)
    summary = {"source": str(image), "size": list(src.size), "cut": method, "box": list(box),
               "aspect": round(aspect, 3), "colours": cols, "crops": crops}
    lines = [f"reference: {image.name}, {src.width} x {src.height}; subject {w} x {h} px "
             f"(height / width {aspect:.2f}), cut out by {method}"]
    if creature:
        lines.append("colours (hex for the creature palette): "
                     + ", ".join(f"{c['hex']} {c['share'] * 100:.0f}%" for c in cols))
    else:
        pal = suggest_palette(cols)
        summary["palette"] = pal
        lines.append("colours: " + "; ".join(
            f"{c['hex']} {c['share'] * 100:.0f}% ~{nearest_material(c['lab'])[0]}" for c in cols))
        lines.append("palette (suggested): " + palette_text(pal)
                     + ("  (a hex is the paint that renders as the concept's colour)"
                        if any(str(v).startswith("#") for v in pal.values()) else ""))
        if aspect >= 1.05:
            sizes = {n: round(height_for(aspect, n), 1) for n in (2, 3, 4, 5)}
            summary["height_m"] = sizes
            lines.append("height for those proportions: " + ", ".join(f"{n}x{n} {m:g} m" for n, m in sizes.items())
                         + " (square footprint seen from the game's camera; overhangs make it read low)")
        else:
            lines.append("wider than tall: drawn on a diagonal or low, so heights cannot be read from the outline. "
                         "The kit's camera faces south: recompose the front (docs/REFERENCE.md)")
    card = card_image(subject, cols, crops, src, f"{image.name}: subject {w} x {h} px, cut by {method.split(' ')[0]}")
    card_path = out_dir / "build" / "reference-card.png"
    card.save(card_path)
    (out_dir / "build" / "reference.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    lines += [f"card: {card_path.as_posix()}",
              "spec: reference: {image: reference.png, features: [3-6 things the design must keep: "
              "masses, silhouette, moving parts, colours]}"]
    print("\n".join(lines))
    return summary


# -- the concept beside the render ----------------------------------------------------------------------

def reference_of(spec):
    """(image name, features) from the spec's `reference:`, or (None, [])."""
    ref = spec.get("reference")
    if isinstance(ref, str):
        return ref, []
    if isinstance(ref, dict) and ref.get("image"):
        return ref["image"], list(ref.get("features") or [])
    return None, []


def load_cut(spec_dir, image, model=None):
    """The concept's cut-out next to the spec: reference-cut.png for reference.png, made if missing."""
    image = Path(spec_dir) / image
    cut_path = image.with_name(image.stem + "-cut.png")
    if cut_path.exists():
        return Image.open(cut_path).convert("RGBA")
    if not image.exists():
        return None
    src = ImageOps.exif_transpose(Image.open(image))
    mask, _ = segment(src, model)
    subject, _ = cut(src, mask)
    subject.save(cut_path)
    return subject


def _bbox_crop(rgba):
    a = np.asarray(rgba.getchannel("A")) > 127
    ys, xs = np.nonzero(a)
    return rgba.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))


def _outline(mask):
    m = mask
    edge = m & ~(np.roll(m, 1, 0) & np.roll(m, -1, 0) & np.roll(m, 1, 1) & np.roll(m, -1, 1))
    return edge | np.roll(edge, 1, 0) | np.roll(edge, 1, 1)


def _match(cols, others, least=0.06):
    """Share-weighted mean distance from each colour (share >= least) to its nearest in `others`,
    and the worst one as {hex, share, nearest, de}."""
    worst, total, wsum = None, 0.0, 0.0
    for col in cols:
        if col["share"] < least or not others:
            continue
        d = [float(_weighted(np.asarray(col["lab"]) - np.asarray(x["lab"]))) for x in others]
        i = int(np.argmin(d))
        total += col["share"] * d[i]
        wsum += col["share"]
        if worst is None or d[i] > worst["de"]:
            worst = {"hex": col["hex"], "share": col["share"], "nearest": others[i]["hex"], "de": round(d[i], 1)}
    return round(total / max(wsum, 1e-6), 1), worst


def compare(render, concept, colours=True):
    """Numbers and a picture: the concept scaled to the render's width, bottoms aligned.
    render, concept: RGBA. Returns (numbers, picture)."""
    r = _bbox_crop(render)
    c = _bbox_crop(concept)
    s = r.width / c.width
    c = c.resize((r.width, max(1, round(c.height * s))), Image.LANCZOS)
    H = max(r.height, c.height)

    def placed(im):
        canvas = Image.new("RGBA", (r.width, H))
        canvas.paste(im, (0, H - im.height))
        return canvas
    rp, cp = placed(r), placed(c)
    rm, cm = np.asarray(rp.getchannel("A")) > 127, np.asarray(cp.getchannel("A")) > 127
    overlap = float((rm & cm).sum() / max((rm | cm).sum(), 1))
    taller = c.height / r.height - 1
    nums = {"overlap": round(overlap, 3), "concept_taller": round(taller, 3)}
    rc = cc = []
    if colours:
        rc, cc = clusters(r), clusters(c)
        de, missing = _match(cc, rc)                        # the concept's colours, found in the render?
        _, extra = _match(rc, cc)                           # and the render's, in the concept?
        nums["colour_de"] = de
        nums["missing"] = missing
        nums["extra"] = extra
    # the picture: concept | render | outlines (concept cyan, render yellow), same scale
    k = max(1.0, min(3.0, 420 / H))
    size = (round(r.width * k), round(H * k))
    p1, p2 = _on_ground(cp, size), _on_ground(rp, size)
    dark = Image.eval(p2, lambda v: int(v * 0.45))
    over = np.asarray(dark).copy()
    cmk = np.asarray(cp.getchannel("A").resize(size)) > 127
    rmk = np.asarray(rp.getchannel("A").resize(size)) > 127
    over[_outline(rmk)] = (240, 210, 60)
    over[_outline(cmk)] = (60, 220, 240)
    panels = [p1, p2, Image.fromarray(over)]
    head, strip = 26, 28 if colours else 0
    pic = Image.new("RGB", (3 * size[0] + 40, size[1] + head + strip + 10), (24, 24, 24))
    d = ImageDraw.Draw(pic)
    font = _font(15)
    for i, (p, label) in enumerate(zip(panels, ("concept", "render", "outlines: concept cyan, render yellow"))):
        x = 10 + i * (size[0] + 10)
        d.text((x, 5), label, fill=(230, 220, 200), font=font)
        pic.paste(p, (x, head))
        if colours and i < 2:
            pic.paste(_swatches(cc if i == 0 else rc, size[0]), (x, head + size[1] + 6))
    return nums, pic


COLOUR_FLAG = 15        # dE (lightness at half weight) from which a colour is called missing or extra


def describe(nums):
    """One line for the terminal and verify.md."""
    parts = [f"silhouette overlap {nums['overlap'] * 100:.0f}%"]
    t = nums["concept_taller"]
    if abs(t) >= 0.08:
        parts.append(f"the concept is {abs(t) * 100:.0f}% {'taller' if t > 0 else 'lower'} at the same width")
    else:
        parts.append("same height at the same width")
    if "colour_de" in nums:
        tail = ""
        for key, what, where in (("missing", "missing", "the concept"), ("extra", "extra", "the render")):
            w = nums.get(key)
            if w and w["de"] >= COLOUR_FLAG:
                other = "render" if key == "missing" else "concept"
                tail += (f"; {what} {w['hex']} ({w['share'] * 100:.0f}% of {where}): nearest in the {other} "
                         f"{w['nearest']}, dE {w['de']:.0f}")
        parts.append(f"colours dE {nums['colour_de']:.0f}{tail}")
    return "; ".join(parts)


def look_reference(spec, spec_dir, render_rgba, out_png, colours=True, model=None):
    """Compare a render with the spec's concept; write the picture and return the printed lines,
    or None when the spec has no concept image."""
    image, features = reference_of(spec)
    if not image:
        return None
    concept = load_cut(spec_dir, image, model)
    if concept is None:
        return [f"reference: {image} not found next to the spec"]
    nums, pic = compare(render_rgba, concept, colours)
    Path(out_png).parent.mkdir(parents=True, exist_ok=True)
    pic.save(out_png)
    Path(out_png).with_suffix(".json").write_text(json.dumps(nums, indent=1), encoding="utf-8")
    lines = [f"reference: {describe(nums)}"]
    if features:
        lines.append("  keep: " + " | ".join(str(f) for f in features))
    lines.append(f"  picture: {Path(out_png).as_posix()}")
    return lines

