"""Finds where GPU and CPU renders part ways: controls, finishes, fractals, then whole presets.

Build the test file, then render it on a machine with an NVIDIA card:

    blender -b --factory-startup --python blender/tests/diagnose_gpu.py -- build grids.blend
    blender -b grids.blend --python blender/tests/diagnose_gpu.py

Add "-- cpu" to the second to compare the CPU with itself.
"""
import math
import sys
import time
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fractal_panes import core  # noqa: E402

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def grid(title, mats, cols, cell=32):
    """A scene of square tiles, one material each."""
    rows = math.ceil(len(mats) / cols)
    s = bpy.data.scenes.new(title)
    core.enable_osl(s)
    s["tiles"], s["cols"], s["cell"] = [n for n, _ in mats], cols, cell
    s.cycles.samples, s.cycles.use_denoising = 128, False
    s.render.resolution_x, s.render.resolution_y = cols * cell, rows * cell
    s.render.image_settings.file_format = 'OPEN_EXR'
    lens = bpy.data.cameras.new("c")
    lens.type, lens.ortho_scale = 'ORTHO', 2 * max(cols, rows)
    s.camera = bpy.data.objects.new("c", lens)
    s.camera.location = (0, 0, 5)
    s.collection.objects.link(s.camera)
    s.world = bpy.data.worlds.new("w")
    s.world.use_nodes = True
    back = next(n for n in s.world.node_tree.nodes if n.type == 'BACKGROUND')
    back.inputs[0].default_value = (0.5, 0.5, 0.5, 1)
    lamp = bpy.data.lights.new("l", 'AREA')
    lamp.size, lamp.energy = 2, 600
    light = bpy.data.objects.new("l", lamp)
    light.location = (-6, -5, 6)
    light.rotation_euler = (-light.location).to_track_quat('-Z', 'Y').to_euler()
    s.collection.objects.link(light)
    for i, (name, make) in enumerate(mats):
        mesh = bpy.data.meshes.new(name)
        x, y = 2 * (i % cols) - cols + 1, rows - 1 - 2 * (i // cols)
        mesh.from_pydata([(-.95, -.95, 0), (.95, -.95, 0), (.95, .95, 0), (-.95, .95, 0)], [], [(0, 1, 2, 3)])
        mesh.uv_layers.new()
        mesh.materials.append(make())
        tile = bpy.data.objects.new(name, mesh)
        tile.location = (x, y, 0)
        s.collection.objects.link(tile)


def shot(s, device):
    s.cycles.device = device
    s.render.filepath = f"/tmp/fp_{device}.exr"
    start = time.time()
    bpy.ops.render.render(scene=s.name, write_still=True)
    took = time.time() - start
    image = bpy.data.images.load(s.render.filepath, check_existing=False)
    pixels = np.array(image.pixels, dtype=np.float32).reshape(image.size[1], image.size[0], 4)[..., :3]
    bpy.data.images.remove(image)
    return pixels, took


def compare(first):
    for s in [s for s in bpy.data.scenes if "tiles" in s]:
        (g, t0), (_, t1), (c, t2) = shot(s, first), shot(s, first), shot(s, 'CPU')
        print(f"RESULT == {s.name}: {first} {t0:.1f}s then {t1:.1f}s, CPU {t2:.1f}s", flush=True)
        cell, cols = s["cell"], s["cols"]
        for i, name in enumerate(s["tiles"]):
            x, y = (i % cols) * cell, g.shape[0] - cell - (i // cols) * cell
            a, b = (p[y + 3:y + cell - 3, x + 3:x + cell - 3] for p in (g, c))
            print(f"RESULT {name:20s} {a.mean():.4f} against {b.mean():.4f}, ratio {a.mean() / b.mean():.3f}, "
                  f"per pixel {np.abs(a - b).mean() / b.mean():.3f}", flush=True)


def raw(code):
    def f():
        m=bpy.data.materials.new('m'); m.use_nodes=True; t=m.node_tree; t.nodes.clear(); o=t.nodes.new('ShaderNodeOutputMaterial'); n=t.nodes.new('ShaderNodeScript'); x=bpy.data.texts.new('a.osl'); x.write('#include "stdcycles.h"\n'+code); n.script=x; core._compile(n); t.links.new(n.outputs[0],o.inputs[0]); return m
    return f
def nat(**k):
    def f():
        m=bpy.data.materials.new('m'); m.use_nodes=True; p=next(n for n in m.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
        for a,b in k.items(): p.inputs[a].default_value=b
        return m
    return f
T='vector T=normalize(cross(N,vector(0,1,0)));'
def build(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ctl=[('native diffuse',nat(Metallic=0,Roughness=1)),('native metal',nat(Metallic=1,Roughness=.25)),
     ('osl diffuse',raw('shader a(output closure color S=0){S=0.8*diffuse(N);}')),
     ('osl ggx r.0625',raw('shader a(output closure color S=0){'+T+'S=0.8*microfacet("ggx",N,T,.0625,.0625,0.0,0);}')),
     ('osl ggx r.001',raw('shader a(output closure color S=0){'+T+'S=0.8*microfacet("ggx",N,T,.001,.001,0.0,0);}')),
     ('osl ggx r.36',raw('shader a(output closure color S=0){'+T+'S=0.8*microfacet("ggx",N,T,.36,.36,0.0,0);}')),
     ('osl emission',raw('shader a(output closure color S=0){S=0.8*emission();}')),
     ('osl transparent',raw('shader a(output closure color S=0){S=0.8*transparent();}'))]
    grid('controls',ctl,4)
    W={f'Color {k}':(.8,.8,.8) for k in 'ABC'}
    fin=lambda n,extra={},**top: (lambda: core.create(n,{'surface':{'Gloss':0,**top},'base':{'Color':(.2,.2,.2)},'panes':[{'Coverage':'Full Sheet','Shadow':0,'Finish':n,**W,**extra}]}).material)
    f=[(n,fin(n,{'Etch':0})) for n in core.FINISHES]+[('Metal+gloss',fin('Metal Leaf',{'Etch':0},Gloss=1)),('Enamel+shadow',fin('Enamel',{'Shadow':.5})),('Metal lines etch',fin('Metal Leaf',{'Coverage':'Lines','Etch':.5}))]
    grid('finishes',f,5)
    sty=[(n,(lambda n=n: core.create(n,{'surface':{'Gloss':0},'panes':[{'Style':n,'Coverage':'Full Sheet','Finish':'Light','Glow':1}]}).material)) for _,n,*_ in core.STYLES]
    grid('styles',sty,4,48)
    sheer = lambda count, **v: (lambda: core.create('stress', {'base': {'Metallic': 0.5}, 'panes': [
        {'Coverage': 'Full Sheet', 'Opacity': 0.3, 'Depth': 0.1 * i, 'Shadow': 0, **v} for i in range(count)]}).material)
    grid('stress', [('8 metal', sheer(8, Metallic=1)), ('8 enamel', sheer(8)), ('4 enamel+pearl', sheer(4, Pearl=1)),
                    ('8 enamel+pearl', sheer(8, Pearl=1))], 4)
    for n in core.presets(): grid(n,[(n,lambda: core.create(n,core.presets()[n]).material)],1,96)
    for s in [s for s in bpy.data.scenes if 'tiles' not in s]:
        bpy.data.scenes.remove(s)
    bpy.ops.wm.save_as_mainfile(filepath=str(Path(path).resolve()), compress=True)


if args[:1] == ["build"]:
    build(args[1])
elif args[:1] == ["cpu"]:
    compare('CPU')
else:
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = 'OPTIX'
    prefs.get_devices()
    for device in prefs.devices:
        device.use = device.type == 'OPTIX'
    compare('GPU')
