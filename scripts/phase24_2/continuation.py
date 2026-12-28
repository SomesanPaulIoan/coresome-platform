"""One real TI2V extension, cancellation, regeneration and five-voice canary."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import signal
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.phase22_3.qualify_studio import CLIENT, PROBE as PARITY, VOICE_SCRIPTS
from scripts.phase24_2.first_light import EXCLUDE, PROBE, SCOPES, interrupted, run

VOICE_CHECK = PARITY[:PARITY.index("noise = random.Random")]
EXTENSION = r"""
assert not request("api/creator/queue")["jobs"]
reference = request("api/creator/references/upload", base64.b64decode(REFERENCE_IMAGE))
prefix = "api/creator/"
motion = ("Smooth steady forward aerial glide over the same turquoise lagoon at golden sunrise. "
          "The same curved beach and palms remain on the right. Hold course, focal length, pace and horizon.")
body = dict(prompt=motion,negative_prompt=EXCLUDE,aspect="16:9",length=49,reference=reference["id"],seed=614275)
records = []
def complete(identifier, role):
    observations = []
    end = time.monotonic() + 180
    while time.monotonic() < end:
        measure()
        item = request(prefix+"jobs/"+identifier)
        step = (item.get("progress") or {}).get("step")
        view = (item["state"],step)
        if not observations or observations[-1] != view:
            observations.append(view)
        if item["state"] == "completed":
            records.append(dict(role=role, stages=observations, frames=item["output"]["frames"],
                           job_seconds=round(item["finished_at"]-item["started_at"],3)))
            return item
        if item["state"] in ("failed","cancelled"):
            raise RuntimeError("The continuation did not complete.")
        time.sleep(1)
    raise RuntimeError("The continuation exceeded its time limit.")

source = complete(request(prefix+"jobs",body)["id"], "initial")
assert source["output"]["frames"] == 49
original = checksum(request(source["output"]["url"]))
assert request(prefix+"queue/pause",{})["paused"]
query = dict(source_id=source["id"],length=49,seed=521,prompt=motion)
estimate = request(prefix+"extensions/estimate",query)
assert estimate["qualified_lengths"] == [49]
queued = request(prefix+"extensions",query)
for key in ("clip_id","assembly_id"):
    assert request(prefix+"jobs/"+queued[key]+"/cancel",{})["state"] == "cancelled"
assert not request(prefix+"queue/resume",{})["paused"]

def pixels(blob):
    with Image.open(io.BytesIO(blob)) as image:
        assert image.size == (832,480)
        return checksum(image.convert("RGB").tobytes())

def append(source_id, previous, seed, role, replace=False):
    data = dict(query,source_id=source_id,seed=seed,request_id=str(uuid.uuid4()),replace_last=replace)
    result = request(prefix+"extensions",data)
    assert request(prefix+"extensions",data) == result
    clip = complete(result["clip_id"],role)
    assert clip["settings"]["continue_from"] == previous["id"]
    assert pixels(request(previous["output"]["last_frame_url"])) == pixels(request(prefix+"media/"+clip["id"]+"/prepared"))
    export = complete(result["assembly_id"],role+" assembly")
    return clip, export

one, assembly = append(source["id"],source,521,"first")
two, second = append(assembly["id"],one,522,"sequential")
again, final = append(second["id"],one,523,"regenerated",True)
assert final["settings"]["clips"] == [source["id"],one["id"],again["id"]]
assert checksum(request(source["output"]["url"])) == original
assert request(prefix+"jobs/"+second["id"])["state"] == "completed"
data = request(final["output"]["url"])
with av.open(io.BytesIO(data)) as decoded:
    times = [f.pts * f.time_base for f in decoded.decode(video=0)]
    assert len(times) == final["output"]["frames"] and 145 <= len(times) <= 147
    assert all(t == i/24 or abs(float(t)-i/24)<1e-8 for i,t in enumerate(times))
emit({"visible_gpu_ids":list(peak), "driver_peak_mib_c_w":list(peak.values()), "jobs":records,
      "container_peak_bytes":int(Path("/sys/fs/cgroup/memory.peak").read_text()),
      "storyboard":storyboard.get("source"),"voices":voices,"narration_regenerated":True,
      "handed_off_exact_native_pixels":3,"original_preserved":True,"queued_pair_cancelled":True,
      "idempotent":True,"fps":24,"frames":len(times),"native":[832,480],"encoded":[832,468],
      "artifacts":{"sample.mp4":[checksum(data),base64.b64encode(data).decode()]}})
"""

if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupted)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reviewed_take", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    evidence = json.loads((args.reviewed_take / "run.json").read_text())
    frame = (args.reviewed_take / "last.png").read_bytes()
    if (evidence["model_id"] != SCOPES["t2v-4090-4"].model_id or not evidence["terminated"]
            or not evidence["exact_gpu_scope"] or len(frame) > 4 * 1024**2
            or hashlib.sha256(frame).hexdigest() != evidence["workload"]["sha256"]["last.png"]):
        raise SystemExit("Check the verified T2V opening.")
    settings = (f"REFERENCE_IMAGE={base64.b64encode(frame).decode()!r}\nEXCLUDE={EXCLUDE!r}\n"
                f"VOICES={VOICE_SCRIPTS!r}\nFPS=24\nEXTEND=True\nREFERENCE=False\nCOUNT=1\n")
    script = settings + CLIENT + PROBE[:PROBE.index("profile = meta()")] + VOICE_CHECK + EXTENSION
    compile(script, "<continuation>", "exec")
    run(SCOPES["ti2v-4090"], script, "continue", 960, args.output)
