"""Render the reviewed opening's native final frame into a conditioned Studio project."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import signal
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.phase24_2.capture import runner
from scripts.phase24_2.first_light import EXCLUDE, SCOPES, interrupted, run
from scripts.phase22_2.qualify_paradise_demo import PROBE as PRIOR

# Reuse the established Studio HTTP client, exact PNG handoff check and original CPU surf bed.
HELPERS = PRIOR[PRIOR.index("def request("):PRIOR.index("started = time.monotonic()")]
SHOTS = (
    "Glide steadily forward just above the clear lagoon, parallel to the shore on the right.",
    "Continue at the same pace along the white sand toward the small palm-covered point.",
    "Keep gliding forward. A fine line of white foam rolls onto the sand on the right.",
    "Travel steadily forward beside the palms, keeping the lagoon on the left.",
    "Maintain the smooth forward glide toward the end of the sand spit, following the arc of the shore.",
    "Continue forward over clear shallows with soft moving reflections in the warm morning light.",
    "Glide gently onward above the turquoise shallows as the point opens onto the wide ocean.",
)
SMOOTH = (*SHOTS[:2],
    "Follow the same gently curving white beach toward the point, horizon still level.",
    *SHOTS[2:4],
    "Continue above clear blue-green shallows as the same palm fringe slides past on the right.",
    *SHOTS[4:6],
    "Keep flying smoothly along the waterline with the same warm reflections ahead.",
    SHOTS[-1])
EDIT = (*SMOOTH[:4],
    "Wide view along the gentle curve of the sandbar. Move forward steadily above the clear lagoon.",
    "Continue at a constant pace toward the bend in the white sand, with soft ripples below.",
    "Maintain a level horizon and travel along the same shoreline with the sandbar on the right.",
    "Closer view beside the palm canopy. Glide forward and parallel to the shore over the shallows.",
    "Continue moving forward at the same pace along the edge of the palms and clear water.",
    "Keep the same course as the last sunlit palms pass gently on the right, with wide ocean ahead.")
GUIDE = ("One uninterrupted photorealistic aerial tracking shot. The same tropical coastline at golden sunrise. "
         "Translucent turquoise water to the left, a curved white beach and green palms on the right. "
         "Warm light from the right, pale peach sky, subtle ocean ripples. Maintain constant speed, "
         "height, lens, screen direction and a level horizon. Natural movement and perspective.")
# Reproduce the inspected TI2V continuation run at the last edit.
CLOSING = ("Smooth steady forward aerial glide over the same turquoise lagoon at golden sunrise. "
           "The same curved beach and palms remain on the right. Hold course, focal length, pace and horizon.")
MASTER = tuple(shot+"\n"+GUIDE for shot in EDIT[:7]) + (CLOSING,)*3
MASTER_SEEDS = (*range(86411,86418),614275,521,523)
IMPORTS = """
import base64, hashlib, io, json, subprocess, time, urllib.request, uuid, wave
from pathlib import Path
import av
import numpy as np
from PIL import Image
PREFIX = "api/creator/"
"""
PROBE = r"""
start = time.monotonic()
meta = request("api/meta")
assert meta["selected_model_id"] == MODEL and meta["creator_studio"]["image_conditioning"]
assert meta["creator_studio"]["fps"] == FPS
duration_target = len(SHOTS)*49 / FPS
references = {index:base64.b64decode(photo,validate=True) for index,photo in REFERENCES.items()}
assets = {index:request(PREFIX+"references/upload", photo)["id"] for index,photo in references.items()}
sound = "first-light-surf.wav"
original_surf(Path("/workspace/ComfyUI/input") / sound)
project = request(PREFIX + "projects/save", {
    "title": "First Light — Created with Coresome", "visual_guide": GUIDE, "target_duration": max(10,round(duration_target)),
    "canvas": {"aspect":"16:9"},
    "export_options": {"preset":"landscape", "resolution":1080, "fps":0, "quality":"high",
                       "audio":[{"file":sound, "kind":"background", "volume":0.83, "length_ms":int(duration_target * 1000),
                                 "fade_in_ms":1100, "fade_out_ms":1800}]},
    "scenes":[{"id":str(uuid.uuid4()), "title":f"Coastline {i+1}", "visual_prompt":shot,
               "negative_prompt":EXCLUDE, "length":49, "seed":SEEDS[i],
               "reference_strategy":"upload" if i in assets else "previous_frame",
               **({"reference":assets[i]} if i in assets else {})} for i,shot in enumerate(SHOTS)]
})
peaks = {}
def sample():
    rows = subprocess.check_output(["nvidia-smi", "--query-gpu=uuid,memory.used,temperature.gpu,power.draw",
                                    "--format=csv,noheader,nounits"], text=True, timeout=8)
    for row in rows.splitlines():
        device, *values = row.split(", ")
        peaks[device] = list(map(max, peaks.get(device, [0,0,0]), map(float, values)))
    if len(peaks) != COUNT or any(values[1] >= 82 for values in peaks.values()):
        raise RuntimeError("Device count or thermal safety boundary reached.")

