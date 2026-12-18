#!/usr/bin/env python3
"""In-game check for a creature mod with the power-parasite behaviour.

    python tools/ingame_creatures.py examples/arc-mite/arc_mite.yaml --mod mods/fa-arc-mite \
        --out examples/arc-mite/ingame

Runs tools/ingame_harness/creatures.lua as a scenario in a throwaway profile (your own saves and
settings are never touched): two powered networks, mites spawned around one, then latch, drain,
split, power cut, flight to the other network, a turret and a nest eruption, each checked by
the mod's own counters and the network's power statistics. Frozen vanilla peers (small and
medium biter, small wriggler with Space Age) stand beside your tiers, and your nest beside a
biter spawner.

Saves day.png, night.png, close.png, close-night.png, nest.png, nest-night.png, fed.png, refuge.png,
turret.png, peers.png and report.md (pass or fail per check, the numbers behind it, and the
peers' brightness against bare ground).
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
from creature_kit import load_spec  # noqa: E402

PEERS = ["small-biter", "medium-biter", "small-wriggler-pentapod"]
SHOTS = ("day.png", "night.png", "close.png", "close-night.png", "nest.png", "nest-night.png", "fed.png", "refuge.png",
         "turret.png", "peers.png")
PPT = 64          # zoom 2


def build_profile(work, data_dir, game_version, args, mod_info, spec):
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
        "name": ig.HARNESS_MOD, "version": "0.1.0", "title": "factorio-art-style in-game creature harness",
        "author": "factorio-art-style", "factorio_version": ".".join(game_version.split(".")[:2]),
        "dependencies": ["base", mod_info["name"]]}, indent=2))
    shutil.copy(ig.HARNESS / "creatures.lua", scen / "control.lua")
    (scen / "description.json").write_text('{ "order": "a", "multiplayer-compatible": false }')
    config = {"name": spec["name"], "tiers": [t["name"] for t in spec["tiers"]],
              "peers": PEERS if not args.no_space_age else PEERS[:2],
              "tile": args.tile, "out_prefix": ig.HARNESS_MOD + "/"}
    (scen / "config.lua").write_text("return " + ig.lua(config) + "\n", encoding="utf-8")
    enabled = set() if args.no_space_age else {"space-age", "quality", "elevated-rails"}
    entries = [{"name": "base", "enabled": True}]
    entries += [{"name": m, "enabled": m in enabled} for m in ig.BUILTIN_MODS]
    entries += [{"name": n, "enabled": True} for n in (mod_info["name"], ig.HARNESS_MOD)]
    (mods / "mod-list.json").write_text(json.dumps({"mods": entries}, indent=2))
    return write, mods


def peer_values(peers_png, ground_png, layout):
    """Brightness of each frozen peer's pixels (those that differ from bare ground)."""
    D = np.asarray(Image.open(peers_png).convert("RGB")).astype(np.float32) / 255
    G = np.asarray(Image.open(ground_png).convert("RGB")).astype(np.float32) / 255
    box = layout["peer_box"]
    names = list(layout.get("peers") or []) + list(layout.get("tiers") or [])
    out = []
    lum_w = np.array([0.2126, 0.7152, 0.0722], np.float32)
    for k, name in enumerate(names):
        x = -24 + 4 * k                       # where the scenario put it
        x0 = int(round((x - 2 - box[0]) * PPT))
        x1 = int(round((x + 2 - box[0]) * PPT))
        d, g = D[:, max(x0, 0):x1], G[:, max(x0, 0):x1]
        sel = np.abs(d - g).max(axis=2) > 0.08
        lum = d @ lum_w
        lit = sel & (lum >= (g @ lum_w) - 0.04)
        if not lit.any():
            out.append({"name": name, "present": False})
            continue
        v = d[lit].max(axis=1)
        out.append({"name": name, "present": True, "px": int(sel.sum()),
                    "value": [float(np.percentile(v, 5)), float(v.mean()), float(np.percentile(v, 95))]})
    return out


