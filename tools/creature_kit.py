#!/usr/bin/env python3
"""Creatures from a YAML spec: a jointed arthropod modelled, animated and rendered in Blender,
packed into vanilla-style unit sheets, and written out as a mod with tiers and a behaviour.

    python tools/creature_kit.py new    examples/my-bug/my_bug.yaml [--legs 3] [--ref examples/my-bug]
    python tools/creature_kit.py render examples/arc-mite/arc_mite.yaml [--only run,feed] [--quick]
    python tools/creature_kit.py pack   examples/arc-mite/arc_mite.yaml --mod mods/fa-arc-mite
    python tools/creature_kit.py look   examples/arc-mite/arc_mite.yaml   # beside vanilla units
    python tools/creature_kit.py mod    examples/arc-mite/arc_mite.yaml --mod mods/fa-arc-mite
    python tools/creature_kit.py all    examples/arc-mite/arc_mite.yaml --mod mods/fa-arc-mite

What vanilla does, and what this writes (base/space-age, Factorio 2.1):
  * a unit's run_animation: 16 directions x 16 frames (biter) or 21 (wriggler), layers main,
    tint mask(s) and shadow; one sheet serves every tier at a different scale and tint, drawn
    from the biggest tier down (a small biter shows its sheet at scale 0.25, 128 px per tile);
  * distance_per_frame = stride / frames, so the feet don't slide (FFF-268);
  * a corpse whose animation is the death clip, 16 directions, ending on the body;
  * icons 64 px with 32, 16 and 8 px mipmaps side by side (120 x 64).
Clips here: run (unit), feed (latched on a pole: one variation per direction), death (corpse),
nest (the spawn mound, rendered at 64 px per tile like a building, variations by turning it).
A glow layer (draw_as_glow) carries the creature's own light and its arcs, tinted per tier.

The behaviour comes from tools/creature_behaviors/BEHAVIOR.lua (spec `behavior.type`), copied
into the mod as control.lua with a generated config.lua. Renders and the look sheet go to
SPEC_DIR/build/ (ignored by git); previews of the new sprites go to SPEC_DIR/preview/.
`new` writes a starter spec that builds as written (tools/creature_new.py).
"""
import argparse
import json
import re
import shutil
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from kit import LOG, _spec_loader, close_log, done_line, find_blender, open_log, run  # noqa: E402
from kit_mod import game_version  # noqa: E402
from resource_kit import icon_with_mips, to_float, to_image  # noqa: E402

BUILD_PY = ROOT / "blender" / "creature_build.py"
PACKER = HERE / "spritesheet.py"
BEHAVIORS = HERE / "creature_behaviors"
VANILLA = None
CLIPS = ("run", "feed", "death", "nest")
TARGETS = CLIPS + ("icons",)
LAYER_KINDS = ("main", "mask", "glow", "shadow")
# packer options for creatures, see `pack:` in the spec to override. Contrast radius is in
# sheet pixels: these sheets have twice the pixels per tile of a building's. Their renders write
# no form passes: the contrast masks follow the image, as they were tuned.
PACK_DEFAULTS = {"highlights": 0.5, "cavity": 0.8, "edges": 0.35, "contrast_radius": 4.0, "clarity": 0.2,
                 "masks": "image"}
PACK_KEYS = ("highlights", "sharpen", "clarity", "cavity", "edges", "contrast_radius")


# ------------------------------------------------------------------------------------- spec
def parse_power(v):
    """'300kW', '1.2MW', 300000 -> watts."""
    if isinstance(v, (int, float)):
        return float(v)
    m = re.fullmatch(r"\s*([\d.]+)\s*([kMG]?)W\s*", str(v))
    if not m:
        sys.exit(f"cannot read power '{v}' (use e.g. 300kW or 1.2MW)")
    return float(m.group(1)) * {"": 1, "k": 1e3, "M": 1e6, "G": 1e9}[m.group(2)]


def load_spec(path):
    import yaml
    spec = yaml.load(Path(path).read_text(encoding="utf-8"), Loader=_spec_loader(yaml))
    if not isinstance(spec, dict) or "tiers" not in spec:
        sys.exit(f"{path}: a creature spec needs at least name and tiers")
    spec.setdefault("name", Path(path).stem.replace("_", "-"))
    spec.setdefault("title", spec["name"].replace("-", " ").capitalize())
    for t in spec["tiers"]:
        if "name" not in t:
            sys.exit(f"{path}: every tier needs a name")
        t.setdefault("scale", 1.0)
        t.setdefault("health", 30)
        t.setdefault("speed", 0.05)
        t["drain_w"] = parse_power(t.get("drain", "300kW"))
    for part in ("body", "nest"):                  # generated meshes are relative to the spec
        m = (spec.get(part) or {}).get("mesh")
        if m and m.get("file"):
            f = Path(m["file"])
            m["file"] = str(f if f.is_absolute() else (Path(path).resolve().parent / f).resolve())
    return spec


class Paths:
    def __init__(self, spec_path, spec):
        self.dir = Path(spec_path).resolve().parent
        self.build = self.dir / "build"
        self.json = self.build / f"{spec['name']}.spec.json"
        self.renders = self.build / "renders"
        self.blend = self.build / f"{spec['name']}.blend"
        self.preview = self.dir / "preview"


def mod_paths(mod, spec):
    mod = Path(mod)
    return mod, mod.name, mod / "graphics" / "entity" / spec["name"], mod / "graphics" / "icons"


