"""`kit.py verify SPEC --mod MOD`: one check round, one short report.

It runs the technical audit (tools/lint.py), the style scorecard (tools/score.py) and the in-game
check beside a vanilla peer (tools/ingame_shot.py), each with its output in a log, then writes
SPEC_DIR/verify/verify.md: what needs fixing first, the in-game numbers next to the peer's, the
metrics outside their band with the matching kit change from the skill's metric-fixes table, lint
errors and warnings, and the build report's warnings. The pictures to open are named in it:
ingame/pair-FACING.png (each facing beside the peer at 1:1) and score/where.png.

Before the game starts it checks the screen (tools/ingame_shot.py preflight): when the session is
locked, asleep or taken by another account, the game check is skipped with the reason and the
rest still runs.
"""

import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
FIXES = ROOT / ".claude" / "skills" / "factorio-art" / "references" / "metric-fixes.md"
PEERS = {"turret": "gun-turret", "vehicle": "car"}

# scorecard metric key -> the words metric-fixes.md uses for it in its "Off" column
FIX_WORDS = {
    "value_mean": "mean brightness", "value_p95": "p95", "value_p99": "highlights (p99)",
    "bright_pct": "bright pixels", "chroma": "chroma", "warmth": "warmth", "detail": "fine detail",
    "shape_contrast": "shape contrast", "mid_detail": "mid detail", "fine_coarse": "fine / coarse",
    "colour_grain": "colour grain", "hard_edges": "hard edges", "strong_pct": "strong colour",
    "cool_pct": "cool colour", "straight_pct": "straight lines", "outline_straight_pct": "straight outline",
    "palette": "palette distance",
}
BAD_STATUS = ("not placed", "no_power", "low_power", "no_recipe", "no_ingredients", "no_fuel", "disabled",
              "no_input_fluid")


def default_peer(spec):
    """The vanilla building to stand beside: the prototype the mod copies (same footprint and job)."""
    kind = spec.get("kind", "building")
    if kind in PEERS:
        return PEERS[kind]
    return ((spec.get("prototype") or {}).get("copy") or "assembling-machine/assembling-machine-2").split("/")[-1]


def fix_rows(path=FIXES):
    """[(off, change)] from the metric-fixes table."""
    if not Path(path).exists():
        return []
    rows = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 2 and line.startswith("|") and cells[0] not in ("Off", "---") and set(cells[0]) != {"-"}:
            rows.append((cells[0], cells[1]))
    return rows


def fixes_for(key, direction, rows):
    """The changes whose 'Off' names this metric and direction (low or high)."""
    words = FIX_WORDS.get(key)
    if not words:
        return []
    return [change for off, change in rows
            if words in off.lower() and re.search(rf"\b{direction}\b", off.lower())]


def off_metrics(card):
    """[(key, label, value, lo, hi, direction)] for the metrics outside their band."""
    sys.path.insert(0, str(TOOLS))
    from score import METRICS                          # noqa: E402 (label of each metric key)
    out = []
    for key in card.get("off", []):
        label = METRICS.get(key, key)
        band = (card.get("bands") or {}).get(label)
        value = (card.get("metrics") or {}).get(key)
        if key == "palette" or band is None or value is None:
            continue
        lo, hi = band[0], band[1]
        out.append((key, label, value, lo, hi, "low" if value < lo else "high"))
    if card.get("palette_ok") is False:
        band = card.get("palette_band") or [0, 0]
        out.append(("palette", "palette distance", card.get("palette_distance"), band[0], band[1], "high"))
    return out


def _f(v, fmt="{:.2f}"):
    return "-" if v is None else fmt.format(v)


