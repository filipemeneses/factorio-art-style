#!/usr/bin/env python3
"""In-game check: screenshot your mod's entities in real Factorio, next to a vanilla building.

    python tools/ingame_shot.py mods/fa-demo-machine --out examples/demo-machine/ingame

What it does:
  1. Builds a throwaway Factorio profile (own config.ini, mods folder and write folder), so your
     settings, saves and mod list are never touched. Built-in expansions are off unless your mod
     requires them or you pass --enable.
  2. Loads a scenario (tools/ingame_harness) that places your entity in a row beside vanilla
     comparison buildings on flat ground, bottoms aligned, then powers and feeds everything so
     working animations and glows show.
  3. Saves day.png, night.png, anim.gif (and layout.json), then closes the game. Each facing of
     your entity also gets pair-FACING.png: beside the comparison building, day over night, at
     1:1. With --destroyed every building dies first (the game's own death: explosion and corpse), so the
     shots compare the remnants each one leaves.
  4. Writes report.md: brightness, chroma, fine detail, shadow darkness and shadow reach of
     each entity, measured on the in-game day shot against a bare-ground shot, next to the
     vanilla building's numbers.

A game window opens for about half a minute. For a Steam install the script sets SteamAppId (as
Steam does when it launches a game), so the game starts directly. If Steam still relaunches it
under a new process, the script follows it by its command line. It only ever closes game
processes that use the throwaway profile.
"""

import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from spritesheet import chroma, save_gif  # noqa: E402

HERE = Path(__file__).resolve().parent
HARNESS = HERE / "ingame_harness"
HARNESS_MOD = "fa-ingame-shot"
BUILTIN_MODS = ("space-age", "quality", "elevated-rails")
ERROR_RE = re.compile(r"^\s*\d+\.\d+ (Error|Failed)\b|Failed to load mods", re.I)
DIRECTIONS = ("north", "east", "south", "west")


# ---------------------------------------------------------------- locating the game

def steam_libraries():
    roots = []
    if os.name == "nt":
        for var, default in (("ProgramFiles(x86)", r"C:\Program Files (x86)"), ("ProgramFiles", r"C:\Program Files")):
            roots.append(Path(os.environ.get(var, default)) / "Steam")
    else:
        home = Path.home()
        roots += [home / ".steam/steam", home / ".local/share/Steam", home / "Library/Application Support/Steam"]
    libs = []
    for root in roots:
        vdf = root / "steamapps" / "libraryfolders.vdf"
        if vdf.is_file():
            libs.append(root)
            for m in re.finditer(r'"path"\s+"([^"]+)"', vdf.read_text(errors="ignore")):
                libs.append(Path(m.group(1).replace("\\\\", "\\")))
    return libs


def find_factorio(explicit):
    if explicit:
        p = Path(explicit)
        if not p.is_file():
            sys.exit(f"--factorio {explicit}: no such file")
        return p
    cands = []
    if os.environ.get("FACTORIO_EXE"):
        cands.append(Path(os.environ["FACTORIO_EXE"]))
    for lib in steam_libraries():
        game = lib / "steamapps" / "common" / "Factorio"
        cands += [game / "bin/x64/factorio.exe", game / "bin/x64/factorio",
                  game / "factorio.app/Contents/MacOS/factorio"]
    cands += [Path(r"C:\Program Files\Factorio\bin\x64\factorio.exe"),
              Path.home() / "factorio/bin/x64/factorio",
              Path("/Applications/factorio.app/Contents/MacOS/factorio")]
    for c in cands:
        if c.is_file():
            return c
    sys.exit("Factorio not found. Pass --factorio PATH or set FACTORIO_EXE.")


def find_data_dir(exe):
    for parent in list(exe.parents)[:5]:
        if (parent / "data" / "base" / "info.json").is_file():
            return parent / "data"
    sys.exit(f"Could not find the game's data folder near {exe}")