# ----------------------------------------------------------------------------------- render
def cmd_render(a, spec, P):
    P.build.mkdir(parents=True, exist_ok=True)
    P.json.write_text(json.dumps(spec, indent=1), encoding="utf-8")
    cmd = [find_blender(a.blender), "-b", "--factory-startup", "--python", str(BUILD_PY), "--",
           str(P.json), "--out", str(P.renders), "--only", a.only or ",".join(TARGETS),
           "--blend", str(P.blend)]
    if a.quick:
        cmd.append("--quick")
    code = run(cmd, quiet_prefixes=("[creature]", "[factorio-rig]", "Traceback", "Error", "SpecError"))
    if code != 0:
        sys.exit(f"render failed (exit {code})")


def creature_info(P):
    path = P.renders / "creature.json"
    if not path.exists():
        sys.exit(f"{path} is missing: run `render` first")
    return json.loads(path.read_text(encoding="utf-8"))


# ------------------------------------------------------------------------------------- pack
def pack_options(spec):
    opts = dict(PACK_DEFAULTS)
    for key, val in (spec.get("pack") or {}).items():
        if key not in PACK_KEYS:
            sys.exit(f"pack: unknown option '{key}' ({', '.join(PACK_KEYS)})")
        opts[key] = val
    return opts


def composite_icon(render_dir):
    """Main pass with the glow added on top, like the game draws a glowing sprite."""
    main = to_float(Image.open(render_dir / "main" / "0" / "0000.png"))
    glow_p = render_dir / "glow" / "0" / "0000.png"
    if glow_p.exists():
        g = np.asarray(Image.open(glow_p).convert("RGB")).astype(np.float32) / 255.0
        main[..., :3] = main[..., :3] * main[..., 3:4] + g
        a = np.maximum(main[..., 3], np.clip(g.max(-1) * 1.5, 0, 1))
        main[..., :3] = np.where(a[..., None] > 0, main[..., :3] / np.maximum(a[..., None], 1e-4), 0)
        main[..., 3] = a
    return main


def cmd_pack(a, spec, P):
    if not a.mod:
        sys.exit("pack: pass --mod MOD_DIR")
    mod, mod_name, gfx, icons = mod_paths(a.mod, spec)
    gfx.mkdir(parents=True, exist_ok=True)
    icons.mkdir(parents=True, exist_ok=True)
    P.preview.mkdir(parents=True, exist_ok=True)
    info = creature_info(P)
    if info.get("quick"):
        print("pack: the renders are --quick (4 directions); render again without it for the mod")
    for clip in CLIPS:
        rdir = P.renders / clip
        if not (rdir / "manifest.json").exists():
            continue
        cmd = [sys.executable, str(PACKER), str(rdir), "--out", str(gfx), "--name", f"{spec['name']}-{clip}",
               "--mod-path", f"__{mod_name}__/graphics/entity/{spec['name']}",
               "--preview-dir", str(P.build / "packed-preview" / clip), "--no-html"]
        for key, val in pack_options(spec).items():
            cmd += [f"--{key.replace('_', '-')}", str(val)]
        code = run(cmd)
        if code != 0:
            sys.exit(f"pack {clip} failed (exit {code})")
        # the packer's graphics_set Lua is for buildings; the mod builds unit graphics itself
        (gfx / f"{spec['name']}-{clip}-graphics.lua").unlink(missing_ok=True)
        (gfx / f"{spec['name']}-{clip}-icon.png").unlink(missing_ok=True)
    for shot, out in (("icon", spec["name"]), ("icon-corpse", f"{spec['name']}-corpse"),
                      ("icon-nest", f"{spec['name']}-nest")):
        rdir = P.renders / shot
        if (rdir / "main" / "0" / "0000.png").exists():
            sheet = icon_with_mips(composite_icon(rdir), fill=60 / 64, highlight=0.25, cavity=0.4, edges=0.2)
            to_image(sheet).save(icons / f"{out}.png", optimize=True)
            print(f"  icon {out}.png")


# ------------------------------------------------------------------------------- sheets io
def read_meta(lua_path):
    txt = Path(lua_path).read_text(encoding="utf-8")

    def num(key):
        m = re.search(rf"\b{key}\s*=\s*(-?[\d.]+)", txt)
        return float(m.group(1)) if m else None
    m = re.search(r"by_pixel\(\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*\)", txt)
    files = re.findall(r'"([^"]+\.png)"', txt)
    return {"width": int(num("width")), "height": int(num("height")), "line_length": int(num("line_length")),
            "lines_per_file": int(num("lines_per_file")) if num("lines_per_file") else None,
            "shift": (float(m.group(1)), float(m.group(2))) if m else (0.0, 0.0), "filenames": files or None}


class Sheet:
    """Frames of a packed sheet (ours or vanilla's) by index, as float RGBA."""

    def __init__(self, base):
        self.base = Path(base)
        self.meta = read_meta(str(self.base) + ".lua")
        self.cache = {}

    def image(self, k):
        if k not in self.cache:
            name = (str(self.base) + self.meta["filenames"][k]) if self.meta["filenames"] else str(self.base) + ".png"
            # Full direction sheets are large. Convert only the requested frame to float.
            with Image.open(name) as im:
                self.cache[k] = np.asarray(im.convert("RGBA"))
        return self.cache[k]

    def frame(self, idx):
        m = self.meta
        row, col = divmod(idx, m["line_length"])
        k = 0
        if m["lines_per_file"]:
            k, row = divmod(row, m["lines_per_file"])
        im = self.image(k)
        w, h = m["width"], m["height"]
        return im[row * h:(row + 1) * h, col * w:(col + 1) * w].astype(np.float32) / 255.0


