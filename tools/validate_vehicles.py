#!/usr/bin/env python3
"""Check frozen vehicle profiles on other headings and designs without refitting.

    python tools/validate_vehicles.py --out docs/archive/VEHICLE_VALIDATION.md
    python tools/validate_vehicles.py --hovercraft PATH.zip --capsule PATH.zip --hauler mods/fa-ore-hauler

Only read the optional legacy mod archives as sprite sheets. No legacy Lua runs.
Use --hauler only for the already reviewed kit benchmark. It uses Factorio's data stage.
"""
import argparse
import hashlib
import json
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import calibrate
import gamedata as game
import score
from calibrate_directions import fingerprint


HEADINGS = score.HEADINGS
PROFILES = (score.STANDARD_PROFILE, score.VEHICLE_PROFILE)
SUITES = {"Original": calibrate.EDITS, "Mild": calibrate.MILD_EDITS}
ARCHIVES = {
    # Dimensions and scale from each legacy mod's entity prototype.
    "hovercraft": ("Hovercrafts", "1.2.2", {
        "filename": "__Hovercrafts__/graphics/entity/hovercraft/hr-hovercraft-base.png",
        "width": 256, "height": 256, "direction_count": 64, "line_length": 8, "scale": 0.5}),
    "capsule": ("space-exploration-graphics", "0.6.15", {
        "filename": "__space-exploration-graphics__/graphics/entity/space-capsule/space-capsule.png",
        "width": 188, "height": 362, "direction_count": 24, "line_length": 8,
        "shift": [1/32, -8/32], "scale": 0.4}),
}


def measure_frame(im):
    return score.measure({"kind": "vehicle", "main": (im, None)})


def measure_case(im):
    """Only numeric records go to the local cache. Neither profile participates in measurement."""
    key = hashlib.sha256(str(im.size).encode() + im.tobytes()).hexdigest()
    path = game.CACHE.parent / "vehicle-validation" / f"{MEASUREMENT_ID}-{key}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    record = {"clean": measure_frame(im)}
    for edits in SUITES.values():
        for label, fn in edits.items():
            record[label] = measure_frame(fn(im))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, allow_nan=False), encoding="utf-8")
    return record


def measure_view(im, interior):
    records = measure_case(im)
    if interior:
        records["clean"]["interior_step"] = score.interior_step(im)
        for edits in SUITES.values():
            for label, edit in edits.items():
                records[label]["interior_step"] = score.interior_step(edit(im))
    return records


def measurement_id():
    import numpy
    import PIL
    digest = hashlib.sha256(f"{numpy.__version__}-{PIL.__version__}".encode())
    for name in ("score.py", "calibrate.py", "spritesheet.py"):
        digest.update(Path(__file__).with_name(name).read_bytes())
    return digest.hexdigest()[:16]


MEASUREMENT_ID = measurement_id()


def body(layers, files, octant):
    return game.place([game.frame0(game.oriented_layer(layer, octant), files)
                       for layer in layers if not game.is_drawn_separately(layer)])[0]


