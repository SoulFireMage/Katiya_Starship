"""Finds where GPU and CPU renders part ways: controls, finishes, fractals, then whole presets.

    blender -b --factory-startup --python blender/tests/diagnose_gpu.py

Add "-- --cpu" to compare the CPU with itself, which shows the noise floor.
"""
import sys,time,math
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import bpy,numpy as np
from mathutils import Vector
from fractal_panes import core
GPU='--cpu' not in sys.argv
def dev():
    p=bpy.context.preferences.addons['cycles'].preferences; p.compute_device_type='OPTIX'; p.get_devices()
    for d in p.devices: d.use=d.type=='OPTIX'
def scene(cols,rows,cell=32):
    bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.preferences.addon_enable(module='cycles')
    if GPU: dev()
    s=bpy.context.scene; core.enable_osl(s); s.cycles.samples=128; s.cycles.use_denoising=False
    s.render.resolution_x=cols*cell; s.render.resolution_y=rows*cell; s.render.image_settings.file_format='OPEN_EXR'
    c=bpy.data.cameras.new('c'); c.type='ORTHO'; c.ortho_scale=2*max(cols,rows); o=bpy.data.objects.new('c',c); o.location=(0,0,5); s.collection.objects.link(o); s.camera=o
    w=s.world=bpy.data.worlds.new('w'); w.use_nodes=True; next(n for n in w.node_tree.nodes if n.type=='BACKGROUND').inputs[0].default_value=(.5,.5,.5,1)
    l=bpy.data.lights.new('l','AREA'); l.size=2; l.energy=600; lo=bpy.data.objects.new('l',l); lo.location=(-6,-5,6); lo.rotation_euler=(-lo.location).to_track_quat('-Z','Y').to_euler(); s.collection.objects.link(lo)
    return s
def shot(s,d):
    s.cycles.device=d; s.render.filepath='/tmp/x_'+d+'.exr'; t=time.time(); bpy.ops.render.render(write_still=True); t=time.time()-t
    i=bpy.data.images.load(s.render.filepath,check_existing=False); a=np.array(i.pixels,dtype=np.float32).reshape(i.size[1],i.size[0],4)[...,:3]; bpy.data.images.remove(i); return a,t
def grid(title,mats,cols,cell=32):
    rows=math.ceil(len(mats)/cols); s=scene(cols,rows,cell); made=[(n,f()) for n,f in mats]
    for i,(n,m) in enumerate(made):
        bpy.ops.mesh.primitive_plane_add(size=1.9,location=(2*(i%cols)-cols+1,rows-1-2*(i//cols),0)); bpy.context.object.data.materials.append(m)
    g,t1=shot(s,'GPU') if GPU else shot(s,'CPU'); c,t2=shot(s,'CPU')
    print(f'RESULT == {title}: gpu {t1:.1f}s cpu {t2:.1f}s',flush=True)
    for i,(n,m) in enumerate(made):
        x=(i%cols)*cell; y=(rows-1-i//cols)*cell; a=g[y+3:y+cell-3,x+3:x+cell-3]; b=c[y+3:y+cell-3,x+3:x+cell-3]
        print(f'RESULT {n:28s} gpu {a.mean():.4f} cpu {b.mean():.4f} ratio {a.mean()/max(b.mean(),1e-6):.3f} pixdiff {np.abs(a-b).mean()/max(b.mean(),1e-6):.3f}',flush=True)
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
for n in ('Poincare Engine','Gilded Lace'): grid(n,[(n,lambda: core.create(n,core.presets()[n]).material)],1,96)