def judge(layout, spec):
    c = layout.get("checks", {})
    tiers = {t["name"]: t["drain_w"] for t in spec["tiers"]}
    rows = []

    def add(name, ok, detail):
        rows.append((name, ok, detail))
    lat = c.get("latched", {})
    add("mites latch onto poles", lat.get("latched", 0) > 0,
        f"{lat.get('latched', 0)} latched, {lat.get('walking', 0)} walking at tick {lat.get('tick')}")
    dr = c.get("drain", {})
    flow = dr.get("flow") or {}
    took = sum(v for v in flow.values() if isinstance(v, (int, float)))
    want = dr.get("drain_w", 0)
    # the stats give joules per tick over the window; the drains ask for watts
    ratio = (took * 60 / want) if want else 0
    add("the network pays for the drain", want > 0 and 0.85 < ratio < 1.15,
        f"statistics {took * 60 / 1e3:.0f} kW for {want / 1e3:.0f} kW latched ({ratio:.2f}); raw {flow}")
    add("a nest hatches", lat.get("hatched", 0) > 0, f"{lat.get('hatched', 0)} hatched by tick {lat.get('tick')}")
    fed = c.get("fed", {})
    add("fed mites split or lay nests", fed.get("splits", 0) + fed.get("nests_laid", 0) > 0,
        f"{fed.get('splits', 0)} splits, {fed.get('nests_laid', 0)} nests laid")
    cut = c.get("cut", {})
    on_a = [p for p in cut.get("poles", []) if p["y"] > -10]
    add("the test networks are separate", lat.get("network_a") != lat.get("network_b"),
        f"network ids {lat.get('network_a')} and {lat.get('network_b')}")
    add("they let go when the power is cut", cut.get("fled", 0) > 0 and not on_a,
        f"{cut.get('fled', 0)} fled; still on network A: {sum(p['mites'] for p in on_a)}")
    ref = c.get("refuge", {})
    on_b = [p for p in ref.get("poles", []) if p["y"] < -10]
    add("they find another live network", bool(on_b), f"on network B: {sum(p['mites'] for p in on_b)}")
    tur = c.get("turret", {})
    kills = tur.get("turret_kills", 0) - ref.get("turret_kills", 0)
    add("turrets shoot latched mites", kills > 0 and tur.get("corpses_after", 0) > tur.get("corpses_before", 0),
        f"{kills} latched kills, corpses {tur.get('corpses_before')} -> {tur.get('corpses_after')}")
    add("a nest erupts near an attractive pole", bool(layout.get("erupt")), "")
    return rows


def write_report(path, rows, values, layout, mod):
    L = [f"# In-game creature check: {mod}", "", "| check | result | numbers |", "|---|---|---|"]
    for name, ok, detail in rows:
        L.append(f"| {name} | {'pass' if ok else 'FAIL'} | {detail} |")
    L += ["", "Peers' lit pixels (value = max RGB), day, zoom 2:", "",
          "| peer | pixels | value p5 / mean / p95 |", "|---|---|---|"]
    for v in values:
        if v.get("present"):
            p5, m, p95 = v["value"]
            L.append(f"| {v['name']} | {v['px']} | {p5:.2f} / {m:.2f} / {p95:.2f} |")
        else:
            L.append(f"| {v['name']} | missing | |")
    if layout.get("errors"):
        L += ["", "Scenario errors:", ""] + [f"- {e}" for e in layout["errors"]]
    L += ["", "Raw numbers per check:", "", "```json", json.dumps(layout.get("checks", {}), indent=1), "```"]
    Path(path).write_text("\n".join(L) + "\n", encoding="utf-8")
    return "\n".join(L[:L.index("Raw numbers per check:")])


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    ap.add_argument("spec", help="the creature's YAML spec")
    ap.add_argument("--mod", required=True, help="mod folder written by creature_kit.py")
    ap.add_argument("--out", help="output folder (default: SPEC_DIR/ingame)")
    ap.add_argument("--no-space-age", action="store_true")
    ap.add_argument("--tile", default="dirt-4")
    ap.add_argument("--factorio", help="path to the factorio executable (default: auto-detect)")
    ap.add_argument("--window", default="1280x720")
    ap.add_argument("--timeout", type=int, default=420)
    args = ap.parse_args()

    spec = load_spec(args.spec)
    mod_info = ig.read_info(Path(args.mod))
    out = Path(args.out or Path(args.spec).resolve().parent / "ingame")
    exe = ig.find_factorio(args.factorio)
    data_dir = ig.find_data_dir(exe)
    game_version = json.loads((data_dir / "base" / "info.json").read_text())["version"]
    print(f"Factorio {game_version}: {exe}")
    work = Path(tempfile.mkdtemp(prefix="fa-ingame-"))
    try:
        write, mods = build_profile(work, data_dir, game_version, args, mod_info, spec)
        print(f"Throwaway profile: {work}\nLaunching the game (a window opens for about a minute)...")
        run_args = argparse.Namespace(window=args.window, timeout=args.timeout, frames=0, night_frames=False)
        src, failure = ig.run_game(exe, work, write, mods, run_args)
        log = write / "factorio-current.log"
        if failure:
            print("FAILED: " + failure)
            if log.exists():
                tail = log.read_text(errors="ignore").splitlines()[-25:]
                print("\n".join(tail))
            return 2
        out.mkdir(parents=True, exist_ok=True)
        for name in SHOTS + ("layout.json",):
            if (src / name).exists():
                shutil.copy(src / name, out / name)
        if log.exists():
            shutil.copy(log, out / "factorio-current.log")
        layout = json.loads((src / "layout.json").read_text(encoding="utf-8"))
        values = peer_values(src / "peers.png", src / "ground.png", layout)
        rows = judge(layout, spec)
        print(write_report(out / "report.md", rows, values, layout, mod_info["name"]))
        print(f"Saved the shots and report.md to {out}")
        return 0 if all(ok for _, ok, _ in rows) and not layout.get("errors") else 1
    finally:
        for _ in range(5):
            try:
                shutil.rmtree(work)
                break
            except OSError:
                time.sleep(1.5)


if __name__ == "__main__":
    sys.exit(main())