def cases(args, pool, data_dir, directions=None):
    data = game.dump(exe=args.factorio)
    files = game.Files(data_dir)
    seen = {s["sha256"] for v in (directions or {}).values() for s in v["samples"].values()}
    refs = {}
    for name in game.PEER_SETS["vehicle"]:
        layers = game.main_layers(*game.find_entity(data, name))
        im = body(layers, files, 0)
        rec = measure_frame(im)
        if any(abs(rec["metrics"][k] - pool[name]["metrics"][k]) > 1e-5 for k in score.METRICS):
            raise ValueError(f"{name}: north measurements differ from frozen reference")
        seen.add(fingerprint(im))
        refs[name] = layers

    def views(group, name, layers, source, headings, *, phase=False):
        for octant in headings:
            im = body(layers, source, octant)
            key = fingerprint(im)
            if key in seen:
                raise ValueError(f"{name} {HEADINGS[octant]} duplicates an earlier frame")
            seen.add(key)
            # The capsule stores launch phases in the direction slots. The
            # static cargo pod has no orientation at all.
            if phase:
                label = f"frame {octant * layers[0]['direction_count'] // 8}"
            else:
                label = HEADINGS[octant] if any(l.get("direction_count", 1) > 1 for l in layers) else "static"
            yield group, name, label, im

    for name, layers in refs.items():
        # Front/back symmetry reduces eight compass headings to four distinct images.
        rotating = [l for l in layers if not game.is_drawn_separately(l) and l.get("direction_count", 1) > 1]
        stop = 4 if all(l.get("back_equals_front") for l in rotating) else 8
        yield from views("Reference headings", name, layers, files, range(1, stop))

    spider = data["spider-vehicle"]["spidertron"]["graphics_set"]
    torso = game.layers_of(spider["base_animation"]) + game.layers_of(spider["animation"])
    yield from views("Other vanilla art", "Spidertron torso", torso, files, range(8))
    pod = data["cargo-pod"]["cargo-pod"]
    index = pod["default_graphic"]["catalogue_id"]
    static = next(v["sprite"] for v in pod["procession_graphic_catalogue"] if v["index"] == index)
    yield from views("Other vanilla art", "Cargo pod", [static], files, [0])

    for option, (mod, version, layer) in ARCHIVES.items():
        archive = getattr(args, option)
        if archive:
            info = game.mod_info(archive)
            if (info["name"], info["version"]) != (mod, version):
                raise ValueError(f"--{option} needs {mod} {version}")
            source = game.Files(data_dir, [archive])
            label = "Hovercraft" if option == "hovercraft" else "Space Exploration capsule"
            yield from views("Unseen mod designs", f"{label} {version}", [layer], source, range(8),
                             phase=option == "capsule")
    if args.hauler:
        mods = [args.hauler]
        packed = game.dump(mods, exe=args.factorio)
        vehicle = game.main_layers(*game.find_entity(packed, "fa-ore-hauler"))
        source = game.Files(data_dir, mods)
        seen.add(fingerprint(body(vehicle, source, 0)))
        yield from views("Kit headings", "Ore hauler", vehicle, source, range(1, 8))


def comparison(pool, exclude=None):
    """A held-out design contributes to neither the min/max range nor the pooled spread."""
    peers = {n: pool[n] for n in game.PEER_SETS["vehicle"] if n != exclude}
    omit = (exclude,) if exclude else ()
    return [(peers, score.make_bands(peers, pool, exclude=omit, profile=p)) for p in PROFILES]


def evaluate(records, models, limits=None):
    """Pair each edit with its own clean heading, including its own pre-existing light flag."""
    def flags(rec, peers, bands, interior):
        bands = score.interior_bands(bands, interior, rec)
        bad = set(score.off_metrics(rec, bands, peers))
        if score.check_rules(rec["rules"], False)["light"][1] is False:
            bad.add("light")
        return bad

    result = []
    for i, (peers, bands) in enumerate(models):
        interior = limits if i == 1 else None
        baseline = flags(records["clean"], peers, bands, interior)
        detected = {label for label, rec in records.items() if label != "clean"
                    and flags(rec, peers, bands, interior) - baseline}
        result.append((baseline - {"light"}, detected))
    return result


def edit_counts(rows, edits):
    labels = set(edits)
    was = {(name, heading, e) for name, heading, old, new in rows for e in old[1] & labels}
    now = {(name, heading, e) for name, heading, old, new in rows for e in new[1] & labels}
    return len(was), len(now), sorted(was - now), sorted(now - was)


