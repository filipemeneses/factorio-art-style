#!/usr/bin/env python3
"""Spec-driven pipeline: YAML building spec -> Blender model -> renders -> sprite sheets -> mod.

    python tools/kit.py build  SPEC.yaml [--blockout]      # model + validation report
    python tools/kit.py look   SPEC.yaml [--blockout]      # + one quick still (PNG) to review
    python tools/kit.py look   SPEC.yaml --facings east    # directions: 4 shows all unless narrowed
    python tools/kit.py render SPEC.yaml [--quick] [--only base,anim]
    python tools/kit.py pack   SPEC.yaml --mod mods/my-mod
    python tools/kit.py all    SPEC.yaml --mod mods/my-mod  # build, render, pack, write the mod
    python tools/kit.py render SPEC.yaml --configs remnants   # only the corpse (spec `remnants:`)
    python tools/kit.py verify SPEC.yaml --mod mods/my-mod  # lint, score, in game: one verify.md
    python tools/kit.py new    SPEC.yaml --copy assembling-machine/chemical-plant   # starter spec
    python tools/kit.py parts  [TYPE]                      # the part catalogue, one line a type
    python tools/kit.py blueprint make STUDY.yaml          # measured drawings: hull and proportions
                                                           # (tools/blueprint.py, docs/BLUEPRINTS.md)

Everything generated goes into SPEC_DIR/build/ (ignored by git) except the packed sheets, which
go into the mod, and the preview GIF, which goes into SPEC_DIR/preview/. render, pack, mod and
all end on one `done:` line: the time taken, the pictures to open, the full log and the next
command. The console leaves out progress that needs no action (per-layer render progress, one line
per packed sheet, passing style checks); build/NAME-COMMAND.log has every line, and --verbose prints
them too.
The spec format is documented in docs/SPEC.md. Blender is found through --blender, the
BLENDER_EXE environment variable, PATH, or the usual install folders.

A model made by hand with the Blender add-on (blender/addon) has no parts: its NAME.json entity
file says `handmade: true`, and the add-on writes build/ like `build` does. pack, mod, render
(re-renders build/NAME.blend, the snapshot the add-on saved) and look take it in place of a spec.
"""
import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD_PY = ROOT / "blender" / "fakit" / "build.py"
RIG_PY = ROOT / "blender" / "factorio_rig.py"
PACKER = ROOT / "tools" / "spritesheet.py"
LAYOUTS = ("tiles", "metres")
# Render settings a building starts from, before its spec's `render:` block. The rig's exposure
# (-0.2) was tuned on the demo machine before the colour and wear passes; with today's materials
# it left buildings darker and harder than vanilla. +0.12 with the building packer defaults below
# measured closest to the oil refinery and assembling machine 2 (docs/STYLE_GUIDE.md section 3).
# Turrets, vehicles and hand-made models keep the rig's own defaults.
BUILDING_RENDER = {"exposure": 0.12}


# ---------------------------------------------------------------------------------------------
def load_spec(path, _seen=()):
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() in (".yaml", ".yml"):
        try:
            import yaml
        except ImportError:
            sys.exit("PyYAML is missing: pip install -r requirements.txt (or write the spec as .json)")
        spec = yaml.load(text, Loader=_spec_loader(yaml))
    else:
        spec = json.loads(text)
    if isinstance(spec, dict) and spec.get("extends"):
        # A variant (a frozen edition, another palette...) reuses a base spec: its own top-level
        # keys replace the base's, everything else is inherited. It must name itself.
        base_path = (path.resolve().parent / spec.pop("extends")).resolve()
        if base_path in _seen:
            sys.exit(f"{path}: extends loops back to {base_path}")
        if "name" not in spec:
            sys.exit(f"{path}: a spec that extends another needs its own name")
        spec = {**load_spec(base_path, (*_seen, path.resolve())), **spec}
    if not isinstance(spec, dict) or ("parts" not in spec and not spec.get("handmade")):
        sys.exit(f"{path}: a spec is a mapping with at least name, tiles and parts "
                 "(or the entity file of a hand-made model, which has handmade: true)")
    spec.setdefault("name", path.stem.replace("_", "-"))
    if spec.get("kind", "building") == "building" and "parts" in spec:
        # buildings sit on the game's tile grid unless the spec says `layout: metres`
        spec.setdefault("layout", "tiles")
        if spec["layout"] not in LAYOUTS:
            sys.exit(f"{path}: layout must be {' or '.join(LAYOUTS)}, not {spec['layout']!r}")
        spec["render"] = {**BUILDING_RENDER, **(spec.get("render") or {})}
    for part in spec.get("parts", []):                 # mesh files are relative to the spec
        if isinstance(part, dict) and part.get("file"):
            f = Path(part["file"])
            part["file"] = str(f if f.is_absolute() else (path.resolve().parent / f).resolve())
    return spec


def is_handmade(spec):
    """An entity file written by the Blender add-on: no parts, the model is a .blend."""
    return bool(spec.get("handmade")) and "parts" not in spec


def _spec_loader(yaml):
    """SafeLoader where only true/false are booleans. Plain YAML 1.1 turns the key `on:` (and
    yes/no/off) into True/False, which would silently drop every part's mount point."""
    import re

    class SpecLoader(yaml.SafeLoader):
        pass

    SpecLoader.yaml_implicit_resolvers = {
        k: [(tag, rx) for tag, rx in v if tag != "tag:yaml.org,2002:bool"]
        for k, v in yaml.SafeLoader.yaml_implicit_resolvers.items()}
    SpecLoader.add_implicit_resolver("tag:yaml.org,2002:bool", re.compile(r"^(?:true|True|TRUE|false|False|FALSE)$"),
                                     list("tTfF"))
    return SpecLoader


