#!/usr/bin/env python3
"""Raw resources from a YAML spec: an ore (map resource, item, belt pictures, mining particles),
its plate, and its molten metal (a fluid), in the vanilla style.

    python tools/resource_kit.py render examples/gold/gold.yaml [--only icons,plate] [--quick]
    python tools/resource_kit.py pack   examples/gold/gold.yaml   # sheets, icons with mipmaps
    python tools/resource_kit.py look   examples/gold/gold.yaml   # contact sheet beside vanilla
    python tools/resource_kit.py mod    examples/gold/gold.yaml --mod mods/fa-gold
    python tools/resource_kit.py all    examples/gold/gold.yaml --mod mods/fa-gold

What vanilla does, and what this writes (measured from base/space-age, Factorio 2.1):
  * resource: one 1024 x 1024 sheet, 8 variations across, 8 stages down (richest first), each
    frame 128 px at scale 0.5 (2 x 2 tiles), cast shadows and a halo of sub-pixel dust baked in;
  * item icons: 64 px with 32, 16 and 8 px mipmaps side by side (120 x 64), content filling the
    square; ores get four variations used as belt pictures (FFF-297);
  * mining particles: four 32 px chips at scale 0.5, with black half-alpha shadows;
  * fluid: an icon plus base_color / flow_color for pipe windows and tanks.

Renders and the look sheet beside vanilla go to SPEC_DIR/build/ (ignored by git); a preview of
only the new sprites goes to SPEC_DIR/preview/.
"""
import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from kit import _spec_loader, find_blender, run  # noqa: E402
from kit_mod import game_version, lua  # noqa: E402
from spritesheet import contrast, highlights, sharpen  # noqa: E402

BUILD_PY = ROOT / "blender" / "resource_build.py"
MIP_SIZES = (64, 32, 16, 8)
TARGETS = ("sheet", "icons", "plate", "molten", "particles")


# ------------------------------------------------------------------------------------- spec
def load_spec(path):
    import yaml
    spec = yaml.load(Path(path).read_text(encoding="utf-8"), Loader=_spec_loader(yaml))
    if not isinstance(spec, dict) or "ore" not in spec:
        sys.exit(f"{path}: a resource spec needs at least name and ore")
    spec.setdefault("name", Path(path).stem)
    spec.setdefault("title", spec["name"].replace("-", " ").capitalize())
    spec["ore"].setdefault("name", f"{spec['name']}-ore")
    if "plate" in spec:
        spec["plate"].setdefault("name", f"{spec['name']}-plate")
    if "molten" in spec:
        spec["molten"].setdefault("name", f"molten-{spec['name']}")
    return spec


class Paths:
    def __init__(self, spec_path, spec):
        self.dir = Path(spec_path).resolve().parent
        self.build = self.dir / "build"
        self.json = self.build / f"{spec['name']}.spec.json"
        self.renders = self.build / "renders"
        self.packed = self.build / "packed"
        self.preview = self.dir / "preview"


# ------------------------------------------------------------------------------- image ops
def to_float(im):
    return np.asarray(im.convert("RGBA")).astype(np.float32) / 255.0


def to_image(arr):
    arr = arr.copy()
    arr[..., 3] = np.where(arr[..., 3] < 2 / 255, 0, arr[..., 3])
    arr[..., :3] = np.where(arr[..., 3:4] > 0, arr[..., :3], 0)
    return Image.fromarray((np.clip(arr, 0, 1) * 255 + 0.5).astype(np.uint8), "RGBA")


def resize_pm(arr, w, h):
    """Premultiplied-alpha Lanczos resize (no dark fringes from transparent black)."""
    arr = np.asarray(arr, np.float32)        # mode "F" reads the buffer as float32
    a = arr[..., 3:4]
    pm = np.ascontiguousarray(np.concatenate([arr[..., :3] * a, a], axis=2), np.float32)
    chans = [np.asarray(Image.fromarray(np.ascontiguousarray(pm[..., c]), mode="F").resize((w, h), Image.LANCZOS)) for c in range(4)]
    pm = np.stack(chans, axis=2)
    a = np.clip(pm[..., 3:4], 0, 1)
    rgb = np.where(a > 1e-6, np.clip(np.clip(pm[..., :3], 0, None) / np.maximum(a, 1e-6), 0, 1), 0)
    return np.concatenate([rgb, a], axis=2).astype(np.float32)


