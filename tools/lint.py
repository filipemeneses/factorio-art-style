#!/usr/bin/env python3
"""Technical audit of the sprite definitions of any Factorio 2.x mod.

    python tools/lint.py mods/fa-chemical-works
    python tools/lint.py path/to/some-mod_1.2.3.zip --extra-mod path/to/its-dependency
    python tools/lint.py base --entity assembling-machine-2 --entity gun-turret

It runs the game's data stage (`factorio --dump-data` through tools/gamedata.py: headless, a
throwaway profile, a couple of seconds, cached in .cache/gamedata) to get the final prototypes
exactly as the game sees them, after every data-updates and data-final-fixes. It does it twice,
with and without the mod, so it knows which entities the mod adds. The entities it checks are those the mod adds plus those whose graphics use the mod's files
(or the ones named with --entity). For each one it walks every sprite, animation and icon
definition (graphics_set, working_visualisations, turret states, vehicle animations, pictures,
water reflections, icons...) and reports, with the key path and file:

  * files that are missing or unreadable;
  * images wider than the engine's 8192 px limit and frames over 4096 px;
  * frame rectangles that fall outside the image, frame grids that don't divide the image, and
    sheets holding frames that frame_count / line_length / direction_count never read;
  * scale and shift that put HR pixels off the 64 px/tile grid (player-built, grid-placed entities);
  * shadow-looking layers without draw_as_shadow, light or glow layers drawn as normal sprites
    (black boxes), and body layers with no transparency;
  * no runtime-tint mask where most vanilla entities of the same type have one;
  * icon files whose size doesn't match icon_size (and custom mipmap levels);
  * looping animations whose last frame doesn't flow into the first;
  * layers of one animation with different cycle lengths;
  * sprites much larger than the selection box, and tall sprites the entity GUI crops;
  * graphics inherited from a copied vanilla prototype, and image files nothing uses.

Every rule, name and limit comes from the game's own prototype docs
(doc-html/prototype-api.json in the install) or from measuring vanilla; see docs/WORKFLOW.md.
It writes lint.md and lint.json (one entry per issue, with a fix hint) to --out, prints the
Markdown, and exits 1 if there is any error (2 with --strict and any warning, 3 if the data stage
fails).
"""

import argparse
import io
import json
import math
import re
import sys
import time
import zipfile
from collections import defaultdict
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gamedata  # noqa: E402  (the data stage: factorio --dump-data, cached)
import ingame_shot as game  # noqa: E402  (mod dependencies)

Image.MAX_IMAGE_PIXELS = None

# ---------------------------------------------------------------- limits, from the game's prototype docs
# AnimationParameters::line_length, RotatedSprite::line_length: "The game engine limits the width of
# any input files to 8192px".
MAX_IMAGE_WIDTH = 8192
# SpriteSource / AnimationParameters width, height, size: "Width and height may only be in the range of 0-4096".
MAX_FRAME_SIZE = 4096
# AnimationFrameSequence: "There is a limit for (actual) animation length of 255 frames".
MAX_ANIMATION_LENGTH = 255
# IconData::scale: expected icon size is 64 for every prototype except technologies (256),
# achievements and item groups (128), shortcuts (32/24) and starmap icons (512).
EXPECTED_ICON_SIZE = {"technology": 256, "achievement": 128, "item-group": 128, "shortcut": 32}
# The HR convention: scale 0.5, so one sprite pixel is 1/64 tile and lands 1:1 on screen at 64 px/tile.
TILE_PX_AT_SCALE_1 = 32
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".bmp", ".tga", ".gif", ".webp")
SEVERITIES = ("error", "warning", "info")
# Vehicle prototype types (VehiclePrototype in the docs): placed off the grid, but get the look rules.
VEHICLES = {"car", "spider-vehicle", "locomotive", "cargo-wagon", "fluid-wagon", "artillery-wagon",
            "infinity-cargo-wagon"}

# Where a sprite isn't part of the entity's own look, the art rules (grid, scale, flags by content,
# masks, size) don't apply. Path fragments.
NOT_BODY = ("reflection", "radius_visualisation", "circuit_connector", "integration_patch",
            "icon_draw_specification", "alert", "remnants", "corpse", "minimap_representation",
            "fluid_background", "window_background", "flow_sprite", "gas_flow", "connection_patches",
            "heat_glow", "activity_led", "led_light", "rail_overlay", "temperature_flow", "underwater",
            "connection", "uv_map")
# Engine placeholders that draw nothing.
PLACEHOLDERS = {"__core__/graphics/empty.png"}
# Animations that play once or follow a state (opening, raising, connecting), not a loop: the seam
# check skips them. Gates play their animations by opening progress.
ONE_SHOT = re.compile(r"preparing|folding|raising|lowering|opening|closing|starting|ending|"
                      r"_in_|_out_|transition|build|unfold|dying|spawn|launch|door|arm_|"
                      r"rising|landing|deploy|ending_attack|frozen|hatch|connection|warm|cool|folded|indicator", re.I)
# The same, from the file name (vanilla's electromagnetic plant: ...-warm-up.png, ...-cool-down.png)
ONE_SHOT_FILE = re.compile(r"warm-?up|cool-?down|rising|raising|lowering|opening|closing|folding|"
                           r"unfolding|preparing|transition|start-?up|shut-?down", re.I)
NON_LOOP_TYPES = {"gate"}
# Rails draw far outside their selection boxes by design; the size checks skip them.
def is_rail(ptype):
    return "rail" in ptype and "signal" not in ptype


# oversize: how far past the selection box the visible sprite may reach (left, right or below), in
# tiles: the larger of these. Vanilla base reaches at most 1.52 (train stop, over its track), then
# 1.06 (steam engine); see docs/WORKFLOW.md "Lint the sprite definitions"
OVERSIZE_TILES = 1.6
OVERSIZE_FRACTION = 0.5


def box_of(b):
    """((x0, y0), (x1, y1)) from a BoundingBox in either form, or None."""
    if not b:
        return None
    if isinstance(b, dict):
        b = [b.get("left_top"), b.get("right_bottom")]
    (a, c) = b[0], b[1]
    pt = lambda v: (float(v["x"]), float(v["y"])) if isinstance(v, dict) else (float(v[0]), float(v[1]))  # noqa: E731
    return pt(a), pt(c)


# ---------------------------------------------------------------- issues

class Report:
    def __init__(self):
        self.issues = []
        self._seen = set()

    def add(self, severity, rule, entity, key, message, hint, file=None, ptype=None):
        sig = (severity, rule, entity, key, file, message)
        if sig in self._seen:
            return
        self._seen.add(sig)
        self.issues.append({"severity": severity, "rule": rule, "entity": entity, "type": ptype,
                            "key": key, "file": file, "message": message, "hint": hint})


# ---------------------------------------------------------------- running the data stage

def mod_name_of(spec, data_dir):
    """(name, info, source path or None) for a mod folder, a mod zip or a built-in mod name."""
    p = Path(spec)
    if p.is_dir() or (p.is_file() and p.suffix == ".zip"):
        try:
            info = gamedata.mod_info(p)
        except (ValueError, OSError) as e:
            sys.exit(str(e))
        return info["name"], info, p.resolve()
    if spec in gamedata.BUILTIN and (data_dir / spec / "info.json").is_file():
        return spec, gamedata.mod_info(data_dir / spec), None
    sys.exit(f"{spec}: not a mod folder, a mod zip or a built-in mod in {data_dir}")


