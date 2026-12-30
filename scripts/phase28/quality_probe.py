"""Private qualification only. No high-resolution graph is accepted at a customer endpoint."""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid

from PIL import Image, ImageChops, ImageStat

def sample():
    rows = subprocess.check_output(["nvidia-smi","--query-gpu=uuid,memory.used,temperature.gpu,power.draw",
                                    "--format=csv,noheader,nounits"],text=True,timeout=8).strip().splitlines()
    assert len(rows)==1
    device, *values = rows[0].split(", ")
    assert device==expected
    return list(map(float,values))+[int(Path("/sys/fs/cgroup/memory.current").read_text()),
                                    max(0, free-shutil.disk_usage("/workspace").free)]

def measure(label, operation, run, **settings):
    peak=sample()
    assert peak[1]<82 and time.monotonic()<deadline
    stop=threading.Event()
    def watcher():
        while not stop.wait(.32):
            try:
                peak[:]=map(max,peak,sample())
                if peak[1] >= 82:
                    stop.set()
            except Exception:
                stop.set()
    watch=threading.Thread(target=watcher,daemon=True)
    watch.start()
    start=time.monotonic()
    def check():
        if stop.is_set() or time.monotonic()>min(start+180,deadline):
            raise InterruptedError
    row=dict(label=label,operation=operation,**settings)
    try:
        im=run(check,row)
        check()
        seconds=time.monotonic()-start
        raw=studio.png(im)
        with Image.open(io.BytesIO(raw)) as decoded:
            decoded.load()
            assert decoded.size==im.size
        row.update(state="complete",seconds=round(seconds,3),size=im.size,bytes=len(raw),
                   full_sha256=hashlib.sha256(raw).hexdigest())
        if max(im.size)>2048:
            # Keep full-size windows for inspection without streaming a 250 MiB
            # artifact through a controller. The browser pilot exports originals.
            crop=im.crop((im.width//2-512,im.height//2-512,im.width//2+512,im.height//2+512))
            row["center_crop_only"]=True
            if operation=="native":
                overview=im.copy()
                overview.thumbnail((1024,1024),Image.Resampling.LANCZOS)
                mini=studio.png(overview)
                row["overview_sha256"]=hashlib.sha256(mini).hexdigest()
                report["images"][label+"-overview"]=base64.b64encode(mini).decode()
            raw=studio.png(crop)
        row["sha256"]=hashlib.sha256(raw).hexdigest()
        report["images"][label]=base64.b64encode(raw).decode()
        return im
    except Exception as exc:
        import traceback
        row["location"]=[str(frame.lineno)+":"+frame.name for frame in traceback.extract_tb(exc.__traceback__)[-4:]]
        row.update(state="failed",error=type(exc).__name__,seconds=round(time.monotonic()-start,3))
        return None
    finally:
        stop.set()
        watch.join(10)
        row.update(peak_mib_c_w=peak[:3],peak_ram_bytes=peak[3],temp_volume_delta_bytes=peak[4],
                   with_encode_seconds=round(time.monotonic()-start,3))
        report["runs"].append(row)

def generate(model,w,h,prompt,seed,steps):
    def generate_one(check,row):
        import creator_image_models as extra
        if model in extra.PINS:
            if q.resident != model:
                q.unload({})
                q.verify(studio.FLUX)
                extra.links(app,model,q.verified)
            g=extra.graph(app,model,w,h,prompt,seed,compact=board=="RTX 5080")
        else:
            g=None
        if g is None and q.resident != model:
            q.unload({})
            q.verify(model)
        if g is None:
            _,g=app._comfy_workflow(dict(model_id=model,workflow="text_to_image",width=1024,height=1024,
                                     prompt=prompt,seed=seed,steps=steps,cfg=7,negative_prompt=""))
        assert w*h<=4096**2 and w%64==0 and h%64==0 and min(w,h)>=512
        for node in (("66","62") if model==studio.FLUX else () if model in extra.PINS else ("5",)):
            g[node]["inputs"].update(width=w,height=h)
        if max(w,h)>1024:
            decoder=g["65" if model==studio.FLUX else "8"]
            decoder["class_type"]="VAEDecodeTiled"
            decoder["inputs"].update(tile_size=512,overlap=64,temporal_size=64,temporal_overlap=8)
        name="quality-"+uuid.uuid4().hex
        g["9"]["inputs"]["filename_prefix"]=name
        pid=q.call("/prompt",{"prompt":g,"client_id":uuid.uuid4().hex})["prompt_id"]
        try:
            while True:
                check()
                data=q.call("/history/"+pid).get(pid)
                if data:
                    assert data["status"]["status_str"]=="success"
                    file,=data["outputs"]["9"]["images"]
                    assert file["type"]=="output" and not file["subfolder"] and file["filename"].startswith(name+"_")
                    with studio.media.open_owned(app.COMFY_BASE,"output",file["filename"]) as src:
                        result=studio.decode(src.read(studio.MAX_ASSET+1))
                    assert result.size==(w,h)
                    q.resident=model
                    return result
                time.sleep(.25)
        except InterruptedError:
            q.call("/interrupt",{"prompt_id":pid})
            raise
    return generate_one

os.environ.update(CORESOME_COMFY_PROFILE="image",CORESOME_APPLICATION_KIND="comfyui")
report=dict(runs=[],images={},exact_gpu=True)
deadline=time.monotonic()+500
free=shutil.disk_usage("/workspace").free
assert free>3*1024**3
with tempfile.TemporaryDirectory(dir="/workspace") as folder:
    for name,content in helpers.items():
        (Path(folder)/name).write_text(content)
    sys.path.insert(0,folder)
    import application_server as app
    import image_studio as studio
    while not app._healthy() and time.monotonic()<deadline-420:
        time.sleep(2)
    assert app._healthy()
    q=studio.Store(app.COMFY_BASE,app,models)
    if mode=="models":
        import creator_image_models as extra
        for model in (extra.ZIMAGE,extra.BASE):
            for name in ("perfume","portrait","beach","architecture","typography"):
                if time.monotonic()>deadline-(105 if model==extra.BASE else 60):
                    break
                prompt,seed=corpus[name]
                steps=50 if model==extra.BASE else 9
                im=measure(model+"-"+name,"native",generate(model,1024,1024,prompt,seed,steps),
                           model=model,prompt=prompt,seed=seed,steps=steps,
                           weights="FP8 e4m3fn" if board=="RTX 5080" else "BF16")
                ceiling=23000 if board=="RTX 4090" else 15750
                if im is None or report["runs"][-1]["peak_mib_c_w"][0]>ceiling:
                    break
    if mode=="resolve":
        import physical
        physical.run(app,studio,q,archive,measure,board,deadline)
    if mode in ("native","matrix"):
        for model in models:
            for w,h in [(1536,1536),(1536,1024),(1024,1536),(2048,2048)]:
                if time.monotonic()>=deadline-60:
                    break
                prompt,seed=corpus["perfume"]
                steps=4 if model==studio.FLUX else 25
                im=measure(model+"-%dx%d"%(w,h),"native",generate(model,w,h,prompt,seed,steps),
                           model=model,prompt=prompt,seed=seed,steps=steps)
                if im is None:
                    break
    elif mode=="framing":
        # Matched fields at roughly one, two and four megapixels. The 5080
        # still-life ladder lost coherent edges above 2048 square. Do not
        # push to the failed 3K/4K rungs on additional production boards.
        shapes=[(768,768),(1216,832),(832,1216),(1856,1216),(1216,1856),
                (2048,1344),(1344,2048),(2496,1664),(1664,2496)]
        if board in ("RTX 4080","RTX 4080 SUPER"):
            shapes.append((2560,2560))
        for w,h in shapes:
            if time.monotonic()>deadline-100:
                break
            prompt,seed=corpus["perfume"]
            im=measure("frame-%dx%d"%(w,h),"native",generate(studio.FLUX,w,h,prompt,seed,4),
                       model=studio.FLUX,prompt=prompt,seed=seed,steps=4)
            row=report["runs"][-1]
            if im is None or row["peak_mib_c_w"][0]>15500 or row["seconds"]>95:
                break
    elif mode=="corpus":
        for label,(prompt,seed) in corpus.items():
            im=measure(label,"native",generate(models[0],1024,1024,prompt,seed,4),
                       model=models[0],prompt=prompt,seed=seed,steps=4)
            if im is None:
                break
        # The single-subject benchmark disqualified SDXL at the previous
        # rung. Only the distilled 4B model passed the 2048 composition check.
        for n in (2560,3072,4096):
            if im is None or time.monotonic()>deadline-180:
                break
            prompt,seed=corpus["perfume"]
            im=measure("klein-%d"%n,"native",generate(studio.FLUX,n,n,prompt,seed,4),
                       model=studio.FLUX,prompt=prompt,seed=seed,steps=4)
            last=report["runs"][-1]
            if im is None or last["peak_mib_c_w"][0]>15500 or last["seconds"]>95:
                break
    if mode in ("enhance","matrix") and time.monotonic()<deadline-65:
        q.unload({})
        photo=Image.open(io.BytesIO(base64.b64decode(archive))).convert("RGBA")
        assert photo.size==(1024,775)
        bad=io.BytesIO()
        photo.convert("RGB").resize((512,388),Image.Resampling.LANCZOS).save(bad,format="JPEG",quality=30)
        low=Image.open(io.BytesIO(bad.getvalue())).convert("RGBA")
        wide=photo.crop((0,100,1024,676))
        square=photo.crop((125,0,900,775)).resize((1024,1024),Image.Resampling.LANCZOS)
        sources=[(1024,45,low),(1024,100,low),(2048,45,photo),(4096,45,photo),
                 (4096,100,photo),(8192,45,photo),(8192,100,photo),(7680,45,wide),
                 (7680,45,wide.transpose(Image.Transpose.ROTATE_90)),(8192,45,square)]
        for idx,(edge,strength,source) in enumerate(sources):
            if time.monotonic()>deadline-32:
                break
            def render(check,row):
                im,stats=studio.tiled_enhance(source,edge,True,strength,check=check)
                row.update(stats)
                return im
            im=measure("loc-%d-%d-%d"%(idx,edge,strength),"neural",render,model="noise-1 + detail-1",
                       source_size=source.size,source_sha256=hashlib.sha256(studio.png(source)).hexdigest(),
                       strength=strength,edge=edge)
            if im is None:
                break
            if edge==1024:
                def error(a):
                    return ImageStat.Stat(ImageChops.difference(photo.convert("RGB"),a.convert("RGB").resize(photo.size))).rms
                report["runs"][-1].update(rmse=error(im),lanczos_rmse=error(low.resize(im.size,Image.Resampling.LANCZOS)))
    report.update(peak_bytes=int(Path("/sys/fs/cgroup/memory.peak").read_text()))
    print("CORESOME_QUALIFICATION_JSON="+json.dumps(report))
