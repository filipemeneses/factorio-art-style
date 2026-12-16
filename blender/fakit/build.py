"""Blender entry point for the spec compiler. Normally run through tools/kit.py.

    blender -b --factory-startup --python blender/fakit/build.py -- SPEC.json --blend OUT.blend
            [--config OUT.render.json] [--report OUT.report.json] [--blockout]

SPEC.json is the spec as JSON (tools/kit.py converts YAML). Exit code 2 on spec errors, 3 when
validation finds errors (the .blend is still saved so you can look at it).
"""
import argparse
import json
import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import bpy  # noqa: E402

import factorio_rig as fr  # noqa: E402
from fakit import compiler  # noqa: E402


def main(argv):
    ap = argparse.ArgumentParser(prog="fakit build")
    ap.add_argument("spec")
    ap.add_argument("--blend", required=True)
    ap.add_argument("--config")
    ap.add_argument("--report")
    ap.add_argument("--blockout", action="store_true", help="grey clay materials, no bevels")
    a = ap.parse_args(argv)
    with open(a.spec, encoding="utf-8") as f:
        spec = json.load(f)
    try:
        configs, report = compiler.compile_spec(spec, fr, blockout=a.blockout)
    except compiler.SpecError as e:
        print(f"[fakit] SPEC ERROR: {e}", flush=True)
        return 2
    except Exception:
        traceback.print_exc()
        return 2
    os.makedirs(os.path.dirname(os.path.abspath(a.blend)), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(a.blend), compress=True)
    if a.config:
        # NAME.render.json for the main config, NAME-pedestal.render.json etc. for the others
        stem = a.config[:-len(".render.json")] if a.config.endswith(".render.json") else a.config
        for suffix, cfg in configs.items():
            with open(f"{stem}{suffix}.render.json", "w", encoding="utf-8") as f:
                json.dump(cfg, f, indent=2)
    if a.report:
        with open(a.report, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
    errs = [i for i in report["issues"] if i["level"] == "error"]
    for i in report["issues"]:
        print(f"[fakit] {i['level'].upper()}: {i['part'] or '-'}: {i['message']}", flush=True)
    print(f"[fakit] built {report['parts']} parts / {report['objects']} objects, canvas {report['canvas']}, "
          f"{len(errs)} error(s)", flush=True)
    return 3 if errs else 0


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    code = main(argv)
    sys.stdout.flush()
    os._exit(code)