def game_section(measures, peer, pairs):
    """Lines for the in-game table: the peer, then each facing of the subject with its difference."""
    rows = measures.get("rows", [])
    ref = next((r for r in rows if r["role"] == "compare" and r.get("v_mean") is not None), None)
    lines = ["| Entity | Facing | Status | Mean / p95 / p99 | Chroma | Fine detail | Shadow | Reach |",
             "|---|---|---|---|---|---|---|---|"]
    problems = []
    for r in [x for x in rows if x["role"] == "compare"] + [x for x in rows if x["role"] == "subject"]:
        light, chroma, detail = (f"{_f(r.get('v_mean'))} / {_f(r.get('v_p95'))} / {_f(r.get('v_p99'))}",
                                 _f(r.get("chroma"), "{:.1f}"), _f(r.get("detail"), "{:.3f}"))
        if r["role"] == "subject" and ref and r.get("v_mean") is not None:
            light += (f" ({r['v_mean'] - ref['v_mean']:+.2f} / {r['v_p95'] - ref['v_p95']:+.2f} / "
                      f"{r['v_p99'] - ref['v_p99']:+.2f})")
            chroma += f" ({r['chroma'] - ref['chroma']:+.1f})"
            if r.get("detail") and ref.get("detail"):
                detail += f" ({r['detail'] / ref['detail']:.2f}x)"
        name = r["name"] if r["role"] == "compare" else f"**{r['name']}**"
        lines.append(f"| {name} | {r['direction']} | {r['status']} | {light} | {chroma} | {detail} | "
                     f"{_f(r.get('shadow'))} | {_f(r.get('reach'), '{:+.2f}')} |")
        if r["role"] == "subject" and r["status"] in BAD_STATUS:
            problems.append(f"in game, {r['name']} ({r['direction']}) is `{r['status']}`: pass --recipe or "
                            f"--setup so it works")
        if (r["role"] == "subject" and ref and r.get("shadow") is not None and ref.get("shadow") is not None
                and abs(r["shadow"] - ref["shadow"]) > 0.03):
            problems.append(f"in game, the shadow of {r['name']} ({r['direction']}) darkens the ground to "
                            f"{r['shadow']:.2f}, {ref['name']}'s to {ref['shadow']:.2f}")
    if not any(r["role"] == "subject" and r.get("placed") for r in rows):
        problems.append("in game, your entity was not placed")
    errs = measures.get("errors")
    for e in (errs if isinstance(errs, list) else []):
        problems.append(f"in game: {e}")
    moving = measures.get("moving")
    lines += ["", f"Animation: {measures.get('frames', 0)} frames, "
                  f"{(moving or 0):.1%} of pixels change over the loop."]
    if pairs:
        lines.append("At 1:1: " + ", ".join(f"`{p}`" for p in pairs))
    return lines, problems


def _facing_order(path):
    """pair-north before pair-east..., the facings sheet last."""
    stem = Path(path).stem
    ways = ("north", "east", "south", "west")
    return (stem.startswith("facings"), next((i for i, w in enumerate(ways) if stem.endswith(w)), 9), stem)


def score_section(card, rows):
    lines, problems = [], []
    failed = card.get("rules_failed") or []
    lines.append(f"{len(card.get('rules', {})) - len(failed)}/{len(card.get('rules', {}))} rules, "
                 f"{card.get('in_band', '?')}/{card.get('of', '?')} metrics in band.")
    for rule in failed:
        r = (card.get("rules") or {}).get(rule, {})
        problems.append(f"style rule `{rule}` fails: {r.get('value')} (target {r.get('target')})")
    off = off_metrics(card)
    if off:
        lines += ["", "| Off | Measured | Band | Kit change (metric-fixes.md) |", "|---|---|---|---|"]
        for key, label, value, lo, hi, d in off:
            change = " Or: ".join(fixes_for(key, d, rows)) or "see scorecard.md"
            lines.append(f"| {label} {d} | {value:.3g} | {lo:.3g} to {hi:.3g} | {change} |")
    return lines, problems


def lint_section(lint):
    counts = lint.get("counts", {})
    lines = [f"{counts.get('error', 0)} errors, {counts.get('warning', 0)} warnings, "
             f"{counts.get('info', 0)} notes."]
    problems = []
    for i in [x for x in lint.get("issues", []) if x.get("severity") in ("error", "warning")][:8]:
        text = f"{i['severity']} `{i.get('rule')}` {i.get('entity') or ''}: {i.get('message', '')}"
        lines.append(f"- {text[:300]}")
        if i["severity"] == "error":
            problems.append(f"lint {text[:160]}")
    return lines, problems


def build_section(report):
    issues = [i for i in (report or {}).get("issues", []) if i.get("level") in ("error", "warning")]
    if not issues:
        return ["No warnings."]
    seen, lines = set(), []
    for i in issues:
        key = (i["level"], i.get("part"), i["message"])
        if key not in seen:
            seen.add(key)
            lines.append(f"- {i['level']} {i.get('part') or '-'}: {i['message']}")
    return lines


def write_report(path, name, peer, sections, problems, logs, look=(), off=0):
    """verify.md: what to fix first and the pictures to open, then each section."""
    lines = [f"# Verify: {name}", ""]
    if problems:
        lines += [f"**{len(problems)} to fix:**", ""] + [f"1. {p}" for p in problems]
    else:
        lines.append("**Nothing blocking.**")
    if off:
        lines += ["", f"{off} metric{'s' if off > 1 else ''} outside {'their bands' if off > 1 else 'its band'}: "
                      "see Style score."]
    if look:
        lines += ["", "Look at: " + ", ".join(f"`{p}`" for p in look)]
    for title, body in sections:
        lines += ["", f"## {title}", ""] + body
    lines += ["", "Logs: " + ", ".join(f"`{p}`" for p in logs)]
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _run(cmd, log):
    with open(log, "w", encoding="utf-8", errors="replace") as f:
        r = subprocess.run([str(c) for c in cmd], stdout=f, stderr=subprocess.STDOUT, cwd=ROOT,
                           text=True, encoding="utf-8", errors="replace")
    return r.returncode


