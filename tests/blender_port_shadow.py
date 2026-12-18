"""blender -b --factory-startup --python-exit-code 1 -P tests/blender_port_shadow.py

A fluid connection stub stands south of where it shows, so its sun shadow used to fall past the
tile edge: a hard-edged strip beside each front connection. The shadow layer must end at the
footprint's south edge, the stub must keep its contact AO, and its flags must come back."""
import json
import sys
import tempfile
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender"))
import factorio_rig
from fakit import compiler

spec = dict(name="test-port-shadow", kind="building", tiles=[3, 3], layout="tiles", loop=12, mask=False,
            parts=[dict(id="in", type="port", side="south", offset=0.0),
                   dict(id="block", type="housing", at=[0.0, 0.7], size=[1.2, 0.8, 0.9])])
scene = compiler.Compiler(spec)
configs, report = scene.run(factorio_rig)
assert not [x for x in report["issues"] if x["level"] == "error"], report["issues"]
mouth = bpy.data.objects["in/mouth"]
assert mouth.get("fa_no_ground_shadow") and mouth.visible_shadow

out = tempfile.mkdtemp(prefix="port-shadow-")
cfg = dict(configs[""], samples=16, supersample=1)
factorio_rig.render_entity(cfg, out, only=["base", "shadow"])
assert mouth.visible_shadow, "the stub still casts no shadow after the render"

man = json.loads((Path(out) / "manifest.json").read_text())
cy, ppt = man["center_px"][1], man["px_per_tile"]
south = int(round(cy + 1.5 * ppt))              # footprint's south edge (3 tiles deep)


def alpha(layer):
    im = bpy.data.images.load(str(Path(out) / layer / "0" / "0000.png"))
    w, h = im.size
    return np.array(im.pixels[:], np.float32).reshape(h, w, 4)[::-1, :, 3]


shadow, body, ao = alpha("shadow"), alpha("base"), alpha("base__ao")
assert shadow[:south].max() > 0.5, "no shadow under the block"
beyond = shadow[south + 2:].max()
assert beyond < 0.05, f"shadow reaches {beyond:.2f} past the south edge (the stub's strip)"
# the stub's own contact AO: ground darkened beside it, south of the block's skirt
skirt = ao[south - int(0.4 * ppt):south][body[south - int(0.4 * ppt):south] < 0.5]
assert (skirt > 0.1).sum() > 20, "the stub lost its contact AO"
print(f"Port shadow passed: nothing past the south edge (max {beyond:.3f}), {(skirt > 0.1).sum()} px of stub AO")
