"""Measure water in an ingame_shot.py --keep-frames capture: colour, contrast, fine detail, ripple
size and how much of it changes from frame to frame, to compare a machine's water with the game's.

--region boxes are offsets at 64 px/tile about each named machine's centre, as in
compare_highlights.py. --tiles boxes are in map tiles, for a patch of vanilla water that the check
scene laid down. Fine detail and chroma are the capture report's measures, taken over the box.
"""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from check_motion import crop_box
from spritesheet import chroma

LEVEL = 8 / 255             # a change of more than 8 levels in any channel, as check_motion counts
LAGS = (1, 2, 4, 8)         # frames after the first at which the pattern is correlated with it
RIPPLE_LAG = 4              # frames over which the moving pattern's size is measured


def load(folder, night=False):
    """Frames of the capture as one uint8 array (frames, height, width, 3)."""
    paths = sorted((folder/"frames").glob(("night" if night else "anim") + "_*.png"))
    if len(paths) < 2:
        raise ValueError("needs the frames of an ingame_shot.py --keep-frames capture")
    return np.stack([np.asarray(Image.open(p).convert("RGB")) for p in paths])


def tile_box(layout, box):
    """Convert a box in map tiles to capture pixels."""
    width, height = layout["resolution"]
    cx, cy, ppt = *layout["center"], layout["ppt"]
    left, top, right, bottom = [round(c + (v-o)*ppt) for c, v, o in
                                zip((width/2, height/2, width/2, height/2), box, (cx, cy, cx, cy))]
    if not (0 <= left < right <= width and 0 <= top < bottom <= height):
        raise ValueError(f"invalid or out-of-frame tiles: {box}")
    return left, top, right, bottom


def wavelength(v):
    """Power-weighted mean wavelength of the value pattern, in px (Hann-windowed spectrum)."""
    h, w = v.shape
    window = np.outer(np.hanning(h), np.hanning(w))
    power = np.abs(np.fft.fft2((v - v.mean())*window))**2
    k = np.hypot(*np.meshgrid(np.fft.fftfreq(h), np.fft.fftfreq(w), indexing="ij"))
    keep = k >= 1.5/min(h, w)   # leave out the window's own lowest frequencies
    weighted = (power[keep]*k[keep]).sum()
    return float(power[keep].sum()/weighted) if weighted > 0 else float("nan")


def ripple(values, sigma=1., lag=RIPPLE_LAG, bins=40):
    """Size of what moves, in px: the peak of the radially averaged power (k P(k)) of the value
    change over `lag` frames, summed over the loop and low-passed as by a Gaussian blur of
    `sigma` px. A still bed under the water drops out; the blur keeps pixel noise in vanilla's
    faint changes from passing for ripples. A box resolves sizes up to 2/3 of its short side."""
    if len(values) <= lag:
        return float("nan")
    h, w = values.shape[1:]
    window = np.outer(np.hanning(h), np.hanning(w))
    power = np.zeros((h, w))
    for a, b in zip(values[:-lag], values[lag:]):
        d = b - a
        power += np.abs(np.fft.fft2((d - d.mean())*window))**2
    k = np.hypot(*np.meshgrid(np.fft.fftfreq(h), np.fft.fftfreq(w), indexing="ij"))
    power *= np.exp(-4*np.pi**2*sigma**2*k**2)
    edges = np.linspace(1.5/min(h, w), .5, bins + 1)
    index = np.digitize(k, edges)
    keep = (index > 0) & (index <= bins)
    counts = np.bincount(index[keep], minlength=bins + 1)[1:]
    sums = np.bincount(index[keep], power[keep], minlength=bins + 1)[1:]
    centres = (edges[1:] + edges[:-1])/2
    octave = np.where(counts > 0, sums/np.maximum(counts, 1), 0)*centres
    return float(1/centres[np.argmax(octave)]) if octave.max() > 0 else float("nan")


