#!/usr/bin/env python3
"""
spritesheet.py - pack rendered frames into Factorio sprite sheets, the way Wube's
spritesheeter.py does (FFF-146): sheets + one Lua metadata file per sheet + previews.

    python tools/spritesheet.py RENDER_DIR --out MOD/graphics/entity/NAME \
        --mod-path __my-mod__/graphics/entity/NAME

RENDER_DIR is the folder written by `blender/factorio_rig.py render` (it holds manifest.json).

For every layer in the manifest this:
  * downsamples supersampled frames (premultiplied-alpha Lanczos)
  * processes it by pass type:
      main        local contrast, contrast masks (Multiply into crevices, Screen onto rims, at
                  2-4 px) and a Screen highlight pass: stand-ins for Wube's Photoshop paint-over
                  (FFF-146). An optional 1 px unsharp mask is off by default.
      shadow      pure black, alpha levelled to ~1 inside (engine applies shadow opacity)
      glow        RGB on black, no alpha (drawn additively)
      mask        greyscale + alpha (apply_runtime_tint)
      integration black + soft alpha ground patch
      frozen      processed like main, cut by its coverage pass: the Space Age frozen_patch
  A remnants render (manifest "remnants", blender/wreck.py) packs into one sheet, NAME.png, with
  its shadow baked in as vanilla corpses have it, and NAME-graphics.lua returns its animation.
  * trims all frames to one common, even-sized bounding box
  * lays frames out in rows (line_length) and splits into several files above 8192 px
    (filenames + lines_per_file, exactly like the foundry's sheets)
  * writes NAME-LAYER.png and NAME-LAYER.lua (the format util.sprite_load reads)
Then it writes NAME-graphics.lua (ready-to-use graphics_set), NAME-icon.png, a style report
against vanilla's measured ranges, and preview.gif + preview.html in the preview folder.
"""
import argparse
import base64
import io
import json
import math
import os
import re
import sys
from glob import glob

import numpy as np
from PIL import Image

MAX_FILE_PX = 8192          # engine limit per input file (AnimationParameters docs)
MAX_FRAME_PX = 4096         # engine limit per frame
DIR_NAMES = ["north", "east", "south", "west"]

# Vanilla ranges measured from opaque pixels of base/space-age building sprites (STYLE_GUIDE §5)
VANILLA_RANGES = {
    "value p05": (0.00, 0.09),
    "value mean": (0.15, 0.40),
    "value p95": (0.44, 0.85),
    "chroma mean": (5.0, 14.0),
}


# Remnants of 32 vanilla production buildings (oil refinery, chemical plant, assemblers, foundry,
# cryogenic plant...), p10-p90. "semi share": visible pixels that are partly transparent, the
# baked shadow and blast mark around the heap.
REMNANTS_RANGES = {
    "value p05": (0.02, 0.08),
    "value mean": (0.25, 0.34),
    "value p95": (0.57, 0.72),
    "chroma mean": (4.8, 13.3),
    "semi share": (0.35, 0.61),
}
# Vanilla bakes a corpse's shadow in as black. Median opacity east of the heap: oil refinery
# 0.35, foundry 0.28, chemical plant 0.24, storage tank 0.50, cryogenic plant 0.55.
REMNANT_SHADOW = 0.38


# ---------------------------------------------------------------------------------------------
# image helpers (float32, straight alpha, HxWx4)
# ---------------------------------------------------------------------------------------------
def gaussian(img, sigma):
    """Separable gaussian blur on an HxW or HxWxC float array (edge-clamped)."""
    if sigma <= 0:
        return img
    r = max(1, int(math.ceil(3 * sigma)))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    out = img
    for axis in (0, 1):
        pad = [(0, 0)] * out.ndim
        pad[axis] = (r, r)
        p = np.pad(out, pad, mode="edge")
        acc = np.zeros_like(out)
        n = out.shape[axis]
        for i, w in enumerate(k):
            sl = [slice(None)] * out.ndim
            sl[axis] = slice(i, i + n)
            acc += w * p[tuple(sl)]
        out = acc
    return out


def load_frame(path, ss, rgb_only=False):
    im = Image.open(path)
    if rgb_only:
        arr = np.asarray(im.convert("RGB")).astype(np.float32) / 255.0
        arr = np.dstack([arr, np.ones(arr.shape[:2], np.float32)])
    else:
        arr = np.asarray(im.convert("RGBA")).astype(np.float32) / 255.0
    if ss > 1:
        arr = downsample(arr, ss)
    return arr


