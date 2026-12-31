# SPDX-License-Identifier: GPL-3.0-or-later
"""Fractal Panes: layered fractal glass, metal and pearl for Cycles."""
import json
import random
from pathlib import Path

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty

from . import core, preview

UNDO = {'REGISTER', 'UNDO'}


# ------------------------------------------------------------------ presets

def preset_folder(create=False):
    if __package__.startswith("bl_ext."):
        return Path(bpy.utils.extension_path_user(__package__, path="presets", create=create))
    folder = Path(bpy.utils.user_resource('CONFIG')) / "fractal_panes"
    if create:
        folder.mkdir(parents=True, exist_ok=True)
    return folder


def all_presets():
    found = core.presets()
    folder = preset_folder()
    if folder.is_dir():
        for path in sorted(folder.glob("*.json")):
            try:
                found[path.stem] = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as err:
                print(f"Fractal Panes: skipped preset {path.name}: {err}")
    return found


_items = []     # Blender needs the strings of a dynamic enum kept alive


def preset_items(_self, _context):
    _items[:] = [(name, name, "") for name in all_presets()]
    return _items


# ---------------------------------------------------------------- operators

def active_stack(context):
    obj = context.object
    return core.Stack.find(obj.active_material) if obj else None


class StackOperator:
    bl_options = UNDO

    @classmethod
    def poll(cls, context):
        return active_stack(context) is not None

    def execute(self, context):
        try:
            self.act(active_stack(context), context)
        except (ValueError, core.OSLError) as err:
            self.report({'ERROR'}, str(err))
            return {'CANCELLED'}
        return {'FINISHED'}


def shown_index(stack):
    return min(stack.material.fp_active, len(stack.panes) - 1)


class FP_OT_new(bpy.types.Operator):
    """Give the active object a new fractal glass material"""
    bl_idname = "fractal_panes.new"
    bl_label = "New Fractal Glass"
    bl_options = UNDO
    preset: EnumProperty(name="Preset", items=preset_items)

    @classmethod
    def poll(cls, context):
        return context.object is not None and hasattr(context.object.data, "materials")

    def execute(self, context):
        name = self.preset or next(iter(core.presets()))
        try:
            stack = core.create(name, all_presets()[name])
        except core.OSLError as err:
            self.report({'ERROR'}, str(err))
            return {'CANCELLED'}
        obj = context.object
        if obj.material_slots:
            obj.active_material = stack.material
        else:
            obj.data.materials.append(stack.material)
        core.enable_osl(context.scene)
        return {'FINISHED'}


class FP_OT_enable(bpy.types.Operator):
    """Switch this scene to Cycles with Open Shading Language on"""
    bl_idname = "fractal_panes.enable"
    bl_label = "Turn On Cycles + OSL"
    bl_options = UNDO

    def execute(self, context):
        core.enable_osl(context.scene)
        return {'FINISHED'}


class FP_OT_select(StackOperator, bpy.types.Operator):
    """Show this pane's settings"""
    bl_idname = "fractal_panes.select"
    bl_label = "Select Pane"
    index: IntProperty()

    def act(self, stack, _context):
        stack.material.fp_active = self.index


class FP_OT_add(StackOperator, bpy.types.Operator):
    """Slip a new pane in under the deepest one"""
    bl_idname = "fractal_panes.add"
    bl_label = "Add Pane"

    def act(self, stack, _context):
        last = len(stack.panes) - 1
        vals = stack.effective(last)
        vals["Depth"] += stack.slab.inputs["Step Depth"].default_value
        vals["Scale"] *= stack.slab.inputs["Step Scale"].default_value
        vals["Hue Shift"] = (vals["Hue Shift"] + 0.382 + 0.5) % 1.0 - 0.5
        stack.add_pane(vals)
        stack.material.fp_active = last + 1


class FP_OT_remove(StackOperator, bpy.types.Operator):
    """Take this pane out of the stack"""
    bl_idname = "fractal_panes.remove"
    bl_label = "Remove Pane"
    index: IntProperty()

    def act(self, stack, _context):
        stack.remove_pane(stack.panes[self.index])
        stack.material.fp_active = shown_index(stack)


