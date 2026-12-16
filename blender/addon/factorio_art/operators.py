"""Operators of the Factorio panel (bpy.ops.factorio_art.*)."""
import os

import bmesh
import bpy

from . import entity, jobs
from .deps import fr, layout
from .props import MATERIAL_ITEMS, ROLE_ITEMS


def _settings(context):
    return context.scene.factorio_art


def _tag_redraw(context):
    for win in context.window_manager.windows:
        for area in win.screen.areas:
            if area.type in {"VIEW_3D", "IMAGE_EDITOR"}:
                area.tag_redraw()


def _errors(context):
    return [m for lv, m, _ in entity.check(context.scene, _settings(context)) if lv == "error"]


class FACTORIO_ART_OT_setup_rig(bpy.types.Operator):
    bl_idname = "factorio_art.setup_rig"
    bl_label = "Set Up Rig"
    bl_description = ("Create or update the Factorio camera (45 degree ortho, 64 px per tile), sun, ground, "
                      "tile guides, FA_Pivot and the Static / Moving (/ Base) collections")
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        scene, s = context.scene, _settings(context)
        made = entity.ensure_collections(scene, s.kind)
        if layout.STATIC in made:              # new scene: model straight into Static
            for lc in fr.iter_layer_collections(context.view_layer.layer_collection):
                if lc.collection.name == layout.STATIC:
                    context.view_layer.active_layer_collection = lc
        cfg = entity.rig_config(scene, s)
        fr.setup_rig(scene, cfg)
        canvas = fr.canvas_tiles(fr.merged_config(cfg))
        self.report({"INFO"}, f"Rig ready: {s.tiles_w}x{s.tiles_d} {s.kind}, canvas "
                              f"{canvas[0]:g}x{canvas[1]:g} tiles. Model on FA_FootprintGuide, front to the "
                              f"{'south (-Y)' if s.kind == 'building' else 'north (+Y)'}")
        return {"FINISHED"}


class FACTORIO_ART_OT_assign_role(bpy.types.Operator):
    bl_idname = "factorio_art.assign_role"
    bl_label = "Move to Collection"
    bl_description = ("Move the selected objects (and their children) into a role collection and hang them "
                      "from FA_Pivot (Static, Moving) or take them off it (Base)")
    bl_options = {"REGISTER", "UNDO"}

    role: bpy.props.EnumProperty(name="Role", items=ROLE_ITEMS)
    loose: bpy.props.BoolProperty(name="Loose Objects", default=False, options={"SKIP_SAVE"},
                                  description="Act on every object outside the role collections, not the selection")

    def execute(self, context):
        scene = context.scene
        objs = entity.loose_objects(scene) if self.loose else list(context.selected_objects)
        if not objs:
            self.report({"WARNING"}, "Nothing selected")
            return {"CANCELLED"}
        moved = entity.assign_role(scene, objs, self.role, _settings(context).kind)
        self.report({"INFO"}, f"{len(moved)} object(s) in {self.role}")
        return {"FINISHED"}


class FACTORIO_ART_OT_fix_parenting(bpy.types.Operator):
    bl_idname = "factorio_art.fix_parenting"
    bl_label = "Fix Parenting"
    bl_description = "Hang Static and Moving objects from FA_Pivot, and take Base objects off it"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        scene = context.scene
        for role in entity.ROLES:
            coll = entity.role_collection(scene, role)
            if coll is not None:
                entity.fix_parenting(scene, [o for o in coll.all_objects if not entity.is_rig_object(o)], role)
        return {"FINISHED"}


class FACTORIO_ART_OT_load_materials(bpy.types.Operator):
    bl_idname = "factorio_art.load_materials"
    bl_label = "Load Materials"
    bl_description = ("Create or rebuild the kit's FA_* materials (weathering, metal-tinted edge highlights). "
                      "Duplicate one before you edit it: rebuilding resets them")
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        made = fr.create_material_library()
        self.report({"INFO"}, f"{len(made)} FA_* materials ready")
        return {"FINISHED"}


class FACTORIO_ART_OT_assign_material(bpy.types.Operator):
    bl_idname = "factorio_art.assign_material"
    bl_label = "Assign"
    bl_description = ("Assign a library material to the selected objects (every slot), or in Edit Mode to the "
                      "selected faces. Loads the library first if needed")
    bl_options = {"REGISTER", "UNDO"}

    material: bpy.props.EnumProperty(name="Material", items=MATERIAL_ITEMS)

    def execute(self, context):
        mat = bpy.data.materials.get(self.material)
        if mat is None:
            fr.create_material_library()
            mat = bpy.data.materials[self.material]
        if context.mode == "EDIT_MESH":
            n = 0
            for obj in context.objects_in_mode:
                if obj.type != "MESH":
                    continue
                me = obj.data
                idx = next((i for i, m in enumerate(me.materials) if m == mat), None)
                if idx is None:
                    me.materials.append(mat)
                    idx = len(me.materials) - 1
                bm = bmesh.from_edit_mesh(me)
                for f in bm.faces:
                    if f.select:
                        f.material_index = idx
                        n += 1
                bmesh.update_edit_mesh(me)
            self.report({"INFO"}, f"{mat.name} on {n} face(s)")
            return {"FINISHED"}
        objs = [o for o in context.selected_objects if o.type in entity.RENDERABLE and not entity.is_rig_object(o)]
        if not objs:
            self.report({"WARNING"}, "Select the objects to paint")
            return {"CANCELLED"}
        for obj in objs:
            if not obj.material_slots:
                obj.data.materials.append(mat)
            for slot in obj.material_slots:
                slot.material = mat
        self.report({"INFO"}, f"{mat.name} on {len(objs)} object(s)")
        return {"FINISHED"}


