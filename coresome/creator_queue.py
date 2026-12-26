"""One persistent Creator Studio worker inside the rented GPU instance."""

import hashlib
import io
import json
import os
import re
import shutil
import sqlite3
import statistics
import subprocess
import sys
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

if __package__:
    from . import creator_capabilities as caps, creator_media as media, creator_storyboard, creator_storyboard_cpu, creator_wan_i2v
else:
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
    def __init__(self, base: Path, upstream, workflow, *, model=caps.WAN, progress_port=None, start=True):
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
        self.capabilities = caps.capability(model, studio=True)
        self.image_conditioning = self.capabilities["image_conditioning"]
        self.image_required = self.capabilities.get("image_required", False)
        self.benchmarks = {
            caps.WAN: BENCHMARK_SECONDS, caps.A14B: {(832, 480, 49, 20, False): 226.268},
            creator_wan_i2v.MODEL: {(832, 480, 49, 20, True): 282, (480, 832, 49, 20, True): 282},
        }.get(model, {})
        self.progress_port = progress_port
        self.lock = threading.RLock()
        self.execution_slot = threading.Lock()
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
        if not self.image_conditioning:
            raise ValueError("This video model takes text prompts.")
        if source is not None:
            if not isinstance(source, dict) or set(source) != {"folder", "name"}:
                raise ValueError("Choose an existing workspace image.")
            folder = source["folder"]
            if folder not in ("input", "output"):
                raise ValueError("Choose an image from Inputs or Outputs.")
            name = safe_name(source["name"])
            with media.open_owned(self.base, folder, name) as stream:
                image = media.decode_reference(stream)
        else:
            image = media.decode_reference(io.BytesIO(data))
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
                      "stored_width": image.width, "stored_height": image.height, "bytes": path.stat().st_size, "url": f"api/creator/media/{ref_id}/reference"}
            self.db.execute("INSERT INTO references_owned VALUES (?, ?)", (ref_id, json_value(result)))
        return result

    def get_reference(self, ref_id):
        with self.lock:
            return self._asset(ref_id)

    def open_media(self, object_id, kind):
        with self.lock:
            if kind == "reference":
                self._asset(object_id)
                return media.open_owned(self.references, object_id + ".png"), "reference.png"
            job = self._get(object_id)
            output = job.get("output")
            if job["state"] != "completed" or not output:
                raise FileNotFoundError("Video output not found.")
            if kind == "video":
                filename = safe_name(output["filename"])
                return media.open_owned(self.outputs, filename), filename
            if kind in ("last-frame", "prepared") and job["kind"] == "video":
                name = "last-frame.png" if kind == "last-frame" else "reference.png"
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

    def _settings(self, body):
        result = caps.studio_resolution(body, self.model)
        result["prompt"] = text(body.get("prompt", ""), 2000, "Prompt", required=True)
        result["negative_prompt"] = text(body.get("negative_prompt", ""), 2000, "Negative prompt")
        result["title"] = text(body.get("title", "") or result["prompt"][:70], 90, "Title", required=True)
        fixed_steps = self.capabilities.get("fixed_steps")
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
        if not self.image_conditioning and (reference is not None or body.get("continue_from") is not None):
            raise ValueError("This video model takes text prompts.")
        if reference is not None:
            self._asset(reference)
        result.update(steps=steps, seed=seed, fit=mode, reference=reference)
        return result

    def plan_storyboard(self, body):
        if not creator_storyboard_cpu.available():
            raise FileNotFoundError("The local storyboard model is unavailable for this instance.")
        prompt = text(body.get("prompt"), 2000, "Story idea", required=True)
        canvas = caps.studio_resolution(body.get("canvas") or {}, self.model)
        lengths = body.get("lengths")
        if not isinstance(lengths, list) or not 1 <= len(lengths) <= 3:
            raise ValueError("Plan one to three scenes at a time.")
        durations = []
        for length in lengths:
            caps.dimensions(self.model, {**canvas, "length": length}, studio=True)
            durations.append(round(length / canvas["fps"], 4))
        if not self.execution_slot.acquire(blocking=False):
            raise Conflict("Wait for the current video or storyboard generation to finish.")
        try:
            with self.transaction():
                key, digest, saved = self._existing("local-storyboard", body)
                if saved is not None:
                    return saved
            for retry in (False, True):
                proposed = creator_storyboard_cpu.propose(prompt, len(lengths), retry)
                if proposed is None:
                    continue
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
                with self.transaction():
                    self._remember(key, digest, result)
                return result
        finally:
            self.execution_slot.release()
            self.wake.set()
        raise ValueError("The planner returned an incomplete storyboard. Try fewer scenes or a more specific story.")

    def submit(self, body):
        with self.transaction():
            key, digest, saved = self._existing("submit", body)
            if saved:
                return self._get(saved["id"])
            settings = self._settings(body)
            source_id = body.get("continue_from")
            if self.image_required and settings.get("reference") is None and source_id is None:
                raise ValueError("Choose a reference image or a completed clip for image-to-video generation.")
            if source_id is not None and settings.get("reference") is None:
                source = self._get(source_id)
                self._check_dependency(source, settings)
                settings["continue_from"] = source_id
            self._outstanding(1)
            job = self._enqueue("video", settings)
            self._remember(key, digest, {"id": job["id"]})
        self.wake.set()
        return job

    @staticmethod
    def _check_dependency(source, settings):
        if source["kind"] != "video" or source["state"] in ("failed", "cancelled"):
            raise Conflict("Choose a valid source clip for continuation.")
        if any(source["settings"][name] != settings[name] for name in ("width", "height")):
            raise Conflict("Connected scenes must use the same native canvas.")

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
            if job["kind"] == "video":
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
                observations = samples.get(self._sample_key(job["settings"]), [])
                if job["kind"] == "video":
                    benchmark = self.benchmarks.get(self._sample_key(job["settings"]))
                    if observations or benchmark:
                        job["estimated_seconds"] = round(statistics.median(observations) if observations else benchmark)
                        job["estimate_source"] = "workspace" if observations else "qualification"
                jobs.append(job)
            return {"paused": self._paused(), "jobs": jobs,
                    "projects": [{"id": row["id"], "title": json.loads(row["data"])["title"]}
                                 for row in self.db.execute("SELECT id,data FROM projects ORDER BY rowid DESC")]}

    def _project(self, project_id):
        row = self.db.execute("SELECT data FROM projects WHERE id=?", (identifier(project_id),)).fetchone()
        if row is None:
            raise FileNotFoundError("Video project not found.")
        return json.loads(row["data"])

    def _save(self, project):
        project["version"] += 1
        self.db.execute("""
            INSERT INTO projects VALUES (?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET version=excluded.version, data=excluded.data
        """, (project["id"], project["version"], json_value(project)))

    def save_project(self, body):
        with self.transaction():
            key, digest, saved = self._existing("save-project", body)
            if saved:
                return self._project(saved["id"])
            project_id = body.get("id")
            if project_id:
                project = self._project(project_id)
                if body.get("version") != project["version"]:
                    raise Conflict("This project changed in another request. Reload it before saving.")
            else:
                if self.db.execute("SELECT count(*) FROM projects").fetchone()[0] >= MAX_PROJECTS:
                    raise ValueError("This workspace reached the video project limit.")
                project = {"id": str(uuid.uuid4()), "version": 0, "scenes": []}
            canvas = caps.studio_resolution(body.get("canvas") or {}, self.model)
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
                caps.dimensions(self.model, {**canvas, "length": length}, studio=True)
                reference = entry.get("reference") if strategy == "upload" else None
                if reference is not None:
                    self._asset(reference)
                fit = entry.get("fit", "crop")
                if fit not in ("crop", "fit"):
                    raise ValueError("Choose crop or fit for the scene reference.")
                scene.update(id=scene_id, reference_strategy=strategy, reference=reference, fit=fit, length=length,
                             job_id=previous.get(scene_id, {}).get("job_id"))
                scenes.append(scene)
                seen.add(scene_id)
            project.update(title=text(body.get("title", ""), 90, "Project title", required=True),
                           instruction=text(body.get("instruction", ""), 2000, "Story idea"),
                           visual_guide=text(body.get("visual_guide", project.get("visual_guide", "")),
                                             500, "Visual direction"), canvas=canvas, scenes=scenes)
            self._save(project)
            self._remember(key, digest, {"id": project["id"]})
            return project

    def _scene_settings(self, project, scene, prior):
        prompt = "\n".join(filter(None, (scene["visual_prompt"], project.get("visual_guide"),
                                          scene["subject"], scene["environment"],
                                          scene["lighting"], scene["camera"], scene["continuity"])))
        # Per-scene field limits and the shared guide may together exceed the
        # clip prompt cap. Keep the scene action and shared guide first.
        prompt = prompt[:2000]
        result = self._settings({**project["canvas"], "length": scene["length"], "title": scene["title"],
                                 "prompt": prompt, "negative_prompt": scene["negative_prompt"],
                                 "reference": scene["reference"], "fit": scene["fit"],
                                 "steps": self.capabilities.get("fixed_steps") or (16 if scene["reference"] or prior else 20)})
        result.update(project_id=project["id"], scene_id=scene["id"])
        if prior:
            result["continue_from"] = prior
        return result

    def _revision(self, project, scene, prior):
        values = {key: value for key, value in scene.items() if key != "job_id"}
        parts = [project["canvas"], values, prior]
        if project.get("visual_guide"):
            parts.append(project["visual_guide"])
        return hashlib.sha256(json_value(parts).encode()).hexdigest()

    def _project_states(self, project):
        states = []
        prior = None
        prior_stale = False
        for scene in project["scenes"]:
            connects = scene["reference_strategy"] == "previous_frame"
            job = self._get(scene["job_id"]) if scene.get("job_id") else None
            expected = self._revision(project, scene, prior if connects else None)
            stale = bool(job and (job["settings"].get("revision") != expected or (connects and prior_stale)))
            states.append({"job": job, "stale": stale})
            prior = scene.get("job_id")
            prior_stale = stale or not job or job["state"] in ("cancelled", "failed")
        return states

    def project(self, project_id):
        with self.lock:
            project = self._project(project_id)
            states = self._project_states(project)
            for scene, status in zip(project["scenes"], states):
                scene.update(status)
            if project.get("assembly_id"):
                project["assembly"] = self._get(project["assembly_id"])
                project["assembly_stale"] = (
                    any(item["stale"] for item in states)
                    or project["assembly"]["settings"]["clips"] != [s.get("job_id") for s in project["scenes"]]
                )
            return project

    def estimate(self, body):
        with self.lock:
            project = self._project(body.get("id"))
            if body.get("version") != project["version"]:
                raise Conflict("Reload the updated project before review.")
            only = body.get("scene_id")
            if only is not None and only not in {scene["id"] for scene in project["scenes"]}:
                raise FileNotFoundError("Scene not found.")
            samples = self._samples()
            historical = []
            count = 0
            playback = sum(scene["length"] / project["canvas"]["fps"] for scene in project["scenes"])
            for index, (scene, status) in enumerate(zip(project["scenes"], self._project_states(project))):
                job = status["job"]
                usable = job and not status["stale"] and job["state"] not in ("failed", "cancelled")
                if (only and only != scene["id"]) or (only is None and usable):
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

    def generate_project(self, body):
        with self.transaction():
            key, digest, saved = self._existing("generate-project", body)
            if saved:
                return saved
            project = self._project(body.get("id"))
            if body.get("version") != project["version"]:
                raise Conflict("Review the updated project before generating.")
            only = body.get("scene_id")
            if only is not None and only not in {scene["id"] for scene in project["scenes"]}:
                raise FileNotFoundError("Scene not found.")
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
                selected = (only == scene["id"]) if only else not usable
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
            if jobs:
                self._save(project)
            result = {"id": project["id"], "jobs": jobs}
            self._remember(key, digest, result)
        self.wake.set()
        return result

    def assemble(self, body):
        with self.transaction():
            key, digest, saved = self._existing("assemble", body)
            if saved:
                return self._get(saved["id"])
            project = self._project(body.get("id"))
            if body.get("version") != project["version"]:
                raise Conflict("Review the updated project before assembly.")
            clips = []
            for item in self._project_states(project):
                job = item["job"]
                if not job or item["stale"] or job["state"] != "completed":
                    raise Conflict("Generate every current scene before assembling the final video.")
                clips.append(job["id"])
            if project.get("assembly_id"):
                existing = self._get(project["assembly_id"])
                if existing["settings"]["clips"] == clips and existing["state"] not in ("cancelled", "failed"):
                    self._remember(key, digest, {"id": existing["id"]})
                    return existing
            self._outstanding(1)
            job = self._enqueue("assembly", {**project["canvas"], "clips": clips, "title": project["title"],
                                            "project_id": project["id"]})
            project["assembly_id"] = job["id"]
            self._save(project)
            self._remember(key, digest, {"id": job["id"]})
        self.wake.set()
        return job

    def _take(self):
        with self.transaction():
            if self._paused():
                return None
            while row := self.db.execute("SELECT data FROM jobs WHERE state='queued' ORDER BY ordinal LIMIT 1").fetchone():
                job = json.loads(row["data"])
                parent = job["settings"].get("continue_from")
                if parent and self._get(parent)["state"] != "completed":
                    self._finish(job, "failed", "The preceding clip did not complete. Generate it before retrying this scene.")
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

    def _generate(self, job, stage):
        job_id, settings = job["id"], job["settings"]
        self._wait_until_idle(job_id)
        if self.model == caps.A14B:
            return self._generate_managed(job_id, settings, stage, "creator_a14b.py")
        input_name = "creator-" + job_id + ".png"
        prepared = self.base / "input" / input_name
        ready_input = False
        progress_done = threading.Event()
        try:
            if settings.get("reference"):
                with media.open_owned(self.references, settings["reference"] + ".png") as source:
                    image = media.decode_reference(source)
            elif settings.get("continue_from"):
                with media.open_owned(self.staging, settings["continue_from"], "last-frame.png") as source:
                    image = media.decode_reference(source)
            else:
                image = None
            if image is not None:
                image = media.fit_reference(image, (settings["width"], settings["height"]), settings["fit"])
                with prepared.open("xb") as stream:
                    ready_input = True
                    image.save(stream, format="PNG")
                with (stage / "reference.png").open("xb") as stream:
                    image.save(stream, format="PNG")
            if self.model == creator_wan_i2v.MODEL:
                if not ready_input:
                    raise ValueError("This model needs a reference image.")
                return self._generate_managed(job_id, settings, stage, "creator_wan_i2v.py")
            _, graph = self.workflow({
                **settings, "model_id": self.model, "workflow": "image_to_video" if ready_input else "text_to_video",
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
        self._check(job_id, space=True)
        worker = Path(__file__).with_name(filename)
        deadline = time.monotonic() + 1800
        with subprocess.Popen(
            [sys.executable, "-I", "-B", str(worker), str(stage)], stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        ) as process:
            try:
                with process.stdin:
                    process.stdin.write(json_value(settings).encode())
                    process.stdin.flush()
                while process.poll() is None:
                    self._check(job_id, space=True)
                    if time.monotonic() > deadline:
                        raise RuntimeError("The clip took too long to render. Retry the job.")
                    self.closed.wait(1)
                self._check(job_id)
                if process.returncode:
                    raise RuntimeError("Wan could not render this clip. Check capacity and retry the job.")
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
        return stage / "native.mkv", (settings["width"], settings["height"]), settings["length"], settings["fps"]

    def _state(self, job_id, state):
        with self.transaction():
            job = self._get(job_id)
            if job["cancel_requested"]:
                raise Cancelled
            job["state"] = state
            job.pop("progress", None)
            self._put(job)

    def _process(self, job):
        job_id, settings = job["id"], job["settings"]
        stage = self.staging / job_id
        stage.mkdir(mode=0o700)
        scratch = stage / "encoding.mp4"
        try:
            self._check(job_id, space=True)
            if job["kind"] == "video":
                sources = [self._generate(job, stage)]
                continuity = stage / "last-frame.png" if self.image_conditioning else None
            else:
                sources = []
                for clip in settings["clips"]:
                    with self.lock:
                        saved = self._get(clip)["output"]
                    path = self.outputs / safe_name(saved["filename"])
                    if path.is_symlink():
                        raise ValueError("A source video is no longer available.")
                    sources.append((path, (saved["width"], saved["height"]), saved["frames"], saved["fps"]))
                continuity = None
            self._state(job_id, "encoding")
            output = media.encode_mp4(sources, scratch, (settings["output_width"], settings["output_height"]),
                                      settings["fps"], lambda: self._check(job_id, space=True), continuity=continuity)
            filename = slug(settings["title"]) + "-" + job_id + ".mp4"
            with self.transaction():
                job = self._get(job_id)
                if job["cancel_requested"] or self.closed.is_set():
                    raise Cancelled
                os.link(scratch, self.outputs / filename)
                output.update(filename=filename, url=f"api/creator/media/{job_id}/video")
                if continuity:
                    output["last_frame_url"] = f"api/creator/media/{job_id}/last-frame"
                job["output"] = output
                self._finish(job, "completed")
        finally:
            scratch.unlink(missing_ok=True)
            (stage / "native.webm").unlink(missing_ok=True)
            (stage / "native.mkv").unlink(missing_ok=True)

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
