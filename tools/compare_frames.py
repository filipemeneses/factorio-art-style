"""Crop aligned, native-scale comparisons from ingame_shot.py --keep-frames."""
import argparse
import json
from pathlib import Path

from PIL import Image

from check_motion import animation_frames, crop_box
from spritesheet import save_gif


def clips(layout, slots, offsets):
    """Slots follow the one-based numbers printed by check_motion.py."""
    if layout.get("errors"):
        raise ValueError("capture has setup errors")
    boxes = []
    for slot in slots:
        if not 1 <= slot <= len(layout["entities"]):
            raise ValueError(f"no slot {slot}")
        entity = layout["entities"][slot-1]
        if not entity["placed"]:
            raise ValueError(f"slot {slot} was not placed")
        boxes.append(crop_box(layout, entity, offsets))
    return boxes


def row(image, boxes):
    # Keep actual game pixels, including rounding at fractional zoom.
    widths = [r-l for l,t,r,b in boxes]
    heights = [b-t for l,t,r,b in boxes]
    result = Image.new("RGB", (sum(widths), max(heights)))
    x = 0
    for box, width in zip(boxes, widths):
        result.paste(image.crop(box), (x, 0))
        x += width
    return result


def detail_sheet(image, layout, slots, regions):
    """One region per row, one capture slot per column, at native resolution."""
    rows = [clips(layout, slots, offsets) for offsets in regions]
    width = max(r-l for boxes in rows for l,t,r,b in boxes)
    heights = [max(b-t for l,t,r,b in boxes) for boxes in rows]
    gap = 3
    result = Image.new("RGB", ((width+gap)*len(slots)-gap, sum(heights)+gap*(len(rows)-1)),
                       (33,30,27))
    y = 0
    for boxes, height in zip(rows, heights):
        for col, box in enumerate(boxes):
            l,t,r,b = box
            x = col*(width+gap) + (width-(r-l))//2
            result.paste(image.crop(box), (x, y+(height-(b-t))//2))
        y += height+gap
    return result


def compare(folder, output, slots, offsets, night=False, details=()):
    layout = json.loads((folder/"layout.json").read_text())
    boxes = clips(layout, slots, offsets)
    if output.suffix.lower() == ".png":
        with Image.open(folder/("night.png" if night else "day.png")) as image:
            if details:
                detail_sheet(image, layout, slots, [offsets, *details]).save(output)
            else:
                row(image, boxes).save(output)
        return
    if details:
        raise ValueError("multiple regions require a PNG output")
    if output.suffix.lower() != ".gif":
        raise ValueError("use PNG for a still or GIF for animation")
    paths = animation_frames(folder, layout, night)
    if len(paths) < 2:
        raise ValueError("need a complete animation captured with --keep-frames")
    frames = []
    for path in paths:
        with Image.open(path) as image:
            frames.append(row(image, boxes))
    save_gif(output, frames, round(1000 * layout["every"] / 60))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--slots", type=int, nargs="+", required=True, help="one-based capture positions")
    parser.add_argument("--box", type=int, nargs=4, required=True, action="append",
                        metavar=("LEFT","TOP","RIGHT","BOTTOM"),
                        help="offsets at 64 pixels per tile, repeat for multiple rows in a PNG")
    parser.add_argument("--night", action="store_true")
    args = parser.parse_args()
    compare(args.capture, args.output, args.slots, args.box[0], args.night, args.box[1:])
