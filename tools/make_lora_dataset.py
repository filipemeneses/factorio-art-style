#!/usr/bin/env python3
"""Build an image/caption dataset of vanilla entities for training a style LoRA.

    python tools/make_lora_dataset.py --out dataset/vanilla --size 512
    python tools/make_lora_dataset.py --out dataset/vanilla --octants 0,2,4,6 --sheet

Uses `gamedata.entity_sprites` (frame 0 at 64 px per tile, shadow kept separate), so it supports
whatever that supports and skips the rest, listing each skip. Each entity is scaled to fit a
square canvas on a flat light background with its shadow, and written as NAME.png plus NAME.txt
(the caption) and `metadata.jsonl`. Space Age entities also get a frozen version (their `frozen_patch` ice overlay on the body, named
NAME_frozen) and every entity with an intact image and a `corpse` gets its broken remnants (NAME_brokenN, one per
variation). The images are Wube's artwork: use them for private training
and do not redistribute the dataset or weights trained on it.
"""
import argparse
import json
import re
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gamedata as gd                                     # noqa: E402

FILES = None                                              # set in main()
TRIGGER = "fctvanilla"
BACKGROUND = (232, 232, 232)
# prototype types that are never a building, turret or vehicle worth learning from
SKIP_TYPES = {"item-entity", "corpse", "character", "character-corpse", "projectile", "explosion",
              "smoke-with-trigger", "fire", "sticker", "unit", "unit-spawner", "tree", "simple-entity",
              "fish", "cliff", "resource", "decorative", "optimized-decorative", "highlight-box",
              "flying-text", "particle", "particle-source", "beam", "stream", "arrow", "rail-remnants",
              "straight-rail", "curved-rail-a", "curved-rail-b", "half-diagonal-rail", "legacy-straight-rail",
              "legacy-curved-rail", "rail-ramp", "rail-support", "elevated-straight-rail",
              "elevated-curved-rail-a", "elevated-curved-rail-b", "elevated-half-diagonal-rail",
              "elevated-straight-rail", "transport-belt", "underground-belt", "splitter", "loader", "loader-1x1",
              "linked-belt", "lane-splitter", "pipe", "pipe-to-ground", "heat-pipe", "wall", "gate",
              "electric-pole", "straight-rail", "land-mine", "capsule", "construction-robot", "logistic-robot",
              "combat-robot", "segment", "segmented-unit", "spider-unit", "asteroid", "asteroid-chunk"}


JUNK = re.compile(r"logo|crash-site|wreck|spaceship|proxy|interface|infinity|linked|simple-entity|bottomless|"
                  r"cargo-pod|captive|market|blue-chest|red-chest|heat-|cargo-landing-pad|rocket-silo")


def readable(name):
    return name.replace("-", " ").replace("_", " ")