# ---------------------------------------------------------------- mods and profile

def read_info(mod_dir):
    info = mod_dir / "info.json"
    if not info.is_file():
        sys.exit(f"{mod_dir} has no info.json (pass the mod folder, not a zip)")
    return json.loads(info.read_text(encoding="utf-8"))


def required_deps(info):
    """Names of hard dependencies ('x', '~ x'), not optional/hidden/incompatible ones."""
    out = []
    for dep in info.get("dependencies", []):
        dep = dep.strip()
        if dep[:1] in ("?", "!") or dep.startswith("(?)"):
            continue
        dep = dep.lstrip("~").strip()
        out.append(re.split(r"\s*(?:>=|<=|=|>|<)\s*", dep)[0].strip())
    return out


def lua(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, str):
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, (list, tuple)):
        return "{" + ", ".join(lua(x) for x in v) + "}"
    if isinstance(v, dict):
        return "{\n" + "".join(f"  [{json.dumps(k)}] = {lua(x)},\n" for k, x in v.items()) + "}"
    raise TypeError(type(v))


def copy_mod(src, mods_dir):
    info = read_info(src)
    dst = mods_dir / f"{info['name']}_{info['version']}"
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns(".git", "*.blend", "*.blend1", "__pycache__"))
    return info


def build_profile(work, data_dir, game_version, args, mod_info):
    write, mods = work / "write", work / "mods"
    write.mkdir(parents=True)
    mods.mkdir()
    (work / "config.ini").write_text(
        f"[path]\nread-data={data_dir.as_posix()}\nwrite-data={write.as_posix()}\n", encoding="utf-8")

    copy_mod(Path(args.mod), mods)
    extra = [copy_mod(Path(m), mods)["name"] for m in args.extra_mod]

    harness = mods / f"{HARNESS_MOD}_0.1.0"
    scen = harness / "scenarios" / "shot"
    scen.mkdir(parents=True)
    major_minor = ".".join(game_version.split(".")[:2])
    (harness / "info.json").write_text(json.dumps({
        "name": HARNESS_MOD, "version": "0.1.0", "title": "factorio-art-style in-game screenshot harness",
        "author": "factorio-art-style", "factorio_version": major_minor, "dependencies": ["base"]}, indent=2))
    shutil.copy(HARNESS / "control.lua", scen / "control.lua")
    (scen / "description.json").write_text('{ "order": "a", "multiplayer-compatible": false }')
    if args.setup:
        shutil.copy(args.setup, scen / "setup.lua")
    compare = [] if [c.lower() for c in args.compare] == ["none"] else (args.compare or ["assembling-machine-2"])
    config = {
        "mod": mod_info["name"], "entities": args.entity, "compare": compare,
        "directions": list(DIRECTIONS) if args.all_directions else ["north"],
        "recipe": args.recipe, "fuel": args.fuel, "furnace_input": args.furnace_input, "tile": args.tile,
        "zoom": args.zoom, "frames": args.frames, "every": args.every, "warmup": args.warmup,
        "night_frames": args.night_frames,
        "out_prefix": HARNESS_MOD + "/", "has_setup": bool(args.setup), "planet": args.planet or "",
        "destroyed": bool(args.destroyed),
    }
    (scen / "config.lua").write_text("return " + lua(config) + "\n", encoding="utf-8")

    deps = set(required_deps(mod_info))
    enabled_builtin = {m for m in BUILTIN_MODS if m in deps or m in args.enable}
    if args.planet:                 # other planets come with the expansion
        enabled_builtin.add("space-age")
    pending = list(enabled_builtin)   # an expansion needs the built-in mods it depends on
    while pending:
        info_path = data_dir / pending.pop() / "info.json"
        if info_path.is_file():
            for dep in required_deps(json.loads(info_path.read_text(encoding="utf-8"))):
                dep = dep.lstrip("~+ ").split()[0]
                if dep in BUILTIN_MODS and dep not in enabled_builtin:
                    enabled_builtin.add(dep)
                    pending.append(dep)
    missing = sorted(deps - {"base", "core"} - set(BUILTIN_MODS) - set(extra))
    if missing:
        print(f"warning: {mod_info['name']} requires {', '.join(missing)}; add them with --extra-mod PATH")
    entries = [{"name": "base", "enabled": True}]
    entries += [{"name": m, "enabled": m in enabled_builtin} for m in BUILTIN_MODS]
    entries += [{"name": n, "enabled": True} for n in [mod_info["name"], *extra, HARNESS_MOD]]
    (mods / "mod-list.json").write_text(json.dumps({"mods": entries}, indent=2))
    return write, mods