def place(canvas, sprite, cx, cy, scale, shift, mode="over", tint=None, opacity=1.0):
    """Draw a sheet frame at screen scale `scale` (game px per sheet px at zoom 1, times the
    zoom), centred on (cx, cy) plus its shift in by_pixel units."""
    h, w = sprite.shape[:2]
    W, H = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
    im = Image.fromarray((np.clip(sprite, 0, 1) * 255).astype(np.uint8), "RGBA" if sprite.shape[2] == 4 else "RGB")
    arr = np.asarray(im.resize((W, H), Image.LANCZOS)).astype(np.float32) / 255.0
    x0 = int(round(cx + shift[0] - W / 2))
    y0 = int(round(cy + shift[1] - H / 2))
    X0, Y0 = max(x0, 0), max(y0, 0)
    X1, Y1 = min(x0 + W, canvas.shape[1]), min(y0 + H, canvas.shape[0])
    if X1 <= X0 or Y1 <= Y0:
        return
    src = arr[Y0 - y0:Y1 - y0, X0 - x0:X1 - x0]
    dst = canvas[Y0:Y1, X0:X1]
    if mode == "glow":
        dst[..., :3] += src[..., :3] * (np.array(tint[:3]) if tint else 1.0) * opacity
        return
    a = src[..., 3:4] * opacity
    if mode == "shadow":
        dst[..., :3] *= 1.0 - a * 0.55
        return
    rgb = src[..., :3]
    if tint is not None:
        if mode == "overlay":
            t = np.array(tint[:3])
            rgb = np.where(rgb < 0.5, 2 * rgb * t, 1 - 2 * (1 - rgb) * (1 - t))
        else:
            rgb = rgb * np.array(tint[:3])
        a = a * (tint[3] if len(tint) > 3 else 1.0)
    dst[..., :3] = dst[..., :3] * (1 - a) + rgb * a


def hex_rgb(h, alpha=1.0):
    h = h.lstrip("#")
    return [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)] + [alpha]


# ------------------------------------------------------------------------------------- look
def vanilla_dir():
    global VANILLA
    if VANILLA is None:
        from ingame_shot import find_data_dir, find_factorio
        VANILLA = find_data_dir(find_factorio(None))
    return Path(VANILLA)


def unit_layers(gfx, name, clip, spec, tier):
    """Our layers for a clip as (Sheet, mode, tint, scale, multiply_shift)."""
    ppt = creature_info_cached["px_per_tile"]
    s = tier["scale"]
    k = 64.0 / ppt
    out = []
    for lname, mode, tint in (("shadow", "shadow", None), ("main", "over", None),
                              ("mask", "over", hex_rgb(tier.get("shell_tint", "#ffffff"), tier.get("shell_alpha", 0.5))),
                              ("glow", "glow", hex_rgb(tier.get("glow_tint", "#ffffff")))):
        base = gfx / f"{name}-{clip}-{lname}"
        if Path(str(base) + ".lua").exists():
            out.append((Sheet(base), mode, tint, 0.5 * k * s, k * s))
    return out


creature_info_cached = {}


def nest_tier(spec, info):
    """The nest drawn through unit_layers: a 'tier' whose scale turns the unit sheets' pixels
    per tile into the nest's."""
    return {"scale": info["px_per_tile"] / info["nest"]["px_per_tile"], "shell_alpha": 0,
            "glow_tint": (spec.get("nest") or {}).get("glow_tint", spec["tiers"][0].get("glow_tint", "#ffffff"))}


def vanilla_units():
    """(label, layers, frames per direction) for vanilla peers that exist in this install."""
    V = vanilla_dir()
    out = []
    b = V / "base" / "graphics" / "entity" / "biter"
    if (b / "biter-run.lua").exists():
        s = 0.5 * 0.5
        out.append(("small biter", [(Sheet(b / "biter-run-shadow"), "shadow", None, s, 0.5),
                                    (Sheet(b / "biter-run"), "over", None, s, 0.5),
                                    (Sheet(b / "biter-run-mask1"), "over", [0.60, 0.58, 0.51, 1.0], s, 0.5),
                                    (Sheet(b / "biter-run-mask2"), "overlay", [0.62, 0.55, 0.2, 0.7], s, 0.5)], 16))
    w = V / "space-age" / "graphics" / "entity" / "wriggler"
    if (w / "wriggler-run.lua").exists():
        s = 0.5 * 1.2 * 0.6
        out.append(("small wriggler (untinted)", [(Sheet(w / "wriggler-run-shadow"), "shadow", None, s, 1.0),
                                                  (Sheet(w / "wriggler-run"), "over", None, s, 1.0)], 21))
    return out


def vanilla_spawner():
    sp = vanilla_dir() / "base" / "graphics" / "entity" / "spawner"
    if not (sp / "spawner-idle.lua").exists():
        return None
    return [(Sheet(sp / "spawner-idle-shadow"), "shadow", None, 0.5, 1.0),
            (Sheet(sp / "spawner-idle"), "over", None, 0.5, 1.0),
            (Sheet(sp / "spawner-idle-mask"), "over", [0.92, 0.54, 0.0, 0.5], 0.5, 1.0)]


