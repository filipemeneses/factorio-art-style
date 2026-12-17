"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/blender_pipe_glow.py."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender"))
import factorio_rig as rig

for name, (axis, tones) in rig.PIPE_TONES.items():
    mat = rig._pipe_material(name, axis, tones)
    socket = next(n for n in mat.node_tree.nodes if n.bl_idname == "ShaderNodeEmission").inputs["Strength"]
    source = socket.links[0].from_socket
    previous = socket.default_value
    state = rig.EmissionState()
    for _ in range(2):
        state.scale(1, glow=True)
        assert not socket.is_linked and socket.default_value == 0
        state.restore()
        assert socket.links[0].from_socket == source and socket.default_value == previous
print("Pipe glow isolation and restoration passed")