# ---------------------------------------------------------------- running the game

def game_pids(marker):
    """PIDs of running Factorio processes whose command line mentions our throwaway profile."""
    if os.name == "nt":
        ps = ("Get-CimInstance Win32_Process -Filter \"Name='factorio.exe'\" | "
              "ForEach-Object { '{0}|{1}' -f $_.ProcessId, $_.CommandLine }")
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                             capture_output=True, text=True, timeout=60).stdout
        rows = [line.split("|", 1) for line in out.splitlines() if "|" in line]
    else:
        out = subprocess.run(["ps", "-eo", "pid=,args="], capture_output=True, text=True).stdout
        rows = [line.strip().split(None, 1) for line in out.splitlines() if line.strip()]
    pids = []
    for row in rows:
        if len(row) == 2 and row[0].strip().isdigit():
            cmd = row[1].replace("\\", "/").lower()
            if "factorio" in cmd and marker in cmd:
                pids.append(int(row[0]))
    return pids


def stop(pids):
    for pid in pids:
        try:
            os.kill(pid, signal.SIGTERM)  # TerminateProcess on Windows
        except OSError:
            pass


def log_errors(write):
    log = write / "factorio-current.log"
    if not log.is_file():
        return []
    return [l.rstrip() for l in log.read_text(errors="ignore").splitlines() if ERROR_RE.search(l)]


def run_game(exe, work, write, mods, args):
    marker = work.as_posix().lower()
    out_dir = write / "script-output" / HARNESS_MOD
    cmd = [str(exe), "--config", (work / "config.ini").as_posix(), "--mod-directory", mods.as_posix(),
           "--load-scenario", f"{HARNESS_MOD}/shot", "--disable-audio", "--graphics-quality", "high",
           "--window-size", args.window, "--disable-migration-window"]
    env = os.environ.copy()
    if "steamapps" in str(exe).lower():
        # what Steam sets for games it launches: without it the Steam build asks Steam to restart
        # it, and that handoff can silently fail (no game, no log)
        env.setdefault("SteamAppId", "427520")
        env.setdefault("SteamGameId", "427520")
    launch_log = open(work / "launch.log", "w")
    proc = subprocess.Popen(cmd, stdout=launch_log, stderr=subprocess.STDOUT, env=env)
    start = last_alive = time.time()
    failure = None
    try:
        while True:
            time.sleep(2)
            if (out_dir / "done.txt").is_file():
                break
            errs = log_errors(write)
            if errs:
                failure = "Factorio reported errors:\n  " + "\n  ".join(errs[:12])
                break
            alive = proc.poll() is None or game_pids(marker)
            now = time.time()
            if alive:
                last_alive = now
            elif now - last_alive > 30:
                failure = ("Factorio exited before the screenshots were taken. If Factorio is already "
                           "running, close it (Steam may refuse a second copy). See " +
                           str(write / "factorio-current.log"))
                break
            if now - start > args.timeout:
                failure = f"timed out after {args.timeout} s"
                break
        if failure is None:  # screenshots are written a moment after they are queued
            expected = ["day.png", "night.png", "ground.png", "layout.json"] + [f"anim_{i:03d}.png" for i in range(1, args.frames + 1)]
            if args.night_frames:
                expected.extend(f"night_{i:03d}.png" for i in range(1, args.frames + 1))
            deadline = time.time() + 30
            while time.time() < deadline and not all((out_dir / f).is_file() for f in expected):
                time.sleep(1)
            time.sleep(2)
    finally:
        for _ in range(10):
            pids = game_pids(marker)
            if proc.poll() is None:
                pids.append(proc.pid)
            if not pids:
                break
            stop(pids)
            time.sleep(1.5)
        launch_log.close()
    return out_dir, failure