def heading_table(rows, sides):
    lines = ["", "### Direction breakdown", "",
             "Only NE, E and SE have all six designs. S, SW, W and NW omit the two symmetric wagons.", "",
             "| Heading | All in band, old | All in band, new | New profile misses by side (views) |",
             "|---|---|---|---|"]
    for h in HEADINGS[1:]:
        sample = [r for r in rows if r[1] == h]
        if not sample:
            continue
        counts = Counter(key for name, heading, _, _ in sample for key in sides[name, heading])
        details = ", ".join(f"{k} ({v})" for k, v in counts.most_common())
        total = len(sample)
        old, new = [sum(not row[i][0] for row in sample) for i in (2, 3)]
        lines.append(f"| {h} | {old}/{total} | {new}/{total} | {details or 'none'} |")
    lines += ["", "| Views | Frames | Pass all 17 | Pass the other 15 without straightness |",
              "|---|---|---|---|"]
    for label, headings in (("Cardinal", {"E", "S", "W"}), ("Diagonal", {"NE", "SE", "SW", "NW"})):
        failures = [new[0] for _, h, _, new in rows if h in headings]
        shape = {"straight_pct", "outline_straight_pct"}
        lines.append(f"| {label} | {len(failures)} | {sum(not f for f in failures)} | "
                     f"{sum(f <= shape for f in failures)} |")
    lines += ["", "The final column isolates views where only straightness kept the sprite outside "
              "the bands. The scoring profiles still use all 17 metrics.", ""]
    subset = [r for r in rows if r[0] != "artillery-wagon"]
    if subset and len(subset) < len(rows):
        old, new = [sum(not r[i][0] for r in subset) for i in (2, 3)]
        lines += [f"Excluding the seven artillery-wagon views because of approximate layer offsets, "
                  f"the old profile passed {old}/{len(subset)} and the new one passed {new}/{len(subset)}.", ""]
    return lines


def summarize(title, rows):
    lines = [f"## {title}", "",
             "| Design | All in band, old | All in band, new | Metric misses, old → new | "
             "Original edits, old → new | Mild edits, old → new |",
             "|---|---|---|---|---|---|"]
    names = list(dict.fromkeys(row[0] for row in rows))
    for name in names + (["All views"] if len(names) > 1 else []):
        sample = rows if name == "All views" else [r for r in rows if r[0] == name]
        n = len(sample)
        hits = [sum(not r[i][0] for r in sample) for i in (2, 3)]
        misses = [sum(len(r[i][0]) for r in sample) for i in (2, 3)]
        cells = [name, f"{hits[0]}/{n}", f"{hits[1]}/{n}", f"{misses[0]} → {misses[1]}"]
        for edits in SUITES.values():
            old, new, _, _ = edit_counts(sample, edits)
            cells.append(f"{old} → {new} of {n * len(edits)}")
        lines.append("| " + " | ".join(cells) + " |")

    lines += ["", "| Suite | Cases | Old detections | New detections | Lost | Gained |",
              "|---|---|---|---|---|---|"]
    changes = []
    for label, edits in SUITES.items():
        old, new, lost, gained = edit_counts(rows, edits)
        lines.append(f"| {label} | {len(rows)*len(edits)} | {old} | {new} | {len(lost)} | {len(gained)} |")
        for status, cases_ in [("Lost", lost), ("Gained", gained)]:
            for edit in edits:
                affected = [f"{name} {h}" for name, h, e in cases_ if e == edit]
                if affected:
                    changes.append(f"* {status} on **{edit}** for {', '.join(affected)}.")
    if changes:
        lines += ["", *changes]
    lines += ["", "| Design | New profile passes all metrics at | New profile misses by metric (views) |",
              "|---|---|---|"]
    for name in names:
        cases_ = [(h, new[0]) for n, h, old, new in rows if n == name]
        clear = ", ".join(h for h, off in cases_ if not off)
        counts = Counter(k for _, off in cases_ for k in sorted(off))
        details = ", ".join(f"{score.METRICS.get(k, k)} ({v})" for k, v in counts.most_common())
        lines.append(f"| {name} | {clear or 'none'} | {details or 'none'} |")
    return lines + [""]


def directional_comparison(models, heading, directions):
    if directions is None:
        return models
    peers, baseline = models[1]
    adjusted = (score.direction_bands(baseline, peers, heading, directions)
                if heading in HEADINGS else baseline)
    return [models[1], (peers, adjusted)]


