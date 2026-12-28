"""Measure multi-clip duration targets on an isolated production Studio test deployment."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import signal
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from scripts.phase24_2.continuation import CLIENT, EXTENSION, EXCLUDE, PROBE, SCOPES, interrupted, run

BASELINE = ROOT/"docs/evidence/phase24-2/agent81-release.json"
SCOPE = SCOPES["ti2v-4090"]
SERVER = """
import application_server as app
app.APP_PORT=8901
assert app._creator_selected() and app._creator_model() == app.creator_capabilities.WAN
app.main()
"""
ISOLATE = r"""
import hashlib, json, os, signal, subprocess, sys, tempfile, urllib.request
from pathlib import Path
with urllib.request.urlopen("http://127.0.0.1:8899/api/meta",timeout=10) as response:
    original = json.load(response)
assert original["selected_model_id"] == RENDERER
assert original["creator_studio"]["video_extension"]
with tempfile.TemporaryDirectory(dir="/workspace",prefix="target-duration-") as work:
    root = Path(work)
    installed = Path("/run/coresome")
    for filename,digest in HASHES.items():
        data = (installed/filename).read_bytes()
        assert hashlib.sha256(data).hexdigest() == digest
        if filename == "creator_queue.py":
            start = data.index(b"    def _extension_plan(")
            end = data.index(b"    def ambient_loop(", start)
            data = data[:start] + METHODS + data[end:]
            queue_sha256 = hashlib.sha256(data).hexdigest()
            # Keep the application database, jobs and references separate from
            # the installed server while using the real ComfyUI input directory.
            old = b'self.private = self.workspace / ".coresome-creator"'
            assert data.count(old) == 1
            data = data.replace(old,b'self.private = Path.cwd() / ".coresome-creator"')
        (root/filename).write_bytes(data)
        (root/filename).chmod(0o444)
    with subprocess.Popen([sys.executable,"-B","-c",SERVER],cwd=work,start_new_session=True,
            stdout=subprocess.DEVNULL, env={**os.environ,"CORESOME_APPLICATION_KIND":"comfyui",
                "CORESOME_COMFY_PROFILE":"video","CORESOME_UPSTREAM_PORT":"8188",
                "CORESOME_SELECTED_MODEL_ID":MODEL}) as service:
        try:
            exec(CHECK,globals())
        finally:
            if service.poll() is None:
                os.killpg(service.pid, signal.SIGTERM)
                try:
                    service.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(service.pid, signal.SIGKILL)
                    service.wait()
"""
TARGETS = r"""
assert estimate["sequence_options"] == [{"target_seconds":seconds,"count":count} for seconds,count in ((5,2),(10,5),(15,7))]
for invalid in [0,6,16]:
    try:
        request(prefix+"extensions",{**query,"target_seconds":invalid})
    except RuntimeError as error:
        assert "returned 400" in str(error)
    else:
        raise RuntimeError("The duration contract admitted an unreviewed target.")
pending = request(prefix+"extensions",{**query,"target_seconds":10})
assert len(pending["clip_ids"])==5
for key in pending["clip_ids"]+[pending["assembly_id"]]:
    assert request(prefix+"jobs/"+key+"/cancel",{})["state"]=="cancelled"
assert not request(prefix+"queue/resume",{})["paused"]
def pixels(blob):
    with Image.open(io.BytesIO(blob)) as image:
        assert image.size == (832,480)
        return checksum(image.convert("RGB").tobytes())

