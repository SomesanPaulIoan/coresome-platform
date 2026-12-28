"""Private queue canary. Never grants a catalog capability or changes an installed helper."""
import argparse
from pathlib import Path
import signal
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase24_2.first_light import CLIENT, PROMPT, EXCLUDE, SCOPES, interrupted, run

CHECK = r'''
import base64, os, sys, tempfile, subprocess
from pathlib import Path
import time, json, uuid, io
from PIL import Image
import av

def measure():
    rows = subprocess.check_output(["nvidia-smi", "--query-gpu=uuid,memory.used,temperature.gpu,power.draw",
                                    "--format=csv,noheader,nounits"], text=True, timeout=8)
    sample = {}
    for row in rows.splitlines():
        device, *values = row.split(", ")
        sample[device] = list(map(float, values))
        peak[device] = list(map(max, peak.get(device, [0, 0, 0]), sample[device]))
    if len(sample) != count or any(item[1] >= 82 for item in peak.values()):
        raise RuntimeError("GPU count or thermal safety check failed.")
    return [int(row[0]) for row in sample.values()]

def call(path, *, method, payload, timeout):
    req = urllib.request.Request("http://127.0.0.1:8188" + path,
            None if payload is None else json.dumps(payload).encode(),
            {"Content-Type":"application/json"}, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.status, json.loads(response.read() or b"{}")

peak, runs, artifacts = {}, [], {}
assert meta()["fps"] == 16
with tempfile.TemporaryDirectory(dir="/workspace", prefix="switch-") as work:
    root = Path(work)
    for name, code in helpers.items():
        path = root / name
        path.write_text(code)
        path.chmod(0o444)
    sys.path.insert(0, work)
    import creator_queue as cq, creator_a14b, creator_wan_i2v
    import application_server as app
    assert creator_a14b.cache_ready(primary)
    comfy = secondary == cq.caps.WAN
    assert (app._comfy_model_state(secondary)["state"] == "ready" if comfy else creator_wan_i2v.cache_ready())
    # Use a private queue database while exercising the instance's actual Comfy input/output.
    class Candidate(cq.CreatorQueue):
        def _initialize_paths(self):
            self.private = root / "state"
            self.staging = self.private / "staging"
            self.references = self.private / "references"
            super()._initialize_paths()
    q = Candidate(app.COMFY_BASE, call, lambda args: app._comfy_workflow(args,studio=True),
                  model=primary, models=(primary, secondary))
    try:
        project = q.save_project({"request_id":str(uuid.uuid4()), "title":"Switch acceptance",
            "scenes":[{"id":str(uuid.uuid4()), "title":"Dawn"}]})
        for i, renderer in enumerate((primary, secondary, primary)):
            peak = {}
            before = measure()
            rate = 24 if renderer == cq.caps.WAN else 16
            args = dict(request_id=str(uuid.uuid4()), renderer=renderer, aspect="16:9", length=49, steps=20,
                        project_id=project["id"], version=project["version"], seed=614275+i,
                        prompt=PROMPT if i != 1 else "Continue gliding forward along the same coastline, gradually descending towards the turquoise water. Maintain light, horizon and camera speed.",
                        negative_prompt=EXCLUDE)
            if i == 1:
                args["continue_from"] = job["id"]
            start = time.monotonic()
            job = q.submit(args)
            assert job["id"] == q.submit(args)["id"]
            states = []
            while time.monotonic() - start < 620:
                measure()
                job = q.get_job(job["id"])
                if not states or states[-1] != job["state"]:
                    states.append(job["state"])
                if job["state"] == "completed":
                    break
                if job["state"] in ("failed", "cancelled"):
                    raise RuntimeError(job.get("error", "Interrupted"))
                time.sleep(2)
            else:
                q.cancel(job["id"])
                raise TimeoutError("Generation deadline reached.")
            after = measure()
            output = job["output"]
            with q.open_media(job["id"], "video")[0] as stream:
                data = stream.read()
            with av.open(io.BytesIO(data)) as container:
                video = container.streams.video[0]
                times = [frame.pts * frame.time_base for frame in container.decode(video=0)]
                assert (video.width,video.height,video.average_rate,len(times)) == (832,468,rate,49)
                assert all(t * rate == n for n,t in enumerate(times))
            stage = q.staging / job["id"]
            runtime = {} if rate == 24 else json.loads((stage / "runtime.json").read_text())
            if i == 1:
                assert checksum((stage / "reference.png").read_bytes()) == last
            last = checksum((stage / "last-frame.png").read_bytes())
            if runtime:
                assert all(x > 0 for x in (runtime.get("peak_cuda_allocated_bytes") or runtime["peak_allocated_bytes_by_device"]))
            runs.append(dict(renderer=renderer, fps=rate, states=states, runtime=runtime, before_mib=before, after_mib=after,
                peak_mib_c_w=list(peak.values()), elapsed=round(time.monotonic()-start,3), frames=len(times),
                continued=i==1, prompt=args["prompt"], seed=args["seed"], sha256=checksum(data)))
            artifacts[("sample.mp4","extension-5.mp4","master.mp4")[i]] = [checksum(data),base64.b64encode(data).decode()]
    finally:
        q.close()
    audio = {}
    if with_audio:
        # The candidate is staged only in the short-lived QA volume. It is not a cache grant.
        values = dict(seconds=30, seed=618401, prompt="Calm cinematic sunrise, soft piano and warm sustained strings with a gradual uplifting instrumental swell")
        before = measure()
        peak = {}
        start = time.monotonic()
        command = [sys.executable,"-I","-B","-c",
              "import sys,json;from pathlib import Path;sys.path.insert(0,sys.argv[1]);import creator_music as music;"
              "root=Path(sys.argv[1]);values=music.settings(json.loads(sys.argv[2]));"
              "data=music.render(values, root/'score.wav', Path('/workspace/qualification-ace.safetensors'));"
              "(root/'audio.json').write_text(json.dumps(data))",str(root),json.dumps(values)]
        with subprocess.Popen(command, stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL) as child:
            try:
                while child.poll() is None:
                    measure()
                    if time.monotonic()-start>210: raise TimeoutError("Audio deadline reached.")
                    time.sleep(.5)
            finally:
                if child.poll() is None:
                    child.kill()
                    child.wait()
        peak_audio=list(peak.values())
        after=measure()
        audio=dict(before_mib=before,after_mib=after,peak_mib_c_w=peak_audio,
                   elapsed=round(time.monotonic()-start,3),settings=values,exit_code=child.returncode)
        if child.returncode==0:
            audio.update(json.loads((root/"audio.json").read_text()))
            data=(root/"score.wav").read_bytes()
            artifacts["music.wav"]=[checksum(data),base64.b64encode(data).decode()]
    emit(dict(visible_gpu_ids=list(peak),runs=runs,audio=audio,artifacts=artifacts,
              peak_bytes=int(Path("/sys/fs/cgroup/memory.peak").read_text()),
              helpers={k:checksum(v.encode()) for k,v in helpers.items()}))
'''


def candidate(scope="t2v-5080-5", with_audio=False):
    helpers = {p.name: p.read_text() for p in (ROOT / "coresome").glob("creator_*.py")}
    helpers["application_server.py"] = (ROOT / "coresome/application_server.py").read_text()
    second = "ti2v-4090" if scope == "t2v-4090-4" else "i2v-5080-5"
    values = dict(helpers=helpers, with_audio=with_audio, primary=SCOPES[scope].renderer, secondary=SCOPES[second].renderer,
                  count=SCOPES[scope].count, PROMPT=PROMPT, EXCLUDE=EXCLUDE)
    script = CLIENT + "".join(f"{key}={value!r}\n" for key, value in values.items()) + CHECK
    compile(script, "<switch>", "exec")
    return script


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupted)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--scope", choices=("t2v-4090-4","t2v-5080-5"), default="t2v-5080-5")
    parser.add_argument("--checkpoint", type=Path)
    args = parser.parse_args()
    from scripts.phase25.soundtrack import staged_checkpoint
    runner = staged_checkpoint(args.checkpoint) if args.checkpoint else None
    run(SCOPES[args.scope], candidate(args.scope, bool(runner)), "switch", 2400, args.output, campaign="phase25",
        workload_runner=runner)
