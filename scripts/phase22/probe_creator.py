"""Rented-device acceptance payload for recurring Creator Studio extensions."""

import base64
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
import uuid
from pathlib import Path

import av
import numpy as np
from PIL import Image, ImageDraw


CANDIDATE_SERVER = """
import traceback
import application_server as app
app.APP_PORT = 8901
queue = app._creator()
original = queue._process
def process(job):
    try:
        return original(job)
    except Exception as error:
        traceback.print_exc()
        if type(error).__name__ == "Cancelled":
            raise
        raise RuntimeError(f"Candidate {job['kind']} failed ({type(error).__name__}): {str(error)[:250]}") from error
queue._process = process
app.main()
"""


def request(route, body=None, timeout=120):
    data = json.dumps({"request_id": str(uuid.uuid4()), **body}).encode() if body is not None else None
    with urllib.request.urlopen(urllib.request.Request(
        "http://127.0.0.1:8901" + route, data=data, headers={"Content-Type": "application/json"},
    ), timeout=timeout) as response:
        return json.load(response)


def wait(job_id):
    deadline = time.monotonic() + 150
    while time.monotonic() < deadline:
        job = request("/api/creator/jobs/" + job_id, timeout=10)
        if job["state"] == "completed":
            return job
        if job["state"] in ("failed", "cancelled"):
            raise RuntimeError(job.get("error") or job["state"])
        time.sleep(0.75)
    raise RuntimeError("The candidate job reached its time limit.")


def artifact(path):
    data = path.read_bytes()
    return {"content": base64.b64encode(data).decode("ascii"), "sha256": hashlib.sha256(data).hexdigest()}