def load_data(exe, data_dir, targets, extras, enable):
    """(data.raw with the mods under test, data.raw without them or None), both from
    gamedata.dump() (the repo's one data-stage runner; cached in .cache/gamedata). Both runs enable
    the same built-in mods, minus the built-ins under test and those that need them. For `base`
    there is no run without it: entities are then picked by whose files they use."""
    names = {n for n, _, _ in targets}
    folders = [src for _, _, src in targets + extras if src is not None]
    builtin = [n for n, _, src in targets + extras if src is None]
    on = gamedata.enabled_mods(data_dir, [*enable, *builtin], [i for _, i, s in targets + extras if s is not None])
    data = gamedata.dump(mods=folders, enable=sorted(on), exe=exe)
    if "base" in names:
        return data, None
    keep_on = sorted(b for b in on if not (gamedata.enabled_mods(data_dir, [b], []) & names))
    keep = [src for n, info, src in extras
            if src is not None and not ({d.lstrip("+ ") for d in game.required_deps(info)} & names)]
    try:
        baseline = gamedata.dump(mods=keep, enable=keep_on, exe=exe)
    except SystemExit as e:
        print(f"warning: the run without {', '.join(sorted(names))} failed ({str(e).splitlines()[0]}); "
              "checking the entities that use its files")
        baseline = None
    return data, baseline


# ---------------------------------------------------------------- prototype docs (entity types)

def entity_types(game_root):
    """Prototype type names that are entities, from doc-html/prototype-api.json (None if absent)."""
    doc = game_root / "doc-html" / "prototype-api.json"
    if not doc.is_file():
        return None
    protos = {p["name"]: p for p in json.loads(doc.read_text(encoding="utf-8"))["prototypes"]}

    def is_entity(n):
        while n:
            if n == "EntityPrototype":
                return True
            n = protos[n].get("parent")
        return False
    return {p["typename"] for p in protos.values() if p.get("typename") and is_entity(p["name"])}


def looks_like_entity(proto):
    return "collision_box" in proto or "selection_box" in proto or "max_health" in proto


# ---------------------------------------------------------------- files

class Files:
    """Resolves __mod__/path names to files in the game's data folder, mod folders or mod zips, and
    caches image headers. Pixels are loaded one image at a time by the caller."""

    def __init__(self, data_dir, mod_sources):
        self.data_dir = data_dir
        self.sources = dict(mod_sources)  # mod name -> folder or zip path
        self._zips = {}
        self._info = {}

    def split(self, fname):
        m = re.match(r"^__([^/]+)__/(.*)$", fname)
        return (m.group(1), m.group(2)) if m else (None, fname)

    def _zip(self, path):
        if path not in self._zips:
            z = zipfile.ZipFile(path)
            top = next((n.split("/")[0] for n in z.namelist() if n.endswith("/info.json") and n.count("/") == 1), "")
            self._zips[path] = (z, top)
        return self._zips[path]

    def read(self, fname):
        """Bytes of a file, or raises FileNotFoundError / KeyError (unknown mod)."""
        mod, rel = self.split(fname)
        if mod is None:
            raise KeyError("not a __mod__/ path")
        src = self.sources.get(mod)
        if src is None:
            d = self.data_dir / mod
            if d.is_dir():
                src = d
            else:
                raise KeyError(f"mod '{mod}' is not loaded")
        if src.is_dir():
            return (src / rel).read_bytes()
        z, top = self._zip(src)
        try:
            return z.read(f"{top}/{rel}")
        except KeyError:
            raise FileNotFoundError(fname)

    def info(self, fname):
        """(width, height, mode) or an error string."""
        if fname not in self._info:
            try:
                with Image.open(io.BytesIO(self.read(fname))) as im:
                    self._info[fname] = (im.size[0], im.size[1], im.mode, "transparency" in im.info)
            except FileNotFoundError:
                self._info[fname] = "missing"
            except KeyError as e:
                self._info[fname] = f"unknown-mod: {e.args[0] if e.args else e}"
            except Exception as e:  # noqa: BLE001  (PIL raises many kinds)
                self._info[fname] = f"unreadable: {e}"
        return self._info[fname]

    def pixels(self, fname):
        """RGBA uint8 array."""
        with Image.open(io.BytesIO(self.read(fname))) as im:
            return np.asarray(im.convert("RGBA"))

    def mod_files(self, mod):
        """All image files of a mod (for the unused-file check)."""
        src = self.sources.get(mod) or (self.data_dir / mod if (self.data_dir / mod).is_dir() else None)
        if src is None:
            return []
        if src.is_dir():
            return [f"__{mod}__/{p.relative_to(src).as_posix()}" for p in src.rglob("*")
                    if p.suffix.lower() in IMAGE_EXTS and ".git" not in p.parts]
        z, top = self._zip(src)
        return [f"__{mod}__/{n[len(top) + 1:]}" for n in z.namelist() if n.lower().endswith(IMAGE_EXTS)]


# ---------------------------------------------------------------- walking the prototypes

def is_image(f):
    return isinstance(f, str) and f.lower().endswith(IMAGE_EXTS)


def leaf_files(d):
    """The image files a sprite definition loads. Per the Animation docs, `filenames` is only loaded
    without `stripes`, and `filename` only without both."""
    if d.get("stripes"):
        return [s["filename"] for s in d["stripes"] if isinstance(s, dict) and is_image(s.get("filename"))]
    if d.get("filenames"):
        fs = [f for f in d["filenames"] if is_image(f)]
        need = filenames_needed(d)
        return fs[:need] if need else fs
    return [d["filename"]] if is_image(d.get("filename")) else []


def filenames_needed(d):
    """How many of `filenames` the game reads: each file holds lines_per_file lines of `slice`
    (else line_length) pictures. None when that isn't set."""
    per_line = int(d.get("slice") or d.get("line_length") or 0)
    lpf = int(d.get("lines_per_file") or 0)
    if not per_line or not lpf:
        return None
    return math.ceil(pictures_read(d) / (per_line * lpf))


def icon_files(proto):
    out = [proto.get(k) for k in ("icon", "dark_background_icon")]
    for k in ("icons", "dark_background_icons"):
        out += [i.get("icon") for i in proto.get(k) or [] if isinstance(i, dict)]
    return [f for f in out if is_image(f)]


def is_leaf(d):
    return isinstance(d, dict) and "layers" not in d and bool(leaf_files(d))


LIGHT_TEXTURES = set()  # ids of leaves that are LightDefinition pictures (light textures, not sprites)
OWN_RENDER_LAYER = set()  # ids of leaves whose struct sets render_layer (drawn where the prototype says)


def walk(node, path, out_leaves, out_groups, in_light=False, parent=None):
    """Collect sprite leaves (path, dict) and layer groups (path, [layer dicts])."""
    if isinstance(node, dict):
        if isinstance(node.get("layers"), list):
            out_groups.append((path, node["layers"]))
        if is_leaf(node):
            out_leaves.append((path, node))
            if in_light:
                LIGHT_TEXTURES.add(id(node))
            if isinstance(parent, dict) and "render_layer" in parent:
                OWN_RENDER_LAYER.add(id(node))
            return
        light_def = "intensity" in node and "picture" in node  # LightDefinition
        for k, v in node.items():
            if k in ("icon", "icons", "dark_background_icon", "dark_background_icons"):
                continue  # icons are checked separately
            walk(v, f"{path}.{k}" if path else k, out_leaves, out_groups, in_light or (light_def and k == "picture"), node)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            walk(v, f"{path}[{i}]", out_leaves, out_groups, in_light, parent)


def is_body(path, leaf):
    """Part of the entity's own look (not a reflection, connector, overlay or light texture)."""
    return id(leaf) not in LIGHT_TEXTURES and not any(t in path for t in NOT_BODY)


def is_effect(leaf):
    """Glow, light and additive layers: soft by nature, so the pixel-grid rules don't apply."""
    fl = flags_of(leaf)
    return fl["glow"] or fl["light"] or fl["additive"]


def shadow_key(path):
    """Keys the engine itself draws as shadows (inserter hand_*_shadow, projectile shadow...)."""
    return any("shadow" in k.lower() for k in re.findall(r"[A-Za-z_][\w-]*", path))


def frame_size(d):
    size = d.get("size")
    if size is not None:
        return (int(size[0]), int(size[1])) if isinstance(size, list) else (int(size), int(size))
    return d.get("width"), d.get("height")


def is_sheet(path):
    """A SpriteNWaySheet (Sprite4Way/8Way/16Way `sheet` or `sheets`)."""
    return bool(re.search(r"(^|\.)(sheet|sheets\[\d+\])$", path))