# ---------------------------------------------------------------- report

def classify(day, ground):
    """Split pixels into building and shadow by comparing with the bare-ground shot.

    A shadow is the ground darkened by the same factor in every channel; anything else that changed
    is building. Returns (body mask, shadow mask, per-pixel darkening factor).
    """
    g = np.maximum(ground, 1 / 255)
    ratio = day / g
    k = ratio.mean(2)
    spread = ratio.max(2) - ratio.min(2)
    changed = np.abs(day - ground).max(2) > 0.05
    raw = changed & (k > 0.15) & (k < 0.92) & (spread < 0.12) & (ground.max(2) > 0.12)
    shadow = raw
    for step in (erode, erode, dilate, dilate):  # opening: drops specks of body paint that happen to match
        shadow = step(shadow)
    shadow &= raw
    return changed & ~shadow, shadow, k


def erode(m):
    r = np.zeros_like(m)
    r[1:-1, 1:-1] = m[1:-1, 1:-1] & m[:-2, 1:-1] & m[2:, 1:-1] & m[1:-1, :-2] & m[1:-1, 2:]
    return r


def dilate(m):
    r = m.copy()
    r[1:] |= m[:-1]
    r[:-1] |= m[1:]
    r[:, 1:] |= m[:, :-1]
    r[:, :-1] |= m[:, 1:]
    return r


def measure(day_png, ground_png, layout, masks_png=None):
    day = np.asarray(Image.open(day_png).convert("RGB"), dtype=np.float32) / 255
    ground = np.asarray(Image.open(ground_png).convert("RGB"), dtype=np.float32) / 255
    H, W = day.shape[:2]
    ppt = layout["ppt"]
    cx, cy = layout["center"]

    def col(x):
        return int(np.clip(round((x - cx) * ppt + W / 2), 0, W))

    def row(y):
        return int(np.clip(round((y - cy) * ppt + H / 2), 0, H))

    body, shadow, k = classify(day, ground)
    V = day.max(2)
    C = chroma(day)
    L = day @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    lap = np.zeros_like(L)
    lap[1:-1, 1:-1] = np.abs(4 * L[1:-1, 1:-1] - L[:-2, 1:-1] - L[2:, 1:-1] - L[1:-1, :-2] - L[1:-1, 2:])
    inner = erode(body)  # body pixels whose neighbours are body too: no ground or outline in "detail"
    reach_max = layout.get("gap", 2) - 0.6  # stop short of the next entity's ground ring

    rows = []
    for e in layout["entities"]:
        x0, y0, x1, y1 = e["box"]
        r = dict(e)
        if e.get("placed"):
            region = np.zeros_like(body)
            region[0:row(y1 + 0.6), col(x0 - 0.25):col(x1 + 0.25)] = True  # the sprite, tall parts included
            b, bi = body & region, inner & region
            east = np.zeros_like(body)
            east[0:row(y1 + 0.6), col((x0 + x1) / 2):col(x1 + reach_max)] = True
            sh = shadow & east
            if b.sum() > 50:
                v = V[b]
                r.update(v_mean=float(v.mean()), v_p95=float(np.percentile(v, 95)),
                         v_p99=float(np.percentile(v, 99)), chroma=float(C[b].mean()),
                         detail=float(lap[bi].mean()) if bi.any() else float("nan"))
            if sh.sum() > 50:
                xs = np.nonzero(sh)[1]
                r.update(shadow=float(np.median(k[sh])),
                         reach=float((np.percentile(xs, 98) - W / 2) / ppt + cx - x1))
        rows.append(r)

    if masks_png:
        vis = (day * 0.35 * 255).astype(np.uint8)
        vis[body] = (day[body] * 255).astype(np.uint8)
        vis[shadow] = (255, 0, 255)
        Image.fromarray(vis).save(masks_png)
    return rows