class FP_OT_move(StackOperator, bpy.types.Operator):
    """Swap this pane with its neighbour. They trade depths too"""
    bl_idname = "fractal_panes.move"
    bl_label = "Move Pane"
    index: IntProperty()
    step: IntProperty()

    def act(self, stack, _context):
        stack.move_pane(stack.panes[self.index], self.step)
        stack.material.fp_active = max(0, min(self.index + self.step, len(stack.panes) - 1))


class FP_OT_lock(StackOperator, bpy.types.Operator):
    """Lock: every pane shares one fractal, each deeper pane stepped in depth, size, turn and hue.
Unlock: panes keep their current look and become independent"""
    bl_idname = "fractal_panes.lock"
    bl_label = "Lock Panes Together"

    def act(self, stack, _context):
        stack.set_locked(not stack.locked)


def pattern_node(stack):
    """Where the fractal's settings live: the shared node if locked, else the shown pane."""
    return stack.lead or stack.panes[shown_index(stack)]


class FP_OT_style(StackOperator, bpy.types.Operator):
    """Choose the fractal, with starting numbers that suit it"""
    bl_idname = "fractal_panes.style"
    bl_label = "Fractal"
    choice: EnumProperty(items=[(str(i), name, tip) for i, name, tip, *_ in core.STYLES])

    def act(self, stack, _context):
        core.set_style(pattern_node(stack), int(self.choice))


class FP_OT_coverage(StackOperator, bpy.types.Operator):
    """Choose which part of the fractal is painted on the glass"""
    bl_idname = "fractal_panes.coverage"
    bl_label = "Coverage"
    choice: EnumProperty(items=[(str(i), name, tip) for i, name, tip in core.COVERAGES])

    def act(self, stack, _context):
        core.set_values(pattern_node(stack), {"Coverage": int(self.choice)}, reset=False)


class FP_OT_finish(StackOperator, bpy.types.Operator):
    """Load a ready-made finish; every slider stays adjustable"""
    bl_idname = "fractal_panes.finish"
    bl_label = "Finish"
    choice: EnumProperty(items=[(name, name, "") for name in core.FINISHES])

    def act(self, stack, _context):
        core.set_values(stack.panes[shown_index(stack)], {"Finish": self.choice}, reset=False)


class FP_OT_projection(StackOperator, bpy.types.Operator):
    """How the pattern is laid on the object"""
    bl_idname = "fractal_panes.projection"
    bl_label = "Projection"
    choice: EnumProperty(items=[("1", "Box", "From six sides, in object space. No UVs needed"),
                                ("0", "UV Map", "Follow the active UV map"),
                                ("2", "Flat", "Straight down the object's Z axis")])

    def act(self, stack, _context):
        core.set_values(stack.slab, {"Projection": int(self.choice)}, reset=False)


class FP_OT_load(StackOperator, bpy.types.Operator):
    """Replace this whole stack with a preset"""
    bl_idname = "fractal_panes.load"
    bl_label = "Load Preset"
    preset: EnumProperty(name="Preset", items=preset_items)

    def act(self, stack, _context):
        stack.apply_recipe(all_presets()[self.preset])
        stack.material.fp_active = 0


class FP_OT_save(StackOperator, bpy.types.Operator):
    """Keep this stack as a preset of your own"""
    bl_idname = "fractal_panes.save"
    bl_label = "Save Preset"
    name: StringProperty(name="Name", default="My Glass")

    def invoke(self, context, _event):
        self.name = active_stack(context).material.name
        return context.window_manager.invoke_props_dialog(self)

    def act(self, stack, _context):
        name = bpy.path.clean_name(self.name, replace=" ").strip()
        if not name:
            raise ValueError("Give the preset a name")
        path = preset_folder(create=True) / f"{name}.json"
        path.write_text(json.dumps(stack.to_recipe(), indent=1), encoding="utf-8")
        self.report({'INFO'}, f"Saved preset {name!r}")


