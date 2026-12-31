"""Loopback browser qualification with an original take, a numbered master and real export."""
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
from scripts.phase298.retiming import readback, fixture


def run(folder, engine, width, reference):
    folder.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory() as work:
        base = Path(work)
        queue = CreatorQueue(base/"ComfyUI", None, None)
        app._creator = lambda: queue
        try:
            project = queue.save_project(dict(title="The shore", request_id=str(uuid.uuid4()),
                scenes=[dict(id=str(uuid.uuid4()))], canvas={"aspect": "16:9"},
                timeline=dict(schema=1, fps=24, clips=[], tracks={})))
            fixture(base/"markers")
            for src in [base/"markers/clock.mp4", reference]:
                path = queue.base/"input"/src.name
                shutil.copyfile(src, path)
                job = queue.import_video(dict(id=project["id"], version=project["version"],
                    file=path.name, request_id=str(uuid.uuid4())))
                for _ in range(600):
                    job = queue.get_job(job["id"])
                    if job["state"] in ("failed", "completed"):
                        break
                    time.sleep(.1)
                assert job["state"] == "completed", job.get("error")
                if src.name == "clock.mp4":
                    clock = job
            with app.Server(("127.0.0.1", 0), Fixture) as server:
                server.inputs = {"/ComfyUI/input/"+p.name: p for p in (queue.base/"input").iterdir()}
                threading.Thread(target=server.serve_forever, daemon=True).start()
                try:
                    subprocess.run(["node", "web/e2e/phase299.mjs", str(server.server_port), str(folder.resolve()),
                                    engine, str(width), project["id"]], cwd=ROOT, check=True)
                    for _ in range(600):
                        exports = [j for j in queue.snapshot()["jobs"] if j["kind"] == "timeline"]
                        if len(exports)==1 and all(j["state"] in ("completed", "failed") for j in exports):
                            break
                        time.sleep(.1)
                    assert len(exports) == 1 and all(j["state"] == "completed" for j in exports), [j.get("error") for j in exports]
                    target = folder/"replacement.mp4"
                    shutil.copyfile(queue.outputs/exports[0]["output"]["filename"], target)
                    ids,row=readback(target)
                    assert len(ids)==432 and ids[:48]==[24+i//2 for i in range(48)]
                    assert ids[84:]==[24+i//2 for i in range(84,432)]
                    assert abs(row["cue_s"]-8)<.05 and abs(row["pitch_hz"]-440)<4.4, row
                    import av, numpy as np
                    def frames(path, first, last):
                        with av.open(str(path)) as clip:
                            for i,f in enumerate(clip.decode(video=0)):
                                if first<=i<last:
                                    yield f.reformat(width=160,height=90,format="gray").to_ndarray().astype(float)
                                if i>=last:
                                    break
                    errors=[round(float(abs(a-b).mean()),3) for a,b in
                            zip(frames(reference,0,36),frames(target,48,84),strict=True)]
                    assert len(errors)==36 and max(errors)<12, errors
                    row.update(errors=errors,frames_checked=len(ids),first=ids[0],last=ids[-1])
                    (folder/"readback.json").write_text(json.dumps(row,indent=2)+"\n")
                    print("Verified",engine,width,len(ids),max(errors))
                finally:
                    server.shutdown()
        finally:
            queue.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("engine", choices=["chrome", "firefox", "webkit"])
    parser.add_argument("width", type=int)
    parser.add_argument("reference", type=Path)
    args = parser.parse_args()
    run(args.folder, args.engine, args.width, args.reference)