def write_report(path, rows, layout, mod_name):
    def f(r, k, fmt="{:.2f}"):
        return fmt.format(r[k]) if k in r and r[k] == r[k] else "–"

    lines = [f"# In-game check: {mod_name}", "",
             f"Factorio {layout.get('game_version', '?')}, day shot at zoom {layout['zoom']} "
             f"({layout['ppt']} px per tile, 1:1 with HR sprites). Building and shadow pixels are found by "
             "comparing with a bare-ground shot, so ground texture is not in the numbers. Shadow darkness is "
             "how much it darkens the ground (lower = darker); reach is how far it extends east of the "
             "footprint, in tiles.", "",
             "| Entity | Role | Facing | Status | Brightness mean / p95 / p99 | Chroma | Fine detail | Shadow darkness | Shadow reach |",
             "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['name']} | {r['role']} | {r['direction']} | {r['status']} | "
                     f"{f(r, 'v_mean')} / {f(r, 'v_p95')} / {f(r, 'v_p99')} | {f(r, 'chroma', '{:.1f}')} | "
                     f"{f(r, 'detail', '{:.3f}')} | {f(r, 'shadow')} | {f(r, 'reach', '{:+.2f}')} |")
    ref = next((r for r in rows if r["role"] == "compare" and "detail" in r), None)
    subjects = [r for r in rows if r["role"] == "subject" and "detail" in r]
    if ref and subjects:
        lines += ["", f"Compared with {ref['name']}:", ""]
        for r in subjects:
            lines.append(
                f"* **{r['name']} ({r['direction']})**: fine detail {r['detail'] / ref['detail']:.2f}x, "
                f"highlights (p99) {r['v_p99'] - ref['v_p99']:+.2f}, mean brightness {r['v_mean'] - ref['v_mean']:+.2f}, "
                f"chroma {r['chroma'] - ref['chroma']:+.1f}, shadow darkness "
                f"{r.get('shadow', float('nan')) - ref.get('shadow', float('nan')):+.2f}.")
    bad = [r for r in rows if r["status"] in ("not placed", "no_power", "low_power", "no_recipe",
                                                 "no_ingredients", "no_fuel", "disabled", "no_input_fluid")]
    # --destroyed: an entity must leave a corpse, and a mod's own entity its own corpse, not the
    # one it inherited from the prototype it copied (oil-refinery-remnants under a kit building).
    for r in rows:
        if not r["status"].startswith("destroyed"):
            continue
        corpse = r.get("corpse")
        if not corpse:
            bad.append(r)
        elif r["role"] == "subject" and not corpse.startswith(r["name"]):
            bad.append(dict(r, status=f"left {corpse}, not a corpse of its own"))
    if bad or layout.get("errors"):
        lines += ["", "## Problems", ""]
        lines += [f"* {r['name']} ({r['direction']}): {r['status']}" for r in bad]
        errs = layout.get("errors") or []
        lines += [f"* {e}" for e in (errs if isinstance(errs, list) else [])]
    text = "\n".join(lines) + "\n"
    Path(path).write_text(text, encoding="utf-8")
    return text


# ---------------------------------------------------------------- preflight