class FP_OT_random(StackOperator, bpy.types.Operator):
    """Roll the dice on the whole stack"""
    bl_idname = "fractal_panes.random"
    bl_label = "Surprise Me"
    seed: IntProperty(name="Seed", description="The same seed always gives the same glass", min=0)

    def invoke(self, context, _event):
        self.seed = random.randrange(100000)
        return self.execute(context)

    def act(self, stack, _context):
        stack.apply_recipe(core.random_recipe(random.Random(self.seed)))
        stack.material.fp_active = 0


class FP_OT_contrast(StackOperator, bpy.types.Operator):
    """Spread the panes' hues round the colour wheel so each reads clearly through the others"""
    bl_idname = "fractal_panes.contrast"
    bl_label = "Contrast Colours"

    def act(self, stack, _context):
        core.contrast(stack)


class FP_OT_preview(StackOperator, bpy.types.Operator):
    """Bake a snapshot of each pane so the material also shows, with live depth, in EEVEE and Material Preview"""
    bl_idname = "fractal_panes.preview"
    bl_label = "Bake EEVEE Preview"
    size: EnumProperty(name="Size", default="1024", items=[(s, s, "") for s in ("512", "1024", "2048", "4096")])
    remove: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def act(self, stack, context):
        if self.remove:
            preview.clear(stack)
        else:
            preview.bake(stack, context.object, int(self.size))


# ------------------------------------------------------------------- panels

def osl_warning(context):
    """Why the glass would not show in this scene, or None."""
    scene = context.scene
    if scene.render.engine != 'CYCLES':
        return "Needs Cycles; EEVEE shows the baked preview"
    if not scene.cycles.shading_system:
        return "Open Shading Language is off"
    if scene.cycles.device == 'GPU':
        prefs = context.preferences.addons.get("cycles")
        if prefs and prefs.preferences.compute_device_type not in {'OPTIX', 'NONE'}:
            return "On GPU, OSL needs OptiX (or use the CPU)"
    return None


def draw_choice(layout, operator, label, current):
    row = layout.row(align=True)
    row.label(text=label)
    row.operator_menu_enum(operator, "choice", text=current)


def draw_sockets(layout, node, names, labels=None):
    col = layout.column(align=True)
    for name in names:
        sock = node.inputs[name]
        if sock.is_linked:
            col.label(text=f"{name}: driven by a node", icon='LINKED')
        else:
            col.prop(sock, "default_value", text=(labels or {}).get(name, name))


class Panel:
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Fractal Panes"


class StackPanel(Panel):
    bl_parent_id = "FP_PT_main"
    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, context):
        return active_stack(context) is not None


class FP_PT_main(Panel, bpy.types.Panel):
    bl_label = "Fractal Panes"

    def draw(self, context):
        layout, stack = self.layout, active_stack(context)
        if stack is None:
            layout.operator_menu_enum("fractal_panes.new", "preset", icon='MATERIAL')
            return
        warning = osl_warning(context)
        if warning:
            box = layout.box()
            box.label(text=warning, icon='INFO')
            box.operator("fractal_panes.enable")
        row = layout.row(align=True)
        row.operator_menu_enum("fractal_panes.load", "preset", icon='PRESET')
        row.operator("fractal_panes.save", text="", icon='ADD')
        row = layout.row(align=True)
        row.operator("fractal_panes.random", icon='FILE_REFRESH')
        row.operator("fractal_panes.contrast", icon='COLOR')

        col = layout.box().column(align=True)
        shown = shown_index(stack)
        for i, node in enumerate(stack.panes):
            row = col.row(align=True)
            style = core.STYLES[max(0, min(stack.effective(i)["Style"], len(core.STYLES) - 1))][1]
            row.operator("fractal_panes.select", text=f"{i + 1}  {style}", depress=i == shown).index = i
            row.prop(node, "mute", text="", icon='HIDE_ON' if node.mute else 'HIDE_OFF', emboss=False)
            for step, icon in ((-1, 'TRIA_UP'), (1, 'TRIA_DOWN')):
                op = row.operator("fractal_panes.move", text="", icon=icon, emboss=False)
                op.index, op.step = i, step
            row.operator("fractal_panes.remove", text="", icon='X', emboss=False).index = i
        row = layout.row(align=True)
        row.operator("fractal_panes.add", icon='ADD')
        row.operator("fractal_panes.lock", text="Locked" if stack.locked else "Lock",
                     icon='LOCKED' if stack.locked else 'UNLOCKED', depress=stack.locked)
        if stack.locked:
            draw_sockets(layout, stack.slab, core.STEP_OF.values())


