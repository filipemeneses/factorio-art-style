"""Factorio Art: render a model you built by hand in Blender as Factorio sprites, with the same
rig, material library and layers as the repository's spec kit (factorio-art-style).

Sidebar (N) > Factorio:
    Factorio Entity   name, kind (building / turret / vehicle), footprint, directions, Set Up Rig
    Model             move objects into Static / Moving / Base, assign FA_* materials, checks
    Render            preview one direction; render every layer to a folder tools/kit.py packs

Build the installable zip with `python blender/addon/build.py`; see docs/WORKFLOW.md,
"Your own model".
"""
import bpy

from . import jobs, operators, panels, props

CLASSES = (props.FactorioArtSettings, *operators.CLASSES, *panels.CLASSES)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    bpy.types.Scene.factorio_art = bpy.props.PointerProperty(type=props.FactorioArtSettings)


def unregister():
    jobs.cancel()
    del bpy.types.Scene.factorio_art
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
