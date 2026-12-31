"""Renders the showcase on the CPU and through OptiX, then compares pictures and times.

    blender -b blender/fractal_panes_showcase.blend --python-exit-code 1 --python blender/tests/check_gpu.py
"""
import tempfile
import time
from pathlib import Path

import bpy
import numpy as np

scene = bpy.context.scene
prefs = bpy.context.preferences.addons["cycles"].preferences
prefs.compute_device_type = 'OPTIX'
prefs.get_devices()
cards = [d for d in prefs.devices if d.type == 'OPTIX']
if not cards:
    raise SystemExit("No OptiX device found")
for device in prefs.devices:
    device.use = device.type == 'OPTIX'
print("RESULT card:", cards[0].name)

scene.render.resolution_percentage = 50
scene.cycles.samples, scene.cycles.use_denoising = 64, False
scene.render.image_settings.file_format = 'OPEN_EXR'
worst = 0
with tempfile.TemporaryDirectory() as folder:
    for camera in ("Gallery Camera", "Hull Camera"):
        scene.camera = bpy.data.objects[camera]
        shots = {}
        for device in ('GPU', 'GPU', 'CPU'):      # the first GPU pass also compiles kernels
            scene.cycles.device = device
            scene.render.filepath = str(Path(folder) / f"{device}.exr")
            start = time.time()
            bpy.ops.render.render(write_still=True)
            print(f"RESULT {camera} {device}: {time.time() - start:.1f}s")
            image = bpy.data.images.load(scene.render.filepath, check_existing=False)
            pixels = np.array(image.pixels, dtype=np.float32).reshape(image.size[1], image.size[0], 4)[..., :3]
            bpy.data.images.remove(image)
            # Average 12x12 blocks, so sampling noise does not count as disagreement.
            shots[device] = np.clip(pixels, 0, 4).reshape(45, 12, 80, 12, 3).mean(axis=(1, 3))
        gap = float(np.abs(shots['GPU'] - shots['CPU']).mean() / shots['CPU'].mean())
        worst = max(worst, gap)
        print(f"RESULT {camera} mean difference: {gap:.2%}, brightness GPU {shots['GPU'].mean():.4f} CPU {shots['CPU'].mean():.4f}")
if worst > 0.05:
    raise SystemExit("GPU and CPU disagree")
print("RESULT OK")
