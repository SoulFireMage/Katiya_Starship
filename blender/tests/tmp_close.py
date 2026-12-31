import bpy,time,io,base64
from mathutils import Matrix
from PIL import Image,ImageDraw
cols=[("old","CUDA"),("new","CUDA"),("old","OPTIX"),("new","OPTIX"),("new","EEVEE")]
rows=[("Poincare Engine",.50636594,.30156906,2e-4),("Poincare Engine",.50636594,.30156906,3e-5),("Frost",.30018344,.19981656,3e-5),("Frost",.30018344,.19981656,6e-6)]
sheet=Image.new("RGB",(300*5,300*4))
for ci,(f,dev) in enumerate(cols):
    bpy.ops.wm.open_mainfile(filepath={"old":"/tmp/old.blend","new":"/w/blender/fractal_panes_showcase.blend"}[f])
    s=bpy.context.scene; r=s.render
    if dev=="EEVEE": r.engine='BLENDER_EEVEE'; s.eevee.taa_render_samples=32
    else:
        r.engine='CYCLES'; s.cycles.device='GPU'; s.cycles.samples=128
        p=bpy.context.preferences.addons["cycles"].preferences; p.compute_device_type=dev; p.refresh_devices()
        for d in p.devices: d.use=d.type==dev
    c=bpy.data.cameras.new("c"); c.sensor_width=c.lens=36; c.clip_start=1e-6; co=bpy.data.objects.new("c",c); s.collection.objects.link(co); s.camera=co
    r.resolution_x=r.resolution_y=900; r.image_settings.file_format='PNG'
    for ri,(n,x,y,w) in enumerate(rows):
        o=next(o for o in bpy.data.objects if o.name==n); co.matrix_world=o.matrix_world@Matrix.Translation((x,y,w))
        r.filepath="/tmp/x.png"; t=time.time(); bpy.ops.render.render(write_still=True); print("first",f,dev,n,w,round(time.time()-t,1),flush=True)
        sheet.paste(Image.open("/tmp/x.png").convert("RGB").crop((300,300,600,600)),(300*ci,300*ri))
b=io.BytesIO(); sheet.save(b,"JPEG",quality=85); t=base64.b64encode(b.getvalue()).decode()
for i in range(0,len(t),3000): print("first IMG",t[i:i+3000])