def alpha_bbox(arr, thr=0.03):
    ys, xs = np.nonzero(arr[..., 3] > thr)
    return xs.min(), xs.max() + 1, ys.min(), ys.max() + 1


def fit_square(arr, fill):
    """Crop a square around the content so its larger side covers `fill` of the square."""
    x0, x1, y0, y1 = alpha_bbox(arr)
    side = max(x1 - x0, y1 - y0) / fill
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    h, w = arr.shape[:2]
    pad = int(side) + 4
    big = np.zeros((h + 2 * pad, w + 2 * pad, 4), np.float32)
    big[pad:pad + h, pad:pad + w] = arr
    s = int(round(side))
    X, Y = int(round(cx - s / 2)) + pad, int(round(cy - s / 2)) + pad
    return big[Y:Y + s, X:X + s]


# sharpening per mip level: the small levels lose their edges to the filter, as in FFF-348 the
# artist re-paints them; an unsharp mask is the automatic stand-in
MIP_SHARPEN = {64: 0.35, 32: 0.6, 16: 0.7, 8: 0.5}


def icon_with_mips(arr, fill=62 / 64, highlight=0.0, cavity=0.0, edges=0.0):
    sq = fit_square(arr, fill)
    if cavity or edges:                      # at render scale: 3 px here is under 1 px at 64
        sq = contrast(sq, cavity, edges, sigma=6.0)
    sheet = np.zeros((64, sum(MIP_SIZES), 4), np.float32)
    x = 0
    for s in MIP_SIZES:
        lv = resize_pm(sq, s, s)
        lv = sharpen(lv, MIP_SHARPEN[s], 0.0)
        if highlight and s >= 32:
            lv = highlights(lv, highlight)
        sheet[:s, x:x + s] = lv
        x += s
    return sheet


def particle_pair(arr, size_px=14):
    """A 32 px chip with content about `size_px` wide, and its black half-alpha shadow, cast
    a few pixels east like vanilla's."""
    sq = fit_square(arr, 1.0)
    chip = resize_pm(sq, size_px, size_px)
    img = np.zeros((32, 32, 4), np.float32)
    o = (32 - size_px) // 2
    img[o:o + size_px, o:o + size_px] = sharpen(chip, 0.4, 0.0)
    a = img[..., 3]
    sh = np.zeros_like(a)
    for dx in range(1, 6):                     # smeared east, like a low sun
        sh[:, dx:] = np.maximum(sh[:, dx:], a[:, :-dx] * (1 - dx / 7))
    sh = np.roll(sh, 2, axis=0)
    shadow = np.dstack([np.zeros(a.shape + (3,), np.float32), np.clip(sh, 0, 1) * 0.5])
    return img, shadow


# ------------------------------------------------------------------------------- commands
def cmd_render(a, spec, P):
    P.build.mkdir(parents=True, exist_ok=True)
    P.json.write_text(json.dumps(spec, indent=2), encoding="utf-8")
    cmd = [find_blender(a.blender), "-b", "--factory-startup", "--python", str(BUILD_PY), "--",
           str(P.json), "--out", str(P.renders), "--only", a.only or ",".join(TARGETS)]
    if a.quick:
        cmd.append("--quick")
    code = run(cmd, quiet_prefixes=("[resource]", "[factorio-rig]", "Traceback", "  File", "    ", "Error"))
    if code != 0:
        sys.exit(f"render failed (exit {code})")


