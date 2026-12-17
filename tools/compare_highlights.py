"""Compare marked surfaces in an ingame_shot.py day or night capture."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from check_motion import crop_box


def values(image):
    """Use the same sRGB value channel as the in-game report."""
    v = np.asarray(image.convert("RGB")).max(axis=2) / 255
    lo, median, hi, peak = np.percentile(v, [5, 50, 95, 99])
    return lo, median, hi, peak, (v > .85).mean(), (v == 1).mean()


def warmth(image):
    """Mean red minus blue in the brightest 10% of pixels, including ties."""
    rgb = np.asarray(image.convert("RGB"), dtype=float) / 255
    v = rgb.max(axis=2)
    return (rgb[:,:,0] - rgb[:,:,2])[v >= np.percentile(v, 90)].mean()


def compare(folder, names, regions, *, night=False, color=False):
    layout = json.loads((folder/"layout.json").read_text())
    if layout.get("errors"):
        raise ValueError("capture has setup errors")
    rows = [e for e in layout["entities"] if e["name"] in names and e["placed"]]
    missing = set(names) - {e["name"] for e in rows}
    if missing:
        raise ValueError(f"missing machines: {sorted(missing)}")
    with Image.open(folder/("night.png" if night else "day.png")) as image:
        if list(image.size) != layout["resolution"]:
            raise ValueError("capture dimensions do not match layout")
        for label, *coords in regions:
            box = [int(v) for v in coords]
            for entity in rows:
                rect = crop_box(layout, entity, box)
                crop = image.crop(rect)
                yield label, entity, values(crop) + ((warmth(crop),) if color else ())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("--night", action="store_true", help="measure night.png")
    parser.add_argument("--entity", action="append", required=True)
    parser.add_argument("--region", action="append", required=True, nargs=5,
                        metavar=("LABEL", "LEFT", "TOP", "RIGHT", "BOTTOM"),
                        help="box relative to entity centre at 64 px/tile")
    args = parser.parse_args()
    print("Region  Entity  State  p05  median  p95  p99  above-0.85  max-channel-255  bright-R-B")
    for name, machine, stats in compare(args.capture, args.entity, args.region, night=args.night, color=True):
        low, mid, high, peak, bright, saturated, warm = stats
        print(f"{name}  {machine['name']}  {machine['status']}  {low:.3f}  {mid:.3f}  "
              f"{high:.3f}  {peak:.3f}  {bright:.2%}  {saturated:.2%}  {warm:+.3f}")