prior = None
clips = []
for index, scene in enumerate(project["scenes"]):
    if index in references:
        last, prior = pixel_digest(references[index]), None
    sample()
    current = request(PREFIX + "projects/" + project["id"])
    queued = request(PREFIX + "projects/generate", {
        "id":current["id"], "version":current["version"], "scene_id":scene["id"]})
    job_id, = queued["jobs"]
    deadline = time.monotonic() + 465
    stages = []
    while time.monotonic() < deadline:
        job = request(PREFIX + "jobs/" + job_id)
        if not stages or stages[-1] != job["state"]:
            stages.append(job["state"])
        if job["state"] == "completed":
            break
        if job["state"] in ("failed","cancelled"):
            raise RuntimeError("A conditioned clip did not finish.")
        sample()
        time.sleep(4)
    else:
        raise TimeoutError("Clip deadline reached.")
    assert job["settings"].get("continue_from") == prior
    assert job["settings"]["prompt"] == "\n".join(filter(None,(SHOTS[index],GUIDE)))
    assert EXCLUDE == job["settings"]["negative_prompt"] and job["settings"]["seed"]==SEEDS[index]
    assert pixel_digest(request(PREFIX+"media/"+job_id+"/prepared")) == last
    last = pixel_digest(request(job["output"]["last_frame_url"]))
    assert job["settings"]["steps"] == STEPS
    runtime_file = Path("/workspace/.coresome-creator/staging") / job_id / "runtime.json"
    runtime = json.loads(runtime_file.read_text()) if COUNT == 5 else None
    clips.append({"frames":49, "seed":scene["seed"], "runtime":runtime, "states":stages,
                  "job_seconds":round(job["finished_at"]-job["started_at"],3), "pixel_handoff_verified":True,
                  "input":"upload" if index in references else "previous_frame"})
    media = request(job["output"]["url"])
    with av.open(io.BytesIO(media)) as stream:
        assert [f.pts * f.time_base * FPS for f in stream.decode(video=0)] == list(range(49))
    clips[-1]["sha256"] = hashlib.sha256(media).hexdigest()
    print("STUDIO_TAKE="+json.dumps({"number":len(clips),"sha256":clips[-1]["sha256"],
          "payload":base64.b64encode(media).decode()}),flush=True)
    prior = job_id
current = request(PREFIX+"projects/"+project["id"])
assembly = request(PREFIX+"projects/assemble", {"id":current["id"],"version":current["version"]})
export = wait_job(assembly["id"], 210)
data = request(export["output"]["url"],timeout=60)
with av.open(io.BytesIO(data)) as container:
    video, audio = container.streams.video[0], container.streams.audio[0]
    duration = float(video.duration * video.time_base)
    audio_duration = float(audio.duration * audio.time_base)
    assert video.average_rate == FPS and abs(audio_duration-duration) < .08
    times = [f.pts * f.time_base for f in container.decode(video=0) if (f.width,f.height)==(1920,1080)]
    assert len(times)==len(SHOTS)*49 and all(t * FPS == i for i,t in enumerate(times))
