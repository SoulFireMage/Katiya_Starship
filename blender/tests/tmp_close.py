import sys,bpy,io,base64
sys.path.insert(0,"/w/blender/tests"); import tmp_sea as sea
from PIL import Image
cols=[("/nofix","CUDA"),("/w/blender","CUDA"),("/nofix","OPTIX"),("/w/blender","OPTIX"),("/w/blender","EEVEE")]
W=(3e-4,6e-5,2e-5); sheet=Image.new("RGB",(1500,900))
for ci,(pkg,dev) in enumerate(cols):
    s,o,co=sea.setup(pkg); s.cycles.samples=128; s.eevee.taa_render_samples=32
    if dev=="EEVEE": s.render.engine='BLENDER_EEVEE'
    else:
        s.render.engine='CYCLES'; s.cycles.device='GPU'; p=bpy.context.preferences.addons["cycles"].preferences; p.compute_device_type=dev; p.refresh_devices()
        for d in p.devices: d.use=d.type==dev
    for ri,w in enumerate(W):
        sea.go(s,o,co,w,900,"/tmp/x.png"); print("first",pkg,dev,w,flush=True); sheet.paste(Image.open("/tmp/x.png").convert("RGB").crop((300,300,600,600)),(300*ci,300*ri))
b=io.BytesIO(); sheet.save(b,"JPEG",quality=88); t=base64.b64encode(b.getvalue()).decode()
for i in range(0,len(t),3000): print("first IMG",t[i:i+3000])