def ore_sheet(spec, P):
    """Downsample the supersampled sheet render and finish it like the paint-over would:
    a light unsharp mask and a Screen pass on the sunlit tops of the pieces."""
    im = Image.open(P.renders / "sheet.png")
    arr = resize_pm(to_float(im), im.width // 2, im.height // 2)
    ore = spec["ore"]
    arr = sharpen(arr, float(ore.get("sharpen", 0.35)), 0.0)
    arr = highlights(arr, float(ore.get("highlights", 0.35)))
    sp = P.renders / "sheet-shadow.png"
    if sp.exists():                          # black sun shadow under the pieces
        sh = Image.open(sp)
        sa = resize_pm(to_float(sh), sh.width // 2, sh.height // 2)[..., 3] * float(ore.get("shadow", 0.6))
        a = arr[..., 3]
        out_a = a + sa * (1 - a)
        rgb = arr[..., :3] * (a / np.maximum(out_a, 1e-6))[..., None]
        arr = np.dstack([rgb, out_a]).astype(np.float32)
    # vanilla frames never touch their edges (a neighbour tile's frame overlaps there): fade the
    # outer pixels of every frame to nothing
    edge = 4
    ramp = np.clip(np.minimum(np.arange(128), np.arange(128)[::-1]) / edge, 0, 1).astype(np.float32)
    window = np.tile(np.minimum.outer(ramp, ramp), (arr.shape[0] // 128, arr.shape[1] // 128))
    arr[..., 3] *= window
    return arr


def cmd_pack(a, spec, P):
    P.packed.mkdir(parents=True, exist_ok=True)
    ore = spec["ore"]
    done = []
    if (P.renders / "sheet.png").exists():
        to_image(ore_sheet(spec, P)).save(P.packed / f"{ore['name']}.png")
        done.append(f"{ore['name']}.png")
    for v in range(4):
        f = P.renders / f"icon-ore-{v}.png"
        if f.exists():
            out = f"{ore['name']}{'' if v == 0 else f'-{v}'}-icon.png"
            cav, edg = ore.get("icon_contrast", [0.0, 0.0])
            to_image(icon_with_mips(to_float(Image.open(f)), highlight=float(ore.get("icon_highlights", 0.25)),
                                    cavity=cav, edges=edg)).save(P.packed / out)
            done.append(out)
    if "plate" in spec and (P.renders / "icon-plate.png").exists():
        out = f"{spec['plate']['name']}-icon.png"
        pl = spec["plate"]
        cav, edg = pl.get("icon_contrast", [0.0, 0.0])
        to_image(icon_with_mips(to_float(Image.open(P.renders / "icon-plate.png")),
                                highlight=float(pl.get("icon_highlights", 0.0)), cavity=cav, edges=edg)) \
            .save(P.packed / out)
        done.append(out)
    if "molten" in spec and (P.renders / "icon-molten.png").exists():
        out = f"{spec['molten']['name']}-icon.png"
        to_image(icon_with_mips(to_float(Image.open(P.renders / "icon-molten.png")))).save(P.packed / out)
        done.append(out)
    for i in range(4):
        f = P.renders / f"particle-{i}.png"
        if f.exists():
            chip, shadow = particle_pair(to_float(Image.open(f)))
            to_image(chip).save(P.packed / f"{ore['name']}-particle-{i + 1}.png")
            to_image(shadow).save(P.packed / f"{ore['name']}-particle-shadow-{i + 1}.png")
            done.append(f"{ore['name']}-particle-{i + 1}.png")
    print(f"packed {len(done)} files into {P.packed}")
    report = sheet_report(P.packed / f"{ore['name']}.png") if (P.packed / f"{ore['name']}.png").exists() else None
    if report:
        print(report)


def sheet_report(path):
    """Coverage per stage beside vanilla's measured numbers (iron and copper ore, 2.1)."""
    a = to_float(Image.open(path))
    al = a[..., 3]
    lines = ["stage  solid  (vanilla)   dust+shadow (vanilla)"]
    van_solid = [0.23, 0.20, 0.16, 0.13, 0.11, 0.09, 0.05, 0.03]
    for r in range(8):
        band = al[128 * r:128 * r + 128]
        solid = (band > 240 / 255).mean()
        semi = ((band > 0) & (band <= 240 / 255)).mean()
        lines.append(f"  {r}    {solid:.3f}  ({van_solid[r]:.2f})      {semi:.3f}   (0.26-0.30)")
    rgb = a[..., :3][al > 0.94]
    lum = rgb @ np.array([0.299, 0.587, 0.114], np.float32) * 255
    p5, p50, p95 = np.percentile(lum, [5, 50, 95])
    lines.append(f"solid luminance p5/50/95: {p5:.0f}/{p50:.0f}/{p95:.0f} "
                 "(vanilla iron 32/94/200, copper 40/121/220)")
    return "\n".join(lines)


def vanilla_data():
    try:
        import ingame_shot
        return ingame_shot.find_data_dir(ingame_shot.find_factorio(None))
    except BaseException:
        return None


def contact_sheet(spec, P, data):
    """New icons with their mipmaps, resource frames at 1:1 and 3x on a dirt colour, and a patch
    tiled like the game draws it. With `data` (the game's data folder) vanilla iron and copper
    sit beside each row; without it the sheet shows only the new sprites."""
    ore = spec["ore"]
    bg = (78, 66, 48, 255)
    van = (lambda p: (data / p) if data else None)
    new = lambda f: P.packed / f  # noqa: E731
    rows = []

    def icon_row(items):
        items = [i for i in items if i is not None]
        row = Image.new("RGBA", (len(items) * 266, 280), (52, 52, 52, 255))
        for i, path in enumerate(items):
            if not Path(path).exists():
                continue
            im = Image.open(path).convert("RGBA")
            row.alpha_composite(im.crop((0, 0, 64, 64)).resize((192, 192), Image.NEAREST), (i * 266 + 8, 8))
            x = i * 266 + 8
            for ox, s in ((0, 64), (64, 32), (96, 16), (112, 8)):
                row.alpha_composite(im.crop((ox, 0, ox + s, s)), (x, 210))
                x += s + 6
        return row

    rows.append(icon_row([van("base/graphics/icons/iron-ore.png"), van("base/graphics/icons/copper-ore.png"),
                          new(f"{ore['name']}-icon.png"), new(f"{ore['name']}-1-icon.png"),
                          new(f"{ore['name']}-2-icon.png"), new(f"{ore['name']}-3-icon.png")]))
    rows.append(icon_row([van("base/graphics/icons/iron-plate.png"), van("base/graphics/icons/copper-plate.png"),
                          new(f"{spec.get('plate', {}).get('name', '-')}-icon.png"),
                          van("space-age/graphics/icons/fluid/molten-iron.png"),
                          van("space-age/graphics/icons/fluid/molten-copper.png"),
                          new(f"{spec.get('molten', {}).get('name', '-')}-icon.png")]))
    sheets = [p for p in (van("base/graphics/entity/iron-ore/iron-ore.png"),
                          van("base/graphics/entity/copper-ore/copper-ore.png"), new(f"{ore['name']}.png"))
              if p is not None and Path(p).exists()]
    # stage 0, 3 and 6 of variation 2: whole frame at 1:1, centre at 3x
    fr = Image.new("RGBA", (len(sheets) * 3 * 140 + 20, 420), (52, 52, 52, 255))
    for i, path in enumerate(sheets):
        sh = Image.open(path).convert("RGBA")
        for j, st in enumerate((0, 3, 6)):
            f = sh.crop((256, 128 * st, 384, 128 * st + 128))
            g = Image.new("RGBA", f.size, bg)
            g.alpha_composite(f)
            x = 10 + (i * 3 + j) * 140
            fr.alpha_composite(g, (x, 10))
            fr.alpha_composite(g.crop((24, 24, 104, 104)).resize((240, 240), Image.NEAREST).crop((0, 0, 128, 240)),
                               (x, 150))
    rows.append(fr)
    # a patch drawn like the game: every tile draws a 2x2-tile frame, richer toward the middle
    patch = Image.new("RGBA", (len(sheets) * 370 + 10, 380), (52, 52, 52, 255))
    for i, path in enumerate(sheets):
        sh = Image.open(path).convert("RGBA")
        p = Image.new("RGBA", (360, 360), bg)
        rng = np.random.default_rng(3)
        for ty in range(-1, 11):
            for tx in range(-1, 11):
                st = int(np.clip(np.hypot(tx - 4.5, ty - 4.5) * 1.25, 0, 7))
                var = int(rng.integers(0, 8))
                f = sh.crop((128 * var, 128 * st, 128 * var + 128, 128 * st + 128)).resize((64, 64), Image.LANCZOS)
                p.alpha_composite(f, (tx * 32 + 4, ty * 32 + 4))
        patch.alpha_composite(p, (10 + i * 370, 10))
    rows.append(patch)
    W = max(r.width for r in rows)
    out = Image.new("RGBA", (W, sum(r.height for r in rows)), (52, 52, 52, 255))
    y = 0
    for r in rows:
        out.alpha_composite(r, (0, y))
        y += r.height
    return out


def cmd_look(a, spec, P):
    """build/look/NAME-look.png beside vanilla (read from the local install, never committed) and
    preview/NAME-preview.png with only the new sprites."""
    data = vanilla_data()
    look = P.build / "look" / f"{spec['name']}-look.png"
    look.parent.mkdir(parents=True, exist_ok=True)
    if data:
        contact_sheet(spec, P, data).save(look)
        print(f"wrote {look} (beside vanilla; stays in build/)")
    P.preview.mkdir(parents=True, exist_ok=True)
    prev = P.preview / f"{spec['name']}-preview.png"
    contact_sheet(spec, P, None).save(prev)
    print(f"wrote {prev}")
    return look


# ------------------------------------------------------------------------------------ mod
def lua_color(c):
    if isinstance(c, str):
        h = c.lstrip("#")
        c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return "{r = %.3f, g = %.3f, b = %.3f}" % tuple(c[:3])


def write_mod(spec, P, mod):
    mod = Path(mod)
    mod_name = mod.name
    ore, plate, mol = spec["ore"], spec.get("plate"), spec.get("molten")
    on, title = ore["name"], spec["title"]
    gfx = mod / "graphics"
    files = {
        f"{on}.png": gfx / "entity" / on / f"{on}.png",
        f"{on}-icon.png": gfx / "icons" / f"{on}.png",
    }
    for v in (1, 2, 3):
        files[f"{on}-{v}-icon.png"] = gfx / "icons" / f"{on}-{v}.png"
    for i in range(1, 5):
        files[f"{on}-particle-{i}.png"] = gfx / "particle" / f"{on}-particle" / f"{on}-particle-{i}.png"
        files[f"{on}-particle-shadow-{i}.png"] = gfx / "particle" / f"{on}-particle" / f"{on}-particle-shadow-{i}.png"
    if plate:
        files[f"{plate['name']}-icon.png"] = gfx / "icons" / f"{plate['name']}.png"
    if mol:
        files[f"{mol['name']}-icon.png"] = gfx / "icons" / "fluid" / f"{mol['name']}.png"
    missing = [k for k in files if not (P.packed / k).exists()]
    if missing:
        sys.exit(f"missing packed files (run render and pack first): {', '.join(missing)}")
    for src, dst in files.items():
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes((P.packed / src).read_bytes())

    info = {"name": mod_name, "version": spec.get("version", "0.1.0"),
            "title": f"{title} (factorio-art kit)", "author": "factorio-art kit",
            "factorio_version": game_version(),
            "description": f"{title} ore, plate and molten {spec['name']}, made with the factorio-art kit.",
            "dependencies": ["base >= 2.0", "? space-age"]}
    (mod / "info.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")

    G = f"__{mod_name}__/graphics/"
    letter = spec.get("letter", title[0].upper())
    auto = ore.get("autoplace", {})
    pics = ",\n      ".join(
        f'{{size = 64, filename = "{G}icons/{on}{"" if v == 0 else f"-{v}"}.png", scale = 0.5, mipmap_count = 4}}'
        for v in range(4))
    parts = ",\n    ".join(
        f'{{filename = "{G}particle/{on}-particle/{on}-particle-{i}.png", priority = "extra-high", '
        f'width = 32, height = 32, scale = 0.5}}' for i in range(1, 5))
    shadows = ",\n    ".join(
        f'{{filename = "{G}particle/{on}-particle/{on}-particle-shadow-{i}.png", priority = "extra-high", '
        f'width = 32, height = 32, scale = 0.5}}' for i in range(1, 5))
    L = []
    L.append(f"""-- Generated by tools/resource_kit.py from {Path(spec['_spec']).as_posix()}; rerun `mod` to update.
local resource_autoplace = require("resource-autoplace")
local item_sounds = require("__base__.prototypes.item_sounds")
local tile_sounds = require("__base__.prototypes.tile.tile-sounds")

resource_autoplace.initialize_patch_set("{on}", {lua(bool(auto.get('starting_area', False)))})

local particle = table.deepcopy(data.raw["optimized-particle"]["iron-ore-particle"])
particle.name = "{on}-particle"
particle.pictures = {{
    {parts}
}}
particle.shadows = {{
    {shadows}
}}

data:extend({{
  {{
    type = "autoplace-control",
    name = "{on}",
    localised_name = {{"", "[entity={on}] ", {{"entity-name.{on}"}}}},
    richness = true,
    order = "a-z[{on}]",
    category = "resource"
  }},
  particle,
  {{
    type = "resource",
    name = "{on}",
    icon = "{G}icons/{on}.png",
    flags = {{"placeable-neutral"}},
    order = "a-b-z[{on}]",
    tree_removal_probability = 0.8,
    tree_removal_max_distance = 32 * 32,
    minable = {{mining_particle = "{on}-particle", mining_time = {lua(float(ore.get('mining_time', 1.0)))}, result = "{on}"}},
    walking_sound = tile_sounds.walking.ore,
    driving_sound = tile_sounds.driving.stone,
    collision_box = {{{{-0.1, -0.1}}, {{0.1, 0.1}}}},
    selection_box = {{{{-0.5, -0.5}}, {{0.5, 0.5}}}},
    autoplace = resource_autoplace.resource_autoplace_settings
    {{
      name = "{on}",
      order = "z",
      base_density = {lua(float(auto.get('base_density', 4)))},
      base_spots_per_km2 = {lua(float(auto.get('spots_per_km2', 1.5)))},
      has_starting_area_placement = {lua(bool(auto.get('starting_area', False)))},
      regular_rq_factor_multiplier = 1.0,
      starting_rq_factor_multiplier = 1.0,
      candidate_spot_count = 22
    }},
    stage_counts = {{15000, 9500, 5500, 2900, 1300, 400, 150, 80}},
    stages =
    {{
      sheet =
      {{
        filename = "{G}entity/{on}/{on}.png",
        priority = "extra-high",
        size = 128,
        frame_count = 8,
        variation_count = 8,
        scale = 0.5
      }}
    }},
    map_color = {lua_color(ore.get('map_color', ore['palette']['mid']))},
    mining_visualisation_tint = {lua_color(ore.get('mining_tint', ore['palette']['bright']))}
  }},
  {{
    type = "item",
    name = "{on}",
    icon = "{G}icons/{on}.png",
    pictures =
    {{
      {pics}
    }},
    subgroup = "raw-resource",
    color_hint = {{text = "{letter}"}},
    order = "z[{on}]",
    inventory_move_sound = item_sounds.resource_inventory_move,
    pick_sound = item_sounds.resource_inventory_pickup,
    drop_sound = item_sounds.resource_inventory_move,
    stack_size = 50,
    weight = 2 * kg
  }},""")
    if plate:
        pn = plate["name"]
        L.append(f"""  {{
    type = "item",
    name = "{pn}",
    icon = "{G}icons/{pn}.png",
    subgroup = "raw-material",
    color_hint = {{text = "{letter}"}},
    order = "a[smelting]-z[{pn}]",
    inventory_move_sound = item_sounds.metal_small_inventory_move,
    pick_sound = item_sounds.metal_small_inventory_pickup,
    drop_sound = item_sounds.metal_small_inventory_move,
    stack_size = 100
  }},
  {{
    type = "recipe",
    name = "{pn}",
    categories = {{"smelting"}},
    auto_recycle = false,
    energy_required = {lua(float(plate.get('smelting_time', 3.2)))},
    ingredients = {{{{type = "item", name = "{on}", amount = 1}}}},
    results = {{{{type = "item", name = "{pn}", amount = 1}}}},
    allow_productivity = true
  }},""")
    if mol:
        mn = mol["name"]
        L.append(f"""  {{
    type = "fluid",
    name = "{mn}",
    icon = "{G}icons/fluid/{mn}.png",
    subgroup = "fluid",
    order = "b[new-fluid]-z[{mn}]",
    default_temperature = {int(mol.get('temperature', 1100))},
    base_color = {lua_color(mol['base_color'])},
    flow_color = {lua_color(mol['flow_color'])},
    draw_as_glow = true,
    auto_barrel = false
  }},""")
    L.append("})\n")
    if mol:
        mn = mol["name"]
        cast = f"""
  {{
    type = "recipe",
    name = "casting-{spec['name']}",
    categories = {{"metallurgy"}},
    subgroup = "vulcanus-processes",
    order = "b[casting]-z[casting-{spec['name']}]",
    icons = {{{{icon = "{G}icons/{plate['name']}.png"}}, {{icon = "{G}icons/fluid/{mn}.png", scale = 0.3, shift = {{-8, -8}}}}}},
    enabled = true,
    ingredients = {{{{type = "fluid", name = "{mn}", amount = 20, fluidbox_multiplier = 10}}}},
    energy_required = 3.2,
    allow_decomposition = false,
    results = {{{{type = "item", name = "{plate['name']}", amount = 2}}}},
    allow_productivity = true,
    auto_recycle = false
  }}""" if plate else ""
        L.append(f"""-- With Space Age the foundry melts the ore and casts plates, like iron and copper on Vulcanus.
if mods["space-age"] then
  data:extend({{
  {{
    type = "recipe",
    name = "{on}-melting",
    categories = {{"metallurgy"}},
    subgroup = "vulcanus-processes",
    order = "a[melting]-z[{on}-melting]",
    icons = {{{{icon = "{G}icons/fluid/{mn}.png"}}, {{icon = "{G}icons/{on}.png", scale = 0.3, shift = {{-8, -8}}}}}},
    auto_recycle = false,
    enabled = true,
    ingredients = {{{{type = "item", name = "{on}", amount = 50}}, {{type = "item", name = "calcite", amount = 1}}}},
    energy_required = 32,
    results = {{{{type = "fluid", name = "{mn}", amount = 500}}}},
    allow_productivity = true,
    main_product = "{mn}"
  }},{cast}
  }})
end
""")
    L.append(f"""-- Nauvis generates the ore: map generation only places resources the planet lists.
local nauvis = data.raw.planet and data.raw.planet.nauvis
if nauvis and nauvis.map_gen_settings then
  local mg = nauvis.map_gen_settings
  mg.autoplace_controls = mg.autoplace_controls or {{}}
  mg.autoplace_controls["{on}"] = {{}}
  mg.autoplace_settings = mg.autoplace_settings or {{}}
  mg.autoplace_settings.entity = mg.autoplace_settings.entity or {{settings = {{}}}}
  mg.autoplace_settings.entity.settings["{on}"] = {{}}
end
""")
    (mod / "data.lua").write_text("\n".join(L), encoding="utf-8")
    loc = ["[entity-name]", f"{on}={title} ore", "", "[item-name]", f"{on}={title} ore"]
    if plate:
        loc += [f"{plate['name']}={title} plate"]
    if mol:
        loc += ["", "[fluid-name]", f"{mol['name']}=Molten {spec['name']}"]
    loc += ["", "[autoplace-control-names]", f"{on}={title} ore", "", "[recipe-name]",
            f"{on}-melting={title} ore melting"]
    if plate and mol:
        loc += [f"casting-{spec['name']}=Casting {spec['name']}"]
    (mod / "locale" / "en").mkdir(parents=True, exist_ok=True)
    (mod / "locale" / "en" / "locale.cfg").write_text("\n".join(loc) + "\n", encoding="utf-8")
    print(f"wrote mod {mod} ({len(files)} graphics files)")


def cmd_mod(a, spec, P):
    if not a.mod:
        sys.exit("pass --mod MOD_FOLDER")
    write_mod(spec, P, a.mod)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("render", "pack", "look", "mod", "all"))
    ap.add_argument("spec")
    ap.add_argument("--mod", help="mod folder to write (mod, all)")
    ap.add_argument("--only", help=f"render only these targets, comma-separated ({', '.join(TARGETS)})")
    ap.add_argument("--quick", action="store_true", help="few samples, for a first look")
    ap.add_argument("--blender", help="path to blender (default: BLENDER_EXE, PATH, usual folders)")
    a = ap.parse_args(argv)
    spec = load_spec(a.spec)
    spec["_spec"] = os.path.relpath(Path(a.spec).resolve(), ROOT)
    P = Paths(a.spec, spec)
    if a.command in ("render", "all"):
        cmd_render(a, spec, P)
    if a.command in ("pack", "all"):
        cmd_pack(a, spec, P)
    if a.command in ("look", "all"):
        cmd_look(a, spec, P)
    if a.command == "mod" or (a.command == "all" and a.mod):
        cmd_mod(a, spec, P)


if __name__ == "__main__":
    main()
