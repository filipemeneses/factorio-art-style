"""Blender entry point for raw resources. Normally run through tools/resource_kit.py.

    blender -b --factory-startup --python blender/resource_build.py -- SPEC.json --out DIR
            [--only sheet,icons,plate,molten,particles] [--quick]

Writes DIR/sheet.png (8 x 8 resource frames, supersampled), DIR/icon-ore-N.png,
DIR/icon-plate.png, DIR/icon-molten.png and DIR/particle-N.png. Exit code 2 on errors.
"""
import argparse
import json
import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from fakit import resource  # noqa: E402


def main(argv):
    ap = argparse.ArgumentParser(prog="resource_build")
    ap.add_argument("spec")
    ap.add_argument("--out", required=True)
    ap.add_argument("--only", default=",".join(resource.TARGETS))
    ap.add_argument("--quick", action="store_true", help="few samples, for a first look")
    a = ap.parse_args(argv)
    with open(a.spec, encoding="utf-8") as f:
        spec = json.load(f)
    os.makedirs(a.out, exist_ok=True)
    for name in [t.strip() for t in a.only.split(",") if t.strip()]:
        if name not in resource.TARGETS:
            print(f"[resource] unknown target '{name}' (have {', '.join(resource.TARGETS)})", flush=True)
            return 2
        if name in ("molten",) and "molten" not in spec or name == "plate" and "plate" not in spec:
            continue
        try:
            resource.TARGETS[name](spec, os.path.abspath(a.out), quick=a.quick)
        except Exception:
            traceback.print_exc()
            return 2
    return 0


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    code = main(argv)
    sys.stdout.flush()
    os._exit(code)
