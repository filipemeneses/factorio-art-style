"""Blender entry point for creatures. Normally run through tools/creature_kit.py.

    blender -b --factory-startup --python blender/creature_build.py -- SPEC.json --out DIR
            [--only run,feed,death,egg,icons] [--quick] [--blend FILE]

Writes DIR/creature.json (clip lengths, stride, where the pole's surface is while feeding) and
one render folder per clip (DIR/run, DIR/feed, ...) in factorio_rig's layout, which
tools/spritesheet.py packs. Exit code 2 on errors.
"""
import argparse
import json
import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from fakit import creature  # noqa: E402


def main(argv):
    ap = argparse.ArgumentParser(prog="creature_build")
    ap.add_argument("spec")
    ap.add_argument("--out", required=True)
    ap.add_argument("--only", default=",".join(creature.TARGETS))
    ap.add_argument("--quick", action="store_true", help="4 directions, few samples, for a first look")
    ap.add_argument("--blend", help="also save the scene here")
    a = ap.parse_args(argv)
    with open(a.spec, encoding="utf-8") as f:
        spec = json.load(f)
    only = [t.strip() for t in a.only.split(",") if t.strip()]
    bad = [t for t in only if t not in creature.TARGETS]
    if bad:
        print(f"[creature] unknown target(s) {bad} (have {', '.join(creature.TARGETS)})", flush=True)
        return 2
    try:
        creature.build(spec, os.path.abspath(a.out), only=only, quick=a.quick,
                       blend=os.path.abspath(a.blend) if a.blend else None)
    except Exception:
        traceback.print_exc()
        return 2
    return 0


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    code = main(argv)
    sys.stdout.flush()
    os._exit(code)
