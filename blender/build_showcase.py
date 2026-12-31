"""Builds fractal_panes_showcase.blend: every preset on a panel, and three on curved hulls.

    blender -b --factory-startup --python blender/build_showcase.py -- out.blend

Build it with the oldest supported Blender (5.0) so that every later one can open it.
"""
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fractal_panes import core  # noqa: E402

SPACING = 2.35


def aim(obj, at):
    obj.rotation_euler = (Vector(at) - obj.location).to_track_quat('-Z', 'Y').to_euler()


def link(obj, collection):
    collection.objects.link(obj)
    return obj


def area(collection, name, location, at, size, power, colour=(1, 1, 1)):
    lamp = bpy.data.lights.new(name, 'AREA')
    lamp.size, lamp.energy, lamp.color = size, power, colour
    obj = link(bpy.data.objects.new(name, lamp), collection)
    obj.location = location
    aim(obj, at)


def camera(collection, name, location, at, lens):
    data = bpy.data.cameras.new(name)
    data.lens = lens
    obj = link(bpy.data.objects.new(name, data), collection)
    obj.location = location
    target = link(bpy.data.objects.new(name + " target", None), collection)
    target.location = at
    target.empty_display_size = 0.2
    track = obj.constraints.new('TRACK_TO')
    track.target, track.track_axis, track.up_axis = target, 'TRACK_NEGATIVE_Z', 'UP_Y'
    return obj


def panel(collection, name, x, z):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)], [], [(0, 1, 2, 3)])
    uv = mesh.uv_layers.new()
    for loop, spot in zip(uv.data, ((0, 0), (1, 0), (1, 1), (0, 1))):
        loop.uv = spot
    obj = link(bpy.data.objects.new(name, mesh), collection)
    obj.location, obj.rotation_euler = (x, 0, z), (math.pi / 2, 0, 0)
    return obj


def build(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = "Fractal Panes"
    # Opens in EEVEE, which runs on any card. Switch to Cycles for finer light.
    scene.render.engine = 'BLENDER_EEVEE'
    scene.eevee.taa_samples, scene.eevee.taa_render_samples = 16, 64
    scene.cycles.device = 'GPU'
    scene.cycles.samples, scene.cycles.use_denoising = 128, True
    scene.cycles.preview_samples, scene.cycles.use_preview_denoising = 32, True
    scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
    scene.view_settings.view_transform = 'AgX'
    scene.frame_end = 96

    world = scene.world = bpy.data.worlds.new("Studio")
    if world.node_tree is None:
        world.use_nodes = True
    back = next(n for n in world.node_tree.nodes if n.type == 'BACKGROUND')
    sky = world.node_tree.nodes.new("ShaderNodeTexGradient")
    ramp = world.node_tree.nodes.new("ShaderNodeValToRGB")
    where = world.node_tree.nodes.new("ShaderNodeTexCoord")
    turn = world.node_tree.nodes.new("ShaderNodeMapping")
    turn.inputs["Rotation"].default_value = (0, math.pi / 2, 0)
    turn.inputs["Location"].default_value = (0.5, 0, 0)
    turn.inputs["Scale"].default_value = (0.5, 0.5, 0.5)
    for a, b in ((where.outputs["Generated"], turn.inputs[0]), (turn.outputs[0], sky.inputs[0]),
                 (sky.outputs["Fac"], ramp.inputs[0]), (ramp.outputs[0], back.inputs[0])):
        world.node_tree.links.new(a, b)
    ramp.color_ramp.elements[0].color = (0.004, 0.005, 0.010, 1)
    ramp.color_ramp.elements[1].color = (0.10, 0.12, 0.165, 1)

    gallery = bpy.data.collections.new("Gallery")
    curved = bpy.data.collections.new("Curved Hulls")
    for collection in (gallery, curved):
        scene.collection.children.link(collection)

    materials = {}
    for i, (name, recipe) in enumerate(list(core.presets().items())[:8]):     # the rest are for laying over a hull of your own
        stack = core.create(name, recipe)
        materials[name] = stack.material
        x, z = (i % 4 - 1.5) * SPACING, (0.5 - i // 4) * SPACING
        panel(gallery, name, x, z).data.materials.append(stack.material)
        if recipe["base"].get("Behind") == "See-through":
            # Cycles hides lamps from the camera, even through glass, so light these with a glowing board.
            board = panel(gallery, name + " light box", x, z)
            board.location.y, board.scale = 0.25, (0.93, 0.93, 1)
            glow = bpy.data.materials.new(name + " light box")
            if glow.node_tree is None:
                glow.use_nodes = True
            glow.node_tree.nodes.clear()
            lamp = glow.node_tree.nodes.new("ShaderNodeEmission")
            lamp.inputs["Color"].default_value = (1, 0.93, 0.82, 1)
            lamp.inputs["Strength"].default_value = 1.6 if name == "Cathedral" else 0.12
            out = glow.node_tree.nodes.new("ShaderNodeOutputMaterial")
            glow.node_tree.links.new(lamp.outputs[0], out.inputs["Surface"])
            board.data.materials.append(glow)
    area(gallery, "Softbox", (0, -11, 9), (0, 0, 0), 9, 1500)
    area(gallery, "Key", (-9, -5, 6), (0, 0, 0), 3, 1300, (1, 0.94, 0.86))
    area(gallery, "Fill", (8, -7, -1), (0, 0, 0), 4, 250, (0.8, 0.88, 1))
    eye = camera(gallery, "Gallery Camera", (-3.2, -13, 1.5), (0, 0, 0), 46)
    # A slow slide past the glass: depth shows best in motion.
    for frame, x, z in ((1, -3.2, 1.5), (49, 3.2, -0.8), (97, -3.2, 1.5)):
        eye.location.x, eye.location.z = x, z
        eye.keyframe_insert("location", frame=frame)

    away = Vector((30, 0, 0))
    shapes = []
    bpy.ops.mesh.primitive_uv_sphere_add(segments=128, ring_count=64)
    shapes.append((bpy.context.object, "Pod", (0, 0, 0), (1.9, 0.9, 0.62), "Starship Nacre", 0))
    bpy.ops.mesh.primitive_torus_add(major_segments=160, minor_segments=64, major_radius=1.0, minor_radius=0.36)
    shapes.append((bpy.context.object, "Ring", (-3.5, 0.6, 0.1), (1, 1, 1), "Hull Circuitry", 1))
    bpy.ops.mesh.primitive_uv_sphere_add(segments=128, ring_count=64)
    shapes.append((bpy.context.object, "Orb", (3.3, 0.5, 0), (1, 1, 1), "Gilded Lace", 1))
    for obj, name, spot, scale, preset, mode in shapes:
        obj.name = obj.data.name = name
        for old in list(obj.users_collection):
            old.objects.unlink(obj)
        curved.objects.link(obj)
        obj.location, obj.scale = away + Vector(spot), scale
        for face in obj.data.polygons:
            face.use_smooth = True
        obj.data.materials.append(materials[preset])
    bpy.data.objects["Ring"].rotation_euler = (1.1, 0.25, 0)
    area(curved, "Hull Key", away + Vector((-5, -5, 6)), away, 3, 800, (1, 0.94, 0.86))
    area(curved, "Hull Rim", away + Vector((5, 4, 4)), away, 3, 700, (0.75, 0.86, 1))
    area(curved, "Hull Fill", away + Vector((4, -7, -2)), away, 4, 160)
    camera(curved, "Hull Camera", away + Vector((0, -11.5, 3.2)), away, 41)

    scene.camera = eye
    scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(Path(path).resolve()), compress=True)


build(sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "fractal_panes_showcase.blend")
