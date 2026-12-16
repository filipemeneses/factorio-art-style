"""The add-on renders with the kit's own code, never a copy of it in the repository:

    factorio_rig   blender/factorio_rig.py   camera, sun, materials, passes, render_entity
    layout         blender/fakit/layout.py   collections, canvas fitting, layers per kind

blender/addon/build.py bundles both files into the add-on zip. Run from a checkout instead
(blender --python-expr, tests), they are imported from the repository's blender/ folder.
"""
import os
import sys

try:
    from . import factorio_rig as fr
    from . import layout
except ImportError:
    _BLENDER_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    if _BLENDER_DIR not in sys.path:
        sys.path.insert(0, _BLENDER_DIR)
    import factorio_rig as fr  # noqa: E402
    from fakit import layout  # noqa: E402

RIG_SCRIPT = os.path.abspath(fr.__file__)          # run in a background Blender for UI renders

__all__ = ["fr", "layout", "RIG_SCRIPT"]
