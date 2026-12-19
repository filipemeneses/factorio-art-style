"""Write a built model's triangles in world (kit) axes, for tools/blueprint.py's comparison.

    blender BUILD.blend -b --python blender/blueprint_export.py -- OUT.npz [COLLECTION ...] [--skip=ID,ID]

OUT.npz holds v (float32, n x 3) and f (int32, m x 3). With collections named, only their objects
count (the collections the main render draws: tools/blueprint.py reads them from the render
config), and they are switched on in the view layer first so that a collection the saved file
left excluded still evaluates. Without them, everything outside the rig (FA_Rig, FA_* objects).
Instances (geometry nodes, collection instances) count as the objects that make them. `--skip`
leaves out the kit parts with those ids (the kit names each object PART_ID/NAME): parts the
drawings do not show.
"""
import sys

import bpy
import numpy as np

RIG = "FA_Rig"


def walk(lc):
    yield lc
    for child in lc.children:
        yield from walk(child)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    skip_ids = {i for a in argv if a.startswith("--skip=") for i in a[len("--skip="):].split(",") if i}
    argv = [a for a in argv if not a.startswith("--skip=")]
    out, wanted = argv[0], argv[1:]
    missing = [n for n in wanted if bpy.data.collections.get(n) is None]
    if missing:
        raise SystemExit(f"blueprint_export: no collection {', '.join(missing)}")
    rig = bpy.data.collections.get(RIG)
    skip = set(rig.all_objects) if rig else set()
    if wanted:
        keep = {o for n in wanted for o in bpy.data.collections[n].all_objects}
        inside = set(wanted)
        for c in list(inside):                       # a wanted collection's children count too
            inside |= {ch.name for ch in bpy.data.collections[c].children_recursive}
        for lc in walk(bpy.context.view_layer.layer_collection):
            if lc.collection.name in inside:
                lc.exclude = False
                lc.hide_viewport = False
                lc.collection.hide_viewport = False
    else:
        keep = {o for o in bpy.context.scene.objects}
    keep = {o for o in keep if o not in skip and not o.name.startswith("FA_") and not o.hide_render
            and o.name.split("/")[0] not in skip_ids}
    for o in keep:
        o.hide_set(False)
        o.hide_viewport = False
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    vs, fs, n = [], [], 0
    for inst in dg.object_instances:
        owner = (inst.parent if inst.is_instance else inst.object).original
        if owner not in keep or inst.object.type not in {"MESH", "CURVE", "SURFACE", "META", "FONT"}:
            continue
        ob = inst.object
        try:
            me = ob.to_mesh()
        except RuntimeError:
            continue
        if me is None:
            continue
        me.calc_loop_triangles()
        if len(me.loop_triangles):
            co = np.empty(len(me.vertices) * 3, np.float32)
            me.vertices.foreach_get("co", co)
            co = co.reshape(-1, 3).astype(np.float64)
            mw = np.array(inst.matrix_world, dtype=np.float64)
            co = co @ mw[:3, :3].T + mw[:3, 3]
            tri = np.empty(len(me.loop_triangles) * 3, np.int32)
            me.loop_triangles.foreach_get("vertices", tri)
            vs.append(co.astype(np.float32))
            fs.append(tri.reshape(-1, 3) + n)
            n += len(co)
        ob.to_mesh_clear()
    if not vs:
        raise SystemExit("blueprint_export: no geometry found")
    np.savez_compressed(out, v=np.concatenate(vs), f=np.concatenate(fs).astype(np.int32))
    print(f"[blueprint] {n} vertices, {sum(len(f) for f in fs)} triangles -> {out}")


main()
