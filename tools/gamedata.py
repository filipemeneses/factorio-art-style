#!/usr/bin/env python3
"""Read the first frame of an entity from vanilla or a mod.

    python tools/gamedata.py --entity assembling-machine-2 --out am2.png
    python tools/gamedata.py --entity my-machine --mod path/to/my-mod --out mine.png
    python tools/gamedata.py --list building

The game's own data stage does the work: `factorio --dump-data` (no window, about 2 s) in a
throwaway profile writes every prototype after all mods ran. The dump is cached in
`.cache/gamedata/` and rebuilt when the game or a
mod changes.

`entity_image()` composites frame 0 (direction 0 = north for turrets and vehicles) of an entity's
main picture at 64 px per tile, the scale of vanilla's high-resolution sprites. Shadow, glow,
light and runtime-tint (mask) layers are left out. This approximates common prototype layouts,
not engine-specific positioning, procedural entities or in-game effects.
"""
import argparse
import hashlib
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
CACHE = ROOT / ".cache" / "gamedata"
PPT = 64                                    # pixels per tile of high-resolution sprites (scale 0.5)
BUILTIN = ("base", "core", "space-age", "quality", "elevated-rails", "recycler")

# prototype type -> kind used for peers and scoring
KIND = {
    "ammo-turret": "turret", "electric-turret": "turret", "fluid-turret": "turret",
    "artillery-turret": "turret", "turret": "turret",
    "car": "vehicle", "locomotive": "vehicle", "cargo-wagon": "vehicle", "fluid-wagon": "vehicle",
    "artillery-wagon": "vehicle", "infinity-cargo-wagon": "vehicle", "spider-vehicle": "vehicle",
}
# where each type keeps its main picture, drawn bottom to top (paths into the prototype; a dict
# with "north" is taken at north, a list of variations at its first)
MAIN = {
    "assembling-machine": [("graphics_set", "animation|idle_animation")],
    "furnace": [("graphics_set", "animation|idle_animation")],
    "mining-drill": [("graphics_set", "animation|idle_animation")],
    "generator": [("pictures|horizontal_animation",)],
    "boiler": [("pictures", "north", "structure")],
    "lab": [("on_animation|off_animation",)],
    "radar": [("pictures",)],
    "roboport": [("base",), ("door_animation_up",), ("door_animation_down",), ("base_animation",)],
    "beacon": [("graphics_set", "animation_list", "*", "animation")],
    "reactor": [("lower_layer_picture",), ("picture",)],
    "pump": [("animations",)],
    "offshore-pump": [("graphics_set", "animation")],
    "storage-tank": [("pictures", "picture")],
    "accumulator": [("chargable_graphics", "picture")],
    "artillery-turret": [("base_picture",), ("cannon_base_pictures",), ("cannon_barrel_pictures",)],
    "car": [("animation",), ("turret_animation",)],
    "locomotive": [("pictures", "rotated")],
    "cargo-wagon": [("pictures", "rotated")],
    "fluid-wagon": [("pictures", "rotated")],
    "artillery-wagon": [("pictures", "rotated"), ("cannon_base_pictures", "rotated"),
                        ("cannon_barrel_pictures", "rotated")],
}
TURRET = [("graphics_set", "base_visualisation", "animation"), ("base_picture",),
          ("prepared_animation|folded_animation|attacking_animation",)]
FALLBACK = [("graphics_set", "animation|idle_animation"), ("animation",), ("pictures", "north", "structure"),
            ("pictures",), ("picture",), ("on_animation",), ("base_picture",), ("structure",)]
SPRITE_KEYS = ("filename", "filenames", "stripes", "layers", "sheet", "sheets")

# vanilla (Nauvis, base game) entities used as peers, by kind
PEER_SETS = {
    "building": ["assembling-machine-1", "assembling-machine-2", "assembling-machine-3", "chemical-plant",
                 "centrifuge", "oil-refinery", "stone-furnace", "steel-furnace", "electric-furnace",
                 "steam-engine", "steam-turbine", "boiler", "heat-exchanger", "lab", "radar", "roboport",
                 "beacon", "electric-mining-drill", "burner-mining-drill", "pumpjack", "nuclear-reactor",
                 "storage-tank"],
    "turret": ["gun-turret", "laser-turret", "flamethrower-turret", "artillery-turret"],
    "vehicle": ["car", "tank", "locomotive", "cargo-wagon", "fluid-wagon", "artillery-wagon"],
}