outputs,artifacts = [],{}
for seconds,count in ((5,2),(10,5),(15,7)):
    data = dict(query,target_seconds=seconds,request_id=str(uuid.uuid4()))
    result = request(prefix+"extensions",data)
    assert request(prefix+"extensions",data)==result and len(result["clip_ids"])==count
    prior=source
    seeds=[]
    for number,job_id in enumerate(result["clip_ids"]):
        clip=complete(job_id,f"{seconds}s clip {number+1}")
        assert clip["settings"]["continue_from"]==prior["id"] and clip["settings"]["prompt"]==motion
        assert clip["output"]["frames"]==49 and clip["settings"]["length"]==49
        assert pixels(request(prior["output"]["last_frame_url"]))==pixels(request(prefix+"media/"+clip["id"]+"/prepared"))
        seeds.append(clip["settings"]["seed"])
        prior=clip
    edit=complete(result["assembly_id"],f"{seconds}s assembly")
    assert edit["settings"]["clips"]==[source["id"],*result["clip_ids"]]
    payload=request(edit["output"]["url"])
    with av.open(io.BytesIO(payload)) as container:
        stream=container.streams.video[0]
        assert (stream.average_rate,stream.width,stream.height)==(24,832,468)
        frames=[f.pts*f.time_base*24 for f in container.decode(video=0)]
        assert frames==list(range(len(frames))) and 49+48*count <= len(frames) <= 49*(count+1)
    name="sample.mp4" if seconds==15 else f"extension-{seconds}.mp4"
    artifacts[name]=[checksum(payload),base64.b64encode(payload).decode()]
    outputs.append(dict(target=seconds,count=count,frames=len(frames),additional_seconds=(len(frames)-49)/24,
                        qualified_frames_per_clip=49,seeds=seeds,sha256=checksum(payload)))
    assert checksum(request(source["output"]["url"]))==original
assert request(prefix+"queue/pause",{})["paused"]
replacement = request(prefix+"extensions",dict(query,source_id=edit["id"],replace_last=True,target_seconds=5))
replacement_settings = request(prefix+"jobs/"+replacement["assembly_id"])["settings"]
assert replacement_settings["clips"]==[source["id"],*replacement["clip_ids"]]
for key in replacement["clip_ids"]+[replacement["assembly_id"]]:
    assert request(prefix+"jobs/"+key+"/cancel",{})["state"]=="cancelled"
assert request(prefix+"jobs/"+edit["id"])["state"]=="completed"
emit({"visible_gpu_ids":list(peak),"driver_peak_mib_c_w":list(peak.values()),"jobs":records,
      "container_peak_bytes":int(Path("/sys/fs/cgroup/memory.peak").read_text()),
      "handed_off_exact_native_pixels":14,"original_preserved":True,"cancelled_queued_sequence":True,
      "replacement_queued_and_cancelled":True,"outputs":outputs,"prompt":motion,"negative_prompt":EXCLUDE,
      "queue_sha256_before_test_path_isolation":queue_sha256,"idempotent":True,"fps":24,"frames":len(frames),
      "native":[832,480],"encoded":[832,468],"artifacts":artifacts})
"""


def extension_methods():
    code = (ROOT/"coresome/creator_queue.py").read_bytes()
    start = code.index(b"    def _extension_plan(")
    return code[start:code.index(b"    def ambient_loop(",start)]


def candidate(reference):
    record = json.loads((reference/"run.json").read_bytes())
    image = (reference/"last.png").read_bytes()
    if (not record["exact_gpu_scope"] or not record["terminated"] or len(image)>4*1024**2
            or record["model_id"]!=SCOPES["t2v-4090-4"].model_id
            or hashlib.sha256(image).hexdigest()!=record["workload"]["sha256"]["last.png"]):
        raise ValueError("Check the signed-off reference.")
    hashes = {Path(key).name: value for key, value in json.loads(BASELINE.read_text())["deployed_file_sha256"].items()
              if key.startswith("coresome/creator_") or key == "coresome/application_server.py"}
    check = (CLIENT.replace("127.0.0.1:8899","127.0.0.1:8901") + PROBE[:PROBE.index("profile = meta()")]
             + '\nassert meta()["fps"]==24\n' + EXTENSION[:EXTENSION.index('queued = request(')] + TARGETS)
    compile(check,"<target-check>","exec")
    values = dict(HASHES=hashes, METHODS=extension_methods(), SERVER=SERVER, RENDERER=SCOPE.renderer,
                  MODEL=SCOPE.model_id,CHECK=check,COUNT=1,EXCLUDE=EXCLUDE,REFERENCE_IMAGE=base64.b64encode(image).decode())
    script = "".join(f"{key}={value!r}\n" for key,value in values.items())+ISOLATE
    compile(script,"<target-canary>","exec")
    return script


if __name__ == "__main__":
    signal.signal(signal.SIGTERM,interrupted)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    run(SCOPE,candidate(args.reference),"target-extension",1300,args.output)
