"""Per-scene settings (scene.factorio_art)."""
import bpy

from .deps import fr, layout

KIND_ITEMS = [
    ("building", "Building", "Footprint-anchored, faces south, 1 or 4 directions; a still base plus animated parts"),
    ("turret", "Turret", "Centred head (faces north) turned in N directions over a still pedestal (Base)"),
    ("vehicle", "Vehicle", "Centred, faces north, turned in N directions"),
]
ROLE_ITEMS = [
    (layout.STATIC, "Static", "Never moves: base, shadow and mask layers"),
    (layout.MOVING, "Moving", "Animated parts: the anim layer, a loop over the scene's frame range"),
    (layout.BASE, "Base", "A turret's pedestal: never turns, rendered as NAME-pedestal"),
]
MATERIAL_ITEMS = [(n, n[3:].replace("_", " "), f"{n} from the kit's material library")
                  for n in (*fr.MATERIALS, "FA_Hazard", *fr.LAMPS)]


# Blender 4.5+ can mark a path as accepting //, so it isn't flagged red as a missing folder
_RELATIVE_PATH = ({"PATH_SUPPORTS_BLEND_RELATIVE"}
                  if "is_path_supports_blend_relative" in bpy.types.Property.bl_rna.properties else set())


def _kind_changed(self, context):
    self.directions = layout.DEFAULT_DIRECTIONS[self.kind]


class FactorioArtSettings(bpy.types.PropertyGroup):
    entity_name: bpy.props.StringProperty(
        name="Name", default="my-entity",
        description="Entity name: prefix of the sprite files and the entity in the generated mod")
    kind: bpy.props.EnumProperty(name="Kind", items=KIND_ITEMS, default="building", update=_kind_changed)
    tiles_w: bpy.props.IntProperty(name="Width", default=3, min=1, max=32,
                                   description="Footprint east-west, in tiles (1 tile = 1 m)")
    tiles_d: bpy.props.IntProperty(name="Depth", default=3, min=1, max=32,
                                   description="Footprint north-south, in tiles (1 tile = 1 m)")
    directions: bpy.props.IntProperty(
        name="Directions", default=1, min=1, max=256,
        description="Buildings: 1 or 4 (N, E, S, W sheets). Turrets and vehicles: usually 64, "
                    "clockwise from north. The model must hang from FA_Pivot for more than 1")
    canvas_auto: bpy.props.BoolProperty(
        name="Fit Canvas", default=True,
        description="Fit the render canvas to the model and its shadow (as the kit does)")
    canvas_w: bpy.props.IntProperty(name="Canvas W", default=7, min=1, max=64, description="Canvas width in tiles")
    canvas_h: bpy.props.IntProperty(name="Canvas H", default=7, min=1, max=64, description="Canvas height in tiles")
    samples: bpy.props.IntProperty(name="Samples", default=96, min=1, max=4096,
                                   description="Cycles samples (the kit uses 96)")
    supersample: bpy.props.IntProperty(name="Supersample", default=2, min=1, max=4,
                                       description="Render at this multiple; the packer downsamples")
    draft: bpy.props.BoolProperty(name="Draft", default=False,
                                  description="Render at draft quality: 16 samples, no supersampling")
    frozen: bpy.props.BoolProperty(
        name="Frozen Patch", default=False,
        description="Buildings: also render the snow, frost and icicle overlay Space Age draws while "
                    "the building is frozen (graphics_set.frozen_patch). Set a material's custom "
                    "property fa_frost to ice, foliage or skip to change how it freezes")
    remnants: bpy.props.BoolProperty(
        name="Remnants", default=False,
        description="Buildings: also render the corpse it leaves when destroyed: the model broken, "
                    "scorched and settled into a heap (blender/wreck.py), in a background Blender. "
                    "Set fa_wreck on an object (masonry, shell, vessel, line, piece, attached, remove) "
                    "or a material (water, foliage, masonry, metal, skip) to change how it breaks")
    animation_speed: bpy.props.FloatProperty(name="Animation Speed", default=0.5, min=0.01, max=10.0,
                                             description="Written into the generated Lua")
    out_dir: bpy.props.StringProperty(
        name="Output", subtype="DIR_PATH", default="//factorio/", options=_RELATIVE_PATH,
        description="Folder for the entity file, render configs and frames (tools/kit.py pack reads it)")
    preview_direction: bpy.props.IntProperty(name="Direction", default=0, min=0, max=255,
                                             description="Direction to preview (0 = north)")
    preview_draft: bpy.props.BoolProperty(name="Draft", default=True,
                                          description="Preview at draft quality (16 samples)")
    material: bpy.props.EnumProperty(name="Material", items=MATERIAL_ITEMS,
                                     description="Material from the kit's library to assign")
    last_entity_file: bpy.props.StringProperty(name="Entity File", subtype="FILE_PATH",
                                               description="Entity file of the last render")