# ---------------------------------------------------------------------------------------------
# the game
# ---------------------------------------------------------------------------------------------
def find_game(explicit=None):
    """(factorio executable, data folder)."""
    import ingame_shot
    exe = ingame_shot.find_factorio(explicit)
    return exe, ingame_shot.find_data_dir(exe)


def game_version(data_dir):
    return json.loads((Path(data_dir) / "base" / "info.json").read_text(encoding="utf-8"))["version"]


def _zip_info(z):
    for name in z.namelist():
        if name.count("/") == 1 and name.endswith("/info.json"):
            return name
    raise ValueError(f"{z.filename}: expected MOD_NAME/info.json in the archive")


def mod_info(path):
    """info.json of a mod folder or zip."""
    path = Path(path)
    if path.is_dir():
        return json.loads((path / "info.json").read_text(encoding="utf-8"))
    if not path.is_file() or not zipfile.is_zipfile(path):
        raise ValueError(f"{path}: expected a mod folder or zip")
    with zipfile.ZipFile(path) as z:
        return json.loads(z.read(_zip_info(z)).decode("utf-8"))


def _stamp(path):
    """Changes when a mod folder's files or a zip change."""
    path = Path(path)
    files = [path] if path.is_file() else sorted(p for p in path.rglob("*") if p.is_file())
    digest = hashlib.sha256(str(path).encode())
    for p in files:
        st = p.stat()
        digest.update(f"{p.relative_to(path)}:{st.st_size}:{st.st_mtime_ns}\n".encode())
    return digest.hexdigest()


def enabled_mods(data_dir, enable, infos):
    """Resolve built-in dependencies, including those of the expansions themselves."""
    import ingame_shot
    pending = ["base", *(enable or [])]
    for info in infos:
        deps = ingame_shot.required_deps(info)
        pending.extend(d.lstrip("+ ") for d in deps if d.lstrip("+ ") in BUILTIN)
    on = set()
    while pending:
        name = pending.pop()
        if name in on:
            continue
        if name not in BUILTIN or not (data_dir / name / "info.json").is_file():
            raise ValueError(f"unknown or unavailable built-in mod: {name}")
        on.add(name)
        deps = ingame_shot.required_deps(mod_info(data_dir / name))
        pending.extend(d.lstrip("+ ") for d in deps if d.lstrip("+ ") in BUILTIN)
    return on


def dump(mods=(), enable=None, exe=None, refresh=False):
    """data.raw after the data stage, as a dict. `mods`: extra mod folders or zips to load (their
    hard dependencies among the built-in mods are enabled too). `enable`: built-in mods to enable
    (default: base only, the Nauvis reference; add 'space-age' for Space Age entities)."""
    exe, data_dir = find_game(exe)
    mods = [Path(m).resolve() for m in mods]
    infos = [mod_info(m) for m in mods]
    on = enabled_mods(data_dir, enable, infos)
    key = hashlib.sha1(json.dumps([str(data_dir), game_version(data_dir), sorted(on), [_stamp(m) for m in mods]])
                       .encode()).hexdigest()[:16]
    work = CACHE / key
    out = work / "write" / "script-output" / "data-raw-dump.json"
    if out.is_file() and not refresh:
        return json.loads(out.read_text(encoding="utf-8"))
    if work.exists():
        shutil.rmtree(work)
    (work / "mods").mkdir(parents=True)
    (work / "write").mkdir()
    for m, info in zip(mods, infos):
        dest = work / "mods" / (f"{info['name']}_{info['version']}" + (".zip" if m.is_file() else ""))
        if dest.parent != work / "mods" or dest.exists():
            raise ValueError(f"{m}: invalid or duplicate mod name/version")
        (shutil.copy2 if m.is_file() else shutil.copytree)(m, dest)
    listed = [{"name": n, "enabled": n in on} for n in BUILTIN if n != "core" and (data_dir / n).is_dir()]
    listed += [{"name": i["name"], "enabled": True} for i in infos]
    (work / "mods" / "mod-list.json").write_text(json.dumps({"mods": listed}), encoding="utf-8")
    (work / "config.ini").write_text(
        f"[path]\nread-data={Path(data_dir).as_posix()}\nwrite-data={(work / 'write').as_posix()}\n",
        encoding="utf-8")
    env = dict(os.environ)
    if "steamapps" in str(exe).lower():
        env.setdefault("SteamAppId", "427520")       # start directly, without a Steam relaunch
        env.setdefault("SteamGameId", "427520")
    r = subprocess.run([str(exe), "--config", (work / "config.ini").as_posix(), "--mod-directory",
                        (work / "mods").as_posix(), "--dump-data"], capture_output=True, text=True, env=env,
                       encoding="utf-8", errors="replace",
                       timeout=600)
    if r.returncode or not out.is_file():
        log = (work / "write" / "factorio-current.log")
        tail = log.read_text(errors="replace")[-2000:] if log.is_file() else (r.stdout + r.stderr)[-2000:]
        sys.exit(f"factorio --dump-data failed (exit {r.returncode}):\n{tail}")
    return json.loads(out.read_text(encoding="utf-8"))