def find_blender(explicit=None):
    cands = [explicit, os.environ.get("BLENDER_EXE"), shutil.which("blender")]
    if os.name == "nt":
        cands += sorted(glob.glob(r"C:\Program Files\Blender Foundation\Blender*\blender.exe"), reverse=True)
    else:
        cands += ["/Applications/Blender.app/Contents/MacOS/Blender", "/usr/bin/blender", "/snap/bin/blender"]
    for c in cands:
        if c and Path(c).is_file():
            return str(c)
    sys.exit("Blender not found: pass --blender PATH or set BLENDER_EXE")


class Paths:
    def __init__(self, spec_path, spec):
        self.spec_path = Path(spec_path).resolve()
        self.dir = self.spec_path.parent
        self.name = spec["name"]
        self.build = self.dir / "build"
        self.json = self.build / f"{self.name}.spec.json"
        self.blend = self.build / f"{self.name}.blend"
        self.config = self.build / f"{self.name}.render.json"
        self.report = self.build / f"{self.name}.report.json"
        # each facing keeps its own frames: "renders", "renders-east", ...
        self.facing = self.name[len(spec.get("gfx", self.name)):]
        self.renders = self.build / ("renders" + self.facing)
        self.look = self.build / "look"
        self.preview = self.dir / "preview"

    def config_for(self, suffix):
        return self.build / f"{self.name}{suffix}.render.json"

    def renders_for(self, suffix):
        return self.build / ("renders" + self.facing + suffix)

    def suffixes(self, only=None):
        """'' for the main render, '-pedestal' for a turret base, '-remnants' for the corpse
        (from the build report). only: names to keep, 'main' standing for ''."""
        found = [""]
        if self.report.exists():
            found = json.loads(self.report.read_text(encoding="utf-8")).get("configs", [""])
        if only:
            keep = {"" if n == "main" else "-" + n.lstrip("-") for n in only}
            found = [s for s in found if s in keep]
        return found


# Progress that needs no action stays out of the console and goes only to the full log
# (build/NAME-COMMAND.log; --verbose prints it too): per-layer render progress, one line per
# packed sheet, and style checks that pass. A full creature render printed about 230 progress
# lines; now it prints a `done in` line per clip.
QUIET_LINES = re.compile(r"^\[factorio-rig\] (rig ready:|rendering on |created empty |\s*\S+ \[\w+\] dir \d+/\d+: )"
                         r"|^\s+\S+ \[\w+\s*\]\s+\d+ frame\(s\)/dir ")
STYLE_HEAD = re.compile(r"^\s+style check vs vanilla")
STYLE_OK = re.compile(r"^\s{4}\S.*\sok(\s+rgb mean=.*)?$")
LOG = {"file": None, "path": None, "verbose": False}


def open_log(path, verbose=False):
    """Write every line run() sees to `path`; with verbose, print every line as well."""
    close_log()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    LOG.update(file=open(path, "w", encoding="utf-8", errors="replace"), path=path, verbose=verbose)
    return path


def close_log():
    if LOG["file"]:
        LOG["file"].close()
    LOG.update(file=None, path=None, verbose=False)


class Brief:
    """The console's share of a run's lines: no progress, no passing style checks (their header
    only before one that fails), no repeated blank lines."""

    def __init__(self):
        self.head, self.blank = None, True

    def __call__(self, line):
        if QUIET_LINES.match(line) or STYLE_OK.match(line):
            return ""
        if STYLE_HEAD.match(line):
            self.head = line
            return ""
        out = ""
        if self.head and line.startswith("    "):
            out, self.head = self.head, None
        elif not line.startswith("    "):
            self.head = None
        if not line.strip():
            if self.blank:
                return out
            self.blank = True
        else:
            self.blank = False
        return out + line


def run(cmd, quiet_prefixes=()):
    """Run a command, stream its useful lines (and Python tracebacks), return the exit code.
    Every line also goes to the log open_log() opened."""
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    in_trace = False
    brief = Brief()
    for line in p.stdout:
        if LOG["file"]:
            LOG["file"].write(line)
        show = True
        if quiet_prefixes:
            if line.startswith(("Traceback", "Error", "SpecError")):
                in_trace = True
            elif in_trace and line.startswith(("  File", "    ", "During handling", "The above exception")):
                pass
            elif in_trace and line.strip() and not line.startswith(" "):
                in_trace = False                        # the exception's message
            elif line.startswith(quiet_prefixes):
                in_trace = False
            else:
                show = False
        if show and not in_trace and not LOG["verbose"]:
            line = brief(line)
        if show and line:
            sys.stdout.write(line)
    if LOG["file"]:
        LOG["file"].flush()
    return p.wait()


def _short(path):
    try:
        return os.path.relpath(path)
    except ValueError:                                  # another drive on Windows
        return str(path)


def done_line(command, name, folders, t0, next_step, since=None, log=None):
    """The last line of a long command: how long it took, the pictures it wrote into `folders` (one
    or a list, not searched below), the full log and the next step. A run left in the background is
    read from this line when it ends, not polled."""
    m, s = divmod(round(time.monotonic() - t0), 60)
    since = time.time() - (time.monotonic() - t0) - 1 if since is None else since
    folders = [folders] if isinstance(folders, (str, Path)) else folders
    pics = sorted(p for f in folders for p in Path(f).glob("*")
                  if p.suffix in (".png", ".gif") and not p.name.endswith(".thumb.png") and p.stat().st_mtime >= since)
    line = f"done: {command} {name} in {m}m{s:02d}s"
    if pics:
        line += "; open " + ", ".join(_short(p) for p in pics)
    if log:
        line += f"; full log: {_short(log)}"
    return line + (f"; next: {next_step}" if next_step else "")


