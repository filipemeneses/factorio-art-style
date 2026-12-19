"""Smoke test for the Factorio Art add-on: build the zip, install it in a throwaway Blender
profile, model a few primitives through the add-on's operators, preview, render, then pack the
result and write its mod with tools/kit.py, and audit it with tools/score.py.

    python blender/addon/smoke_test.py [--kind building|turret|vehicle|all] [--out DIR]
                                       [--subprocess] [--full] [--no-audit] [--blender PATH]

Draft quality and 8 directions unless --full. --subprocess renders through the background
Blender the panel uses instead of in the test's own Blender. The audit needs Factorio (score.py
reads the mod through the game's data dump); without it, it is skipped with a note. Your Blender
preferences and add-ons are not touched: BLENDER_USER_RESOURCES points to a temporary folder.
"""
import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
KINDS = ("building", "turret", "vehicle")
TILES = {"building": (2, 2), "turret": (2, 2), "vehicle": (2, 3)}


# ---------------------------------------------------------------------------------------------
# Inside Blender
# ---------------------------------------------------------------------------------------------
def in_blender(argv):
    import importlib

    import bmesh
    import bpy

    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--kind", default="building")
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--subprocess", action="store_true")
    a = ap.parse_args(argv)

    assert bpy.ops.extensions.package_install_files(filepath=a.zip, repo="user_default",
                                                    enable_on_install=True) == {"FINISHED"}
    assert hasattr(bpy.types.Scene, "factorio_art"), "the add-on did not register"
    pkg = next(m for m in sys.modules if m.startswith("bl_ext.") and m.endswith(".factorio_art"))
    entity = importlib.import_module(pkg + ".entity")
    jobs = importlib.import_module(pkg + ".jobs")
    print(f"[smoke] installed {pkg}, rig {importlib.import_module(pkg + '.deps').RIG_SCRIPT}")

    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    importlib.import_module(pkg + ".deps").fr.save_blend(str(out / f"smoke-{a.kind}.blend"))   # so //factorio/ resolves
    scene = bpy.context.scene
    bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"
    s = scene.factorio_art
    s.entity_name = f"fa-addon-{a.kind}"
    s.kind = a.kind
    s.tiles_w, s.tiles_d = TILES[a.kind]
    if not a.full:
        s.draft = True
        if s.directions > 1:
            s.directions = 8
    assert bpy.ops.factorio_art.setup_rig() == {"FINISHED"}
    assert bpy.context.view_layer.active_layer_collection.name == "Static", "new objects should land in Static"

    def add(prim, name, loc, scale=(1, 1, 1), rot=(0, 0, 0), **kw):
        getattr(bpy.ops.mesh, f"primitive_{prim}_add")(location=loc, rotation=rot, **kw)
        o = bpy.context.active_object
        o.name = name
        o.scale = scale
        if prim in ("cube", "cylinder"):
            b = o.modifiers.new("Bevel", "BEVEL")
            b.width, b.segments = 0.025, 2
        return o

    def select(objs):
        for o in bpy.context.view_layer.objects:
            o.select_set(False)
        for o in objs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = objs[0]

    def role(objs, r):
        select(objs)
        assert bpy.ops.factorio_art.assign_role(role=r) == {"FINISHED"}

    def paint(objs, m):
        select(objs)
        assert bpy.ops.factorio_art.assign_material(material=m) == {"FINISHED"}

    def spinner(name, loc, radius, blades, loop_frames):
        hub = add("cylinder", name, loc, radius=radius * 0.35, depth=0.08)
        parts = [hub]
        for i in range(blades):
            ang = 2 * math.pi * i / blades
            b = add("cube", f"{name} blade {i}", (loc[0] + math.cos(ang) * radius * 0.6,
                                                  loc[1] + math.sin(ang) * radius * 0.6, loc[2]),
                    scale=(radius * 0.8, 0.08, 0.02), rot=(0, 0, ang), size=1.0)
            b.parent = hub
            b.matrix_parent_inverse = hub.matrix_world.inverted()
            parts.append(b)
        hub.rotation_euler.z = 0.0
        hub.keyframe_insert("rotation_euler", index=2, frame=1)
        hub.rotation_euler.z = 2 * math.pi / blades            # one blade spacing per loop
        hub.keyframe_insert("rotation_euler", index=2, frame=loop_frames + 1)
        return hub, parts

    if a.kind == "building":
        scene.frame_start, scene.frame_end = 1, 8
        body = add("cube", "body", (0, 0, 0.4), scale=(1, 1, 0.47), size=1.7)
        roof = add("cube", "roof", (0.2, 0.2, 0.86), scale=(1.0, 0.8, 0.12), size=1.0)
        lamp = add("uv_sphere", "lamp", (0.6, -0.86, 0.62), radius=0.07)
        panel = add("cube", "tint panel", (-0.35, -0.86, 0.35), scale=(0.6, 0.03, 0.3), size=1.0)
        chimney = add("cylinder", "chimney", (0.55, 0.45, 1.2), radius=0.16, depth=0.8)
        hub, fan = spinner("fan", (-0.47, -0.5, 0.84), 0.28, 4, 8)
        # a loose object, outside the role collections: the check must flag it, the fix collect it
        for c in list(chimney.users_collection):
            c.objects.unlink(chimney)
        scene.collection.objects.link(chimney)
        loose = [m for lv, m, _ in entity.check(scene, s) if "not rendered" in m]
        assert loose, "the loose chimney was not reported"
        assert bpy.ops.factorio_art.assign_role(role="Static", loose=True) == {"FINISHED"}
        role([hub], "Moving")
        paint([body], "FA_Paint_Blue")
        paint([roof], "FA_Steel_Bare")
        paint([lamp], "FA_Lamp_Green")
        paint([panel], "FA_Mask")
        paint([chimney], "FA_Iron_Rusty")
        paint(fan, "FA_Brass")
        # Edit Mode: the body's top faces become concrete
        select([body])
        bpy.ops.object.mode_set(mode="EDIT")
        bm = bmesh.from_edit_mesh(body.data)
        for f in bm.faces:
            f.select = f.normal.z > 0.9
        bmesh.update_edit_mesh(body.data)
        assert bpy.ops.factorio_art.assign_material(material="FA_Concrete") == {"FINISHED"}
        bpy.ops.object.mode_set(mode="OBJECT")
        assert [m.name for m in body.data.materials] == ["FA_Paint_Blue", "FA_Concrete"]
        s.frozen = True             # and the Space Age frozen patch (blender/frost.py)
        s.remnants = True           # and the corpse it leaves (blender/wreck.py)
    elif a.kind == "turret":
        ped = add("cylinder", "pedestal", (0, 0, 0.2), radius=0.75, depth=0.4)
        head = add("cylinder", "head", (0, 0, 0.62), radius=0.5, depth=0.44)
        band = add("cylinder", "band", (0, 0, 0.62), radius=0.52, depth=0.1)
        barrel = add("cylinder", "barrel", (0.15, 0.55, 0.66), radius=0.06, depth=0.8, rot=(math.pi / 2, 0, 0))
        lamp = add("uv_sphere", "lamp", (-0.2, -0.3, 0.86), radius=0.06)
        role([ped], "Base")
        paint([ped], "FA_Steel_Dark")
        paint([head], "FA_Steel_Bare")
        paint([band], "FA_Mask")
        paint([barrel], "FA_Steel_Dark")
        paint([lamp], "FA_Lamp_Red")
    else:
        body = add("cube", "body", (0, 0, 0.55), scale=(1.5, 2.6, 0.5), size=1.0)
        cab = add("cube", "cab", (0, 0.7, 1.05), scale=(1.3, 0.8, 0.5), size=1.0)
        stripe = add("cube", "stripe", (0, -0.2, 0.81), scale=(1.52, 0.5, 0.04), size=1.0)
        wheels = [add("cylinder", f"wheel {i}", (x, y, 0.3), radius=0.3, depth=0.2, rot=(0, math.pi / 2, 0))
                  for i, (x, y) in enumerate([(-0.8, 0.9), (0.8, 0.9), (-0.8, -0.9), (0.8, -0.9)])]
        lamps = [add("uv_sphere", f"tail lamp {i}", (x, -1.31, 0.6), radius=0.06) for i, x in enumerate((-0.5, 0.5))]
        paint([body], "FA_Iron_Rusty")
        paint([cab], "FA_Paint_Cream")
        paint([stripe], "FA_Mask")
        paint(wheels, "FA_Rubber")
        paint(lamps, "FA_Lamp_Red")

    if s.directions > 1:
        # objects added straight into Static don't hang from FA_Pivot yet: the check says so and
        # offers the fix, as the panel does
        fixes = {fix[0] for lv, m, fix in entity.check(scene, s) if lv == "error" and fix}
        assert fixes == {"factorio_art.fix_parenting"}, fixes
        assert bpy.ops.factorio_art.fix_parenting() == {"FINISHED"}
    issues = entity.check(scene, s)
    for lv, m, _ in issues:
        print(f"[smoke] check {lv}: {m}")
    assert not [m for lv, m, _ in issues if lv == "error"], "the scene has errors"

    assert bpy.ops.factorio_art.preview() == {"FINISHED"}
    paths = entity.Paths(s)
    assert os.path.exists(paths.look_png), "no preview image"

    if a.subprocess:
        p, cfgs = entity.prepare_render(scene, s)
        steps, total = entity.background_steps(p, cfgs)
        job = jobs.start(steps, total, p.entity)
        job._thread.join()
        assert not job.error, job.error
        assert job.done == job.total, f"progress {job.done}/{job.total}"
        print(f"[smoke] background render: {job.done}/{job.total} renders")
    else:
        assert bpy.ops.factorio_art.render() == {"FINISHED"}
    cfgs = json.load(open(paths.report, encoding="utf-8"))["configs"]
    for suffix in cfgs:
        assert os.path.exists(os.path.join(paths.renders(suffix), "manifest.json")), f"no manifest for '{suffix}'"
    if a.kind == "building":
        man = json.load(open(os.path.join(paths.renders(""), "manifest.json"), encoding="utf-8"))
        frozen = [L for L in man["layers"] if L["pass"] == "frozen"]
        assert frozen and frozen[0].get("cover_path"), "no frozen layer rendered"
        assert json.load(open(paths.entity, encoding="utf-8")).get("frozen"), "entity file lacks frozen"
        assert "-remnants" in cfgs, cfgs
        wreck = json.load(open(os.path.join(paths.renders("-remnants"), "manifest.json"), encoding="utf-8"))
        assert wreck.get("remnants", {}).get("pieces"), "the remnants render has no heap"
        assert json.load(open(paths.entity, encoding="utf-8")).get("remnants"), "entity file lacks remnants"
    print("SMOKE_RESULT " + json.dumps({"entity": paths.entity, "look": paths.look_png, "configs": cfgs}))