def find_entity(data, name):
    """(type, prototype) of an entity by name."""
    hits = [(t, protos[name]) for t, protos in data.items() if isinstance(protos, dict) and name in protos
            and isinstance(protos[name], dict) and "collision_box" in protos[name]]
    if not hits:
        sys.exit(f"no entity named '{name}' in the data dump")
    return hits[0]


def kind_of(ptype):
    return KIND.get(ptype, "building")


# ---------------------------------------------------------------------------------------------
# files and sprites
# ---------------------------------------------------------------------------------------------
class Files:
    """Opens '__mod__/path' filenames from the game's data folder or mod folders and zips."""

    def __init__(self, data_dir, mods=()):
        self.roots = {n: Path(data_dir) / n for n in BUILTIN}
        for m in mods:
            self.roots[mod_info(m)["name"]] = Path(m).resolve()
        self.cache = {}

    def open(self, fn):
        if fn in self.cache:
            return self.cache[fn]
        m = re.match(r"__([^/]+)__/(.+)", fn)
        if not m or m.group(1) not in self.roots:
            raise FileNotFoundError(fn)
        root = self.roots[m.group(1)]
        if root.is_dir():
            im = Image.open(root / m.group(2))
        else:
            with zipfile.ZipFile(root) as z:
                top = _zip_info(z).split("/")[0]
                im = Image.open(io.BytesIO(z.read(f"{top}/{m.group(2)}")))
        im = im.convert("RGBA")
        # One repeated sheet is useful. Retaining a whole family's animation sheets costs GB.
        self.cache = {fn: im}
        return im


def _pick(node, path):
    """Follow a key path; 'a|b' tries a then b, '*' takes every item of a list."""
    nodes = [node]
    for step in path:
        nxt = []
        for n in nodes:
            if step == "*":
                if isinstance(n, list):
                    nxt += n
                continue
            if not isinstance(n, dict):
                continue
            for k in step.split("|"):
                if k in n:
                    nxt.append(n[k])
                    break
        nodes = nxt
    return nodes


def _main_sprite(node):
    """Reduce a direction dict or variation list to one sprite definition."""
    for _ in range(4):
        if isinstance(node, list):
            node = node[0] if node else None
        elif isinstance(node, dict) and not any(k in node for k in SPRITE_KEYS):
            for k in ("north", "animation", "structure", "picture", "sheet"):
                if k in node:
                    node = node[k]
                    break
            else:
                return None
        else:
            break
    return node if isinstance(node, dict) else None


def layers_of(sprite):
    """Flatten a sprite definition into its drawable layers (dicts with one image source)."""
    if sprite is None:
        return []
    if "layers" in sprite:
        return [l for s in sprite["layers"] for l in layers_of(s)]
    if "sheets" in sprite:
        return [l for s in sprite["sheets"] for l in layers_of(s)]
    if "sheet" in sprite:
        return layers_of(sprite["sheet"])
    return [sprite]


def is_drawn_separately(layer):
    """Shadows, glows, lights and player-colour masks are separate passes in the game."""
    return bool(layer.get("draw_as_shadow") or layer.get("draw_as_glow") or layer.get("draw_as_light")
                or layer.get("apply_runtime_tint") or layer.get("tint_as_overlay")
                or layer.get("blend_mode") in ("additive", "additive-soft", "multiplicative",
                                               "multiplicative-with-alpha"))