def preflight():
    """Reasons the game cannot take screenshots now, found before launching it. Windows only: a
    disconnected session (another account holds the screen), a locked screen, no display, or a
    Factorio already running (Steam may refuse a second copy). Empty when nothing is wrong."""
    if os.name != "nt":
        return []
    import ctypes
    problems = []
    try:
        out = subprocess.run(["query", "user"], capture_output=True, text=True, timeout=15).stdout
        me = next((ln for ln in out.splitlines() if ln.startswith(">")), "")
        if re.search(r"\bDisc\b", me):
            problems.append("this Windows session is disconnected (another account holds the screen): "
                            "switch back to it first")
    except (OSError, subprocess.SubprocessError):
        pass                                        # no query.exe (Home editions): skip this check
    try:
        user32 = ctypes.windll.user32
        if user32.GetSystemMetrics(80) == 0:        # SM_CMONITORS
            problems.append("no display is attached (the screen may be asleep): wake it first")
        desk = user32.OpenInputDesktop(0, False, 0x0100)    # DESKTOP_SWITCHDESKTOP
        if desk:
            user32.CloseDesktop(desk)
        else:
            problems.append("the screen is locked: unlock it first")
    except (AttributeError, OSError):
        pass
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq factorio.exe", "/FO", "CSV", "/NH"],
                             capture_output=True, text=True, timeout=15).stdout
        if "factorio.exe" in out.lower():
            problems.append("Factorio is already running (Steam may refuse a second copy): close it, or "
                            "wait for the other check to finish")
    except (OSError, subprocess.SubprocessError):
        pass
    return problems


# ---------------------------------------------------------------- pair sheets

PAIR_MAX = 1500     # px: wider images are shrunk before a model sees them, losing the 1:1 detail