def render(sprites, size, fill=0.84, shadow_opacity=0.55):
    """Fit the main body to a size x size canvas on the flat background, shadow underneath.
    The body is centred and scaled by its own bounding box, so a long shadow cannot shrink it."""
    main, (mx, my) = sprites["main"]
    bbox = main.getbbox()
    if not bbox:
        return None
    cx, cy = (bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2
    scale = min(size * fill / (bbox[2] - bbox[0]), size * fill / (bbox[3] - bbox[1]))
    canvas = Image.new("RGBA", (size, size), BACKGROUND + (255,))

    def put(im, x, y):
        im = im.resize((max(1, round(im.width * scale)), max(1, round(im.height * scale))), Image.LANCZOS)
        layer = Image.new("RGBA", canvas.size)
        layer.paste(im, (round(size / 2 + scale * (x - cx)), round(size / 2 + scale * (y - cy))))
        return Image.alpha_composite(canvas, layer)

    if sprites["shadow"]:
        sh, (sx, sy) = sprites["shadow"]
        sh = sh.copy()
        sh.putalpha(sh.getchannel("A").point(lambda v: int(v * shadow_opacity)))
        canvas = put(sh, mx - sx, my - sy)               # shadow top-left in main-pixel coordinates
    canvas = put(main, 0, 0)
    return canvas.convert("RGB"), scale


def frozen_sprites(data, name, files):
    """The entity with its Space Age `frozen_patch` ice overlay drawn on top, or None."""
    ptype, proto = gd.find_entity(data, name)
    patch = proto.get("frozen_patch") or (proto.get("graphics_set") or {}).get("frozen_patch")
    if not patch:
        return None
    base = gd.entity_sprites(data, name, files)
    frames = [gd.frame0(l, files) for l in gd.main_layers(ptype, proto) if not gd.is_drawn_separately(l)]
    frames += [gd.frame0(l, files) for l in gd.layers_of(gd._main_sprite(patch))
               if not gd.is_drawn_separately(l)]
    return {**base, "main": gd.place(frames)}


def broken_sprites(data, corpse):
    """One sprites dict per variation of a corpse prototype (the destroyed entity's remnants)."""
    c = (data.get("corpse") or {}).get(corpse)
    anim = c.get("animation") if c else None
    out = []
    for variation in (anim if isinstance(anim, list) else [anim]):
        layers = gd.layers_of(gd._main_sprite(variation)) if variation else []
        main = [gd.frame0(l, FILES) for l in layers if not gd.is_drawn_separately(l)]
        shadow = [gd.frame0(l, FILES) for l in layers if l.get("draw_as_shadow")]
        if main:
            out.append({"main": gd.place(main), "shadow": gd.place(shadow) if shadow else None})
    return out


def caption(name, ptype, kind, octant, state="intact"):
    parts = [TRIGGER, readable(name), f"{readable(ptype)}"]
    if state == "frozen":
        parts[1:2] = [f"frozen {readable(name)}"]
        parts.insert(3, "covered in ice and frost")
    elif state == "broken":
        parts[1:2] = [f"broken {readable(name)}"]
        parts.insert(3, "destroyed wreck, scattered debris")
    if kind in ("turret", "vehicle"):
        parts.append(kind)
    parts += ["game sprite", "top-down three-quarter view", "isolated on a plain light gray background"]
    if octant:
        parts.insert(3, f"facing direction {octant}")
    return ", ".join(dict.fromkeys(parts))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--size", type=int, default=512)
    ap.add_argument("--octants", default="0", help="comma list of facings for rotating bodies (0 = north)")
    ap.add_argument("--enable", action="append", default=None,
                    help="built-in mods to enable (default: space-age, quality, elevated-rails)")
    ap.add_argument("--min-px", type=int, default=100, help="skip bodies whose longest side is below this many px")
    ap.add_argument("--no-frozen", action="store_true", help="skip the frozen (ice patch) versions")
    ap.add_argument("--no-broken", action="store_true", help="skip the broken (remnants) versions")
    ap.add_argument("--sheet", action="store_true", help="also write a contact sheet")
    a = ap.parse_args(argv)
    enable = a.enable or ["space-age", "quality", "elevated-rails"]
    octants = [int(x) for x in a.octants.split(",")]

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    data = gd.dump((), enable)
    _, data_dir = gd.find_game()
    global FILES
    files = FILES = gd.Files(data_dir, ())

    rows, skipped = [], []
    for ptype in sorted(data):
        protos = data[ptype]
        if ptype in SKIP_TYPES or not isinstance(protos, dict):
            continue
        for name in sorted(protos):
            proto = protos[name]
            if not isinstance(proto, dict) or "collision_box" not in proto or JUNK.search(name):
                continue
            if "player-creation" not in (proto.get("flags") or []):
                continue
            for octant in octants:
                try:
                    sprites = gd.entity_sprites(data, name, files, octant=octant)
                except (ValueError, SystemExit, KeyError, IndexError, TypeError, OSError) as e:
                    if octant == 0:
                        skipped.append((name, ptype, str(e)[:80]))
                    continue
                bbox = sprites["main"][0].getbbox()
                if not bbox or max(bbox[2] - bbox[0], bbox[3] - bbox[1]) < a.min_px:
                    if octant == 0:
                        skipped.append((name, ptype, "too small"))
                    continue
                final, scale = render(sprites, a.size)
                stem = f"{name}" if not octant else f"{name}_d{octant}"
                final.save(out / f"{stem}.png")
                cap = caption(name, ptype, sprites["kind"], octant)
                (out / f"{stem}.txt").write_text(cap, encoding="utf-8")
                rows.append({"file": f"{stem}.png", "name": name, "type": ptype, "kind": sprites["kind"],
                             "octant": octant, "tiles": sprites["tiles"], "upscale": round(scale, 2),
                             "state": "intact", "caption": cap})
                if octant == 0 and not a.no_frozen:
                    try:
                        fz = frozen_sprites(data, name, files)
                    except (ValueError, SystemExit, KeyError, IndexError, TypeError, OSError) as e:
                        fz = None
                        skipped.append((name, ptype, "frozen: " + str(e)[:70]))
                    if fz:
                        img, sc = render(fz, a.size)
                        cap = caption(name, ptype, fz["kind"], 0, "frozen")
                        img.save(out / f"{name}_frozen.png")
                        (out / f"{name}_frozen.txt").write_text(cap, encoding="utf-8")
                        rows.append({"file": f"{name}_frozen.png", "name": name, "type": ptype, "kind": fz["kind"],
                                     "octant": 0, "tiles": fz["tiles"], "upscale": round(sc, 2),
                                     "state": "frozen", "caption": cap})

    if not a.no_broken:
        seen = set()
        intact = {r["name"] for r in rows if r["state"] == "intact"}     # broken only where an intact pair exists
        for ptype in sorted(data):
            protos = data[ptype]
            if ptype in SKIP_TYPES or not isinstance(protos, dict):
                continue
            for name in sorted(protos):
                proto = protos[name]
                corpse = proto.get("corpse") if isinstance(proto, dict) else None
                if (not isinstance(corpse, str) or corpse in seen or name not in intact):
                    continue
                seen.add(corpse)
                try:
                    variants = broken_sprites(data, corpse)
                except (ValueError, SystemExit, KeyError, IndexError, TypeError, OSError) as e:
                    skipped.append((name, ptype, "broken: " + str(e)[:70]))
                    continue
                for i, sp in enumerate(variants, 1):
                    bbox = sp["main"][0].getbbox()
                    if not bbox or max(bbox[2] - bbox[0], bbox[3] - bbox[1]) < a.min_px:
                        continue
                    img, sc = render(sp, a.size)
                    stem = f"{name}_broken{i}"
                    cap = caption(name, ptype, gd.kind_of(ptype), 0, "broken")
                    img.save(out / f"{stem}.png")
                    (out / f"{stem}.txt").write_text(cap, encoding="utf-8")
                    rows.append({"file": f"{stem}.png", "name": name, "type": ptype, "kind": gd.kind_of(ptype),
                                 "octant": 0, "tiles": None, "upscale": round(sc, 2), "state": "broken",
                                 "variation": i, "caption": cap})

    with open(out / "metadata.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    (out / "skipped.txt").write_text("\n".join("\t".join(s) for s in skipped), encoding="utf-8")
    by_state = {st: sum(r["state"] == st for r in rows) for st in ("intact", "frozen", "broken")}
    print(f"{len(rows)} images from {len({r['name'] for r in rows})} entities {by_state}; {len(skipped)} skipped -> {out}")

    if a.sheet and rows:
        cols, S = 12, 128
        n = len(rows)
        sheet = Image.new("RGB", (cols * S, ((n + cols - 1) // cols) * S), BACKGROUND)
        for i, r in enumerate(rows):
            im = Image.open(out / r["file"]).resize((S, S), Image.LANCZOS)
            sheet.paste(im, ((i % cols) * S, (i // cols) * S))
        sheet.save(out / "contact_sheet.png")


if __name__ == "__main__":
    main()
