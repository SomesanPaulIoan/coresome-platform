"""Rented-device acceptance payload for recurring Creator Studio extensions."""

import base64
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid
import wave
from pathlib import Path

import av
import numpy as np
from PIL import Image, ImageDraw


CANDIDATE_SERVER = """
import os
import traceback
from pathlib import Path
import application_server as app
app.APP_PORT = 8901
initialize_paths = app.CreatorQueue._initialize_paths
def candidate_paths(queue):
    queue.private = Path(os.environ["CANDIDATE_CREATOR_STATE"])
    queue.references = queue.private / "references"
    queue.staging = queue.private / "staging"
    initialize_paths(queue)
app.CreatorQueue._initialize_paths = candidate_paths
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
    port = 8899 if DEPLOYED_SMOKE else 8901
    with urllib.request.urlopen(urllib.request.Request(
        f"http://127.0.0.1:{port}" + route, data=data, headers={"Content-Type": "application/json"},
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


def verify_cancellation(scenario):
    job = request("/api/creator/jobs", {"title": "Cancellation check", "prompt": scenario, "aspect": "9:16",
                                        "length": 49, "steps": 16, "seed": 91022})
    route = "/api/creator/jobs/" + job["id"]
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        with urllib.request.urlopen("http://127.0.0.1:8188/queue", timeout=5) as response:
            running = json.load(response)["queue_running"]
        if any(item[1] == job["id"] for item in running):
            break
        time.sleep(0.3)
    else:
        raise RuntimeError("The cancellation canary did not enter the generation stage.")
    request(route + "/cancel", {})
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        state = request(route)["state"]
        if state == "cancelled":
            return True
        if state in ("completed", "failed"):
            break
        time.sleep(0.5)
    raise RuntimeError("The GPU job did not confirm cancellation.")


def artifact(path):
    data = path.read_bytes()
    return {"content": base64.b64encode(data).decode("ascii"), "sha256": hashlib.sha256(data).hexdigest()}


def write_surf_ambience(path, duration):
    """Create an original nonmusical noise bed for the acceptance export."""
    rate = 22050
    length = round(duration * rate)
    elapsed = np.arange(length) / rate
    noise = np.random.default_rng(91023).normal(size=length)
    frequency = np.fft.rfftfreq(length, 1 / rate)
    band = (1 - np.exp(-frequency / 75)) * np.exp(-frequency / 950)
    surf = np.fft.irfft(np.fft.rfft(noise) * band, n=length)
    envelope = 0.4 + 0.45 * np.sin(elapsed * 0.69 + 0.18 * np.sin(elapsed * 0.27)) ** 4
    samples = np.clip(surf * envelope * 2800, -16000, 16000).astype("<i2")
    with wave.open(str(path), "wb") as track:
        track.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        track.writeframes(samples.tobytes())


def measure_image_motion(before, after):
    a, b = [np.asarray(image.convert("L"), dtype=np.float64) for image in (before, after)]
    tiles, deltas = [], []
    window = np.outer(np.hanning(24), np.hanning(24))
    for top in (12, 52, 92):
        for left in (0, 24, 48):
            x, y = [image[top:top + 24, left:left + 24] for image in (a, b)]
            if min(x.std(), y.std()) < 4:
                continue
            x_fft, y_fft = [np.fft.fft2((tile - tile.mean()) * window) for tile in (x, y)]
            cross = y_fft * np.conj(x_fft)
            correlation = np.fft.fftshift(np.fft.ifft2(cross / np.maximum(np.abs(cross), 1e-9)).real)
            candidates = correlation[6:19, 6:19]
            row, column = np.unravel_index(candidates.argmax(), candidates.shape)
            if candidates[row, column] < 0.15:
                continue
            tiles.append((left + 12 - 36, top + 12 - 64))
            deltas.append((int(column) - 6, int(row) - 6))
    if not deltas:
        return {"tracked_tiles": 0}
    vectors = np.asarray(deltas)
    centers = np.asarray(tiles)
    radial = np.sum(vectors * centers, axis=1) / np.maximum(np.linalg.norm(centers, axis=1), 1)
    return {"tracked_tiles": len(deltas), "median_screen_shift_xy": np.median(vectors, axis=0).tolist(),
            "median_speed_pixels": round(float(np.median(np.linalg.norm(vectors, axis=1))), 3),
            "median_radial_outward_pixels": round(float(np.median(radial)), 3)}


def smoke_workflow():
    meta = request("/api/meta", timeout=5)
    options = meta["creator_studio"]
    if not (meta["upstream_healthy"] and options["video_extension"] and options["project_management"]
            and options["edited_exports"] and options["ambient_loop"]):
        raise RuntimeError("The Creator Studio feature contract is incomplete.")
    prompt = "Glide across morning water toward a wooded island."
    cancellation = False
    if CANDIDATE_SMOKE:
        board = request("/api/creator/storyboard/generate", {
            "prompt": prompt, "canvas": {"aspect": "9:16"}, "lengths": [49, 49, 49],
        })
        project = request("/api/creator/projects/save", {
            "title": "Cove release check", "instruction": prompt, "target_duration": 15, "canvas": {"aspect": "9:16"},
            "scenes": [{"id": str(uuid.uuid4()), **scene, "length": 49} for scene in board["scenes"]],
        })
        assert len(project["scenes"]) == 3
        cancellation = verify_cancellation(prompt)
    start = wait(request("/api/creator/jobs", {"title": "Cove smoke test",
                                               "prompt": prompt,
                                               "aspect": "9:16", "length": 49, "seed": 92014})["id"])
    assert all(start["output"][key] for key in ("start_frame_url", "last_frame_url"))
    submitted = request("/api/creator/extensions", {"source_id": start["id"], "length": 49})
    continuation = wait(submitted["clip_id"])
    assembly = wait(submitted["assembly_id"])
    assert assembly["settings"]["clips"] == [start["id"], continuation["id"]]
    request("/api/creator/exports/loop-estimate", {"source_id": assembly["id"]})
    ambient = wait(request("/api/creator/exports/loop", {"source_id": assembly["id"], "repeats": 3})["id"])
    result = ambient["output"]
    assert (result["width"], result["height"], result["fps"]) == (468, 832, 24)
    assert result["frames"] == assembly["output"]["frames"] * 3
    port = 8899 if DEPLOYED_SMOKE else 8901
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/" + result["url"], timeout=10) as response:
        assert response.headers.get("Content-Type") == "video/mp4" and response.read(8).endswith(b"ftyp")
    assert request("/api/creator/jobs/" + start["id"])["output"] == start["output"]
    print("CORESOME_QUALIFICATION_JSON=" + json.dumps({
        "deployed_creator_routes": DEPLOYED_SMOKE, "candidate_creator_routes": CANDIDATE_SMOKE,
        "confirmed_gpu_job_cancellation": cancellation, "extension_frames": assembly["output"]["frames"],
        "ambient_frames": result["frames"], "ambient_seconds": result["duration_seconds"], "artifacts": {},
    }))


def advanced_smoke_workflow():
    options = request("/api/meta", timeout=5)["creator_studio"]
    if not (options.get("advanced_exports") and options.get("project_deletion")):
        raise RuntimeError("The exact deployed profile did not advertise advanced exports and project deletion.")
    project_route = "/api/creator/projects/"
    title = "Tidal marsh at sunrise"
    audio = Path("/workspace/ComfyUI/input/tidal-marsh-field-audio.wav")
    write_surf_ambience(audio, 49 / 24)
    project = request(project_route + "save", {
        "title": title, "canvas": {"aspect": "9:16", "length": 49},
        "scenes": [{
            "id": str(uuid.uuid4()), "title": title, "length": 49, "seed": 18021,
            "visual_prompt": "Camera tilts gently over dunes and a luminous tidal marsh at dawn.",
            "caption": "Sunrise over the tidal marsh.", "caption_start_ms": 150, "caption_end_ms": 1750,
        }],
    })
    project_path = project_route + project["id"]
    generated = request(project_route + "generate", {"id": project["id"], "version": project["version"]})
    clip = wait(generated["jobs"][0])
    results = []
    for resolution, fps, width, height in ((2160, 24, 2160, 3840), (720, 60, 720, 1280)):
        project = request(project_path)
        project["export_options"] = {
            "resolution": resolution, "fps": fps, "burn": True, "audio": [
                {"file": audio.name, "kind": "background", "length_ms": round(49 * 1000 / 24)},
            ],
        }
        project = request(project_route + "save", project)
        submitted = request(project_route + "assemble", {"id": project["id"], "version": project["version"]})
        record = wait(submitted["id"])["output"]
        if not (record["scaled"] and record["interpolated"] == (fps == 60)
                and record["burned_captions"] and record["exported_audio"] and record["vtt_url"] and record["srt_url"]):
            raise RuntimeError("The deployed export did not preserve its media contract.")
        with tempfile.TemporaryFile(dir="/workspace") as media:
            with urllib.request.urlopen("http://127.0.0.1:8899/" + record["url"], timeout=15) as response:
                body = response.read(12 * 1024**2 + 1)
            if len(body) != record["bytes"] or len(body) > 12 * 1024**2:
                raise RuntimeError("The export download did not match its stored size.")
            media.write(body)
            media.seek(0)
            with av.open(media) as mp4:
                video, sound = mp4.streams.video[0], mp4.streams.audio[0]
                video_end = float(video.duration * video.time_base)
                audio_end = float(sound.duration * sound.time_base)
                decoded = sum(1 for _ in mp4.decode(video=0))
                if (video.width, video.height, video.average_rate, decoded) != (width, height, fps, record["frames"]):
                    raise RuntimeError("The downloaded MP4 did not decode at its requested profile.")
            if abs(video_end - audio_end) > 0.05:
                raise RuntimeError("The deployed export audio and video clocks drifted.")
            results.append({
                "width": width, "height": height, "fps": fps, "decoded_frames": decoded, "bytes": len(body),
                "scaled": record["scaled"], "interpolated": record["interpolated"], "audio_end_seconds": audio_end,
                "video_end_seconds": video_end, "burned_captions": True, "subtitle_sidecars": True,
            })
    project = request(project_path)
    archived = request(project_route + "manage", {"id": project["id"], "version": project["version"], "action": "archive"})
    deletion = {"id": project["id"], "version": archived["version"], "action": "delete", "confirm": True,
                "request_id": str(uuid.uuid4())}
    for _ in range(2):
        if request(project_route + "manage", deletion) != {"id": project["id"], "deleted": True}:
            raise RuntimeError("The confirmed archived project deletion failed.")
    try:
        request(project_path)
    except urllib.error.HTTPError as error:
        if error.code != 404:
            raise
    else:
        raise RuntimeError("The deleted project remained available.")
    retained = request("/api/creator/jobs/" + clip["id"])["output"] == clip["output"]
    if not retained:
        raise RuntimeError("Post-processing changed the original native clip.")
    print("CORESOME_QUALIFICATION_JSON=" + json.dumps({
        "deployed_creator_routes": True, "confirmed_archived_project_deletion": True,
        "native_clip_retained": True, "exports": results, "artifacts": {},
    }))


def main():
    if ADVANCED_SMOKE:
        advanced_smoke_workflow()
        return
    if DEPLOYED_SMOKE:
        smoke_workflow()
        return
    if FIRST_PERSON:
        scenario = (
            "First-person aerial view, seen through the moving camera. Fly smoothly forward just above the "
            "turquoise water of an uninhabited tropical lagoon toward a jungle-covered island. The level horizon "
            "stays fixed. Ivory sand and gentle ripples pass beneath the frame in clear, warm morning light. "
            "Only sea, landscape and open sky are visible. One uninterrupted realistic tracking shot."
        )
        negative = "aircraft, wing, drone, propeller, bird, lettering, captions, logo, watermark, sudden cut, camera roll"
    else:
        scenario = (
            "A single original cinematic drone flight over a tropical island. Low, smooth forward flight at a constant "
            "speed with the horizon centered and level. Glide above a turquoise lagoon toward a jungle-covered island, "
            "with an ivory beach, gentle waves, and clear amber morning light. Stable forward camera direction, "
            "same tropical island and time of day throughout, natural photographic texture."
        )
        negative = None
    with tempfile.TemporaryDirectory(prefix="creator-phase22-", dir="/workspace") as temporary:
        root = Path(temporary)
        candidate_state = Path("/workspace/.coresome-creator-qualification")
        for name, content in MODULES.items():
            (root / name).write_text(content)
        sys.path.insert(0, temporary)
        from creator_media import encode_mp4, subtitle_text

        process = subprocess.Popen([sys.executable, "-B", "-c", CANDIDATE_SERVER],
                                   cwd=root, stdout=subprocess.DEVNULL, env={
                                       **os.environ, "CORESOME_APPLICATION_KIND": "comfyui",
                                       "CORESOME_COMFY_PROFILE": "video", "CORESOME_UPSTREAM_PORT": "8188",
                                       "CORESOME_SELECTED_MODEL_ID": "comfyui-video-wan22-ti2v-5b",
                                       "CANDIDATE_CREATOR_STATE": str(candidate_state),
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
            if CANDIDATE_SMOKE:
                smoke_workflow()
                return
            started = time.monotonic()
            storyboard = request("/api/creator/storyboard/generate", {
                "prompt": scenario, "canvas": {"aspect": "9:16"}, "lengths": [81] * 3,
            })
            assert len(storyboard["scenes"]) == 3
            storyboard["scenes"][0].update(visual_prompt=scenario, seed=91023)
            if negative:
                storyboard["scenes"][0]["negative_prompt"] = negative
            project = request("/api/creator/projects/save", {
                "title": "Lantern Cove", "instruction": scenario, "target_duration": 30, "canvas": {"aspect": "9:16"},
                "scenes": [{"id": str(uuid.uuid4()), **scene, "length": 81} for scene in storyboard["scenes"]],
            })
            new_order = [project["scenes"][0], project["scenes"][2], project["scenes"][1]]
            updated = request("/api/creator/projects/save", {**project, "scenes": new_order})
            assert [scene["id"] for scene in updated["scenes"]] == [scene["id"] for scene in new_order]
            cancellation = verify_cancellation(scenario)
            queued = request("/api/creator/projects/generate", {"id": updated["id"], "version": updated["version"],
                                                                "scene_id": updated["scenes"][0]["id"]})
            head = wait(queued["jobs"][0])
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
            alternate = request("/api/creator/extensions", {
                "source_id": final["id"], "replace_last": True, "length": 81, "seed": 92001,
                "prompt": scenario + " The camera follows the beach at the same low altitude.",
            })
            replacement = wait(alternate["clip_id"])
            alternate_edit = wait(alternate["assembly_id"])
            assert alternate_edit["settings"]["clips"] == [clip["id"] for clip in clips[:-1]] + [replacement["id"]]
            assert request("/api/creator/jobs/" + final["id"])["output"] == final["output"]
            assert request("/api/creator/jobs/" + clips[-1]["id"])["output"] == clips[-1]["output"]
            for previous, current in zip(clips, clips[1:]):
                stage = candidate_state / "staging"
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
                              "boundary_mean_rgb_delta": differences[1], "after_mean_rgb_delta": differences[2],
                              "motion_at_72x128": {label: measure_image_motion(a, b)
                                                    for label, a, b in zip(("before", "boundary", "after"), images, images[1:])}})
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
                background = "original-lagoon-surf.wav"
                duration = frames / 24
                write_surf_ambience(base / "input" / background, duration)
                audio.append({"file": background, "kind": "background", "volume": 0.48,
                              "offset_ms": 0, "trim_ms": 0, "length_ms": round(duration * 1000),
                              "fade_in_ms": 500, "fade_out_ms": 700})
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
                "earlier_sequence_and_clip_preserved": True,
                "confirmed_gpu_job_cancellation": cancellation, "audio_caption_demo": bool(NARRATION),
                "background_audio": "original procedural surf ambience" if NARRATION else None, "artifacts": files,
            }))
        finally:
            process.terminate()
            process.wait(timeout=10)


if __name__ == "__main__":
    main()