def draw_unit(canvas, layers, idx, cx, cy, zoom, night=False):
    for sheet, mode, tint, scale, mshift in layers:
        if night and mode == "shadow":
            continue
        sh = sheet.meta["shift"]
        place(canvas, sheet.frame(idx), cx, cy, scale * zoom,
              (sh[0] * mshift * zoom, sh[1] * mshift * zoom), mode, tint)


def contact_sheet(spec, P, gfx):
    """Row 1: run at zoom 1 and 3 in four directions, beside a small biter and wriggler.
    Row 2: each tier at zoom 2, then feed and the corpse. Row 3: the same at night.
    Row 4: the nest at zoom 1, day and night, beside a vanilla biter spawner."""
    info = creature_info(P)
    creature_info_cached.update(info)
    name = spec["name"]
    dirs = 16 if not info.get("quick") else 4
    pick = [0, dirs // 4, dirs // 2, 3 * dirs // 4]
    ground = np.array([0.31, 0.27, 0.20])
    cell = 128
    peers = vanilla_units()
    tier0 = spec["tiers"][0]
    rows = []
    for zoom in (1, 3):
        c = cell * zoom
        ours = unit_layers(gfx, name, "run", spec, tier0)
        n_run = info["run"]["frames"]
        units = [(f"{tier0['name']}", ours, n_run, dirs)] + [(l, lay, n, 16) for l, lay, n in peers]
        canvas = np.ones((c, c * 4 * len(units), 4), np.float32)
        canvas[..., :3] = ground
        for u, (label, lay, n, nd) in enumerate(units):
            for j, d in enumerate(pick):
                dd = d * nd // dirs
                draw_unit(canvas, lay, dd * n + 2, (u * 4 + j) * c + c / 2, c * 0.55, zoom)
        rows.append(canvas)
    z = 2
    # Tall filaments on the largest tier extend well above the ground pivot.
    c = max(cell * z, round(104 * z * max(t["scale"] for t in spec["tiers"])))
    cols = len(spec["tiers"]) + 2
    for night in (False, True):
        canvas = np.ones((c, c * cols, 4), np.float32)
        canvas[..., :3] = ground * (0.25 if night else 1.0)
        for i, t in enumerate(spec["tiers"]):
            draw_unit(canvas, unit_layers(gfx, name, "run", spec, t), pick[2] * info["run"]["frames"] + 2,
                      i * c + c / 2, c * 0.60, z, night)
        x = len(spec["tiers"])
        feed = unit_layers(gfx, name, "feed", spec, tier0)
        if feed:
            draw_unit(canvas, feed, pick[1] * info["feed"]["frames"] + 4, x * c + c / 2, c * 0.60, z, night)
        death = unit_layers(gfx, name, "death", spec, tier0)
        if death:
            nd = info["death"]["frames"]
            draw_unit(canvas, death, pick[2] * nd + nd - 1, (x + 1) * c + c / 2, c * 0.60, z, night)
        rows.append(canvas)
    nest = unit_layers(gfx, name, "nest", spec, nest_tier(spec, info))
    spawner = vanilla_spawner()
    if nest:
        c = 320
        canvas = np.ones((c, c * 3, 4), np.float32)
        canvas[..., :3] = ground
        canvas[:, c:2 * c, :3] *= 0.25
        draw_unit(canvas, nest, 0, c / 2, c * 0.55, 1)
        draw_unit(canvas, nest, 0, c * 1.5, c * 0.55, 1, night=True)
        if spawner:
            draw_unit(canvas, spawner, 0, c * 2.5, c * 0.55, 1)
        rows.append(canvas)
    W = max(r.shape[1] for r in rows)
    out = np.zeros((sum(r.shape[0] for r in rows) + 6 * len(rows), W, 4), np.float32)
    y = 0
    for r in rows:
        out[y:y + r.shape[0], :r.shape[1]] = r
        y += r.shape[0] + 6
    out[..., 3] = 1.0
    return to_image(np.clip(out, 0, 1))


def motion_previews(spec, P, gfx):
    """Review the packed loops at zoom 3, independent of vanilla peer assets."""
    info = creature_info(P)
    creature_info_cached.update(info)
    dirs = 4 if info.get("quick") else 16
    for clip in CLIPS:
        is_nest = clip == "nest"
        tier = nest_tier(spec, info) if is_nest else spec["tiers"][0]
        layers = unit_layers(gfx, spec["name"], clip, spec, tier)
        if not layers:
            continue
        n = info[clip]["frames"]
        size = 608 if is_nest else 288
        headings = [0] if is_nest else ([1, 2, 3] if dirs == 4 else [4, 6, 8])
        frames = []
        for f in range(n):
            canvas = np.ones((size, size * len(headings), 4), np.float32)
            canvas[..., :3] = (0.31, 0.27, 0.20)
            for j, d in enumerate(headings):
                draw_unit(canvas, layers, d * n + f, size * (j + 0.5), size * 0.58, 3)
            frames.append(to_image(canvas).convert("RGB"))
        # Slow inspection playback with a pause on the final corpse.
        times = [90] * n
        if clip == "death":
            times[-1] = 900
        frames[0].save(P.preview / f"{clip}.gif", save_all=True, append_images=frames[1:],
                       loop=0, duration=times, disposal=2)


def cmd_look(a, spec, P):
    mod = Path(a.mod) if a.mod else ROOT / "mods" / f"fa-{spec['name']}"
    _, _, gfx, _ = mod_paths(mod, spec)
    if not (Path(str(gfx / f"{spec['name']}-run-main") + ".lua")).exists():
        sys.exit(f"no packed run sheet in {gfx}: run `pack` first")
    img = contact_sheet(spec, P, gfx)
    P.preview.mkdir(parents=True, exist_ok=True)
    out = P.build / "look.png"
    img.save(out)
    motion_previews(spec, P, gfx)
    print(f"look: wrote {out}")
    look_concept(spec, P, gfx, model=getattr(a, "model", None))


def unit_still(spec, gfx, direction, zoom=2, cell=256):
    """The first tier's run, frame 2, in one direction, on transparency (no shadow, no glow)."""
    info = creature_info_cached
    tier0 = spec["tiers"][0]
    n = info["run"]["frames"]
    layers = [L for L in unit_layers(gfx, spec["name"], "run", spec, tier0) if L[1] not in ("shadow", "glow")]
    rgb = np.zeros((cell, cell, 4), np.float32)
    cover = np.zeros((cell, cell, 4), np.float32)
    for i, (sheet, mode, tint, scale, mshift) in enumerate(layers):
        frame = sheet.frame(direction * n + 2)
        sh = sheet.meta["shift"]
        args = (cell / 2, cell * 0.6, scale * zoom, (sh[0] * mshift * zoom, sh[1] * mshift * zoom))
        place(rgb, frame, *args, mode, tint)
        if i == 0:                                      # coverage from the main layer
            white = frame.copy()
            white[..., :3] = 1.0
            place(cover, white, *args, "over", None)
    a = cover[..., 0:1]
    out = np.concatenate([np.clip(rgb[..., :3] / np.maximum(a, 1e-6), 0, 1), a], axis=-1)
    return Image.fromarray((out * 255 + 0.5).astype(np.uint8), "RGBA")


def look_concept(spec, P, gfx, model=None):
    """With `reference: {image: ...}` in the spec: the concept beside the direction of the run
    whose outline matches it best (a concept's viewing angle is not the game's), printed and
    drawn to build/look-vs-reference.png."""
    import concept                                      # noqa: E402
    image, features = concept.reference_of(spec)
    if not image:
        return None
    cut = concept.load_cut(P.dir, image, model)
    if cut is None:
        print(f"reference: {image} not found next to the spec")
        return None
    dirs = 16 if not creature_info_cached.get("quick") else 4
    stills = [unit_still(spec, gfx, d) for d in range(dirs)]
    best = max(range(dirs), key=lambda d: concept.compare(stills[d], cut, colours=False)[0]["overlap"])
    nums, pic = concept.compare(stills[best], cut)
    out = P.build / "look-vs-reference.png"
    pic.save(out)
    lines = [f"reference: closest direction {best} of {dirs}; {concept.describe(nums)}"]
    if features:
        lines.append("  keep: " + " | ".join(str(f) for f in features))
    lines.append(f"  picture: {out.as_posix()}")
    print("\n".join(lines))
    return lines


# -------------------------------------------------------------------------------------- mod
def lua(v, indent=""):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(round(v, 6)) if isinstance(v, float) else str(v)
    if isinstance(v, str):
        return json.dumps(v)
    if isinstance(v, dict):
        inner = indent + "  "
        items = []
        for k, val in v.items():
            key = k if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", str(k)) else f"[{json.dumps(str(k))}]"
            items.append(f"{inner}{key} = {lua(val, inner)}")
        return "{\n" + ",\n".join(items) + f"\n{indent}}}"
    if isinstance(v, (list, tuple)):
        return "{ " + ", ".join(lua(x, indent) for x in v) + " }"
    if v is None:
        return "nil"
    raise TypeError(v)


DATA_LUA = r'''-- Generated by tools/creature_kit.py from {spec_file}. Re-run `creature_kit.py mod` instead
-- of editing; put your own changes in a second file required at the end of data.lua.
local C = require("config")
local path = "__{mod}__/graphics/entity/{name}/{name}-"
local icons = "__{mod}__/graphics/icons/"
local K = 64 / C.px_per_tile        -- the sheets have px_per_tile pixels per tile; shifts assume 64

local function exists(file)
  return pcall(require, path .. file)
end

-- Factorio reads a tint as premultiplied: { r, g, b } must already be scaled by a, or a white
-- mask at alpha 0.2 adds the whole colour on top and the shell turns pastel
local function tint_of(hex, a)
  a = a or 1
  return { r = a * tonumber(hex:sub(2, 3), 16) / 255, g = a * tonumber(hex:sub(4, 5), 16) / 255,
           b = a * tonumber(hex:sub(6, 7), 16) / 255, a = a }
end

-- every layer of a clip, with the tier's scale and tints
local function layer(clip, kind, tier, extra)
  local file = clip .. "-" .. kind
  if not exists(file) then return nil end
  local t = extra or {}
  t.scale = 0.5 * K * tier.scale
  t.multiply_shift = K * tier.scale
  t.allow_forced_downscale = true
  if kind == "shadow" then t.draw_as_shadow = true end
  if kind == "glow" then
    t.draw_as_glow = true
    t.blend_mode = "additive"
    t.tint = tint_of(tier.glow_tint)
  end
  if kind == "mask" then
    t.flags = { "mask" }
    t.tint = tint_of(tier.shell_tint, tier.shell_alpha)
  end
  return util.sprite_load(path .. file, t)
end

local function rotated(clip, tier, extra)
  local layers = {}
  for _, kind in ipairs({ "main", "mask", "glow", "shadow" }) do
    local l = layer(clip, kind, tier, table.deepcopy(extra))
    if l then layers[#layers + 1] = l end
  end
  return { layers = layers }
end

-- one Animation per direction (a row of the sheet): simple entities pick it as a variation
local function variations(clip, tier, frames, count, speed)
  local out = {}
  for v = 0, count - 1 do
    local layers = {}
    for _, kind in ipairs({ "main", "mask", "glow", "shadow" }) do
      local l = layer(clip, kind, tier, { frame_count = 1 })
      if l then
        local meta = require(path .. clip .. "-" .. kind)
        local row = v
        if meta.lines_per_file then
          l.filename = path .. clip .. "-" .. kind .. meta.filenames[math.floor(v / meta.lines_per_file) + 1]
          l.filenames, l.lines_per_file = nil, nil
          row = v % meta.lines_per_file
        end
        l.x, l.y = 0, row * meta.height
        l.frame_count, l.line_length = frames, frames
        l.animation_speed = speed
        layers[#layers + 1] = l
      end
    end
    out[#out + 1] = { layers = layers }
  end
  return out
end

local harmless = {
  type = "projectile", range = 0.5, cooldown = 60, ammo_category = "melee",
  ammo_type = { target_type = "entity", action = { type = "direct", action_delivery = { type = "instant" } } },
}

local protos = {}
local BL, BW = C.body.length, C.body.width     -- tiles at tier scale 1, head included
for i, tier in ipairs(C.tiers) do
  local s = tier.scale
  local sel = { { -0.4 * BL * s, -0.55 * BL * s }, { 0.4 * BL * s, 0.35 * BL * s } }   -- like a biter's, taller than wide
  local run = rotated("run", tier, { frame_count = C.run.frames, direction_count = C.directions })
  local attack = table.deepcopy(harmless)
  attack.animation = run
  protos[#protos + 1] = {
    type = "unit",
    name = tier.name,
    icon = icons .. "{name}.png",
    flags = { "placeable-player", "placeable-enemy", "placeable-off-grid", "not-repairable", "breaths-air" },
    subgroup = "enemies",
    order = "z-{name}-" .. i,
    max_health = tier.health,
    healing_per_tick = tier.health / 3000,
    collision_box = { { -0.3 * BW * s, -0.3 * BW * s }, { 0.3 * BW * s, 0.3 * BW * s } },
    selection_box = sel,
    sticker_box = { { -0.3 * BL * s, -0.3 * BL * s }, { 0.3 * BL * s, 0.3 * BL * s } },
    collision_mask = { layers = { player = true, train = true, is_object = true }, not_colliding_with_itself = true },
    attack_parameters = attack,           -- never used: the mites' force is at cease-fire with everyone
    impact_category = "organic",
    vision_distance = 16,
    movement_speed = tier.speed,
    distance_per_frame = C.run.distance_per_frame * s,
    absorptions_to_join_attack = {},
    distraction_cooldown = 300,
    min_pursue_time = 60,
    max_pursue_distance = 10,
    corpse = tier.name .. "-corpse",
    run_animation = run,
    ai_settings = { destroy_when_commands_fail = false, allow_try_return_to_spawner = false,
                    join_attacks = false, do_separation = true },
  }
  -- latched on a pole: one variation per direction, chosen by the script to face the pole
  protos[#protos + 1] = {
    type = "simple-entity-with-force",
    name = tier.name .. "-latched",
    localised_name = { "entity-name." .. tier.name },
    icon = icons .. "{name}.png",
    flags = { "placeable-off-grid", "not-repairable", "not-blueprintable", "not-deconstructable", "not-on-map" },
    subgroup = "enemies",
    order = "z-{name}-" .. i .. "-latched",
    hidden_in_factoriopedia = true,
    max_health = tier.health,
    is_military_target = true,
    collision_box = { { -0.25 * BW * s, -0.25 * BW * s }, { 0.25 * BW * s, 0.25 * BW * s } },
    collision_mask = { layers = {} },
    selection_box = sel,
    render_layer = "object",
    random_variation_on_create = false,
    animations = variations("feed", tier, C.feed.frames, C.directions, C.feed.animation_speed),
  }
  -- the drain: an invisible consumer on the pole's own force, at the pole
  protos[#protos + 1] = {
    type = "electric-energy-interface",
    name = tier.name .. "-drain",
    localised_name = { "entity-name." .. tier.name },
    icon = icons .. "{name}.png",
    flags = { "placeable-off-grid", "not-blueprintable", "not-deconstructable", "not-on-map", "not-flammable" },
    hidden = true,
    selectable_in_game = false,
    max_health = 1,
    collision_box = { { -0.1, -0.1 }, { 0.1, 0.1 } },
    collision_mask = { layers = {} },
    energy_source = {
      type = "electric",
      usage_priority = "secondary-input",
      buffer_capacity = string.format("%.0fJ", tier.drain_w * 0.75),
      input_flow_limit = string.format("%.0fW", tier.drain_w),
      output_flow_limit = "0W",
      render_no_power_icon = false,
      render_no_network_icon = false,
    },
    energy_production = "0W",
    energy_usage = "0W",
    working_sound = C.hum and { sound = { filename = C.hum, volume = 0.35 }, max_sounds_per_prototype = 3,
                                audible_distance_modifier = 0.4 } or nil,
  }
  protos[#protos + 1] = {
    type = "corpse",
    name = tier.name .. "-corpse",
    icon = icons .. "{name}-corpse.png",
    flags = { "placeable-neutral", "placeable-off-grid", "building-direction-16-way", "not-repairable", "not-on-map" },
    subgroup = "corpses",
    order = "c[corpse]-z[{name}]-" .. i,
    hidden_in_factoriopedia = true,
    selectable_in_game = false,
    selection_box = { { -0.4 * BL * s, -0.4 * BL * s }, { 0.4 * BL * s, 0.4 * BL * s } },
    animation = rotated("death", tier, { frame_count = C.death.frames, direction_count = C.directions,
                                         flags = { "corpse-decay" } }),
    dying_speed = 1 / C.death.frames * 0.5,
    time_before_removed = 10 * 60 * 60,
    final_render_layer = "lower-object-above-shadow",
  }
end

-- the spawn mound: rendered at its own pixels per tile, so its "tier" scale converts
local nest_tier = { scale = C.px_per_tile / C.nest.px_per_tile, glow_tint = C.nest.glow_tint,
                    shell_tint = "#ffffff", shell_alpha = 0 }
local r = C.nest.radius
protos[#protos + 1] = {
  type = "simple-entity-with-force",
  name = "{name}-nest",
  icon = icons .. "{name}-nest.png",
  flags = { "placeable-enemy", "placeable-off-grid", "not-repairable", "not-blueprintable", "not-deconstructable" },
  subgroup = "enemies",
  order = "z-{name}-nest",
  max_health = C.nest.health,
  healing_per_tick = C.nest.health / 6000,
  is_military_target = true,
  resistances = { { type = "physical", decrease = 2, percent = 15 }, { type = "fire", percent = 30 } },
  collision_box = { { -0.8 * r, -0.8 * r }, { 0.8 * r, 0.8 * r } },
  selection_box = { { -r, -r }, { r, r } },
  map_color = { 0.75, 0.45, 0.2 },
  enemy_map_color = { 0.75, 0.45, 0.2 },
  render_layer = "object",
  dying_explosion = "blood-explosion-huge",
  impact_category = "organic",
  random_variation_on_create = true,
  animations = variations("nest", nest_tier, C.nest.frames, C.nest.variations, 0.2),
}

data:extend(protos)
'''


def write_mod(spec, P, mod_dir, spec_path):
    mod, mod_name, gfx, icons = mod_paths(mod_dir, spec)
    info = creature_info(P)
    name = spec["name"]
    beh = spec.get("behavior") or {}
    btype = beh.get("type")
    template = BEHAVIORS / f"{btype}.lua" if btype else None
    if btype and not template.exists():
        sys.exit(f"behavior.type '{btype}': no {template}")
    mod.mkdir(parents=True, exist_ok=True)
    (mod / "info.json").write_text(json.dumps({
        "name": mod_name, "version": "0.1.0", "title": spec["title"],
        "author": "factorio-art-style", "factorio_version": ".".join(game_version().split(".")[:2]),
        "description": (spec.get("concept") or "").strip().split("\n")[0],
        "dependencies": ["base >= 2.0"]}, indent=2) + "\n", encoding="utf-8")
    tiers = [{"name": t["name"], "scale": t["scale"], "health": t["health"], "speed": t["speed"],
              "drain_w": t["drain_w"], "shell_tint": t.get("shell_tint", "#ffffff"),
              "shell_alpha": t.get("shell_alpha", 0.5), "glow_tint": t.get("glow_tint", "#ffffff"),
              "min_evolution": t.get("min_evolution", 0.0)} for t in spec["tiers"]]
    feed_speed = (spec.get("feed") or {}).get("animation_speed", 0.4)
    body = info.get("body", {})
    nest = spec.get("nest") or {}
    config = {
        "name": name, "px_per_tile": info["px_per_tile"], "directions": 4 if info.get("quick") else 16,
        "run": {"frames": info["run"]["frames"], "distance_per_frame": info["run"]["distance_per_frame"]},
        "feed": {"frames": info["feed"]["frames"], "animation_speed": feed_speed,
                 "wall": info["feed"]["wall"]},
        "death": {"frames": info["death"]["frames"]},
        "nest": {"frames": info["nest"]["frames"], "variations": nest.get("variations", 4),
                 "px_per_tile": info["nest"]["px_per_tile"], "radius": info["nest"]["radius"],
                 "health": nest.get("health", 350),
                 "glow_tint": nest.get("glow_tint", spec["tiers"][0].get("glow_tint", "#ffffff"))},
        "body": body,
        "hum": beh.get("hum", "__base__/sound/accumulator-working.ogg"),
        "tiers": tiers,
        "behavior": {k: v for k, v in beh.items() if k not in ("hum",)},
    }
    (mod / "config.lua").write_text(f"-- Generated by tools/creature_kit.py from {Path(spec_path).as_posix()}\n"
                                    f"return {lua(config)}\n", encoding="utf-8")
    data = DATA_LUA.replace("{name}", name).replace("{mod}", mod_name).replace(
        "{spec_file}", Path(spec_path).as_posix())
    (mod / "data.lua").write_text(data, encoding="utf-8")
    if template:
        shutil.copy(template, mod / "control.lua")
        settings = BEHAVIORS / f"{btype}-settings.lua"
        if settings.exists():
            shutil.copy(settings, mod / "settings.lua")
    loc = mod / "locale" / "en"
    loc.mkdir(parents=True, exist_ok=True)
    lines = ["[entity-name]"]
    for t in spec["tiers"]:
        lines.append(f"{t['name']}={t.get('title', t['name'].replace('-', ' ').capitalize())}")
        lines.append(f"{t['name']}-corpse={t.get('title', t['name'].replace('-', ' ').capitalize())} remains")
    lines.append(f"{name}-nest={spec['title']} nest")
    lines += ["", "[entity-description]"]
    for t in spec["tiers"]:
        lines.append(f"{t['name']}={(spec.get('description') or 'Drains ' + t.get('drain', '') + ' from the pole it latches onto.').strip()}")
    lines.append(f"{name}-nest=A mound of eggs. Hatches {spec['title'].lower()}s while there is live current nearby.")
    extra = BEHAVIORS / f"{btype}.cfg" if btype else None
    if extra and extra.exists():
        txt = extra.read_text(encoding="utf-8").replace("{name}", name).replace("{title_lower}", spec["title"].lower())
        lines += ["", txt.replace("{title}", spec["title"]).strip()]
    (loc / "locale.cfg").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"mod: wrote {mod}")


