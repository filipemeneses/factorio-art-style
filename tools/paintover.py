#!/usr/bin/env python3
"""Paint-over pass with a Gemini image model (Wube's Photoshop step, automated).

Wube's 3D artists paint over the Blender render to sharpen edge highlights, add rust streaks and
grime and fix readability. This tool sends a still layer (normally `base`) to Gemini with that
brief, then puts the result back exactly where it came from:

  * the sprite is cropped to its alpha box and padded to an aspect ratio the model supports, so
    the painted image maps back pixel for pixel;
  * the painted RGB is only used inside the original alpha (the silhouette never changes);
  * `--mode detail` (default, safest) keeps the render's colour and light and adds only the
    painting's fine luminance detail, clipped to +-`--detail-clip`, so stray outlines, moss or
    colour shifts the model invents cannot come through; `--mode blend` mixes the painting with
    the render by `--strength` (use it when the model behaved);
  * silhouette drift (how well the painted shape matches the render, IoU) is measured, and the
    result is refused below `--min-iou`.

The output is a copy of the render folder, so the packer runs on it unchanged:

    python tools/paintover.py examples/chemical-works/build/renders
    python tools/spritesheet.py examples/chemical-works/build/renders-painted --out ...

Needs GEMINI_API_KEY (sent in a header). Animated layers are not painted: a still layer is.
"""
import argparse
import base64
import io
import json
import os
import shutil
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
DEFAULT_MODEL = "gemini-3.1-flash-image"
ASPECTS = {"1:1": 1.0, "4:5": 0.8, "5:4": 1.25, "3:4": 0.75, "4:3": 4 / 3, "2:3": 2 / 3, "3:2": 1.5,
           "9:16": 9 / 16, "16:9": 16 / 9, "21:9": 21 / 9}
BG = (128, 128, 128)       # neutral grey: the model keeps it and it never matches rust or paint

BRIEF = """You are a senior 2D game artist at Wube Software doing the paint-over pass on a 3D render \
of a Factorio building sprite. Repaint THIS image in the hand-finished Factorio art style.

Keep exactly: the silhouette, the size and position of every part, the camera angle, the \
composition, the flat grey background. Do not add, remove or move parts. Do not add a ground, \
shadows on the background, text or a frame.

Light: the sun comes from the upper left (west), so upward and left-facing edges catch it.

Improve:
- crisp, thin, bright edge highlights on convex edges, brightest on top and left edges
- worn paint on edges and corners, rust streaks running down from bolts and seams, grime and \
soot collecting in cavities and at the bottom
- clearer separation between parts: slightly darker contact areas, slightly lighter top faces
- small believable detail where surfaces are flat: rivets, panel lines, small stains
- keep colours muted and realistic, matching the existing paint colours; rust is dull brown-orange, not bright orange

Never draw outlines: no white, light or dark contour lines around parts or around the whole machine. Factorio sprites have no outlines; shapes separate by light and shadow alone. A highlight sits only on an edge that faces the sun, and fades along it.
{extra}"""


def nearest_aspect(w, h):
    r = w / h
    return min(ASPECTS.items(), key=lambda kv: abs(np.log(kv[1] / r)))


def pad_to_aspect(img_rgb, aspect):
    w, h = img_rgb.size
    if w / h < aspect:
        W, H = int(round(h * aspect)), h
    else:
        W, H = w, int(round(w / aspect))
    canvas = Image.new("RGB", (W, H), BG)
    ox, oy = (W - w) // 2, (H - h) // 2
    canvas.paste(img_rgb, (ox, oy))
    return canvas, (ox, oy)


def call_gemini(model, prompt, images, key, timeout=180, retries=2):
    parts = [{"text": prompt}]
    for im in images:
        buf = io.BytesIO()
        im.save(buf, "PNG")
        parts.append({"inline_data": {"mime_type": "image/png", "data": base64.b64encode(buf.getvalue()).decode()}})
    body = {"contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"responseModalities": ["IMAGE", "TEXT"]}}
    req = urllib.request.Request(API.format(model=model), data=json.dumps(body).encode(),
                                 headers={"x-goog-api-key": key, "Content-Type": "application/json"})
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                res = json.load(r)
            break
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="replace")[:400]
            if e.code in (429, 500, 503) and attempt < retries:
                time.sleep(8 * (attempt + 1))
                continue
            raise RuntimeError(f"Gemini HTTP {e.code}: {msg}") from None
    usage = res.get("usageMetadata", {})
    for cand in res.get("candidates", []):
        for p in cand.get("content", {}).get("parts", []):
            data = p.get("inlineData") or p.get("inline_data")
            if data:
                return Image.open(io.BytesIO(base64.b64decode(data["data"]))).convert("RGB"), usage
    text = " ".join(p.get("text", "") for c in res.get("candidates", []) for p in c.get("content", {}).get("parts", []))
    raise RuntimeError(f"no image in the response: {text[:300] or json.dumps(res)[:300]}")


