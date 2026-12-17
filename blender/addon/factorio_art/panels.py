"""The Factorio tab in the 3D view sidebar (N)."""
import bpy

from . import entity, jobs
from .deps import layout

ICONS = {"error": "ERROR", "warning": "INFO", "info": "LIGHT"}


class _Panel:
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Factorio"


class FACTORIO_ART_PT_entity(_Panel, bpy.types.Panel):
    bl_idname = "FACTORIO_ART_PT_entity"
    bl_label = "Factorio Entity"

    def draw(self, context):
        s = context.scene.factorio_art
        col = self.layout.column()
        col.prop(s, "entity_name")
        col.row().prop(s, "kind", expand=True)
        row = col.row(align=True)
        row.prop(s, "tiles_w")
        row.prop(s, "tiles_d")
        col.prop(s, "directions")
        if s.kind == "building":
            col.prop(s, "frozen")
            col.prop(s, "remnants")
        col.operator("factorio_art.setup_rig", icon="CAMERA_DATA")


class FACTORIO_ART_PT_model(_Panel, bpy.types.Panel):
    bl_idname = "FACTORIO_ART_PT_model"
    bl_label = "Model"
    bl_parent_id = "FACTORIO_ART_PT_entity"

    def draw(self, context):
        s = context.scene.factorio_art
        L = self.layout
        L.label(text="Move selection to:")
        row = L.row(align=True)
        for role in entity.roles_for(s.kind):
            row.operator("factorio_art.assign_role", text=role).role = role

        L.label(text="Material:")
        row = L.row(align=True)
        row.prop(s, "material", text="")
        row.operator("factorio_art.assign_material", icon="MATERIAL").material = s.material
        L.operator("factorio_art.load_materials", icon="NODE_MATERIAL")

        issues = entity.check(context.scene, s)
        box = L.box()
        if not issues:
            box.label(text="Ready to render", icon="CHECKMARK")
        for level, message, fix in issues:
            col = box.column(align=True)
            _wrapped(col, message, ICONS[level], context)
            if fix:
                op, kwargs, label = fix
                props = col.operator(op, text=label)
                for k, v in kwargs.items():
                    setattr(props, k, v)


class FACTORIO_ART_PT_render(_Panel, bpy.types.Panel):
    bl_idname = "FACTORIO_ART_PT_render"
    bl_label = "Render"
    bl_parent_id = "FACTORIO_ART_PT_entity"

    def draw(self, context):
        s = context.scene.factorio_art
        L = self.layout
        row = L.row(align=True)
        row.prop(s, "out_dir")
        row.operator("factorio_art.open_output", text="", icon="FILE_FOLDER")
        col = L.column(align=True)
        row = col.row(align=True)
        row.prop(s, "samples")
        row.prop(s, "supersample")
        col.prop(s, "draft")
        col = L.column(align=True)
        col.prop(s, "canvas_auto")
        if not s.canvas_auto:
            row = col.row(align=True)
            row.prop(s, "canvas_w")
            row.prop(s, "canvas_h")
        if context.scene.objects.get("FA_Camera") is not None:
            col.label(text=f"Frames {context.scene.frame_start}-{context.scene.frame_end}"
                           if entity.role_objects(context.scene, layout.MOVING) else "Still (Moving is empty)")
        L.prop(s, "animation_speed")

        L.separator()
        row = L.row(align=True)
        row.prop(s, "preview_direction")
        row.prop(s, "preview_draft", toggle=True)
        L.operator("factorio_art.preview", icon="IMAGE_DATA")

        job = jobs.current
        if job is not None and not job.finished:
            L.progress(factor=job.fraction, text=f"{job.done}/{job.total}  {job.status}")
            L.operator("factorio_art.cancel_render", icon="CANCEL")
        else:
            L.operator("factorio_art.render", icon="RENDER_ANIMATION")
            if job is not None and job.error:
                _wrapped(L.box().column(align=True), job.error, "ERROR", context)
        if s.last_entity_file:
            box = L.box().column(align=True)
            box.label(text="Pack it (in the repository):")
            _wrapped(box, entity.pack_command(s.last_entity_file), None, context)
            box.operator("factorio_art.copy_pack_command", icon="COPYDOWN")


def _wrapped(col, text, icon, context):
    """Label text wrapped to the sidebar width."""
    width = (context.region.width if context.region else 300) / context.preferences.system.ui_scale
    chars = max(16, int((width - 55) / 7.2))
    words, line, lines = text.split(), "", []
    for w in words:
        if line and len(line) + 1 + len(w) > chars:
            lines.append(line)
            line = w
        else:
            line = f"{line} {w}" if line else w
    if line:
        lines.append(line)
    for i, ln in enumerate(lines):
        col.label(text=ln, icon=(icon if i == 0 and icon else "BLANK1" if icon else "NONE"))


CLASSES = (FACTORIO_ART_PT_entity, FACTORIO_ART_PT_model, FACTORIO_ART_PT_render)