# ---------------------------------------------------------------------------------------------
def cmd_build(a, spec, P):
    P.build.mkdir(parents=True, exist_ok=True)
    P.json.write_text(json.dumps(spec, indent=2), encoding="utf-8")
    cmd = [find_blender(a.blender), "-b", "--factory-startup", "--python", str(BUILD_PY), "--",
           str(P.json), "--blend", str(P.blend), "--config", str(P.config), "--report", str(P.report)]
    if a.blockout:
        cmd.append("--blockout")
    code = run(cmd, quiet_prefixes=("[fakit]", "Traceback", "Error", "SpecError"))
    if code == 2 or not P.report.exists():
        sys.exit(f"build failed (exit {code})")
    rep = json.loads(P.report.read_text(encoding="utf-8"))
    from style_checks import check as style_check     # noqa: E402 (tools/ is on sys.path)
    style = [{"level": lv, "part": p, "message": m} for lv, p, m in style_check(spec, rep, game_prototype)]
    if style:                                          # rejected looks, caught before any render
        rep["issues"] += style
        P.report.write_text(json.dumps(rep, indent=2), encoding="utf-8")
    print_report(rep, verbose=getattr(a, "verbose", False), seen=getattr(a, "seen_issues", None))
    if code == 3 and not a.force:
        sys.exit("validation errors: fix the spec (or pass --force to carry on anyway)")
    return rep


_GAME = {}


def game_prototype(copy):
    """The prototype that `copy` ('type/name') names, from the game's own data (tools/gamedata.py,
    cached), or None when the game is missing or its data stage fails. Space Age is tried second."""
    ptype, _, pname = copy.partition("/")
    for enable in (None, ("space-age",)):
        try:
            if enable not in _GAME:
                import gamedata                     # noqa: E402
                _GAME[enable] = gamedata.dump(enable=enable)
        except (Exception, SystemExit):
            return None
        hit = (_GAME[enable].get(ptype) or {}).get(pname)
        if hit:
            return hit
    return None


def print_report(rep, verbose=False, seen=None):
    """seen: issues already printed for an earlier facing of the same building. They are counted,
    not repeated, and this report's issues are added to it."""
    print(f"\n{rep['name']}: {rep['parts']} parts, {rep['objects']} objects "
          f"({rep['objects_per_tile']}/tile), height {rep['height_m']} m, canvas {rep['canvas']} tiles")
    loops = rep.get("loops", [])
    if loops:
        bad = [r for r in loops if not r["closes"]]
        if verbose:
            print("motions:")
            shown = loops
        else:
            ok_n = len(loops) - len(bad)
            print(f"motions: {ok_n}/{len(loops)} loops close" + (" (pass --verbose to list all)" if ok_n and not bad else ""))
            shown = bad
        for r in shown:
            extra = ""
            if "period_fraction" in r:
                extra = f"  {r['per_frame_deg']} deg/frame, {r['period_fraction']} of symmetry period"
            elif "max_step" in r:
                extra = f"  max {r['max_step']} m/frame"
            print(f"  {'ok ' if r['closes'] else 'BAD'} {r['object']}: {r['motion']}{extra}")
    repeated = 0
    for i in rep["issues"]:
        key = (i["level"], i["part"], i["message"])
        if seen is not None and key in seen:
            repeated += 1
            continue
        if seen is not None:
            seen.add(key)
        print(f"  {i['level'].upper():7s} {i['part'] or '-'}: {i['message']}")
    if repeated:
        print(f"  ({repeated} more, as in the facings above)")
    if not rep["issues"]:
        print("  no issues")


def cmd_render(a, spec, P, layers=None, out=None, quick=None, frames=None, config=None):
    if config is None and out is None:              # every config of the entity
        for suffix in P.suffixes(getattr(a, "configs", None)):
            r = P.renders_for(suffix)
            if r.exists() and not getattr(a, "only", None):
                shutil.rmtree(r)
            cmd_render(a, spec, P, layers, r, quick, frames, P.config_for(suffix))
        return
    cmd = [find_blender(a.blender), str(P.blend), "-b", "--python", str(RIG_PY), "--", "render",
           "--config", str(config or P.config), "--out", str(out or P.renders)]
    only = layers or getattr(a, "only", None)
    if only:
        cmd += ["--only", only]
    if quick if quick is not None else getattr(a, "quick", False):
        cmd.append("--quick")
    if frames:
        cmd += ["--frames", str(frames[0]), str(frames[1])]
    code = run(cmd, quiet_prefixes=("[factorio-rig]", "[wreck]", "Traceback", "  File", "Error"))
    if code != 0:
        sys.exit(f"render failed (exit {code})")


def _first_frames(render_dir, names, direction=0):
    """First frame of each named layer for one direction, composited in order."""
    from PIL import Image
    man = json.loads((render_dir / "manifest.json").read_text(encoding="utf-8"))
    im = None
    for L in man["layers"]:
        if L["name"] not in names:
            continue
        files = sorted((render_dir / L["path"] / str(direction)).glob("*.png"))
        if not files:
            continue
        layer = Image.open(files[0]).convert("RGBA")
        im = layer if im is None else Image.alpha_composite(im, layer)
    return im


