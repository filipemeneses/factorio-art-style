"""Measure actual sprite motion in ingame_shot.py --keep-frames captures."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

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


def changed_pixels(frames, boxes):
    """Per region, pixels whose RGB range exceeds 8 levels in any channel."""
    if len(frames) < 2:
        raise ValueError("capture at least two frames with --keep-frames")
    extrema = {}
    for path in frames:
        with Image.open(path) as frame:
            for key, box in boxes.items():
                rgb = np.asarray(frame.crop(box).convert("RGB"))
                low, high = extrema.get(key, (rgb,rgb))
                extrema[key] = np.minimum(low,rgb), np.maximum(high,rgb)
    return {k: (high-low).max(axis=2) > 8 for k,(low,high) in extrema.items()}


def measure(frames, boxes):
    return {k: float(mask.mean()) for k, mask in changed_pixels(frames, boxes).items()}


def motion_map(frames, boxes):
    """Show moving pixels in red and sample regions in cyan at capture resolution."""
    with Image.open(frames[0]) as frame:
        first = frame.convert("RGB")
    moving = changed_pixels(frames, {"full": (0, 0, *first.size)})["full"]
    pixels = np.asarray(first) // 2
    pixels[moving] = (255, 35, 35)
    result = Image.fromarray(pixels)
    draw = ImageDraw.Draw(result)
    for left, top, right, bottom in boxes.values():
        draw.rectangle((left, top, right-1, bottom-1), outline="cyan")
    return result


def animation_frames(folder, layout, night=False):
    if night and not layout.get("night_frames"):
        raise ValueError("capture with --night-frames to check nighttime motion")
    prefix = "night" if night else "anim"
    frames = [folder / "frames" / f"{prefix}_{i:03d}.png" for i in range(1, layout["frames"]+1)]
    if layout.get("errors") or any(not path.is_file() for path in frames):
        raise ValueError("incomplete capture or setup errors, see layout.json")
    return frames


def audit(spec, folder, map_path=None, night=False):
    layout = json.loads((folder/"layout.json").read_text())
    frames = animation_frames(folder, layout, night)
    checks = spec["motion_checks"]
    statuses = {e["status"] for e in layout["entities"] if e["name"] == spec["name"]}
    missing = set(spec.get("motion_statuses", [])) - statuses
    if missing:
        raise ValueError(f"missing motion controls for {spec['name']}: {sorted(missing)}")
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
    if map_path:
        motion_map(frames, boxes).save(map_path)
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
    parser.add_argument("--night", action="store_true", help="measure synchronized night frames")
    parser.add_argument("--map", type=Path, help="Write a PNG of changed pixels and sample boxes")
    args = parser.parse_args()
    raise SystemExit(0 if audit(load_spec(args.spec), args.capture, args.map, args.night) else 1)
