"""Time every preset on a graphics card, in EEVEE and in Cycles, and compare the pictures.

    blender -b --factory-startup --python blender/tests/check_gpu.py -- [device] [out folder] [preset ...]

Also runs under Blender from PyPI: python check_gpu.py -- CUDA /tmp/out
device is CUDA, OPTIX, HIP, METAL, ONEAPI or CPU. "first" includes the start-up wait; "again" does not.
"""
import math
import sys
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fractal_panes import core  # noqa: E402

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
device, folder = (args + ["CUDA", "/tmp/fractal_panes"][len(args):])[:2]
wanted = args[2:]


def stage(engine):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.world = bpy.data.worlds.new("w")
    if scene.world.node_tree is None:
        scene.world.use_nodes = True
    next(n for n in scene.world.node_tree.nodes if n.type == 'BACKGROUND').inputs[0].default_value = (.1, .12, .16, 1)
    camera = bpy.data.cameras.new("c")
    camera.lens = 90
    things = [(camera, (-2.2, -6, 1))]
    for spot, energy in (((-3, -5, 5), 700), ((5, -3, 2), 300)):
        lamp = bpy.data.lights.new("l", 'AREA')
        lamp.energy, lamp.size = energy, 3
        things.append((lamp, spot))
    for data, spot in things:
        obj = bpy.data.objects.new(data.name, data)
        scene.collection.objects.link(obj)
        obj.location = spot
        obj.rotation_euler = (-Vector(spot)).to_track_quat('-Z', 'Y').to_euler()
        if data == camera:
            scene.camera = obj
    scene.render.resolution_x = scene.render.resolution_y = 960
    scene.render.engine = engine
    if engine == 'CYCLES':
        scene.cycles.samples, scene.cycles.use_denoising = 64, False
        if device != 'CPU':
            prefs = bpy.context.preferences.addons["cycles"].preferences
            prefs.compute_device_type = device
            prefs.refresh_devices()
            for card in prefs.devices:
                card.use = card.type == device
            if not any(card.use for card in prefs.devices):
                raise SystemExit(f"No {device} device here")
            scene.cycles.device = 'GPU'
    else:
        scene.eevee.taa_render_samples = 32
    return scene


def plate(material, y=0.0):
    mesh = bpy.data.meshes.new("p")
    mesh.from_pydata([(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)], [], [(0, 1, 2, 3)])
    mesh.materials.append(material)
    obj = bpy.data.objects.new("p", mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.location.y, obj.rotation_euler.x = y, math.pi / 2


def glowing(strength):
    material = bpy.data.materials.new("light box")
    if material.node_tree is None:
        material.use_nodes = True
    nodes = material.node_tree.nodes
    nodes.clear()
    lamp, out = nodes.new("ShaderNodeEmission"), nodes.new("ShaderNodeOutputMaterial")
    lamp.inputs["Strength"].default_value = strength
    material.node_tree.links.new(lamp.outputs[0], out.inputs[0])
    return material


def shoot(scene, path):
    scene.render.filepath = str(path)
    started = time.time()
    bpy.ops.render.render(write_still=True)
    return time.time() - started


Path(folder).mkdir(parents=True, exist_ok=True)
for engine in ('BLENDER_EEVEE', 'CYCLES'):      # so the first preset is not charged for the engine's own start-up
    scene = stage(engine)
    plate(glowing(1))
    print(f"{engine:14} empty scene: {shoot(scene, Path(folder) / 'empty.png'):6.1f}s", flush=True)
for name, recipe in core.presets().items():
    if wanted and name not in wanted:
        continue
    pictures = []
    for engine in ('BLENDER_EEVEE', 'CYCLES'):
        scene = stage(engine)
        if recipe["base"].get("Behind") == "See-through":
            plate(glowing(1.6 if name == "Cathedral" else 0.12), 0.25)
        plate(core.create(name, recipe).material)
        path = Path(folder) / f"{name.replace(' ', '')}_{engine[-6:].strip('_').lower()}.png"
        first, again = shoot(scene, path), shoot(scene, path)
        image = bpy.data.images.load(str(path))
        pictures.append(np.array(image.pixels[:]).reshape(-1, 4)[:, :3])
        print(f"{engine:14} {name:16} first {first:6.1f}s  again {again:5.1f}s", flush=True)
    print(f"{'':14} {name:16} EEVEE is {pictures[0].mean() / pictures[1].mean():.2f}x as bright as Cycles", flush=True)