def _tail(log, n=12):
    lines = Path(log).read_text(encoding="utf-8", errors="replace").splitlines()
    return "\n".join("    " + x for x in lines[-n:])


def _json(path, since=None):
    """The file's JSON, or None when it is missing, unreadable or older than `since` (a time.time())."""
    try:
        if since is not None and Path(path).stat().st_mtime < since - 1:
            return None                                 # left over from an earlier run
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def verify(spec_path, spec, mod, *, report=None, peer=None, setup=None, recipe=None, all_directions=False,
           game=True, python=sys.executable, concept=None):
    """Run lint, score and the in-game check; write verify.md. Returns (path, number of problems).
    concept: {lines, picture} from comparing the final sprite with the spec's concept image."""
    spec_path, mod = Path(spec_path).resolve(), Path(mod).resolve()
    setup = Path(setup).resolve() if setup else None
    spec_dir = spec_path.parent
    out = spec_dir / "verify"
    out.mkdir(parents=True, exist_ok=True)
    name = spec.get("name", Path(spec_path).stem)
    peer = peer or default_peer(spec)
    sections, problems, logs, look, off = [], [], [], [], 0

    log = out / "lint.log"
    logs.append(log.relative_to(spec_dir).as_posix())
    start = time.time()
    code = _run([python, TOOLS / "lint.py", mod, "--out", out / "lint"], log)
    lint = _json(out / "lint" / "lint.json", start)
    print(f"lint: exit {code}" + (f"\n{_tail(log)}" if lint is None else ""))
    if lint is None:
        problems.append(f"lint did not run (exit {code}): see {log.name}")
    else:
        body, p = lint_section(lint)
        sections.append(("Lint", body))
        problems += p

    log = out / "score.log"
    logs.append(log.relative_to(spec_dir).as_posix())
    start = time.time()
    code = _run([python, TOOLS / "score.py", spec_path, "--mod", mod], log)
    card = _json(spec_dir / "score" / "scorecard.json", start)
    print(f"score: exit {code}" + (f"\n{_tail(log)}" if card is None else ""))
    if card is None:
        problems.append(f"score did not run (exit {code}): see {log.name}")
    else:
        body, p = score_section(card, fix_rows())
        sections.append(("Style score", body + ["", "Overlay: `score/where.png`"]))
        problems += p
        off = len(off_metrics(card))

    game_title = f"In game beside {peer}"
    if not game:
        sections.insert(0, (game_title, ["Skipped (--no-game)."]))
    else:
        sys.path.insert(0, str(TOOLS))
        from ingame_shot import preflight                  # noqa: E402
        blocked = preflight()
        if blocked:
            sections.insert(0, (game_title, ["Skipped: " + "; ".join(blocked) + "."]))
            problems += [f"the game check did not run: {b}" for b in blocked]
            print("game: skipped: " + "; ".join(blocked))
        else:
            log = out / "game.log"
            logs.append(log.relative_to(spec_dir).as_posix())
            cmd = [python, TOOLS / "ingame_shot.py", mod, "--compare", peer, "--out", spec_dir / "ingame",
                   "--no-preflight"]
            if all_directions:
                cmd.append("--all-directions")
            if setup:
                cmd += ["--setup", setup]
            if recipe:
                cmd += ["--recipe", recipe]
            print(f"game: beside {peer}, about a minute...", flush=True)
            start = time.time()
            code = _run(cmd, log)
            measures = _json(spec_dir / "ingame" / "measures.json", start)
            if measures is None:
                print(f"game: exit {code}\n{_tail(log)}")
                sections.insert(0, (game_title, [f"Failed (exit {code}): see `{log.name}`."]))
                problems.append(f"the game check failed (exit {code}): see {log.name}")
            else:
                pairs = sorted((p.relative_to(spec_dir).as_posix() for p in (spec_dir / "ingame").glob("*.png")
                                if p.name.startswith(("pair-", "facings")) and p.stat().st_mtime >= start - 1),
                               key=_facing_order)
                look = pairs[:1] + [p for p in pairs if Path(p).name.startswith("facings")]
                body, p = game_section(measures, peer, pairs)
                sections.insert(0, (game_title, body))
                problems = p + problems
                print(f"game: exit {code}")

    sections.append(("Build report", build_section(_json(report) if report else None)))
    if concept:
        sections.insert(1, ("Beside the concept", concept["lines"] + ["", f"Picture: `{concept['picture']}`"]))
        look.append(concept["picture"])
    if card is not None:
        look.append("score/where.png")
    path = write_report(out / "verify.md", name, peer, sections, problems, logs, look, off)
    return path, len(problems)