# ---------------------------------------------------------------------------------------------
# Outside Blender
# ---------------------------------------------------------------------------------------------
def driver(argv):
    sys.path.insert(0, str(ROOT / "tools"))
    sys.path.insert(0, str(HERE))
    import build
    from kit import find_blender, load_spec

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--kind", default="building", choices=(*KINDS, "all"))
    ap.add_argument("--out", help="folder for the test scenes, renders and mods (default: a temp folder)")
    ap.add_argument("--blender")
    ap.add_argument("--full", action="store_true", help="full quality and directions (slow)")
    ap.add_argument("--subprocess", action="store_true", help="render in a background Blender, as the panel does")
    ap.add_argument("--no-audit", action="store_true", help="skip the tools/score.py audit (it needs the game)")
    ap.add_argument("--factorio", help="factorio executable for the audit (default: found like score.py does)")
    a = ap.parse_args(argv)
    blender = find_blender(a.blender)
    out = Path(a.out or tempfile.mkdtemp(prefix="fa-addon-smoke-")).resolve()
    zpath = build.build(out / "dist")
    print(f"built {zpath}", flush=True)
    failed = []
    for kind in (KINDS if a.kind == "all" else (a.kind,)):
        user = tempfile.mkdtemp(prefix="fa-addon-user-")
        try:
            cmd = [blender, "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(Path(__file__)),
                   "--", "--zip", str(zpath), "--out", str(out / kind), "--kind", kind]
            cmd += ["--full"] if a.full else []
            cmd += ["--subprocess"] if a.subprocess else []
            p = subprocess.run(cmd, env=dict(os.environ, BLENDER_USER_RESOURCES=user), capture_output=True,
                               text=True, errors="replace")
        finally:
            shutil.rmtree(user, ignore_errors=True)
        lines = p.stdout.splitlines() + p.stderr.splitlines()
        for ln in lines:
            if ln.startswith(("[smoke]", "[factorio-rig]", "Traceback", "  File", "AssertionError", "Error")):
                print(f"  {kind}: {ln}", flush=True)
        result = next((json.loads(ln.split(" ", 1)[1]) for ln in lines if ln.startswith("SMOKE_RESULT ")), None)
        if p.returncode != 0 or result is None:
            failed.append(f"{kind}: Blender exited with {p.returncode}")
            continue
        spec = load_spec(result["entity"])
        mod = out / "mods" / spec["name"]
        for step in ("pack", "mod"):
            code = subprocess.call([sys.executable, str(ROOT / "tools" / "kit.py"), step, result["entity"],
                                    "--mod", str(mod)])
            if code != 0:
                failed.append(f"{kind}: kit.py {step} exited with {code}")
                break
        else:
            gfx = mod / "graphics" / "entity" / spec["name"] / f"{spec['name']}-graphics.lua"
            if not gfx.is_file():
                failed.append(f"{kind}: no {gfx.name} after kit.py pack")
                continue
            print(f"  {kind}: packed into {mod}; preview {result['look']}", flush=True)
            if not a.no_audit:
                err = audit(result["entity"], mod, out / kind / "score", a.factorio)
                if err:
                    failed.append(f"{kind}: {err}")
    if failed:
        sys.exit("FAILED\n  " + "\n  ".join(failed))
    print(f"OK: {out}", flush=True)


def audit(entity_file, mod, out, factorio=None):
    """Run tools/score.py on the hand-made entity, as on a kit spec. Needs the game (it reads the
    mod through Factorio's data dump); skipped with a note without it. Returns an error or None."""
    import gamedata
    try:
        gamedata.find_game(factorio)
    except SystemExit as e:
        print(f"  audit skipped: Factorio not found ({e})", flush=True)
        return None
    cmd = [sys.executable, str(ROOT / "tools" / "score.py"), entity_file, "--mod", str(mod), "--out", str(out)]
    cmd += ["--factorio", factorio] if factorio else []
    p = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
    card = out / "scorecard.json"
    if p.returncode != 0 or not card.is_file():
        return f"score.py exited with {p.returncode}: {(p.stdout + p.stderr).strip()[-600:]}"
    r = json.loads(card.read_text(encoding="utf-8"))
    print(f"  audit: {r['in_band']} / {r['of']} metrics in band, rules failed: {r.get('rules_failed') or 'none'}; "
          f"{out / 'scorecard.md'}", flush=True)
    return None


if __name__ == "__main__":
    try:
        import bpy  # noqa: F401
    except ImportError:
        driver(sys.argv[1:])
    else:
        in_blender(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