def measure(stack, scale=1.):
    """Statistics of one box over all frames; scale converts px to px at 64 px/tile."""
    first = stack[0]
    v = first.max(axis=2)
    luma = first @ np.array([.299, .587, .114], dtype=np.float32)
    lap = np.abs(4*luma[1:-1, 1:-1] - luma[:-2, 1:-1] - luma[2:, 1:-1] - luma[1:-1, :-2] - luma[1:-1, 2:])
    values = stack.max(axis=3).reshape(len(stack), -1)
    corr = [float(np.corrcoef(values[0], values[lag])[0, 1]) for lag in LAGS if lag < len(stack)]
    return dict(
        rgb=tuple(int(c) for c in np.round(first.reshape(-1, 3).mean(0)*255)),
        value=tuple(float(p) for p in np.percentile(v, [10, 50, 90])),
        chroma=float(chroma(first).mean()), detail=float(lap.mean()),
        wavelength=wavelength(v)*scale, ripple=ripple(stack.max(axis=3), 1/scale)*scale,
        change=float((np.abs(np.diff(stack, axis=0)).max(axis=3) > LEVEL).mean()),
        loop=float(((stack.max(axis=0) - stack.min(axis=0)).max(axis=2) > LEVEL).mean()),
        corr=corr)


def compare(folder, names, regions, tiles=(), *, night=False):
    """Yield (label, entity or None, statistics) for every region on every named machine."""
    layout = json.loads((folder/"layout.json").read_text())
    if layout.get("errors"):
        raise ValueError("capture has setup errors")
    rows = [e for e in layout["entities"] if e["name"] in names and e["placed"]]
    missing = set(names) - {e["name"] for e in rows}
    if missing:
        raise ValueError(f"missing machines: {sorted(missing)}")
    stack = load(folder, night)
    if list(stack.shape[2:0:-1]) != layout["resolution"]:
        raise ValueError("capture dimensions do not match layout")
    scale = 64/layout["ppt"]

    def at(rect):
        left, top, right, bottom = rect
        return measure(stack[:, top:bottom, left:right].astype(np.float32)/255, scale)

    for label, *coords in tiles:
        yield label, None, at(tile_box(layout, [float(c) for c in coords]))
    for label, *coords in regions:
        for entity in rows:
            yield label, entity, at(crop_box(layout, entity, [int(c) for c in coords]))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("capture", type=Path)
    parser.add_argument("--night", action="store_true", help="measure the night frames")
    parser.add_argument("--entity", action="append", default=[])
    parser.add_argument("--region", action="append", default=[], nargs=5,
                        metavar=("LABEL", "LEFT", "TOP", "RIGHT", "BOTTOM"),
                        help="box relative to each machine's centre at 64 px/tile")
    parser.add_argument("--tiles", action="append", default=[], nargs=5,
                        metavar=("LABEL", "LEFT", "TOP", "RIGHT", "BOTTOM"),
                        help="box in map tiles, such as a vanilla water patch")
    args = parser.parse_args()
    if not args.tiles and not (args.entity and args.region):
        parser.error("give --tiles, or --entity with --region")
    print("Region  Entity  State  sRGB  value-p10/p50/p90  chroma  detail  wavelength-px  ripple-px  "
          "changed/frame  changed/loop  corr+" + "/+".join(map(str, LAGS)))
    for label, entity, s in compare(args.capture, args.entity, args.region, args.tiles, night=args.night):
        who = f"{entity['name']}  {entity['status']}" if entity else "tiles  -"
        print(f"{label}  {who}  {s['rgb']}  " + "/".join(f"{p:.2f}" for p in s["value"]) +
              f"  {s['chroma']:.1f}  {s['detail']:.3f}  {s['wavelength']:.1f}  {s['ripple']:.1f}  {s['change']:.1%}  "
              f"{s['loop']:.1%}  " + "/".join(f"{c:.2f}" for c in s["corr"]))


if __name__ == "__main__":
    main()
