"""Measure actual sprite motion in ingame_shot.py --keep-frames captures."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from kit import load_spec


def crop_box(layout, entity, box):
    """Convert 64 px/tile offsets about the machine centre to capture pixels."""
    l, t, r, b = entity["box"]
    width, height = layout["resolution"]
    cx, cy = layout["center"]
    ppt = layout["ppt"]
    x = width/2 + ((l+r)/2-cx)*ppt
    y = height/2 + ((t+b)/2-cy)*ppt
    left, top, right, bottom = [round(c+v*ppt/64) for c,v in zip((x,y,x,y),box)]
    if not (0 <= left < right <= width and 0 <= top < bottom <= height):
        raise ValueError(f"invalid or out-of-frame region: {box}")
    return left, top, right, bottom


def measure(frames, boxes):
    """Per region, fraction whose RGB range exceeds 8 levels in any channel."""
    if len(frames) < 2:
        raise ValueError("capture at least two frames with --keep-frames")
    extrema = {}
    for path in frames:
        with Image.open(path) as frame:
            for key, box in boxes.items():
                rgb = np.asarray(frame.crop(box).convert("RGB"))
                low, high = extrema.get(key, (rgb,rgb))
                extrema[key] = np.minimum(low,rgb), np.maximum(high,rgb)
    return {k: float(((high-low).max(axis=2) > 8).mean()) for k,(low,high) in extrema.items()}


def audit(spec, folder):
    layout = json.loads((folder/"layout.json").read_text())
    frames = sorted((folder/"frames").glob("anim_*.png"))
    if len(frames) != layout["frames"] or layout.get("errors"):
        raise ValueError("incomplete capture or setup errors, see layout.json")
    checks = spec["motion_checks"]
    boxes, expected = {}, {}
    for index, entity in enumerate(layout["entities"]):
        if entity["name"] != spec["name"]:
            continue
        if not entity["placed"]:
            raise ValueError("subject could not be placed")
        for name, check in checks.items():
            key = f"{index+1} {entity['status']} / {name}"
            boxes[key] = crop_box(layout,entity,check["box"])
            if check["playback"] not in ("ambient","working"):
                raise ValueError(f"unknown playback for {name}")
            expected[key] = check["playback"] == "ambient" or entity["status"] == "working"
    if not boxes:
        raise ValueError("no checks matched this capture")
    result = measure(frames,boxes)
    passed = True
    for key, fraction in result.items():
        ok = (fraction >= .01) == expected[key]
        passed &= ok
        print(f"{'PASS' if ok else 'FAIL'}  {key}: {fraction:.1%} changed")
    return passed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument("capture", type=Path)
    args = parser.parse_args()
    raise SystemExit(0 if audit(load_spec(args.spec), args.capture) else 1)
