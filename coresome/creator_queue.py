"""One persistent Creator Studio worker inside the rented GPU instance."""

import hashlib
import io
import json
import math
import os
import re
import shutil
import sqlite3
import statistics
import subprocess
import sys
import threading
import tempfile
import time
import uuid
from contextlib import contextmanager, nullcontext
from fractions import Fraction
from pathlib import Path

if __package__:
    from . import creator_enhancement as enhancement
    from . import creator_effects, creator_music, creator_timeline as timeline, creator_capabilities as caps, creator_media as media, creator_storyboard, creator_storyboard_cpu, creator_wan_i2v
else:
    import creator_enhancement as enhancement
    import creator_timeline as timeline
    import creator_music
    import creator_effects
    import creator_capabilities as caps
    import creator_media as media
    import creator_storyboard
    import creator_storyboard_cpu
    import creator_wan_i2v


ACTIVE = ("queued", "preparing", "generating", "encoding")
MAX_PENDING = 32
MAX_SCENES = 30
MAX_HISTORY = 5000
MAX_PROJECTS = 100
MAX_REQUESTS = 25000
WORKING_BYTES = 192 * 1024**2
STUDIO_RESERVE_PERCENT = 20
# Exact package benchmarks from the Phase 20.1/20.2 and Phase 21 canaries.
# Keys use native canvas, frames, steps and whether a first-frame image was supplied.
BENCHMARK_SECONDS = {
    (832, 480, 49, 20, False): 31.06, (832, 480, 49, 16, True): 23.04,
    (480, 832, 49, 20, False): 24.14, (480, 832, 49, 16, True): 24.27,
    (480, 832, 81, 20, False): 40.95, (480, 832, 81, 16, True): 39.41,
    (672, 896, 49, 20, False): 39.31, (672, 896, 49, 16, True): 32.01,
}
TOKEN = re.compile(r"[a-z0-9][a-z0-9._ -]{0,180}", re.I)


class Cancelled(Exception):
    pass


class Conflict(ValueError):
    pass


def identifier(value):
    try:
        if not isinstance(value, str) or str(uuid.UUID(value, version=4)) != value:
            raise ValueError
    except (ValueError, AttributeError) as error:
        raise ValueError("Invalid Creator Studio identifier.") from error
    return value


def text(value, maximum, label, *, required=False):
    if not isinstance(value, str) or len(value) > maximum or (required and not value.strip()):
        raise ValueError(f"{label} must be {'1–' if required else 'up to '}{maximum} characters.")
    return value.strip()


def json_value(value):
    return json.dumps(value, separators=(",", ":"), sort_keys=True, allow_nan=False)


def slug(title):
    return re.sub("[^a-z0-9]+", "-", title.lower()).strip("-")[:48] or "video"


def safe_name(name):
    if not isinstance(name, str) or not TOKEN.fullmatch(name) or name in (".", ".."):
        raise ValueError("Choose a supported workspace image file.")
    return name


