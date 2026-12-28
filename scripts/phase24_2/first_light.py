"""Run a bounded First Light sample via the existing isolated Studio qualification owner."""
import argparse
import base64
import hashlib
import json
import signal
import subprocess
import sys
import tempfile
import urllib.request
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase22_3.qualify_studio import CLIENT, SCOPES, STORYBOARD_REVISION, live_offer_ready
from coresome import creator_capabilities as caps
from tools.live_qualification import ControlBridge, qualify_case, request_ok

PROMPT = (
    "Photorealistic aerial travel cinematography. One smooth unbroken forward glide above a crystal clear "
    "turquoise lagoon toward the tip of a lush tropical island at sunrise. On the right, a crescent of "
    "pristine white sand curves into the distance below dense green coconut palms. On the left, tiny "
    "ripples in the transparent water catch warm gold reflections. Fine white surf washes gently ashore. "
    "Low peach sunlight from the right grazes the palm canopy. Stable level horizon in the upper third, "
    "constant speed, natural parallax, fine realistic ocean textures, subtle film color."
)
EXCLUDE = ("aircraft, quadcopters, drones, propellers, wings, camera equipment, shadows of equipment, "
           "people, boats, buildings, letters, text, watermarks, logos, jitter, cuts, roll, time lapse, "
           "underwater, flicker, morphing coastline, oversaturated colors, illustration")
PROBE = r"""
import base64
import subprocess

def measure():
    rows = subprocess.check_output(["nvidia-smi", "--query-gpu=uuid,memory.used,temperature.gpu,power.draw",
                                    "--format=csv,noheader,nounits"], text=True, timeout=8)
    for row in rows.splitlines():
        device, *values = row.split(", ")
        peak[device] = list(map(max, peak.get(device, [0, 0, 0]), map(float, values)))
    if len(peak) != COUNT or any(item[1] >= 82 for item in peak.values()):
        raise RuntimeError("GPU count or thermal safety check failed.")

peak = {}
profile = meta()
assert profile["fps"] == 16 and profile["image_conditioning"] is False
assert any(entry["size"] == [832, 480] and FRAMES in entry["frames"] for entry in profile["native_sizes"])
measure()
verified = []
if COUNT == 4:
    assert request("api/creator/queue/pause", {})["paused"]
    for preset in profile["presets"]:
        lengths = next(row["frames"] for row in profile["native_sizes"] if row["size"] == preset["native"])
        for length in lengths:
            body = {"aspect": preset["id"], "width": preset["native"][0], "height": preset["native"][1],
                    "length": length, "prompt": PROMPT, "negative_prompt": EXCLUDE, "steps": 20}
            accepted = request("api/creator/jobs", body)
            assert accepted["state"] == "queued" and accepted["settings"]["length"] == length
            assert request("api/creator/jobs/" + accepted["id"] + "/cancel", {})["state"] == "cancelled"
            verified.append([preset["id"], length])
    try:
        request("api/creator/jobs", {"aspect": "16:9 HD", "length": 121, "prompt": PROMPT})
    except RuntimeError as error:
        assert "returned 400" in str(error)
    else:
        raise RuntimeError("HD unexpectedly accepted 121 frames.")
    assert not request("api/creator/queue/resume", {})["paused"]
project = request("api/creator/projects/save", {
    "title": "First Light", "canvas": {"aspect": "16:9"},
    "scenes": [{"id": str(uuid.uuid4()), "title": "The lagoon", "visual_prompt": PROMPT,
                "negative_prompt": EXCLUDE, "length": FRAMES, "seed": SEED}],
})
submission = {"id": project["id"], "version": project["version"], "scene_id": project["scenes"][0]["id"],
              "request_id": str(uuid.uuid4())}
queued = request("api/creator/projects/generate", submission)
assert request("api/creator/projects/generate", submission) == queued
identifier, = queued["jobs"]
deadline = time.monotonic() + DEADLINE
states = []
while time.monotonic() < deadline:
    measure()
    record = request("api/creator/jobs/" + identifier)
    if not states or states[-1] != record["state"]:
        states.append(record["state"])
    if record["state"] == "completed":
        break
    if record["state"] in ("failed", "cancelled"):
        raise RuntimeError("Studio did not complete the sample.")
    time.sleep(3)
else:
    raise TimeoutError("Sample deadline reached.")
settings, output = record["settings"], record["output"]
assert (settings["width"], settings["height"], settings["length"], settings["seed"]) == (832, 480, FRAMES, SEED)
assert EXCLUDE in settings["negative_prompt"] and PROMPT in settings["prompt"]
media = request(output["url"])
last = request(output["last_frame_url"])
with Image.open(io.BytesIO(last)) as frame:
    assert frame.size == (832, 480)
with av.open(io.BytesIO(media)) as container:
    video = container.streams.video[0]
    assert (video.width, video.height, video.average_rate) == (832, 468, 16)
    timestamps = [frame.pts * frame.time_base for frame in container.decode(video=0)]
    assert len(timestamps) == FRAMES and all(t == i / 16 for i, t in enumerate(timestamps))
runtime = json.loads((Path("/workspace/.coresome-creator/staging") / identifier / "runtime.json").read_text())
emit({"visible_gpu_ids": list(peak), "driver_peak_mib_c_w": list(peak.values()), "runtime": runtime,
      "container_peak_bytes": int(Path("/sys/fs/cgroup/memory.peak").read_text()),
      "controls": {key:profile[key] for key in ("native_sizes","presets","fps","name","image_conditioning","default_frames","default","alignment","fixed_steps")},
      "accepted_and_cancelled": verified, "hd_121_rejected": bool(verified),
      "frames": FRAMES, "fps": 16, "native": [832,480], "encoded": [832,468], "seed": SEED, "steps": 20,
      "prompt": PROMPT, "negative_prompt": EXCLUDE, "stages": states, "idempotent_submit": True,
      "job_seconds": round(record["finished_at"] - record["started_at"],3),
      "artifacts": {name: [checksum(data), base64.b64encode(data).decode()]
                    for name, data in (("sample.mp4", media), ("last.png", last))}})
"""