def _xy(v):
    if v is None:
        return 0.0, 0.0
    if isinstance(v, dict):
        return float(v.get("x", 0)), float(v.get("y", 0))
    return float(v[0]), float(v[1])


def oriented_layer(layer, octant, *, divisions=8):
    """Select frame zero at an exact fraction of a turn clockwise from north.

    This handles the vehicle sheets used in the direction validation. Do not
    interpolate, rotate a raster, or fall back to north for an invalid frame.
    """
    if divisions % 2 or octant not in range(divisions):
        raise ValueError("expected an index within an evenly divided turn")
    count = layer.get("direction_count", 1)
    if count == 1 or not octant:
        return layer
    turns = divisions // 2 if layer.get("back_equals_front") else divisions
    direction, remainder = divmod((octant % turns) * count, turns)
    if remainder:
        raise ValueError("direction is not present in this sheet")
    frames = layer.get("frame_count", 1)
    index = direction * frames
    x, y = _xy(layer["position"]) if "position" in layer else (layer.get("x", 0), layer.get("y", 0))
    if "stripes" in layer:
        for stripe in layer["stripes"]:
            columns = stripe["width_in_frames"]
            length = columns * stripe["height_in_frames"]
            if index < length:
                filename = stripe["filename"]
                x, y = stripe.get("x", x), stripe.get("y", y)
                row, col = divmod(index, columns)
                break
            index -= length
        else:
            raise ValueError("direction outside the available stripes")
    else:
        row, col = divmod(index, layer.get("line_length") or frames)
        if "filenames" in layer:
            file_index, row = divmod(row, layer["lines_per_file"])
            filename = layer["filenames"][file_index]
        else:
            filename = layer["filename"]
    result = dict(layer)
    result.pop("stripes", None)
    result.pop("filenames", None)
    w, h = _frame_size(layer)
    result.update(filename=filename, position=(x + col * w, y + row * h))
    return result


def _frame_size(layer):
    size = layer.get("size")
    if isinstance(size, dict):
        size = _xy(size)
    if isinstance(size, (int, float)):
        size = (size, size)
    w = layer.get("width") or (size and size[0])
    h = layer.get("height") or (size and size[1])
    if not w or not h:
        raise ValueError("missing frame dimensions")
    return w, h


def frame0(layer, files):
    """(image at 64 px/tile, shift in px at 64 px/tile) of a layer's first frame."""
    if "filename" in layer:
        fn = layer["filename"]
    elif "filenames" in layer:
        fn = layer["filenames"][0]
    elif "stripes" in layer:
        fn = layer["stripes"][0]["filename"]
    else:
        raise ValueError("layer without an image")
    sheet = files.open(fn)
    w, h = _frame_size(layer)
    x, y = _xy(layer.get("position")) if "position" in layer else (layer.get("x", 0), layer.get("y", 0))
    if "stripes" in layer:
        stripe = layer["stripes"][0]
        x, y = stripe.get("x", x), stripe.get("y", y)
    if not w or not h or x < 0 or y < 0 or x + w > sheet.width or y + h > sheet.height:
        raise ValueError(f"{fn}: missing or out-of-bounds frame size/position")
    im = sheet.crop((int(x), int(y), int(x + w), int(y + h)))
    scale = float(layer.get("scale", 1.0))
    f = scale * PPT / 32.0                    # scale 1 = 32 px/tile, scale 0.5 = 64 px/tile
    if abs(f - 1) > 1e-6:
        im = im.resize((max(1, round(im.width * f)), max(1, round(im.height * f))), Image.LANCZOS)
    sx, sy = _xy(layer.get("shift"))
    return im, (sx * PPT, sy * PPT)


def _moved(layer, dx, dy):
    sx, sy = _xy(layer.get("shift"))
    return {**layer, "shift": [sx + dx, sy + dy]}


def always_drawn(proto):
    """(under, over): layers of working visualisations drawn even when idle (the electric mining
    drill's body, the pumpjack's base), split by draw order. Status lamps and tinted effects are
    left out."""
    under, over = [], []
    for wv in (proto.get("graphics_set") or {}).get("working_visualisations") or []:
        if not wv.get("always_draw") or wv.get("apply_tint"):
            continue
        sprite = _main_sprite(wv.get("north_animation") or wv.get("animation"))
        dx, dy = _xy(wv.get("north_position"))
        layers = [_moved(l, dx, dy) for l in layers_of(sprite)]
        (under if wv.get("secondary_draw_order", 0) < 0 else over).extend(layers)
    return under, over