def cmd_mod(a, spec, P):
    if not a.mod:
        sys.exit("mod: pass --mod MOD_DIR")
    write_mod(spec, P, a.mod, a.spec)


# ------------------------------------------------------------------------------------- new
def cmd_new(a):
    """A starter spec (tools/creature_new.py), checked by loading it back."""
    from creature_new import BITER_BODY_TILES, new_spec  # noqa: E402
    features = [f.strip() for f in (a.features or "").split(";") if f.strip()]
    new_spec(a.spec, title=a.title, pairs=a.legs, size=a.size, width=a.width, height=a.height,
             clearance=a.clearance, ref=a.ref, features=features)
    spec = load_spec(a.spec)
    r = spec["render"]["size"]
    print(f"wrote {a.spec}: {spec['name']}, {spec['legs']['pairs']} walking leg pairs, small tier "
          f"{BITER_BODY_TILES * a.size:.2f} tiles head to tail (about {a.size:g} small biter), "
          f"{len(spec['tiers'])} tiers, nest {2 * spec['nest']['radius'] * r:.1f} tiles across")
    if a.ref:
        print(f"palette and reference: from {(Path(a.ref) / 'build' / 'reference.json').as_posix()}"
              + ("" if features else "; add 3-6 reference.features the design must keep"))
    print(f"next: python tools/creature_kit.py all {a.spec} --mod mods/fa-{spec['name']} --quick")


