#!/usr/bin/env python3
"""How far can the style audit (tools/score.py) be trusted? Test it on vanilla itself.

    python tools/calibrate.py                       # Nauvis base game, all families
    python tools/calibrate.py --out calibration.md  # write the report
    python tools/calibrate.py --out docs/CALIBRATION.md --export docs/peers.json
    python tools/calibrate.py --vehicles-only --check

Two tests, both on the vanilla peers read from your game install:

  1. Leave one out: each vanilla entity is audited against the other peers of its family. A good
     audit passes vanilla: few metrics off, every rule passed.
  2. Off-style edits: each vanilla sprite is edited the way renders typically go wrong (too dark,
     washed out, blurred, over-sharpened, noisy, mirrored light...) and audited against the peers
     without it. A good audit flags the edits.

The report lists both, per metric and per edit, so you can see which properties the audit can
and cannot tell apart. The optional export contains measurements only, for standalone PNG audits.
"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter, ImageOps

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gamedata  # noqa: E402
import score  # noqa: E402


def _rgb(fn):
    """Apply an RGB edit and keep the alpha."""
    def g(im):
        out = fn(im.convert("RGB")).convert("RGBA")
        out.putalpha(im.getchannel("A"))
        return out
    return g


def _noise(im):
    a = np.asarray(im, dtype=np.float32)
    return Image.fromarray(np.clip(a + np.random.default_rng(0).normal(0, 10, a.shape), 0, 255).astype(np.uint8))


def _tint(im):
    return Image.merge("RGB", [c.point(lambda v, k=k: int(min(255, v * k)))
                               for c, k in zip(im.split(), (0.85, 0.95, 1.2))])


EDITS = {
    "too dark (gamma 1.5)": _rgb(lambda im: im.point(lambda v: int(255 * (v / 255) ** 1.5))),
    "too bright (gamma 0.65)": _rgb(lambda im: im.point(lambda v: int(255 * (v / 255) ** 0.65))),
    "low contrast (x0.6)": _rgb(lambda im: ImageEnhance.Contrast(im).enhance(0.6)),
    "desaturated (x0.35)": _rgb(lambda im: ImageEnhance.Color(im).enhance(0.35)),
    "oversaturated (x2.2)": _rgb(lambda im: ImageEnhance.Color(im).enhance(2.2)),
    "cool tint": _rgb(_tint),
    "blurred (1.2 px)": _rgb(lambda im: im.filter(ImageFilter.GaussianBlur(1.2))),
    "over-sharpened": _rgb(lambda im: im.filter(ImageFilter.UnsharpMask(2, 250, 0))),
    "painterly (median 5 px)": _rgb(lambda im: im.filter(ImageFilter.MedianFilter(5))),
    "noisy (sigma 10)": _rgb(_noise),
    "posterized (16 colours)": _rgb(lambda im: im.quantize(16).convert("RGB")),
    "mirrored (light from the east)": ImageOps.mirror,
}

# Lower intensities are additional probes, kept separate from the original 12.
MILD_EDITS = {
    "brightness x0.8": _rgb(lambda im: ImageEnhance.Brightness(im).enhance(0.8)),
    "brightness x1.2": _rgb(lambda im: ImageEnhance.Brightness(im).enhance(1.2)),
    "contrast x0.8": _rgb(lambda im: ImageEnhance.Contrast(im).enhance(0.8)),
    "colour x0.65": _rgb(lambda im: ImageEnhance.Color(im).enhance(0.65)),
    "colour x1.5": _rgb(lambda im: ImageEnhance.Color(im).enhance(1.5)),
    "blur 0.7 px": _rgb(lambda im: im.filter(ImageFilter.GaussianBlur(0.7))),
    "sharpen 1 px, 100%": _rgb(lambda im: im.filter(ImageFilter.UnsharpMask(1, 100, 0))),
    "32 colours": _rgb(lambda im: im.quantize(32).convert("RGB")),
}


class Fold:
    """Fit once without the subject. Compare edits against the same unedited frame."""

    def __init__(self, name, peers, pool, profile):
        self.others = {n: p for n, p in peers.items() if n != name}
        self.bands = score.make_bands(self.others, pool, exclude=(name,), profile=profile)
        self.off = score.off_metrics(peers[name], self.bands, self.others)
        checks = score.check_rules(peers[name]["rules"], True)
        self.failed = [k for k, (_, ok) in checks.items() if ok is False]

    def new_flags(self, rec):
        off = score.off_metrics(rec, self.bands, self.others)
        if score.check_rules(rec["rules"], False)["light"][1] is False:
            off.append("light")
        return [k for k in off if k not in self.off and k not in self.failed]


def edit_table(lines, sprites, edits, folds, previous=None):
    """Compare the very same edited bytes. A gain on one entity cannot hide a loss on another."""
    if previous:
        lines += ["| Edit | Previous | Current | Two or more now | Lost | Gained | Most frequent new flags |",
                  "|---|---|---|---|---|---|---|"]
    else:
        lines += ["| Edit | At least one new flag | Two or more | Most frequent new flags |",
                  "|---|---|---|---|"]
    lost = []
    before = after = two_before = two_after = 0
    for label, fn in edits.items():
        old_hits, hits = set(), set()
        by = Counter()
        two = 0
        for n, s in sprites.items():
            im, origin = s["main"]
            rec = score.measure({**s, "main": (fn(im), origin), "shadow": None})
            flags = folds[n].new_flags(rec)
            if flags:
                hits.add(n)
            two += len(flags) >= 2
            by.update(flags)
            if previous:
                old = previous[n].new_flags(rec)
                if old:
                    old_hits.add(n)
                two_before += len(old) >= 2
        count = len(sprites)
        row = [label, f"{len(hits)}/{count}", f"{two}/{count}"]
        if previous:
            row.insert(1, f"{len(old_hits)}/{count}")
            row.extend([", ".join(sorted(old_hits - hits)), ", ".join(sorted(hits - old_hits))])
            lost.extend(f"{n} ({label})" for n in sorted(old_hits - hits))
        before += len(old_hits)
        after += len(hits)
        two_after += two
        row.append(", ".join(f"{score.METRICS.get(k, k)} ({v})" for k, v in by.most_common(4)))
        lines.append("| " + " | ".join(row) + " |")
    total = len(edits) * len(sprites)
    if previous:
        lines += ["", f"At least one new flag rose from {before}/{total} to {after}/{total}. "
                  f"Two or more changed from {two_before}/{total} to {two_after}/{total}. "
                  f"Previously detected cases lost: {len(lost)}."]
    lines.append("")
    return lost


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--enable", action="append", help="built-in mod to enable, e.g. space-age")
    ap.add_argument("--factorio", help="factorio executable")
    ap.add_argument("--out", help="write the Markdown report here (default: print it)")
    ap.add_argument("--export", help="write the numeric peer reference for PNG audits")
    ap.add_argument("--vehicles-only", action="store_true", help="skip stationary edit tests, keep the full pool")
    ap.add_argument("--check", action="store_true",
                    help="fail if vehicle false alarms do not improve or any prior edit detection is lost")
    a = ap.parse_args(argv)

    names = [n for f in gamedata.PEER_SETS for n in gamedata.PEER_SETS[f]]
    pool = score.peer_records(names, a.enable, a.factorio)
    data = gamedata.dump((), a.enable, a.factorio)
    _, data_dir = gamedata.find_game(a.factorio)
    files = gamedata.Files(data_dir)
    version = gamedata.game_version(data_dir)
    if a.export:
        reference = {"game_version": version, "metrics_version": score.METRICS_VERSION,
                     "enabled": a.enable or ["base"], "peers": pool}
        Path(a.export).write_text(json.dumps(reference, indent=2, allow_nan=False) + "\n", encoding="utf-8")

    lines = ["# Calibration of the style audit", "",
             f"Factorio {version} ({', '.join(a.enable or ['base'])}). Generated by `tools/calibrate.py`.",
             "", "Each test holds one entity out of the comparison group and the spread calculation. "
             f"The original bands extend the group range by {score.SPREAD} times the pooled "
             "interquartile range divided by 1.349. Palette distance uses the group alone. "
             "The [vehicle adjustments](WORKFLOW.md#reading-the-bands) apply only to the default "
             "vehicle group. Stationary bands are unchanged.",
             "", "The same peers and edit tests informed these choices. This is a regression comparison "
             "on a small sample, not an independent estimate of accuracy.", ""]
    regressions = []
    for fam in dict.fromkeys(score.FAMILY.values()):
        vehicle = fam == score.FAMILY["vehicle"]
        if a.vehicles_only and not vehicle:
            continue
        peers = {n: pool[n] for f in fam for n in gamedata.PEER_SETS[f]}
        profile = score.VEHICLE_PROFILE if vehicle else score.STANDARD_PROFILE
        folds = {n: Fold(n, peers, pool, profile) for n in peers}
        previous = None
        lines += [f"## {' and '.join(fam)} ({len(peers)} peers)", "", "### Vanilla against the other peers", ""]
        if vehicle:
            previous = {n: Fold(n, peers, pool, score.STANDARD_PROFILE) for n in peers}
            lines += ["Four of the six vehicles are rail vehicles. Holding out one sprite leaves just "
                      "five to establish each range. The two columns use the same held-out entities.", "",
                      "| Entity | Previously off | Now off | Rules failed |", "|---|---|---|---|"]
        else:
            lines += ["| Entity | Metrics off | Which | Rules failed |", "|---|---|---|---|"]
        for n, fold in folds.items():
            prior = (", ".join(previous[n].off) or "none") if previous else str(len(fold.off))
            lines.append(f"| {n} | {prior} | {', '.join(fold.off) or 'none'} | {', '.join(fold.failed) or 'none'} |")
        clean = sum(not f.off for f in folds.values())
        count = sum(len(f.off) for f in folds.values())
        if previous:
            old_clean = sum(not f.off for f in previous.values())
            old_count = sum(len(f.off) for f in previous.values())
            if clean <= old_clean or count >= old_count:
                regressions.append("vehicle false alarms did not improve")
            lines += ["", f"All metrics in band for {old_clean}/{len(peers)} before and {clean}/{len(peers)} now. "
                      f"Individual misses changed from {old_count} to {count}."]
        else:
            lines += ["", f"All metrics in band for {clean}/{len(peers)}. Individual misses total {count}."]
        fa = Counter(k for f in folds.values() for k in f.off)
        lines += ["", "False alarms by metric include "
                  + (", ".join(f"{score.METRICS.get(k, k)} ({v})" for k, v in fa.most_common()) or "none") + ".", "",
                  "### Off-style edits of vanilla", "",
                  "Only the main frame changes. Tests count newly failing metrics and the west-light "
                  "check, excluding any flags already present on the original. Counts in parentheses "
                  "are entities. Multiple metrics can respond to one change.", ""]
        print(f"editing {len(peers)} {' and '.join(fam)} sprites...", file=sys.stderr)
        sprites = {n: gamedata.entity_sprites(data, n, files) for n in peers}
        regressions += edit_table(lines, sprites, EDITS, folds, previous)
        if vehicle:
            lines += ["### Additional mild vehicle edits", "",
                      "These eight probes are reported separately from the original twelve.", ""]
            regressions += edit_table(lines, sprites, MILD_EDITS, folds, previous)
    text = "\n".join(lines) + "\n"
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
        print(f"wrote {a.out}", file=sys.stderr)
    else:
        print(text)
    if a.check and regressions:
        sys.exit("Calibration regression: " + ", ".join(regressions))


if __name__ == "__main__":
    main()