def main_layers(ptype, proto):
    """The sprite layers that make up an entity's main picture, bottom to top."""
    paths = TURRET if kind_of(ptype) == "turret" and ptype != "artillery-turret" else MAIN.get(ptype, FALLBACK)
    out = []
    for path in paths:
        for node in _pick(proto, path):
            out += layers_of(_main_sprite(node))
        if out and paths is FALLBACK:
            break
    under, over = always_drawn(proto)
    return under + out + over


def place(frames):
    """Stack (image, shift) pairs as the game draws them. Returns (image, origin): origin is the
    entity's position in the image, in px."""
    boxes = [(im, sx - im.width / 2, sy - im.height / 2) for im, (sx, sy) in frames]
    x0 = math.floor(min(x for _, x, _ in boxes))
    y0 = math.floor(min(y for _, _, y in boxes))
    x1 = max(x + im.width for im, x, _ in boxes)
    y1 = max(y + im.height for im, _, y in boxes)
    out = Image.new("RGBA", (int(math.ceil(x1 - x0)), int(math.ceil(y1 - y0))))
    for im, x, y in boxes:
        layer = Image.new("RGBA", out.size)
        layer.paste(im, (int(round(x - x0)), int(round(y - y0))))
        out = Image.alpha_composite(out, layer)
    return out, (-x0, -y0)


def footprint(proto):
    """(width, height) in tiles from the collision box."""
    box = proto["collision_box"]
    if isinstance(box, dict):
        box = [box["left_top"], box["right_bottom"]]
    (x0, y0), (x1, y1) = map(_xy, box)
    return (proto.get("tile_width") or max(1, math.ceil(round(x1 - x0, 2))),
            proto.get("tile_height") or max(1, math.ceil(round(y1 - y0, 2))))


def entity_sprites(data, name, files, *, octant=0):
    """What the game draws for an entity, frame 0, north by default, at 64 px per tile:
    {"main": (image, origin), "shadow": (image, origin) or None, "kind", "type", "tiles"}."""
    ptype, proto = find_entity(data, name)
    layers = main_layers(ptype, proto)
    if octant:
        if not any(l.get("direction_count", 1) > 1 and not is_drawn_separately(l) for l in layers):
            raise ValueError(f"{name} has no rotating body")
        layers = [oriented_layer(l, octant) for l in layers
                  if not is_drawn_separately(l) or l.get("draw_as_shadow")]
    main = [frame0(l, files) for l in layers if not is_drawn_separately(l)]
    shadow = [frame0(l, files) for l in layers if l.get("draw_as_shadow")]
    if not main:
        sys.exit(f"{name} ({ptype}): unsupported picture layout. Use score.py --image with a single frame.")
    return {"main": place(main), "shadow": place(shadow) if shadow else None,
            "kind": kind_of(ptype), "type": ptype, "tiles": None if octant else footprint(proto)}


def entity_image(data, name, files):
    """(composited RGBA image at 64 px/tile, kind, prototype type) for an entity."""
    s = entity_sprites(data, name, files)
    return s["main"][0], s["kind"], s["type"]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--entity", help="entity name")
    ap.add_argument("--mod", action="append", default=[], help="mod folder or zip to load (repeatable)")
    ap.add_argument("--enable", action="append", help="built-in mod to enable (default: base only)")
    ap.add_argument("--out", help="write the composited frame here")
    ap.add_argument("--list", choices=sorted(PEER_SETS), help="print the vanilla peer set of a kind")
    ap.add_argument("--factorio", help="factorio executable")
    a = ap.parse_args(argv)
    if a.list:
        print("\n".join(PEER_SETS[a.list]))
        return
    if not a.entity:
        ap.error("--entity is required")
    try:
        data = dump(a.mod, a.enable, a.factorio)
        _, data_dir = find_game(a.factorio)
        im, kind, ptype = entity_image(data, a.entity, Files(data_dir, a.mod))
    except (ValueError, OSError) as e:
        ap.error(str(e))
    print(f"{a.entity}: {ptype} ({kind}), {im.width}x{im.height} px at {PPT} px/tile")
    if a.out:
        im.save(a.out)


if __name__ == "__main__":
    main()
