"""Runs inside a signed, disposable ComfyUI allocation. No host paths or services."""
import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import uuid

from PIL import Image, ImageDraw

def uid():
    return uuid.uuid4().hex

def sample():
    row = subprocess.check_output(["nvidia-smi", "--query-gpu=uuid,memory.used,temperature.gpu,power.draw",
                                   "--format=csv,noheader,nounits"], text=True, timeout=8).strip().splitlines()
    assert len(row) == 1
    device, *values = row[0].split(", ")
    assert device == expected
    assert float(values[1]) < 82
    return list(map(float,values))

prompts = [
    "Luxury product photography of a single elegant unbranded square clear glass perfume bottle, amber perfume, brushed cylindrical gold cap, blank glass without any writing, clean white cyclorama, frontal symmetrical packshot, soft shadow, large softbox highlights, true glass refraction, editorial still life",
    "Cinematic aerial photograph of a tropical limestone island at sunrise, a sweeping crescent of white sand on the right, two coconut palms in foreground, translucent jade lagoon, rippled shallows and sun rays through mist, fine grain, realistic natural light",
    "Architectural photograph of a modern limestone villa above a lake, late sunlight, long cantilever, weathered cedar, straight verticals, finely detailed glazing, architectural digest",
    "Natural light editorial headshot of a smiling adult woman in her forties in a linen shirt, windblown dark hair, natural skin detail, subtle freckles, shallow depth of field",
    'A clean letterpress printed navy poster with the exact words "SLOW LIGHT" in white, centered sans serif lettering above an orange sun, textured cotton paper',
]
os.environ.update(CORESOME_COMFY_PROFILE="image", CORESOME_APPLICATION_KIND="comfyui")
with tempfile.TemporaryDirectory(dir="/workspace") as folder:
    for name, content in helpers.items():
        (Path(folder)/name).write_text(content)
    sys.path.insert(0,folder)
    import application_server as app
    import image_studio as studio
    deadline=time.monotonic()+80
    while not app._healthy() and time.monotonic()<deadline:
        time.sleep(2)
    assert app._healthy()
    for model in models:
        assert app._comfy_model_state(model).get("source")=="shared-cache"
    q = studio.Store(app.COMFY_BASE, app, models, features=("inpaint","remove","expand","enhance"))
    pid = uid()
    doc=dict(id=pid, version=0, schema=1, title="Qualification", width=1024, height=1024, layers=[], assets=[])
    q.save(doc)
    report = dict(runs=[], images={}, exact_gpu=True, peak_bytes=0)
    def run(label, op="generate", model=None, index=0, **options):
        request=dict(project=pid, id=uid(), operation=op, **options)
        if model:
            request.update(model=model, steps=4 if model==studio.FLUX else 25,
                           seed=28041+index, width=1024, height=1024)
            if mode=="repair":
                request.update(width=options.get("width",1024),height=options.get("height",1024),seed=281015+index)
            request.setdefault("prompt",prompts[index])
        peak=sample()
        start=time.monotonic()
        job=q.submit(request)
        assert q.submit(request)["id"]==job["id"]
        states=[]
        while job["state"] not in ("complete","failed","cancelled"):
            if not states or states[-1][0]!=job["state"]:
                states.append([job["state"],round(time.monotonic()-start,3)])
            peak=list(map(max,peak,sample()))
            if time.monotonic()-start>180:
                q.cancel(job["id"])
                raise TimeoutError("Image job exceeded probe limit")
            time.sleep(.25)
        row=dict(label=label, model=model, operation=op, seconds=round(job["finished"]-job["started"],3),
                 peak_mib_c_w=peak, phases=states, state=job["state"])
        report["runs"].append(row)
        if job["state"]!="complete":
            row.update(error=job.get("error"))
            return None
        image=q.image(job["output"]["src"])
        raw=studio.png(image)
        assert min(image.size)>=(768 if mode=="repair" else 1024) and image.convert("L").getextrema()[1]-image.convert("L").getextrema()[0]>30
        row.update(sha256=hashlib.sha256(raw).hexdigest(), size=image.size)
        report["images"][label]=base64.b64encode(raw).decode()
        report["peak_bytes"]=max(report["peak_bytes"],int(Path("/sys/fs/cgroup/memory.peak").read_text()))
        return job["output"]["src"]
    if mode=="repair":
        import io
        from PIL import ImageChops
        data=base64.b64decode(archive,validate=True)
        report["source_sha256"]=hashlib.sha256(data).hexdigest()
        source=Image.open(io.BytesIO(data)).convert("RGBA")
        assert source.size==(1024,1024)
        src=q.save_image(source)["src"]
        for i,bounds in enumerate(((271,730,371,861),(654,734,746,852))):
            mask=Image.new("RGBA",source.size)
            mask.paste("white",bounds)
            output=run("erase-"+str(i),"inpaint",studio.SDXL,index=i,source=src,
                       mask=q.save_image(mask)["src"],strength=1,remove=True,
                       prompt="Seamless natural continuation of the surrounding background, matching light and surface, empty space")
            result=q.image(output)
            delta=ImageChops.difference(source,result).convert("RGB")
            assert delta.getbbox()
            delta.paste("black",bounds)
            assert not delta.getbbox()
        report["unchanged_outside_mask"]=True
        for i in range(2):
            canvas=Image.new("RGBA",(1152,768))
            canvas.paste(source.resize((768,768),Image.Resampling.LANCZOS),(192,0))
            border=Image.new("RGBA",canvas.size,"white")
            border.paste((0,0,0,0),(192,0,960,768))
            extended=run("extend-"+str(i),"expand",studio.SDXL,index=i,source=q.save_image(canvas)["src"],
                         mask=q.save_image(border)["src"],strength=1,width=1152,height=768,
                         prompt="Wide angle photo of a tropical island with rainforest mountains, vast empty turquoise sea on both sides, a pale blue sky, uninterrupted horizon and natural afternoon light")
            assert q.image(extended).crop((192,0,960,768)).tobytes()==canvas.crop((192,0,960,768)).tobytes()
        report["preserved_center"]=True
        print("CORESOME_QUALIFICATION_JSON="+json.dumps(report))
        raise SystemExit(0)
    initial=models[0]
    bottle=run("product",model=initial)
    if bottle:
        beach=run("beach",model=initial,index=1)
        if len(models)>1:
            run("beach-xl",model=studio.SDXL,index=1)
        run("architecture",model=studio.SDXL,index=2)
        mask=Image.new("RGBA",(1024,1024))
        ImageDraw.Draw(mask).ellipse((25,570,230,800),fill="white")
        cut=q.save_image(mask)["src"]
        changed=run("local","inpaint",studio.SDXL,source=bottle,mask=cut,strength=1,
                    prompt="A small white jasmine flower resting on the tabletop, studio product photography")
        if changed:
            from PIL import ImageChops
            diff=ImageChops.difference(q.image(bottle).convert("RGB"), q.image(changed).convert("RGB"))
            assert diff.getbbox()
            diff.paste((0,0,0),mask=mask.getchannel("A"))
            assert not diff.getbbox()
            report["unchanged_outside_mask"]=True
            run("remove","inpaint",studio.SDXL,source=changed,mask=cut,strength=1,remove=True,
                prompt="Empty white studio tabletop, seamless white surface, subtle soft light, no objects",
                negative="flower, petals, plants, jewelry, shadow, writing")
        if beach:
            canvas=Image.new("RGBA",(1024,1024),"#b9dbe5")
            canvas.paste(q.image(beach).resize((768,768)),(128,128))
            border=Image.new("RGBA",canvas.size,"white")
            ImageDraw.Draw(border).rectangle((128,128,895,895),fill=(0,0,0,0))
            expanded=run("expanded","expand",studio.SDXL,index=1,source=q.save_image(canvas)["src"],
                         mask=q.save_image(border)["src"],strength=1)
            if expanded:
                assert q.image(expanded).crop((128,128,896,896)).tobytes()==canvas.crop((128,128,896,896)).tobytes()
                report["preserved_center"]=True
        run("reference","edit",initial,source=bottle,prompt="Change the lighting to golden evening light on dark marble")
        run("portrait",model=initial,index=3)
        run("type",model=initial,index=4)
        run("detail","enhance",source=bottle,factor=2,restore=False)
        run("noise","enhance",source=bottle,factor=1,restore=True)
        run("detail4","enhance",source=bottle,factor=4,restore=False)
        assert q.project(pid)["version"]==1
    print("CORESOME_QUALIFICATION_JSON="+json.dumps(report))
