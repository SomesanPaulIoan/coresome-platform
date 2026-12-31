"""Private queue exercise for aligning a real soundtrack with a quiet ending."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from scripts.phase25.editor_test import Fixture, CreatorQueue, app, ROOT
from scripts.phase298.retiming import fixture
from scripts.phase298.rhythm import verify_mix, digest
from coresome import creator_timeline as timeline


def run(folder, root, width):
    folder.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory() as work:
        base=Path(work)
        queue=CreatorQueue(base/"ComfyUI",None,None)
        app._creator=lambda:queue
        try:
            project=queue.save_project(dict(title="Shore",request_id=str(uuid.uuid4()),
                scenes=[dict(id=str(uuid.uuid4()))],canvas={"aspect":"16:9"},
                timeline=dict(schema=1,fps=24,clips=[],tracks={})))
            fixture(base/"markers")
            src=base/"markers/clock.mp4"
            track=root/"rig1-seam/shore.wav"
            assert digest(track)==json.loads((track.parent/"trial.json").read_bytes())["artifacts"][track.name]
            for file in (src,track):
                shutil.copyfile(file,queue.base/"input"/file.name)
            job=queue.import_video(dict(id=project["id"],version=project["version"],file=src.name,request_id=str(uuid.uuid4())))
            for _ in range(600):
                job=queue.get_job(job["id"])
                if job["state"] in ("failed","completed"):
                    break
                time.sleep(.1)
            assert job["state"]=="completed"
            video=dict(track="video",asset=job["id"],duration=240,offset=0,speed=1)
            current=queue.project(project["id"])
            clips=[dict(video,at=240*i,id=str(uuid.uuid4())) for i in range(3)]
            current["timeline"]=dict(schema=1,fps=24,clips=clips,tracks={})
            queue.save_project(dict(current,request_id=str(uuid.uuid4())))
            with app.Server(("127.0.0.1",0),Fixture) as server:
                server.inputs={"/ComfyUI/input/"+p.name:p for p in (queue.base/"input").iterdir()}
                threading.Thread(target=server.serve_forever,daemon=True).start()
                try:
                    subprocess.run(["node","web/e2e/phase299-music.mjs",str(server.server_port),str(folder.resolve()),
                                    str(width),project["id"]],cwd=ROOT,check=True)
                    for _ in range(900):
                        exports=[j for j in queue.snapshot()["jobs"] if j["kind"]=="timeline"]
                        if len(exports)==1 and exports[0]["state"] in ("failed","completed"):
                            break
                        time.sleep(.1)
                    assert len(exports)==1 and exports[0]["state"]=="completed",exports[0].get("error") if exports else "no render"
                    result=queue.project(project["id"])["timeline"]
                    assert timeline.duration(result)==720
                    sound,=[c for c in result["clips"] if c["track"]=="music"]
                    assert 72<=sound["at"]<=120 and sound["at"]+sound["duration"]==720
                    delivered=folder/"aligned.mp4"
                    shutil.copyfile(queue.outputs/exports[0]["output"]["filename"],delivered)
                    sync=verify_mix(delivered,track,sound["offset"]/24,30,at=sound["at"]/24)
                    (folder/"alignment.json").write_text(json.dumps(dict(width=width,sync=sync,
                        start=sound["at"],duration=sound["duration"],end=720),indent=2)+"\n")
                    print(width,sound["at"],sound["duration"],sync["checks"])
                finally:
                    server.shutdown()
        finally:
            queue.close()


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    p.add_argument("root",type=Path)
    p.add_argument("width",type=int)
    args=p.parse_args()
    run(args.folder,args.root,args.width)