def _show_image(context, img):
    """Show img in an image editor of this window, else in a temporary one."""
    if context.screen is None:
        return
    for area in context.screen.areas:
        if area.type == "IMAGE_EDITOR":
            area.spaces.active.image = img
            return
    try:
        bpy.ops.render.view_show("INVOKE_DEFAULT")       # the window render results open in
    except RuntimeError:
        return
    for win in context.window_manager.windows:
        for area in win.screen.areas:
            if area.type == "IMAGE_EDITOR":
                area.spaces.active.image = img
                return


class FACTORIO_ART_OT_preview(bpy.types.Operator):
    bl_idname = "factorio_art.preview"
    bl_label = "Preview"
    bl_description = ("Render one direction, first frame, and show it composited like the game (shadow, "
                      "contact shadow, body) at 64 px per tile. Saved as build/NAME-look.png")

    @classmethod
    def poll(cls, context):
        return not jobs.running()

    def execute(self, context):
        scene, s = context.scene, _settings(context)
        try:
            errors = _errors(context)
            if errors:
                raise entity.UserError(errors[0])
            paths = entity.Paths(s)
            img = entity.preview(scene, s, paths, s.preview_direction, s.preview_draft)
        except entity.UserError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        if not bpy.app.background:
            _show_image(context, img)
        self.report({"INFO"}, f"Preview: {paths.look_png}")
        return {"FINISHED"}


class FACTORIO_ART_OT_render(bpy.types.Operator):
    bl_idname = "factorio_art.render"
    bl_label = "Render Layers"
    bl_description = ("Render every layer (base / anim / main, shadow, glow, mask), direction and frame to the "
                      "output folder, ready for tools/kit.py pack. From the panel it runs in a background "
                      "Blender; from a script, in this one")

    _timer = None

    @classmethod
    def poll(cls, context):
        return not jobs.running()

    def execute(self, context):
        try:
            paths, cfgs = entity.prepare_render(context.scene, _settings(context))
            entity.render_inline(context.scene, paths, cfgs)
        except entity.UserError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        _settings(context).last_entity_file = paths.entity
        self.report({"INFO"}, f"Rendered {paths.name} to {paths.build}. Pack: {entity.pack_command(paths.entity)}")
        return {"FINISHED"}

    def invoke(self, context, event):
        if bpy.app.background:
            return self.execute(context)
        try:
            paths, cfgs = entity.prepare_render(context.scene, _settings(context))
            steps, total = entity.background_steps(paths, cfgs)
            jobs.start(steps, total, paths.entity)
        except (entity.UserError, RuntimeError) as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        wm = context.window_manager
        self._timer = wm.event_timer_add(0.5, window=context.window)
        wm.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def modal(self, context, event):
        if event.type != "TIMER":
            return {"PASS_THROUGH"}
        _tag_redraw(context)
        job = jobs.current
        if job is None or not job.finished:
            return {"PASS_THROUGH"}
        context.window_manager.event_timer_remove(self._timer)
        if job.cancelled:
            self.report({"WARNING"}, "Render cancelled")
            return {"CANCELLED"}
        if job.error:
            self.report({"ERROR"}, job.error)
            return {"CANCELLED"}
        _settings(context).last_entity_file = job.entity_file
        self.report({"INFO"}, f"Rendered. Pack: {entity.pack_command(job.entity_file)}")
        return {"FINISHED"}


class FACTORIO_ART_OT_cancel_render(bpy.types.Operator):
    bl_idname = "factorio_art.cancel_render"
    bl_label = "Cancel"
    bl_description = "Stop the background render"

    def execute(self, context):
        jobs.cancel()
        return {"FINISHED"}


class FACTORIO_ART_OT_copy_pack_command(bpy.types.Operator):
    bl_idname = "factorio_art.copy_pack_command"
    bl_label = "Copy Pack Command"
    bl_description = "Copy the tools/kit.py command that packs the last render into a mod (run it in the repository)"

    def execute(self, context):
        path = _settings(context).last_entity_file
        if not path:
            return {"CANCELLED"}
        context.window_manager.clipboard = entity.pack_command(path)
        self.report({"INFO"}, "Copied: " + context.window_manager.clipboard)
        return {"FINISHED"}


class FACTORIO_ART_OT_open_output(bpy.types.Operator):
    bl_idname = "factorio_art.open_output"
    bl_label = "Open Folder"
    bl_description = "Open the output folder in the file browser"

    def execute(self, context):
        try:
            path = entity.Paths(_settings(context)).dir
        except entity.UserError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        os.makedirs(path, exist_ok=True)
        bpy.ops.wm.path_open(filepath=path)
        return {"FINISHED"}


CLASSES = (
    FACTORIO_ART_OT_setup_rig,
    FACTORIO_ART_OT_assign_role,
    FACTORIO_ART_OT_fix_parenting,
    FACTORIO_ART_OT_load_materials,
    FACTORIO_ART_OT_assign_material,
    FACTORIO_ART_OT_preview,
    FACTORIO_ART_OT_render,
    FACTORIO_ART_OT_cancel_render,
    FACTORIO_ART_OT_copy_pack_command,
    FACTORIO_ART_OT_open_output,
)
