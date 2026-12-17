"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/blender_frost.py."""
from pathlib import Path
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender"))
import factorio_rig
import frost
from fakit import compiler, layout

spec = dict(name="test-frost", kind="building", tiles=[3, 4], loop=8, mask=False,
            frozen={"seed": 3, "icicles": 1.5}, parts=[
    dict(id="footing", type="terrace", at=[0, -0.4], size=[2.2, 3.0, .5], finish="limestone"),
    dict(id="pool", type="cistern", on="footing", at=[0, -0.15], size=[1.6, 2.5], surface="glints", playback="ambient"),
    dict(id="slab", type="terrace", at=[0, .6], z=1.1, size=[2.6, 1.2, .3], finish="limestone"),
    dict(id="pier", type="box", at=[0, .6], size=[.3, .3, 1.1], paint="concrete"),
    dict(id="light", type="lamp", on="slab", at=[.9, .4], color="green", size=.12),
    dict(id="spill", type="cascade", on="slab.top", into="pool", width=.6, surface="glints",
         playback="working"),
])
configs, report = compiler.Compiler(spec).run(factorio_rig)
assert not [i for i in report["issues"] if i["level"] == "error"], report["issues"]
cfg = configs[""]
frozen = [L for L in cfg["layers"] if L["pass"] == "frozen"]
assert len(frozen) == 1 and frozen[0]["frames"] == "still", cfg["layers"]
assert frozen[0]["collections"] == ["Static", "Ambient", "Working", layout.FROZEN], frozen[0]
assert cfg["frozen"] == {"seed": 3, "icicles": 1.5}
flags = {L["name"]: L.get("flags") or {} for L in cfg["layers"]}
assert flags["ambient"].get("always_draw") and "constant_speed" not in flags["ambient"], flags
assert flags["working"].get("constant_speed"), flags      # it fades out when the machine stops

for bad in ({"snow": 2}, {"colour": 1}, "yes"):
    try:
        layout.frozen_settings(bad)
    except ValueError:
        pass
    else:
        raise AssertionError(f"frozen setting {bad!r} accepted")
assert layout.frozen_settings(None) is None and layout.frozen_settings(True) == {}

roles = {m.name: frost.role_of(m) for m in bpy.data.materials}
assert any(r == "ice" for n, r in roles.items() if n.startswith("FA_")), roles
assert roles.get("FA_Lamp_Green", "skip") == "skip"


def counts():
    return {m.name: len(m.node_tree.nodes) for m in bpy.data.materials if m.node_tree}


def surface_source(mat):
    out = frost._output_node(mat.node_tree)
    return out.inputs["Surface"].links[0].from_node if out.inputs["Surface"].is_linked else None


# moving water stops: the sheet falls no more, its foam and spray go, the pool freezes in place
dg = bpy.context.evaluated_depsgraph_get()
veil = bpy.data.objects["spill/veil"]
foam = [o for o in bpy.data.collections["Working"].all_objects if o.name.startswith("spill/foam")]
pool = [o for o in bpy.data.collections["Ambient"].all_objects if o.type == "MESH"
        and frost.water_fate(o, dg) == "keep" and {frost.role_of(m.material) for m in o.material_slots} == {"ice"}]
assert frost.water_fate(veil, dg) == "fall"
assert foam and all(frost.water_fate(o, dg) == "splash" for o in foam)
assert pool, "the pool's surface should stay, as ice"
veil_pts = [veil.matrix_world @ v.co for v in veil.data.vertices]
lip_z, pool_z = max(p.z for p in veil_pts), min(p.z for p in veil_pts)

before = counts()
slab_mat = bpy.data.objects["slab/casting"].active_material
orig = surface_source(slab_mat)
state = frost.FrostState(bpy.context.scene, frozen[0]["collections"], cfg["frozen"])
assert veil.hide_render and all(o.hide_render for o in foam), "falling water and foam still render"
assert not any(o.hide_render for o in pool)
assert state.icicles is not None, "no icicles under the slab's front rim"
ice = state.icicles
zs = [(ice.matrix_world @ v.co).z for v in ice.data.vertices]
assert min(zs) > 0.1, "icicles reach the ground"            # they stop short of what is below
assert any(0.6 < z < 1.05 for z in zs), "nothing hangs under the slab (bottom at z 1.1)"
assert max(zs) < 1.45                                        # nothing above the slab
# the lip's spikes (11 vertices each: top ring, middle ring, tip) hang from the top of the fall,
# some well down, none into the frozen pool
pts = [ice.matrix_world @ v.co for v in ice.data.vertices]
spikes = [pts[i:i + 11] for i in range(0, len(pts), 11)]
lip = [sp for sp in spikes if -0.01 < sp[0].z - lip_z < 0.03]
tips = [sp[-1].z for sp in lip]
assert len(lip) >= 6, f"only {len(lip)} spikes at the lip"
assert min(tips) > pool_z + 0.05, "a spike reaches into the pool"
assert min(tips) < lip_z - 0.3 * (lip_z - pool_z), "no spike hangs far below the lip"
state.mode("look")
assert surface_source(slab_mat).bl_idname == "ShaderNodeMixShader"
state.mode("cover")
assert surface_source(slab_mat).bl_idname == "ShaderNodeEmission"
state.restore()
assert surface_source(slab_mat) == orig
assert counts() == before, "frozen nodes left behind"
assert "Icicles" not in bpy.data.objects
assert not veil.hide_render and not any(o.hide_render for o in foam), "stopped water left hidden"
assert layout.FROZEN not in bpy.context.scene.collection.children
print("blender_frost: ok")
