"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/blender_organics.py."""
import math
from pathlib import Path
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender"))
from fakit.geo import Builder
from fakit.parts import BUILDERS, DEFAULTS


def build(kind, **options):
    root = bpy.data.objects.new(kind, None)
    collection = bpy.context.scene.collection
    collection.objects.link(root)
    b = Builder(kind, root, collection, blockout=True)
    result = BUILDERS[kind](b, {**DEFAULTS[kind], **options})
    return b.objects, result.get("motions", [])


def named(objects, label):
    return [o for o in objects if o.name.split("/")[-1].split(".")[0] == label]


# The tooth pitch and sheet pitch both close after one sector.
drum, (spin,) = build("rotary_drum", sectors=6, turns=-1/6, teeth=36, length=2.1, radius=.82)
assert len(named(drum, "tooth")) == 36 and len(named(drum, "plate")) == 18
assert all(o.parent == spin["obj"] for o in named(drum, "tooth"))
assert all(o.parent != spin["obj"] for o in named(drum, "hoop"))
assert math.isclose(spin["symmetry"] * spin["turns"], -1)
assert len(named(drum, "hoop")) == 2
assert len(named(drum, "strap")) == 12
assert len(named(drum, "strap_lip")) == len(named(drum, "strap_bolt")) == 24
sectors = {o.parent for o in named(drum, "plate")}
for label in ("strap", "strap_lip", "strap_bolt"):
    assert all(o.parent in sectors for o in named(drum, label))
for sector in sectors:
    assert sector.parent == spin["obj"]
    assert len(named(sector.children, "strap")) == 2
    assert len(named(sector.children, "strap_bolt")) == 4
fixed, _ = build("rotary_drum", rotating_straps=False)
assert len(named(fixed, "hoop")) == 4 and not named(fixed, "strap")
chipper, (roller,) = build("chipper", sticks=7)
assert len(named(chipper, "blade")) == 54 and len(named(chipper, "bark")) == 7
assert roller["axis"] == "x" and (roller["turns"]*roller["symmetry"]).is_integer()
rust, _ = build("rotary_drum", finish="rust_orange")
assert len(named(rust, "plate")) == 24
for j in range(3):
    shader = bpy.data.materials[f"FA_DrumOxide{j}"].node_tree.nodes.get("Principled BSDF")
    assert all(shader.inputs[k].is_linked for k in ("Base Color", "Metallic", "Roughness", "Normal"))
moving, (shaft, shaker, *pieces) = build("chipper", sticks=9, shake=.021)
assert len(pieces) == 9 and shaft["obj"].parent == shaker["obj"].parent
assert all(o.parent == shaker["obj"] for label in ("funnel","rim","bar","cross")
           for o in named(moving, label))
assert all(m["obj"].parent == shaker["obj"] for m in pieces)
assert all(o.parent in [m["obj"] for m in pieces] for o in named(moving,"bark"))
assert len({m["fn"](.25)[1] for m in pieces}) == len(pieces)
for m in [shaker, *pieces]:
    for first, last in zip(m["fn"](0), m["fn"](1)):
        assert all(math.isclose(x,y,abs_tol=1e-6) for x,y in zip(first,last))
    z = [m["fn"](i/24)[0][2] for i in range(24)]
    assert .01 < max(z)-min(z) < .08
for kind, label, kwargs in [("chipper", "splinter", {"sticks": 7}),
                            ("mulch_heap", "clod", {"clods": 12})]:
    def sample(seed):
        return [tuple(o.location) for o in named(build(kind, seed=seed, **kwargs)[0], label)]
    assert sample(3) == sample(3) != sample(5)

_, grains = build("granular_fall", count=20, cycles=2)
assert len(grains) == 20
for grain in grains:
    path = grain["fn"]
    for a, b in zip(path(0)[0], path(1)[0]):
        assert math.isclose(a, b, abs_tol=1e-6)
    heights = [path(i/120)[0][2] for i in range(121)]
    assert sum(y > x for x,y in zip(heights, heights[1:])) == 2
    assert all(0 <= z <= .65 for z in heights)
    assert math.isclose(grain["scale"](0),grain["scale"](1),abs_tol=1e-6)
for kind, kwargs in [("rotary_drum", {"teeth": 45}), ("chipper", {"size": [1,0,1]}),
                     ("rotary_drum", {"finish": "typo"}), ("chipper", {"shake": -.1}),
                     ("granular_fall", {"cycles": 1.5}), ("mulch_heap", {"size": [1,1,-1]})]:
    try:
        build(kind, **kwargs)
    except ValueError:
        continue
    raise AssertionError((kind, kwargs))
print("Organic equipment geometry, seeds, motion and invalid dimensions passed")