def check_regression(groups, held):
    for group, rows in groups.items():
        for name, heading, old, new in rows:
            if old[1] - new[1]:
                raise ValueError(f"{group}: {name} {heading} lost {sorted(old[1] - new[1])}")
            if new[0] - old[0]:
                raise ValueError(f"{group}: {name} {heading} added clean flags")
    if not any(old[0] - new[0] for _, _, old, new in groups[held]):
        raise ValueError("no reduction in held-out clean misses")


def interior_summary(rows):
    diagonal = [row for row in rows if row[1] in HEADINGS[1::2]]
    if not diagonal:
        return []
    misses = [sum("straight_pct" in row[i][0] for row in diagonal) for i in (2, 3)]
    lines = [f"On {len(diagonal)} diagonals the interior straightness flag changed from "
             f"{misses[0]} to {misses[1]} views.", "",
             "| Edit | Views | Old detections | New detections | Lost | Gained |",
             "|---|---|---|---|---|---|"]
    for label in ("blur 0.7 px", "contrast x0.8"):
        if label not in SUITES["Mild"]:
            raise ValueError(f"missing regression edit {label}")
        old, new, lost, gained = edit_counts(rows, [label])
        lines.append(f"| {label} | {len(rows)} | {old} | {new} | {len(lost)} | {len(gained)} |")
    return lines + [""]


