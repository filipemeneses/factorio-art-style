"""Ground an agent-authored kit spec in selected regions of a local concept image."""
import argparse
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps, ImageStat

from kit import load_spec


def extract(image, spec):
    """Sample only regions chosen by the designer. Never infer world axes from pixels."""
    parts = {part["id"]: part for part in spec["parts"]}
    regions = spec["reference"]["regions"]
    if not regions:
        raise ValueError("expected at least one reference region")
    board = Image.new("RGB", (540, 132 * len(regions)), "#242627")
    draw = ImageDraw.Draw(board)
    sampled = set()
    for i, region in enumerate(regions):
        x, y, right, bottom = region["box"]
        if not (0 <= x < right <= 1 and 0 <= y < bottom <= 1):
            raise ValueError(f"expected normalized left, top, right, bottom: {region}")
        w, h = image.size
        crop = image.crop((int(w*x), int(h*y), math.ceil(w*right), math.ceil(h*bottom)))
        rgb = ImageStat.Stat(crop).median
        region["median_rgb"] = rgb
        ids = region["parts"]
        for pid in ids:
            if pid not in parts:
                raise ValueError(f"unknown reference target: {pid}")
        choices = region.get("paints")
        if choices:
            # Compare chromaticity so a shadow does not select a different paint.
            def distance(key):
                swatch = choices[key]
                return math.dist([v / max(sum(rgb), 1) for v in rgb],
                                 [v / max(sum(swatch), 1) for v in swatch])
            paint = min(choices, key=distance)
            for pid in ids:
                if pid in sampled or "paint" not in parts[pid]:
                    raise ValueError(f"{pid} needs a single paint mapping and an explicit fallback paint")
                sampled.add(pid)
                parts[pid]["paint"] = paint
        top = i*132
        crop.thumbnail((164, 120))
        board.paste(crop, (6, top+6))
        draw.rectangle((178, top+8, 210, top+37), fill=tuple(rgb))
        draw.text((220, top+15), region["feature"], fill="#f3d999")
        draw.text((178, top+47), ", ".join(ids) or "Omitted", fill="white")
        draw.text((178, top+70), region["decision"], fill="#c4d5c9")
        if choices:
            draw.text((178, top+95), f"Paint -> {paint}", fill="#b5d6f5")
    return board


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("spec", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    spec = load_spec(args.spec)
    with Image.open(args.image) as src:
        board = extract(ImageOps.exif_transpose(src).convert("RGB"), spec)
    out = args.out or args.spec.parent / "build" / "reference"
    out.mkdir(parents=True, exist_ok=True)
    board.save(out / "decisions.png")
    path = out / "model.json"
    if path.resolve() == args.spec.resolve():
        parser.error("use a separate output folder")
    path.write_text(json.dumps(spec, indent=2), encoding="utf-8")
    print(f"Review {out / 'decisions.png'} then run python tools/kit.py look {path} --blockout")


if __name__ == "__main__":
    main()
