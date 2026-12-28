"""One bounded private native canary. Never edits the installed agent or published manifest."""
import argparse
from pathlib import Path
import signal
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase24_2.first_light import EXCLUDE, PROMPT, PROBE, SCOPES, interrupted, run

SCRIPT = r"""
import av, hashlib, io, json, sys, tempfile, time, urllib.request, uuid
from pathlib import Path

def upstream(path, *, method, payload, timeout):
    if (path, method, payload) != ("/queue", "GET", None):
        raise ValueError("Unexpected upstream operation.")
    with urllib.request.urlopen("http://127.0.0.1:8188/queue", timeout=timeout) as response:
        return response.status, json.load(response)

with urllib.request.urlopen("http://127.0.0.1:8899/api/meta", timeout=10) as response:
    live = json.load(response)
assert live["selected_model_id"] == MODEL
assert [832,480] in [row["size"] for row in live["creator_studio"]["native_sizes"]]
assert upstream("/queue",method="GET",payload=None,timeout=10)[0] == 200
with tempfile.TemporaryDirectory(dir="/workspace", prefix="private-qualification-") as work:
    root = Path(work)
    for name, content in MODULES.items():
        (root / name).write_text(content)
    sys.path.insert(0, work)
    import creator_queue
    assert Path(creator_queue.__file__).parent == root
    q = creator_queue.CreatorQueue(root/"ComfyUI", upstream, None, model=MODEL)
    try:
        job = q.submit({"request_id":str(uuid.uuid4()), "aspect":ASPECT, "length":FRAMES,
                        "prompt":PROMPT,"negative_prompt":EXCLUDE, "seed":614275, "steps":20})
        history = []
        end = time.monotonic() + 970
        while time.monotonic() < end:
            measure()
            item = q.get_job(job["id"])
            if not history or history[-1] != item["state"]:
                history.append(item["state"])
            if item["state"] in ("failed","completed","cancelled"):
                break
            time.sleep(3)
        if item["state"] != "completed":
            raise RuntimeError("Private candidate did not finish.")
        assert (item["settings"]["width"],item["settings"]["height"],item["settings"]["length"]) == (*NATIVE, FRAMES)
        with q.open_media(job["id"], "video")[0] as content:
            data = content.read()
        with av.open(io.BytesIO(data)) as container:
            video = container.streams.video[0]
            assert (video.width,video.height,video.average_rate) == (*OUTPUT, 16)
            assert [f.pts * f.time_base for f in container.decode(video=0)] == [i/16 for i in range(FRAMES)]
        from PIL import Image
        with Image.open(q.staging/job["id"]/"last-frame.png") as last:
            assert last.size == NATIVE
        runtime = json.loads((q.staging/job["id"]/"runtime.json").read_text())
        print("CORESOME_QUALIFICATION_JSON="+json.dumps({
            "private_candidate":True, "live_manifest":live["creator_studio"]["native_sizes"],
            "module_sha256":{n:hashlib.sha256(content.encode()).hexdigest() for n,content in MODULES.items()},
            "visible_gpu_ids":list(peak), "driver_peak_mib_c_w":list(peak.values()), "runtime":runtime,
            "container_peak_bytes":int(Path("/sys/fs/cgroup/memory.peak").read_text()),
            "frames":FRAMES,"fps":16,"native":NATIVE,"encoded":OUTPUT,"steps":20,"seed":614275,
            "prompt":PROMPT,"negative_prompt":EXCLUDE,"stages":history,
            "job_seconds":round(item["finished_at"]-item["started_at"],3),
            "artifacts":{"sample.mp4":[hashlib.sha256(data).hexdigest(),base64.b64encode(data).decode()]},
        }))
    finally:
        q.close()
"""


def candidate(scope, case="standard81"):
    # Load modules from the checkout so an exported source tree also works.
    # Their exact hashes are recorded in each result.
    modules = {f"creator_{name}.py": (ROOT / "coresome" / f"creator_{name}.py").read_text()
               for name in ("a14b", "capabilities", "queue", "wan_i2v", "media",
                            "qwen_image", "storyboard", "storyboard_cpu")}
    manifest = modules["creator_capabilities.py"]
    if case == "standard81":
        aspect, frames, native, output = "16:9", 81, (832,480), (832,468)
        if scope.count not in (4, 5):
            raise ValueError("This host has no reviewed 81-frame canary.")
        # Replay the exact scoped manifest. Never extend the six-card row.
        old = new = "(832, 480): (49, 81, 121)" if scope.count == 4 else "(832, 480): (49, 81) if model == A14B_BLACKWELL[5]"
    elif case in ("hd-horizontal", "hd-vertical") and scope.count in (4, 6):
        # The private worker receives full native dimensions. The normal Studio
        # encoder trims four pixels at each opposing edge without resampling.
        aspect, frames = "isolated-crop", 9
        native, output = ((1920,1088),(1920,1080)) if case == "hd-horizontal" else ((1088,1920),(1080,1920))
        old = '        if model == A14B:\n            presets.extend'
        new = (f'        if model == {scope.renderer!r}:\n'
               f'            native = {{**native, {native!r}: (9,)}}\n'
               f'            presets.append(_preset("isolated-crop", "Qualification only", {native!r}, {output!r}))\n'
               + old)
    else:
        raise ValueError("This host has no approved test case for the requested canvas.")
    if manifest.count(old) != 1:
        raise ValueError("The reviewed baseline changed.")
    modules["creator_capabilities.py"] = manifest.replace(old, new)
    for filename, code in modules.items():
        compile(code, filename, "exec")
    script = (f"ASPECT={aspect!r}\nFRAMES={frames}\nNATIVE={native!r}\nOUTPUT={output!r}\n"
              f"MODULES={modules!r}\nMODEL={scope.renderer!r}\nCOUNT={scope.count}\n"
              f"PROMPT={PROMPT!r}\nEXCLUDE={EXCLUDE!r}\n" + PROBE[:PROBE.index("profile = meta()")] + SCRIPT)
    compile(script, "<candidate>", "exec")
    return script


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupted)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scope", choices=("t2v-4090-4", "t2v-5080-5", "t2v-5080-6"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--case", choices=("standard81","hd-horizontal","hd-vertical"), default="standard81")
    args = parser.parse_args()
    selected = SCOPES[args.scope]
    label = "native81" if args.case == "standard81" else args.case
    run(selected, candidate(selected, args.case), label, 1080, args.output)