class CreatorQueue:
    def __init__(self, base: Path, upstream, workflow, *, model=caps.WAN, models=None, music_enabled=False,
                 music_seconds=(30,), effects_enabled=False, progress_port=None, start=True, device=None,
                 enhancement_key=None, reference_matcher=None, local_edits=False, clip_worker=None,
                 idle_gpu_mib=None):
        self.local_edits = local_edits is True
        # Optional trusted in-rental baseline, recorded before any model loads.
        # Never populate this from project data, a browser or a previous rental.
        self._idle_gpu_mib = None
        if idle_gpu_mib is not None:
            if (not isinstance(idle_gpu_mib, dict) or not idle_gpu_mib or
                    any(not isinstance(key, str) or not re.fullmatch(
                        r"GPU-[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", key)
                        or type(value) is not int or not 0 <= value < 512 for key, value in idle_gpu_mib.items())):
                raise ValueError("Invalid idle GPU readings for this workspace.")
            self._idle_gpu_mib = idle_gpu_mib.copy()
        # Installed by a trusted private worker only. A payload cannot supply a renderer.
        self.clip_worker = clip_worker
        self.base = base
        self.workspace = base.parent
        self.private = self.workspace / ".coresome-creator"
        self.references = self.private / "references"
        self.staging = self.private / "staging"
        self.outputs = base / "output" / "creator-studio"
        self._initialize_paths()
        self.upstream = upstream
        self.workflow = workflow
        self.model = model
        self.models = tuple(models or (model,))
        if self.models[0] != model or not set(self.models) <= {s.renderer for s in caps.VIDEO_SCOPES}:
            raise ValueError("Unsupported workspace renderer.")
        self.music_enabled = music_enabled
        self.music_seconds = tuple(music_seconds)
        self.effects_enabled = effects_enabled
        self.previous_renderer = None
        self.device = device
        self.enhancement_key = enhancement_key
        self.capabilities = caps.capability(model, studio=True, device=device)
        # Only the trusted worker can install a reviewed local matcher. A project never selects model code.
        self.reference_matcher = reference_matcher
        self.image_conditioning = self.capabilities["image_conditioning"]
        self.image_required = self.capabilities.get("image_required", False)
        self.benchmarks = {
            caps.WAN: BENCHMARK_SECONDS, caps.A14B: {
                (832, 480, 49, 20, False): 226.268, (832, 480, 121, 20, False): 823.416,
                (480, 832, 81, 20, False): 446.306,
                (384, 672, 161, 20, False): 630.648, (384, 672, 193, 20, False): 839.506,
                (288, 512, 241, 20, False): 490.858,
                (288, 512, 321, 20, False): 766.257,
                (1280, 720, 49, 20, False): 769.539,
            },
            creator_wan_i2v.MODEL: {(832, 480, 49, 20, True): 282, (480, 832, 49, 20, True): 282},
        }.get(model, {})
        if device in caps.COMPACT_NATIVE:
            self.benchmarks = {}  # Only this workspace's timings inform future job estimates.
        self.progress_port = progress_port
        self.lock = threading.RLock()
        self.frame_readers = threading.BoundedSemaphore(2)
        self.execution_slot = threading.Lock()
        self.waveform_slot = threading.Lock()
        self.wake = threading.Event()
        self.closed = threading.Event()
        database = self.private / "studio.sqlite3"
        if database.is_symlink():
            raise ValueError("Creator Studio database path is invalid.")
        self.db = sqlite3.connect(database, isolation_level=None, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            PRAGMA journal_mode=WAL;
            PRAGMA synchronous=FULL;
            CREATE TABLE IF NOT EXISTS jobs (
                ordinal INTEGER PRIMARY KEY,
                id TEXT UNIQUE NOT NULL,
                state TEXT NOT NULL,
                data TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS jobs_state_order ON jobs(state, ordinal);
            CREATE TABLE IF NOT EXISTS projects (
                id TEXT PRIMARY KEY, version INTEGER NOT NULL, data TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS requests (
                id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, result TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS references_owned (
                id TEXT PRIMARY KEY, data TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS state (name TEXT PRIMARY KEY, value TEXT NOT NULL);
        """)
        with self.transaction():
            for row in self.db.execute("SELECT data FROM jobs WHERE state IN ('preparing','generating','encoding')").fetchall():
                job = json.loads(row["data"])
                if job["kind"] == "mixdown":
                    try:
                        fd = os.open(self.staging / identifier(job["id"]), os.O_DIRECTORY | os.O_NOFOLLOW)
                        try:
                            dest = os.open(self.base / "input", os.O_DIRECTORY | os.O_NOFOLLOW)
                            try:
                                self._unlink_owned_link("mix.wav", dest, "Mix-" + job["id"] + ".wav", fd)
                            finally:
                                os.close(dest)
                            os.unlink("mix.wav", dir_fd=fd)
                        finally:
                            os.close(fd)
                    except FileNotFoundError:
                        pass
                elif job["settings"].get("enhancement") or job["kind"]=="import":
                    # Only the partial scratch file belonging to this interrupted job.
                    try:
                        fd = os.open(self.staging / identifier(job["id"]), os.O_DIRECTORY | os.O_NOFOLLOW)
                        try:
                            if job["kind"]=="import":
                                self._rollback_import(job, self.staging / job["id"])
                                self._remove_import_scratch(self.staging / job["id"])
                            os.unlink("encoding.mp4", dir_fd=fd)
                        finally:
                            os.close(fd)
                    except FileNotFoundError:
                        pass
                self._finish(job, "cancelled" if job.get("cancel_requested") else "failed",
                             "Instance or application restarted before completion.")
            if self.db.execute("SELECT 1 FROM jobs WHERE state='queued'").fetchone():
                self._pause(True)
        self.worker = threading.Thread(target=self._run, name="creator-queue", daemon=True)
        if start:
            self.worker.start()

    def _initialize_paths(self):
        for path in (self.base, self.base / "input", self.base / "output", self.private,
                     self.references, self.staging, self.outputs):
            path.mkdir(mode=0o700, exist_ok=True)
            if path.is_symlink() or not path.is_dir():
                raise ValueError("Creator Studio workspace directory is invalid.")

    @contextmanager
    def transaction(self):
        with self.lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                yield
            except BaseException:
                self.db.rollback()
                raise
            else:
                self.db.commit()

    def close(self):
        self.closed.set()
        self.wake.set()
        if self.worker.is_alive():
            self.worker.join(timeout=3)
        if not self.worker.is_alive():
            self.db.close()

    def _pause(self, paused):
        self.db.execute("INSERT OR REPLACE INTO state VALUES ('paused', ?)", ("1" if paused else "0",))

    def _paused(self):
        value = self.db.execute("SELECT value FROM state WHERE name='paused'").fetchone()
        return value is not None and value["value"] == "1"

    def resume(self):
        with self.transaction():
            self._pause(False)
        self.wake.set()
        return {"paused": False}

    def pause(self):
        with self.transaction():
            self._pause(True)
        return {"paused": True}

    def cancel_queued(self):
        with self.transaction():
            rows = self.db.execute("SELECT data FROM jobs WHERE state='queued'").fetchall()
            for row in rows:
                self._finish(json.loads(row["data"]), "cancelled")
        return {"cancelled": len(rows)}

    def _existing(self, operation, body):
        request_id = identifier(body.get("request_id"))
        fingerprint = hashlib.sha256(json_value([operation, body]).encode()).hexdigest()
        row = self.db.execute("SELECT * FROM requests WHERE id=?", (request_id,)).fetchone()
        if row and row["fingerprint"] != fingerprint:
            raise Conflict("This request was already used with different settings.")
        if row is None and self.db.execute("SELECT count(*) FROM requests").fetchone()[0] >= MAX_REQUESTS:
            raise ValueError("This workspace reached the saved operation limit.")
        return (request_id, fingerprint, json.loads(row["result"]) if row else None)

    def _remember(self, request_id, fingerprint, result):
        self.db.execute("INSERT INTO requests VALUES (?, ?, ?)", (request_id, fingerprint, json_value(result)))

    def _workspace_space(self, extra, *, include_queue=False):
        usage = shutil.disk_usage(self.workspace)
        pending = self.db.execute(
            "SELECT count(*) FROM jobs WHERE state IN ('queued','preparing','generating','encoding')"
        ).fetchone()[0] if include_queue else 0
        if usage.free - extra - WORKING_BYTES * pending < usage.total * STUDIO_RESERVE_PERCENT // 100:
            raise ValueError("Free some workspace space before continuing. Creator Studio keeps 20% free for storage headroom.")

    def _asset(self, ref_id):
        row = self.db.execute("SELECT data FROM references_owned WHERE id=?", (identifier(ref_id),)).fetchone()
        if row is None:
            raise FileNotFoundError("Reference image not found.")
        return json.loads(row["data"])

    def import_reference(self, *, data=None, source=None):
        if not any(caps.capability(m, studio=True)["image_conditioning"] for m in self.models):
            raise ValueError("This video model takes text prompts.")
        if source is not None:
            if not isinstance(source, dict) or not {"folder", "name"} <= set(source) <= {"folder", "name", "category"}:
                raise ValueError("Choose an existing workspace image.")
            folder = source["folder"]
            if folder not in ("input", "output"):
                raise ValueError("Choose an image from Inputs or Outputs.")
            name = safe_name(source["name"])
            with media.open_owned(self.base, folder, name) as stream:
                image = media.decode_reference(stream)
        else:
            image = media.decode_reference(io.BytesIO(data))
        category = source.get("category", "general") if source is not None else "general"
        if category not in ("general", "character", "product", "environment", "style", "frame"):
            raise ValueError("Choose a supported reference category.")
        original_size = image.size
        image.thumbnail((2048, 2048))
        with self.transaction():
            if self.db.execute("SELECT count(*) FROM references_owned").fetchone()[0] >= 1000:
                raise ValueError("This workspace reached the saved reference limit.")
            self._workspace_space(image.width * image.height * 4 + 2**20, include_queue=True)
            ref_id = str(uuid.uuid4())
            path = self.references / (ref_id + ".png")
            with path.open("xb") as stream:
                image.save(stream, format="PNG")
            result = {"id": ref_id, "width": original_size[0], "height": original_size[1],
                      "name": name if source is not None else "Uploaded image", "category": category,
                      "created_at": time.time(),
                      "stored_width": image.width, "stored_height": image.height, "bytes": path.stat().st_size, "url": f"api/creator/media/{ref_id}/reference"}
            self.db.execute("INSERT INTO references_owned VALUES (?, ?)", (ref_id, json_value(result)))
        return result

    def get_reference(self, ref_id):
        with self.lock:
            return self._asset(ref_id)

    def reference_library(self):
        if not any(caps.capability(m, studio=True)["image_conditioning"] for m in self.models):
            raise FileNotFoundError("This video model does not accept image references.")
        with self.lock:
            return {"references": [json.loads(row["data"]) for row in
                                   self.db.execute("SELECT data FROM references_owned ORDER BY rowid DESC LIMIT 1000")]}

    def _visible_frame(self, source, index, check):
        if source["kind"] not in ("video", "import") or source["state"] != "completed":
            raise ValueError("Choose a completed video for the reference.")
        out = source["output"]
        if type(index) is not int or not 0 <= index < out["frames"]:
            raise ValueError("Choose a frame inside the source clip.")
        reader = timeline.Reader(self.outputs, out)
        try:
            return reader.frame(index, check)
        finally:
            reader.stack.close()

    @contextmanager
    def _frame_preview(self, source, index):
        # Decode outside the project lock. Never persist scrubbing thumbnails.
        if not self.frame_readers.acquire(blocking=False):
            raise Conflict("Two frames are being prepared. Try again in a moment.")
        deadline = time.monotonic() + 15
        def check():
            if self.closed.is_set() or time.monotonic() > deadline:
                raise ValueError("Frame decoding took too long. Try a shorter source clip.")
        try:
            with tempfile.TemporaryFile(dir=self.staging) as out:
                self._visible_frame(source, index, check).save(out, format="PNG")
                out.seek(0)
                yield out
        finally:
            self.frame_readers.release()

    def open_media(self, object_id, kind):
        with self.lock:
            if kind == "reference":
                self._asset(object_id)
                return media.open_owned(self.references, object_id + ".png"), "reference.png"
            job = self._get(object_id)
            output = job.get("output")
            if job["state"] != "completed" or not output:
                raise FileNotFoundError("Video output not found.")
            if kind == "video" and job["kind"] not in ("music", "effect", "mixdown"):
                filename = safe_name(output["filename"])
                return media.open_owned(self.outputs, filename), filename
            if kind in ("srt", "vtt") and output.get(f"{kind}_url"):
                name = safe_name(output["filename"].removesuffix(".mp4") + "." + kind)
                return media.open_owned(self.outputs, name), name
            frame = re.fullmatch(r"frame-([0-9]{1,5})", kind)
            if frame and job["kind"] in ("video", "import"):
                return self._frame_preview(job, int(frame[1])), "frame.png"
            frame_files = {"start-frame": "start-frame.png", "last-frame": "last-frame.png", "prepared": "reference.png"}
            if output.get("filmstrip"):
                frame_files["filmstrip"] = "filmstrip.png"
            if kind in frame_files and job["kind"] in ("video", "import"):
                name = frame_files[kind]
                return media.open_owned(self.staging, object_id, name), name
        raise FileNotFoundError("Creator Studio media not found.")

    def _get(self, job_id):
        row = self.db.execute("SELECT data FROM jobs WHERE id=?", (identifier(job_id),)).fetchone()
        if row is None:
            raise FileNotFoundError("Generation job not found.")
        return json.loads(row["data"])

    def get_job(self, job_id):
        with self.lock:
            return self._get(job_id)

    def _put(self, job):
        self.db.execute("UPDATE jobs SET state=?, data=? WHERE id=?", (job["state"], json_value(job), job["id"]))

    def _finish(self, job, state, error=None):
        job.update(state=state, finished_at=time.time())
        job.pop("operation", None)
        job.pop("progress", None)
        if error:
            job["error"] = error
        self._put(job)

    def _outstanding(self, additional):
        count = self.db.execute(
            "SELECT count(*) FROM jobs WHERE state IN ('queued','preparing','generating','encoding')"
        ).fetchone()[0]
        if count + additional > MAX_PENDING:
            raise Conflict("The queue holds up to 32 unfinished jobs. Wait for a job or cancel one to make room.")
        if self.db.execute("SELECT count(*) FROM jobs").fetchone()[0] + additional > MAX_HISTORY:
            raise ValueError("The workspace reached the generation history limit.")
        self._workspace_space(WORKING_BYTES * additional, include_queue=True)

    def _enqueue(self, kind, settings):
        job_id = str(uuid.uuid4())
        job = {"id": job_id, "kind": kind, "state": "queued", "created_at": time.time(),
               "settings": settings, "cancel_requested": False}
        self.db.execute("INSERT INTO jobs(id,state,data) VALUES (?, ?, ?)", (job_id, job["state"], json_value(job)))
        return job

    def _clip_profiles(self):
        worker = self.clip_worker
        if worker is None or not self.device:
            return {}
        scope = caps.video_scope(self.model, self.device)
        if (scope not in caps.PRO_WORKSPACES or scope != worker.scope or worker.internal_only is not True
                or not any(caps.capability(m, studio=True)["image_conditioning"] for m in self.models)):
            return {}
        profiles = {}
        for key, (title, native_fps, allowed) in {
            "masterpiece": ("Masterpiece", 15, (50,)),
            "swift": ("Fast Full HD", 24, (8, 10, 12, 16, 20)),
        }.items():
            spec = worker.profiles.get(key)
            if not spec:
                continue
            revision, estimate, steps = (spec.get(k) for k in ("revision", "estimated_seconds", "steps"))
            if (not isinstance(revision, str) or not re.fullmatch(r"[a-f0-9]{64}", revision)
                    or type(estimate) is not int or not 1 <= estimate <= 999999
                    or type(steps) is not int or steps not in allowed):
                continue
            profiles[key] = dict(id=key, title=title, revision=revision, steps=steps, native_fps=native_fps,
                                 estimated_seconds=estimate, seconds=15, fps=30)
        return profiles

    def _clip_settings(self, body):
        allowed = {"request_id", "clip_mode", "revision", "estimated_seconds", "title", "prompt", "negative_prompt",
                   "seed", "reference", "fit", "project_id", "version", "place", "after"}
        key = body.get("clip_mode")
        spec = self._clip_profiles().get(key) if isinstance(key, str) else None
        if not spec or set(body) - allowed:
            raise ValueError("Choose a supported Full HD mode and a saved reference image.")
        if (spec["revision"] != body.get("revision") or type(body.get("estimated_seconds")) is not int
                or spec["estimated_seconds"] != body["estimated_seconds"]):
            raise Conflict("The rendering option changed. Review the current estimate and try again.")
        prompt = text(body.get("prompt"), 2000, "Prompt", required=True)
        seed = body.get("seed")
        if seed is not None and (type(seed) is not int or not 0 <= seed < 2**32):
            raise ValueError("Choose a valid seed.")
        fit = body.get("fit", "crop")
        if fit not in ("crop", "fit"):
            raise ValueError("Choose crop or fit for the reference image.")
        reference = self._asset(body.get("reference"))
        with media.open_owned(self.references, reference["id"]+".png") as file:
            reference_hash = hashlib.file_digest(file, "sha256").hexdigest()
        return dict(clip_mode=key, clip_profile=spec, conditioning_required=True, reference=reference["id"],
                    reference_sha256=reference_hash, fit=fit, prompt=prompt, seed=seed, renderer=key,
                    negative_prompt=text(body.get("negative_prompt", ""), 2000, "Negative prompt"),
                    title=text(body.get("title") or prompt[:70], 90, "Title", required=True),
                    aspect="16:9", width=1920, height=1088, output_width=1920, output_height=1080,
                    fps=30, length=450, steps=spec["steps"])

    def _settings(self, body):
        model = body.get("renderer", self.model)
        if model not in self.models:
            raise ValueError("Choose a model qualified for this workspace.")
        profile = caps.model_controls(self.model, model, device=self.device)
        result = caps.studio_resolution(body, model, device=self.device)
        if not any((result["width"], result["height"]) == tuple(item["size"])
                   and result["length"] in item["frames"] for item in profile["native_sizes"]):
            raise ValueError("Select a duration and size qualified for this workspace model.")
        result["renderer"] = model
        result["prompt"] = text(body.get("prompt", ""), 2000, "Prompt", required=True)
        result["negative_prompt"] = text(body.get("negative_prompt", ""), 2000, "Negative prompt")
        result["title"] = text(body.get("title", "") or result["prompt"][:70], 90, "Title", required=True)
        fixed_steps = profile.get("fixed_steps")
        default_steps = fixed_steps or (16 if body.get("reference") or body.get("continue_from") else 20)
        steps = caps.integer(body.get("steps", default_steps), "Steps")
        if not 4 <= steps <= 40:
            raise ValueError("Choose 4–40 denoising steps.")
        if fixed_steps is not None and steps != fixed_steps:
            raise ValueError(f"This model uses {fixed_steps} denoising steps.")
        seed = body.get("seed")
        if seed is not None and not 0 <= caps.integer(seed, "Seed") < 2**32:
            raise ValueError("Seed must be between 0 and 4294967295.")
        mode = body.get("fit", "crop")
        if mode not in ("crop", "fit"):
            raise ValueError("Choose crop or fit for the reference image.")
        reference = body.get("reference")
        if not profile["image_conditioning"] and (reference is not None or body.get("continue_from") is not None):
            raise ValueError("This video model takes text prompts.")
        if reference is not None:
            self._asset(reference)
        result.update(steps=steps, seed=seed, fit=mode, reference=reference)
        return result

    def plan_storyboard(self, body):
        if not creator_storyboard_cpu.available():
            raise FileNotFoundError("The local storyboard model is unavailable for this instance.")
        prompt = text(body.get("prompt"), 2000, "Story idea", required=True)
        canvas = caps.studio_resolution(body.get("canvas") or {}, self.model, device=self.device)
        lengths = body.get("lengths")
        if not isinstance(lengths, list) or not 1 <= len(lengths) <= 3:
            raise ValueError("Plan one to three scenes at a time.")
        durations = []
        for length in lengths:
            caps.dimensions(self.model, {**canvas, "length": length}, studio=True, device=self.device)
            durations.append(round(length / canvas["fps"], 4))
        if not self.execution_slot.acquire(blocking=False):
            raise Conflict("Wait for the current video or storyboard generation to finish.")
        try:
            with self.transaction():
                key, digest, saved = self._existing("local-storyboard", body)
                if saved is not None:
                    return saved
            refs = body.get("reference_ids", [])
            if not isinstance(refs, list) or len(refs)>12 or any(not isinstance(k,str) for k in refs) or len(set(refs))!=len(refs):
                raise ValueError("Choose up to twelve distinct reference images.")
            if refs and not (self.image_conditioning and self.reference_matcher):
                raise ValueError("Visual reference planning is unavailable on this worker.")
            images = []
            for reference_id in refs:
                owned = self.get_reference(reference_id)
                with media.open_owned(self.references, owned["id"]+".png") as file:
                    image = media.decode_reference(file)
                    image.thumbnail((512,512))
                    images.append(image)
            proposed = None
            for retry in (False, True):
                proposed = creator_storyboard_cpu.propose(prompt, len(lengths), retry)
                if proposed is not None:
                    break
            fallback = proposed is None
            if fallback:
                proposed = creator_storyboard.fallback(prompt, len(lengths))
            scenes = []
            for index, (scene, duration) in enumerate(zip(proposed, durations)):
                validated = {field: text(scene.get(field, "")[:limit], limit, field)
                             for field, limit in creator_storyboard.SCENE_FIELDS.items()}
                scenes.append({
                    **validated, "number": index + 1, "duration_seconds": duration,
                    "reference_strategy": "previous_frame" if index and self.image_conditioning
                    else "upload" if self.image_required else "none",
                })
            result = creator_storyboard.validate({"scenes": scenes}, len(lengths), durations)
            if images and not fallback:
                # The matcher returns offsets into this request, never filesystem paths or arbitrary asset IDs.
                selected = self.reference_matcher(images, proposed)["selected"]
                if (not isinstance(selected,list) or len(selected)!=len(scenes) or
                        any(type(k) is not int or not 0<=k<len(refs) for k in selected)):
                    raise ValueError("Visual planner returned an invalid reference selection.")
                result["matches"] = [refs[k] for k in selected]
            if fallback:
                result["source"] = "fallback"
            with self.transaction():
                self._remember(key, digest, result)
            return result
        finally:
            self.execution_slot.release()
            self.wake.set()

    def submit(self, body):
        with self.transaction():
            key, digest, saved = self._existing("submit", body)
            if saved:
                return self._get(saved["id"])
            settings = self._clip_settings(body) if "clip_mode" in body else self._settings(body)
            source_id = body.get("continue_from")
            handoff = body.get("handoff")
            if body.get("conditioning_required"):
                if bool(source_id) == bool(settings.get("reference")):
                    raise ValueError("Choose exactly one source frame or image to continue this shot.")
                settings["conditioning_required"] = True
            if handoff is not None and (not isinstance(handoff, dict) or not source_id or settings["reference"]):
                raise ValueError("A continuation needs one completed source clip and a conditioned model.")
            if body.get("framing") == "contain":
                settings["framing"] = "contain"
            anchor_clip = None
            if body.get("project_id") is not None:
                project = self._editable_project({"id": body["project_id"], "version": body.get("version")})
                settings["project_id"] = project["id"]
                if body.get("place") == "insert":
                    anchor = body.get("after")
                    if anchor is not None:
                        anchor = identifier(anchor)
                        if not any(c["id"] == anchor and c["track"] == "video"
                                   for c in project.get("timeline", {}).get("clips", [])):
                            raise Conflict("Select a clip on the main video track.")
                        anchor_clip = next(c for c in project["timeline"]["clips"] if c["id"] == anchor)
                    settings.update(place="insert", after=anchor)
            if settings.get("reference") is None and source_id is None and caps.capability(settings["renderer"], studio=True).get("image_required"):
                raise ValueError("Choose a reference image or a completed clip for image-to-video generation.")
            if source_id is not None and settings.get("reference") is None:
                source = self._get(source_id)
                if handoff is not None:
                    self._handoff(source, settings, handoff, anchor_clip,
                                  project["timeline"]["fps"] if anchor_clip else None)
                self._check_dependency(source, settings)
                settings["continue_from"] = source_id
                endpoint = body.get("endpoint", "last")
                if endpoint not in ("first", "last"):
                    raise ValueError("Choose a first or last reference frame.")
                settings["endpoint"] = endpoint
            count = body.get("variants", 1)
            if type(count) is not int or not 1 <= count <= 4:
                raise ValueError("Choose one to four takes.")
            self._outstanding(count)
            if count > 1:
                if settings["seed"] is None:
                    settings["seed"] = int.from_bytes(os.urandom(4), "big")
                title = settings["title"][:79]
                settings["title"] = f"{title} · 1/{count}"
            job = self._enqueue("video", settings)
            if count > 1:
                # The first take alone may change the timeline. Alternatives remain in Assets.
                ids = [job["id"]]
                for index in range(1, count):
                    alternate = dict(settings, seed=(settings["seed"] + index) % 2**32,
                                     title=f"{title} · {index + 1}/{count}", place="library")
                    alternate.pop("after", None)
                    ids.append(self._enqueue("video", alternate)["id"])
                job["variant_ids"] = ids
                self._put(job)
            self._remember(key, digest, {"id": job["id"]})
        self.wake.set()
        return job

    @staticmethod
    def _native_canvas(job):
        # A plain MP4 has no verifiable model canvas. A portable Studio
        # source can carry its generation settings and original endpoints.
        if job["kind"] == "video":
            data = job["settings"]
        elif job["kind"] == "import":
            data = job.get("original_settings") or {}
            out = job.get("output") or {}
            if not (data.get("aspect") and out.get("start_frame_url") and out.get("last_frame_url")):
                return None
        else:
            return None
        size = [data.get("width"), data.get("height")]
        return size if all(type(n) is int and 0 < n <= 8192 for n in size) else None

    @staticmethod
    def _handoff(source, settings, spec, anchor, clock):
        if source["kind"] not in ("video", "import") or source["state"] != "completed":
            raise Conflict("Wait for the source video to finish.")
        output = source["output"]
        index, point = spec.get("index"), spec.get("point")
        if type(index) is not int or not 0 <= index < output["frames"] or point not in ("first", "last", "playhead"):
            raise ValueError("Choose a visible frame from this clip.")
        if anchor:
            if anchor["asset"] != source["id"]:
                raise Conflict("The selected take changed. Select it again to refresh the reference.")
            local = spec.get("local") if point == "playhead" else (0 if point == "first" else anchor["duration"] - 1)
            if type(local) is not int or not 0 <= local < anchor["duration"]:
                raise ValueError("Move the playhead inside the selected shot.")
            expected, _ = timeline.position(anchor, output, local, clock,
                                            final="sourceEnd" in anchor and local == anchor["duration"] - 1)
            if expected != index:
                raise Conflict("The trim changed. Select the shot again to refresh its reference.")
            settings["anchor_edit"] = {key: anchor[key] for key in ("asset", "offset", "duration", "speed", "sourceEnd") if key in anchor}
        elif point != "playhead" and index != (0 if point == "first" else output["frames"] - 1):
            raise Conflict("Select the timeline clip to use a trimmed reference.")
        native = CreatorQueue._native_canvas(source)
        target = [settings["width"], settings["height"]]
        visible = [output["width"], output["height"]]
        destination = [settings["output_width"], settings["output_height"]]
        convert = (native or visible) != target or visible != destination
        if convert and spec.get("convert") is not True:
            raise Conflict("Confirm Fit entire frame to adapt a copy to the selected resolution. The original stays unchanged.")
        settings.update(handoff=dict(index=index, point=point, source_native=native, source_media=visible,
                                     source_fps=output["fps"], target_native=target, target_media=destination,
                                     converted=convert), fit="fit", framing="contain")

    @staticmethod
    def _check_dependency(source, settings):
        if source["kind"] not in ("video", "import") or source["state"] in ("failed", "cancelled"):
            raise Conflict("Choose a valid source clip for continuation.")
        if source["kind"] != "import" and not settings.get("handoff") and any(
                source["settings"][name] != settings[name] for name in ("width", "height")):
            raise Conflict("Select Continue this shot and confirm Fit entire frame to use this size. The original stays unchanged.")

    def cancel(self, job_id):
        with self.transaction():
            job = self._get(job_id)
            if job["state"] == "queued":
                self._finish(job, "cancelled")
            elif job["state"] in ACTIVE:
                job["cancel_requested"] = True
                self._put(job)
        self.wake.set()
        return job

    def retry(self, job_id, body):
        with self.transaction():
            key, digest, saved = self._existing("retry:" + job_id, body)
            if saved:
                return self._get(saved["id"])
            old = self._get(job_id)
            if old["state"] not in ("failed", "cancelled"):
                raise Conflict("Only failed or cancelled jobs can be retried.")
            if old["kind"] == "ambient":
                raise Conflict("Reopen the source video to review and start another long-form export.")
            if "clip_mode" in old["settings"]:
                raise Conflict("Review the current Full HD estimate in Generate before starting another take.")
            self._outstanding(1)
            job = self._enqueue(old["kind"], old["settings"])
            project_id = job["settings"].get("project_id")
            if project_id:
                project = self._project(project_id)
                for scene in project["scenes"]:
                    if scene.get("job_id") == old["id"]:
                        scene["job_id"] = job["id"]
                if project.get("assembly_id") == old["id"]:
                    project["assembly_id"] = job["id"]
                self._save(project)
            self._remember(key, digest, {"id": job["id"]})
        self.wake.set()
        return job

    def _sample_key(self, settings):
        return tuple(settings.get(name) for name in ("width", "height", "length", "steps")) + (
            bool(settings.get("reference") or settings.get("continue_from")),)

    def _samples(self):
        samples = {}
        for row in self.db.execute("SELECT data FROM jobs WHERE state='completed' ORDER BY ordinal DESC LIMIT 120"):
            job = json.loads(row["data"])
            if job["kind"] == "video" and not job.get("imported") and job["settings"].get("renderer", self.model) == self.model:
                key = self._sample_key(job["settings"])
                times = samples.setdefault(key, [])
                if len(times) < 10:
                    times.append(job["finished_at"] - job["started_at"])
        return samples

    def snapshot(self):
        with self.lock:
            samples = self._samples()
            pending = {row["id"]: index for index, row in enumerate(
                self.db.execute("SELECT id FROM jobs WHERE state='queued' ORDER BY ordinal"), 1
            )}
            jobs = []
            for row in self.db.execute("""
                SELECT data FROM jobs WHERE state IN ('queued','preparing','generating','encoding')
                UNION ALL SELECT data FROM (
                    SELECT data FROM jobs WHERE state NOT IN ('queued','preparing','generating','encoding')
                    ORDER BY ordinal DESC LIMIT 80
                )"""):
                job = json.loads(row["data"])
                job["position"] = pending.get(job["id"])
                job["native_canvas"] = self._native_canvas(job)
                if job["kind"] == "video" and job["settings"].get("clip_profile"):
                    job["estimated_seconds"] = job["settings"]["clip_profile"]["estimated_seconds"]
                    job["estimate_source"] = "qualification"
                observations = samples.get(self._sample_key(job["settings"]), [])
                if job["kind"] == "video" and job["settings"].get("renderer", self.model) == self.model:
                    benchmark = self.benchmarks.get(self._sample_key(job["settings"]))
                    if observations or benchmark:
                        job["estimated_seconds"] = round(statistics.median(observations) if observations else benchmark)
                        job["estimate_source"] = "workspace" if observations else "qualification"
                jobs.append(job)
            projects = []
            for row in self.db.execute("SELECT data FROM projects ORDER BY rowid DESC"):
                project = json.loads(row["data"])
                entry = {key: project.get(key) for key in ("id", "title", "created_at", "updated_at", "archived_at")}
                document = project.get("timeline")
                if document:
                    entry["duration_seconds"] = timeline.duration(document) / document["fps"]
                    first = next((clip.get("asset") for clip in document["clips"] if clip["track"] == "video"), None)
                else:
                    first = next((s["job_id"] for s in project["scenes"] if s.get("job_id")), None)
                if first:
                    entry["thumbnail"] = (self._get(first).get("output") or {}).get("start_frame_url")
                projects.append(entry)
            projects.sort(key=lambda project: project["updated_at"] or 0, reverse=True)
            profile = self._enhancement_profile()
            return {"paused": self._paused(), "jobs": jobs, "projects": projects, "timeline_reference": 1,
                    "retiming": 1, "export_selection": 1, "reframe": 1, "audio_mixdown": 1, "local_edits": int(self.local_edits),
                    "video_tools": {"variants": 4, "auto_assemble": True, "scene_export": True,
                                    **({"clip_profiles": profiles} if (profiles := self._clip_profiles()) else {}),
                                    **({"reference_matching": True} if self.reference_matcher and self.image_conditioning else {})},
                    "enhancement": profile.public() if profile else None}

    def _project(self, project_id):
        row = self.db.execute("SELECT data FROM projects WHERE id=?", (identifier(project_id),)).fetchone()
        if row is None:
            raise FileNotFoundError("Video project not found.")
        return json.loads(row["data"])

    def _save(self, project):
        project["version"] += 1
        project["updated_at"] = time.time()
        if project["version"] == 1:
            project["created_at"] = project["updated_at"]
        self.db.execute("""
            INSERT INTO projects VALUES (?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET version=excluded.version, data=excluded.data
        """, (project["id"], project["version"], json_value(project)))

    def save_project(self, body, *, _in_transaction=False):
        with nullcontext() if _in_transaction else self.transaction():
            key, digest, saved = self._existing("save-project", body)
            if saved:
                return self._project(saved["id"])
            project_id = body.get("id")
            if project_id:
                project = self._editable_project(body)
                # Verify legacy fingerprints against the persisted scene before
                # editing its script. Never bless an already changed visual.
                if any(s.get("job_id") and s.get("narration_text") for s in project["scenes"]):
                    self._project_states(project, migrate=True)
            else:
                if self.db.execute("SELECT count(*) FROM projects").fetchone()[0] >= MAX_PROJECTS:
                    raise ValueError("This workspace reached the video project limit.")
                project = {"id": str(uuid.uuid4()), "version": 0, "scenes": []}
            canvas = caps.studio_resolution(body.get("canvas") or {}, self.model, device=self.device)
            previous = {scene["id"]: scene for scene in project["scenes"]}
            incoming = body.get("scenes")
            if not isinstance(incoming, list) or not 1 <= len(incoming) <= MAX_SCENES:
                raise ValueError("A video project needs between 1 and 30 scenes.")
            scenes = []
            seen = set()
            for index, entry in enumerate(incoming):
                if not isinstance(entry, dict):
                    raise ValueError("Invalid scene settings.")
                scene_id = identifier(entry.get("id"))
                strategy = entry.get("reference_strategy", "none")
                if scene_id in seen or strategy not in ("none", "previous_frame", "upload"):
                    raise ValueError("Invalid scene or reference strategy.")
                if strategy != "none" and not self.image_conditioning:
                    raise ValueError("This video model takes text prompts.")
                if strategy == "none" and self.image_required:
                    raise ValueError("Choose a reference source for each scene.")
                if index == 0 and strategy == "previous_frame":
                    raise ValueError("The first scene needs its own reference or a text prompt.")
                scene = {name: text(entry.get(name, ""), limit, name.replace("_", " ").capitalize())
                         for name, limit in creator_storyboard.SCENE_FIELDS.items()}
                length = entry.get("length", canvas["length"])
                caps.dimensions(self.model, {**canvas, "length": length}, studio=True, device=self.device)
                reference = entry.get("reference") if strategy == "upload" else None
                if reference is not None:
                    self._asset(reference)
                fit = entry.get("fit", "crop")
                if fit not in ("crop", "fit"):
                    raise ValueError("Choose crop or fit for the scene reference.")
                scene.update(id=scene_id, reference_strategy=strategy, reference=reference, fit=fit, length=length,
                             job_id=previous.get(scene_id, {}).get("job_id"))
                seed = entry.get("seed")
                if seed is not None:
                    seed = caps.integer(seed, "Seed")
                    if not 0 <= seed < 2**32:
                        raise ValueError("Seed must be between 0 and 4294967295.")
                    scene["seed"] = seed
                caption = text(entry.get("caption", ""), 160, "Caption")
                narration = text(entry.get("narration_text", ""), 160, "Narration")
                if narration:
                    scene["narration_text"] = narration
                if caption:
                    duration_ms = round(length * 1000 / canvas["fps"])
                    start = caps.integer(entry.get("caption_start_ms", 0), "Caption start")
                    end = caps.integer(entry.get("caption_end_ms", duration_ms), "Caption end")
                    if not 0 <= start < end <= duration_ms:
                        raise ValueError("Caption timing must fit within its scene.")
                    scene.update(caption=" ".join(caption.split()), caption_start_ms=start, caption_end_ms=end)
                scenes.append(scene)
                seen.add(scene_id)
            project.update(title=text(body.get("title", ""), 90, "Project title", required=True),
                           instruction=text(body.get("instruction", ""), 2000, "Story idea"),
                           visual_guide=text(body.get("visual_guide", project.get("visual_guide", "")),
                                             500, "Visual direction"), canvas=canvas, scenes=scenes)
            for name, label, choices in (
                ("language", "Storyboard language", ("en", "ro", "de", "es", "fr")),
                ("platform", "Destination", ("", "tiktok", "reels", "shorts", "youtube", "square")),
            ):
                value = body.get(name, project.get(name, choices[0]))
                if value not in choices:
                    raise ValueError(f"Choose a supported {label.lower()}.")
                project[name] = value
            project["characters"] = text(body.get("characters", project.get("characters", "")), 300,
                                         "Recurring characters")
            duration = body.get("target_duration", project.get("target_duration"))
            if duration is not None and (type(duration) is not int or not 1 <= duration <= 120):
                raise ValueError("Choose a target duration between 1 and 120 seconds.")
            if duration is not None:
                project["target_duration"] = duration
            if "timeline" in body:
                project["timeline"] = timeline.validate(body["timeline"], self._get)
            if "export_options" in body:
                project["export_options"] = self._export_options(body["export_options"])
            self._save(project)
            self._remember(key, digest, {"id": project["id"]})
            return project

    def _editable_project(self, body, *, allow_archived=False):
        project = self._project(body.get("id"))
        if type(body.get("version")) is not int or body["version"] != project["version"]:
            raise Conflict("This project changed in another request. Reload it before saving.")
        if project.get("archived_at") and not allow_archived:
            raise Conflict("Restore this archived project before editing it.")
        return project

    def manage_project(self, body):
        action = body.get("action")
        if action not in ("duplicate", "archive", "restore", "delete"):
            raise ValueError("Choose a project action.")
        with self.transaction():
            key, digest, saved = self._existing("manage-project", body)
            if saved:
                return saved if saved.get("deleted") else self._project(saved["id"])
            project = self._editable_project(body, allow_archived=True)
            if action == "delete":
                if body.get("confirm") is not True or not project.get("archived_at"):
                    raise ValueError("Archive the project and confirm permanent deletion.")
                deleted = {"id": project["id"], "deleted": True}
                self.db.execute("DELETE FROM projects WHERE id=?", (project["id"],))
                self._remember(key, digest, deleted)
                return deleted
            if action == "duplicate":
                if self.db.execute("SELECT count(*) FROM projects").fetchone()[0] >= MAX_PROJECTS:
                    raise ValueError("This workspace reached the video project limit.")
                for field in ("archived_at", "assembly_id"):
                    project.pop(field, None)
                project.update(id=str(uuid.uuid4()), version=0,
                               title=text(body.get("title", ""), 90, "Project title", required=True))
                for scene in project["scenes"]:
                    scene.update(id=str(uuid.uuid4()), job_id=None)
            elif action == "archive":
                active = self.db.execute("""
                    SELECT 1 FROM jobs WHERE state IN ('queued','preparing','generating','encoding')
                    AND json_extract(data, '$.settings.project_id')=? LIMIT 1
                """, (project["id"],)).fetchone()
                if active:
                    raise Conflict("Wait for this project's jobs to finish before archiving it.")
                project["archived_at"] = project.get("archived_at") or time.time()
            else:
                project.pop("archived_at", None)
            self._save(project)
            self._remember(key, digest, {"id": project["id"]})
            return project

    def _project_outputs(self, project_id):
        return [json.loads(row["data"]) for row in self.db.execute("""
            SELECT data FROM jobs WHERE state='completed'
            AND json_extract(data, '$.settings.project_id')=? ORDER BY ordinal DESC
        """, (project_id,))]

    def select_variant(self, body):
        with self.transaction():
            key, digest, saved = self._existing("select-variant", body)
            if saved:
                return saved
            project = self._editable_project(body)
            scene_id = identifier(body.get("scene_id"))
            scene = next((scene for scene in project["scenes"] if scene["id"] == scene_id), None)
            job = self._get(body.get("job_id"))
            if (scene is None or job["kind"] != "video" or job["state"] != "completed"
                    or job["settings"].get("project_id") != project["id"]
                    or job["settings"].get("scene_id") != scene_id):
                raise FileNotFoundError("This scene result is unavailable.")
            if scene.get("job_id") and self._get(scene["job_id"])["state"] in ACTIVE:
                raise Conflict("Wait for the current generation or cancel it first.")
            scene["job_id"] = job["id"]
            self._save(project)
            result = {"id": project["id"], "version": project["version"]}
            self._remember(key, digest, result)
            return result

    def _scene_settings(self, project, scene, prior):
        prompt = "\n".join(filter(None, (scene["visual_prompt"], project.get("visual_guide"), project.get("characters"),
                                          scene["subject"], scene["environment"],
                                          scene["lighting"], scene["camera"], scene["continuity"])))
        # Per-scene field limits and the shared guide may together exceed the
        # clip prompt cap. Keep the scene action and shared guide first.
        prompt = prompt[:2000]
        result = self._settings({**project["canvas"], "length": scene["length"], "title": scene["title"],
                                 "prompt": prompt, "negative_prompt": scene["negative_prompt"],
                                 "reference": scene["reference"], "fit": scene["fit"],
                                 "seed": scene.get("seed"),
                                 "steps": self.capabilities.get("fixed_steps") or (16 if scene["reference"] or prior else 20)})
        result.update(project_id=project["id"], scene_id=scene["id"])
        if prior:
            result["continue_from"] = prior
        return result

    def _revision(self, project, scene, prior, *, legacy=False):
        values = {key: value for key, value in scene.items() if key not in
                  ("job_id", "caption", "caption_start_ms", "caption_end_ms")}
        if not legacy:
            values.pop("narration_text", None)
        parts = [project["canvas"], values, prior]
        if project.get("visual_guide"):
            parts.append(project["visual_guide"])
        if project.get("characters"):
            parts.append({"characters": project["characters"]})
        return hashlib.sha256(json_value(parts).encode()).hexdigest()

    def _project_states(self, project, *, migrate=False):
        states = []
        prior = None
        prior_stale = False
        for scene in project["scenes"]:
            connects = scene["reference_strategy"] == "previous_frame"
            job = self._get(scene["job_id"]) if scene.get("job_id") else None
            reference = prior if connects else None
            expected = self._revision(project, scene, reference)
            if (job and scene.get("narration_text") and job["settings"].get("revision") != expected
                    and job["settings"].get("revision") == self._revision(project, scene, reference, legacy=True)):
                job["settings"]["revision"] = expected
                if migrate:
                    self._put(job)
            stale = bool(job and (job["settings"].get("revision") != expected or (connects and prior_stale)))
            states.append({"job": job, "stale": stale})
            prior = scene.get("job_id")
            prior_stale = stale or not job or job["state"] in ("cancelled", "failed")
        return states

    def project(self, project_id):
        with self.lock:
            project = self._project(project_id)
            states = self._project_states(project)
            variants = {}
            exports = []
            for job in self._project_outputs(project["id"]):
                summary = {key: job.get(key) for key in ("id", "kind", "state", "finished_at", "output")}
                summary["settings"] = {key: job["settings"].get(key) for key in
                                       ("title", "width", "height", "aspect", "length", "steps", "seed")}
                if job["kind"] in ("assembly", "timeline"):
                    if len(exports) < 30:
                        exports.append(summary)
                elif job["settings"].get("scene_id"):
                    choices = variants.setdefault(job["settings"]["scene_id"], [])
                    if len(choices) < 12:
                        choices.append(summary)
            for scene, status in zip(project["scenes"], states):
                scene.update(status)
                scene["variants"] = variants.get(scene["id"], [])
            project["exports"] = exports
            if project.get("assembly_id"):
                project["assembly"] = self._get(project["assembly_id"])
                project["assembly_stale"] = (
                    any(item["stale"] for item in states)
                    or project["assembly"]["settings"]["clips"] != [s.get("job_id") for s in project["scenes"]]
                    or project["assembly"]["settings"].get("edit") != self._project_edit(project)
                )
            visible = dict.fromkeys(clip["asset"] for clip in project.get("timeline", {}).get("clips", []) if "asset" in clip)
            for record in self.db.execute("""
                    SELECT id FROM jobs WHERE state='completed' AND json_extract(data, '$.settings.project_id')=?
                    ORDER BY ordinal DESC LIMIT 100""", (project_id,)):
                visible.setdefault(record["id"])
            for asset in list(visible):
                original = (self._get(asset).get("output") or {}).get("enhancement", {}).get("original")
                if original:
                    visible.setdefault(original)
            if visible:
                project["assets"] = [self._asset_summary(self._get(asset)) for asset in visible]
            return project

    @staticmethod
    def _asset_summary(job):
        return {"native_canvas": CreatorQueue._native_canvas(job),
                **{k: job.get(k) for k in ("id", "kind", "state", "output", "started_at", "finished_at")},
                "settings": {key: job["settings"].get(key) for key in
                             ("title", "prompt", "negative_prompt", "seed", "renderer", "aspect", "width", "height", "length", "steps", "project_id",
                              "seconds", "intensity", "revision")}}

    def audio_waveform(self, name):
        if not self.waveform_slot.acquire(blocking=False):
            raise Conflict("Another waveform is being read. Retry shortly.")
        try:
            return timeline.waveform(self.base, name)
        except (OSError, ValueError) as error:
            raise ValueError("Choose a valid workspace audio file up to 32 MiB and five minutes.") from error
        finally:
            self.waveform_slot.release()

    def _audio_engine(self, effect, settings):
        engine = creator_effects if effect else creator_music
        allowed = self.effects_enabled if effect else self.music_enabled and settings["seconds"] in self.music_seconds
        if not (allowed and engine.ready() and settings["revision"] == engine.REVISION
                and settings["renderer"] == engine.MODEL):
            raise Conflict("This audio profile is unavailable in this workspace.")
        return engine

    def sound_effect(self, body):
        return self.soundtrack(body, effect=True)

    def soundtrack(self, body, *, effect=False):
        with self.transaction():
            key, digest, saved = self._existing("sound-effect" if effect else "soundtrack", body)
            if saved:
                return self._get(saved["id"])
            project = self._editable_project(body)
            settings = (creator_effects if effect else creator_music).settings(body)
            self._audio_engine(effect, settings)
            self._outstanding(1)
            label = "Effect" if effect else "Soundtrack"
            settings.update(project_id=project["id"], title=label + " · " + settings["prompt"][:58])
            job = self._enqueue("effect" if effect else "music", settings)
            self._remember(key, digest, {"id": job["id"]})
        self.wake.set()
        return job

    def _render_music(self, job_id, settings, stage, *, effect=False):
        engine = self._audio_engine(effect, settings)
        self._switch(job_id, engine.MODEL)
        track = stage / "track.wav"
        try:
            self._generate_managed(job_id, settings, stage, "creator_effects.py" if effect else "creator_music.py")
            self._state(job_id, "encoding")
            name = ("Effect-" if effect else "Soundtrack-") + job_id + ".wav"
            with self.transaction():
                job = self._get(job_id)
                if job["cancel_requested"] or self.closed.is_set():
                    raise Cancelled
                with media.open_owned(self.staging, job_id, "track.wav") as source:
                    if os.fstat(source.fileno()).st_size != settings["seconds"] * 48000 * 4 + 44:
                        raise ValueError("Incomplete audio. Retry this job.")
                directory = os.open(self.base / "input", os.O_DIRECTORY | os.O_NOFOLLOW)
                try:
                    os.link(track, name, dst_dir_fd=directory, follow_symlinks=False)
                finally:
                    os.close(directory)
                job["output"] = dict(file=name, duration_seconds=settings["seconds"], sample_rate=48000, channels=2)
                self._finish(job, "completed")
        finally:
            track.unlink(missing_ok=True)

    def local_edit(self, body):
        if not self.local_edits:
            raise ValueError("Local takes are unavailable in this workspace.")
        if __package__:
            from . import creator_region
        else:
            import creator_region
        with self.transaction():
            key, digest, saved = self._existing("local-edit", body)
            if saved:
                return self._get(saved["id"])
            project = self._editable_project(body)
            settings = creator_region.settings(project, body, self._get)
            self._outstanding(1)
            job = self._enqueue("import", settings)
            self._remember(key, digest, {"id": job["id"]})
        self.wake.set()
        return job

    def _local_take(self, settings, scratch, stage, check, progress):
        if not self.local_edits:
            raise ValueError("Local takes are unavailable in this workspace.")
        if __package__:
            from . import creator_region
        else:
            import creator_region
        with self.lock:
            source = self._get(settings["source_id"])
            if source["state"] != "completed" or source["kind"] not in ("video", "import"):
                raise ValueError("The original clip is unavailable.")
        return creator_region.render(settings, source["output"], self.outputs, scratch, stage, check, progress)

    def import_video(self, body):
        with self.transaction():
            key, digest, saved = self._existing("import-video", body)
            if saved:
                return self._get(saved["id"])
            project = self._editable_project(body)
            filename = timeline.filename(body.get("file"), tuple(timeline.IMPORT_FORMATS))
            self._outstanding(1)
            job = self._enqueue("import", dict(project_id=project["id"], title=filename, file=filename))
            self._remember(key, digest, {"id": job["id"]})
        self.wake.set()
        return job

    def _enhancement_profile(self):
        return enhancement.runtime(self.enhancement_key, self.model)

    def _enhancement_worker(self, job_id, settings, check):
        profile = self._enhancement_profile()
        enhancement.check_dispatch(settings, self.get_job, profile)
        self._switch(job_id, "enhancement")
        self._operation(job_id, "Verifying and loading enhancement models")
        return enhancement.worker(profile, settings["enhancement"]["mode"], check, restore=settings["enhancement"]["restore"])

    def export_timeline(self, body):
        with self.transaction():
            key, digest, saved = self._existing("timeline-export", body)
            if saved:
                return self._get(saved["id"])
            project = self._editable_project(body)
            title = text(body.get("title", project["title"]), 90, "Export name", required=True)
            raw = body.get("options", {})
            if not isinstance(raw, dict):
                raise ValueError("Choose valid export settings.")
            selected = body.get("clip_ids")
            audio = body.get("include_sound", True)
            if "clip_ids" in body and selected is None:
                raise ValueError("Choose clips or the complete timeline.")
            if "asset" in raw and (selected is not None or audio is not True):
                raise ValueError("Clip enhancement always uses the original media.")
            project = timeline.selection(project, self._get, selected, audio)
            mixdown = raw.get("format") == "wav"
            if mixdown:
                if set(raw) != {"format"} or not audio:
                    raise ValueError("WAV exports use only the sound in the chosen range.")
                # Derive clips, trims, links and solo/mute state from the versioned project.
                # Do not accept client-supplied filenames, clocks or mixer instructions.
                settings = timeline.mix_settings(project, self._get, title)
            elif "profile" in raw or "mode" in raw:
                settings = enhancement.plan(project, self._get, title, raw, self._enhancement_profile(),
                                            self._native_canvas)
                original = settings["enhancement"].get("original")
                if original:
                    # Reuse only an intact, completed derivative of the same bytes and recipe.
                    source = settings["sources"][original]["filename"]
                    settings["source_digest"] = enhancement.content_hash(self.outputs, source, lambda: None)
                    settings["sound_digest"] = self._clip_sound_digest(settings, lambda: None)
                    for previous in self._project_outputs(project["id"]):
                        old = previous["settings"]
                        if (old.get("source_digest") == settings["source_digest"]
                                and old.get("sound_digest") == settings["sound_digest"] and old.get("request") == raw
                                and old.get("title") == title and old.get("enhancement") == settings["enhancement"]):
                            try:
                                out = previous["output"]
                                if enhancement.content_hash(self.outputs, out["filename"], lambda: None) == out.get("sha256"):
                                    self._remember(key, digest, {"id": previous["id"]})
                                    return previous
                            except FileNotFoundError:
                                pass
                            break
            else:
                if set(raw) - {"resolution", "preset", "fps", "quality", "burn", "style", "audio"}:
                    raise ValueError("Unrecognized export settings. Reopen Export.")
                settings = timeline.render_settings(project, self._get, title, self._export_options(raw))
            self._outstanding(1)
            job = self._enqueue("mixdown" if mixdown else "timeline", settings)
            self._remember(key, digest, {"id": job["id"]})
        self.wake.set()
        return job

    def _render_mixdown(self, job_id, settings, stage):
        track = stage / "mix.wav"
        name = "Mix-" + job_id + ".wav"
        self._state(job_id, "encoding")
        self._operation(job_id, "Mixing timeline audio")
        self._workspace_space(WORKING_BYTES)
        try:
            result = media.mix_wav(self.base, settings["tracks"], Fraction(settings["ticks"], settings["clock"]),
                                   track, lambda: self._check(job_id, space=True))
            directory = os.open(self.base / "input", os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                linked = False
                try:
                    with self.transaction():
                        job = self._get(job_id)
                        if job["cancel_requested"] or self.closed.is_set():
                            raise Cancelled
                        os.link(track, name, dst_dir_fd=directory, follow_symlinks=False)
                        linked = True
                        job["output"] = dict(result, file=name)
                        self._finish(job, "completed")
                except BaseException:
                    if linked:
                        self._unlink_owned_link(track, directory, name)
                    raise
            finally:
                os.close(directory)
        finally:
            track.unlink(missing_ok=True)

    def estimate(self, body):
        with self.lock:
            project = self._editable_project(body)
            selected = self._selected_scenes(project, body)
            samples = self._samples()
            historical = []
            count = 0
            playback = sum(scene["length"] / project["canvas"]["fps"] for scene in project["scenes"])
            for index, (scene, status) in enumerate(zip(project["scenes"], self._project_states(project))):
                job = status["job"]
                usable = job and not status["stale"] and job["state"] not in ("failed", "cancelled")
                if (selected and scene["id"] not in selected) or (not selected and usable):
                    continue
                settings = self._scene_settings(
                    project, scene, "previous" if index and scene["reference_strategy"] == "previous_frame" else None,
                )
                count += 1
                sample_key = self._sample_key(settings)
                observed = samples.get(sample_key)
                benchmark = self.benchmarks.get(sample_key)
                if observed or benchmark:
                    historical.append(statistics.median(observed) if observed else benchmark)
            return {"generation_seconds": round(sum(historical)) if len(historical) == count else None,
                    "new_jobs": count, "sampled_jobs": len(historical), "playback_seconds": playback}

    @staticmethod
    def _selected_scenes(project, body):
        explicit = body.get("scene_ids")
        one = body.get("scene_id")
        if explicit is None:
            explicit = [] if one is None else [one]
        elif one is not None or not isinstance(explicit, list) or not 1 <= len(explicit) <= MAX_SCENES:
            raise ValueError("Select one or more scenes.")
        selected = {identifier(value) for value in explicit}
        if len(selected) != len(explicit) or not selected <= {scene["id"] for scene in project["scenes"]}:
            raise FileNotFoundError("One of the selected scenes was not found.")
        return selected

    def generate_project(self, body):
        with self.transaction():
            key, digest, saved = self._existing("generate-project", body)
            if saved:
                return saved
            project = self._editable_project(body)
            selected_ids = self._selected_scenes(project, body)
            jobs = []
            prior = None
            prior_usable = False
            for scene, state in zip(project["scenes"], self._project_states(project)):
                job = state["job"]
                connects = scene["reference_strategy"] == "previous_frame"
                reference = prior if connects else None
                revision = self._revision(project, scene, reference)
                unchanged = bool(job and not state["stale"] and job["settings"].get("revision") == revision)
                usable = unchanged and job["state"] not in ("failed", "cancelled")
                selected = scene["id"] in selected_ids if selected_ids else not usable
                if selected:
                    if usable and job["state"] in ACTIVE:
                        raise Conflict("Cancel the active scene before regenerating it.")
                    if connects and not prior_usable:
                        raise Conflict("Generate the preceding scene before continuing from its final frame.")
                    if scene["reference_strategy"] == "upload" and not scene["reference"]:
                        raise ValueError("Upload a reference for " + (scene["title"] or "the selected scene") + ".")
                    settings = self._scene_settings(project, scene, reference)
                    settings["revision"] = revision
                    self._outstanding(1)
                    job = self._enqueue("video", settings)
                    scene["job_id"] = job["id"]
                    jobs.append(job["id"])
                    usable = True
                prior = scene.get("job_id")
                prior_usable = usable
            result = {"id": project["id"], "jobs": jobs}
            automatic = body.get("auto_assemble", False)
            if type(automatic) is not bool or automatic and selected_ids:
                raise ValueError("Automatic assembly requires the full storyboard.")
            if automatic:
                clips = [s["job_id"] for s in project["scenes"]]
                result["assembly_id"] = self._queue_assembly(project, clips)["id"]
            if jobs or automatic:
                self._save(project)
            self._remember(key, digest, result)
        self.wake.set()
        return result

    def _export_options(self, source):
        if not isinstance(source, dict):
            raise ValueError("Choose valid export settings.")
        preset = source.get("preset", "project")
        resolution = source.get("resolution", 0)
        fps = source.get("fps", 0)
        style = source.get("style", "outline")
        burn = source.get("burn", False)
        quality = source.get("quality", "high")
        if (preset not in ("project", "vertical", "landscape", "square") or type(resolution) is not int
                or resolution not in (0, 720, 1080, 2160) or type(fps) is not int or fps not in (0, 24, 30, 60)
                or style not in ("outline", "boxed", "amber") or type(burn) is not bool
                or quality not in ("high", "compact")):
            raise ValueError("Choose an available MP4 export preset, resolution, quality and frame rate.")
        incoming = source.get("audio", [])
        if not isinstance(incoming, list) or len(incoming) > 4:
            raise ValueError("Add up to four local audio tracks.")
        tracks = []
        for item in incoming:
            if not isinstance(item, dict):
                raise ValueError("Choose an audio file and valid timing.")
            name, kind = safe_name(item.get("file")), item.get("kind")
            volume = item.get("volume", 1)
            if Path(name).suffix.lower() not in media.AUDIO_FORMATS:
                raise ValueError("Choose a supported audio file from Inputs.")
            if kind not in ("narration", "background") or type(volume) not in (int, float) or not 0 <= volume <= 2:
                raise ValueError("Choose a track type and volume between 0 and 200 percent.")
            track = {"file": name, "kind": kind, "volume": volume}
            narration_scope = item.get("narration_scope")
            if narration_scope is not None and kind == "narration":
                track["narration_scope"] = "project" if narration_scope == "project" else identifier(narration_scope)
            for key, default in (("offset_ms", 0), ("trim_ms", 0), ("length_ms", 120000),
                                 ("fade_in_ms", 0), ("fade_out_ms", 0)):
                value = caps.integer(item.get(key, default), key)
                if not 0 <= value <= 120000 or (key == "length_ms" and not value):
                    raise ValueError("Track timing must be between zero and 120 seconds.")
                track[key] = value
            if track["fade_in_ms"] + track["fade_out_ms"] > track["length_ms"]:
                raise ValueError("Audio fades must fit within the selected track length.")
            tracks.append(track)
        return {"preset": preset, "resolution": resolution, "fps": fps, "style": style,
                "burn": burn, "quality": quality, "audio": tracks}

    def _project_edit(self, project):
        options = project.get("export_options")
        captions = []
        base = Fraction(0)
        for scene in project["scenes"]:
            if scene.get("caption"):
                captions.append({"text": scene["caption"], "start_ms": round(base) + scene["caption_start_ms"],
                                 "end_ms": round(base) + scene["caption_end_ms"]})
            base += Fraction(scene["length"] * 1000, project["canvas"]["fps"])
        if options is None and not captions:
            return None
        options = options or self._export_options({})
        if options["fps"] == 60:
            options = {**options, "interpolate": True}
        return {**options, "captions": captions, "crf": 19 if options["quality"] == "high" else 24,
                "playback_ms": round(base)}

    def narrate(self, body, synthesis):
        if not self.execution_slot.acquire(blocking=False):
            raise Conflict("Wait for the current video operation before creating narration.")
        try:
            with self.transaction():
                key, fingerprint, saved = self._existing("narrate", body)
                if saved:
                    return saved
                self._workspace_space(16 * 1024**2, include_queue=True)
            result = synthesis(self.base / "input", body)
            with self.transaction():
                self._remember(key, fingerprint, result)
            return result
        finally:
            self.execution_slot.release()

    def assemble(self, body):
        with self.transaction():
            key, digest, saved = self._existing("assemble", body)
            if saved:
                return self._get(saved["id"])
            project = self._editable_project(body)
            selected = self._selected_scenes(project, body)
            clips, scenes = [], []
            for scene, item in zip(project["scenes"], self._project_states(project)):
                if selected and scene["id"] not in selected:
                    continue
                job = item["job"]
                if not job or item["stale"] or job["state"] != "completed":
                    raise Conflict("Generate every selected scene before assembling this video." if selected else
                                   "Generate every current scene before assembling the final video.")
                clips.append(job["id"])
                scenes.append(scene)
            if selected:
                # The full-film audio clock cannot be reused across omitted intervals. Rebase
                # per-shot captions on a partial copy and retain the original delivery pointer.
                options = project.get("export_options") or self._export_options({})
                excerpt = dict(project, scenes=scenes, title=project["title"][:74] + " · Selection",
                               assembly_id=None, export_options=dict(options, audio=[]))
                job = self._queue_assembly(excerpt, clips)
            else:
                previous = project.get("assembly_id")
                job = self._queue_assembly(project, clips)
                if job["id"] != previous:
                    self._save(project)
            self._remember(key, digest, {"id": job["id"]})
        self.wake.set()
        return job

    def _queue_assembly(self, project, clips):
        """Freeze ordered inputs and delivery settings inside the caller’s project transaction."""
        edit = self._project_edit(project)
        if edit and edit["playback_ms"] > 120100:
            raise ValueError("This export supports projects up to 120 seconds.")
        if project.get("assembly_id"):
            existing = self._get(project["assembly_id"])
            if (existing["settings"]["clips"] == clips and existing["settings"].get("edit") == edit
                    and existing["state"] not in ("cancelled", "failed")):
                return existing
        self._outstanding(1)
        settings = {**project["canvas"], "clips": clips, "title": project["title"], "project_id": project["id"]}
        if edit:
            width, height = settings["output_width"], settings["output_height"]
            ratio_unit = math.gcd(width, height)
            w, h = {"vertical": (9, 16), "landscape": (16, 9), "square": (1, 1)}.get(
                edit["preset"], (width // ratio_unit, height // ratio_unit))
            if edit["resolution"] == 2160 and (
                (w, h) not in ((9, 16), (16, 9)) or edit["playback_ms"] > 30000 or edit["fps"] == 60
            ):
                raise ValueError("4K upscaling supports vertical or landscape projects up to 30 seconds at up to 30 FPS.")
            if edit["fps"] == 60:
                if (w, h) not in ((9, 16), (16, 9)) or edit["playback_ms"] > 30000 or edit["resolution"] > 720 or any(
                    not 9 <= shot["length"] <= 180 for shot in project["scenes"]
                ) or width * height > 832 * 480:
                    raise ValueError("60 FPS interpolation supports short vertical or landscape 480p clips and exports up to 720p.")
            if edit["preset"] != "project" or edit["resolution"]:
                edge = edit["resolution"] or min(width, height)
                factor = max(2, 2 * round(edge / min(w, h) / 2))
                settings.update(output_width=w * factor, output_height=h * factor)
            max_edge = 3840 if edit["resolution"] == 2160 else 2560
            if max(settings["output_width"], settings["output_height"]) > max_edge:
                raise ValueError("Choose a smaller resolution for this aspect ratio.")
            settings.update(fps=edit["fps"] or settings["fps"], edit=edit)
        job = self._enqueue("assembly", settings)
        project["assembly_id"] = job["id"]
        return job

    def _extension_plan(self, body):
        if not self.image_conditioning:
            raise ValueError("Use Continue this shot on a timeline clip and choose a compatible image-conditioned model.")
        source = self._get(body.get("source_id"))
        if source["kind"] not in ("video", "assembly") or source["state"] != "completed" or not source.get("output"):
            raise Conflict("Choose a completed video to extend.")
        original = source["settings"]
        clips = original["clips"].copy() if source["kind"] == "assembly" else [source["id"]]
        if not clips:
            raise ValueError("This export has no linked native frames. Extend a source clip in the timeline.")
        if body.get("replace_last") is True:
            if not original.get("extension_sequence") or len(clips) < 2:
                raise ValueError("Only a completed extension can be regenerated.")
            del clips[-original.get("extension_count", 1):]
        if len(clips) >= MAX_SCENES:
            raise Conflict("This sequence already contains the maximum of 30 clips.")
        tail = self._get(clips[-1])
        if not tail.get("output", {}).get("last_frame_url"):
            raise Conflict("The selected video has no available native final frame.")
        previous = tail["settings"]
        custom = text(body.get("prompt", ""), 2000, "Continuation prompt")
        # Reuse the root description so repeated automatic extensions do not
        # accumulate identical instructions in the next prompt.
        original_prompt = previous.get("original_prompt", previous["prompt"])
        continuity = (" Continue as one uninterrupted shot. Maintain the camera direction and apparent speed, "
                      "framing, light, palette and subject appearance from the provided frame.")
        settings = self._settings({
            **previous, "length": body.get("length", previous["length"]),
            "title": (original["title"][:70] + " · extension"),
            "prompt": custom or original_prompt[:2000 - len(continuity)] + continuity,
            "reference": None, "continue_from": tail["id"], "seed": body.get("seed"),
            "steps": self.capabilities.get("fixed_steps") or 16,
        })
        self._check_dependency(tail, settings)
        settings.update(continue_from=tail["id"], original_prompt=custom or original_prompt, extend_source=source["id"])
        assembly = {key: original[key] for key in ("aspect", "width", "height", "output_width", "output_height", "fps", "title")}
        if original.get("edit"):
            assembly["edit"] = original["edit"]
        target = body.get("target_seconds")
        if "target_seconds" in body and (type(target) is not int or target not in (5, 10, 15)):
            raise ValueError("Choose 5, 10 or 15 additional seconds.")
        count = self._extension_count(settings, target) if target else 1
        if len(clips) + count > MAX_SCENES:
            raise Conflict("Choose a shorter extension to stay within the 30-clip timeline.")
        if count > 1 and original.get("edit"):
            raise ValueError("Extend a source clip before final editing to create a sequence.")
        assembly.update(extension_sequence=True, extension_count=count, clips=clips, extend_source=source["id"])
        return clips, settings, assembly

    @staticmethod
    def _extension_count(settings, target):
        # The encoder may remove one nearly identical boundary frame per join.
        # Choose the closest whole number of qualified runs. Never stretch time.
        return max(1, round(target * settings["fps"] / settings["length"]))

    def estimate_extension(self, body):
        with self.lock:
            clips, settings, assembly = self._extension_plan(body)
            samples = self._samples().get(self._sample_key(settings), [])
            benchmark = self.benchmarks.get(self._sample_key(settings))
            lengths = next(item["frames"] for item in self.capabilities["native_sizes"]
                           if tuple(item["size"]) == (settings["width"], settings["height"]))
            options = []
            for target in (5, 10, 15):
                count = self._extension_count(settings, target)
                if count > 1 and not assembly.get("edit") and len(clips) + count <= MAX_SCENES:
                    options.append({"target_seconds": target, "count": count})
            estimate = statistics.median(samples) if samples else benchmark
            return {"generation_seconds": round(estimate * assembly["extension_count"]) if estimate else None,
                    "sequence_options": options, "clips": len(clips), "frames": settings["length"],
                    "fps": settings["fps"], "qualified_lengths": lengths}

    def extend(self, body):
        with self.transaction():
            key, digest, saved = self._existing("extend-video", body)
            if saved:
                return saved
            clips, settings, assembly = self._extension_plan(body)
            self._outstanding(assembly["extension_count"] + 1)
            appended = []
            for _ in range(assembly["extension_count"]):
                clip = self._enqueue("video", settings)
                appended.append(clip["id"])
                settings = {**settings, "continue_from": clip["id"], "seed": None}
            final = self._enqueue("assembly", {**assembly, "clips": [*clips, *appended]})
            result = {"clip_id": appended[0], "clip_ids": appended, "assembly_id": final["id"]}
            self._remember(key, digest, result)
        self.wake.set()
        return result

    def ambient_loop(self, body):
        with self.transaction():
            key, digest, saved = self._existing("ambient-loop", body)
            if saved:
                return self._get(saved["id"])
            source = self._get(body.get("source_id"))
            repeats = caps.integer(body.get("repeats"), "Loop count")
            output = source.get("output")
            if source["kind"] not in ("video", "assembly") or source["state"] != "completed" or not output:
                raise Conflict("Choose a completed Studio clip or export to repeat.")
            if output.get("vtt_url") and not output.get("burned_captions"):
                raise ValueError("Burn captions into the source video before creating a loop.")
            if not 2 <= repeats or output["duration_seconds"] * repeats > media.MAX_LOOP_SECONDS:
                raise ValueError("Choose at least two repeats and a combined length of up to three hours.")
            estimated_bytes = (output["bytes"] + 65536) * repeats + 32 * 1024**2
            if estimated_bytes > media.MAX_LOOP_BYTES:
                raise ValueError("Choose fewer repeats or use a smaller source export to stay within 4 GiB.")
            if self.db.execute("""
                SELECT 1 FROM jobs WHERE state IN ('queued','preparing','generating','encoding')
                AND json_extract(data, '$.kind')='ambient' LIMIT 1
            """).fetchone():
                raise Conflict("Wait for the current long-form export to finish.")
            self._outstanding(1)
            self._workspace_space(estimated_bytes, include_queue=True)
            settings = {key: source["settings"][key] for key in ("output_width", "output_height", "fps", "title")}
            settings.update(repeats=repeats, ambient_source=source["id"])
            job = self._enqueue("ambient", settings)
            self._remember(key, digest, {"id": job["id"]})
        self.wake.set()
        return job

    def estimate_loop(self, body):
        source_id = body.get("source_id")
        with self.lock:
            source = self._get(source_id)
            if source["kind"] not in ("video", "assembly") or source["state"] != "completed":
                raise Conflict("Choose a completed Studio clip or export to preview its loop cut.")
            if source["output"]["bytes"] > media.MAX_MEDIA_BYTES:
                raise ValueError("Choose a smaller source export for the loop preview.")
        if not self.execution_slot.acquire(blocking=False):
            return {"preview_busy": True}
        try:
            context, _ = self.open_media(source_id, "video")
            with context as stream:
                return media.assess_loop_seam(stream)
        finally:
            self.execution_slot.release()
            self.wake.set()

    def _take(self):
        with self.transaction():
            if self._paused():
                return None
            # A pending parent blocks only its descendants, never an independent shot.
            for row in self.db.execute("SELECT data FROM jobs WHERE state='queued' ORDER BY ordinal").fetchall():
                job = json.loads(row["data"])
                parent = job["settings"].get("continue_from")
                dependencies = job["settings"].get("clips", []) if job["kind"] == "assembly" else [parent] if parent else []
                states = [self._get(dependency)["state"] for dependency in dependencies]
                if any(state in ("failed", "cancelled") for state in states):
                    self._finish(job, "failed", "The preceding clip did not complete. Generate it before retrying this scene.")
                    continue
                if any(state != "completed" for state in states):
                    continue
                job.update(state="preparing", started_at=time.time())
                if job["kind"] == "video" and job["settings"]["seed"] is None:
                    job["settings"]["seed"] = int.from_bytes(os.urandom(4), "big")
                self._put(job)
                return job
        return None

    def _cancelled(self, job_id):
        with self.lock:
            return self.closed.is_set() or self._get(job_id)["cancel_requested"]

    def _check(self, job_id, *, space=False):
        if self._cancelled(job_id):
            raise Cancelled
        if space:
            self._workspace_space(0)

    def _call(self, path, payload=None):
        status, response = self.upstream(
            path, method="POST" if payload is not None else "GET",
            payload=payload, timeout=15,
        )
        if status != 200:
            raise RuntimeError("The video runtime could not complete its request.")
        return response

    def _runtime_queue(self):
        response = self._call("/queue")
        return tuple({item[1] for item in response[key]} for key in ("queue_running", "queue_pending"))

    def _wait_until_idle(self, job_id):
        deadline = time.monotonic() + 1800
        while time.monotonic() < deadline:
            self._check(job_id, space=True)
            try:
                running, queued = self._runtime_queue()
                if not running and not queued:
                    return
            except (OSError, RuntimeError, KeyError, TypeError):
                pass
            self.closed.wait(1)
        raise RuntimeError("The video runtime remained busy. Retry when it is available.")

    def _track_progress(self, job_id, done):
        """ComfyUI reports KSampler steps for the exact submitted prompt ID."""
        try:
            import websocket
        except ImportError:
            return
        connection = None
        try:
            connection = websocket.create_connection(
                f"ws://127.0.0.1:{self.progress_port}/ws?clientId={job_id}",
                timeout=1, http_no_proxy=["127.0.0.1"],
            )
            while not done.is_set() and not self.closed.is_set():
                try:
                    message = connection.recv()
                except websocket.WebSocketTimeoutException:
                    continue
                if not isinstance(message, str) or not message:
                    if not message:
                        return
                    continue
                event = json.loads(message)
                progress = event.get("data") or {}
                if (event.get("type") != "progress" or progress.get("prompt_id") != job_id
                        or str(progress.get("node")) != "3"):
                    continue
                step, total = progress.get("value"), progress.get("max")
                if type(step) is not int or type(total) is not int or not 0 <= step <= total <= 40:
                    continue
                with self.transaction():
                    job = self._get(job_id)
                    if job["state"] == "generating" and not job["cancel_requested"]:
                        job["progress"] = {"step": step, "steps": total}
                        self._put(job)
        except (OSError, ValueError, TypeError, websocket.WebSocketException):
            # A missing progress feed leaves stage-based status available.
            return
        finally:
            if connection is not None:
                connection.close(timeout=0.1)

    def _wait_for_video(self, job_id, stage, expected):
        deadline = time.monotonic() + 1800
        missing_since = None
        while not self.closed.is_set():
            stopping = self._cancelled(job_id)
            try:
                running, queued = self._runtime_queue()
                if (job_id in queued or job_id in running) and (stopping or time.monotonic() > deadline):
                    self._call(f"/api/jobs/{job_id}/cancel", {})
                record = self._call("/history/" + job_id).get(job_id)
            except (OSError, RuntimeError, KeyError, TypeError):
                self.closed.wait(1)
                continue
            if job_id not in running and job_id not in queued:
                if stopping:
                    raise Cancelled
                if record:
                    if record.get("status", {}).get("status_str") != "success":
                        raise RuntimeError("The model failed to generate this clip.")
                    files = [item for group in record.get("outputs", {}).get("47", {}).values() for item in group]
                    raw = next((item for item in files if item.get("type") == "output"
                                and item.get("subfolder") == "creator-staging"
                                and re.fullmatch(re.escape(job_id) + r"_\d+_\.webm", item.get("filename", ""))), None)
                    if raw is None:
                        raise RuntimeError("The model did not return the expected video file.")
                    with media.open_owned(self.base, "output", "creator-staging", raw["filename"]) as source:
                        stage_path = stage / "native.webm"
                        if os.fstat(source.fileno()).st_size > media.MAX_MEDIA_BYTES:
                            raise ValueError("The generated clip exceeded the encoding limit.")
                        with stage_path.open("xb") as target:
                            shutil.copyfileobj(source, target, length=1024**2)
                    (self.base / "output" / "creator-staging" / raw["filename"]).unlink()
                    return (stage_path, (expected["width"], expected["height"]), expected["length"], expected["fps"])
                missing_since = missing_since or time.monotonic()
                if time.monotonic() - missing_since > 20:
                    raise RuntimeError("The generation could not be confirmed. Retry when the runtime is ready.")
            else:
                missing_since = None
            self.closed.wait(0.7)
        raise Cancelled

    def _memory_released(self):
        baseline = self._idle_gpu_mib
        fields = "uuid,memory.used" if baseline else "memory.used"
        lines = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=" + fields, "--format=csv,noheader,nounits"],
            timeout=5, text=True, stderr=subprocess.DEVNULL).splitlines()
        if not baseline:
            return bool(lines) and all(v.strip().isdigit() and int(v) < 2048 for v in lines)
        used = {}
        for line in lines:
            key, _, value = line.partition(",")
            key, value = key.strip(), value.strip()
            if key in used or key not in baseline or not value.isdecimal():
                raise RuntimeError("The workspace GPU readings changed. Retry when all devices are available.")
            used[key] = int(value)
        if used.keys() != baseline.keys():
            raise RuntimeError("A workspace GPU is unavailable.")
        return all(used[uid] <= floor + 64 for uid, floor in baseline.items())

    def _switch(self, job_id, renderer):
        self._wait_until_idle(job_id)
        switching = self.previous_renderer is not None and self.previous_renderer != renderer
        if switching:
            self._operation(job_id, "Switching model")
            if self.previous_renderer == caps.WAN:
                self._operation(job_id, "Releasing resources")
                self._call("/free", {"unload_models": True, "free_memory": True})
        # The resident worker acknowledges /free asynchronously. Short-lived
        # processes must also return their memory before another worker starts.
        # Preserve resident reuse for consecutive jobs on the same engine.
        releasing = switching and self.previous_renderer == caps.WAN
        reusing = self.previous_renderer == renderer == caps.WAN
        if releasing or (self._idle_gpu_mib is not None and not reusing):
            deadline = time.monotonic() + 45
            while True:
                self._check(job_id)
                if self._memory_released():
                    break
                if time.monotonic() > deadline:
                    raise RuntimeError("The previous model is still using GPU memory. Retry after it unloads.")
                self.closed.wait(.5)
        self.previous_renderer = renderer
        self._operation(job_id, "Preparing model")

    def _generate(self, job, stage):
        job_id, settings = job["id"], job["settings"]
        renderer = settings.get("renderer", self.model)
        if renderer not in self.models:
            raise ValueError("This job needs a model no longer available on this workspace.")
        # Recheck persisted intent before model switching. Even a stale or
        # incomplete queued request must never become an independent text shot.
        source = settings.get("continue_from")
        reference = settings.get("reference")
        if settings.get("conditioning_required") or settings.get("handoff") is not None:
            if bool(source) == bool(reference) or (settings.get("handoff") is not None and not source):
                raise ValueError("The reference is missing or ambiguous. Select the shot again.")
        if (reference or source) and not caps.capability(renderer, studio=True)["image_conditioning"]:
            raise ValueError("Choose a model that supports the selected reference.")
        self._switch(job_id, renderer)
        if renderer in (caps.A14B, *caps.A14B_BLACKWELL.values()):
            return self._generate_managed(job_id, settings, stage, "creator_a14b.py")
        input_name = "creator-" + job_id + ".png"
        prepared = self.base / "input" / input_name
        ready_input = False
        progress_done = threading.Event()
        try:
            if settings.get("reference"):
                with media.open_owned(self.references, settings["reference"] + ".png") as source:
                    image = media.decode_reference(source)
            elif settings.get("handoff"):
                self._operation(job_id, "Extracting reference frame")
                handoff = settings["handoff"]
                source = self.get_job(settings["continue_from"])
                index = handoff["index"]
                if (not handoff["converted"] and index in (0, source["output"]["frames"] - 1)
                        and source["output"].get("start_frame_url" if index == 0 else "last_frame_url")):
                    # Retain the original native pixels, including the thin margins
                    # outside the delivery crop, when both canvases match.
                    name = "start-frame.png" if index == 0 else "last-frame.png"
                    with media.open_owned(self.staging, source["id"], name) as stream:
                        image = media.decode_reference(stream)
                    if list(image.size) != handoff["target_native"]:
                        image = self._visible_frame(source, index, lambda: self._check(job_id))
                else:
                    image = self._visible_frame(source, index, lambda: self._check(job_id))
            elif settings.get("continue_from"):
                with media.open_owned(self.staging, settings["continue_from"],
                                      "start-frame.png" if settings.get("endpoint") == "first" else "last-frame.png") as source:
                    image = media.decode_reference(source)
            else:
                image = None
            if image is not None:
                image = timeline.prepare_reference(image, settings)
                with prepared.open("xb") as stream:
                    ready_input = True
                    image.save(stream, format="PNG")
                with (stage / "reference.png").open("xb") as stream:
                    image.save(stream, format="PNG")
            if renderer == creator_wan_i2v.MODEL:
                if not ready_input:
                    raise ValueError("This model needs a reference image.")
                return self._generate_managed(job_id, settings, stage, "creator_wan_i2v.py")
            _, graph = self.workflow({
                **settings, "model_id": renderer, "workflow": "image_to_video" if ready_input else "text_to_video",
                "image_name": input_name if ready_input else None,
            })
            graph["47"]["inputs"]["filename_prefix"] = "creator-staging/" + job_id
            self._state(job_id, "generating")
            self._check(job_id, space=True)
            if self.progress_port:
                threading.Thread(
                    target=self._track_progress, args=(job_id, progress_done), daemon=True,
                ).start()
            try:
                returned = self._call("/prompt", {"prompt": graph, "client_id": job_id, "prompt_id": job_id})
                if returned.get("prompt_id") != job_id:
                    raise RuntimeError("The runtime returned a different job identity.")
            except (OSError, RuntimeError):
                # Submission may have reached ComfyUI. Reconcile this ID
                # against the runtime before any further dispatch.
                pass
            return self._wait_for_video(job_id, stage, settings)
        finally:
            progress_done.set()
            if ready_input:
                prepared.unlink(missing_ok=True)

    def _generate_managed(self, job_id, settings, stage, filename):
        self._state(job_id, "generating")
        self._operation(job_id, "Preparing model")
        self._check(job_id, space=True)
        worker = Path(__file__).with_name(filename)
        deadline = time.monotonic() + 1800
        command = [sys.executable, "-I", "-B", str(worker), str(stage)]
        if filename == "creator_a14b.py":
            command.append(settings.get("renderer", self.model))
        with self._signals(job_id) as (writer, observe), subprocess.Popen(
            command, stdin=subprocess.PIPE, pass_fds=(writer,),
            env={**os.environ, "CREATOR_PROGRESS_FD": str(writer)},
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        ) as process:
            try:
                with process.stdin:
                    process.stdin.write(json_value(settings).encode())
                    process.stdin.flush()
                while process.poll() is None:
                    observe()
                    self._check(job_id, space=True)
                    if time.monotonic() > deadline:
                        raise RuntimeError("The clip took too long to render. Retry the job.")
                    self.closed.wait(1)
                self._check(job_id)
                if process.returncode:
                    if filename == "creator_effects.py":
                        raise RuntimeError("Sound synthesis failed. Check available memory and retry.")
                    if filename == "creator_music.py":
                        raise RuntimeError("Music generation failed. Check available memory and retry.")
                    raise RuntimeError("Wan could not render this clip. Check capacity and retry the job.")
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
        if filename in ("creator_music.py", "creator_effects.py"):
            return
        return stage / "native.mkv", (settings["width"], settings["height"]), settings["length"], settings["fps"]

    @contextmanager
    def _signals(self, job_id):
        # Only known stage bytes cross this pipe. Never forward process logs to the browser.
        stages = {b"L": "Loading weights", b"D": "Initializing distributed execution",
                  b"P": "Encoding prompt and references", b"H": "Generating motion",
                  b"F": "Refining detail", b"V": "Decoding frames", b"M": "Generating music",
                  b"S": "Synthesizing sound", b"A": "Decoding stereo audio", b"C": "Verifying weights"}
        reader, writer = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)
        def observe():
            try:
                code = os.read(reader, 64)[-1:]
            except BlockingIOError:
                return
            if code in stages:
                self._operation(job_id, stages[code])
        try:
            yield writer, observe
        finally:
            os.close(reader)
            os.close(writer)

    def _encoded(self, job_id, count, total):
        with self.transaction():
            job = self._get(job_id)
            if job["cancel_requested"]:
                raise Cancelled
            job["progress"] = {"step": count, "steps": total, "unit": "frames"}
            elapsed = time.time() - job.get("operation_at", job["started_at"])
            if job["settings"].get("enhancement") and elapsed > 0:
                job["progress"].update(throughput=round(count/elapsed, 2),
                                       seconds=round(count/job["settings"]["fps"], 2))
                # Give the first shot time to settle. This only estimates the
                # remaining frame pass. Muxing, validation and publication follow.
                if elapsed >= 5 and 30 <= count < total:
                    job["progress"]["frames_remaining_s"] = math.ceil((total-count)*elapsed/count)
            self._put(job)

    def _operation(self, job_id, label):
        with self.transaction():
            job = self._get(job_id)
            if job["cancel_requested"]:
                raise Cancelled
            job.pop("progress", None)
            job.update(operation=label, operation_at=time.time())
            self._put(job)

    def _state(self, job_id, state):
        with self.transaction():
            job = self._get(job_id)
            if job["cancel_requested"]:
                raise Cancelled
            job["state"] = state
            job.pop("operation", None)
            job.pop("progress", None)
            self._put(job)

    def _insert_result(self, job):
        """Resolve the current anchor by stable ID. A stale edit never loses a finished take."""
        settings = job["settings"]
        project = self._project(settings["project_id"])
        document = project.get("timeline") or dict(schema=1, fps=project["canvas"]["fps"], clips=[], tracks={})
        videos = [c for c in document["clips"] if c["track"] == "video"]
        if settings.get("after"):
            anchor = next((c for c in videos if c["id"] == settings["after"]), None)
            if not anchor:
                raise Conflict("Insertion point changed.")
            if any(anchor.get(k) != v for k, v in settings.get("anchor_edit", {}).items()):
                raise Conflict("Insertion point changed.")
            at = anchor["at"] + anchor["duration"]
        else:
            at = max((c["at"] + c["duration"] for c in videos), default=0)
        output = job["output"]
        offset = 1 if settings.get("duplicate_boundary") else 0
        length = max(1, math.floor((output["frames"] - offset) * document["fps"] / output["fps"] + .5))
        for clip in videos:
            # An incoming dissolve can start before the outgoing clip ends.
            if clip["at"] >= at or (clip["at"] < at < clip["at"] + clip["duration"]):
                clip["at"] += length
        starts = {c["id"]: c["at"] for c in videos}
        for clip in document["clips"]:
            if clip.get("linkedTo") in starts:
                clip["at"] = starts[clip["linkedTo"]]
        document["clips"].append(dict(id=str(uuid.uuid4()), asset=job["id"], track="video", at=at,
                                      duration=length, offset=offset, sourceEnd=output["frames"],
                                      framing=settings.get("framing", "cover")))
        project["timeline"] = timeline.validate(document, self._get)
        self._save(project)

    def _clip_sound_digest(self, settings, check):
        # The imported PCM stem can change independently of the preview MP4.
        tracks = settings["edit"].get("audio", ())
        if tracks:
            return enhancement.content_hash(self.base / "input", tracks[0]["file"], check, sound=True)

    @staticmethod
    def _unlink_owned_link(source, directory, name, source_fd=None):
        try:
            original = os.stat(source, dir_fd=source_fd, follow_symlinks=False)
            current = os.stat(name, dir_fd=directory, follow_symlinks=False)
            if os.path.samestat(original, current):
                os.unlink(name, dir_fd=directory)
        except FileNotFoundError:
            pass

    def _rollback_import(self, job, stage):
        # A failed second publication or database commit must leave neither
        # linked file behind. Never delete a replacement or a pre-existing file.
        uid = identifier(job["id"])
        name = slug(job["settings"]["title"]) + "-" + uid + ".mp4"
        for source, parent, target in (
            (stage / "input" / "source.wav", self.base / "input", "Imported-" + uid + ".wav"),
            (stage / "encoding.mp4", self.outputs, name),
        ):
            try:
                fd = os.open(parent, os.O_DIRECTORY | os.O_NOFOLLOW)
                try:
                    self._unlink_owned_link(source, fd, target)
                finally:
                    os.close(fd)
            except FileNotFoundError:
                pass
        for frame in ("start-frame.png", "last-frame.png", "filmstrip.png"):
            (stage / frame).unlink(missing_ok=True)

    @staticmethod
    def _remove_import_scratch(stage):
        try:
            fd = os.open(stage/"input", os.O_DIRECTORY|os.O_NOFOLLOW)
            try:
                try:
                    os.unlink("source.wav", dir_fd=fd)
                except FileNotFoundError:
                    pass
            finally:
                os.close(fd)
            os.rmdir(stage/"input")
        except FileNotFoundError:
            pass

    def _render_full_hd(self, job, scratch, stage):
        """Only accept the reviewed worker's finished playback without a second video encode."""
        import av

        ident, settings = job["id"], job["settings"]
        mode = settings["clip_mode"]
        spec = self._clip_profiles().get(mode)
        if not spec or spec != settings["clip_profile"] or settings["renderer"] != mode:
            raise Conflict("This Full HD mode changed or is no longer available. Review it in Generate.")
        with self.lock:
            ref = self._asset(settings["reference"])
        with media.open_owned(self.references, ref["id"]+".png") as file:
            raw = file.read(media.MAX_REFERENCE_BYTES+1)
        if len(raw) > media.MAX_REFERENCE_BYTES or hashlib.sha256(raw).hexdigest() != settings["reference_sha256"]:
            raise Conflict("The selected reference changed. Choose it again.")
        def check():
            self._check(ident, space=True)

        check()
        self._switch(ident, mode)
        self._state(ident, "generating")
        # The worker receives only image bytes and approved creative controls, never a path from the browser.
        request = {key:settings[key] for key in ("seed", "fit", "prompt", "negative_prompt", "reference_sha256")}
        with scratch.open("xb") as file:
            receipt = self.clip_worker.render(dict(spec), request, raw, file, check)
        check()
        self._state(ident, "encoding")
        expected = dict(revision=spec["revision"], reference_sha256=settings["reference_sha256"],
                        native_fps=spec["native_fps"], native_size=[1920,1088], interpolation="rife-4.26",
                        scaled=False, interpolated=True, synthesized_frames=225 if mode=="masterpiece" else 360)
        if (not isinstance(receipt, dict) or not expected.items() <= receipt.items()
                or not 0 < scratch.stat().st_size <= media.MAX_MEDIA_BYTES):
            raise ValueError("The generation record does not match the selected mode.")
        started = time.monotonic()
        review = media.ShotReview(media.CameraReview.for_prompt(settings["prompt"], 30))
        strip = media.Filmstrip(450, 30, (1920,1080))
        seen = set()
        with media.open_owned(stage, scratch.name) as file, av.open(file, format="mp4") as clip:
            if len(clip.streams) != 1 or len(clip.streams.video) != 1:
                raise ValueError("Unexpected streams in generated clip.")
            track = clip.streams.video[0]
            track.codec_context.thread_count = 2
            if (track.codec_context.name != "h264" or track.average_rate != 30 or track.frames != 450
                    or not track.duration or track.duration * track.time_base != 15
                    or (track.width, track.height) != (1920,1080)):
                raise ValueError("The Full HD clip is incomplete.")
            for i, frame in enumerate(clip.decode(video=0)):
                check()
                if (frame.pts is None or frame.pts*frame.time_base*30 != i or frame.format.name != "yuv420p"
                        or (frame.width,frame.height) != (1920,1080) or i >= 450):
                    raise ValueError("Invalid Full HD frame or timestamps.")
                h = hashlib.sha256(frame.to_ndarray()).digest()
                if h in seen:
                    raise ValueError("Repeated frames in the Full HD take.")
                seen.add(h)
                review.observe(frame)
                strip.observe(frame, i)
                if i in (0,449):
                    frame.to_image().save(stage/("start-frame.png" if i==0 else "last-frame.png"))
        if len(seen) != 450:
            raise ValueError("Missing frames in generated video.")
        result = dict(expected, width=1920, height=1080, frames=450, fps=30, duration_seconds=15,
                      bytes=scratch.stat().st_size, codec="h264", filmstrip=strip.save(stage/"filmstrip.png"),
                      encode_seconds=0, validation_seconds=round(time.monotonic()-started,3))
        if warnings := review.warnings(30):
            result["review"] = warnings
        return result

    def _process(self, job):
        job_id, settings = job["id"], job["settings"]
        stage = self.staging / job_id
        stage.mkdir(mode=0o700)
        scratch = stage / "encoding.mp4"
        continuity = opening = None
        try:
            self._check(job_id, space=True)
            if job["kind"] in ("music", "effect"):
                return self._render_music(job_id, settings, stage, effect=job["kind"] == "effect")
            if job["kind"] == "mixdown":
                return self._render_mixdown(job_id, settings, stage)
            if job["kind"] == "video":
                if "clip_mode" not in settings:
                    sources = [self._generate(job, stage)]
                continuity = stage / "last-frame.png"
                opening = stage / "start-frame.png"
            elif job["kind"] == "assembly":
                sources = []
                for clip in settings["clips"]:
                    with self.lock:
                        saved = self._get(clip)["output"]
                    path = self.outputs / safe_name(saved["filename"])
                    if path.is_symlink():
                        raise ValueError("A source video is no longer available.")
                    sources.append((path, (saved["width"], saved["height"]), saved["frames"], saved["fps"]))
            self._state(job_id, "encoding")
            edit = settings.get("edit")
            if job["kind"] == "video" and "clip_mode" in settings:
                output = self._render_full_hd(job, scratch, stage)
            elif job["kind"] == "import":
                self._workspace_space(WORKING_BYTES)
                check = lambda: self._check(job_id, space=True)
                progress = lambda n, total: self._encoded(job_id, n, total)
                if settings.get("local_edit"):
                    self._operation(job_id, "Rendering a local edit")
                    output = self._local_take(settings, scratch, stage, check, progress)
                else:
                    self._operation(job_id, "Checking video and audio")
                    output = timeline.import_video(self.base, settings["file"], scratch, stage, check, progress)
                continuity = stage / "last-frame.png"
            elif job["kind"] == "timeline":
                check = lambda: self._check(job_id, space=True)
                sources = []
                details = settings.get("enhancement")
                if details:
                    self._operation(job_id, "Preparing original shots")
                    self._workspace_space(WORKING_BYTES)
                    if details.get("original"):
                        source = settings["sources"][details["original"]]
                        if (enhancement.content_hash(self.outputs, source["filename"], check) != settings["source_digest"]
                                or self._clip_sound_digest(settings, check) != settings.get("sound_digest")):
                            raise ValueError("The original clip changed. Reopen Enhance clip.")
                with (self._enhancement_worker(job_id, settings, check) if details else nullcontext()) as engine:
                    frames = timeline.ordered_frames(settings, self.base, self.outputs, check,
                                                     [engine, *getattr(engine, "additional_lanes", ())])
                    def operation(label):
                        if details and label == "Rendering video and transitions":
                            label = {"combined": "Interpolating motion, upscaling and composing",
                                     "motion": "Interpolating motion and composing",
                                     "spatial": "Upscaling and composing",
                                     "restore": "Reducing noise and composing"}[details["mode"]]
                            if details["restore"] and details["mode"] != "restore":
                                label = "Reducing noise · " + label
                        self._operation(job_id, label)
                    try:
                        output = media.encode_mp4([], scratch, (settings["output_width"], settings["output_height"]),
                            settings["fps"], check, edit=edit, audio_root=self.base,
                            composition=(settings["length"], frames), rgb_composition=True,
                            progress=lambda n, total: self._encoded(job_id, n, total), operation=operation)
                    finally:
                        frames.close()
                if details:
                    if details["mode"] in ("motion","combined") and not engine.metrics["intermediate_frames"]:
                        raise ValueError("No compatible motion intervals. Try a longer moving shot without cuts.")
                    output["enhancement"] = dict(details, metrics=engine.metrics,
                                                 processing_seconds=round(time.time()-job["started_at"], 3))
                    output["sha256"] = enhancement.content_hash(stage, "encoding.mp4", check)
            elif job["kind"] == "ambient":
                with self.lock:
                    saved = self._get(settings["ambient_source"])["output"]
                name = safe_name(saved["filename"])
                output = media.loop_mp4(lambda: media.open_owned(self.outputs, name), scratch,
                                        settings["repeats"], saved, lambda: self._check(job_id, space=True))
            else:
                output = media.encode_mp4(sources, scratch, (settings["output_width"], settings["output_height"]),
                                          settings["fps"], lambda: self._check(job_id, space=True), continuity=continuity,
                                          opening=opening, filmstrip=stage / "filmstrip.png" if opening else None,
                                          camera_prompt=settings.get("prompt") if opening else None,
                                          edit=edit, audio_root=self.base,
                                          trim_boundaries=settings.get("extension_sequence", False) and not edit)
            duplicate = False
            if (settings.get("handoff", {}).get("point") == "last" and settings.get("anchor_edit")
                    and not settings["handoff"]["converted"] and opening):
                self._operation(job_id, "Checking the cut")
                from PIL import ImageChops
                with media.open_owned(stage, "reference.png") as original, media.open_owned(stage, "start-frame.png") as first:
                    a, b = media.decode_reference(original), media.decode_reference(first)
                    duplicate = a.size == b.size and ImageChops.difference(a, b).getbbox() is None
            if settings.get("place") == "insert":
                self._operation(job_id, "Adding take to timeline")
            filename = slug(settings["title"]) + "-" + job_id + ".mp4"
            subtitle_files = {}
            for kind in ("srt", "vtt") if edit and edit.get("captions") else ():
                sidecar = stage / f"captions.{kind}"
                sidecar.write_text(media.subtitle_text(edit["captions"], vtt=kind == "vtt"), encoding="utf-8")
                subtitle_files[kind] = sidecar
            with self.transaction():
                job = self._get(job_id)
                if job["cancel_requested"] or self.closed.is_set():
                    raise Cancelled
                if job["kind"]=="import" and output["source_info"]["audio"]:
                    wav = "Imported-"+job_id+".wav"
                    fd = os.open(self.base/"input",os.O_RDONLY|os.O_NOFOLLOW|os.O_DIRECTORY)
                    try:
                        os.link(stage/"input"/"source.wav",wav,dst_dir_fd=fd,follow_symlinks=False)
                    finally:
                        os.close(fd)
                    output.update(audio_file=wav,exported_audio=True)
                os.link(scratch, self.outputs / filename)
                output.update(filename=filename, url=f"api/creator/media/{job_id}/video")
                for kind, sidecar in subtitle_files.items():
                    os.link(sidecar, self.outputs / (filename.removesuffix(".mp4") + "." + kind))
                    output[f"{kind}_url"] = f"api/creator/media/{job_id}/{kind}"
                if edit:
                    output.update(exported_audio=bool(edit["audio"]), burned_captions=edit["burn"],
                                  interpolated=bool(edit.get("interpolate") or output.get("enhancement", {}).get("metrics", {}).get("intermediate_frames")),
                                  frame_rate_converted=any(source[3] != settings["fps"] for source in sources),
                                  scaled=any(source[1] != (settings["output_width"], settings["output_height"])
                                             for source in sources))
                if job["kind"] == "timeline":
                    output.update(scaled=any((item["width"], item["height"]) !=
                        (output["width"], output["height"]) for item in settings["sources"].values()),
                        frame_rate_converted=any(item["fps"] != settings["fps"] for item in settings["sources"].values()))
                if continuity:
                    output["last_frame_url"] = f"api/creator/media/{job_id}/last-frame"
                    output["start_frame_url"] = f"api/creator/media/{job_id}/start-frame"
                    if output.get("filmstrip"):
                        output["filmstrip"]["url"] = f"api/creator/media/{job_id}/filmstrip"
                if job["kind"] == "import":
                    job["settings"].update(width=output["width"], height=output["height"],
                                           fps=output["fps"], length=output["frames"])
                job["output"] = output
                if duplicate:
                    job["settings"]["duplicate_boundary"] = True
                self._finish(job, "completed")
                if settings.get("place") == "insert":
                    try:
                        self._insert_result(job)
                    except (ValueError, FileNotFoundError):
                        job["placement_notice"] = "Timeline changed. Add the finished take from Media."
                        self._put(job)
        except BaseException:
            if job["kind"] == "import":
                self._rollback_import(job, stage)
            raise
        finally:
            if job["kind"] == "import":
                self._remove_import_scratch(stage)
            scratch.unlink(missing_ok=True)
            (stage / "native.webm").unlink(missing_ok=True)
            (stage / "native.mkv").unlink(missing_ok=True)
            (stage / "captions.srt").unlink(missing_ok=True)
            (stage / "captions.vtt").unlink(missing_ok=True)

    def _run(self):
        while not self.closed.is_set():
            self.wake.clear()
            with self.execution_slot:
                if self.closed.is_set():
                    return
                job = self._take()
                if job is not None:
                    self._execute(job)
            if job is None:
                self.wake.wait(1)

    def _execute(self, job):
        try:
            self._process(job)
        except Exception as error:
            with self.transaction():
                current = self._get(job["id"])
                state = "cancelled" if isinstance(error, Cancelled) else "failed"
                detail = str(error) if type(error) in (RuntimeError, ValueError, Conflict) else (
                    "The workspace file or video could not be processed."
                )
                self._finish(current, state, detail if state == "failed" else None)