def cmd_look(a, spec, P):
    """Quick stills to review: buildings get one image (base + first anim frame); turrets and
    vehicles get 8 directions in a row (pedestal under the head)."""
    from PIL import Image
    rep = json.loads(P.report.read_text(encoding="utf-8"))
    if P.look.exists():
        shutil.rmtree(P.look)
    P.look.mkdir(parents=True)
    rotated = rep.get("kind", "building") != "building"
    shots = {}
    for suffix in P.suffixes(getattr(a, "configs", None)) or [""]:
        cfg = json.loads(P.config_for(suffix).read_text(encoding="utf-8"))
        if cfg.get("directions", 1) > 1:
            cfg["directions"] = 8
        cfg["layers"] = [L for L in cfg["layers"] if L["pass"] == "main"]
        look_cfg = P.look / f"look{suffix}.json"
        look_cfg.write_text(json.dumps(cfg), encoding="utf-8")
        out = P.look / ("r" + suffix)
        cmd_render(a, spec, P, out=out, quick=True, frames=(1, 1), config=look_cfg)
        shots[suffix] = (out, [L["name"] for L in cfg["layers"]], cfg.get("directions", 1))
    if not rotated and "" in shots:
        still = packed_look(spec, shots[""][0])
        look_form(spec, P, shots[""][0], getattr(a, "blockout", False), im=still)
        if not P.facing and still is not None:     # the concept shows the building as placed
            look_concept(spec, P, still, P.build / f"{P.name}-vs-reference.png",
                         colours=not getattr(a, "blockout", False), model=getattr(a, "model", None))
    elif "" in shots:
        look_form(spec, P, shots[""][0], getattr(a, "blockout", False),
                  base_dir=shots["-pedestal"][0] if "-pedestal" in shots else None, directions=shots[""][2])
    if spec.get("blueprint") and not P.facing:          # measured drawings (tools/blueprint.py)
        import blueprint                                 # noqa: E402
        blueprint.look_blueprint(spec, P, find_blender(a.blender))
    bg = (92, 82, 66, 255)
    path = None
    if "-remnants" in shots:                        # the corpse, beside the building's look
        out, names, _ = shots["-remnants"]
        im = _first_frames(out, names)
        if im is not None:
            path = P.build / f"{P.name}-remnants-look.png"
            Image.alpha_composite(Image.new("RGBA", im.size, bg), im).convert("RGB").save(path)
            print(f"look: {path}")
        if "" not in shots:
            return path
    if not rotated:
        out, names, _ = shots[""]
        im = _first_frames(out, names)
        if im is None:
            sys.exit("look: nothing rendered")
        im = Image.alpha_composite(Image.new("RGBA", im.size, bg), im)
    else:
        out, names, n = shots[""]
        tiles = []
        for d in range(n):
            head = _first_frames(out, names, d)
            frame = Image.new("RGBA", head.size, bg)
            if "-pedestal" in shots:
                bo, bn, _ = shots["-pedestal"]
                ped = _first_frames(bo, bn)
                if ped is not None:
                    pc = Image.new("RGBA", head.size)
                    pc.paste(ped, ((head.width - ped.width) // 2, (head.height - ped.height) // 2))
                    frame = Image.alpha_composite(frame, pc)
            tiles.append(Image.alpha_composite(frame, head))
        im = Image.new("RGBA", (tiles[0].width * len(tiles), tiles[0].height), bg)
        for i, t in enumerate(tiles):
            im.paste(t, (i * t.width, 0))
    path = P.build / f"{P.name}-look.png"
    im.convert("RGB").save(path)
    print(f"look: {path}")
    return path


# On a grey model, % straight lines reads higher than on the painted sprite: with no texture edges,
# box edges are a larger share. Measured on the north looks of eight example buildings (2026-12-18),
# grey minus final score: median +5.4 points, from -1 to +10. The painted look and the outline read
# within about 2 points of the final score, so they need no allowance. With the allowance the
# rejected Reedworks v1 and v2 (51 and 44 grey) are over the limit and every accepted design
# (21-29 grey) is inside it.
BLOCKOUT_STRAIGHT_ALLOWANCE = 5.4
# Turrets and vehicles, measured facing north as score.py measures them (2026-12-19), grey minus
# final score: turrets +6.7 (autocannon), +0.4 and +1.3 (gun and laser turret starters), median
# +1.3; vehicles +2.1 (ore hauler, whose ore load is texture on the grey model too), +12.1, +13.2
# (car starters) and +15.3 (tank starter), median +12.6: a small vehicle is mostly box edges until
# it is painted. The painted look reads within about 2 points of the final score. Its straight
# outline reads 4-8 points under the final score, a grey vehicle's 7-16 (with no bevels a dotted
# one-pixel fringe breaks the runs), a grey turret's 0-4 over: no allowance, read it as a floor.
BLOCKOUT_STRAIGHT = {"building": BLOCKOUT_STRAIGHT_ALLOWANCE, "turret": 1.3, "vehicle": 12.6}
LOOK_HEADINGS = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")   # the look's 8 directions, clockwise


def packed_look(spec, render_dir, direction=0):
    """Frame 0 of a render's main layers, finished as the packer finishes the sprite."""
    import spritesheet                               # noqa: E402
    argv = [x for k, v in pack_options(spec, render_dir).items() for x in (f"--{k.replace('_', '-')}", v)]
    return spritesheet.packed_still(render_dir, argv, direction)


def rotated_look(spec, render_dir, base_dir=None, direction=0):
    """A turret's or vehicle's look in one direction, finished as the packer finishes the sprite:
    a turret's head over its pedestal, both centred on the entity as the game draws them."""
    from PIL import Image
    head = packed_look(spec, render_dir, direction)
    base = packed_look(spec, base_dir) if head is not None and base_dir is not None else None
    if base is None:
        return head
    w, h = max(head.width, base.width), max(head.height, base.height)
    layers = []
    for part in (base, head):
        canvas = Image.new("RGBA", (w, h))
        canvas.paste(part, ((w - part.width) // 2, (h - part.height) // 2))
        layers.append(canvas)
    return Image.alpha_composite(*layers)


def look_concept(spec, P, still, out, colours=True, model=None):
    """With `reference: {image: ...}` in the spec: the concept beside the render, printed and drawn
    (tools/concept.py). Returns the printed lines, or None without a concept."""
    import concept                                   # noqa: E402
    lines = concept.look_reference(spec, P.dir, still, out, colours=colours, model=model)
    if lines:
        print("\n".join(lines))
    return lines


def look_form(spec, P, render_dir, blockout=False, im=None, base_dir=None, directions=1):
    """An entity's form numbers on its look, finished as the packer finishes the sprite, so they
    read as score.py's: % straight lines and % straight outline against vanilla's range for the
    kind, and for a building the share of the footprint with no machinery over it. Prints them,
    with the fix for a number out of range, and writes NAME-form.json. im: a building's finished
    still, when the caller has it. A turret or vehicle is judged facing north, as score.py
    measures it (a turret's head over base_dir, its pedestal render), and its other `directions`
    of the look are measured beside it."""
    import score, style_checks                      # noqa: E401,E402
    kind = spec.get("kind", "building")
    views = []
    if kind == "building":
        if im is None:
            im = packed_look(spec, render_dir)
    else:
        views = [rotated_look(spec, render_dir, base_dir, d) for d in range(max(1, directions))]
        im = views[0]
    if im is None:
        return None
    try:
        bands = score.reference_bands(kind)
    except (ValueError, OSError, KeyError) as e:
        print(f"form: {e}")
        return None
    rep = json.loads(P.report.read_text(encoding="utf-8"))
    nums = score.form_numbers(im)
    if kind == "building" and rep.get("part_boxes"):  # a hand-made model has no parts to measure
        nums["bare_pct"] = style_checks.bare_share(spec, rep) * 100
    lo, hi, med = bands["straight_pct"]
    allowance = BLOCKOUT_STRAIGHT.get(kind, 0.0)
    if blockout:
        lo, hi, med = (v + allowance for v in (lo, hi, med))
    ranges = {"straight_pct": (lo, hi, med), "outline_straight_pct": tuple(bands["outline_straight_pct"]),
              "bare_pct": (0.0, style_checks.BARE_LIMIT * 100, None)}
    labels = {"straight_pct": "straight lines", "outline_straight_pct": "straight outline",
              "bare_pct": "bare ground"}
    parts, fixes, ok = [], [], {}
    ranges = {k: r for k, r in ranges.items() if k in nums}
    for k, (l, h, m) in ranges.items():
        v = nums[k]
        ok[k] = l <= v <= h
        span = f"limit {h:.0f}" if m is None else f"vanilla {l:.0f}-{h:.0f}, median {m:.0f}"
        if k == "straight_pct" and blockout:
            span = f"grey model {l:.0f}-{h:.0f}, median {m:.0f}: " + (
                f"vanilla's +{allowance:g}" if allowance else "as vanilla's")
        parts.append(f"{labels[k]} {v:.0f}% ({span})" + ("" if ok[k] else " TOO HIGH" if v > h else " TOO LOW"))
        tip = score.FIX.get(k, (None, None))[v > h] if not ok[k] else None
        if tip:
            fixes.append(f"  {labels[k]}: {tip}")
    line = f"form, {P.name}" + (", north" if views else "") + ": " + "; ".join(parts)
    saved = {"blockout": blockout, "numbers": nums, "ok": ok, "ranges": ranges}
    if len(views) > 1:                              # the other directions, for a head or body that turns
        per = {LOOK_HEADINGS[d * 8 // len(views)] if 8 % len(views) == 0 else str(d): score.form_numbers(v)
               for d, v in enumerate(views) if v is not None}
        saved["directions"] = per
        span = {k: (min(n[k] for n in per.values()), max(n[k] for n in per.values())) for k in score.FORM}
        line += (f"\n  all {len(per)} directions: straight lines {span['straight_pct'][0]:.0f}-"
                 f"{span['straight_pct'][1]:.0f}%, outline {span['outline_straight_pct'][0]:.0f}-"
                 f"{span['outline_straight_pct'][1]:.0f}%")
    print("\n".join([line, *fixes]))
    P.build.mkdir(parents=True, exist_ok=True)
    (P.build / f"{P.name}-form.json").write_text(json.dumps(saved, indent=1), encoding="utf-8")
    return line


def facing_sheet(looks, out, margin=12):
    """One image of a four-facing building's looks, {facing: png} -> out: two by two in the
    order north, east / south, west, each labelled. Each facing has its own canvas, centred on the
    footprint, so they are lined up on their centres and cut to one box, the union of what was
    drawn in any of them: heights and positions compare directly."""
    from PIL import Image, ImageChops, ImageDraw
    ims = {way: Image.open(p).convert("RGB") for way, p in looks.items()}
    bg = next(iter(ims.values())).getpixel((0, 0))
    box = None                                      # relative to the footprint centre
    for im in ims.values():
        b = ImageChops.difference(im, Image.new("RGB", im.size, bg)).getbbox() or (0, 0, *im.size)
        cx, cy = im.width // 2, im.height // 2
        b = (b[0] - cx, b[1] - cy, b[2] - cx, b[3] - cy)
        box = b if box is None else (min(box[0], b[0]), min(box[1], b[1]),
                                     max(box[2], b[2]), max(box[3], b[3]))
    box = (box[0] - margin, box[1] - margin, box[2] + margin, box[3] + margin)
    w, h = box[2] - box[0], box[3] - box[1]
    cols = 2 if len(ims) > 1 else 1
    rows = (len(ims) + cols - 1) // cols
    sheet = Image.new("RGB", (w * cols + (cols - 1) * 4, h * rows + (rows - 1) * 4), (40, 36, 30))
    draw = ImageDraw.Draw(sheet)
    for i, (way, im) in enumerate(ims.items()):
        x, y = (i % cols) * (w + 4), (i // cols) * (h + 4)
        tile = Image.new("RGB", (w, h), bg)
        tile.paste(im, (-(im.width // 2 + box[0]), -(im.height // 2 + box[1])))
        sheet.paste(tile, (x, y))
        draw.text((x + 6, y + 4), way, fill=(235, 225, 200))
    sheet.save(out)
    return out


def mod_paths(a, spec):
    mod = Path(a.mod).resolve()
    mod_name = mod.name
    gfx = mod / "graphics" / "entity" / spec.get("gfx", spec["name"])
    return mod, mod_name, gfx


# Packer options by kind (tools/spritesheet.py), measured on the base game with score.py:
# * highlights: buildings reach p99 value 0.84-0.98, while the gun turret, laser turret, car and
#   tank all reach 1.0, with 2.6-11 % of their pixels above 0.85.
# * cavity / edges (contrast masks at 2-4 px): turrets carry the most structure at that scale
#   (mid detail 0.08-0.10), vehicles the least (0.067-0.077).
# * sharpen stays off (packer default): vanilla has no 1 px halo.
# * buildings: softer masks and clarity than the packer's own defaults, with stronger highlights.
#   With exposure +0.12 (BUILDING_RENDER) they kept the near-black share, hard 1 px steps and
#   p95/p99 of the chemical works and composter within a few points of the oil refinery and
#   assembling machine 2 (docs/STYLE_GUIDE.md section 3).
# * masks: renders write form passes (blender/factorio_rig.py FormPasses), so cavity and edges
#   follow the model's form, not its paint. A crevice there is darker than a rust patch was, so
#   buildings take less cavity and more highlights; turrets and vehicles less cavity, vehicles
#   more edges. Measured on the chemical works, composter, autocannon turret and ore hauler with
#   their render and pack blocks left out: 17 of 17 metrics in the peers' bands for each
#   (docs/BENCHMARKS.md, Form passes).
PACK_DEFAULTS = {
    "building": {"highlights": 1.0, "cavity": 0.6, "edges": 0.25, "clarity": 0.05},
    "turret": {"highlights": 1.1, "cavity": 0.8, "edges": 0.5},
    "vehicle": {"highlights": 1.2, "cavity": 0.45, "edges": 0.45, "clarity": 0.15},
}
# the defaults from when the masks followed the image's brightness: for renders without form
# passes (before 2026-12-19, hand-made scenes with their own compositor) and `masks: image`
IMAGE_PACK_DEFAULTS = {
    "building": {"highlights": 0.78, "cavity": 0.84, "edges": 0.14, "clarity": 0.05},
    "turret": {"highlights": 0.9, "cavity": 1.0, "edges": 0.5},
    "vehicle": {"highlights": 0.9, "cavity": 0.6, "edges": 0.3, "clarity": 0.15},
}
PACK_KEYS = ("highlights", "sharpen", "clarity", "cavity", "edges", "contrast_radius", "vapor_glow",
             "texture_damping", "masks")


def has_form_passes(render_dir):
    """Whether a render folder's main layers come with form passes for the packer's masks."""
    path = Path(render_dir) / "manifest.json"
    if not path.exists():
        return False
    man = json.loads(path.read_text(encoding="utf-8"))
    return bool(man.get("form_passes")) and any(
        layer.get("passes_path") for layer in man.get("layers", []) if layer.get("pass") == "main")


def pack_options(spec, render_dir=None):
    """Packer options: the kind's defaults for the masks the packer will use, then the spec's
    `pack:` block. With no render folder to look at, the defaults assume form passes."""
    pack = spec.get("pack") or {}
    for key in pack:
        if key not in PACK_KEYS:
            sys.exit(f"pack: unknown option '{key}' ({', '.join(PACK_KEYS)})")
    mode = pack.get("masks", "auto")
    image = mode == "image" or (mode == "auto" and render_dir is not None and not has_form_passes(render_dir))
    table = IMAGE_PACK_DEFAULTS if image else PACK_DEFAULTS
    opts = dict(table.get(spec.get("kind", "building"), table["building"]))
    opts.update(pack)
    return opts


def cmd_pack(a, spec, P):
    if not a.mod:
        sys.exit("pack: pass --mod MOD_DIR")
    mod, mod_name, gfx = mod_paths(a, spec)
    gfx.mkdir(parents=True, exist_ok=True)
    for suffix in P.suffixes(getattr(a, "configs", None)):
        cmd = [sys.executable, str(PACKER), str(P.renders_for(suffix)), "--out", str(gfx),
               "--name", spec["name"] + suffix,
               "--mod-path", f"__{mod_name}__/graphics/entity/{spec.get('gfx', spec['name'])}", "--preview-dir", str(P.preview)]
        for key, val in pack_options(spec, P.renders_for(suffix)).items():
            cmd += [f"--{key.replace('_', '-')}", str(val)]
        for r in a.reference or []:
            cmd += ["--reference", r]
        code = run(cmd)
        if code != 0:
            sys.exit(f"pack failed (exit {code})")
    destroyed_preview(P)


def destroyed_preview(P):
    """preview/NAME-destroyed.png: the working building (day) beside its remnants, same scale.
    Both canvases are centred on the footprint, so centring them lines the footprints up."""
    from PIL import Image
    intact, wreck = P.preview / f"{P.name}-preview.png", P.preview / f"{P.name}-remnants.png"
    if not (intact.exists() and wreck.exists()):
        return None
    a = Image.open(intact).convert("RGB")
    a = a.crop((0, 0, a.width // 2, a.height))                 # the day half of day | night
    b = Image.open(wreck).convert("RGB")
    h = max(a.height, b.height)
    out = Image.new("RGB", (a.width + b.width, h), b.getpixel((1, 1)))     # the previews' ground
    out.paste(a, (0, (h - a.height) // 2))
    out.paste(b, (a.width, (h - b.height) // 2))
    path = P.preview / f"{P.name}-destroyed.png"
    out.save(path)
    print(f"  preview: {path}")
    return path


def cmd_mod(a, spec, P):
    from kit_mod import write_mod                       # noqa: E402 (tools/ is on sys.path)
    mod, mod_name, gfx = mod_paths(a, spec)
    rep = json.loads(P.report.read_text(encoding="utf-8")) if P.report.exists() else {}
    write_mod(mod, mod_name, spec, rep, force=a.force_mod)


def cmd_new(a):
    """A starter spec around a vanilla prototype, checked by loading it back."""
    from kit_new import new_spec                        # noqa: E402
    new_spec(a.spec, a.copy, title=a.title, tiles=a.tiles, game=game_prototype, force=a.force)
    spec = load_spec(a.spec)
    ports = sum(1 for p in spec["parts"] if p.get("type") == "port")
    kind = spec.get("kind", "building")
    what = f"{ports} port(s)" if kind == "building" else f"a {kind} in {spec.get('directions')} directions"
    print(f"wrote {a.spec}: {spec['name']}, {spec['tiles'][0]}x{spec['tiles'][1]} tiles, {what}, "
          f"{len(spec['parts'])} parts")
    print(f"next: python tools/kit.py look {a.spec} --blockout")


def cmd_verify(a, spec):
    """Lint, score and the in-game check of a built mod, summed up in SPEC_DIR/verify/verify.md."""
    if not a.mod or not (Path(a.mod) / "info.json").exists():
        sys.exit("verify: pass --mod with the mod `kit.py all SPEC --mod MOD` wrote")
    from kit_mod import four_way                        # noqa: E402
    from kit_verify import verify                       # noqa: E402
    P = Paths(a.spec, spec)
    setup = a.setup
    if setup is None and (Path(a.spec).resolve().parent / "setup.lua").exists():
        setup = Path(a.spec).resolve().parent / "setup.lua"
        print(f"setup: {setup.name} next to the spec")
    concept = None
    if (P.renders / "manifest.json").exists():         # the final sprite beside the spec's concept
        still = packed_look(spec, P.renders)
        if still is not None:
            lines = look_concept(spec, P, still, P.dir / "verify" / "reference.png", model=a.model)
            if lines:
                concept = {"lines": lines[:-1], "picture": "verify/reference.png"}
    path, n = verify(a.spec, spec, a.mod, report=P.report if P.report.exists() else None, peer=a.peer,
                     setup=setup, recipe=a.recipe, all_directions=not is_handmade(spec) and four_way(spec),
                     game=not a.no_game, concept=concept)
    head = path.read_text(encoding="utf-8").split("\n## ")[0].strip()
    print(f"\n{head}\n\nverify: {path}")
    sys.exit(1 if n else 0)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv[:1] == ["blueprint"]:                          # its own subcommands: tools/blueprint.py
        sys.path.insert(0, str(ROOT / "tools"))
        import blueprint                                    # noqa: E402
        return blueprint.main(argv[1:])
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["build", "look", "render", "pack", "mod", "all", "verify", "new", "parts",
                                        "ref"])
    ap.add_argument("spec", nargs="?", help="SPEC.yaml, or the NAME.json the Blender add-on writes for a hand-made "
                                            "model; for parts, a part type; for ref, the concept image")
    ap.add_argument("--blockout", action="store_true", help="grey clay materials, no bevels (stage 1)")
    ap.add_argument("--quick", action="store_true", help="draft render quality")
    ap.add_argument("--only", help="comma-separated layers to render")
    ap.add_argument("--configs", type=lambda v: [x for x in v.split(",") if x],
                    help="comma-separated configs to look at, render or pack: main, pedestal, remnants")
    ap.add_argument("--mod", help="mod folder for pack / mod / all / verify")
    ap.add_argument("--reference", action="append", help="vanilla sprite to compare in the packer's preview")
    ap.add_argument("--force", action="store_true", help="carry on past validation errors; new: overwrite")
    ap.add_argument("--force-mod", action="store_true", help="replace data.lua even when it has edits of its own")
    ap.add_argument("--no-build", action="store_true", help="render/pack without rebuilding the model")
    ap.add_argument("--verbose", action="store_true",
                    help="list every moving loop in the build report, and print every line of Blender and the packer")
    ap.add_argument("--facings", type=lambda v: [x for x in v.split(",") if x],
                    help="four-facing buildings: comma-separated facings to build or look at "
                         "(north, east, south, west; default all)")
    ap.add_argument("--peer", help="verify: vanilla entity to stand beside (default: the one the mod copies)")
    ap.add_argument("--setup", help="verify: Lua for ingame_shot --setup (default: setup.lua next to the spec)")
    ap.add_argument("--recipe", help="verify: recipe for the in-game check (ingame_shot --recipe)")
    ap.add_argument("--no-game", action="store_true", help="verify: lint and score only")
    ap.add_argument("--copy", default="assembling-machine/assembling-machine-2",
                    help="new: vanilla prototype to build around, TYPE/NAME: a building's, "
                         "ammo-turret/gun-turret, electric-turret/laser-turret, car/car or car/tank")
    ap.add_argument("--title", help="new: the entity's title (default: from the file name)")
    ap.add_argument("--tiles", type=lambda v: [int(x) for x in v.lower().split("x")],
                    help="new: footprint WxD when the game's data is not available")
    ap.add_argument("--out", help="ref: folder for reference.png, its cut-out and card (default: the image's)")
    ap.add_argument("--creature", action="store_true", help="ref: report colours as hex for a creature palette")
    ap.add_argument("--model", help="ref, look, verify: segmentation model (default: .cache/models/"
                                    "isnet-general-use.onnx; see tools/concept.py)")
    ap.add_argument("--blender")
    a = ap.parse_args(argv)
    t0 = time.monotonic()
    sys.path.insert(0, str(ROOT / "tools"))
    if a.command == "parts":
        from kit_new import parts_text                      # noqa: E402
        print(parts_text(a.spec))
        return
    if not a.spec:
        ap.error(f"{a.command} needs " + ("the concept image" if a.command == "ref" else "a SPEC.yaml"))
    if a.command == "ref":
        from concept import make_reference                  # noqa: E402
        make_reference(a.spec, a.out or Path(a.spec).resolve().parent, creature=a.creature, model=a.model)
        return
    if a.command == "new":
        return cmd_new(a)
    spec = load_spec(a.spec)
    if a.command == "verify":
        return cmd_verify(a, spec)
    open_log(Paths(a.spec, spec).build / f"{spec['name']}-{a.command}.log", a.verbose)   # build, look, render...
    try:
        spec_command(a, spec, t0)
    finally:
        close_log()


def spec_command(a, spec, t0):
    """build, look, render, pack, mod or all on a spec: every facing for a four-way building."""
    from kit_mod import check_prototype, four_way         # noqa: E402
    from rotations import DIRECTIONS, rotate_spec         # noqa: E402
    if a.command in ("mod", "all") and a.mod:
        check_prototype(spec, a.mod, a.force_mod)         # before the renders, not after them
    if not is_handmade(spec) and four_way(spec):
        if spec.get("assemblies"):
            sys.exit("angled assemblies need a single-facing building")
        if any(p.get("playback") is not None for p in spec["parts"]):
            sys.exit("independent playback needs a single-facing building")
        facings = DIRECTIONS
        if a.facings:
            if a.command not in ("build", "look"):
                sys.exit("--facings is for build and look: render, pack and the mod need every facing")
            unknown = set(a.facings) - set(DIRECTIONS)
            if unknown:
                sys.exit(f"--facings: unknown {', '.join(sorted(unknown))} ({', '.join(DIRECTIONS)})")
            facings = [way for way in DIRECTIONS if way in a.facings]
        a.seen_issues = set()                             # report each issue once, not per facing
        P0 = Paths(a.spec, spec)
        looks = {}
        for way in facings:                               # one model and set of sheets per facing
            turned = rotate_spec(spec, way)
            look = run_stages(a, turned, Paths(a.spec, turned))
            if look:
                looks[way] = look
            if way != "north":                            # one icon and preview per entity
                extra = [*P0.preview.glob(turned["name"] + "-preview.*")]
                if a.mod:
                    extra += [Path(a.mod) / "graphics" / "entity" / spec["name"] / (turned["name"] + "-icon.png")]
                for f in extra:
                    f.unlink(missing_ok=True)
        if len(looks) > 1:
            path = facing_sheet(looks, P0.build / f"{P0.name}-facings-look.png")
            print(f"look, every facing: {path}")
        if a.command in ("mod", "all"):
            cmd_mod(a, spec, Paths(a.spec, spec))
        finish(a, P0, t0)
        return
    if a.facings:
        sys.exit("--facings is for buildings with directions: 4")
    P = Paths(a.spec, spec)
    run_stages(a, spec, P)
    if a.command in ("mod", "all"):
        cmd_mod(a, spec, P)
    finish(a, P, t0)


NEXT = {"render": "python tools/kit.py pack {spec} --mod MOD", "pack": "python tools/kit.py mod {spec} --mod {mod}",
        "mod": "python tools/kit.py verify {spec} --mod {mod}", "all": "python tools/kit.py verify {spec} --mod {mod}"}


def finish(a, P, t0):
    """render, pack, mod and all end on one `done:` line (see done_line)."""
    if a.command in NEXT:
        print("\n" + done_line(a.command, P.name, P.preview, t0, NEXT[a.command].format(spec=a.spec, mod=a.mod),
                               log=LOG["path"]))


def run_stages(a, spec, P):
    c = a.command
    if is_handmade(spec):
        if c == "build":
            sys.exit(f"{a.spec}: a hand-made model has nothing to build; render it from Blender's Factorio "
                     "panel, then pack it")
        if c in ("look", "render", "all") and not P.blend.exists():
            sys.exit(f"{P.blend} is missing: render once from Blender's Factorio panel, which saves it")
    elif c in ("build", "look", "render", "all") and not (a.no_build and P.blend.exists()):
        cmd_build(a, spec, P)
    look = cmd_look(a, spec, P) if c == "look" else None
    if c in ("render", "all"):
        cmd_render(a, spec, P)
    if c in ("pack", "all"):
        cmd_pack(a, spec, P)
    return look


if __name__ == "__main__":
    main()