def report(reference, measurements, directions=None, check=False, outline_only=False):
    profiles = PROFILES
    if directions is not None:
        profiles = ((score.VEHICLE_PROFILE, score.OUTLINE_PROFILE) if outline_only
                    else (score.OUTLINE_PROFILE, score.DIRECTION_PROFILE))

    def compare(base, heading, records):
        models = directional_comparison(base, heading, directions)
        peers, bands = models[1]
        limits = None
        if directions is not None and not outline_only:
            models = [models[1], models[1]]
            limits = score.interior_limits(peers, heading, directions)
        old, new = evaluate(records, models, limits)
        return old, new, score.interior_bands(bands, limits, records["clean"])

    pool = reference["peers"]
    full = comparison(pool)
    holdouts = {n: comparison(pool, n) for n in game.PEER_SETS["vehicle"]}
    groups = {}
    light = []
    held = "Reference headings with the design held out"
    sides = {}
    for group, name, heading, records in measurements:
        if score.check_rules(records["clean"]["rules"], False)["light"][1] is False:
            light.append(f"{name} {heading}")
        if group == "Reference headings":
            old, new, bands = compare(holdouts[name], heading, records)
            groups.setdefault(held, []).append((name, heading, old, new))
            sides[name, heading] = [
                f"{score.METRICS.get(k, k)} " +
                ("low" if k != "palette" and records["clean"]["metrics"][k] < bands[k][0] else "high")
                for k in sorted(new[0])]
            group = "Same reference headings with all six training vehicles"
        old, new, _ = compare(full, heading, records)
        groups.setdefault(group, []).append((name, heading, old, new))

    ref_hash = hashlib.sha256(json.dumps(reference, sort_keys=True).encode()).hexdigest()[:16]
    lines = ["# Vehicle validation beyond the north frames", "",
             f"Factorio {reference['game_version']}. Compared `{profiles[0]}` (old) and "
             f"`{profiles[1]}` (new) on {len(measurements)} distinct frames and "
             f"{len(measurements)*sum(map(len, SUITES.values()))} edits. "
             f"Frozen [measurements](peers.json) have SHA-256 prefix `{ref_hash}` after sorting JSON keys.",
             "", "## How to read the results", "",
             "* North frames of all six references reproduce the 16 scalar measurements within 0.00001. "
             "They are excluded from the test. The first comparison also removes the entire tested design "
             "from the reference pool. The second uses the same views with all six peers, as for a PNG.",
             "* Rotating vehicles use frame zero at 45° steps. Cargo and fluid wagons repeat after 180°. "
             "The cargo pod is static. The capsule uses direction slots for launch phases, so the eight "
             "samples are every third frame of 24, starting at zero. Views of one design are correlated. "
             "The two reference tables reuse the same observations.",
             "* A clean pass requires all 17 metrics in band. An edit counts only if it adds a failed "
             "metric or west-light check relative to that exact view under the same profile. "
             "Lost and gained compare individual cases. Both [edit suites](CALIBRATION.md) were used "
             "in calibration. The frames are held out for regression testing.",
             "* Only main layers are compared, with the same approximations as the reference extraction. "
             "Runtime effects, masks, shadow and footprint checks are excluded. Train wheels and moving doors "
             "are omitted. The artillery wagon uses sprite shifts without dynamic layer offsets, leaving "
             "a visible gap in some views. Spidertron omits procedural "
             "legs. Its torso and the detached pod test transfer outside the road and rail sample.",
             "* Mod art has no vanilla pass label. Treat its clean flags as differences to review. "
             "The hovercraft resembles the car, so visual independence is uncertain. "
             "The kit hauler's north view was reviewed earlier. Only its other directions are tested.",
             "", f"The west-light check flagged {len(light)} unedited views ({', '.join(light) or 'none'}).", ""]
    if directions is not None:
        digest = hashlib.sha256(json.dumps(directions, sort_keys=True).encode()).hexdigest()[:16]
        lines += [f"Diagonal floors use [off-compass frames](vehicle-directions.json) "
                  f"(sorted vehicles SHA-256 prefix `{digest}`). Each peer contributes the average "
                  "of the two frames 1/64 turn either side of the diagonal. The lower of the "
                  "north floor and the smallest peer average sets the straight outline floor. "
                  "The validation checks for duplicate artwork against training hashes. "
                  "Cardinal, static and launch views retain the original bands.", ""]
        if not outline_only:
            lines += ["The new interior floor uses the same interpolation only if a one-pixel "
                      "brightness step inside the body exceeds 80% of full scale. "
                      "Each edit is assessed independently. The edit suites do not test silhouette redesigns.", ""]
    if check:
        check_regression(groups, held)
    for group, rows in groups.items():
        lines += summarize(group, rows)
        if directions is not None and not outline_only:
            lines += interior_summary(rows)
        if group == held:
            lines += heading_table(rows, sides)
    return "\n".join(lines).rstrip() + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--factorio")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--directional", action="store_true", help="compare outline-only and guarded interior bands")
    modes.add_argument("--outline-only", action="store_true", help="compare vehicle-v1 with outline-only bands")
    parser.add_argument("--check", action="store_true", help="require fewer clean misses and no paired losses")
    parser.add_argument("--out", type=Path, help="Markdown report")
    parser.add_argument("--jobs", type=int, default=3, help="parallel measurement workers")
    for option in ARCHIVES:
        parser.add_argument("--" + option, type=Path, help="optional local archive")
    parser.add_argument("--hauler", type=Path, help="optional packed kit hauler")
    args = parser.parse_args(argv)
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    reference = json.loads(score.REFERENCE.read_text(encoding="utf-8"))
    _, data_dir = game.find_game(args.factorio)
    if (reference["metrics_version"] != score.METRICS_VERSION or
            reference["game_version"] != game.game_version(data_dir) or reference["enabled"] != ["base"]):
        parser.error("the frozen base reference must match the local game and metrics version")
    pool = reference["peers"]
    directions = score.direction_reference(reference["game_version"]) if args.directional or args.outline_only else None
    samples = []
    with ProcessPoolExecutor(max_workers=args.jobs) as executor:
        for group, name, heading, im in cases(args, pool, data_dir, directions):
            print(f"measuring {name} {heading}", file=sys.stderr, flush=True)
            interior = args.directional and heading in HEADINGS[1::2]
            samples.append((group, name, heading, executor.submit(measure_view, im, interior)))
    measurements = [(group, name, heading, future.result()) for group, name, heading, future in samples]
    text = report(reference, measurements, directions, args.check, args.outline_only)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    else:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        print(text)


if __name__ == "__main__":
    main()
