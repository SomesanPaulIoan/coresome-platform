"""Reopen the private Director decision in an isolated Studio and verify timeline export."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
import wave

import av
import numpy as np

from scripts.phase25.editor_test import Fixture, CreatorQueue, app, ROOT
from scripts.phase298.rhythm import verify_mix, digest
from scripts.phase299.master import verified


def wait(queue,initial):
    for _ in range(2400):
        job=queue.get_job(initial["id"])
        if job["state"] in ("failed","completed"):
            if job["state"]!="completed":
                raise ValueError(job.get("error","Job failed"))
            return job
        time.sleep(.25)
    raise TimeoutError("Studio queue")


def prepare(queue,root):
    decision=json.loads((root/"automatic.json").read_bytes())
    if not decision.get("director") or digest(root/"automatic.mp4")!=decision["sha256"]:
        raise ValueError("Check automatic cut")
    fresh=lambda:str(uuid.uuid4())
    project=queue.save_project(dict(title="Casa Lume",request_id=fresh(),
        scenes=[dict(id=fresh())],canvas={"aspect":"16:9"},
        timeline=dict(schema=1,fps=24,clips=[],tracks={})))
    doc=decision["project"]["timeline"]
    inputs=queue.base/"input"
    pictures=[c for c in doc["clips"] if c["track"]=="video"]
    for clip,cut in zip(pictures,decision["cuts"],strict=True):
        src,shot,(begin,stop)=verified(root,cut["shot"])
        if (clip["offset"]<begin or clip["sourceEnd"]>stop or cut["sha256"]!=shot["sha256"]
                or decision["jobs"][clip["asset"]]["output"]["filename"]!=cut["shot"].replace("/","_")+".mp4"):
            raise ValueError("Source does not match the decision")
        shutil.copyfile(src,inputs/src.name)
        job=wait(queue,queue.import_video(dict(id=project["id"],version=project["version"],
                            file=src.name,request_id=fresh())))
        if job["output"]["frames"]!=shot["decoded"] or job["output"]["fps"]!=24:
            raise ValueError("Check imported clock")
        clip.update(id=fresh(),asset=job["id"])
        print(src.name,clip["at"],clip["duration"],flush=True)
    for c in doc["clips"]:
        if c["track"]=="video":
            continue
        src={"music":root/"rig1-coverage/casa.wav","ambience":root/"automatic-surf.wav"}[c["track"]]
        if src.name!=c["file"] or digest(src)!=decision["stems"][src.name]:
            raise ValueError("Check stem")
        shutil.copyfile(src,inputs/src.name)
        c["id"]=fresh()
    saved=queue.save_project(dict(queue.project(project["id"]),timeline=doc,request_id=fresh()))
    return saved,decision


def verify(file,root,decision):
    # The editor export contains the editable assembly without the hand-written
    # closing graphic and final grading pass. Compare the centre of each shot
    # to its own decoded reference, away from transitions and fades.
    expected={}
    for c in decision["cuts"]:
        offset=min(c["length"]//2,48)
        with av.open(str(root/(c["shot"]+".mp4"))) as src:
            src.streams.video[0].codec_context.thread_count=2
            for i,f in enumerate(src.decode(video=0)):
                if i==c["first"]+offset:
                    expected[c["at"]+offset]=f.reformat(width=160,height=90,format="gray").to_ndarray().astype(float)
                    break
    if len(expected)!=6:
        raise ValueError("Check anchors")
    checks={}
    with av.open(str(file)) as result:
        stream=result.streams.video[0]
        stream.codec_context.thread_count=2
        if stream.frames!=720 or stream.average_rate!=24 or stream.duration*stream.time_base!=30:
            raise ValueError("Check exported clock")
        for i,pic in enumerate(result.decode(video=0)):
            if pic.pts*pic.time_base*24!=i:
                raise ValueError("Check exported timestamps")
            if i in expected:
                y=pic.reformat(width=160,height=90,format="gray").to_ndarray()
                delta={j:round(float(abs(ref-y).mean()),4) for j,ref in expected.items()}
                if min(delta,key=delta.get)!=i or delta[i]>12:
                    raise ValueError(f"Incorrect source at {i}")
                checks[i]=delta[i]
        if i!=719 or checks.keys()!=expected.keys():
            raise ValueError("Incomplete export")
        size=[stream.width,stream.height]
        if size!=[1920,1080]:
            raise ValueError("Check Full HD selection")
    music=decision["director"]["music_start"]
    sync=verify_mix(file,root/"rig1-coverage/casa.wav",0,30,at=music/24)
    return dict(frames=720,size=size,seconds=30,rate=24,anchors=checks,audio=sync)


class MixFixture(Fixture):
    def do_GET(self):
        if self.path.startswith("/app/files/download?"):
            queue = self.server.queue
            for job in queue.snapshot()["jobs"]:
                if job["kind"] == "mixdown" and job["state"] == "completed":
                    name = job["output"]["file"]
                    self.server.inputs["/ComfyUI/input/" + name] = queue.base/"input"/name
        super().do_GET()


def run(root,output):
    output.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory() as work:
        queue=CreatorQueue(Path(work)/"ComfyUI",None,None)
        app._creator=lambda:queue
        try:
            project,decision=prepare(queue,root)
            with app.Server(("127.0.0.1",0),MixFixture) as server:
                server.queue=queue
                server.inputs={"/ComfyUI/input/"+p.name:p for p in (queue.base/"input").iterdir()}
                threading.Thread(target=server.serve_forever,daemon=True).start()
                try:
                    for width in (1440,390):
                        folder=output/str(width)
                        folder.mkdir()
                        subprocess.run(["node","web/e2e/phase299-workspace.mjs",str(server.server_port),
                            str(folder.resolve()),str(width),project["id"]],cwd=ROOT,check=True)
                        if queue.project(project["id"])["timeline"]!=project["timeline"]:
                            raise ValueError("Navigation mutated the project")
                    job,=[j for j in queue.snapshot()["jobs"] if j["kind"]=="timeline"]
                    target=output/"assembly.mp4"
                    shutil.copyfile(queue.outputs/wait(queue,job)["output"]["filename"],target)
                    report=verify(target,root,decision)
                    mix,=[j for j in queue.snapshot()["jobs"] if j["kind"]=="mixdown"]
                    wav=output/"soundtrack.wav"
                    shutil.copyfile(queue.base/"input"/wait(queue,mix)["output"]["file"],wav)
                    if digest(wav)!=digest(output/"1440/delivered.wav"):
                        raise ValueError("Check browser audio download")
                    with wave.open(str(wav),"rb") as sound:
                        if sound.getparams()[:4]!=(2,2,48000,1440000):
                            raise ValueError("Check lossless clock")
                    report["wav"]=dict(samples=1440000,rate=48000,channels=2,sha256=digest(wav),
                                       decoded_aac=verify_mix(target,wav,0,30))
                    (output/"export.json").write_text(json.dumps(report,indent=2)+"\n")
                    print(report,flush=True)
                finally:
                    server.shutdown()
        finally:
            queue.close()


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("output",type=Path)
    args=p.parse_args()
    run(args.root,args.output)
