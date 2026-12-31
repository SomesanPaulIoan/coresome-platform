"""Loopback product QA with the workspace queue and actual generated takes. No customer session."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from scripts.phase25.editor_test import Fixture, CreatorQueue, app


def test(output, mode, source):
    output.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory() as work:
        queue = CreatorQueue(Path(work)/"ComfyUI",None,None)
        app._creator = lambda:queue
        try:
            project = queue.save_project(dict(title="Evening light",request_id=str(uuid.uuid4()),
                scenes=[dict(id=str(uuid.uuid4()))],canvas={"aspect":"16:9"}))
            shots = [source] if mode=="before" else [source.parent.parent/"rig2-film"/"04-a.mp4",
                                                     source.parent.parent/"rig2-edit"/"retake.mp4"]
            if mode=="night":
                shots = [source, source.with_name("nightfall.mp4")]
            for index, take in enumerate(shots):
                project = queue.project(project["id"])
                path = queue.base/"input"/("Villa.mp4" if index==0 else "Pool.mp4")
                shutil.copyfile(take,path)
                job = queue.import_video(dict(id=project["id"],version=project["version"],file=path.name,request_id=str(uuid.uuid4())))
                for _ in range(300):
                    job = queue.get_job(job["id"])
                    if job["state"] in ("failed","completed"):
                        break
                    time.sleep(.1)
                assert job["state"]=="completed", job.get("error")
            with app.Server(("127.0.0.1",0),Fixture) as server:
                server.inputs={}
                threading.Thread(target=server.serve_forever,daemon=True).start()
                try:
                    subprocess.run(["node","web/e2e/phase29.mjs",str(server.server_port),str(output),mode],
                                   cwd=ROOT,check=True)
                    if mode in ("after","night"):
                        for _ in range(200):
                            exports = [j for j in queue.snapshot()["jobs"] if j["kind"]=="timeline"]
                            if len(exports)==2 and all(j["state"]=="completed" for j in exports):
                                break
                            time.sleep(.1)
                        assert len(exports)==2 and all(j["state"]=="completed" for j in exports), [
                            (j["state"], j.get("error")) for j in exports]
                        for export in exports:
                            saved = queue.project(export["settings"]["project_id"])
                            assert len(saved["timeline"]["clips"])==3
                        for j in exports:
                            assert j["output"]["frames"]==(121 if mode=="after" else 33)
                        shutil.copyfile(queue.outputs/exports[0]["output"]["filename"],output/"timeline-export.mp4")
                        print("Verified both browser exports and the persisted three-clip timeline.")
                finally:
                    server.shutdown()
        finally:
            queue.close()


if __name__=="__main__":
    test(Path(sys.argv[1]),sys.argv[2],Path(sys.argv[3]))