def sheet_frames(d):
    """(frames per direction, directions, frames read or None for all) of a leaf's sheet.
    frame_count stays the stride between directions, but with `frame_sequence` only the frames it
    names are read (AnimationFrameSequence: indices may repeat or skip; unused frames aren't
    loaded): vanilla's worms read 9 of 10 frames per direction, the cryogenic plant 88 frames
    with frame_count 192. `duplicate_first_direction` isn't in the prototype docs: vanilla's
    railgun turret uses it on sheets that hold only the first direction's frames."""
    F = int(d.get("frame_count", 1) or 1)
    D = 1 if d.get("duplicate_first_direction") else int(d.get("direction_count", 1) or 1)
    seq = d.get("frame_sequence")
    read = {int(i) - 1 for i in seq} if seq and "variation_count" not in d else None
    return F, D, read


def pictures_read(d):
    """How many pictures into the sheet (in reading order) a leaf reaches."""
    F, D, read = sheet_frames(d)
    if "variation_count" in d:
        return F * int(d["variation_count"] or 1)
    return (D - 1) * F + (max(read) + 1 if read else F)


def layout(d, img_size, sheet=False):
    """Every frame rectangle a leaf reads: (cells, ordered, D, F) where cells is a list of
    (direction, frame, file, x, y). ordered=False when the frame order isn't modelled (variation
    sheets, `slice`), so only the bounds are checked. The layouts were checked against vanilla:
    RotatedAnimation rows are directions (gun-turret-raising: 5 frames x 4 directions, line_length 0),
    rotated stripes tile frames x directions in bands (car, character), and with `filenames` each
    file holds lines_per_file lines of `slice` (else line_length) pictures (biter-attack, locomotive)."""
    w, h = frame_size(d)
    if not w or not h:
        return None
    x0, y0 = int(d.get("x", 0)), int(d.get("y", 0))
    if x0 == 0 and y0 == 0 and isinstance(d.get("position"), list):
        x0, y0 = int(d["position"][0]), int(d["position"][1])
    F, D, read = sheet_frames(d)
    rotated = "direction_count" in d
    L = int(d.get("line_length", 0) or 0)
    ordered = True
    if sheet and "variation_count" not in d and "frame_count" not in d:
        # SpriteNWaySheet: `frames` pictures in one row; default 4, 8 or 16 (the N of the SpriteNWay)
        n = d.get("frames")
        if not isinstance(n, int):
            fits = [k for k in (16, 8, 4) if img_size and x0 + k * w <= img_size[0]]
            n = fits[0] if fits else 4
        F, D, L, rotated = int(n), 1, 0, False
    if "variation_count" in d:  # SpriteSheet / AnimationSheet: variations along the line
        V = int(d["variation_count"])
        F, D = V * F, 1
        L = L or V
        ordered = False
    if "slice" in d and int(d["slice"]) != F:
        ordered = False

    cells = []
    if d.get("stripes"):
        if rotated:
            cur_f = cur_d = 0
            for s in d["stripes"]:
                wf, hf = int(s.get("width_in_frames", F)), int(s.get("height_in_frames", D))
                sx, sy = int(s.get("x", 0)), int(s.get("y", 0))
                for dd in range(hf):
                    for ff in range(wf):
                        cells.append((cur_d + dd, cur_f + ff, s["filename"], sx + ff * w, sy + dd * h))
                cur_f += wf
                if cur_f >= F:
                    cur_f, cur_d = 0, cur_d + hf
        else:
            i = 0
            for s in d["stripes"]:
                wf, hf = int(s["width_in_frames"]), int(s["height_in_frames"])
                sx, sy = int(s.get("x", 0)), int(s.get("y", 0))
                for r in range(hf):
                    for c in range(wf):
                        cells.append((0, i, s["filename"], sx + c * w, sy + r * h))
                        i += 1
        return cells, ordered, D, F

    total = D * F
    files = [f for f in d.get("filenames") or [] if is_image(f)] or [d.get("filename")]
    if L == 0:
        if rotated and F > 1:
            L = F  # RotatedAnimation: one direction per row (vanilla gun-turret-raising: 5 frames x 4 directions)
        elif rotated and img_size and x0 + D * w > img_size[0] and y0 + D * h <= img_size[1]:
            L = 1  # a 1-frame RotatedAnimation: directions down one column
        else:
            L = total  # RotatedSprite and Animation: "0 means that all the pictures are in one horizontal line"
    per_file = None
    if d.get("filenames"):
        if d.get("slice"):
            L = int(d["slice"])
        lpf = int(d.get("lines_per_file") or 0)
        per_file = L * lpf if lpf else None
    for i in range(total):
        di, fi = divmod(i, F)
        if read is not None and fi not in read:
            continue
        if per_file:
            k, j = divmod(i, per_file)
            fname = files[min(k, len(files) - 1)]
        else:
            j, fname = i, files[0]
        cells.append((di, fi, fname, x0 + (j % L) * w, y0 + (j // L) * h))
    return cells, ordered, D, F


# ---------------------------------------------------------------- checks

def fmt_px(v):
    return f"{v:g}"


def by_pixel(shift):
    return f"util.by_pixel({fmt_px(shift[0] * 32)}, {fmt_px(shift[1] * 32)})"


def shift_of(d):
    s = d.get("shift") or [0, 0]
    if isinstance(s, dict):
        s = [s.get("x", 0), s.get("y", 0)]
    return float(s[0]), float(s[1])


def flags_of(d):
    blend = d.get("blend_mode", "normal")
    return {"shadow": bool(d.get("draw_as_shadow")), "glow": bool(d.get("draw_as_glow")),
            "light": bool(d.get("draw_as_light")), "blend": blend,
            "additive": blend in ("additive", "additive-soft"), "tint": bool(d.get("apply_runtime_tint"))}


def name_hint(fname):
    base = fname.rsplit("/", 1)[-1].lower()
    if re.search(r"(^|[-_])mask([-_.]|\d|$)", base):
        return "mask"
    if "shadow" in base:
        return "shadow"
    if re.search(r"(^|[-_])(light|lights|glow|emission|emissive)([-_.]|\d|$)", base):
        return "light"
    return None


def content_stats(stack):
    """stack: (n, h, w, 4) uint8. Fractions used to tell shadows, lights and bodies apart."""
    a = stack[..., 3].astype(np.float32) / 255
    rgbmax = stack[..., :3].max(-1).astype(np.float32) / 255
    vis = a > 0.02
    nvis = int(vis.sum())
    if nvis == 0:
        return {"visible": 0.0}
    opaque = a > 0.9
    nop = int(opaque.sum())
    return {
        "visible": nvis / a.size,
        "dark_visible": float((rgbmax[vis] < 0.06).mean()),          # visible pixels that are black
        "mean_alpha": float(a[vis].mean()),
        "opaque": nop / a.size,
        "black_opaque": float((rgbmax[opaque] < 0.04).mean()) if nop else 0.0,  # opaque black pixels
        "bright_opaque": float((rgbmax[opaque] > 0.3).mean()) if nop else 0.0,
    }


def seam(frames):
    """(wrap difference, median step difference) over a frame sequence, premultiplied RGBA in 0..1."""
    f = frames.astype(np.float32) / 255
    f[..., :3] *= f[..., 3:4]
    steps = [np.abs(f[i + 1] - f[i]).mean() for i in range(len(f) - 1)]
    steps = [x for x in steps if x > 1e-6] or [0.0]  # frames held by frame_sequence repeats
    wrap = float(np.abs(f[0] - f[-1]).mean())
    return wrap, float(np.median(steps))


class Linter:
    def __init__(self, data, files, report, targets, owner_mods, entity_type_set, args):
        self.data = data
        self.files = files
        self.r = report
        self.targets = targets        # [(type, name)]
        self.owner_mods = owner_mods  # mod names whose files are "ours"
        self.etypes = entity_type_set
        self.args = args
        self.refs = defaultdict(list)  # file -> [(ref dict)] for every leaf in the whole dump
        self.leaves = {}               # (type, name) -> [(path, leaf)]
        self.groups = {}

    # ---- collection over the whole dump (file coverage needs every use of a sheet)
    def collect(self):
        for ptype, protos in self.data.items():
            if not isinstance(protos, dict):
                continue
            for name, proto in protos.items():
                if not isinstance(proto, dict):
                    continue
                leaves, groups = [], []
                walk(proto, "", leaves, groups)
                if (ptype, name) in self.target_set:
                    self.leaves[(ptype, name)] = leaves
                    self.groups[(ptype, name)] = groups
                for path, leaf in leaves:
                    for f in set(leaf_files(leaf)):
                        self.refs[f].append(((ptype, name), path, leaf))

    def entity(self, key):
        return self.data[key[0]][key[1]]

    def own(self, fname):
        return self.files.split(fname)[0] in self.owner_mods

    def run(self):
        self.target_set = set(self.targets)
        self.collect()
        stats = {}
        for key in self.targets:
            stats[key] = self.check_entity(key)
        self.art = {k: v["art"] for k, v in stats.items()}
        self.check_files(stats)
        self.check_unused_files()
        return stats

    # ---- per entity
    def check_entity(self, key):
        ptype, name = key
        e = self.entity(key)
        add = lambda sev, rule, path, msg, hint, file=None: self.r.add(sev, rule, name, path, msg, hint, file, ptype)  # noqa: E731
        flags = e.get("flags") or []
        grid = "player-creation" in flags and "placeable-off-grid" not in flags
        leaves = self.leaves.get(key, [])
        # "art" entities get the look rules: player-built ones on the grid, and vehicles. Effects
        # (explosions, projectiles, corpses, beams...) only get the file and size checks.
        st = {"grid": grid, "art": grid or ptype in VEHICLES, "has_tint": False, "foreign": defaultdict(list)}
        own_any = any(self.own(f) for _, l in leaves for f in leaf_files(l))

        for path, leaf in leaves:
            fl = flags_of(leaf)
            body = is_body(path, leaf)
            fs = leaf_files(leaf)
            if set(fs) <= PLACEHOLDERS:
                continue
            if fl["tint"]:
                st["has_tint"] = True
            mods = {self.files.split(f)[0] for f in fs} - {"core"}  # __core__ holds the engine's shared art
            # (not for the built-in mods, which share their art on purpose)
            if (own_any and mods and not (mods & self.owner_mods) and id(leaf) not in LIGHT_TEXTURES
                    and not self.owner_mods & set(gamedata.BUILTIN)):
                st["foreign"][", ".join(sorted(m for m in mods if m))].append(path)
            w, h = frame_size(leaf)
            # frame size against the documented range
            if w is None or h is None:
                add("error", "frame-size", path, "no width/height or size", "set width and height (or size) of one frame")
                continue
            if w > MAX_FRAME_SIZE or h > MAX_FRAME_SIZE:
                add("error", "frame-size", path, f"frame is {w}x{h}; the docs limit width and height to 0-{MAX_FRAME_SIZE}",
                    "split the sprite into layers or render it smaller", fs[0])
            # flags that exclude each other (SpriteParameters::draw_as_*)
            if sum((fl["shadow"], fl["glow"], fl["light"])) > 1:
                on = [k for k in ("shadow", "glow", "light") if fl[k]]
                add("info", "flag-conflict", path, f"draw_as_{' and draw_as_'.join(on)} are both set; only one can be true "
                    "(shadow wins over glow, glow over light)", "keep one draw_as_* flag", fs[0])
            # animation length (AnimationFrameSequence) and mipmaps on animations
            seq = leaf.get("frame_sequence")
            if seq:
                n = len(seq) * int(leaf.get("repeat_count", 1))
                if leaf.get("run_mode") == "forward-then-backward":
                    n += len(seq) - 2
                if n > MAX_ANIMATION_LENGTH:
                    add("error", "animation-length", path, f"frame_sequence plays {n} frames; the limit is {MAX_ANIMATION_LENGTH}",
                        "shorten frame_sequence or lower repeat_count", fs[0])
            if leaf.get("mipmap_count") and int(leaf.get("frame_count", 1)) > 1:
                add("info", "mipmap-animation", path, "mipmap_count is only loaded for icons (flags group=icon or gui) "
                    "and can't be laid out with an animation's frames", "remove mipmap_count", fs[0])
            if leaf.get("filenames") and not leaf.get("stripes"):
                self.check_filenames(add, path, leaf, [f for f in leaf["filenames"] if is_image(f)])
            # scale and shift on the pixel grid
            if grid and body and not is_effect(leaf) and not fl["shadow"] and not shadow_key(path):
                self.check_grid(add, path, leaf, w, h, fs[0])

        for path, layers in self.groups.get(key, []):
            self.check_group(add, path, layers)
        self.check_icons(key, e)
        if st["foreign"] and own_any:
            for mods, paths in st["foreign"].items():
                tops = defaultdict(int)
                for p in paths:
                    tops[re.split(r"[.\[]", p, 1)[0]] += 1
                shown = ", ".join(f"{k} ({n} sprite{'s' if n > 1 else ''})" for k, n in tops.items())
                add("info", "inherited-graphics", ", ".join(tops), f"uses {mods or 'another mod'} graphics in {shown}, "
                    "probably kept from a copied prototype", "check their positions and size fit this entity "
                    "(circuit connector offsets, reflection size), or set the keys to nil")
        return st

    def check_grid(self, add, path, leaf, w, h, file):
        scale = float(leaf.get("scale", 1))
        ppt = TILE_PX_AT_SCALE_1 / scale  # sprite pixels per tile
        if abs(ppt - round(ppt)) > 1e-6 or round(ppt) not in (32, 64, 128):
            add("warning", "scale-grid", path, f"scale {scale:g} draws {ppt:.4g} sprite px per tile, so its pixels never "
                "land on the screen's pixel grid (blurry at every zoom)",
                "render at 64 px/tile and use scale = 0.5 (vanilla HR)", file)
            return
        if round(ppt) == 32:
            add("info", "low-res", path, "scale 1 = 32 px/tile; vanilla 2.x entities are HR (scale 0.5, 64 px/tile) and "
                "this layer looks soft next to them when zoomed in", "render at 64 px/tile and set scale = 0.5", file)
        sx, sy = shift_of(leaf)
        cx, cy = sx * ppt - w / 2, sy * ppt - h / 2  # top-left corner in sprite pixels
        ex, ey = cx - round(cx), cy - round(cy)
        if abs(ex) > 0.02 or abs(ey) > 0.02:
            fixed = ((round(cx) + w / 2) / ppt, (round(cy) + h / 2) / ppt)
            add("info", "shift-grid", path, f"shift {by_pixel((sx, sy))} with a {w}x{h} frame puts the top-left corner "
                f"{fmt_px(round(ex, 3))}, {fmt_px(round(ey, 3))} px off the {round(ppt)} px/tile grid, so it is resampled "
                "(soft) when zoomed in; vanilla keeps 98.7 % of its HR body layers on the grid",
                f"shift = {by_pixel(fixed)}", file)

    def check_filenames(self, add, path, leaf, fs):
        """With `filenames`, each file holds lines_per_file lines of `slice` (else line_length) pictures."""
        per_line = int(leaf.get("slice") or leaf.get("line_length") or 0)
        lpf = int(leaf.get("lines_per_file") or 0)
        if not lpf:
            add("error", "filenames", path, "filenames without lines_per_file (mandatory with filenames)",
                "set lines_per_file to the number of picture lines in each file", fs[0])
            return
        if not per_line:
            return
        total = pictures_read(leaf)
        need = filenames_needed(leaf)
        if need > len(fs):
            add("error", "filenames", path, f"{total} pictures at {per_line} per line and {lpf} lines per file need "
                f"{need} files; filenames lists {len(fs)}", "add the missing files or fix lines_per_file / line_length",
                fs[-1])
        elif need < len(fs):
            # the game never opens them (vanilla's big volcanic rock lists a 17th file that doesn't exist)
            add("info", "filenames", path, f"{total} pictures at {per_line} per line and {lpf} lines per file fill "
                f"{need} files; filenames lists {len(fs)}, so the last {len(fs) - need} are never read",
                "drop the extra files or fix frame_count / direction_count", fs[need])

    def check_group(self, add, path, layers):
        """Layers of one animation share speed and must cover the same cycle."""
        anims = [l for l in layers if isinstance(l, dict) and is_leaf(l)]
        if len(anims) < 2:
            return

        def cycle(l):  # frames (or variations) one pass of the layer shows
            n = len(l["frame_sequence"]) if l.get("frame_sequence") else int(l.get("frame_count", 1))
            return n * int(l.get("variation_count", 1)) * int(l.get("repeat_count", 1))
        cycles = [cycle(l) for l in anims]
        if len(set(cycles)) > 1 and max(cycles) > 1:
            longest = max(cycles)
            odd = [f"layers[{i}] ({c})" for i, (l, c) in enumerate(zip(anims, cycles)) if c != longest]
            add("warning", "layer-cycle", path, f"layers cover different cycle lengths: {', '.join(odd)} vs {longest} "
                "frames (frame_count x repeat_count)", "give each still layer repeat_count = cycle / frame_count "
                f"(e.g. repeat_count = {longest} for a 1-frame layer)")
        speeds = {float(l.get("animation_speed", 1)) for l in anims}
        if len(speeds) > 1:
            add("info", "layer-speed", path, f"layers set different animation_speed ({', '.join(f'{s:g}' for s in sorted(speeds))}); "
                "only the first layer's is used", "set animation_speed once, on the first layer")

    def check_icons(self, key, e):
        ptype, name = key
        protos = [(ptype, name, e)]
        for itype in ("item", "item-with-entity-data", "rail-planner", "item-with-tags"):
            for iname, item in (self.data.get(itype) or {}).items():
                if isinstance(item, dict) and item.get("place_result") == name:
                    protos.append((itype, iname, item))
        for t, n, p in protos:
            expected = EXPECTED_ICON_SIZE.get(t, 64)
            icons = []
            if isinstance(p.get("icons"), list):
                icons = [(f"icons[{i}]", ic.get("icon"), ic.get("icon_size", 64)) for i, ic in enumerate(p["icons"])
                         if isinstance(ic, dict)]
            elif p.get("icon"):
                icons = [("icon", p["icon"], p.get("icon_size", 64))]
            where = name if t == ptype else f"{name} (item {n})"
            if not icons and t == ptype and any(f in (p.get("flags") or []) for f in
                                                ("placeable-neutral", "placeable-player", "placeable-enemy")):
                self.r.add("error", "icon-missing", name, "icon", "no icon or icons; the docs make one mandatory for "
                           "placeable entities", "set icon (64 px) or icons", None, ptype)
            for k, f, size in icons:
                if not is_image(f):
                    continue
                inf = self.files.info(f)
                if isinstance(inf, str):
                    self.r.add("error", "missing-file" if inf == "missing" else "unreadable-file", where, k,
                               f"icon file {inf}", "fix the path (case matters inside zips)", f, t)
                    continue
                W, H = inf[0], inf[1]
                levels = next((n for n in range(1, 9) if W == sum(int(size / 2 ** i) for i in range(n))), None)
                if H != size or levels is None:
                    self.r.add("error", "icon-size", where, k, f"icon_size {size} but the file is {W}x{H}; it must be "
                               f"{size} px tall and {size} px wide, plus {size // 2}, {size // 4}... for each custom mipmap",
                               f"set icon_size = {H}" if W == H else "re-export the icon (a square, or mipmaps in one row)", f, t)
                    continue
                if size != expected:
                    self.r.add("warning", "icon-size", where, k, f"icon_size {size}; the GUI expects {expected} px icons "
                               f"for this prototype and rescales this one", f"export a {expected} px icon", f, t)
                if levels == 1 and t == ptype:
                    self.r.add("info", "icon-mipmaps", where, k, f"no custom mipmaps; the game generates them, but vanilla "
                               f"icons carry 4 hand-tuned levels ({size}+{size // 2}+{size // 4}+{size // 8} px in one row)",
                               "optional: add mipmap levels for crisper icons when zoomed out", f, t)

    # ---- per file: bounds, grids, pixel checks (one image in memory at a time)
    def check_files(self, stats):
        target_files = defaultdict(list)
        for key in self.targets:
            for path, leaf in self.leaves.get(key, []):
                for f in set(leaf_files(leaf)):
                    target_files[f].append((key, path, leaf))
        for f in sorted(target_files):
            uses = target_files[f]
            info = self.files.info(f)
            if isinstance(info, str):
                for key, path, leaf in uses:
                    rule = "missing-file" if info == "missing" else info.split(":")[0]
                    self.r.add("error", rule if rule in ("missing-file", "unknown-mod") else "unreadable-file", key[1],
                               path, f"image {info}", "fix the path: __mod-name__/folder/file.png, case-sensitive in zips",
                               f, key[0])
                continue
            W, H, mode, has_trns = info
            if H > MAX_IMAGE_WIDTH:
                for key, path, _ in uses[:1]:
                    self.r.add("warning", "image-too-tall", key[1], path, f"image is {H} px tall; the docs only state the "
                               f"{MAX_IMAGE_WIDTH} px limit for width, but no vanilla sheet is taller than {MAX_IMAGE_WIDTH} px",
                               "split the sheet with filenames + lines_per_file", f, key[0])
            if W > MAX_IMAGE_WIDTH:
                for key, path, _ in uses[:1]:
                    self.r.add("error", "image-too-wide", key[1], path, f"image is {W} px wide; the engine limits input "
                               f"files to {MAX_IMAGE_WIDTH} px", "lower line_length (more rows) or split the sheet with "
                               "filenames + lines_per_file", f, key[0])
            pixels = None
            if not self.args.no_pixels:
                try:
                    pixels = self.files.pixels(f)
                except Exception as e:  # noqa: BLE001
                    self.r.add("error", "unreadable-file", uses[0][0][1], uses[0][1], f"cannot decode: {e}", "re-export the image", f, uses[0][0][0])
            self.check_coverage(f, W, H)
            for key, path, leaf in uses:
                self.check_leaf_pixels(key, path, leaf, f, W, H, mode, has_trns, pixels, stats[key])
            del pixels
        for key in self.targets:
            self.check_extent(key, stats[key])
            self.check_mask(key, stats[key])

    def check_coverage(self, f, W, H):
        """Frame rectangles outside the image (every use), and unused space on the mod's own sheets."""
        boxes, sizes, aligned = [], set(), True
        for key, path, leaf in self.refs.get(f, []):
            lay = layout(leaf, (W, H), is_sheet(path))
            if lay is None:
                continue
            w, h = frame_size(leaf)
            sizes.add((w, h))
            for (_, _, cf, x, y) in lay[0]:
                if cf != f:
                    continue
                boxes.append((x, y, x + w, y + h))
                if x % w or y % h:
                    aligned = False
                if (x + w > W or y + h > H) and key in self.target_set:
                    self.r.add("error", "outside-image", key[1], path,
                               f"a frame at ({x}, {y}) size {w}x{h} reaches ({x + w}, {y + h}) but the image is {W}x{H}; "
                               "the game refuses to load it", self.count_hint(leaf, W, H), f, key[0])
                    break
        art_use = any(self.art.get(r[0]) and is_body(r[1], r[2]) for r in self.refs.get(f, []))
        if not boxes or not self.own(f) or not art_use or len(sizes) != 1 or not aligned:
            return
        (w, h), = sizes
        used_w = max(b[2] for b in boxes)
        used_h = max(b[3] for b in boxes)
        key, path, leaf = next((r for r in self.refs[f] if r[0] in self.target_set), self.refs[f][0])
        cols = len({b[0] for b in boxes})
        rows = len({b[1] for b in boxes})
        if W % w or H % h:
            # leftover pixels that split evenly over the columns (rows) read mean the frames are really wider
            # (taller) and every frame reads further off: the animation drifts. Otherwise it is a margin.
            rx, ry = W - cols * w, H - rows * h
            drift_x = cols > 1 and 0 < rx < cols * w and rx % cols == 0
            drift_y = rows > 1 and 0 < ry < rows * h and ry % rows == 0
            if drift_x or drift_y:
                true = (w + rx // cols if drift_x else w, h + ry // rows if drift_y else h)
                self.r.add("warning", "grid-mismatch", key[1], path, f"the image ({W}x{H}) is {cols}x{rows} frames of "
                           f"{true[0]}x{true[1]}, but the definition reads {w}x{h}: each frame starts further off and the "
                           "animation drifts", f"width = {true[0]}, height = {true[1]}", f, key[0])
            else:
                self.r.add("info", "grid-mismatch", key[1], path, f"the image ({W}x{H}) is not a whole number of {w}x{h} "
                           f"frames ({W / w:.2f} x {H / h:.2f}); the extra pixels are never read",
                           "harmless margin, or check width/height against the packer", f, key[0])
        elif W - used_w >= w or H - used_h >= h:
            have = (W // w) * (H // h)
            used = len({(b[0], b[1]) for b in boxes})
            # info: vanilla has such sheets (rocket silo steam, belt reader); when frame_count is short
            # and cuts a loop, loop-seam reports what shows
            animated = any(int(r[2].get("frame_count", 1) or 1) > 1 for r in self.refs[f])
            self.r.add("info", "unused-frames", key[1], path,
                       f"the image holds {W // w}x{H // h} = {have} frames of {w}x{h} but the definitions read {used} "
                       f"(up to {used_w}x{used_h} px)" + ("; frame_count may be short, cutting the loop" if animated else ""),
                       self.count_hint(leaf, W, H, unused=True), f, key[0])

    @staticmethod
    def count_hint(leaf, W, H, unused=False):
        w, h = frame_size(leaf)
        cols, rows = W // w, H // h
        F = int(leaf.get("frame_count", 1))
        D = int(leaf.get("direction_count", 1))
        parts = [f"the sheet is {cols} x {rows} frames"]
        if "direction_count" in leaf:
            parts.append(f"direction_count {D} x frame_count {F}")
        else:
            parts.append(f"frame_count {F}")
        parts.append(f"line_length {leaf.get('line_length', 0)}")
        tail = "crop the sheet or raise frame_count" if unused else "match frame_count, direction_count and line_length to it"
        return "; ".join(parts) + f": {tail}"

    def check_leaf_pixels(self, key, path, leaf, f, W, H, mode, has_trns, pixels, st):
        ptype, name = key
        add = lambda sev, rule, msg, hint: self.r.add(sev, rule, name, path, msg, hint, f, ptype)  # noqa: E731
        fl = flags_of(leaf)
        if f in PLACEHOLDERS or not st["art"] or not is_body(path, leaf):
            return
        hint_kind = name_hint(f)
        marked_shadow = fl["shadow"] or shadow_key(path) or id(leaf) in OWN_RENDER_LAYER
        alpha = mode in ("RGBA", "LA", "PA") or has_trns
        lay = layout(leaf, (W, H), is_sheet(path))
        if lay is None:
            return
        cells, ordered, D, F = lay
        w, h = frame_size(leaf)
        mine = [c for c in cells if c[2] == f and c[3] + w <= W and c[4] + h <= H]
        # name-based flag checks (also without pixels)
        if pixels is None and hint_kind == "shadow" and not marked_shadow:
            add("info", "shadow-flag", "the file is named like a shadow but draw_as_shadow is not set (run without "
                "--no-pixels to check what it holds)", "if it is a shadow, set draw_as_shadow = true")
        if pixels is None and hint_kind == "light" and not (fl["light"] or fl["glow"] or fl["additive"]):
            add("info", "light-flag", "the file is named like a light or glow but has no draw_as_light, draw_as_glow "
                "or additive blend_mode (run without --no-pixels to check what it holds)",
                "if it should glow, set draw_as_glow = true and blend_mode = \"additive\" (vanilla glows)")
        stack = None
        if pixels is not None and mine:
            step = max(1, len(mine) // 64)  # at most 64 frames for the content stats
            stack = np.stack([pixels[y:y + h, x:x + w] for (_, _, _, x, y) in mine[::step]])
        if not alpha and not (fl["light"] or fl["additive"] or marked_shadow) and fl["blend"] == "normal":
            solid = None
            if stack is not None:  # a frame whose border is one flat colour (black) is a background, not art
                border = np.concatenate([stack[:, 0, :, :3], stack[:, -1, :, :3], stack[:, :, 0, :3], stack[:, :, -1, :3]], 1)
                flat = np.abs(border.astype(np.int16) - np.median(border, 1, keepdims=True)).max(-1) <= 6
                solid = float(flat.mean())
            if solid is None or solid > 0.8:
                add("warning", "no-alpha", f"the image has no alpha channel ({mode}), so the whole {w}x{h} frame draws "
                    "opaque" + (f": {solid:.0%} of its border is one flat colour, a background box" if solid else ""),
                    "export as RGBA PNG with a transparent background")
            else:
                add("info", "no-alpha", f"the image has no alpha channel ({mode}): each {w}x{h} frame draws as an opaque "
                    "patch, which is fine only if it lies wholly over the building (vanilla's oil refinery does this)",
                    "export as RGBA PNG unless it is a deliberate patch")
        if stack is None:
            return
        cs = content_stats(stack)
        if cs["visible"] == 0:
            add("warning", "empty-layer", "every frame of this layer is fully transparent", "remove the layer or fix the file")
            return
        if not (marked_shadow or fl["light"] or fl["glow"]) and fl["blend"] == "normal":
            # every visible pixel black: vanilla's shadows (all 427 of them are, mean alpha 0.94 median) or a
            # deliberate darkening overlay (solar panel, landing pad tiles: mean alpha 0.14-0.38)
            black = cs["dark_visible"] > 0.98 and cs["visible"] > 0.01 and hint_kind != "mask" and not fl["tint"]
            named = hint_kind == "shadow" and "overlay" not in f.lower()
            if black and (cs["mean_alpha"] > 0.5 or named):
                add("warning", "shadow-flag", f"the layer is all black ({cs['dark_visible']:.0%} of its pixels, mean alpha "
                    f"{cs['mean_alpha']:.2f}), a shadow, but draw_as_shadow is not set: it draws as a dark picture over "
                    "neighbouring entities and darkens twice where shadows overlap", "set draw_as_shadow = true")
            elif black:
                add("info", "shadow-flag", f"the layer is all black with soft alpha (mean {cs['mean_alpha']:.2f}) and draws "
                    "as a normal sprite: fine for a darkening overlay, but a cast shadow needs draw_as_shadow",
                    "if it is the entity's shadow, set draw_as_shadow = true")
            # vanilla additive layers are opaque rectangles, 81 % black: drawn normally, that is a black box
            black_box = cs["opaque"] > 0.9 and cs["black_opaque"] > 0.5 and cs["bright_opaque"] > 0.002
            if black_box:
                add("error" if hint_kind == "light" else "warning", "light-flag",
                    f"the layer is light on an opaque black background ({cs['black_opaque']:.0%} of its opaque pixels "
                    "are black) and draws with the normal blend mode: a black box",
                    "set draw_as_glow = true and blend_mode = \"additive\" (or draw_as_light = true)")
        # union of the visible area over frames, for the size check. Pipe pictures are drawn at each
        # pipe connection, not at the entity's centre; effect textures (thruster flame) trail away.
        if not (marked_shadow or fl["light"] or is_effect(leaf) or "fluid_box" in path or "effect" in path):
            # a shadow baked into the picture (black, half transparent: vanilla's market) is not the body
            a = stack[..., 3]
            baked_shadow = (stack[..., :3].max(-1) <= 40) & (a < 200)
            vis = ((a > 8) & ~baked_shadow).any(0)
            ys, xs = np.nonzero(vis)
            if len(xs):
                p = float(leaf.get("scale", 1)) / TILE_PX_AT_SCALE_1
                sx, sy = shift_of(leaf)
                box = (sx + (xs.min() - w / 2) * p, sy + (ys.min() - h / 2) * p,
                       sx + (xs.max() + 1 - w / 2) * p, sy + (ys.max() + 1 - h / 2) * p)
                st.setdefault("body_boxes", []).append((path, box, D >= 8))
        # loop seam (not for direction sheets, state-driven or one-shot animations)
        if (ordered and F >= 3 and not ONE_SHOT.search(path) and not ONE_SHOT_FILE.search(f.rsplit("/", 1)[-1])
                and not marked_shadow and not is_sheet(path)
                and ptype not in NON_LOOP_TYPES and leaf.get("run_mode", "forward") != "forward-then-backward"):
            self.check_seam(add, leaf, cells, f, pixels, w, h, D, F)

    def check_seam(self, add, leaf, cells, f, pixels, w, h, D, F):
        seq = [i - 1 for i in leaf.get("frame_sequence") or range(1, F + 1)]
        if len(set(seq)) < 3:
            return
        by = {(c[0], c[1]): c for c in cells}
        worst = None
        dirs = range(D) if D <= 8 else range(0, D, max(1, D // 8))
        for d in dirs:
            cs = [by.get((d, i)) for i in seq]
            if any(c is None or c[2] != f or c[3] + w > pixels.shape[1] or c[4] + h > pixels.shape[0] for c in cs):
                continue
            frames = np.stack([pixels[c[4]:c[4] + h, c[3]:c[3] + w] for c in cs])
            wrap, step = seam(frames)
            ratio = wrap / max(step, 1e-4)
            if worst is None or ratio > worst[0]:
                worst = (ratio, wrap, step, d)
        if worst and worst[0] > self.args.seam_ratio and worst[1] > 0.003:
            ratio, wrap, step, d = worst
            where = f" (direction {d})" if D > 1 else ""
            add("warning", "loop-seam", f"the last frame jumps back to the first{where}: that change is {ratio:.1f}x the "
                f"median frame-to-frame change ({wrap:.4f} vs {step:.4f}), so the loop visibly hitches",
                "make the motion periodic over the loop (whole turns, a closed path) or drop the duplicate end frame")

    def check_extent(self, key, st):
        """How far the visible sprite reaches past the selection box (shadows, lights and glows left out)."""
        ptype, name = key
        e = self.entity(key)
        sel = box_of(e.get("selection_box") or e.get("collision_box"))
        boxes = st.get("body_boxes") or []
        if not sel or not boxes or not st["art"] or is_rail(ptype):
            return
        (x0, y0), (x1, y1) = sel
        bw, bh = x1 - x0, y1 - y0
        if bw <= 0 or bh <= 0:
            return
        r = math.hypot(bw, bh) / 2
        over = {k: (0.0, None) for k in ("left", "right", "below", "above")}
        for path, b, rotated in boxes:
            if rotated and ptype not in VEHICLES:
                continue  # a turret head swings over its neighbours by design (artillery barrel: 2 tiles)
            # a vehicle's box turns with it: compare every layer (wagon doors are drawn only when it
            # faces east or west) with the circle around the box
            if ptype in VEHICLES:
                lx0, ly0, lx1, ly1 = -r, -r, r, r
            elif re.search(r"(^|\.)east(\.|$)", path):  # the picture of a turned entity: the box turned
                lx0, ly0, lx1, ly1 = -y1, x0, -y0, x1        # 90 degrees clockwise, (x, y) -> (-y, x)
            elif re.search(r"(^|\.)west(\.|$)", path):
                lx0, ly0, lx1, ly1 = y0, -x1, y1, -x0        # (x, y) -> (y, -x)
            else:
                lx0, ly0, lx1, ly1 = x0, y0, x1, y1
            for k, v in (("left", lx0 - b[0]), ("right", b[2] - lx1), ("below", b[3] - ly1), ("above", ly0 - b[1])):
                if v > over[k][0]:
                    over[k] = (v, path)
        st["extent"] = {k: round(v, 2) for k, (v, _) in over.items()}
        worst = max(("left", "right", "below"), key=lambda k: over[k][0])
        limit = max(OVERSIZE_TILES, OVERSIZE_FRACTION * min(bw, bh))
        if over[worst][0] > limit:
            self.r.add("warning", "oversize", name, over[worst][1], f"the visible sprite reaches {over[worst][0]:.2f} tiles "
                       f"{worst} the {bw:g}x{bh:g} selection box; vanilla buildings and vehicles stay within {limit:.2f} "
                       "(wrong scale? a 1 px/tile mix-up doubles the size)", "check scale (0.5 for 64 px/tile renders), "
                       "trim the sprite, or make the selection and collision boxes match what is drawn", None, ptype)
        ux0 = min(b[0] for _, b, _ in boxes)
        uy0 = min(b[1] for _, b, _ in boxes)
        ux1 = max(b[2] for _, b, _ in boxes)
        uy1 = max(b[3] for _, b, _ in boxes)
        if ux1 <= x0 or ux0 >= x1 or uy1 <= y0 or uy0 >= y1:
            self.r.add("error", "sprite-offset", name, boxes[0][0], f"the visible sprite ({ux0:.2f}, {uy0:.2f})-({ux1:.2f}, "
                       f"{uy1:.2f}) doesn't overlap the selection box at all", "check shift: it is in tiles "
                       "(util.by_pixel divides pixels by 32)", None, ptype)
        ext = float(e.get("drawing_box_vertical_extension", 0) or 0)
        if st["grid"] and over["above"][0] > ext + 1.0:
            self.r.add("info", "gui-crop", name, over["above"][1], f"the sprite rises {over['above'][0]:.2f} tiles above the "
                       f"selection box but drawing_box_vertical_extension is {ext:g}, so the entity GUI and tooltip, which "
                       "frame the box plus that extension, cut the top off",
                       f"drawing_box_vertical_extension = {math.ceil(over['above'][0] * 4) / 4:g}", None, ptype)

    def check_mask(self, key, st):
        ptype, name = key
        if st["has_tint"] or not st["art"]:
            return
        peers = [(n, p) for n, p in (self.data.get(ptype) or {}).items()
                 if n != name and isinstance(p, dict) and "player-creation" in (p.get("flags") or [])
                 and self.vanilla(p)]
        if len(peers) < 1:
            return
        with_mask = [n for n, p in peers if self.has_tint(p)]
        if len(with_mask) / len(peers) >= 0.5:
            self.r.add("warning", "no-mask", name, "", f"{len(with_mask)} of {len(peers)} vanilla {ptype} entities "
                       f"({', '.join(with_mask[:3])}) have a runtime-tint mask layer; this one has none, so the "
                       "player's colour never shows", "add a greyscale mask layer with apply_runtime_tint = true",
                       None, ptype)

    def vanilla(self, proto):
        leaves, groups = [], []
        walk(proto, "", leaves, groups)
        mods = {self.files.split(f)[0] for _, l in leaves for f in leaf_files(l)}
        return bool(mods) and all((self.files.data_dir / m).is_dir() for m in mods if m)

    @staticmethod
    def has_tint(proto):
        leaves, groups = [], []
        walk(proto, "", leaves, groups)
        return any(l.get("apply_runtime_tint") for _, l in leaves)

    def check_unused_files(self):
        used = set(self.refs)
        for protos in self.data.values():
            for proto in (protos.values() if isinstance(protos, dict) else []):
                if isinstance(proto, dict):
                    used |= set(icon_files(proto))
        for mod in sorted(self.owner_mods):
            if (self.files.data_dir / mod).is_dir() and mod not in self.files.sources:
                continue  # built-in mods: graphics are also used by the GUI, tiles, decoratives...
            unused = [f for f in self.files.mod_files(mod) if f not in used]
            # only report files next to referenced sprites (other images may be thumbnails or GUI art)
            dirs = {u.rsplit("/", 1)[0] for u in used if self.files.split(u)[0] == mod}
            unused = [f for f in unused if f.rsplit("/", 1)[0] in dirs]
            for f in unused:
                self.r.add("info", "unused-file", mod, "", "no prototype references this image (left over from an "
                           "earlier pack?)", "delete it to keep the mod small, unless a script uses it", f, "mod")



# ---------------------------------------------------------------- report

def md_cell(s):
    return str(s).replace("|", "\\|").replace("\n", " ")


def merge_issues(issues):
    """One issue per (severity, rule, entity, file, message, hint): the same problem at several keys
    (every direction of a sheet, every working visualisation) becomes one line with all its keys."""
    merged = {}
    for i in issues:
        sig = (i["severity"], i["rule"], i["entity"], i["file"], i["message"], i["hint"])
        if sig in merged:
            if i["key"] not in merged[sig]["keys"]:
                merged[sig]["keys"].append(i["key"])
        else:
            merged[sig] = {**i, "keys": [i["key"]]}
    return list(merged.values())


def key_cell(keys, shown=3):
    keys = [k or "-" for k in keys]
    s = ", ".join(f"`{md_cell(k)}`" for k in keys[:shown])
    return s + (f" (+{len(keys) - shown} more)" if len(keys) > shown else "")


def write_reports(out, issues, meta, list_entities=30):
    order = {s: i for i, s in enumerate(SEVERITIES)}
    issues = sorted(merge_issues(issues), key=lambda i: (order[i["severity"]], i["entity"], i["rule"], i["key"] or ""))
    counts = {s: sum(1 for i in issues if i["severity"] == s) for s in SEVERITIES}
    lines = [f"# Sprite lint: {meta['mods']}", "",
             f"Factorio {meta['game_version']}, {len(meta['entities'])} entities checked"
             f"{' (pixel checks off)' if meta['no_pixels'] else ''}: **{counts['error']} errors, "
             f"{counts['warning']} warnings, {counts['info']} notes**.", ""]
    if issues:
        lines += ["| Severity | Rule | Entity | Key | File | Problem | Fix |", "|---|---|---|---|---|---|---|"]
        for i in issues:
            f = i["file"] or ""
            lines.append(f"| {i['severity']} | {i['rule']} | {md_cell(i['entity'])} | {key_cell(i['keys'])} | "
                         f"{('`' + md_cell(f) + '`') if f else ''} | {md_cell(i['message'])} | {md_cell(i['hint'])} |")
    else:
        lines.append("No issues.")
    ents = meta["entities"]
    lines += ["", ("Entities: " + ", ".join(f"{t}/{n}" for t, n in ents)) if len(ents) <= list_entities
              else f"Entities: {len(ents)} (listed in lint.json)", ""]
    text = "\n".join(lines)
    if out:
        out.mkdir(parents=True, exist_ok=True)
        (out / "lint.md").write_text(text, encoding="utf-8")
        (out / "lint.json").write_text(json.dumps({**meta, "counts": counts, "issues": issues}, indent=1), encoding="utf-8")
    return text, counts


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    ap.add_argument("mod", nargs="+", help="mod folder, mod zip, or a built-in mod name (base, space-age, ...)")
    ap.add_argument("--entity", action="append", default=[], help="check only this entity (repeatable)")
    ap.add_argument("--extra-mod", action="append", default=[], help="a dependency to load too (folder or zip; repeatable)")
    ap.add_argument("--enable", action="append", default=[], help="also enable a built-in mod (space-age, quality, ...)")
    ap.add_argument("--out", help="folder for lint.md and lint.json (default: lint/<mod name>)")
    ap.add_argument("--dump", help="use this data-raw-dump.json instead of running the game (entities are then the "
                    "ones whose graphics use the mod's files)")
    ap.add_argument("--keep-dump", action="store_true", help="also save data-raw-dump.json to --out")
    ap.add_argument("--no-pixels", action="store_true", help="skip the checks that decode images (faster)")
    ap.add_argument("--seam-ratio", type=float, default=3.0,
                    help="loop-seam threshold: last->first change over the median frame change (default 3)")
    ap.add_argument("--strict", action="store_true", help="exit 2 when there are warnings")
    ap.add_argument("--full", action="store_true", help="print all issues (including info notes) to stdout")
    ap.add_argument("--factorio", help="path to the factorio executable (default: auto-detect)")
    args = ap.parse_args()

    exe, data_dir = gamedata.find_game(args.factorio)
    game_root = data_dir.parent
    game_version = gamedata.game_version(data_dir)

    targets = [mod_name_of(m, data_dir) for m in args.mod]
    extras = [mod_name_of(m, data_dir) for m in args.extra_mod]
    names = [t[0] for t in targets]
    sources = {n: src for n, _, src in targets + extras if src is not None}
    files = Files(data_dir, sources)
    report = Report()
    t0 = time.time()
    out = Path(args.out or Path("lint") / names[0])

    if args.dump:
        data = json.loads(Path(args.dump).read_text(encoding="utf-8"))
        baseline = None
    else:
        print(f"Factorio {game_version}: running the data stage with {', '.join(names)} ...")
        try:
            data, baseline = load_data(exe, data_dir, targets, extras, args.enable)
        except (SystemExit, ValueError) as e:
            print(f"FAILED: the data stage did not finish: {e}")
            return 3
        if args.keep_dump:
            out.mkdir(parents=True, exist_ok=True)
            (out / "data-raw-dump.json").write_text(json.dumps(data), encoding="utf-8")

    etypes = entity_types(game_root)

    def is_entity(t, p):
        return isinstance(p, dict) and (t in etypes if etypes else looks_like_entity(p))

    # which entities are the mod's: new ones, plus those whose graphics use its files
    owner = set(names)
    chosen = []
    for t, protos in data.items():
        if not isinstance(protos, dict):
            continue
        for n, p in protos.items():
            if not is_entity(t, p):
                continue
            if args.entity:
                if n in args.entity:
                    chosen.append((t, n))
                continue
            new = baseline is not None and n not in (baseline.get(t) or {})
            if new:
                chosen.append((t, n))
                continue
            leaves, groups = [], []
            walk(p, "", leaves, groups)
            fs = [f for _, l in leaves for f in leaf_files(l)]
            icons = [p.get("icon")] + [i.get("icon") for i in p.get("icons") or [] if isinstance(i, dict)]
            if any(files.split(f)[0] in owner for f in fs + [i for i in icons if isinstance(i, str)]):
                chosen.append((t, n))
    missing = [n for n in args.entity if n not in {c[1] for c in chosen}]
    if missing:
        print(f"warning: no entity named {', '.join(missing)} in the data stage")
    if not chosen:
        print("No entities to check (does the mod add any? try --entity NAME).")
    print(f"Checking {len(chosen)} entities ...")

    linter = Linter(data, files, report, sorted(chosen), owner, etypes, args)
    stats = linter.run()
    # how far each entity's visible sprite reaches past its selection box, in tiles (see oversize)
    extents = {f"{t}/{n}": st["extent"] for (t, n), st in sorted(stats.items()) if st.get("extent")}
    meta = {"mods": ", ".join(names), "game_version": game_version, "entities": sorted(chosen),
            "no_pixels": args.no_pixels, "seconds": round(time.time() - t0, 1), "extents": extents}
    text, counts = write_reports(out, report.issues, meta)
    print()
    if args.full:
        print(text)
    else:
        header = text.splitlines()
        print(header[0])
        print(header[2])
        if counts["error"] or counts["warning"]:
            actionable = [i for i in sorted(merge_issues(report.issues),
                                            key=lambda i: (SEVERITIES.index(i["severity"]), i["entity"], i["rule"], i["key"] or ""))
                          if i["severity"] in ("error", "warning")]
            print("")
            print("| Severity | Rule | Entity | Key | File | Problem | Fix |")
            print("|---|---|---|---|---|---|---|")
            for i in actionable:
                f = i["file"] or ""
                print(f"| {i['severity']} | {i['rule']} | {md_cell(i['entity'])} | {key_cell(i['keys'])} | "
                      f"{('`' + md_cell(f) + '`') if f else ''} | {md_cell(i['message'])} | {md_cell(i['hint'])} |")
        if counts["info"]:
            print(f"({counts['info']} info note(s) written to lint.md; pass --full to print all)")
    print(f"Saved lint.md and lint.json to {out} ({meta['seconds']} s)")
    if counts["error"]:
        return 1
    if args.strict and counts["warning"]:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
