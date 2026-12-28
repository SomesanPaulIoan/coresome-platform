"""Private, bounded candidate queue on one authorized signed allocation. No catalog writes."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
from decimal import Decimal

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from coresome import creator_capabilities as caps, creator_music, creator_effects, creator_wan_i2v
from scripts.phase24_2.first_light import CLIENT, PROMPT, EXCLUDE, interrupted
from scripts.phase25.switch import CHECK
from tools.live_qualification import ControlBridge, request_ok, qualify_case

# Existing commercial price book used only to reconcile closed internal metering.
PROFILES = {
    "canvas-refined": ("rig1", "RTX 4080 SUPER", 1, "0.20"),
    "canvas-super": ("rig1", "RTX 4080 SUPER", 1, "0.20"),
    "canvas-bw": ("rig3", "RTX 5080", 1, "0.27"),
    "dual-super": ("rig1", "RTX 4080 SUPER", 2, "0.40"),
    "dual-bw": ("rig3", "RTX 5080", 2, "0.54"),
    "super": ("rig1", "RTX 4080 SUPER", 1, "0.20"),
    "ada": ("rig1", "RTX 4080", 1, "0.18"),
    "bw": ("rig3", "RTX 5080", 1, "0.27"),
    "high": ("rig2", "RTX 4090", 1, "0.35"),
    "proada": ("rig2", "RTX 4090", 4, "1.40"),
    "probw": ("rig3", "RTX 5080", 5, "1.35"),
}

PROGRAM = CHECK.split('assert meta()')[0] + '''
import wave
with tempfile.TemporaryDirectory(dir="/workspace", prefix="verify-") as work:
    root = Path(work)
    for name, code in helpers.items():
        path = root / name
        path.write_text(code)
        path.chmod(0o444)
    sys.path.insert(0, work)
    import creator_queue as cq, application_server as app
    class Candidate(cq.CreatorQueue):
        def _initialize_paths(self):
            self.private = root / "state"
            self.staging = self.private / "staging"
            self.references = self.private / "references"
            super()._initialize_paths()
    if canvases:
        # Private canary only. The running service and catalog are unchanged.
        cq.caps.WAN_NATIVE[(832,480)] = (49,81)
    measure()
    for _ in range(60):
        try:
            if call("/queue",method="GET",payload=None,timeout=4)[0]==200:
                break
        except OSError:
            time.sleep(2)
    assert app._comfy_model_state(cq.caps.WAN)["state"]=="ready"
    q = Candidate(app.COMFY_BASE, call, lambda args: app._comfy_workflow(args,studio=True),
                  model=models[0], models=models, music_enabled=audio, effects_enabled=effects,
                  music_seconds=(10,30,60), progress_port=8188)
    try:
        project = q.save_project({"request_id":str(uuid.uuid4()), "title":"Workspace acceptance",
            "scenes":[{"id":str(uuid.uuid4()), "title":"Dawn"}]})
        last = None
        for i,renderer in enumerate(sequence):
            start = time.monotonic()
            peak = {}
            before = measure()
            base = dict(request_id=str(uuid.uuid4()),version=project["version"],seed=614275+i)
            run = dict(renderer=renderer,before_mib=before,states=[],phases=[])
            runs.append(run)
            try:
                if renderer.startswith("music") or renderer=="effect":
                    effect=renderer=="effect"
                    args=dict(base,id=project["id"],seconds=12 if effect else int(renderer[5:]),
                        prompt="Gentle ocean surf rolling onto warm sand" if effect else
                        "Original cinematic island sunrise, soft piano and warm sustained strings, gentle uplifting instrumental progression, no vocals")
                    job=q.soundtrack(args,effect=effect)
                else:
                    conditioned = last and (renderer==cq.creator_wan_i2v.MODEL or renderer==cq.caps.WAN and i>0 and (count<=2 or i==2))
                    aspect, frames = canvases[i] if canvases else ("16:9",49)
                    if canvases:
                        conditioned = i % 2 == 1
                    args=dict(base,project_id=project["id"],renderer=renderer,aspect=aspect,length=frames,
                        prompt="Continue gliding forward along this same tropical coast towards clear turquoise water. Stable horizon, matching golden light and camera speed." if conditioned else PROMPT,
                        negative_prompt=EXCLUDE)
                    if refined and conditioned:
                        args["steps"]=20
                    run.update(aspect=aspect,requested_frames=frames,steps=args.get("steps",16 if conditioned else 20))
                    if conditioned:
                        args["continue_from"]=last
                    job=q.submit(args)
                    assert job["id"]==q.submit(args)["id"]
                run.update(prompt=args["prompt"],seed=args["seed"])
                while time.monotonic()-start<700:
                    measure()
                    job=q.get_job(job["id"])
                    if not run["states"] or run["states"][-1]!=job["state"]:
                        run["states"].append(job["state"])
                    current=job.get("operation",job["state"])
                    if not run["phases"] or run["phases"][-1][0]!=current:
                        run["phases"].append([current,round(time.monotonic()-start,3)])
                    if job["state"] in ("failed","cancelled","completed"):
                        break
                    time.sleep(.8)
                else:
                    q.cancel(job["id"])
                    raise TimeoutError("Job deadline")
                if job["state"]!="completed":
                    raise RuntimeError(job.get("error","Interrupted"))
                stage=q.staging/job["id"]
                if (stage/"runtime.json").exists():
                    run["runtime"]=json.loads((stage/"runtime.json").read_text())
                if job["kind"] in ("music","effect"):
                    path=app.COMFY_BASE/"input"/job["output"]["file"]
                    with wave.open(str(path)) as f:
                        assert (f.getframerate(),f.getnchannels(),f.getnframes())==(48000,2,args["seconds"]*48000)
                    data=path.read_bytes()
                    name=renderer+".wav"
                else:
                    with q.open_media(job["id"], "video")[0] as stream:
                        data=stream.read()
                    with av.open(io.BytesIO(data)) as container:
                        v=container.streams.video[0]
                        rate=24 if renderer==cq.caps.WAN else 16
                        times=[frame.pts*frame.time_base for frame in container.decode(video=0)]
                        expected = (832,468) if aspect=="16:9" else (468,832)
                        assert (v.width,v.height,v.average_rate,len(times))==(*expected,rate,frames)
                        assert all(t*rate==n for n,t in enumerate(times))
                    if conditioned:
                        assert checksum((stage/"reference.png").read_bytes())==last_hash
                    last=job["id"]
                    last_hash=checksum((stage/"last-frame.png").read_bytes())
                    run.update(frames=len(times),fps=rate,conditioned=bool(conditioned))
                    name="take-"+str(i)+".mp4"
                run.update(sha256=checksum(data),validated=True)
                artifacts[name]=[checksum(data),base64.b64encode(data).decode()]
            except Exception as error:
                run.update(error=type(error).__name__+": "+str(error)[:160],validated=False)
            run.update(after_mib=measure(),peak_mib_c_w=list(peak.values()),elapsed=round(time.monotonic()-start,3))
            if not run["validated"] and renderer==models[0]:
                break
    finally:
        q.close()
    emit(dict(visible_gpu_ids=list(peak),runs=runs,artifacts=artifacts,
              peak_bytes=int(Path("/sys/fs/cgroup/memory.peak").read_text()),
              helpers={k:checksum(v.encode()) for k,v in helpers.items()}))
'''


def candidate(label, effects=True, audio_only=False):
    rig, _, count, _ = PROFILES[label]
    models = [caps.WAN]
    pins = dict([caps.WAN_CACHE])
    if count > 2:
        models = [caps.A14B if count==4 else caps.A14B_BLACKWELL[count], creator_wan_i2v.MODEL, caps.WAN]
        pins.update([caps.A14B_WEIGHTS,caps.I2V_WEIGHTS])
    if effects:
        pins[creator_effects.PLANNER]=creator_effects.REVISION
    audio=True
    if audio:
        pins[creator_music.MODEL]=creator_music.REVISION
    helpers = {p.name: p.read_text() for p in (ROOT / "coresome").glob("creator_*.py")}
    helpers["application_server.py"] = (ROOT / "coresome/application_server.py").read_text()
    sequence=[] if audio_only else models+[caps.WAN]
    sequence+=(["effect"] if effects else [])+(["music30","music10","music60"] if audio else [])
    if not sequence:
        raise ValueError("No jobs.")
    if count == 2:
        if not effects or audio_only:
            raise ValueError("Dual-GPU comparison requires the full protected cache and a warm video pair.")
        sequence = [caps.WAN, caps.WAN, "effect", "music30"]
    canvases = []
    if label.startswith("canvas-"):
        if not effects or audio_only:
            raise ValueError("Check the installed model cache first.")
        canvases = [("9:16",49)]*2 + [("16:9",81)]*2 + [("9:16",81)]*2
        sequence = [caps.WAN]*len(canvases)
    if label=="canvas-refined":
        canvases[-2:]=[("16:9",49)]*2
    values=dict(count=count,refined=label=="canvas-refined",canvases=canvases,models=models,effects=effects,audio=audio,sequence=sequence,helpers=helpers,PROMPT=PROMPT,EXCLUDE=EXCLUDE)
    script=CLIENT+"".join(f"{key}={value!r}\n" for key,value in values.items())+PROGRAM
    compile(script,"<private-canary>","exec")
    return script,pins


def run(label, output, audio_only=False):
    rig,gpu,count,price=PROFILES[label]
    campaign = "phase252" if count == 2 or label.startswith("canvas-") else "phase251"
    baseline = "0.4.54-studio-rig3" if campaign=="phase252" and rig == "rig3" else "0.4.53-power-"+rig
    bridge=ControlBridge(Path.home()/".ssh/pcg-hostinger-edge-ed25519","100.119.169.43")
    try:
        view=request_ok(bridge,"GET","/api/v1/overview")[1]
        host=next(x for x in view["hosts"] if x["host_id"]==rig)
        ready={x["cache_id"]:x["revision"] for x in host["model_cache"]["entries"] if x["state"]=="ready"}
        script,pins=candidate(label,ready.get(creator_effects.PLANNER)==creator_effects.REVISION,audio_only)
        if (host["status"]!="ONLINE" or not host["scheduling_enabled"] or host["storage"]["cache_outstanding_bytes"]
            or host["agent_version"] != baseline or not pins.items()<=ready.items()
            or any(g.get("instance_id") or g.get("orphaned_local_claim") for g in view["gpus"] if g["host_id"]==rig)):
            raise RuntimeError("Host busy, policy or protected caches unavailable.")
        intervals=request_ok(bridge,"GET","/api/v1/usage")[1]["intervals"]
        previous=[i for i in intervals if i["name"].startswith("qual-"+campaign+"-") and "-"+rig+"-" in i["name"]]
        timeout=2000 if count>2 else 930
        if any(i["stopped_at"] is None for i in previous) or (sum(float(i["billable_seconds"]) for i in previous)+timeout+900)*1.62>(2 if campaign=="phase252" else 25)*3600:
            raise RuntimeError("Reconcile open intervals or the qualification budget first.")
        output.mkdir(mode=0o700)
        with tempfile.TemporaryDirectory() as work:
            key=Path(work)/"key"
            subprocess.run(["ssh-keygen","-q","-t","ed25519","-N","","-f",str(key)],check=True)
            repo,digest=(("activation/creator-narration",caps.VOICE_IMAGE) if label=="high" else
                         ("phase20/comfyui-remediated",caps.WAN_IMAGE))
            result=qualify_case(bridge,Path.home()/".ssh/pcg-rig-audit-ed25519",key,key.with_suffix(".pub").read_text().strip(),
              image_ref=f"100.106.202.56:9500/{repo}@{digest}",
              image_id=caps.CLASSIC_CREATIVE_IMAGE if rig=="rig3" else digest,
              registry_digest=digest,template_id="comfyui-video",template_version="phase5s",cuda_version="12.8",
              suite=campaign+"-"+label,rig=rig,gpu_models=["NVIDIA GeForce "+gpu],gpu_count=count,
              model_id=caps.WAN_SCOPE if count<=2 else caps.A14B_SCOPE,model_cache_ids=list(pins),model_cache_revisions=pins,
              custom_script=script,workload_timeout_s=timeout)
        own=[i for i in request_ok(bridge,"GET","/api/v1/usage")[1]["intervals"] if i["instance_id"]==result["deployment_id"]]
        if not own or any(i["stopped_at"] is None for i in own):
            raise RuntimeError("Outstanding qualification usage.")
    finally:
        bridge.close()
    work=result["workload"]
    if set(work.pop("visible_gpu_ids"))!=set(result.pop("gpu_uuids")):
        raise RuntimeError("GPU scope disagreement.")
    for field in ("deployment_id","gpu_topologies","host_key_fingerprint","image_ref","name","rig"):
        result.pop(field,None)
    result["gpu_driver_versions"]=sorted(set(result["gpu_driver_versions"].values()))
    seconds=sum(Decimal(str(i["billable_seconds"])) for i in own)
    result.update(cache_revisions=pins,ready_seconds=float(seconds),rate_usd=float(price),
        equivalent_usd=round(float(seconds*Decimal(price)/3600),6),customer_charge_usd=0,exact_gpu_scope=True,closed_intervals=len(own))
    for name,(digest,encoded) in work.pop("artifacts").items():
        data=base64.b64decode(encoded,validate=True)
        allowed={"effect.wav","music10.wav","music30.wav","music60.wav",*(f"take-{i}.mp4" for i in range(6))}
        if name not in allowed or hashlib.sha256(data).hexdigest()!=digest:
            raise RuntimeError("Artifact verification failed.")
        (output/name).write_bytes(data)
    (output/"run.json").write_text(json.dumps(result,indent=2)+"\n")
    print(label,float(seconds),[(r["renderer"],r["validated"],r["elapsed"]) for r in work["runs"]])
    if not all(r["validated"] for r in work["runs"]):
        raise SystemExit(2)


if __name__=="__main__":
    signal.signal(signal.SIGTERM,interrupted)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("label",choices=PROFILES)
    parser.add_argument("output",type=Path)
    parser.add_argument("--audio-only",action="store_true")
    args=parser.parse_args()
    run(args.label,args.output,args.audio_only)
