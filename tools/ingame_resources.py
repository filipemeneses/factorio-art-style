#!/usr/bin/env python3
"""In-game check for raw resources: your ore patch, belt items and molten metal beside vanilla's.

    python tools/ingame_resources.py mods/fa-gold --column gold-ore:gold-plate:molten-gold \
        --out examples/gold/ingame

Each column is ORE[:PLATE[:FLUID]]. Iron and copper (with their plates and, with Space Age,
their molten metals) are placed first as peers unless --no-peers. For every column the scenario
lays a round patch whose amount falls from the middle out (all eight stages), a compressed belt
with the ore on one lane and the plate on the other, loose items, and a storage tank of the fluid.

Saves day.png, night.png, alt.png (alt-mode: fluid icons on the tanks), patches.png (each patch
cropped side by side, day over night) and report.md: per patch, how much of it the ore covers
and its colour against bare ground, next to the peers. Uses the same throwaway profile and
launcher as tools/ingame_shot.py, so your own saves and settings are never touched.
"""
import argparse
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ingame_shot as ig  # noqa: E402
from spritesheet import chroma  # noqa: E402

PEERS = ["iron-ore:iron-plate:molten-iron", "copper-ore:copper-plate:molten-copper"]


def build_profile(work, data_dir, game_version, args, mod_info):
    write, mods = work / "write", work / "mods"
    write.mkdir(parents=True)
    mods.mkdir()
    (work / "config.ini").write_text(
        f"[path]\nread-data={data_dir.as_posix()}\nwrite-data={write.as_posix()}\n", encoding="utf-8")
    ig.copy_mod(Path(args.mod), mods)
    harness = mods / f"{ig.HARNESS_MOD}_0.1.0"
    scen = harness / "scenarios" / "shot"
    scen.mkdir(parents=True)
    (harness / "info.json").write_text(json.dumps({
        "name": ig.HARNESS_MOD, "version": "0.1.0", "title": "factorio-art-style in-game resource harness",
        "author": "factorio-art-style", "factorio_version": ".".join(game_version.split(".")[:2]),
        "dependencies": ["base"]}, indent=2))
    shutil.copy(ig.HARNESS / "resources.lua", scen / "control.lua")
    (scen / "description.json").write_text('{ "order": "a", "multiplayer-compatible": false }')
    columns = []
    for c in ([] if args.no_peers else PEERS) + args.column:
        parts = (c.split(":") + [None, None])[:3]
        columns.append({k: v for k, v in zip(("ore", "plate", "fluid"), parts) if v})
    config = {"columns": columns, "tile": args.tile, "zoom": args.zoom, "warmup": args.warmup,
              "out_prefix": ig.HARNESS_MOD + "/"}
    (scen / "config.lua").write_text("return " + ig.lua(config) + "\n", encoding="utf-8")
    enabled = set() if args.no_space_age else {"space-age", "quality", "elevated-rails"}
    entries = [{"name": "base", "enabled": True}]
    entries += [{"name": m, "enabled": m in enabled} for m in ig.BUILTIN_MODS]
    entries += [{"name": n, "enabled": True} for n in (mod_info["name"], ig.HARNESS_MOD)]
    (mods / "mod-list.json").write_text(json.dumps({"mods": entries}, indent=2))
    return write, mods


def box_px(box, layout):
    fx0, fy0 = layout["frame"][0], layout["frame"][1]
    ppt = layout["ppt"]
    return [int(round((box[0] - fx0) * ppt)), int(round((box[1] - fy0) * ppt)),
            int(round((box[2] - fx0) * ppt)), int(round((box[3] - fy0) * ppt))]


def measure(day, ground, layout):
    D = np.asarray(Image.open(day).convert("RGB")).astype(np.float32) / 255
    G = np.asarray(Image.open(ground).convert("RGB")).astype(np.float32) / 255
    rows = []
    for c in layout["columns"]:
        x0, y0, x1, y1 = box_px(c["patch"], layout)
        d, g = D[y0:y1, x0:x1], G[y0:y1, x0:x1]
        diff = np.abs(d - g).max(axis=2)
        ore = diff > 0.08
        lum = d @ np.array([0.2126, 0.7152, 0.0722], np.float32)
        glum = g @ np.array([0.2126, 0.7152, 0.0722], np.float32)
        darker = ore & (lum < glum - 0.04)
        lighter = ore & (lum >= glum - 0.04)
        px = d[lighter] if lighter.any() else d.reshape(-1, 3)[:1]
        l = lum[lighter] if lighter.any() else np.zeros(1)
        rows.append({
            "ore": c["ore"], "cover": float(ore.mean()), "shadow": float(darker.mean()),
            "mean": tuple(int(v) for v in px.mean(0) * 255),
            "lum": tuple(float(v) for v in np.percentile(l, [5, 50, 95])),
            "chroma": float(chroma(px).mean()) if lighter.any() else 0.0,
        })
    return rows