# ------------------------------------------------------------------------------------- main
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("new", "render", "pack", "look", "mod", "all"))
    ap.add_argument("spec")
    ap.add_argument("--mod")
    ap.add_argument("--only", help=f"render only these ({', '.join(TARGETS)})")
    ap.add_argument("--quick", action="store_true", help="4 directions and few samples")
    ap.add_argument("--model", help="look: segmentation model for the spec's concept image (see tools/concept.py)")
    ap.add_argument("--blender")
    new = ap.add_argument_group("new", "a starter spec; body proportions are shares of its length")
    new.add_argument("--title", help="the creature's name in game (default: from the file name)")
    new.add_argument("--legs", type=int, default=4, help="walking leg pairs, 2 to 6 (default 4)")
    new.add_argument("--size", type=float, default=1.0,
                     help="the small tier against a small biter (default 1: a 1.35-tile body)")
    new.add_argument("--width", type=float, default=0.6, help="body width (default 0.6)")
    new.add_argument("--height", type=float, default=0.3, help="the dome's height (default 0.3)")
    new.add_argument("--clearance", type=float, default=0.22, help="belly height (default 0.22)")
    new.add_argument("--ref", help="folder of `kit.py ref IMAGE --out FOLDER --creature`: palette and reference")
    new.add_argument("--features", help="with --ref: what the design must keep, separated by ;")
    a = ap.parse_args(argv)
    if a.command == "new":
        return cmd_new(a)
    t0 = time.monotonic()
    spec = load_spec(a.spec)
    P = Paths(a.spec, spec)
    open_log(P.build / f"{spec['name']}-{a.command}.log")    # every line of Blender and the packer
    try:
        if a.command in ("render", "all"):
            cmd_render(a, spec, P)
        if a.command in ("pack", "all"):
            cmd_pack(a, spec, P)
        if a.command in ("mod", "all"):
            cmd_mod(a, spec, P)
        if a.command in ("look", "all"):
            cmd_look(a, spec, P)
        if a.command != "look":                             # one last line to read when a background run ends
            nxt = {"render": f"python tools/creature_kit.py pack {a.spec} --mod MOD"}.get(
                a.command, f"python tools/lint.py {a.mod} and python tools/ingame_creatures.py {a.spec} --mod {a.mod}")
            print("\n" + done_line(a.command, spec["name"], [P.preview, P.build], t0, nxt, log=LOG["path"]))
    finally:
        close_log()


if __name__ == "__main__":
    main()
