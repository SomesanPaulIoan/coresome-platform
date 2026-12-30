"""Loopback acceptance with actual project storage and source decoding, no rented GPU."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import threading
import zipfile
from PIL import Image,ImageChops
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from scripts.phase28.browser import Editor,app,studio

def run(out,source,engine):
    os.environ.update(CORESOME_COMFY_PROFILE="image",CORESOME_APPLICATION_KIND="comfyui",
                      CORESOME_SELECTED_MODEL_ID=app.creator_capabilities.IMAGE_PRIMARY)
    app._application_config=lambda:dict(image_studio=app.creator_capabilities.IMAGE_RELEASE,image_device="Browser QA",
        image_features=["inpaint","remove","expand","enhance","photo","ultra","large","segment","resolve"],
        image_models=[studio.FLUX,studio.SDXL])
    app._healthy=lambda:False
    out.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory() as work:
        app.WORKSPACE=Path(work)
        app.COMFY_BASE=Path(work)/"ComfyUI"
        for folder in ("input","output"):
            (app.COMFY_BASE/folder).mkdir(parents=True)
        app.IMAGES=None
        with app.Server(("127.0.0.1",0),Editor) as server:
            server.inputs={}
            threading.Thread(target=server.serve_forever,daemon=True).start()
            try:
                subprocess.run(["node","web/e2e/phase282-editor.mjs",str(server.server_port),str(out),
                                str(source),engine],check=True,cwd=ROOT)
                r=json.loads((out/(engine+"-assets.json")).read_bytes())
                store=app._images()
                doc=store.project(store.list_projects()[0]["id"])
                assert not doc["missing"] and len(doc["views"])>=2
                assert len(set(a["assetId"] for a in doc["assets"]))==20
                for name,ids in (("selected",[7,2]),("all",list(range(19,-1,-1)))):
                    with zipfile.ZipFile(out/(engine+"-"+name+".zip")) as z:
                        assert [hashlib.sha256(z.read(p)).hexdigest() for p in z.namelist()]==[r['rows'][i]['src'] for i in ids]
                with Image.open(out/(engine+"-active.png")) as export:
                    expected=store.image(r["rows"][11]["src"])
                    assert export.size==expected.size
                    assert not ImageChops.difference(export.convert("RGBA"),expected).getbbox(alpha_only=False)
                assert not any(test["violations"] for test in r["audit"])
                print(engine,"20 matched canvases and 67 rapid activations, both ZIPs, PNG, reload, masks, layers and audit passed",flush=True)
            finally:server.shutdown()

if __name__=="__main__":
    for browser in sys.argv[3:]:
        run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),browser)