def run(scope, script, label, timeout, output, *, workload_runner=None, campaign="phase242", creator_portability=False):
    if campaign not in ("phase242", "phase243", "phase25"):
        raise ValueError("Unrecognized internal qualification campaign.")
    narrator = scope.model_id == caps.WAN_SCOPE
    image_id = caps.VOICE_IMAGE if narrator else scope.image_id
    digest = caps.VOICE_IMAGE if narrator else scope.registry_digest
    repo = "activation/creator-narration" if narrator else "phase20/comfyui-remediated"
    pins = dict((*scope.caches, ("qwen3-0.6b", STORYBOARD_REVISION)))
    with urllib.request.urlopen("https://coresome.eu/api/v1/public/models", timeout=15) as response:
        model = next(m for m in json.load(response)["models"] if m["id"] == scope.model_id)
    offer, = [c for c in model["configurations"] if c["gpu_count"] == scope.count
              and c["gpu_model"] == "NVIDIA GeForce " + scope.gpu]
    rate = Decimal(str(offer["hourly_usd"]))
    if rate <= 0 or rate > Decimal("1.62"):
        raise ValueError("Review the current rate before running.")
    bridge = ControlBridge(Path.home() / ".ssh/pcg-hostinger-edge-ed25519", "100.119.169.43")
    try:
        overview = request_ok(bridge, "GET", "/api/v1/overview")[1]
        host = next(h for h in overview["hosts"] if h["host_id"] == scope.host)
        storage = host["storage"]
        if (host["status"] != "ONLINE" or not host["scheduling_enabled"] or not live_offer_ready(bridge, scope)
                or storage["mandatory_reserve_bytes"] <= 0
                or storage["physical_available_bytes"] < storage["mandatory_reserve_bytes"]
                or any(g.get("instance_id") or g.get("orphaned_local_claim")
                       for g in overview["gpus"] if g["host_id"] == scope.host)):
            raise RuntimeError("The exact host is busy or unavailable.")
        intervals = request_ok(bridge, "GET", "/api/v1/usage")[1]["intervals"]
        previous = [i for i in intervals if i["name"].startswith("qual-" + campaign + "-")]
        # Reserve at most $8 of the phase allowance for physical probes, including
        # failed attempts. Price all intervals at the highest approved hourly rate.
        # Phase 24.3 has its own confirmed $21.985417 ceiling and separate $4 per-host sublimits.
        if scope.host not in ("rig2", "rig3"):
            raise ValueError("This host has no campaign allowance.")
        # Phase 25 has independent owner authorization. Bound each canary
        # and reconcile closed usage before starting another on that host.
        cap = 25 if campaign == "phase25" else 4
        if campaign == "phase25" and not 0 < timeout <= 2400:
            raise ValueError("Check the Phase 25 canary deadline.")
        previous = [i for i in previous if "-" + scope.host + "-" in i["name"]]
        if (any(i["stopped_at"] is None for i in previous)
                or (sum(float(i["billable_seconds"]) for i in previous) + timeout + 900) * 1.62 > cap * 3600):
            raise RuntimeError("Reconcile open intervals or the qualification budget first.")
        output.mkdir(mode=0o700)
        with tempfile.TemporaryDirectory(prefix="coresome-first-light-") as directory:
            key = Path(directory) / "key"
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
            result = qualify_case(
                bridge, Path.home() / ".ssh/pcg-rig-audit-ed25519", key, key.with_suffix(".pub").read_text().strip(),
                image_ref=f"100.106.202.56:9500/{repo}@{digest}",
                image_id=image_id, registry_digest=digest, template_id="comfyui-video",
                template_version="phase5s", cuda_version="12.8", suite=campaign + "-" + label, rig=scope.host,
                gpu_models=["NVIDIA GeForce " + scope.gpu], gpu_count=scope.count, model_id=scope.model_id,
                model_cache_ids=list(pins), model_cache_revisions=pins, custom_script=script, workload_timeout_s=timeout,
                workload_runner=workload_runner,
                creator_portability=creator_portability,
            )
        own = [i for i in request_ok(bridge, "GET", "/api/v1/usage")[1]["intervals"]
               if i["instance_id"] == result["deployment_id"]]
        if not own or any(i["stopped_at"] is None for i in own):
            raise RuntimeError("Check qualification interval closure.")
    finally:
        bridge.close()
    work = result["workload"]
    if set(work.pop("visible_gpu_ids")) != set(result.pop("gpu_uuids")):
        raise RuntimeError("The exact GPU scope did not match.")
    for field in ("deployment_id", "gpu_topologies", "host_key_fingerprint", "image_ref", "name", "rig"):
        result.pop(field, None)
    result["gpu_driver_versions"] = sorted(set(result["gpu_driver_versions"].values()))
    ready = sum(Decimal(str(i["billable_seconds"])) for i in own)
    result.update(cache_revisions=pins, ready_seconds=float(ready), rate_usd=float(rate),
                  equivalent_usd=round(float(ready * rate / 3600), 6), customer_charge_usd=0,
                  closed_intervals=len(own), exact_gpu_scope=True)
    for name, (digest, encoded) in work.pop("artifacts").items():
        data = base64.b64decode(encoded, validate=True)
        allowed = {"sample.mp4", "last.png", "master.mp4", "extension-5.mp4", "extension-10.mp4"}
        if campaign == "phase25" and label in ("music", "switch"):
            allowed.add("music.wav")
        if name not in allowed or hashlib.sha256(data).hexdigest() != digest:
            raise RuntimeError("Unexpected media or checksum.")
        (output / name).write_bytes(data)
        work.setdefault("sha256", {})[name] = digest
    (output / "run.json").write_text(json.dumps(result, indent=2) + "\n")
    print("Closed READY seconds", float(ready), "equivalent USD", result["equivalent_usd"])


def interrupted(*_):
    raise KeyboardInterrupt


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupted)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scope", choices=("t2v-4090-4", "t2v-5080-5", "t2v-5080-6"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--seed", type=int, default=614275)
    parser.add_argument("--landscape-81", action="store_true", help="Verify the measured Rig 2 profile on the installed runtime")
    args = parser.parse_args()
    scope = SCOPES[args.scope]
    frames, seconds = (121, 1300) if scope.count == 4 else (49, 520)
    if args.landscape_81:
        if scope.count != 4:
            parser.error("The 81-frame profile requires the exact four-4090 scope.")
        frames, seconds = 81, 850
    probe = (f"PROMPT={PROMPT!r}\nEXCLUDE={EXCLUDE!r}\nSEED={args.seed!r}\n"
             f"COUNT={scope.count}\nFRAMES={frames}\nDEADLINE={seconds}\n" + CLIENT + PROBE)
    run(scope, probe, "managed81" if args.landscape_81 else "opening", seconds + 100, args.output)