def _grow(mask, px):
    if px <= 0:
        return mask
    im = Image.fromarray(mask.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(px * 2 + 1))
    return np.asarray(im) > 127


def _shrink(mask, px):
    return ~_grow(~mask, px)


def gemini_caller(model, key):
    def call(prompt, images):
        return call_gemini(model, prompt, images, key)
    call.model = model
    return call


def silhouette(rgb, tol=18):
    a = np.asarray(rgb, dtype=np.int16)
    return np.abs(a - np.array(BG, dtype=np.int16)).max(axis=2) > tol


def paint_image(src_rgba, call, extra="", refs=(), strength=0.8, mode="detail", detail_radius=2.0, context=None,
                detail_clip=0.12, raw=None):
    """call(prompt, images) -> (PIL RGB image, usage dict): the image model to use (see gemini_caller).
    context: RGBA drawn over the still layer for the model only (the first animation frame), so it
    sees the whole machine and does not invent parts where moving parts go; pixels it covers keep
    the render. Returns (painted RGBA, info dict, (before, after) crops)."""
    a = np.asarray(src_rgba, dtype=np.float32) / 255.0
    alpha = a[..., 3]
    ys, xs = np.nonzero(alpha > 0.02)
    if len(xs) == 0:
        raise RuntimeError("empty layer")
    m = 8
    x0, x1 = max(0, xs.min() - m), min(alpha.shape[1], xs.max() + m + 1)
    y0, y1 = max(0, ys.min() - m), min(alpha.shape[0], ys.max() + m + 1)
    crop = src_rgba.crop((x0, y0, x1, y1))
    flat = Image.alpha_composite(Image.new("RGBA", crop.size, BG + (255,)), crop)
    covered = None
    if context is not None:
        ctx = context.crop((x0, y0, x1, y1))
        covered = _grow(np.asarray(ctx, dtype=np.uint8)[..., 3] > 8, int(detail_radius * 2 + 2))
        shown = Image.alpha_composite(flat, ctx).convert("RGB")
    flat = flat.convert("RGB")
    shown = shown if context is not None else flat
    aspect_name, aspect = nearest_aspect(*shown.size)
    padded, (ox, oy) = pad_to_aspect(shown, aspect)
    prompt = BRIEF.format(extra=("\n" + extra) if extra else "")
    if refs:
        prompt += ("\nThe extra images after the first are style references only: match their finish and "
                   "detail density, never copy their shapes.")
    t0 = time.time()
    if raw is not None:                       # re-use an earlier painting (no model call)
        painted, usage = raw.convert("RGB").resize(flat.size, Image.LANCZOS), {"reused": True}
    else:
        out, usage = call(prompt, [padded] + [r.convert("RGB") for r in refs])
        out = out.resize(padded.size, Image.LANCZOS)
        painted = out.crop((ox, oy, ox + flat.width, oy + flat.height))

    # silhouette agreement between the render and the painting
    s_src = np.asarray(crop, dtype=np.uint8)[..., 3] > 128
    s_out = silhouette(painted)
    inter, union = (s_src & s_out).sum(), (s_src | s_out).sum()
    iou = float(inter / max(union, 1))

    src = np.asarray(flat, dtype=np.float32)
    pnt = np.asarray(painted, dtype=np.float32)
    if mode == "detail":
        # high-pass of the painting's luminance, clipped, added equally to R, G and B
        lum = pnt @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
        low = np.asarray(Image.fromarray(lum.clip(0, 255).astype(np.uint8)).filter(
            ImageFilter.GaussianBlur(detail_radius)), dtype=np.float32)
        hp = np.clip((lum - low) * strength, -detail_clip * 255, detail_clip * 255)
        # image models like to outline shapes: near the silhouette, detail may only darken
        alpha8 = np.asarray(crop, dtype=np.uint8)[..., 3]
        rim = (alpha8 > 8) & ~_shrink(alpha8 > 128, 3)
        hp[rim] = np.minimum(hp[rim], 0)
        res = src + hp[..., None]
    else:
        res = src * (1 - strength) + pnt * strength
    if covered is not None:
        res[covered] = src[covered]
    res = res.clip(0, 255).astype(np.uint8)
    rgba = np.dstack([res, np.asarray(crop, dtype=np.uint8)[..., 3]])
    full = src_rgba.copy()
    full.paste(Image.fromarray(rgba, "RGBA"), (x0, y0))
    info = {"model": getattr(call, "model", "?"), "aspect": aspect_name, "crop": [int(x0), int(y0), int(x1), int(y1)],
            "silhouette_iou": round(iou, 4), "mode": mode, "strength": strength, "detail_clip": detail_clip,
            "seconds": round(time.time() - t0, 1), "usage": usage}
    kept = Image.alpha_composite(Image.new("RGBA", crop.size, BG + (255,)), Image.fromarray(rgba, "RGBA"))
    return full, info, (shown, painted, kept.convert("RGB"))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("render_dir", help="render folder with manifest.json (from factorio_rig / kit.py)")
    ap.add_argument("--layer", default="base", help="still layer to paint (default base)")
    ap.add_argument("--out", help="output render folder (default RENDER_DIR-painted)")
    ap.add_argument("--model", default=DEFAULT_MODEL,
                    help=f"Gemini image model (default {DEFAULT_MODEL}; gemini-3-pro-image for the best "
                         f"quality, gemini-3.1-flash-lite-image for the cheapest)")
    ap.add_argument("--mode", choices=["detail", "blend"], default="detail")
    ap.add_argument("--strength", type=float, default=0.8, help="detail gain (detail) or mix (blend)")
    ap.add_argument("--detail-clip", type=float, default=0.12, help="largest brightness change detail may add")
    ap.add_argument("--reuse", action="store_true",
                    help="re-use the raw paintings saved in OUT by an earlier run (no model calls)")
    ap.add_argument("--prompt-extra", default="", help="added to the brief, e.g. the entity's keywords")
    ap.add_argument("--reference", action="append", default=[],
                    help="style reference image (your own art or renders; repeatable)")
    ap.add_argument("--min-iou", type=float, default=0.85, help="refuse paintings whose silhouette drifts more")
    ap.add_argument("--directions", type=int, default=4, help="paint at most this many directions")
    ap.add_argument("--context", default="anim",
                    help="layer whose first frame is shown to the model over the painted one (default anim; "
                         "'none' to send the still layer alone)")
    a = ap.parse_args(argv)

    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not key:
        sys.exit("set GEMINI_API_KEY")
    src_dir = Path(a.render_dir).resolve()
    man = json.loads((src_dir / "manifest.json").read_text(encoding="utf-8"))
    layer = next((L for L in man["layers"] if L["name"] == a.layer), None)
    if layer is None:
        sys.exit(f"no layer '{a.layer}' in {src_dir}")
    if layer.get("frame_count", 1) != 1:
        sys.exit(f"layer '{a.layer}' is animated ({layer['frame_count']} frames): paint a still layer")
    out_dir = Path(a.out).resolve() if a.out else src_dir.with_name(src_dir.name + "-painted")
    raws = {}
    if a.reuse:
        raws = {f.name: Image.open(f).copy() for f in out_dir.glob("paintover-raw-*.png")}
    if out_dir != src_dir:
        if out_dir.exists():
            shutil.rmtree(out_dir)
        shutil.copytree(src_dir, out_dir)
    refs = [Image.open(r) for r in a.reference]
    log = []
    dirs = sorted((src_dir / layer["path"]).iterdir(), key=lambda p: int(p.name) if p.name.isdigit() else 0)
    ctx_layer = next((L for L in man["layers"] if L["name"] == a.context), None)
    for d in dirs[: a.directions]:
        context = None
        if ctx_layer is not None:
            cf = sorted((src_dir / ctx_layer["path"] / d.name).glob("*.png"))
            context = Image.open(cf[0]).convert("RGBA") if cf else None
        for f in sorted(d.glob("*.png")):
            src = Image.open(f).convert("RGBA")
            raw_name = f"paintover-raw-{a.layer}-{d.name}-{f.stem}.png"
            if a.reuse and raw_name not in raws:
                sys.exit(f"--reuse: {raw_name} not found in {out_dir}")
            painted, info, (before, after, result) = paint_image(
                src, gemini_caller(a.model, key), a.prompt_extra, refs, a.strength, a.mode, context=context,
                detail_clip=a.detail_clip, raw=raws.get(raw_name))
            after.save(out_dir / raw_name)
            info["file"] = str(f.relative_to(src_dir))
            ok = info["silhouette_iou"] >= a.min_iou
            info["accepted"] = ok
            log.append(info)
            print(f"{info['file']}: silhouette IoU {info['silhouette_iou']:.3f} "
                  f"{'accepted' if ok else 'REFUSED (drifted)'} ({info['seconds']} s)", flush=True)
            # render | model's painting | what is kept
            cmp = Image.new("RGB", (before.width * 3 + 16, before.height), BG)
            for i, im in enumerate((before, after, result)):
                cmp.paste(im, (i * (before.width + 8), 0))
            cmp.save(out_dir / f"paintover-{a.layer}-{d.name}.png")
            if ok:
                painted.save(out_dir / f.relative_to(src_dir))
    (out_dir / "paintover.json").write_text(json.dumps(log, indent=2), encoding="utf-8")
    print(f"painted copy: {out_dir}  (side-by-sides: paintover-{a.layer}-*.png)")


if __name__ == "__main__":
    main()
