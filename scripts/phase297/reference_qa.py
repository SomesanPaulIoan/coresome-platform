"""Loopback integration test using the measured Director requests and logits. No rental."""
from pathlib import Path
from unittest.mock import patch
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import uuid

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from scripts.phase25.editor_test import Fixture,CreatorQueue,app,caps
from coresome import creator_storyboard_cpu,creator_reference


class RecordedPlan(Fixture):
    def do_GET(self):
        if self.path=="/app/creator-planners":
            return self._json(200,dict(workspaces=[]))
        return super().do_GET()

    def do_POST(self):
        if self.path=="/app/files/uploads/init":
            size=int(self.headers["Content-Length"])
            if not 0<size<2048:
                return self._json(400,{})
            data=json.loads(self.rfile.read(size))
            path=self.server.inputs.get(data["name"])
            if path is None or path.stat().st_size!=data["size"]:
                return self._json(404,{})
            return self._json(200,dict(completed=True,offset=path.stat().st_size,path="input/"+path.name))
        if self.path in {"/app/proxy/api/creator/"+p for p in ("storyboard/generate","storyboard/validate","references/import")}:
            self.path=self.path.removeprefix("/app/proxy")
            return app.Handler.do_POST(self)
        return super().do_POST()


def run(root):
    receipt=json.loads((root/"rig1-planned/trial.json").read_bytes())
    original=caps.studio_controls
    def controls(*a,**kw):
        kw["storyboard"]=True
        return original(*a,**kw)
    def matcher(images,scenes):
        assert len(images)==6
        recorded=receipt["pairing"]
        return {"selected":creator_reference.choose(recorded["logits"][:len(scenes)],recorded["similarities"])}
    def propose(brief,n,retry):
        return receipt["plan"][:n]
    with tempfile.TemporaryDirectory() as work, patch.object(caps,"studio_controls",controls), \
         patch.object(creator_storyboard_cpu,"available",return_value=True),patch.object(creator_storyboard_cpu,"propose",propose):
        queue=CreatorQueue(Path(work)/"ComfyUI",None,None,reference_matcher=matcher)
        app._creator=lambda:queue
        try:
            project=queue.save_project(dict(title="Casa Marea",request_id=str(uuid.uuid4()),
                scenes=[dict(id=str(uuid.uuid4()))],canvas={"aspect":"16:9"}))
            files=[]
            for n,name in enumerate(("night","Portrait-native","drone","Perfume-native","Caribbean-native","entrance")):
                path=queue.base/"input"/f"input-{n}.png"
                shutil.copyfile(root/"originals"/(name+".png"),path)
                assert hashlib.sha256(path.read_bytes()).hexdigest()==receipt["input_sha256"][path.name]
                files.append(path)
            with app.Server(("127.0.0.1",0),RecordedPlan) as srv:
                srv.inputs={p.name:p for p in files}
                threading.Thread(target=srv.serve_forever,daemon=True).start()
                try:
                    subprocess.run(["node","web/e2e/phase297-reference.mjs",str(srv.server_port),str(root),*map(str,files)],
                                   cwd=ROOT,check=True,timeout=60)
                finally:
                    srv.shutdown()
            saved=queue.project(next(p["id"] for p in queue.snapshot()["projects"] if p["title"]=="Visual plan"))
            print("References",len(queue.reference_library()["references"]),[s["reference_strategy"] for s in saved["scenes"]])
            actual=[queue.get_reference(s["reference"])["name"] for s in saved["scenes"]]
            assert len(actual)>=2
            assert actual[:3]==[files[i].name for i in receipt["pairing"]["selected"][:min(len(actual),3)]], actual
            print("Validated the persisted visual plan",actual)
        finally:
            queue.close()


if __name__=="__main__":
    run(Path(sys.argv[1]))