def write_report(path, rows, mod):
    L = [f"# In-game resource check: {mod}", "",
         "Patch pixels that differ from bare ground. `lit` are the ore pixels at or above ground",
         "brightness; `shadow` the darker ones (cast shadows, dark dust, crevices).", "",
         "| ore | covered | shadow | lit mean RGB | lit luminance p5/50/95 | chroma |",
         "|---|---|---|---|---|---|"]
    for r in rows:
        L.append(f"| {r['ore']} | {r['cover']:.1%} | {r['shadow']:.1%} | {r['mean']} | "
                 f"{r['lum'][0]:.2f} / {r['lum'][1]:.2f} / {r['lum'][2]:.2f} | {r['chroma']:.1f} |")
    Path(path).write_text("\n".join(L) + "\n", encoding="utf-8")
    return "\n".join(L)


def patches_sheet(out, layout):
    day = Image.open(out / "day.png").convert("RGB")
    night = Image.open(out / "night.png").convert("RGB")
    crops = []
    for c in layout["columns"]:
        x0, y0, x1, y1 = box_px(c["patch"], layout)
        y1 = box_px(c["tank"], layout)[3]
        crops.append((day.crop((x0, y0, x1, y1)), night.crop((x0, y0, x1, y1))))
    w = sum(d.width for d, _ in crops) + 8 * (len(crops) + 1)
    h = crops[0][0].height * 2 + 24
    sheet = Image.new("RGB", (w, h), (40, 40, 40))
    x = 8
    for d, n in crops:
        sheet.paste(d, (x, 8))
        sheet.paste(n, (x, 16 + d.height))
        x += d.width + 8
    sheet.save(out / "patches.png")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    ap.add_argument("mod", help="mod folder (with info.json)")
    ap.add_argument("--column", action="append", default=[], help="ORE[:PLATE[:FLUID]] to place (repeatable)")
    ap.add_argument("--out", help="output folder (default: ingame/<mod name>)")
    ap.add_argument("--no-peers", action="store_true", help="skip the iron and copper columns")
    ap.add_argument("--no-space-age", action="store_true", help="base game only (no vanilla molten metals)")
    ap.add_argument("--tile", default="dirt-4", help="ground tile")
    ap.add_argument("--zoom", type=float, default=2.0, help="2 = 64 px/tile = 1:1 with HR sprites")
    ap.add_argument("--warmup", type=int, default=420, help="ticks to fill the belts before the shots")
    ap.add_argument("--factorio", help="path to the factorio executable (default: auto-detect)")
    ap.add_argument("--window", default="1280x720")
    ap.add_argument("--timeout", type=int, default=300)
    args = ap.parse_args()

    mod_info = ig.read_info(Path(args.mod))
    out = Path(args.out or Path("ingame") / mod_info["name"])
    exe = ig.find_factorio(args.factorio)
    data_dir = ig.find_data_dir(exe)
    game_version = json.loads((data_dir / "base" / "info.json").read_text())["version"]
    print(f"Factorio {game_version}: {exe}")
    work = Path(tempfile.mkdtemp(prefix="fa-ingame-"))
    try:
        write, mods = build_profile(work, data_dir, game_version, args, mod_info)
        print(f"Throwaway profile: {work}\nLaunching the game (a window opens for about half a minute)...")
        run_args = argparse.Namespace(window=args.window, timeout=args.timeout, frames=0, night_frames=False)
        src, failure = ig.run_game(exe, work, write, mods, run_args)
        if failure:
            print("FAILED: " + failure)
            return 2
        out.mkdir(parents=True, exist_ok=True)
        for name in ("day.png", "night.png", "alt.png", "layout.json"):
            if (src / name).exists():
                shutil.copy(src / name, out / name)
        layout = json.loads((src / "layout.json").read_text(encoding="utf-8"))
        patches_sheet(out, layout)
        rows = measure(out / "day.png", src / "ground.png", layout)
        print(write_report(out / "report.md", rows, mod_info["name"]))
        if layout.get("errors"):
            print("scenario errors:", *layout["errors"], sep="\n  ")
        print(f"Saved day.png, night.png, alt.png, patches.png, report.md to {out}")
        return 1 if isinstance(layout.get("errors"), list) and layout["errors"] else 0
    finally:
        for _ in range(5):
            try:
                shutil.rmtree(work)
                break
            except OSError:
                time.sleep(1.5)


if __name__ == "__main__":
    sys.exit(main())