def pair_sheets(out, layout, rows, max_width=PAIR_MAX):
    """pair-FACING.png for each facing of your entity: the first comparison building beside it, day
    above night, at the screenshot's scale (1:1 with HR sprites at zoom 2), labelled; and with
    several facings, facings.png: all of them by day, two by two. Returns the paths. A sheet larger
    than max_width is scaled down (a pair says so)."""
    from PIL import ImageDraw
    shots = []
    for k in ("day", "night"):
        if (out / f"{k}.png").exists():
            with Image.open(out / f"{k}.png") as im:
                shots.append(im.convert("RGB"))
    peer = next((r for r in rows if r["role"] == "compare" and r.get("placed")), None)
    subjects = [r for r in rows if r["role"] == "subject" and r.get("placed")]
    if not shots or not subjects:
        return []
    W, H = shots[0].size
    ppt, (cx, _) = layout["ppt"], layout["center"]
    east = max(1.0, min(layout.get("gap", 4) - 0.5, 3.0))        # tiles of shadow kept east of the box

    def crop(r, im):
        x0, _, x1, _ = r["box"]
        a = int(np.clip(round((x0 - 0.5 - cx) * ppt + W / 2), 0, W))
        z = int(np.clip(round((x1 + east - cx) * ppt + W / 2), 0, W))
        return im.crop((a, 0, z, H))

    several = len({r["name"] for r in subjects}) > 1
    paths = []
    for r in subjects:
        cols = ([peer] if peer else []) + [r]
        tiles = [[crop(c, im) for c in cols] for im in shots]
        gap, band = 8, 20
        width = sum(t.width for t in tiles[0]) + gap * (len(cols) - 1)
        sheet = Image.new("RGB", (width, (H + band) * len(shots)), (40, 36, 30))
        draw = ImageDraw.Draw(sheet)
        for i, (row, when) in enumerate(zip(tiles, ("day", "night"))):
            x = 0
            for c, t in zip(cols, row):
                sheet.paste(t, (x, i * (H + band) + band))
                draw.text((x + 6, i * (H + band) + 4), f"{c['name']} ({c['direction']}, {c['role']}), {when}",
                          fill=(230, 220, 200))
                x += t.width + gap
        if sheet.width > max_width:
            k = max_width / sheet.width
            sheet = sheet.resize((max_width, round(sheet.height * k)), Image.LANCZOS)
            ImageDraw.Draw(sheet).text((6, sheet.height - 14), f"scaled to {k:.2f}x", fill=(230, 220, 200))
        name = f"pair-{r['name']}-{r['direction']}.png" if several else f"pair-{r['direction']}.png"
        sheet.save(out / name)
        paths.append(out / name)
    for ent in {r["name"] for r in subjects}:      # every facing of one entity, by day, two by two
        ways = [r for r in subjects if r["name"] == ent]
        if len(ways) < 2:
            continue
        crops = [crop(r, shots[0]) for r in ways]
        cw, band = max(c.width for c in crops), 20
        rows_n = (len(crops) + 1) // 2
        sheet = Image.new("RGB", (cw * 2 + 8, (H + band) * rows_n), (40, 36, 30))
        draw = ImageDraw.Draw(sheet)
        for i, (r, c) in enumerate(zip(ways, crops)):
            x, y = (i % 2) * (cw + 8), (i // 2) * (H + band)
            sheet.paste(c, (x, y + band))
            draw.text((x + 6, y + 4), f"{r['name']} ({r['direction']}), day", fill=(230, 220, 200))
        if max(sheet.size) > max_width:
            k = max_width / max(sheet.size)
            sheet = sheet.resize((round(sheet.width * k), round(sheet.height * k)), Image.LANCZOS)
        name = f"facings-{ent}.png" if several else "facings.png"
        sheet.save(out / name)
        paths.append(out / name)
    return paths


def _plain(v):
    """JSON-safe copy: NaN becomes null."""
    if isinstance(v, float):
        return None if v != v else v
    if isinstance(v, dict):
        return {k: _plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    return v


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    ap.add_argument("mod", help="mod folder (with info.json)")
    ap.add_argument("--out", help="output folder (default: ingame/<mod name>)")
    ap.add_argument("--entity", action="append", default=[],
                    help="entity to place (repeatable). Default: the entity named like the mod, "
                         "else the placeable entities the mod created")
    ap.add_argument("--compare", action="append", default=[],
                    help="vanilla entity to place alongside (repeatable; default assembling-machine-2; 'none' to skip)")
    ap.add_argument("--all-directions", action="store_true", help="place your entity facing N, E, S and W")
    ap.add_argument("--recipe", default="iron-gear-wheel", help="recipe for assembling machines ('' for none)")
    ap.add_argument("--fuel", default="coal", help="fuel for burner entities")
    ap.add_argument("--furnace-input", default="iron-ore", help="input item for furnaces")
    ap.add_argument("--tile", default="dirt-4", help="ground tile")
    ap.add_argument("--planet", help="build on this planet's surface instead of Nauvis (enables Space Age), "
                                     "e.g. aquilo: buildings with heating_energy freeze there unheated")
    ap.add_argument("--zoom", type=float, default=2.0, help="screenshot zoom; 2 = 64 px/tile = 1:1 with HR sprites")
    ap.add_argument("--frames", type=int, default=32, help="animation screenshots")
    ap.add_argument("--every", type=int, default=2, help="ticks between animation screenshots")
    ap.add_argument("--warmup", type=int, default=240, help="ticks to let machines start working")
    ap.add_argument("--setup", help="Lua file returning function(entity, info) to prepare your entity")
    ap.add_argument("--destroyed", action="store_true",
                    help="kill every placed building first and shoot the remnants (corpses) they leave")
    ap.add_argument("--extra-mod", action="append", default=[], help="another mod folder to load (repeatable)")
    ap.add_argument("--enable", action="append", default=[], choices=BUILTIN_MODS,
                    help="also enable a built-in expansion mod")
    ap.add_argument("--factorio", help="path to the factorio executable (default: auto-detect)")
    ap.add_argument("--window", default="1280x720", help="game window size")
    ap.add_argument("--timeout", type=int, default=300, help="seconds before giving up")
    ap.add_argument("--keep-frames", action="store_true", help="also keep the individual animation PNGs")
    ap.add_argument("--night-frames", action="store_true", help="save synchronized night frames alongside daytime frames")
    ap.add_argument("--masks", action="store_true",
                    help="also save measured.png: what the report counted as building (bright) and shadow (magenta)")
    ap.add_argument("--keep-profile", action="store_true",
                    help="keep the throwaway profile (it may hold a copy of your Steam Cloud blueprint storage)")
    ap.add_argument("--no-preflight", action="store_true",
                    help="launch even if the screen looks locked, asleep or taken by another session")
    args = ap.parse_args()
    problems = [] if args.no_preflight else preflight()
    if problems:
        print("Cannot take screenshots now:\n" + "".join(f"  - {p}\n" for p in problems)
              + "(--no-preflight launches anyway)")
        return 2
    if args.destroyed:          # explosions, fire and smoke clear before the first shot
        args.warmup = max(args.warmup, 600)

    mod_dir = Path(args.mod)
    mod_info = read_info(mod_dir)
    out = Path(args.out or Path("ingame") / mod_info["name"])
    exe = find_factorio(args.factorio)
    data_dir = find_data_dir(exe)
    game_version = json.loads((data_dir / "base" / "info.json").read_text())["version"]
    print(f"Factorio {game_version}: {exe}")

    work = Path(tempfile.mkdtemp(prefix="fa-ingame-"))
    try:
        write, mods = build_profile(work, data_dir, game_version, args, mod_info)
        print(f"Throwaway profile: {work}\nLaunching the game (a window opens for about half a minute)...")
        src, failure = run_game(exe, work, write, mods, args)
        if failure:
            print("FAILED: " + failure)
            return 2

        out.mkdir(parents=True, exist_ok=True)
        for name in ("day.png", "night.png", "layout.json"):
            shutil.copy(src / name, out / name)
        frames = sorted(src.glob("anim_*.png"))
        if frames:
            imgs = [Image.open(p).convert("RGB") for p in frames]
            save_gif(out / "anim.gif", imgs, round(args.every * 1000 / 60))
            if args.keep_frames or args.night_frames:
                (out / "frames").mkdir(exist_ok=True)
                for p in frames:
                    shutil.copy(p, out / "frames" / p.name)
                if args.night_frames:
                    for i in range(1, args.frames + 1):
                        shutil.copy(src / f"night_{i:03d}.png", out / "frames")
            moved = np.stack([np.asarray(i, dtype=np.int16) for i in imgs])
            moving = float((np.abs(np.diff(moved, axis=0)).max(axis=(0, 3)) > 20).mean())
        else:
            moving = 0.0

        layout = json.loads((src / "layout.json").read_text(encoding="utf-8"))
        rows = measure(out / "day.png", src / "ground.png", layout,
                       masks_png=out / "measured.png" if args.masks else None)
        print()
        print(write_report(out / "report.md", rows, layout, mod_info["name"]))
        print(f"Animation: {len(frames)} frames, {moving:.1%} of pixels change over the loop.")
        (out / "measures.json").write_text(json.dumps(_plain({
            "mod": mod_info["name"], "game_version": layout.get("game_version"), "rows": rows,
            "frames": len(frames), "moving": moving, "errors": layout.get("errors")}), indent=1), encoding="utf-8")
        pairs = pair_sheets(out, layout, rows)
        print(f"Saved day.png, night.png, anim.gif, layout.json, report.md, measures.json to {out}")
        if pairs:
            print("Side by side at 1:1: " + ", ".join(p.name for p in pairs))
        errs = layout.get("errors")
        return 1 if (isinstance(errs, list) and errs) or not any(r.get("placed") for r in rows if r["role"] == "subject") else 0
    finally:
        if args.keep_profile:
            print(f"Profile kept at {work}")
        else:
            for _ in range(5):
                try:
                    shutil.rmtree(work)
                    break
                except OSError:
                    time.sleep(1.5)


if __name__ == "__main__":
    sys.exit(main())
