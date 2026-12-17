"""Compare marked surfaces in a single ingame_shot.py daylight capture."""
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


def compare(folder, names, regions):
    layout = json.loads((folder/"layout.json").read_text())
    if layout.get("errors"):
        raise ValueError("capture has setup errors")
    rows = [e for e in layout["entities"] if e["name"] in names and e["placed"]]
    missing = set(names) - {e["name"] for e in rows}
    if missing:
        raise ValueError(f"missing machines: {sorted(missing)}")
    with Image.open(folder/"day.png") as image:
        if list(image.size) != layout["resolution"]:
            raise ValueError("capture dimensions do not match layout")
        for label, *coords in regions:
            box = [int(v) for v in coords]
            for entity in rows:
                rect = crop_box(layout, entity, box)
                yield label, entity, values(image.crop(rect))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("--entity", action="append", required=True)
    parser.add_argument("--region", action="append", required=True, nargs=5,
                        metavar=("LABEL", "LEFT", "TOP", "RIGHT", "BOTTOM"),
                        help="box relative to entity centre at 64 px/tile")
    args = parser.parse_args()
    print("Region  Entity  State  p05  median  p95  p99  above-0.85  max-channel-255")
    for name, machine, stats in compare(args.capture, args.entity, args.region):
        low, mid, high, peak, bright, saturated = stats
        print(f"{name}  {machine['name']}  {machine['status']}  {low:.3f}  {mid:.3f}  "
              f"{high:.3f}  {peak:.3f}  {bright:.2%}  {saturated:.2%}")
