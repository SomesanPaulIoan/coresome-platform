"""Private queue integration test using a previously generated master. Never register for generation."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
from types import SimpleNamespace
import uuid

from coresome import creator_capabilities as caps
from coresome.creator_queue import CreatorQueue
from scripts.phase2912.quality import digest
from scripts.phase29audit.cases import read
from scripts.phase30.native import archived,controls
from scripts.phase30.trial import ROOT
from scripts.phase30.verify import verify_video


def check(source,mode,output):
    # This fixture replays a verified file in an isolated test directory. Its timings exclude generation.
    if mode=="masterpiece":
        fps,steps,count=15,50,225
    elif mode=="swift":
        fps,steps,count=24,read(source.with_suffix(".json"))["steps"],360
    else:
        raise ValueError("Unknown mode")
    info=read(source.with_suffix(".json"))
    h=digest(source)
    if (info["video"]["sha256"]!=h or info["native_fps"]!=fps or info["spatial_scale"]!=1
            or verify_video(source,450,30,[1920,1080])["repeats"]):
        raise ValueError("Require original verified playback")
    revision=hashlib.sha256(("ingest fixture only "+h).encode()).hexdigest()
    def replay(profile,request,reference,sink,cancel):
        assert request["reference_sha256"]==hashlib.sha256(reference).hexdigest()
        assert profile["native_fps"]==fps and profile["steps"]==steps
        with source.open("rb") as stream:
            shutil.copyfileobj(stream,sink)
        cancel()
        return dict(revision=revision, reference_sha256=request["reference_sha256"],
                    native_fps=fps,native_size=[1920,1088],interpolation="rife-4.26",scaled=False,
                    interpolated=True,synthesized_frames=count)
    def upstream(path,**kwargs):
        assert path=="/queue"
        return 200,dict(queue_running=[],queue_pending=[])
    stub=SimpleNamespace(internal_only=True,scope=caps.video_scope(caps.A14B,"RTX 4090"),render=replay,
                         profiles={mode:dict(revision=revision,steps=steps,estimated_seconds=1234)})
    def uid():
        return str(uuid.uuid4())
    with tempfile.TemporaryDirectory() as work:
        q=CreatorQueue(Path(work)/"ComfyUI",upstream,None,model=caps.A14B,models=(caps.A14B,caps.WAN),
                       device="RTX 4090",start=False,clip_worker=stub)
        try:
            project=q.save_project(dict(title="Replay",request_id=uid(),canvas=dict(aspect="16:9"),
                                        scenes=[dict(id=uid())]))
            ref=q.import_reference(data=archived(ROOT,"inputs/cast0.png"))
            take=controls(ROOT)["shots"][0]
            job=q.submit(dict(project_id=project["id"],version=project["version"],place="insert",
                              prompt=take["prompt"],seed=take["seed"],negative_prompt=take["negative_prompt"],
                              clip_mode=mode,revision=revision,estimated_seconds=1234,request_id=uid(),reference=ref["id"]))
            q._process(q._take())
            job=q.get_job(job["id"])
            assert job["state"]=="completed" and not job.get("placement_notice")
            media=job["output"]
            assert h==digest(q.outputs/media["filename"]) and media["filmstrip"]["url"]
            timeline=q._project(project["id"])["timeline"]
            clip,=timeline["clips"]
            assert clip["duration"]==15*timeline["fps"] and clip["asset"]==job["id"]
            record=dict(test="Replay only, no new generation, simulated worker and estimate",
                        sha256=h,mode=mode,grid=[media["width"],media["height"]],frames=media["frames"],
                        playback_rate=media["fps"],native_rate=media["native_fps"],
                        timeline_rate=timeline["fps"],timeline_ticks=clip["duration"],
                        preserved_bytes=True,filmstrip=True)
            print(record)
            with output.open("x") as f:
                json.dump(record,f,indent=2)
                f.write("\n")
        finally:
            q.close()


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path)
    p.add_argument("mode",choices=("masterpiece","swift"))
    p.add_argument("output",type=Path)
    args=p.parse_args()
    check(args.source,args.mode,args.output)
