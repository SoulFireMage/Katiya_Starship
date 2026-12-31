import bpy,sys,math,time
from mathutils import Matrix,Vector
def setup(pkg):
    for k in [k for k in sys.modules if k.startswith("fractal_panes")]: del sys.modules[k]
    sys.path.insert(0,pkg); from fractal_panes import core; sys.path.pop(0)
    bpy.ops.wm.read_factory_settings(use_empty=True); s=bpy.context.scene
    st=core.create("t",{"slab":{"IOR":1.0,"Density":0},"surface":{"Gloss":0},"panes":[{"Style":"Mandelbrot","Scale":1,"Centre":(0,0,0),"Iterations":100,"Coverage":"Full Sheet","Finish":"Light","Glow":1,"Shadow":0,"Bands":1.5,"Color A":(.02,.05,.3),"Color B":(1,.75,.3),"Color C":(.5,.05,.25)}]})
    bpy.ops.mesh.primitive_plane_add(size=2,location=(-3.5,0,1.2),rotation=(math.pi/2,0,0)); o=bpy.context.object; o.data.materials.append(st.material); bpy.context.view_layer.update()
    c=bpy.data.cameras.new("c"); c.sensor_width=c.lens=36; c.clip_start=1e-7; co=bpy.data.objects.new("c",c); s.collection.objects.link(co); s.camera=co
    s.render.image_settings.file_format='PNG'; s.cycles.use_denoising=False
    return s,o,co
def go(s,o,co,w,n,p,x=-0.743643887,y=0.131825904):
    s.render.resolution_x=s.render.resolution_y=n; co.matrix_world=o.matrix_world@Matrix.Translation((x,y,w)); s.render.filepath=p; t=time.time(); bpy.ops.render.render(write_still=True); print("SEA",p,round(time.time()-t,1),flush=True)
if __name__=="__main__":
    pkg,out=sys.argv[-2:]; s,o,co=setup(pkg); s.render.engine='CYCLES'; s.cycles.device='CPU'; s.cycles.samples=16
    for k,w in enumerate((1e-3,1e-4,2e-5)): go(s,o,co,w,300,out+f"{k}.png")
