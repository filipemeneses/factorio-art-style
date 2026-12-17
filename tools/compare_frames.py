"""Crop aligned, native-scale comparisons from ingame_shot.py --keep-frames."""
import argparse
import json
from pathlib import Path

from PIL import Image

from check_motion import crop_box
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


def compare(folder, output, slots, offsets, night=False):
    layout = json.loads((folder/"layout.json").read_text())
    boxes = clips(layout, slots, offsets)
    if output.suffix.lower() == ".png":
        with Image.open(folder/("night.png" if night else "day.png")) as image:
            row(image, boxes).save(output)
        return
    if night or output.suffix.lower() != ".gif":
        raise ValueError("use PNG for day or night, GIF for recorded daytime animation")
    paths = sorted((folder/"frames").glob("anim_*.png"))
    if len(paths) != layout["frames"] or len(paths) < 2:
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
    parser.add_argument("--box", type=int, nargs=4, required=True, metavar=("LEFT","TOP","RIGHT","BOTTOM"),
                        help="offsets from each entity centre at 64 pixels per tile")
    parser.add_argument("--night", action="store_true")
    args = parser.parse_args()
    compare(args.capture, args.output, args.slots, args.box, args.night)