class FP_PT_pattern(StackPanel, bpy.types.Panel):
    bl_label = "Pattern"
    bl_options = set()

    def draw(self, context):
        layout, stack = self.layout, active_stack(context)
        node = pattern_node(stack)
        if stack.locked:
            layout.label(text="Shared by every pane", icon='LOCKED')
        style = core.STYLES[max(0, min(node.inputs["Style"].default_value, len(core.STYLES) - 1))]
        power, seed = style[3]
        draw_choice(layout, "fractal_panes.style", "Fractal", style[1])
        names = [n for n, used in (("Power", power), ("Seed", seed)) if used]
        draw_sockets(layout, node, names, {"Power": power, "Seed": seed})
        draw_sockets(layout, node, ("Iterations", "Symmetry", "Twist", "Flow"))
        draw_sockets(layout, node, ("Zoom", "Centre"))
        layout.separator()
        draw_sockets(layout, node, ("Depth", "Scale", "Rotation", "Shift"))


class FP_PT_colour(StackPanel, bpy.types.Panel):
    bl_label = "Colour and Coverage"
    bl_options = set()

    def draw(self, context):
        layout, stack = self.layout, active_stack(context)
        node = pattern_node(stack)
        row = layout.row(align=True)
        for name in ("Color A", "Color B", "Color C"):
            row.prop(node.inputs[name], "default_value", text="")
        draw_sockets(layout, node, ("Bands", "Phase", "Hue Shift"))
        coverage = max(0, min(node.inputs["Coverage"].default_value, len(core.COVERAGES) - 1))
        draw_choice(layout, "fractal_panes.coverage", "Paint", core.COVERAGES[coverage][1])
        draw_sockets(layout, node, ("Amount", "Softness"))


class FP_PT_finish(StackPanel, bpy.types.Panel):
    bl_label = "Finish"
    bl_options = set()

    def draw(self, context):
        layout, stack = self.layout, active_stack(context)
        shown = shown_index(stack)
        layout.operator_menu_enum("fractal_panes.finish", "choice", text=f"Finish for Pane {shown + 1}")
        draw_sockets(layout, stack.panes[shown], ("Opacity", "Stain", "Metallic", "Pearl", "Film", "Glow",
                                                  "Roughness", "Etch", "Shadow"))


class FP_PT_glass(StackPanel, bpy.types.Panel):
    bl_label = "Glass, Backing and Mapping"

    def draw(self, context):
        layout, stack = self.layout, active_stack(context)
        names = {0: "UV Map", 1: "Box", 2: "Flat"}
        draw_choice(layout, "fractal_panes.projection", "Mapping",
                    names.get(stack.slab.inputs["Projection"].default_value, "?"))
        draw_sockets(layout, stack.slab, ("Scale", "Rotation", "Shift", "IOR", "Glass Tint", "Density"))
        layout.label(text="Top surface")
        draw_sockets(layout, stack.surface, ("Gloss", "Roughness", "Pearl", "Film"))
        layout.label(text="Backing")
        draw_sockets(layout, stack.base, ("Color", "See Through", "Metallic", "Roughness", "Depth", "Use Backing"))


class FP_PT_preview(StackPanel, bpy.types.Panel):
    bl_label = "EEVEE Preview"

    def draw(self, context):
        layout, stack = self.layout, active_stack(context)
        baked = any(n.get(preview.TAG) for n in stack.tree.nodes)
        layout.label(text="A snapshot: bake again after edits")
        layout.operator_menu_enum("fractal_panes.preview", "size", icon='RENDER_STILL')
        if baked:
            layout.operator("fractal_panes.preview", text="Remove Preview", icon='X').remove = True


CLASSES = [cls for cls in list(globals().values())
           if isinstance(cls, type) and cls.__name__.startswith(("FP_OT_", "FP_PT_"))]


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Material.fp_active = IntProperty(name="Shown pane", min=0)


def unregister():
    del bpy.types.Material.fp_active
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
