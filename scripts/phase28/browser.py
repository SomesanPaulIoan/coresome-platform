"""Loopback browser acceptance for the real editor, deployed media decoder and workspace store."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import urllib.parse

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from scripts.phase25.editor_test import Fixture, app
from coresome import image_studio as studio, creator_media as media
from PIL import Image


class Editor(Fixture):
    def do_GET(self):
        path = urllib.parse.urlsplit(self.path)
        if path.path in ("/app/image-studio.js","/app/image-export.js","/app/image-studio.css","/app/image-render.js"):
            target = ROOT/"gateway/static"/Path(path.path).name
            with target.open("rb") as stream:
                return self._serve_stream(stream,target.name)
        if path.path == "/app/files/download":
            name = urllib.parse.parse_qs(path.query)["path"][0].split("/")[-1]
            if name.endswith((".zip",".png",".jpeg",".tiff",".webp",".csproject")):
                with media.open_owned(app.COMFY_BASE,"output",name) as stream:
                    return self._serve_stream(stream,name,download=True)
        if path.path == "/app/proxy/api/meta":
            return self._json(200,app._meta())
        return super().do_GET()

    def do_POST(self):
        if self.path.startswith("/app/proxy/api/creator/image/") and not self.path.endswith("/jobs"):
            self.path=self.path.removeprefix("/app/proxy")
            return app.Handler.do_POST(self)
        self._json(403,{"error":"GPU generation needs an allocated workspace."})


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("source",type=Path)
    parser.add_argument("browsers",nargs="+",choices=["chrome","firefox","webkit"])
    args=parser.parse_args()
    args.output.mkdir(mode=0o700,parents=True,exist_ok=True)
    os.environ.update(CORESOME_COMFY_PROFILE="image",CORESOME_APPLICATION_KIND="comfyui",
                      CORESOME_SELECTED_MODEL_ID=app.creator_capabilities.IMAGE_PRIMARY)
    app._application_config=lambda:dict(image_studio=app.creator_capabilities.IMAGE_RELEASE,image_device="Browser QA",
                                        image_features=["inpaint","expand","enhance","photo","ultra","large"],image_models=[studio.FLUX,studio.SDXL])
    app._healthy=lambda:False
    for browser in args.browsers:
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
                    subprocess.run(["node","web/e2e/phase28-editor.mjs",str(server.server_port),str(args.output.resolve()),
                                    str(args.source.resolve()),browser],check=True,cwd=ROOT)
                    for ext in ("png","jpeg","webp","tiff"):
                        if ext=="webp" and browser=="webkit" and not (args.output/(browser+"."+ext)).exists():
                            continue
                        with Image.open(args.output/(browser+"."+ext)) as im:
                            im.load()
                            assert im.size==(1024,1024) and im.format==ext.upper()
                            if ext in ("png","tiff"):
                                assert im.getpixel((0,0))[3]==0 and im.getpixel((500,500))[3]>200
                    store=app._images()
                    doc=store.project(store.list_projects()[0]["id"])
                    assert not doc["missing"] and len(doc["layers"])==2 and doc["layers"][0]["mask"]
                finally:
                    server.shutdown()