def main():
    scenario = (
        "A single original cinematic drone flight over a tropical island. Low, smooth forward flight at a constant "
        "speed with the horizon centered and level. Glide above a turquoise lagoon toward a jungle-covered island, "
        "with an ivory beach, gentle waves, and clear amber morning light. Stable forward camera direction, "
        "same tropical island and time of day throughout, natural photographic texture."
    )
    with tempfile.TemporaryDirectory(prefix="creator-phase22-", dir="/workspace") as temporary:
        root = Path(temporary)
        for name, content in MODULES.items():
            (root / name).write_text(content)
        sys.path.insert(0, temporary)
        from creator_media import encode_mp4, subtitle_text

        process = subprocess.Popen([sys.executable, "-B", "-c", CANDIDATE_SERVER],
                                   cwd=root, stdout=subprocess.DEVNULL, env={
                                       **os.environ, "CORESOME_APPLICATION_KIND": "comfyui",
                                       "CORESOME_COMFY_PROFILE": "video", "CORESOME_UPSTREAM_PORT": "8188",
                                       "CORESOME_SELECTED_MODEL_ID": "comfyui-video-wan22-ti2v-5b",
                                   })
        try:
            diagnostics = {}
            for attempt in range(90):
                if process.poll() is not None:
                    raise RuntimeError(f"The candidate application exited with status {process.returncode}.")
                try:
                    meta = request("/api/meta", timeout=4)
                    diagnostics = {key: meta.get(key) for key in ("kind", "upstream_healthy", "selected_model_id")}
                    diagnostics["studio_enabled"] = bool(meta.get("creator_studio"))
                    if meta["upstream_healthy"] and meta["creator_studio"]["video_extension"]:
                        break
                except (OSError, KeyError, TypeError):
                    pass
                time.sleep(1)
            else:
                raise RuntimeError(f"The candidate Creator Studio did not become ready: {diagnostics}")
            started = time.monotonic()
            storyboard = request("/api/creator/storyboard/generate", {
                "prompt": scenario, "canvas": {"aspect": "9:16"}, "lengths": [81] * 3,
            })
            assert len(storyboard["scenes"]) == 3
            project = request("/api/creator/projects/save", {
                "title": "Lantern Cove", "instruction": scenario, "target_duration": 30, "canvas": {"aspect": "9:16"},
                "scenes": [{"id": str(uuid.uuid4()), **scene, "length": 81} for scene in storyboard["scenes"]],
            })
            new_order = [project["scenes"][0], project["scenes"][2], project["scenes"][1]]
            updated = request("/api/creator/projects/save", {**project, "scenes": new_order})
            assert [scene["id"] for scene in updated["scenes"]] == [scene["id"] for scene in new_order]
            head = wait(request("/api/creator/jobs", {"title": "Lantern Cove", "prompt": scenario, "aspect": "9:16",
                                                     "length": 81, "steps": 20, "seed": 91023})["id"])
            clips = [head]
            final = head
            estimates = []
            for count in range(8):
                options = {"source_id": final["id"], "length": 81, "seed": 91024 + count}
                estimate = request("/api/creator/extensions/estimate", options)
                assert 81 in estimate["qualified_lengths"]
                jobs = request("/api/creator/extensions", options)
                clips.append(wait(jobs["clip_id"]))
                final = wait(jobs["assembly_id"])
                assert final["settings"]["clips"] == [job["id"] for job in clips]
                estimates.append(estimate["generation_seconds"])
            assert final["output"]["duration_seconds"] >= 30
            assert (final["output"]["width"], final["output"]["height"], final["output"]["fps"]) == (468, 832, 24)
            for previous, current in zip(clips, clips[1:]):
                stage = Path("/workspace/.coresome-creator/staging")
                a = stage / previous["id"] / "last-frame.png"
                b = stage / current["id"] / "reference.png"
                with Image.open(a) as final_frame, Image.open(b) as first_frame:
                    assert final_frame.size == first_frame.size
                    assert np.array_equal(np.asarray(final_frame), np.asarray(first_frame))
            outputs = Path("/workspace/ComfyUI/output/creator-studio")
            source = outputs / final["output"]["filename"]
            frames = final["output"]["frames"]
            trims = final["output"]["overlap_frames_removed_by_clip"]
            boundaries = np.cumsum([81 - amount for amount in trims])[:-1]
            strips = Image.new("RGB", (580, len(boundaries) * 144), "#101922")
            draw = ImageDraw.Draw(strips)
            wanted = {int(boundary) + delta for boundary in boundaries for delta in (-2, -1, 0, 1)}
            stills = {}
            with av.open(str(source)) as video:
                stream = video.streams.video[0]
                assert stream.average_rate == 24
                for number, frame in enumerate(video.decode(video=0)):
                    if number in wanted:
                        stills[number] = frame.to_image().resize((72, 128))
            assert number + 1 == frames
            seams = []
            for index, n in enumerate(boundaries):
                n = int(n)
                images = [stills[n + delta] for delta in (-2, -1, 0, 1)]
                levels = [np.asarray(image, dtype=np.int16) for image in images]
                differences = [round(float(np.abs(a - b).mean()), 3) for a, b in zip(levels, levels[1:])]
                seams.append({"boundary_frame": n, "before_mean_rgb_delta": differences[0],
                              "boundary_mean_rgb_delta": differences[1], "after_mean_rgb_delta": differences[2]})
                for column, image in enumerate(images):
                    strips.paste(image, (column * 82, index * 144 + 8))
                draw.text((338, index * 144 + 12), f"Seam {index + 1}\nFrame {n}\nMean RGB delta {differences[1]}", fill="white")
            stills_path = root / "seams.jpg"
            strips.save(stills_path, quality=87)
            files = {"flight.mp4": artifact(source), "seams.jpg": artifact(stills_path)}
            if NARRATION:
                base = Path("/workspace/ComfyUI")
                captions = []
                audio = []
                for index, (filename, encoded) in enumerate(NARRATION.items()):
                    cue, start = [("The morning opens over the island.", 1200),
                                  ("Follow the turquoise water to the shore.", 11100),
                                  ("The coast stretches toward the light.", 22400)][index]
                    (base / "input" / filename).write_bytes(base64.b64decode(encoded))
                    captions.append({"text": cue, "start_ms": start, "end_ms": start + 3500})
                    audio.append({"file": filename, "kind": "narration", "volume": 0.7,
                                  "offset_ms": start, "trim_ms": 0, "length_ms": 3500,
                                  "fade_in_ms": 0, "fade_out_ms": 80})
                mixed = outputs / "lantern-cove-narrated.mp4"
                edit = {"captions": captions, "burn": True, "style": "boxed", "audio": audio}
                encode_mp4([(source, (468, 832), frames, 24)], mixed, (720, 1280), 30, lambda: None,
                           edit=edit, audio_root=base)
                subs = root / "flight.srt"
                subs.write_text(subtitle_text(captions, vtt=False))
                files.update({"flight-captioned.mp4": artifact(mixed), "flight.srt": artifact(subs)})
            print("CORESOME_QUALIFICATION_JSON=" + json.dumps({
                "native_clip_count": len(clips), "frames_per_native_clip": 81, "qualified_native_fps": 24,
                "qualified_native_size": [480, 832], "export": {k: v for k, v in final["output"].items() if k != "url"},
                "measured_clip_seconds": [round(clip["finished_at"] - clip["started_at"], 3) for clip in clips],
                "estimated_extension_seconds": estimates, "elapsed_seconds": round(time.monotonic() - started, 3),
                "exact_native_frame_handoffs": len(clips) - 1, "seams": seams, "storyboard_generated": True,
                "storyboard_source": storyboard.get("source", "local_model"), "storyboard_reordered": True,
                "audio_caption_demo": bool(NARRATION), "artifacts": files,
            }))
        finally:
            process.terminate()
            process.wait(timeout=10)


main()
