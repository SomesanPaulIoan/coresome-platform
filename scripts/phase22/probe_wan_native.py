"""Workload for qualify_wan_native.py, using the shipped four-device worker."""

import base64
import hashlib
import json
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import av


WORKER = """
import json
from pathlib import Path
import creator_a14b as worker

settings = json.loads(input())
original = worker.caps.capability

def candidate(model, *, studio=False):
    profile = original(model, studio=studio)
    if model == worker.caps.A14B:
        profile["native_sizes"] = [{
            "size": (settings["width"], settings["height"]), "frames": (settings["length"],),
        }]
    return profile

worker.caps.capability = candidate
report = worker.run(settings, Path("native.mkv"))
Path("runtime.json").write_text(json.dumps(report))
"""


def temperatures():
    process = subprocess.run(
        ["nvidia-smi", "--query-gpu=uuid,memory.used,temperature.gpu", "--format=csv,noheader,nounits"],
        text=True, capture_output=True, timeout=5, check=True,
    )
    return {gpu.strip(): (int(memory), int(temp)) for gpu, memory, temp in
            (line.split(",") for line in process.stdout.splitlines())}


def main():
    width, height, frames = CASE
    fps = 16
    with urllib.request.urlopen("http://127.0.0.1:8899/api/meta", timeout=10) as response:
        managed_profile = json.load(response)["creator_studio"]
    if managed_profile["fps"] != 16 or managed_profile["image_conditioning"] is not False:
        raise RuntimeError("The four-GPU allocation did not expose the expected managed T2V runtime.")
    prompt = ("An original miniature amber-glass lighthouse on a teal basalt island, viewed from a small boat "
              "at dusk. Gentle swells move through pale silver mist as the camera glides slowly toward the island. "
              "Leave space above and below the lighthouse. Warm light reflects in the nearby water.")
    settings = {"width": width, "height": height, "length": frames, "prompt": prompt,
                "negative_prompt": "text, watermark, abrupt cuts, visual distortion", "seed": 27101}
    with tempfile.TemporaryDirectory(prefix="wan-native-", dir="/workspace") as temporary:
        root = Path(temporary)
        for name, content in MODULES.items():
            (root / name).write_text(content)
        sys.path.insert(0, temporary)
        from creator_media import encode_mp4

        started = time.monotonic()
        peaks = temperatures()
        if len(peaks) != 4 or max(sample[1] for sample in peaks.values()) >= 82:
            raise RuntimeError("The candidate exceeded the initial GPU safety boundary.")
        with (root / "worker.log").open("w+") as log:
            with subprocess.Popen([sys.executable, "-B", "-c", WORKER], cwd=root,
                                  stdin=subprocess.PIPE, stdout=log, stderr=log, text=True) as process:
                try:
                    with process.stdin:
                        process.stdin.write(json.dumps(settings) + "\n")
                    while process.poll() is None:
                        for gpu, measured in temperatures().items():
                            peaks[gpu] = tuple(map(max, zip(peaks[gpu], measured)))
                        if max(sample[1] for sample in peaks.values()) >= 82:
                            raise RuntimeError("The GPU temperature reached the 82 C safety limit.")
                        if time.monotonic() - started > WORKER_DEADLINE:
                            raise RuntimeError("The native worker elapsed-time limit was reached.")
                        time.sleep(2)
                    if process.returncode:
                        log.seek(0, 2)
                        log.seek(max(0, log.tell() - 1500))
                        raise RuntimeError("Wan worker failed: " + log.read())
                finally:
                    if process.poll() is None:
                        process.kill()
                        process.wait(timeout=10)
        runtime = json.loads((root / "runtime.json").read_text())
        expected = {"high_noise": "cuda:0", "low_noise": "cuda:1", "text_encoder": "cuda:2", "vae": "cuda:3"}
        if not runtime["parameter_placement"] or any(
                placement != expected for placement in runtime["parameter_placement"].values()):
            raise RuntimeError("The GPU-resident placement check failed.")
        artifact = root / "sample.mp4"
        video = encode_mp4([(root / "native.mkv", (width, height), frames, fps)],
                          artifact, OUTPUT_SIZE, fps, lambda: None)
        with av.open(str(artifact)) as decoded:
            timestamps = [frame.pts for frame in decoded.decode(video=0)]
        if len(timestamps) != frames or any(b <= a for a, b in zip(timestamps, timestamps[1:])):
            raise RuntimeError("Full decode did not reproduce the target frame count and order.")
        sample = artifact.read_bytes()
        print("CORESOME_QUALIFICATION_JSON=" + json.dumps({
            "model": "Wan 2.2 T2V-A14B FP8", "native_width": width, "native_height": height,
            "native_frames": frames, "native_fps": fps, "native_seconds": frames / fps,
            "deployed_native_sizes": managed_profile["native_sizes"],
            "steps": 20, "seed": settings["seed"], "runtime": runtime,
            "driver_peak_mib_and_celsius": list(peaks.values()), "visible_gpu_ids": list(peaks),
            "container_peak_bytes": int(Path("/sys/fs/cgroup/memory.peak").read_text()),
            "elapsed_seconds": round(time.monotonic() - started, 3), "export": video,
            "full_decode_frames": len(timestamps), "sha256": hashlib.sha256(sample).hexdigest(),
            "artifact": base64.b64encode(sample).decode("ascii"),
        }))


main()