def downsample(arr, ss):
    h, w = arr.shape[:2]
    a = arr[..., 3:4]
    pm = np.concatenate([arr[..., :3] * a, a], axis=2)          # premultiply
    chans = []
    for c in range(4):
        ch = Image.fromarray(pm[..., c], mode="F").resize((w // ss, h // ss), Image.LANCZOS)
        chans.append(np.asarray(ch))
    pm = np.stack(chans, axis=2)
    a = np.clip(pm[..., 3:4], 0, 1)
    rgb = np.clip(pm[..., :3], 0, None) / np.maximum(a, 1e-6)
    rgb = np.where(a > 1e-6, np.clip(rgb, 0, 1), 0)
    return np.concatenate([rgb, a], axis=2).astype(np.float32)


def bleed(arr, sigma=2.0):
    """Fill fully transparent pixels with nearby colours so sharpening doesn't pull dark halos."""
    a = arr[..., 3:4]
    pm = gaussian(arr[..., :3] * a, sigma)
    ab = gaussian(a, sigma)
    fill = pm / np.maximum(ab, 1e-6)
    rgb = np.where(a > 0.02, arr[..., :3], fill)
    return np.concatenate([np.clip(rgb, 0, 1), a], axis=2)


def soften(arr, sigma):
    """Filter premultiplied colour and coverage together, then restore straight alpha."""
    a = arr[..., 3:4]
    blurred = gaussian(np.concatenate([arr[..., :3] * a, a], axis=2), sigma)
    blurred[..., :3] /= np.maximum(blurred[..., 3:4], 1e-6)
    return blurred


def damp_texture(arr, amount):
    """Reduce low-contrast grain while preserving coverage and strong reflections."""
    if not 0 <= amount <= 1:
        raise ValueError("texture_damping must be between 0 and 1")
    if not amount:
        return arr
    residual = soften(arr, .8)[..., :3] - arr[..., :3]
    strength = np.max(np.abs(residual), axis=2, keepdims=True)
    weight = np.clip((.25 - strength) / .15, 0, 1) * amount
    return np.dstack((arr[..., :3] + residual * weight, arr[..., 3]))


def split_vapor(frame, strength):
    """Move a cool fraction of straight RGB to an additive, coverage-weighted sheet."""
    if not 0 <= strength <= 1:
        raise ValueError("vapor_glow must be in [0,1]")
    scatter = frame[..., :3] * np.array([.69, .87, 1.], np.float32) * strength
    body = frame.copy()
    body[..., :3] -= scatter
    glow = np.ones_like(frame)
    glow[..., :3] = scatter * frame[..., 3:4]
    return body, glow


def sharpen(arr, amount, clarity):
    if amount <= 0 and clarity <= 0:
        return arr
    arr = bleed(arr)
    rgb = arr[..., :3]
    if amount > 0:
        rgb = rgb + amount * (rgb - gaussian(rgb, 0.8))
    if clarity > 0:
        lum = (rgb * [0.2126, 0.7152, 0.0722]).sum(2, keepdims=True)
        rgb = rgb + clarity * (lum - gaussian(lum, 6.0))
    return np.concatenate([np.clip(rgb, 0, 1), arr[..., 3:4]], axis=2)


def contrast(arr, cavity, edges, sigma=3.0, gain=8.0):
    """The paint-over's contrast masks (FFF-146): a Multiply copy and a Screen copy of the image,
    each revealed through a mask. Wube's artists paint those masks by hand to deepen crevices and
    pick out rims; here they come from the image at 2-4 px scale. Pixels darker than their
    surroundings (gaps, undersides, the dark side of a part) get the Multiply copy, pixels lighter
    than their surroundings (rims, ridges, lit edges) get the Screen copy. Unlike a small-radius
    unsharp mask this adds structure at the scale of parts, not 1 px outlines."""
    if cavity <= 0 and edges <= 0:
        return arr
    arr = bleed(arr)
    rgb = arr[..., :3]
    lum = (rgb * [0.2126, 0.7152, 0.0722]).sum(2)
    d = gaussian(lum, 1.0) - gaussian(lum, sigma)      # band-pass: parts, not pixels
    dark = (np.clip(-d * gain, 0, 1) * cavity)[..., None]
    lit = (np.clip(d * gain, 0, 1) * edges)[..., None]
    rgb = rgb + dark * (rgb * rgb - rgb) + lit * ((1 - (1 - rgb) ** 2) - rgb)
    return np.concatenate([np.clip(rgb, 0, 1), arr[..., 3:4]], axis=2)


def highlights(arr, amount, lo=0.45, hi=0.85, sigma=2.0):
    """Screen pass through a highlight mask, like the paint-over's Screen layer (FFF-146): pixels
    that are bright AND brighter than their surroundings (edges, rims, sunlit tops) are screened
    with themselves, so they reach the near-white of vanilla highlights. Flat areas, darks and
    midtones stay as rendered."""
    if amount <= 0:
        return arr
    rgb = arr[..., :3]
    lum = (rgb * [0.2126, 0.7152, 0.0722]).sum(2)
    t = np.clip((lum - lo) / (hi - lo), 0, 1)
    bright = t * t * (3 - 2 * t)
    peak = np.clip((lum - gaussian(lum, sigma)) * 8.0 + 0.35, 0, 1)
    m = (amount * bright * peak)[..., None]
    screen = 1 - (1 - rgb) * (1 - rgb)
    return np.concatenate([np.clip(rgb + m * (screen - rgb), 0, 1), arr[..., 3:4]], axis=2)


# ---------------------------------------------------------------------------------------------
# form masks: the paint-over masks from the model's passes (blender/factorio_rig.py FormPasses)
# ---------------------------------------------------------------------------------------------
SEAM_DEPTH_M = 0.03         # across an object boundary, a part this much nearer stands in front
AO_OPEN, AO_SHUT = 0.92, 0.35   # AO pass: open surface, fully occluded crevice
# the clay image: sky share of the light, and how dark a full crevice and a seam go
CLAY_AMBIENT, CLAY_AO, CLAY_SEAM = 0.3, 0.8, 0.6
MASK_NAMES = ("seam", "occluded", "clay", "coverage")


def load_passes(folder, i, meta):
    """Frame i's form passes at render size: world normals, AO (1 = open), height in metres and
    the object number (0 = nothing)."""
    def read(name):
        return Image.open(os.path.join(folder, f"{i:04d}_{name}.png"))
    ids = np.asarray(read("id"), np.int32)
    n = np.asarray(read("normal").convert("RGB"), np.float32) / 255.0 * 2.0 - 1.0
    return {"normal": n * (ids > 0)[..., None], "id": ids,
            "axes": np.asarray(meta["camera_axes"], np.float32),     # right, up, back in world space
            "ao": np.asarray(read("ao").convert("L"), np.float32) / 255.0,
            "height": np.asarray(read("height"), np.float32) / 65535.0 * float(meta["height_m"]),
            "sun": np.asarray(meta["sun"], np.float32)}


def _box(x, ss):
    """Mean over ss x ss blocks: a render-size mask at sprite size."""
    if ss <= 1:
        return x
    h, w = x.shape[0] // ss * ss, x.shape[1] // ss * ss
    return x[:h, :w].reshape(h // ss, ss, w // ss, ss).mean(axis=(1, 3))


def form_masks(p, ss, px_per_m):
    """_form_masks() over the part of the canvas the model covers (a moving part covers little),
    returned at full sprite size."""
    on = p["id"] > 0
    H, W = on.shape
    out_shape = (H // ss, W // ss)
    rows, cols = np.nonzero(on.any(axis=1))[0], np.nonzero(on.any(axis=0))[0]
    if not len(rows):
        return {k: np.zeros(out_shape, np.float32) for k in MASK_NAMES}
    m = 4 * ss
    y0, x0 = max(0, (rows[0] - m) // ss * ss), max(0, (cols[0] - m) // ss * ss)
    y1, x1 = min(H // ss * ss, -(-(rows[-1] + 1 + m) // ss) * ss), min(W // ss * ss, -(-(cols[-1] + 1 + m) // ss) * ss)
    sub = {k: v[y0:y1, x0:x1] if isinstance(v, np.ndarray) and v.shape[:2] == (H, W) else v for k, v in p.items()}
    out = {}
    for k, v in _form_masks(sub, ss, px_per_m).items():
        out[k] = np.zeros(out_shape, np.float32)
        out[k][y0 // ss:y1 // ss, x0 // ss:x1 // ss] = v
    return out


def _form_masks(p, ss, px_per_m):
    """Masks that follow form, from the passes at render size, returned at sprite size (0-1):

    seam     the part behind an object boundary, within a sprite pixel of the part in front
    occluded the AO pass, open surface 0 to crevice 1
    clay     the model in clay: lit by the sun and the sky, darkened by both: no paint, rust
             or grain, so its local contrast is the form's alone
    coverage the share of each sprite pixel the model covers"""
    n, ids, h = p["normal"], p["id"], p["height"]
    on = ids > 0
    # Distance along the view, from the height and the pixel's place on screen (orthographic):
    # world z = x right_z + s up_z + depth forward_z. Only differences between neighbours count.
    right, up, back = p["axes"]
    rows, cols = np.indices(ids.shape, dtype=np.float32)
    depth = (h - cols / px_per_m * right[2] + rows / px_per_m * up[2]) / -back[2]
    near = [(0, 1), (0, -1), (1, 0), (-1, 0)]
    seam = np.zeros(ids.shape, np.float32)
    for dy, dx in near:          # one surface changes depth by about a pixel per pixel: past that
        oid = np.roll(ids, (-dy, -dx), axis=(0, 1))
        jump = depth - np.roll(depth, (-dy, -dx), axis=(0, 1)) - 1.5 / px_per_m
        step = np.clip(jump / SEAM_DEPTH_M, 0, 1)
        seam = np.maximum(seam, np.where(on & (oid > 0) & (oid != ids), step * step * (3 - 2 * step), 0.0))
    edge = seam
    for k in range(1, max(1, int(ss))):              # widen to a sprite pixel, inside the part behind
        grown = np.zeros_like(seam)
        for dy, dx in near:
            same = np.roll(ids, (dy, dx), axis=(0, 1)) == ids
            grown = np.maximum(grown, np.where(same, np.roll(edge, (dy, dx), axis=(0, 1)), 0.0))
        edge = grown
        seam = np.maximum(seam, grown * (1.0 - k / ss))
    occluded = np.clip((AO_OPEN - p["ao"]) / (AO_OPEN - AO_SHUT), 0, 1) * on
    sky = 0.5 + 0.5 * n[..., 2]
    sun = np.clip(n @ p["sun"], 0, 1)
    clay = (CLAY_AMBIENT * sky + (1 - CLAY_AMBIENT) * sun) * (1 - CLAY_AO * occluded) * (1 - CLAY_SEAM * seam)
    return {"seam": _box(seam, ss), "occluded": _box(occluded, ss), "clay": _box(clay * on, ss),
            "coverage": _box(on.astype(np.float32), ss)}


def layer_masks(rdir, manifest, layer, direction, args):
    """frame index -> form_masks() for one layer and direction, or None when the contrast passes
    read the image: `--masks image`, or a render without form passes (hand-made scenes with their
    own compositor, renders before 2026-12-19)."""
    mode = getattr(args, "masks", "auto")
    meta, folder = manifest.get("form_passes"), layer.get("passes_path")
    if mode == "image" or layer["pass"] != "main":
        return None
    if not (meta and folder):
        if mode == "passes":
            raise SystemExit(f"layer {layer['name']}: the render has no form passes "
                             "(render it again, or pack with --masks image)")
        return None
    path = os.path.join(rdir, folder, str(direction))
    ss = int(manifest["supersample"])
    px_per_m = float(manifest.get("px_per_tile", 64)) * ss
    return lambda i: form_masks(load_passes(path, i, meta), ss, px_per_m)


def _clay_band(masks, s1, s2):
    """Band-pass of the clay image between s1 and s2 px (0 = unblurred), blurred within the
    silhouette only."""
    cov = masks["coverage"]

    def blur(x, s):
        return (gaussian(x, s) / np.maximum(gaussian(cov, s), 1e-4)) if s > 0 else x / np.maximum(cov, 1e-4)
    return blur(masks["clay"], s1) - blur(masks["clay"], s2)


def form_contrast(arr, masks, cavity, edges, radius=3.0):
    """contrast() with the clay image's band-pass for masks: Multiply where the form is darker
    than its surroundings (crevices, seams, shaded sides), Screen where it is lighter (sunlit
    edges). A dark rust patch or a speck of grain is not a crevice here."""
    if cavity <= 0 and edges <= 0:
        return arr
    rgb = arr[..., :3]
    d = _clay_band(masks, 1.0, radius)
    dark, lit = (np.clip(-d * 8.0, 0, 1) * cavity)[..., None], (np.clip(d * 8.0, 0, 1) * edges)[..., None]
    rgb = rgb + dark * (rgb * rgb - rgb) + lit * ((1 - (1 - rgb) ** 2) - rgb)
    return np.concatenate([np.clip(rgb, 0, 1), arr[..., 3:4]], axis=2)


def form_highlights(arr, masks, amount, lo=0.45, hi=0.85):
    """highlights() with the local-peak test taken from the clay image: bright pixels where the
    form is lighter than around it get the full Screen, bright flat paint a third of it."""
    if amount <= 0:
        return arr
    rgb = arr[..., :3]
    lum = (rgb * [0.2126, 0.7152, 0.0722]).sum(2)
    t = np.clip((lum - lo) / (hi - lo), 0, 1)
    peak = np.clip(_clay_band(masks, 0.0, 2.0) * 8.0 + 0.35, 0, 1)
    m = (amount * t * t * (3 - 2 * t) * peak)[..., None]
    screen = 1 - (1 - rgb) * (1 - rgb)
    return np.concatenate([np.clip(rgb + m * (screen - rgb), 0, 1), arr[..., 3:4]], axis=2)


def process(arr, kind, args, masks=None):
    """masks: form_masks() of this frame; main layers then take their contrast from form."""
    if kind != "glow":                       # drop denoiser speckle (alpha 1/255) everywhere
        arr = arr.copy()
        arr[..., 3] = np.where(arr[..., 3] < 2 / 255, 0, arr[..., 3])
    if kind == "main":
        arr = damp_texture(arr, getattr(args, "texture_damping", 0))
        arr = sharpen(arr, args.sharpen, args.clarity)
        if masks is not None:
            arr = form_contrast(arr, masks, getattr(args, "cavity", 0.0), getattr(args, "edges", 0.0),
                                getattr(args, "contrast_radius", 3.0))
            return form_highlights(arr, masks, getattr(args, "highlights", 0.0))
        arr = contrast(arr, getattr(args, "cavity", 0.0), getattr(args, "edges", 0.0),
                       getattr(args, "contrast_radius", 3.0))
        return highlights(arr, getattr(args, "highlights", 0.0))
    if kind == "shadow":
        lo, hi = args.shadow_levels
        a = np.clip((arr[..., 3] - lo) / (hi - lo), 0, 1)
        return np.dstack([np.zeros(a.shape + (3,), np.float32), a])
    if kind == "integration":
        lo, hi = args.ao_levels
        a = np.clip((arr[..., 3] - lo) / (hi - lo), 0, 1) * args.integration_gain
        return np.dstack([np.zeros(a.shape + (3,), np.float32), a])
    if kind == "glow":
        rgb = arr[..., :3]
        return np.dstack([rgb, np.ones(rgb.shape[:2], np.float32)])
    if kind == "mask":
        arr = sharpen(arr, args.sharpen, 0.0)
        lum = (arr[..., :3] * [0.2126, 0.7152, 0.0722]).sum(2)
        lum = np.where(arr[..., 3] > 0, lum, 0)
        return np.dstack([lum, lum, lum, arr[..., 3] * args.mask_opacity])
    raise ValueError(kind)


def frozen_patch(look, cover, args, srgb=False):
    """The frozen model, finished like a main layer, kept only where the cover pass says it is
    frozen. Everywhere else the normal sprite shows through, as in vanilla frozen patches."""
    arr = process(look, "main", args)
    c = cover[..., 0]
    if srgb:                     # the rig could not write the cover raw: undo the display curve
        c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    arr[..., 3] = arr[..., 3] * np.clip(c, 0, 1)
    arr[..., 3] = np.where(arr[..., 3] < 2 / 255, 0, arr[..., 3])
    return arr


def merge_contact_ao(body, ao, args):
    """Body over a black, levelled contact-AO fringe (the soft dark skirt vanilla sprites have).
    The raw catcher alpha has a faint tail of sky occlusion across the whole ground; the
    levels cut it off so the fringe stays close to the base."""
    lo, hi = args.ao_levels
    ao_a = np.clip((ao[..., 3] - lo) / (hi - lo), 0, 1)[..., None] * args.ao_strength
    ba = body[..., 3:4]
    out_a = ba + ao_a * (1 - ba)
    rgb = body[..., :3] * ba / np.maximum(out_a, 1e-6)
    return np.concatenate([rgb, out_a], axis=2).astype(np.float32)


def bake_shadow(body, shadow, opacity=REMNANT_SHADOW):
    """A corpse sprite: the body over its shadow in one RGBA image. Vanilla remnants have no
    shadow layer; their shadow is black inside the sprite, partly transparent."""
    sa = shadow[..., 3:4] * opacity
    ba = body[..., 3:4]
    out_a = ba + sa * (1 - ba)
    rgb = body[..., :3] * ba / np.maximum(out_a, 1e-6)
    return np.concatenate([rgb, out_a], axis=2).astype(np.float32)


def near_heap(sprite, reach_px=160, step=8):
    """Clear alpha farther than about reach_px from the solid heap (2.5 tiles at 64 px: halo
    plus baked shadow). Single faint specks of shadow or contact AO at the canvas corners would
    otherwise stretch the trimmed sprite to the whole canvas."""
    core = (sprite[..., 3] > 0.5).astype(np.float32)
    if not core.any():
        return sprite
    h, w = core.shape
    small = np.asarray(Image.fromarray(core).resize((max(1, w // step), max(1, h // step)), Image.BILINEAR))
    # a blurred edge falls to 1% about 2.33 sigma out: that distance is the reach
    near = gaussian(small, reach_px / step / 2.33) > 0.01
    near = np.asarray(Image.fromarray(near.astype(np.float32)).resize((w, h), Image.BILINEAR)) > 0.5
    out = sprite.copy()
    out[..., 3] = np.where(near, out[..., 3], 0.0)
    return out


def remnants_report(arr):
    """style_report plus the share of visible pixels that are partly transparent."""
    rep = style_report(arr)
    vis = arr[..., 3] > 0.02
    if rep and vis.any():
        rep["semi share"] = float((vis & (arr[..., 3] < 0.95)).sum() / vis.sum())
    return rep


def remnants_lua(name, mod_path):
    return "\n".join([
        f"-- Generated by factorio-art-style/tools/spritesheet.py for '{name}'. Re-run the packer instead of editing.",
        "-- The corpse of a destroyed building: one still sprite with its shadow baked in, like vanilla's",
        "-- *-remnants. Usage: corpse.animation = require(\"__your-mod__/path/to/this-file\").animation",
        "",
        f'local path = "{mod_path.rstrip("/")}/"',
        "",
        "return",
        "{",
        f'  animation = util.sprite_load(path .. "{name}", {{ scale = 0.5, direction_count = 1 }}),',
        "}",
    ]) + "\n"


def pack_remnants(manifest, rdir, out_dir, prev_dir, name, mod_path, args):
    """Body and shadow of a remnants render -> NAME.png/.lua, NAME-graphics.lua, preview."""
    ss = int(manifest["supersample"])
    center = (manifest["center_px"][0] / ss, manifest["center_px"][1] / ss)
    body = shadow = None
    for layer in manifest["layers"]:
        files = sorted(glob(os.path.join(rdir, layer["path"], "0", "*.png")))
        if not files:
            raise SystemExit(f"no frames for layer {layer['name']}")
        f = load_frame(files[0], ss)
        if layer["pass"] == "main":
            if layer.get("ao_path") and args.ao_strength > 0:
                ao = sorted(glob(os.path.join(rdir, layer["ao_path"], "0", "*.png")))
                f = merge_contact_ao(f, load_frame(ao[0], ss), args)
            body = process(f, "main", args)
        elif layer["pass"] == "shadow":
            shadow = process(f, "shadow", args)
    if body is None:
        raise SystemExit("remnants: no main layer to pack")
    sprite = near_heap(bake_shadow(body, shadow) if shadow is not None else body)
    meta = write_sheet([sprite], "main", os.path.join(out_dir, name), center)
    if meta is None:
        raise SystemExit("remnants: nothing visible")
    err = validate_sheet(out_dir, meta, 1)
    if err:
        raise SystemExit(f"{name}: invalid sheet - {err}")
    with open(os.path.join(out_dir, f"{name}-graphics.lua"), "w", newline="\n") as f:
        f.write(remnants_lua(name, mod_path))
    print(f"  {name} [remnants] {meta['width']}x{meta['height']}  shift=util.by_pixel({meta['shift_hr'][0] / 2:.1f}, "
          f"{meta['shift_hr'][1] / 2:.1f})  -> {', '.join(meta['files'])}")
    if meta["touches_border"]:
        print("  ! remnants: sprite touches the render border - raise remnants.height or spread")
    rep = remnants_report(sprite)
    if rep:
        print("\n  remnants check vs vanilla remnants (opaque pixels; semi share of all visible):")
        for k, (lo, hi) in REMNANTS_RANGES.items():
            v = rep[k]
            verdict = "ok" if lo <= v <= hi else ("LOW" if v < lo else "HIGH")
            print(f"    {k:16s} {v:6.3f}   vanilla {lo:.2f}-{hi:.2f}   {verdict}")
    heap = manifest.get("remnants") or {}
    if heap:
        print(f"  heap: {heap.get('pieces')} pieces, {heap.get('stumps')} stumps, {heap.get('rubble')} chips, "
              f"{heap.get('height')} m high, {heap.get('strays')} strays dropped")
    H, W = sprite.shape[:2]
    day = composite({"s": [sprite]}, ["s"], {"s": "main"}, 0, (H, W))
    draw_square(day, center, manifest["tiles"])
    path = os.path.join(prev_dir, f"{name}.png")
    Image.fromarray((np.clip(day, 0, 1) * 255 + 0.5).astype(np.uint8), "RGB").save(path)
    with open(os.path.join(prev_dir, f"{name}.json"), "w") as f:
        json.dump({"report": {k: (round(v, 4) if isinstance(v, float) else v) for k, v in rep.items()},
                   "heap": heap, "sheet": {k: meta[k] for k in ("width", "height", "shift_hr")}}, f, indent=2)
    print(f"  preview: {path}")
    return meta, rep


def visible(arr, kind):
    if kind == "glow":
        return arr[..., :3].max(2) > 2 / 255
    return arr[..., 3] > 1 / 255


def to_image(arr, kind):
    u8 = (np.clip(arr, 0, 1) * 255 + 0.5).astype(np.uint8)
    if kind == "glow":
        return Image.fromarray(u8[..., :3], "RGB")
    if kind in ("shadow", "integration", "mask"):
        return Image.fromarray(np.dstack([u8[..., 0], u8[..., 3]]), "LA")
    return Image.fromarray(u8, "RGBA")


# ---------------------------------------------------------------------------------------------
# sheet layout + Lua metadata (identical format to vanilla's *.lua next to the PNGs)
# ---------------------------------------------------------------------------------------------
def choose_line_length(n, fw, prefer=None, max_px=MAX_FILE_PX):
    max_cols = max(1, max_px // fw)
    if prefer and prefer <= max_cols:
        return prefer
    L = max(1, math.ceil(math.sqrt(n)))
    while L < min(n, max_cols) and n % L:
        L += 1
    return max(1, min(L, max_cols, n))


def lua_metadata(w, h, shift, line_length, filenames=None, lines_per_file=None):
    s = "return\n{\n"
    s += f"  width = {w},\n  height = {h},\n"
    s += f"  shift = util.by_pixel( {shift[0]:.1f}, {shift[1]:.1f}),\n"
    s += f"  line_length = {line_length},\n"
    if filenames:
        s += "  filenames = {\n" + "".join(f'    "{f}",\n' for f in filenames) + "  },\n"
        s += f"  lines_per_file = {lines_per_file},\n"
    s += "}\n"
    return s


def even_bbox(mask_any, W, H):
    ys, xs = np.where(mask_any)
    x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    if (x1 - x0) % 2:
        x1 = x1 + 1 if x1 < W else x1
        x0 = x0 - 1 if (x1 - x0) % 2 else x0
    if (y1 - y0) % 2:
        y1 = y1 + 1 if y1 < H else y1
        y0 = y0 - 1 if (y1 - y0) % 2 else y0
    return int(x0), int(y0), int(x1), int(y1)


def write_sheet(frames, kind, out_base, center, prefer_line=None):
    """frames: list of HxWx4 arrays (already processed). Returns metadata dict."""
    H, W = frames[0].shape[:2]
    vis = np.zeros((H, W), bool)
    for f in frames:
        vis |= visible(f, kind)
    if not vis.any():
        return None
    x0, y0, x1, y1 = even_bbox(vis, W, H)
    touches = x0 <= 0 or y0 <= 0 or x1 >= W or y1 >= H
    fw, fh = x1 - x0, y1 - y0
    if fw > MAX_FRAME_PX or fh > MAX_FRAME_PX:
        raise SystemExit(f"{out_base}: frame {fw}x{fh} exceeds the {MAX_FRAME_PX}px engine limit")
    n = len(frames)
    L = choose_line_length(n, fw, prefer_line)
    rows = math.ceil(n / L)
    lpf = max(1, MAX_FILE_PX // fh)
    n_files = math.ceil(rows / lpf)
    mode = {"glow": "RGB", "main": "RGBA", "frozen": "RGBA"}.get(kind, "LA")
    filenames = []
    for fi in range(n_files):
        r0, r1 = fi * lpf, min(rows, (fi + 1) * lpf)
        cols = L if rows > 1 else n
        sheet = Image.new(mode, (cols * fw, (r1 - r0) * fh))
        for idx in range(r0 * L, min(n, r1 * L)):
            r, c = divmod(idx, L)
            tile = to_image(frames[idx][y0:y1, x0:x1], kind)
            sheet.paste(tile, (c * fw, (r - r0) * fh))
        name = out_base + (f"-{fi + 1}.png" if n_files > 1 else ".png")
        sheet.save(name, optimize=True)
        filenames.append(os.path.basename(name)[len(os.path.basename(out_base)):])
    shift_hr = ((x0 + fw / 2) - center[0], (y0 + fh / 2) - center[1])
    shift = (shift_hr[0] / 2, shift_hr[1] / 2)              # util.by_pixel works in 32 px/tile units
    meta = lua_metadata(fw, fh, shift, L, filenames if n_files > 1 else None, lpf if n_files > 1 else None)
    with open(out_base + ".lua", "w", newline="\n") as fh_:
        fh_.write(meta)
    return {"width": fw, "height": fh, "shift_hr": shift_hr, "line_length": L, "frames": n,
            "files": [os.path.basename(out_base) + f for f in filenames], "lines_per_file": lpf if n_files > 1 else None,
            "touches_border": touches, "bbox": [x0, y0, x1, y1]}


def write_placeholder(out_base, kind, n):
    """2x2 transparent (or black, for glow) frames so every direction stays defined."""
    blank = np.zeros((2, 2, 4), np.float32)
    if kind == "glow":
        blank[..., 3] = 1
    return write_sheet_raw([blank] * n, kind, out_base)


def write_sheet_raw(frames, kind, out_base):
    n = len(frames)
    L = choose_line_length(n, 2)
    rows = math.ceil(n / L)
    mode = {"glow": "RGB", "main": "RGBA", "frozen": "RGBA"}.get(kind, "LA")
    sheet = Image.new(mode, ((L if rows > 1 else n) * 2, rows * 2))
    sheet.save(out_base + ".png", optimize=True)
    with open(out_base + ".lua", "w", newline="\n") as f:
        f.write(lua_metadata(2, 2, (0.0, 0.0), L))
    return {"width": 2, "height": 2, "shift_hr": (0.0, 0.0), "line_length": L, "frames": n,
            "files": [os.path.basename(out_base) + ".png"], "lines_per_file": None, "touches_border": False,
            "bbox": [0, 0, 2, 2]}


def validate_sheet(out_dir, meta, frames):
    """Mimic the engine's check: every frame rectangle must lie inside its file, files <= 8192 px."""
    L, w, h = meta["line_length"], meta["width"], meta["height"]
    lpf = meta["lines_per_file"] or 10 ** 9
    sizes = [Image.open(os.path.join(out_dir, f)).size for f in meta["files"]]
    for fw, fh in sizes:
        if fw > MAX_FILE_PX or fh > MAX_FILE_PX:
            return f"file larger than {MAX_FILE_PX}px: {fw}x{fh}"
    for idx in range(frames):
        row, col = divmod(idx, L)
        fi, r = divmod(row, lpf)
        if fi >= len(sizes):
            return f"frame {idx} needs file #{fi + 1}, only {len(sizes)} written"
        fw, fh = sizes[fi]
        if (col + 1) * w > fw or (r + 1) * h > fh:
            return f"frame {idx} at ({col * w},{r * h}) {w}x{h} is outside {meta['files'][fi]} ({fw}x{fh})"
    return None


# ---------------------------------------------------------------------------------------------
# style report
# ---------------------------------------------------------------------------------------------
def lab(rgb):
    """sRGB in 0..1, shape (..., 3) -> CIELAB (D65), same shape."""
    c = np.where(rgb > 0.04045, ((rgb + 0.055) / 1.055) ** 2.4, rgb / 12.92)
    xyz = c @ np.array([[0.4124, 0.2126, 0.0193], [0.3576, 0.7152, 0.1192], [0.1805, 0.0722, 0.9505]])
    xyz = xyz / np.array([0.9505, 1.0, 1.089])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], axis=-1)


def chroma(rgb):
    """Perceptual colourfulness (CIELAB C*) of sRGB in 0..1. Unlike HSV saturation it stays near 0
    for near-black pixels, where a 1/255 difference between channels reads as 'saturated'."""
    c = lab(np.asarray(rgb, dtype=np.float64))
    return np.hypot(c[..., 1], c[..., 2])


def style_report(arr):
    vis = arr[..., 3] > 0.98
    if vis.sum() < 50:
        return {}
    rgb = arr[vis][:, :3]
    v = rgb.max(1)
    return {
        "value p05": float(np.percentile(v, 5)),
        "value mean": float(v.mean()),
        "value p95": float(np.percentile(v, 95)),
        "chroma mean": float(chroma(rgb).mean()),
        "rgb mean": [round(float(c), 3) for c in rgb.mean(0)],
    }


def save_gif(path, frames, duration_ms):
    """Write an animated GIF with one palette for every frame and no dithering.

    Unchanged pixels then stay byte-identical between frames, so the encoder stores only what moves
    (a per-frame palette re-dithers the whole picture every frame and makes the file ~5x larger).
    """
    step = max(1, len(frames) // 4)
    picks = frames[::step][:4]
    w, h = frames[0].size
    sample = Image.new("RGB", (w, h * len(picks)))
    for i, f in enumerate(picks):
        sample.paste(f.convert("RGB"), (0, i * h))
    palette = sample.quantize(colors=256, method=Image.Quantize.MEDIANCUT)
    q = [f.convert("RGB").quantize(palette=palette, dither=Image.Dither.NONE) for f in frames]
    q[0].save(path, save_all=True, append_images=q[1:], duration=duration_ms, loop=0, disposal=1)


# ---------------------------------------------------------------------------------------------
# compositing (GIF, icon) - mimics the game's draw order
# ---------------------------------------------------------------------------------------------
GROUND = np.array([0.36, 0.31, 0.23], np.float32)
TINT = np.array([0.95, 0.55, 0.10], np.float32)


def composite(layer_frames, order, kinds, frame, size, night=False):
    H, W = size
    out = np.ones((H, W, 3), np.float32) * GROUND
    shadow = np.zeros((H, W), np.float32)
    for name in order:
        if kinds[name] == "shadow":
            fr = layer_frames[name]
            shadow = np.maximum(shadow, fr[frame % len(fr)][..., 3])
    out *= 1 - 0.55 * shadow[..., None]
    for name in order:
        k = kinds[name]
        fr = layer_frames[name]
        f = fr[frame % len(fr)]
        if k == "main":
            out = out * (1 - f[..., 3:4]) + f[..., :3] * f[..., 3:4]
        elif k == "mask":
            a = f[..., 3:4] * 0.5
            out = out * (1 - a) + f[..., :3] * TINT * a
        elif k == "integration":
            out *= 1 - 0.6 * f[..., 3:4]
    if night:
        out *= 0.22
    for name in order:
        if kinds[name] == "glow":
            fr = layer_frames[name]
            out = out + fr[frame % len(fr)][..., :3]
    return np.clip(out, 0, 1)


def draw_square(img_arr, center, tiles, color=(1.0, 0.9, 0.2)):
    cx, cy = center
    hw, hh = tiles[0] * 32, tiles[1] * 32
    x0, x1, y0, y1 = int(cx - hw), int(cx + hw) - 1, int(cy - hh), int(cy + hh) - 1
    H, W = img_arr.shape[:2]
    for x in range(max(0, x0), min(W, x1 + 1)):
        for y in (y0, y1):
            if 0 <= y < H:
                img_arr[y, x] = img_arr[y, x] * 0.4 + np.array(color) * 0.6
    for y in range(max(0, y0), min(H, y1 + 1)):
        for x in (x0, x1):
            if 0 <= x < W:
                img_arr[y, x] = img_arr[y, x] * 0.4 + np.array(color) * 0.6


# ---------------------------------------------------------------------------------------------
# Lua graphics generator
# ---------------------------------------------------------------------------------------------
def lua_value(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    return json.dumps(v)


def gen_graphics_lua(name, mod_path, manifest, packed, kinds, total, speed, mode, ndir):
    flags = {l["name"]: l.get("flags") or {} for l in manifest["layers"]}
    lines = [
        f"-- Generated by factorio-art-style/tools/spritesheet.py for '{name}'. Re-run the packer instead of editing.",
        "-- Usage in a prototype:  graphics_set = require(\"__your-mod__/path/to/this-file\")",
        "-- (for non-crafting entities use .animation / .working_visualisations from the returned table)",
        "",
        f'local path = "{mod_path.rstrip("/")}/"',
        f"local loop_frames = {total}",
        f"local animation_speed = {speed}",
        "",
        "local function layer(file, extra)",
        "  extra.priority = extra.priority or \"high\"",
        "  extra.scale = 0.5",
        "  extra.animation_speed = extra.animation_speed or animation_speed",
        "  return util.sprite_load(path .. file, extra)",
        "end",
        "",
    ]

    def props(lname, file_frames):
        k = kinds[lname]
        f = flags[lname]
        p = {}
        if mode == "rotated":
            p["direction_count"] = ndir
            p["frame_count"] = file_frames
            if file_frames < total and total % file_frames == 0:
                p["repeat_count"] = total // file_frames
        elif file_frames == 1:
            p["repeat_count"] = total
        else:
            p["frame_count"] = file_frames
            if total % file_frames:
                print(f"  ! {lname}: {file_frames} frames does not divide the {total}-frame loop")
            elif total != file_frames:
                p["repeat_count"] = total // file_frames
        if k == "shadow":
            p["draw_as_shadow"] = True
        elif k == "glow":
            if f.get("draw_as_light"):
                p["draw_as_light"] = True
            else:
                p["draw_as_glow"] = True
            p["blend_mode"] = f.get("blend_mode", "additive")
        elif k == "mask" and not f.get("working_visualisation"):
            p["apply_runtime_tint"] = True      # in working_visualisations use apply_recipe_tint instead
        for key in ("tint", "blend_mode", "flags"):
            if key in f and key not in p and key != "flags":
                p[key] = f[key]
        return "{ " + ", ".join(f"{k_} = {lua_value(v)}" for k_, v in p.items()) + " }"

    def layer_order():
        # still main layers, still masks, animated main layers, animated masks, then the rest
        names = [l["name"] for l in manifest["layers"] if l["name"] in packed]
        fc = {n: packed[n]["frames_per_dir"] for n in names}
        key = lambda n: ({"main": 0, "mask": 1}.get(kinds[n], 3) + (2 if fc[n] > 1 and kinds[n] in ("main", "mask") else 0))
        return sorted(names, key=lambda n: (key(n), names.index(n)))

    order = layer_order()
    in_wv = [n for n in order if flags[n].get("working_visualisation")]
    in_anim = [n for n in order if n not in in_wv and kinds[n] not in ("integration", "frozen")]
    integ = [n for n in order if kinds[n] == "integration"]
    frozen = [n for n in order if kinds[n] == "frozen"]

    def file_for(lname, d):
        return f"{name}-{lname}" + (f"-{DIR_NAMES[d]}" if mode == "4way" else "")

    def anim_table(names, d, indent="  "):
        body = ",\n".join(f"{indent}  layer(\"{file_for(n, d)}\", {props(n, packed[n]['frames_per_dir'])})" for n in names)
        return f"{{\n{indent}layers =\n{indent}{{\n{body}\n{indent}}}\n{indent[:-2]}}}"

    lines.append("local graphics = {}")
    lines.append("")
    if mode == "4way":
        dirs = DIR_NAMES[:ndir]
        lines.append("graphics.animation =\n{")
        for d, dn in enumerate(dirs):
            lines.append(f"  {dn} = " + anim_table(in_anim, d, "    ") + ",")
        lines.append("}")
    else:
        lines.append("graphics.animation = " + anim_table(in_anim, 0, "  "))
    if in_wv:
        lines.append("")
        lines.append("graphics.working_visualisations =\n{")
        for n in in_wv:
            f = flags[n]
            extra = "".join(f"\n    {k} = {lua_value(v)}," for k, v in f.items()
                            if k in ("fadeout", "synced_fadeout", "constant_speed", "always_draw", "effect",
                                     "apply_recipe_tint", "apply_tint"))
            if mode == "4way":
                anims = "".join(f"\n    {dn}_animation = layer(\"{file_for(n, d)}\", {props(n, packed[n]['frames_per_dir'])}),"
                                for d, dn in enumerate(DIR_NAMES[:ndir]))
                lines.append(f"  {{{extra}{anims}\n  }},")
            else:
                lines.append(f"  {{{extra}\n    animation = layer(\"{file_for(n, 0)}\", "
                             f"{props(n, packed[n]['frames_per_dir'])}),\n  }},")
        lines.append("}")
    if integ:
        n = integ[0]
        lines.append("")
        lines.append(f"graphics.integration_patch = layer(\"{file_for(n, 0)}\", {{ }})")
    if frozen:
        # Space Age: drawn over the building while it is frozen; the animation restarts at the
        # frame the patch was rendered from
        n = frozen[0]
        lines.append("")
        if mode == "4way":
            lines.append("graphics.frozen_patch =\n{")
            for d, dn in enumerate(DIR_NAMES[:ndir]):
                lines.append(f"  {dn} = layer(\"{file_for(n, d)}\", {{ }}),")
            lines.append("}")
        else:
            lines.append(f"graphics.frozen_patch = layer(\"{file_for(n, 0)}\", {{ }})")
        lines.append("graphics.reset_animation_when_frozen = true")
    lines.append("")
    lines.append("return graphics")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------------------------
# HTML previewer (self-contained: sheets embedded as data URLs)
# ---------------------------------------------------------------------------------------------
def data_url(path):
    with open(path, "rb") as f:
        return "data:image/png;base64," + base64.b64encode(f.read()).decode()


def read_vanilla_meta(base):
    """Parse a vanilla sprite .lua (width/height/shift/line_length) for the reference view."""
    with open(base + ".lua") as f:
        t = f.read()
    num = lambda k: int(re.search(rf"{k}\s*=\s*(\d+)", t).group(1))
    sx, sy = map(float, re.search(r"by_pixel\(\s*([-\d.]+)\s*,\s*([-\d.]+)\s*\)", t).groups())
    return {"width": num("width"), "height": num("height"), "shift_hr": [sx * 2, sy * 2]}


def write_html(path, name, manifest, packed, kinds, out_dir, total, speed, mode, ndir, references):
    layers = []
    for layer in manifest["layers"]:
        lname = layer["name"]
        if lname not in packed:
            continue
        p = packed[lname]
        layers.append({
            "nightOnly": bool((layer.get("flags") or {}).get("draw_as_light")),
            "name": lname, "kind": kinds[lname], "frames": p["frames_per_dir"],
            "dirs": [{"w": m["width"], "h": m["height"], "shift": m["shift_hr"], "line": m["line_length"],
                      "lpf": m["lines_per_file"] or 999999,
                      "files": [data_url(os.path.join(out_dir, f)) for f in m["files"]]} for m in p["metas"]],
        })
    refs = []
    for r in references or []:
        try:
            m = read_vanilla_meta(r)
            kind = "shadow" if "shadow" in os.path.basename(r) else "main"
            refs.append({"kind": kind, "w": m["width"], "h": m["height"], "shift": m["shift_hr"],
                         "file": data_url(r + ".png"), "name": os.path.basename(r)})
        except Exception as e:
            print(f"  ! reference {r}: {e}")
    data = {"name": name, "tiles": manifest["tiles"], "total": total, "speed": speed, "mode": mode,
            "ndir": ndir, "layers": layers, "refs": refs}
    html = HTML_TEMPLATE.replace("/*DATA*/null", json.dumps(data)).replace("%NAME%", name)
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>%NAME% - Factorio sprite preview</title>
<style>
 body{margin:0;background:#1b1a18;color:#e6dccb;font:13px/1.4 system-ui,sans-serif;display:flex;height:100vh}
 #side{width:250px;padding:12px;background:#2a2622;overflow:auto;box-sizing:border-box}
 #side h1{font-size:15px;margin:0 0 8px;color:#ffcf8a}
 #side fieldset{border:1px solid #4a4238;margin:0 0 10px;padding:6px 8px}
 #side legend{color:#c9b394}
 label{display:block;margin:3px 0} input[type=range]{width:100%}
 #main{flex:1;overflow:auto;display:flex;align-items:center;justify-content:center}
 canvas{image-rendering:pixelated;box-shadow:0 0 0 1px #000}
 .muted{color:#9a8f80;font-size:12px}
</style></head><body>
<div id="side">
 <h1>%NAME%</h1>
 <fieldset><legend>Playback</legend>
  <button id="play">Pause</button> frame <span id="fno">0</span>/<span id="ftot"></span>
  <input id="frame" type="range" min="0" value="0">
  <label>animation_speed <span id="spv"></span><input id="speed" type="range" min="0.02" max="2" step="0.01"></label>
  <label id="dirl">direction <select id="dir"></select></label>
 </fieldset>
 <fieldset><legend>View</legend>
  <label>zoom <select id="zoom"><option value="0.5">0.5 (game zoom 1)</option><option value="1" selected>1 (HR pixels)</option><option value="2">2</option></select></label>
  <label><input type="checkbox" id="night"> night (lights only)</label>
  <label><input type="checkbox" id="grid" checked> tile square + grid</label>
  <label>ground <input type="color" id="ground" value="#5c4f3b"></label>
  <label>tint (mask) <input type="color" id="tint" value="#f28c1a"></label>
 </fieldset>
 <fieldset><legend>Layers</legend><div id="layers"></div></fieldset>
 <p class="muted">Draw order follows the game: merged shadows (55% black) &rarr; main layers &rarr; tinted masks &rarr; additive glow. The vanilla reference (if packed with --reference) is drawn to the right at the same scale.</p>
</div>
<div id="main"><canvas id="cv"></canvas></div>
<script>
const D=/*DATA*/null;
const $=id=>document.getElementById(id);
let frame=0,playing=true,acc=0,last=performance.now(),speed=D.speed;
const imgs=new Map();
function img(src){if(!imgs.has(src)){const i=new Image();i.src=src;imgs.set(src,i);i.onload=draw;}return imgs.get(src);}
D.layers.forEach(l=>{l.on=l.kind!=='frozen';l.dirs.forEach(d=>d.files.forEach(img));
  const lb=document.createElement('label');lb.innerHTML=`<input type=checkbox ${l.on?'checked':''}> ${l.name} <span class=muted>(${l.kind}, ${l.frames}f)</span>`;
  lb.firstChild.onchange=e=>{l.on=e.target.checked;draw();};$('layers').appendChild(lb);});
D.refs.forEach(r=>img(r.file));
$('ftot').textContent=D.total;$('frame').max=D.total-1;$('speed').value=speed;$('spv').textContent=speed;
const nd=D.mode==='single'?1:D.ndir;const names=['north','east','south','west'];
for(let i=0;i<nd;i++){const o=document.createElement('option');o.value=i;o.textContent=D.mode==='4way'?names[i]:('#'+i);$('dir').appendChild(o);}
if(nd<=1)$('dirl').style.display='none';
['zoom','night','grid','ground','tint','dir'].forEach(id=>$(id).oninput=draw);
$('speed').oninput=e=>{speed=+e.target.value;$('spv').textContent=speed;};
$('frame').oninput=e=>{frame=+e.target.value;draw();};
$('play').onclick=()=>{playing=!playing;$('play').textContent=playing?'Pause':'Play';};
function src(l,dirIdx,f){ // returns [image,sx,sy,w,h,shift]
  const rot=D.mode==='rotated';const d=l.dirs[rot?0:dirIdx];const fc=l.frames;
  let idx=(f%fc)+(rot?dirIdx*fc:0);const col=idx%d.line,row=Math.floor(idx/d.line);
  const file=Math.floor(row/d.lpf),r=row%d.lpf;return [img(d.files[file]),col*d.w,r*d.h,d.w,d.h,d.shift];}
const cv=$('cv'),ctx=cv.getContext('2d');const off=document.createElement('canvas'),oc=off.getContext('2d');
function draw(){
  const z=+$('zoom').value,dirIdx=+$('dir').value||0,T=D.tiles;
  const slotW=(Math.max(T[0],T[1])+4)*64,slotH=(Math.max(T[0],T[1])+6)*64;const slots=D.refs.length?2:1;
  cv.width=slotW*slots*z;cv.height=slotH*z;off.width=cv.width;off.height=cv.height;
  ctx.imageSmoothingEnabled=z<1;ctx.fillStyle=$('ground').value;ctx.fillRect(0,0,cv.width,cv.height);
  const cx=slotW/2,cy=slotH/2+64;
  const put=(c,[im,sx,sy,w,h,sh],ox)=>{if(im.complete&&im.naturalWidth)c.drawImage(im,sx,sy,w,h,(ox+cx+sh[0]-w/2)*z,(cy+sh[1]-h/2)*z,w*z,h*z);};
  // shadows merged, then drawn at fixed opacity
  oc.clearRect(0,0,off.width,off.height);
  D.layers.filter(l=>l.on&&l.kind==='shadow').forEach(l=>put(oc,src(l,dirIdx,frame),0));
  D.refs.filter(r=>r.kind==='shadow').forEach(r=>put(oc,[img(r.file),0,0,r.w,r.h,r.shift],slotW));
  ctx.globalAlpha=0.55;ctx.drawImage(off,0,0);ctx.globalAlpha=1;
  D.layers.filter(l=>l.on&&(l.kind==='main'||l.kind==='mask'||l.kind==='integration')).forEach(l=>{
    const s=src(l,dirIdx,frame);
    if(l.kind==='main')put(ctx,s,0);
    else if(l.kind==='integration'){ctx.globalAlpha=0.6;put(ctx,s,0);ctx.globalAlpha=1;}
    else{oc.clearRect(0,0,off.width,off.height);put(oc,s,0);oc.globalCompositeOperation='multiply';oc.fillStyle=$('tint').value;
      oc.fillRect(0,0,off.width,off.height);oc.globalCompositeOperation='destination-in';put(oc,s,0);oc.globalCompositeOperation='source-over';
      ctx.globalAlpha=0.5;ctx.drawImage(off,0,0);ctx.globalAlpha=1;}});
  D.layers.filter(l=>l.on&&l.kind==='frozen').forEach(l=>put(ctx,src(l,dirIdx,0),0));
  D.refs.filter(r=>r.kind==='main').forEach(r=>put(ctx,[img(r.file),0,0,r.w,r.h,r.shift],slotW));
  if($('night').checked){ctx.fillStyle='rgba(0,0,0,0.78)';ctx.fillRect(0,0,cv.width,cv.height);}
  ctx.globalCompositeOperation='lighter';
  D.layers.filter(l=>l.on&&l.kind==='glow'&&(!l.nightOnly||$('night').checked)).forEach(l=>put(ctx,src(l,dirIdx,frame),0));
  ctx.globalCompositeOperation='source-over';
  if($('grid').checked){ctx.strokeStyle='rgba(255,255,255,0.12)';ctx.lineWidth=1;
    for(let s=0;s<slots;s++){const ox=s*slotW;
      for(let x=(cx-32*T[0])%64;x<slotW;x+=64){ctx.beginPath();ctx.moveTo((ox+x)*z+0.5,0);ctx.lineTo((ox+x)*z+0.5,cv.height);ctx.stroke();}
      for(let y=(cy-32*T[1])%64;y<slotH;y+=64){ctx.beginPath();ctx.moveTo(ox*z,y*z+0.5);ctx.lineTo((ox+slotW)*z,y*z+0.5);ctx.stroke();}
      ctx.strokeStyle='rgba(255,220,60,0.9)';ctx.strokeRect((ox+cx-32*T[0])*z+0.5,(cy-32*T[1])*z+0.5,64*T[0]*z,64*T[1]*z);ctx.strokeStyle='rgba(255,255,255,0.12)';}}
  $('fno').textContent=frame;$('frame').value=frame;}
function tick(t){const dt=(t-last)/1000;last=t;if(playing){acc+=dt*60*speed;if(acc>=1){frame=(frame+Math.floor(acc))%D.total;acc%=1;draw();}}requestAnimationFrame(tick);}
draw();requestAnimationFrame(tick);
</script></body></html>
"""


# ---------------------------------------------------------------------------------------------
def parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("render_dir")
    ap.add_argument("--out", help="folder for sheets + Lua (default: RENDER_DIR/../sheets)")
    ap.add_argument("--name", help="file prefix (default: entity name from the manifest)")
    ap.add_argument("--mod-path", help='Lua path of --out, e.g. "__my-mod__/graphics/entity/my-entity"')
    ap.add_argument("--preview-dir", help="where preview.gif / preview.html go (default: RENDER_DIR/../preview)")
    ap.add_argument("--sharpen", type=float, default=0.0,
                    help="1 px unsharp amount (main/mask). Off by default: it draws the 1 px outlines and "
                         "pixel noise vanilla doesn't have (score.py fine/coarse, hard edges)")
    ap.add_argument("--texture-damping", type=float, default=0, help="suppress fine grain, 0 to 1 (main)")
    ap.add_argument("--clarity", type=float, default=0.30, help="local contrast boost at ~6 px (main)")
    ap.add_argument("--cavity", type=float, default=1.0,
                    help="contrast mask: Multiply into pixels darker than their surroundings, 0-1 (main)")
    ap.add_argument("--edges", type=float, default=0.25,
                    help="contrast mask: Screen onto pixels lighter than their surroundings, 0-1 (main)")
    ap.add_argument("--contrast-radius", type=float, default=3.0,
                    help="scale of the contrast masks in px; they act between 1 px and this")
    ap.add_argument("--highlights", type=float, default=0.0,
                    help="Screen highlight pass on bright local peaks (main), 0-1.5")
    ap.add_argument("--masks", choices=("auto", "passes", "image"), default="auto",
                    help="what the cavity, edges and highlight masks follow: the render's form passes "
                         "(normals, AO, height, object boundaries) or the image's brightness. auto: the "
                         "passes when the render has them")
    ap.add_argument("--vapor-glow", type=float, default=0,
                    help="fraction of working plume colour retained after dark, 0-1")
    ap.add_argument("--shadow-levels", type=float, nargs=2, default=[0.06, 0.80], metavar=("LO", "HI"))
    ap.add_argument("--ao-levels", type=float, nargs=2, default=[0.02, 0.70], metavar=("LO", "HI"),
                    help="levels for contact AO / integration alpha (cuts the faint sky-occlusion tail)")
    ap.add_argument("--ao-strength", type=float, default=0.85, help="contact AO opacity under main layers (0 = off)")
    ap.add_argument("--integration-gain", type=float, default=1.0)
    ap.add_argument("--mask-opacity", type=float, default=1.0)
    ap.add_argument("--reference", action="append", default=[],
                    help="vanilla sprite path without extension (e.g. .../assembling-machine-2/assembling-machine-2-base) "
                         "to show beside yours in preview.html; repeatable")
    ap.add_argument("--no-gif", action="store_true")
    ap.add_argument("--no-html", action="store_true")
    return ap


def packed_still(render_dir, argv=(), direction=0):
    """Frame 0 of the render's main layers as the packer finishes them (downsampled, contact AO
    merged, processed), composited in order: the image score.py measures, without the sheets.
    argv: packer options, e.g. from kit.py's pack_options."""
    args = parser().parse_args([str(render_dir), *map(str, argv)])
    rdir = os.path.abspath(args.render_dir)
    with open(os.path.join(rdir, "manifest.json")) as f:
        manifest = json.load(f)
    ss = int(manifest["supersample"])
    out = None
    for layer in manifest["layers"]:
        if layer["pass"] != "main":
            continue
        files = sorted(glob(os.path.join(rdir, layer["path"], str(direction), "*.png")))
        if not files:
            continue
        frame = load_frame(files[0], ss)
        ao = sorted(glob(os.path.join(rdir, layer["ao_path"], str(direction), "*.png"))) if layer.get("ao_path") else []
        if ao and args.ao_strength > 0:
            frame = merge_contact_ao(frame, load_frame(ao[0], ss), args)
        sigma = (layer.get("flags") or {}).get("soften_px")
        masks = None if sigma else layer_masks(rdir, manifest, layer, direction, args)
        frame = soften(frame, sigma) if sigma else process(frame, "main", args, masks and masks(0))
        im = Image.fromarray((np.clip(frame, 0, 1) * 255 + 0.5).astype(np.uint8), "RGBA")
        out = im if out is None else Image.alpha_composite(out, im)
    return out


def main(argv=None):
    ap = parser()
    args = ap.parse_args(argv)

    rdir = os.path.abspath(args.render_dir)
    with open(os.path.join(rdir, "manifest.json")) as f:
        manifest = json.load(f)
    name = args.name or manifest["entity"]
    out_dir = os.path.abspath(args.out or os.path.join(rdir, "..", "sheets"))
    prev_dir = os.path.abspath(args.preview_dir or os.path.join(rdir, "..", "preview"))
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(prev_dir, exist_ok=True)
    mod_path = args.mod_path or f"__MOD__/graphics/entity/{name}"
    ss = int(manifest["supersample"])
    center = (manifest["center_px"][0] / ss, manifest["center_px"][1] / ss)
    mode = manifest["direction_mode"]
    ndir = int(manifest["directions"])
    speed = manifest.get("animation_speed", 0.5)
    if manifest.get("remnants") is not None:
        pack_remnants(manifest, rdir, out_dir, prev_dir, name, mod_path, args)
        return

    packed, kinds, dir0_frames = {}, {}, {}
    if args.vapor_glow:
        source = next((l for l in manifest["layers"] if l["name"] == "vapor" and l["pass"] == "main"), None)
        if source is None or ndir != 1 or not (source.get("flags") or {}).get("working_visualisation"):
            ap.error("vapor_glow requires a single-facing working plume")
        if any(l["name"] == "vapor-glow" for l in manifest["layers"]):
            ap.error("vapor-glow is reserved when using vapor_glow")
        flags = {k: v for k, v in source["flags"].items() if k != "soften_px"}
        manifest["layers"].append({"name": "vapor-glow", "pass": "glow", "flags": flags})
    vapor_glow = []
    for layer in manifest["layers"]:
        lname, kind = layer["name"], layer["pass"]
        kinds[lname] = kind
        per_dir = []
        for d in range(ndir):
            if args.vapor_glow and lname == "vapor-glow":
                per_dir.append(vapor_glow)
                continue
            files = sorted(glob(os.path.join(rdir, layer["path"], str(d), "*.png")))
            if not files:
                raise SystemExit(f"no frames for layer {lname} direction {d}")
            frames = [load_frame(p, ss, rgb_only=(kind == "glow")) for p in files]
            if layer.get("ao_path") and args.ao_strength > 0:
                ao_files = sorted(glob(os.path.join(rdir, layer["ao_path"], str(d), "*.png")))
                frames = [merge_contact_ao(f, load_frame(a, ss), args) for f, a in zip(frames, ao_files)]
            if kind == "frozen":
                cover_files = sorted(glob(os.path.join(rdir, layer["cover_path"], str(d), "*.png")))
                if len(cover_files) != len(files):
                    raise SystemExit(f"layer {lname}: {len(cover_files)} cover frames for {len(files)} frames")
                per_dir.append([frozen_patch(f, load_frame(c, ss), args, layer.get("cover_srgb", False))
                                for f, c in zip(frames, cover_files)])
                continue
            sigma = (layer.get("flags") or {}).get("soften_px")
            masks = None if sigma else layer_masks(rdir, manifest, layer, d, args)
            if sigma and kind == "main":
                per_dir.append([soften(f, sigma) for f in frames])
            else:
                per_dir.append([process(f, kind, args, masks and masks(i)) for i, f in enumerate(frames)])
            if args.vapor_glow and lname == "vapor":
                for i, frame in enumerate(per_dir[-1]):
                    per_dir[-1][i], light = split_vapor(frame, args.vapor_glow)
                    vapor_glow.append(light)
        dir0_frames[lname] = per_dir[0]
        nf = len(per_dir[0])
        metas = []
        if mode == "rotated":
            allf = [f for fr in per_dir for f in fr]                # direction-major, one row per direction
            m = write_sheet(allf, kind, os.path.join(out_dir, f"{name}-{lname}"), center, prefer_line=nf)
            metas = [m] if m else []
        else:
            for d in range(ndir):
                suffix = f"-{DIR_NAMES[d]}" if mode == "4way" else ""
                metas.append(write_sheet(per_dir[d], kind, os.path.join(out_dir, f"{name}-{lname}{suffix}"), center))
        if not any(metas):
            print(f"  - {lname}: nothing visible, skipped")
            continue
        for d, m in enumerate(metas):
            if m is None:     # e.g. a mask panel that faces away from the camera in this direction
                base = os.path.join(out_dir, f"{name}-{lname}-{DIR_NAMES[d]}")
                metas[d] = write_placeholder(base, kind, nf)
                print(f"  - {lname}: nothing visible facing {DIR_NAMES[d]}, wrote a transparent placeholder")
        packed[lname] = {"metas": metas, "frames_per_dir": nf}
        for m in metas:
            err = validate_sheet(out_dir, m, nf * (ndir if mode == "rotated" else 1))
            if err:
                raise SystemExit(f"{lname}: invalid sheet - {err}")
        m = metas[0]
        print(f"  {lname:>12} [{kind:<11}] {nf:>3} frame(s)/dir  {m['width']}x{m['height']}  "
              f"line_length={m['line_length']}  shift=util.by_pixel({m['shift_hr'][0] / 2:.1f}, {m['shift_hr'][1] / 2:.1f})"
              f"  -> {', '.join(m['files'])}")
        if any(mm["touches_border"] for mm in metas):
            print(f"  ! {lname}: sprite touches the render border - increase 'canvas' in the config")

    if not packed:
        raise SystemExit("nothing to pack")
    total = max(p["frames_per_dir"] for p in packed.values())
    order = [l["name"] for l in manifest["layers"] if l["name"] in packed]

    # graphics Lua
    lua = gen_graphics_lua(name, mod_path, manifest, packed, kinds, total, speed, mode, ndir)
    with open(os.path.join(out_dir, f"{name}-graphics.lua"), "w", newline="\n") as f:
        f.write(lua)

    # composite order for previews: still mains, still masks, anim mains, anim masks, rest
    def ckey(n):
        k = kinds[n]
        anim = packed[n]["frames_per_dir"] > 1
        return ({"shadow": 0, "integration": 1, "main": 2, "mask": 3, "glow": 9, "frozen": 10}[k]
                + (2 if anim and k in ("main", "mask") else 0))
    corder = sorted(order, key=lambda n: (ckey(n), order.index(n)))
    lf = {n: dir0_frames[n] for n in order}
    H, W = next(iter(lf.values()))[0].shape[:2]

    # style report on the day composite of main layers only (frame 0)
    mains = [n for n in corder if kinds[n] == "main"]
    if mains:
        acc = np.zeros((H, W, 4), np.float32)
        for n in mains:
            f = lf[n][0]
            a = f[..., 3:4]
            acc[..., :3] = acc[..., :3] * (1 - a) + f[..., :3] * a
            acc[..., 3:4] = acc[..., 3:4] + a * (1 - acc[..., 3:4])
        rep = style_report(acc)
        if rep:
            print("\n  style check vs vanilla (opaque pixels of the main layers):")
            for k, (lo, hi) in VANILLA_RANGES.items():
                v = rep[k]
                verdict = "ok" if lo <= v <= hi else ("LOW" if v < lo else "HIGH")
                print(f"    {k:<16} {v:6.3f}   vanilla {lo:.2f}-{hi:.2f}   {verdict}")
            r_, g_, b_ = rep["rgb mean"]
            print(f"    warm bias (R>=G>=B) {'ok' if r_ >= g_ >= b_ else 'NO - vanilla leans warm'}  rgb mean={rep['rgb mean']}")
        # icon: crop composite, fit 64x64
        ys, xs = np.where(acc[..., 3] > 0.05)
        crop = acc[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
        im = Image.fromarray((np.clip(crop, 0, 1) * 255).astype(np.uint8), "RGBA")
        im.thumbnail((60, 60), Image.LANCZOS)
        icon = Image.new("RGBA", (64, 64))
        icon.paste(im, ((64 - im.width) // 2, (64 - im.height) // 2))
        icon.save(os.path.join(out_dir, f"{name}-icon.png"))

    # GIF (direction 0)
    if not args.no_gif:
        # Light-map sprites only affect the night approximation. Status glows stay on.
        lights = {l["name"] for l in manifest["layers"] if (l.get("flags") or {}).get("draw_as_light")}
        daylight = [n for n in corder if n not in lights]
        frames = []
        for fi in range(total):
            day = composite(lf, daylight, kinds, fi, (H, W))
            draw_square(day, center, manifest["tiles"])
            night = composite(lf, corder, kinds, fi, (H, W), night=True)
            both = np.concatenate([day, night], axis=1)
            frames.append(Image.fromarray((both * 255).astype(np.uint8), "RGB"))
        dur = max(20, int(round(1000 / (60 * speed))))
        gif = os.path.join(prev_dir, f"{name}-preview.gif")
        save_gif(gif, frames, dur)
        frames[0].save(os.path.join(prev_dir, f"{name}-preview.png"))
    frozen = [n for n in order if kinds[n] == "frozen"]
    if frozen:          # first frame idle (a frozen machine has no production effects), then frozen
        flags = {l["name"]: l.get("flags") or {} for l in manifest["layers"]}
        idle = [n for n in corder if kinds[n] != "glow" and not (flags[n].get("working_visualisation")
                                                               and not flags[n].get("always_draw"))]
        day = composite(lf, idle, kinds, 0, (H, W))
        f = lf[frozen[0]][0]
        iced = day * (1 - f[..., 3:4]) + f[..., :3] * f[..., 3:4]
        pair = np.concatenate([day, iced], axis=1)
        path = os.path.join(prev_dir, f"{name}-frozen.png")
        Image.fromarray((np.clip(pair, 0, 1) * 255 + 0.5).astype(np.uint8), "RGB").save(path)
        print(f"  frozen:  {path}")
        print(f"\n  preview: {gif}")
    if not args.no_html:
        html = os.path.join(prev_dir, f"{name}-preview.html")
        write_html(html, name, manifest, packed, kinds, out_dir, total, speed, mode, ndir, args.reference)
        print(f"  preview: {html}")
    print(f"  graphics: {os.path.join(out_dir, name + '-graphics.lua')}  (loop {total} frames @ animation_speed {speed})")


if __name__ == "__main__":
    main()
