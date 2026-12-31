"""Loopback-only UI exercise with a fresh test account receipt and a completed local file upload."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import uuid
from unittest.mock import patch

from PIL import Image
from scripts.phase25.editor_test import Fixture, CreatorQueue, app, ROOT
from coresome import image_studio as studio
from gateway.server import project_receipt


class TransferFixture(Fixture):
    def _json(self, code, body, *args, **kwargs):
        if code==200 and self.path=="/app/proxy/api/meta":
            body["creator_studio"].update(project_portability=True, image_reference_transfer=True)
        return super()._json(code,body,*args,**kwargs)

    def do_GET(self):
        self.server.inputs={"/ComfyUI/input/"+f.name:f for f in self.server.folder.glob("*.png")}
        super().do_GET()

    def do_POST(self):
        if self.path=="/app/files/uploads/init":
            data = self._json_body()
            original = self.server.original
            assert data["name"]==original.name and data["size"]==original.stat().st_size
            return self._json(200,dict(completed=True,offset=data["size"],path="/ComfyUI/input/"+original.name))
        if self.path in ("/app/proxy/api/creator/portable/inspect","/app/proxy/api/creator/portable/import",
                         "/app/proxy/api/creator/references/import"):
            self.path=self.path.removeprefix("/app/proxy")
            del self.headers["X-Project-Receipt"]
            if "portable/" in self.path:
                self.headers["X-Project-Receipt"]=self.server.seal
            return app.Handler.do_POST(self)
        return super().do_POST()


def run(sources,out):
    out.mkdir(exist_ok=True,parents=True)
    receipt=json.loads((sources/"trial.json").read_bytes())
    with tempfile.TemporaryDirectory() as work:
        path=Path(work)
        master=path/"still"/"ComfyUI"
        (master/"output").mkdir(parents=True)
        store=studio.Store(master,app,[studio.FLUX],features=["portable"])
        assets=[]
        for i in range(2):
            f=sources/f"trio-{i}.png"
            assert hashlib.sha256(f.read_bytes()).hexdigest()==receipt["artifacts"][f.name]
            with Image.open(f) as image:
                assets.append(dict(store.save_image(image.convert("RGBA")),name="Soleil · Take "+str(i+1)))
        doc=dict(schema=1,id=uuid.uuid4().hex,title="Soleil",version=0,width=1280,height=704,
                 original=assets[0]["src"],assets=assets,layers=[])
        saved=store.save(doc)
        query=dict(id=doc["id"],version=saved["version"])
        digest=store.archive(query,"prepare")["digest"]
        seal=project_receipt(os.urandom(32),"fixture",digest)
        name=store.archive(dict(query,digest=digest,seal=seal),"export")["filename"]
        (path/"video").mkdir()
        q=CreatorQueue(path/"video"/"ComfyUI",None,None,start=False)
        try:
            with patch.object(app,"_creator",lambda:q),patch.object(app,"_application_config",lambda:dict(creator_portability=True)),app.Server(("127.0.0.1",0),TransferFixture) as server:
                server.seal=seal
                server.folder=q.base/"input"
                server.original=server.folder/name
                shutil.copyfile(master/"output"/name,server.original)
                threading.Thread(target=server.serve_forever,daemon=True).start()
                try:
                    subprocess.run(["node","web/e2e/phase298-handoff.mjs",str(server.server_port),
                                    str(server.original),str(out.resolve())],check=True,cwd=ROOT)
                finally:
                    server.shutdown()
                files=list(server.folder.glob("*.png"))
                assert len(files)==1 and hashlib.sha256(files[0].read_bytes()).hexdigest()==assets[0]["src"]
                assert q.db.execute("SELECT COUNT(*) FROM references_owned").fetchone()[0]==1
                print("Verified selected PNG and one animation reference")
        finally:
            q.close()


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("sources",type=Path)
    p.add_argument("out",type=Path)
    args=p.parse_args()
    run(args.sources,args.out)
