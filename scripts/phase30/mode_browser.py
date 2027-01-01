"""Loopback queue submission test. No actual renderer, production account, quote or scheduler."""
import argparse
from pathlib import Path
import subprocess
import tempfile
import threading
from types import SimpleNamespace
import uuid

from scripts.phase25.editor_test import Fixture, CreatorQueue, app, caps, ROOT


class Local(Fixture):
    def do_GET(self):
        if self.path.startswith("/app/creator-budget?seconds="):
            return self._json(200,dict(estimated_cost_usd=1.234,estimated_remaining_seconds=80000))
        return super().do_GET()

    def do_POST(self):
        if self.path=="/app/proxy/api/creator/jobs":
            self.path=self.path.removeprefix("/app/proxy")
            return app.Handler.do_POST(self)
        return super().do_POST()


def run(folder,ref):
    folder.mkdir(mode=0o700,parents=True)
    with tempfile.TemporaryDirectory() as work:
        profiles=dict(masterpiece=dict(steps=50,estimated_seconds=36100,revision="a"*64),
                      swift=dict(steps=12,estimated_seconds=3820,revision="b"*64))
        stub=SimpleNamespace(internal_only=True,profiles=profiles,scope=caps.video_scope(caps.A14B,"RTX 4090"))
        q=CreatorQueue(Path(work)/"ComfyUI",None,None,model=caps.A14B,models=(caps.A14B,caps.WAN),
                       device="RTX 4090",start=False,clip_worker=stub)
        app._creator=lambda:q
        app._application_config=lambda:dict()
        try:
            project=q.save_project(dict(title="Mode check",request_id=str(uuid.uuid4()),
                scenes=[dict(id=str(uuid.uuid4()))],canvas=dict(aspect="16:9")))
            q.import_reference(data=ref.read_bytes())
            with app.Server(("127.0.0.1",0),Local) as server:
                server.inputs={}
                threading.Thread(target=server.serve_forever,daemon=True).start()
                try:
                    subprocess.run(["node","web/e2e/phase30-modes.mjs",str(server.server_port),
                                    str(folder.resolve()),project["id"]],cwd=ROOT,check=True,timeout=160)
                finally:
                    server.shutdown()
            jobs=q.snapshot()["jobs"]
            assert len(jobs)==6 and all(j["state"]=="queued" for j in jobs)
            for k,mode in enumerate(("masterpiece","swift")):
                assert sum(j["settings"]["clip_mode"]==mode for j in jobs)==3
                assert all(j["settings"]["steps"]==(50,12)[k] for j in jobs if j["settings"]["clip_mode"]==mode)
        finally:
            q.close()


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    p.add_argument("reference",type=Path)
    args=p.parse_args()
    run(args.folder,args.reference)