with av.open(io.BytesIO(data)) as container:
    samples = sum(frame.samples for frame in container.decode(audio=0))
    assert samples > 0
print("CORESOME_QUALIFICATION_JSON="+json.dumps({
    "visible_gpu_ids": list(peaks), "driver_peak_mib_c_w":list(peaks.values()), "clips":clips,
    "container_peak_bytes":int(Path("/sys/fs/cgroup/memory.peak").read_text()),
    "shots":SHOTS, "guide":GUIDE, "negative_prompt":EXCLUDE,
    "native":[832,480], "export":[1920,1080], "fps":FPS, "frames":len(times), "steps":STEPS,
    "duration":duration, "audio_duration":audio_duration, "audio_samples":samples,
    "audio":"Original instance-CPU procedural surf. No music, speech or captions.",
    "assembly_seconds":round(export["finished_at"]-export["started_at"],3),
    "processing_seconds":round(time.monotonic()-start,3),
    "artifacts":{"master.mp4":[hashlib.sha256(data).hexdigest(),base64.b64encode(data).decode()]},
}))
"""


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupted)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reviewed_opening", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--mode", choices=("master","edit","smooth","i2v-sample","i2v"), required=True)
    args = parser.parse_args()
    smooth = args.mode in ("master","edit","smooth")
    scope = SCOPES["ti2v-4090" if smooth else "i2v-5080-5"]
    shots = MASTER if args.mode=="master" else EDIT if args.mode=="edit" else SMOOTH if smooth else SHOTS[:2] if args.mode == "i2v-sample" else SHOTS
    timeout = {"master":1100, "edit":1100, "smooth":1100, "i2v-sample":1150, "i2v":3650}[args.mode]
    evidence = json.loads((args.reviewed_opening / "run.json").read_text())
    frame = (args.reviewed_opening / "last.png").read_bytes()
    if (evidence["model_id"] != SCOPES["t2v-5080-5"].model_id or not evidence["terminated"]
            or not evidence["exact_gpu_scope"] or len(frame) > 4 * 1024**2
            or hashlib.sha256(frame).hexdigest() != evidence["workload"]["sha256"]["last.png"]):
        raise SystemExit("Check the verified T2V opening.")
    pictures = {0:base64.b64encode(frame).decode()}
    if args.mode in ("master","edit"):
        for index, name, frames in ((4,"managed81",81), (7,"long",121)):
            folder = args.reviewed_opening.parent / name
            original = json.loads((folder/"run.json").read_bytes())
            anchor = (folder/"last.png").read_bytes()
            if (original["model_id"] != SCOPES["t2v-4090-4"].model_id or not original["terminated"]
                    or not original["exact_gpu_scope"] or len(anchor)>4*1024**2
                    or original["workload"]["frames"] != frames
                    or hashlib.sha256(anchor).hexdigest()!=original["workload"]["sha256"]["last.png"]):
                raise SystemExit("Check the two additional reviewed T2V frames.")
            pictures[index] = base64.b64encode(anchor).decode()
    seeds = MASTER_SEEDS if args.mode == "master" else tuple(range(86411,86411+len(shots)))
    shared = "" if args.mode == "master" else GUIDE
    settings = f"REFERENCES={pictures!r}\nSEEDS={seeds!r}\nGUIDE={shared!r}\nSHOTS={shots!r}\nEXCLUDE={EXCLUDE!r}\n"
    settings += f"FPS={24 if smooth else 16}\nCOUNT={scope.count}\nSTEPS={16 if smooth else 20}\nMODEL={scope.renderer!r}\n"
    script = IMPORTS + settings + HELPERS + PROBE
    compile(script, "<first-light>", "exec")
    run(scope, script, "film-" + args.mode, timeout, args.output,
        workload_runner=runner(args.output, len(shots)))
