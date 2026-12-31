"""Bounded project transfer. This helper runs only inside an opted-in Creator workspace.

The gateway binds the manifest digest to an authenticated owner. The workspace
also checks the manifest, every media digest and its own capability contract.
Archive data never selects a filesystem path or a destination deployment.
"""
import contextlib
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import time
import uuid
import zipfile

if __package__:
    from . import creator_capabilities as caps, creator_media as media, creator_timeline as timeline
    from . import creator_music, creator_effects
    from .creator_queue import MAX_HISTORY, identifier, json_value, safe_name
else:
    import creator_capabilities as caps
    import creator_media as media
    import creator_timeline as timeline
    import creator_music
    import creator_effects
    from creator_queue import MAX_HISTORY, identifier, json_value, safe_name

MAGIC = b"CORESP01"
HEADER = struct.Struct(">8s64s64sI")
LIMIT = 512 * 1024**2
MANIFEST_LIMIT = 512 * 1024
CHUNK = 1024**2
DIGEST = re.compile("[0-9a-f]{64}")
FIELDS = ("title", "instruction", "visual_guide", "characters", "language", "platform",
          "target_duration", "canvas", "scenes", "export_options")
TYPES = {"clip": ".mp4", "export": ".mp4", "first": ".png", "last": ".png",
         "reference": ".png", "graphic": ".png", "srt": ".srt", "vtt": ".vtt"}


def _copy(source, size, target=None):
    checksum = hashlib.sha256()
    remaining = size
    while remaining:
        block = source.read(min(remaining, CHUNK))
        if not block:
            raise ValueError("Incomplete project media.")
        checksum.update(block)
        if target is not None:
            target.write(block)
        remaining -= len(block)
    return checksum.hexdigest()


def _media_size(kind, size):
    limit = (media.MAX_REFERENCE_BYTES if kind in ("reference", "graphic", "first", "last") else
             media.MAX_AUDIO_BYTES if kind == "audio" else 2**20 if kind in ("srt", "vtt") else media.MAX_MEDIA_BYTES)
    if type(size) is not int or not 1 <= size <= limit:
        raise ValueError("A project file is empty or outside its size limit.")


def _records(q, body, *, package=False):
    source = q._project(body["id"])
    if source["version"] != body.get("version"):
        raise ValueError("Save the current revision before exporting.")
    project = {key: source[key] for key in FIELDS if key in source}
    files, assets, refs = [], [], {}
    size = 0

    def add(kind, opener, **metadata):
        nonlocal size
        with opener() as stream:
            length = os.fstat(stream.fileno()).st_size
            _media_size(kind, length)
            size += length
            if size > LIMIT:
                raise ValueError("Project media exceeds the portable size limit of 512 MiB.")
            assets.append(dict(kind=kind, size=length, sha256=_copy(stream, length), **metadata))
        files.append(opener)
        return len(files) - 1

    included = set()

    def job_files(job, kind):
        included.add(job["id"])
        if job["state"] != "completed" or not job.get("output"):
            raise ValueError("Finish or detach incomplete media before exporting.")
        output = job["output"]
        result = {"file": add(kind, lambda: q.open_media(job["id"], "video")[0]),
                  "settings": job.get("original_settings") or {key: job["settings"].get(key) for key in
                               ("width", "height", "aspect", "length", "steps", "seed", "prompt", "negative_prompt")},
                  "origin": job.get("origin") or {"model": job["settings"].get("renderer", q.model), "started": job.get("started_at"),
                                                  "finished": job.get("finished_at")}}
        if kind == "export":
            if output.get("enhancement"):
                result["enhancement"] = dict(output["enhancement"])
            result["output"] = {field:output[field] for field in ("width","height","fps","frames")}
        for field, role, suffix in (("start_frame_url","first","start-frame"), ("last_frame_url","last","last-frame"),
                                    ("srt_url","srt","srt"), ("vtt_url","vtt","vtt")):
            if output.get(field):
                result[role] = add(role, lambda s=suffix: q.open_media(job["id"], s)[0])
        return result

    for shot, state in zip(project["scenes"], q._project_states(source)):
        job = state["job"]
        shot.pop("job_id", None)
        if job and job["state"] not in ("failed", "cancelled"):
            shot["media"] = {**job_files(job, "clip"), "stale": state["stale"]}
        ref = shot.pop("reference", None)
        if ref:
            if ref not in refs:
                refs[ref] = add("reference", lambda r=ref: q.open_media(r, "reference")[0])
            shot["reference_file"] = refs[ref]
    tracks = (project.get("export_options") or {}).get("audio", [])
    audio = {}
    for track in tracks:
        name = safe_name(track.pop("file"))
        if name not in audio:
            audio[name] = add("audio", lambda n=name: media.open_owned(q.base, "input", n),
                              extension=Path(name).suffix.lower())
        track["asset"] = audio[name]
    if "timeline" in source:
        edit = timeline.validate(source["timeline"], q._get)
        videos, graphics = {}, {}
        def include(old, *, parent=False):
            if old not in videos:
                job = q._get(old)
                record = job_files(job, "export")
                record["title"] = job["settings"].get("title", "Imported media")[:90]
                name = job["output"].get("audio_file")
                if name:
                    name = timeline.filename(name, (".wav",))
                    if name not in audio:
                        audio[name] = add("audio", lambda n=name: media.open_owned(q.base,"input",n), extension=".wav")
                    record["sound_index"] = audio[name]
                if job["output"].get("source_info"):
                    record["source_info"] = job["output"]["source_info"]
                data = record.get("enhancement", {})
                if data.get("original"):
                    if parent:
                        raise ValueError("Restore the original clip before packaging nested enhancements.")
                    data["original_index"] = include(data.pop("original"), parent=True)
                videos[old] = record
            return videos[old]["file"]
        for clip in edit["clips"]:
            if "asset" in clip:
                clip["media_index"] = include(clip.pop("asset"))
            elif "file" in clip:
                name = clip.pop("file")
                graphic = clip["track"] == "overlay"
                bank = graphics if graphic else audio
                if name not in bank:
                    bank[name] = add("graphic" if graphic else "audio", lambda n=name: media.open_owned(q.base,"input",n),
                                     **({} if graphic else {"extension":Path(name).suffix.lower()}))
                clip["input_index"] = bank[name]
        project["composition"] = dict(edit=edit, videos=list(videos.values()))
    # Keep optional audio provenance with the project settings. Older readers
    # already normalize this object and can still play every referenced file.
    history = q._project_outputs(source["id"])
    origins = []
    for job in history:
        if job["kind"] not in ("music", "effect"):
            continue
        name = job["output"]["file"]
        if name in audio:
            engine = creator_effects if job["kind"] == "effect" else creator_music
            settings = job["settings"]
            values = engine.settings(settings)
            if any(settings.get(k) != v for k, v in values.items()):
                raise ValueError("Check the original audio model revision.")
            origins.append(dict(asset=audio[name], kind=job["kind"], settings=values))
    if origins:
        project.setdefault("export_options", {})["generated_audio"] = sorted(origins, key=lambda x:x["asset"])
    latest = next((job for job in history if job["kind"] in ("assembly", "timeline")
                   and not job["output"].get("enhancement", {}).get("original")), None)
    if latest and "composition" in project:
        project["delivery"] = job_files(latest, "export")
    elif source.get("assembly_id"):
        assembly = q._get(source["assembly_id"])
        if assembly["state"] == "completed":
            project["delivery"] = job_files(assembly, "export")
        elif assembly["state"] not in ("cancelled","failed"):
            raise ValueError("Wait for the current export to finish.")
    if package:
        # Include every completed take attached to this project, even unused variants.
        # The signed, editable project format remains unchanged.
        for job in history:
            kind, out = job["kind"], job["output"]
            if kind in ("music", "effect", "mixdown"):
                name = out.get("file")
            elif kind in ("import", "video", "timeline", "assembly", "ambient"):
                if job["id"] not in included:
                    job_files(job, "export" if kind in ("timeline", "assembly", "ambient") else "clip")
                name = out.get("audio_file")
            else:
                continue
            if name and name not in audio:
                name = timeline.filename(name, tuple(media.AUDIO_FORMATS))
                audio[name] = add("audio", lambda n=name: media.open_owned(q.base,"input",n),
                                  extension=Path(name).suffix.lower())
    profile = caps.video_scope(q.model, q.device)
    if len(assets) > 130:
        raise ValueError("A portable project can include up to 130 media files.")
    manifest = json_value({"version": 2 if "composition" in project else 1, "model": q.model, "project": project, "files": assets,
                           "profile": {"gpu": profile.gpu, "count": profile.count,
                                       "weights": dict(profile.caches)}}).encode()
    if len(manifest) > MANIFEST_LIMIT:
        raise ValueError("The project manifest is too large.")
    return manifest, files, assets, size + len(manifest) + HEADER.size


@contextlib.contextmanager
def _directory(root, *parts):
    flags = os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY
    fd = os.open(root, flags)
    try:
        for part in parts:
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def _create(fd, name, rollback):
    file = os.open(name, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600, dir_fd=fd)
    inode = os.fstat(file).st_ino

    def clean():
        with contextlib.suppress(FileNotFoundError):
            if os.stat(name, dir_fd=fd, follow_symlinks=False).st_ino == inode:
                os.unlink(name, dir_fd=fd)
    rollback.callback(clean)
    return os.fdopen(file, "wb")


def _envelope(body):
    fields = body.get("digest"), body.get("seal")
    if not all(isinstance(value, str) and DIGEST.fullmatch(value) for value in fields):
        raise ValueError("This project requires an account receipt.")
    return fields


def image_references(q, body, read_index, *, inspect):
    """Extract selected signed PNGs into this rental only, with no scheduler or source workspace access."""
    name = body.get("file")
    if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9. _-]{0,169}\.csproject", name):
        raise ValueError("Choose an Image Studio project in Inputs.")
    with media.open_owned(q.base, "input", name) as stream:
        project, files, _, total = read_index(stream, body)
        positions = {}
        for digest, size in files:
            positions[digest] = stream.tell(), size
            if _copy(stream, size) != digest:
                raise ValueError("Project media changed. Upload the original file.")
        if stream.read(1):
            raise ValueError("Unexpected project data.")
        images = project["assets"]
        allowed = {i for i, a in enumerate(images) if positions[a["src"]][1] <= media.MAX_REFERENCE_BYTES
                   and max(a["width"],a["height"]) <= media.MAX_IMAGE_EDGE}
        if inspect:
            return dict(title=project["title"], bytes=total, skipped=len(images)-len(allowed),
                        images=[dict(index=i, name=images[i]["name"], width=images[i]["width"],
                                     height=images[i]["height"]) for i in sorted(allowed)])
        picks = body.get("images")
        if (body.get("confirm") is not True or not isinstance(picks, list) or not 1 <= len(picks) <= 8 or
                any(type(i) is not int or i not in allowed for i in picks) or len(set(picks)) != len(picks)):
            raise ValueError("Choose up to eight eligible Image Studio assets.")
        selected = {images[i]["src"]:images[i] for i in picks}
        names = []
        with q.lock, _directory(q.base, "input") as directory, contextlib.ExitStack() as rollback:
            q._workspace_space(sum(positions[d][1] for d in selected), include_queue=True)
            for digest, asset in selected.items():
                offset, size = positions[digest]
                stream.seek(offset)
                raw = stream.read(size)
                if len(raw) != size or hashlib.sha256(raw).hexdigest() != digest:
                    raise ValueError("The selected image changed. Check the original file.")
                import io
                from PIL import Image
                with Image.open(io.BytesIO(raw), formats=["PNG"]) as image:
                    if image.size != (asset["width"],asset["height"]) or image.n_frames != 1:
                        raise ValueError("Check the original image size.")
                    image.load()
                target = "ImageStudio-"+digest+".png"
                try:
                    with media.open_owned(q.base, "input", target) as old:
                        if os.fstat(old.fileno()).st_size != size or _copy(old,size) != digest:
                            raise ValueError("A different file uses this name. Rename it in Inputs first.")
                except FileNotFoundError:
                    with _create(directory, target, rollback) as file:
                        file.write(raw)
                names.append(target)
            rollback.pop_all()
        return dict(files=names)


def export_media(q, body, *, prepare=False):
    """Output-only ZIP. No paths, prompts, receipts, settings or customer identifiers in the index."""
    with q.lock:
        raw, files, assets, total = _records(q, body, package=True)
        if not files:
            raise ValueError("Add media to this project first.")
        digest = hashlib.sha256(b"video-media-zip-v1\0"+raw).hexdigest()
        if prepare:
            return dict(digest=digest, bytes=sum(e["size"] for e in assets), files=len(files))
        if _envelope(body)[0] != digest:
            raise ValueError("Project media changed. Review the current version and try again.")
        # Bounded central directory and index. No compression of encoded media.
        q._workspace_space(total+1024**2, include_queue=True)
        with _directory(q.base, "output") as output:
            fd = os.open(".", os.O_TMPFILE | os.O_RDWR, 0o600, dir_fd=output)
            with os.fdopen(fd, "w+b") as target:
                index = []
                with zipfile.ZipFile(target, "w", allowZip64=False) as package:
                    for n, (opener, entry) in enumerate(zip(files, assets, strict=True), 1):
                        role = entry["kind"]
                        if role == "audio":
                            ext = entry["extension"]
                            if ext not in media.AUDIO_FORMATS:
                                raise ValueError("Unsupported audio type.")
                        else:
                            ext = TYPES[role]
                        member = f"{n:03d}-{role}{ext}"
                        with opener() as source, package.open(zipfile.ZipInfo(member), "w") as stream:
                            if _copy(source, entry["size"], stream) != entry["sha256"] or source.read(1):
                                raise ValueError("Media changed during export.")
                        index.append(dict(file=member, bytes=entry["size"], sha256=entry["sha256"]))
                    package.writestr(zipfile.ZipInfo("index.json"), json.dumps(index, indent=2)+"\n")
                target.flush()
                size = target.tell()
                if size > LIMIT + 1024**2:
                    raise ValueError("Archive exceeds the project size limit.")
                target.seek(0)
                checksum = _copy(target, size)
                name = "media-"+checksum+".zip"
                os.fsync(fd)
                try:
                    os.link(f"/proc/self/fd/{fd}", name, dst_dir_fd=output, follow_symlinks=True)
                    os.fsync(output)
                except FileExistsError:
                    with media.open_owned(q.base,"output",name) as previous:
                        if _copy(previous, size) != checksum or previous.read(1):
                            raise ValueError("The previous archive changed. Move it before exporting again.")
                return dict(filename=name, bytes=size, files=len(index))


def export(q, body, *, prepare=False):
    with q.lock:
        raw, files, assets, size = _records(q, body)
        digest = hashlib.sha256(raw).hexdigest()
        if prepare:
            return dict(digest=digest, bytes=size, files=len(files))
        expected, seal = _envelope(body)
        if expected != digest:
            raise ValueError("Project changed. Review the current version and export again.")
        name = "project-" + digest + ".csproject"
        with _directory(q.base, "output") as output:
            try:
                with media.open_owned(q.base, "output", name) as previous:
                    _read(previous, body)
                return dict(filename=name, bytes=size)
            except FileNotFoundError:
                pass
            q._workspace_space(size, include_queue=True)
            # Linux encrypted ext4. An anonymous inode is reclaimed even on
            # process death. Publish the exact completed inode, never overwrite.
            fd = os.open(".", os.O_TMPFILE | os.O_WRONLY, 0o600, dir_fd=output)
            with os.fdopen(fd, "wb") as target:
                target.write(HEADER.pack(MAGIC, digest.encode(), seal.encode(), len(raw)))
                target.write(raw)
                for opener, entry in zip(files, assets):
                    with opener() as source:
                        if _copy(source, entry["size"], target) != entry["sha256"] or source.read(1):
                            raise ValueError("Source media changed while writing the project.")
                target.flush()
                os.fsync(target.fileno())
                os.link(f"/proc/self/fd/{fd}", name, dst_dir_fd=output, follow_symlinks=True)
                os.fsync(output)
        return dict(filename=name, bytes=size)


def _read(stream, body):
    digest, seal = _envelope(body)
    header = stream.read(HEADER.size)
    if len(header) != HEADER.size:
        raise ValueError("Truncated project header.")
    magic, fingerprint, receipt, length = HEADER.unpack(header)
    if (magic, fingerprint, receipt) != (MAGIC, digest.encode(), seal.encode()) or length > MANIFEST_LIMIT:
        raise ValueError("Project header does not match the reviewed manifest.")
    raw = stream.read(length)
    if len(raw) != length or hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("Invalid project manifest checksum.")
    try:
        manifest = json.loads(raw)
    except RecursionError as exc:
        raise ValueError("Too many nested project fields.") from exc
    if (not isinstance(manifest, dict) or set(manifest) != {"version","model","profile","project","files"}
            or type(manifest["version"]) is not int or manifest["version"] not in (1, 2)
            or not isinstance(manifest["model"], str) or manifest["model"] not in {s.renderer for s in caps.VIDEO_SCOPES}
            or not isinstance(manifest["files"], list) or len(manifest["files"]) > 130
            or not isinstance(manifest["project"], dict)
            or ("composition" in manifest["project"]) != (manifest["version"] == 2)
            or set(manifest["project"]) - set(FIELDS) - {"delivery", "composition"}):
        raise ValueError("Unsupported portable project schema.")
    if not isinstance(manifest["profile"], dict):
        raise ValueError("Invalid source generation profile.")
    scope = caps.video_scope(manifest["model"], manifest["profile"].get("gpu"))
    if manifest["profile"] != dict(gpu=scope.gpu, count=scope.count, weights=dict(scope.caches)):
        raise ValueError("The source generation profile requires a migration review.")
    total = 0
    for entry in manifest["files"]:
        if (not isinstance(entry, dict) or entry.get("kind") not in (*TYPES, "audio")
                or set(entry) != ({"kind","size","sha256","extension"} if entry["kind"] == "audio" else {"kind","size","sha256"})
                or not isinstance(entry["sha256"], str) or not DIGEST.fullmatch(entry["sha256"])
                or not isinstance(entry.get("extension", ".wav"), str)
                or entry.get("extension", ".wav") not in media.AUDIO_FORMATS):
            raise ValueError("Unsupported portable media entry.")
        _media_size(entry["kind"], entry["size"])
        total += entry["size"]
        if total > LIMIT:
            raise ValueError("Project exceeds the media budget.")
        entry["offset"] = stream.tell()
        if _copy(stream, entry["size"]) != entry["sha256"]:
            raise ValueError("Media checksum failed. No media was imported.")
    if stream.read(1):
        raise ValueError("Unexpected trailing content.")
    return manifest, total


def _check_audio(fd, name):
    """Use only the project's local decoders. Reject unbounded or mixed streams."""
    import av
    with os.fdopen(os.open(name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=fd), "rb") as source:
        with av.open(source, format=media.AUDIO_FORMATS[Path(name).suffix],
                     options={"enable_drefs":"0", "protocol_whitelist":"pipe"}) as audio:
            if len(audio.streams) != 1 or len(audio.streams.audio) != 1:
                raise ValueError("Expected one audio stream.")
            track = audio.streams.audio[0]
            track.codec_context.thread_count = 1
            if not (1 <= track.codec_context.channels <= 8 and 8000 <= track.codec_context.rate <= 192000):
                raise ValueError("Unsupported channel count or sample rate.")
            samples = 0
            for frame in audio.decode(audio=0):
                samples += frame.samples
                if frame.sample_rate != track.codec_context.rate or samples > 600 * track.codec_context.rate:
                    raise ValueError("Choose a portable audio track up to 10 minutes long.")
            if not samples:
                raise ValueError("Empty audio track.")
            return samples, track.codec_context.rate, track.codec_context.channels


def _check_video(fd, name, settings, *, delivery=False):
    import av
    with os.fdopen(os.open(name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=fd), "rb") as source:
        with av.open(source, format="mov", options={"enable_drefs":"0", "protocol_whitelist":"pipe"}) as video:
            audio = video.streams.audio
            if len(video.streams) != 1 + len(audio) or len(video.streams.video) != 1 or len(audio) > int(delivery):
                raise ValueError("Unexpected streams in portable video.")
            duration = Fraction(settings["length"], settings["fps"])
            if audio and (audio[0].codec_context.name != "aac" or audio[0].duration is None or
                          abs(float(audio[0].duration * audio[0].time_base - duration)) > 0.05):
                raise ValueError("The export audio is out of sync.")
            track = video.streams.video[0]
            track.codec_context.thread_count = 2
            if track.duration is None or track.duration * track.time_base != duration:
                raise ValueError("Unexpected video duration.")
            width, height = settings["output_width"], settings["output_height"]
            if (track.codec_context.name != "h264" or (track.codec_context.width,track.codec_context.height) != (width,height)
                    or track.average_rate != settings["fps"]):
                raise ValueError("Clip format does not match this canvas.")
            count = 0
            for frame in video.decode(video=0):
                count += 1
                if count > settings["length"] or (frame.width,frame.height) != (width,height) or frame.pts is None or (
                    frame.pts * frame.time_base != Fraction(count - 1, settings["fps"])
                ):
                    raise ValueError("Invalid clip frames.")
            if count != settings["length"]:
                raise ValueError("Incomplete clip.")


def restore(q, body, *, inspect=False):
    name = safe_name(body.get("file"))
    if not name.endswith(".csproject"):
        raise ValueError("Choose a Creator Studio project.")
    with media.open_owned(q.base, "input", name) as source:
        manifest, total = _read(source, body)
        with q.lock:
            return _restore(q, source, body, manifest, total, inspect)


def _restore(q, source, body, manifest, total, inspect):
    project, files = manifest["project"], manifest["files"]
    scenes = project.get("scenes")
    if not isinstance(scenes, list) or not 1 <= len(scenes) <= 30 or not all(isinstance(s, dict) for s in scenes):
        raise ValueError("Invalid scene list.")
    canvas = project.get("canvas")
    if not isinstance(canvas, dict) or caps.studio_resolution(canvas, manifest["model"], device=manifest["profile"]["gpu"]) != canvas:
        raise ValueError("Native canvas or frame rate differs. Keep the original and choose a matching workspace.")
    notices = []
    # The editor's default for *new* scenes is independent of every saved take.
    # Compare both renderers' complete canvas contracts except for that preference.
    destination = caps.studio_resolution({k:v for k,v in canvas.items() if k != "length"}, q.model, device=q.device)
    if {**canvas, "length":destination["length"]} != destination:
        raise ValueError("Native canvas or frame rate differs. Keep the original and choose a matching workspace.")
    allowed = next(item["frames"] for item in q.capabilities["native_sizes"]
                   if tuple(item["size"]) == (canvas["width"], canvas["height"]))
    if canvas["length"] not in allowed:
        notices.append(f"New scenes default to {destination['length']} frames here instead of {canvas['length']}. "
                       "Saved scene lengths and media stay unchanged.")
        project["canvas"] = canvas = destination
    used = set()

    def asset(index, kind):
        if type(index) is not int or not 0 <= index < len(files) or files[index]["kind"] != kind:
            raise ValueError("Invalid media reference.")
        used.add(index)
        return files[index]

    def referenced(item, kind):
        optional = {"first", "last", "stale"} if kind == "clip" else {"srt", "vtt", "output", "enhancement"}
        if (not isinstance(item, dict) or set(item) - {"file","origin","settings"} - optional
                or not isinstance(item.get("settings"), dict) or not isinstance(item.get("origin"), dict)
                or item["origin"].get("model") not in tuple(s.renderer for s in caps.VIDEO_SCOPES)
                or type(item.get("stale", False)) is not bool):
            raise ValueError("Invalid clip metadata.")
        if "enhancement" in item:
            data = item["enhancement"]
            if (not isinstance(data, dict) or "original" in data or len(json_value(data)) > 16384
                    or data.get("mode") not in ("motion","spatial","combined","restore")
                    or not isinstance(data.get("models"), list) or not all(isinstance(m, dict) for m in data["models"])
                    or not isinstance(data.get("sources"), list) or not all(isinstance(s, dict) for s in data["sources"])
                    or any(data.get(k) != item.get("output", {}).get(k) for k in ("width","height","fps"))
                    or ("original_index" in data and type(data["original_index"]) is not int)):
                raise ValueError("Invalid enhancement provenance.")
        asset(item.get("file"), kind)
        for part in ("first", "last", "srt", "vtt"):
            if part in item:
                asset(item[part], part)

    for index, scene in enumerate(scenes):
        identifier(scene.get("id"))
        if type(scene.get("length")) is not int:
            raise ValueError("Every scene requires a native frame count.")
        caps.dimensions(q.model, {**canvas,"length":scene["length"]}, studio=True, device=q.device)
        if scene.get("reference") or scene.get("job_id"):
            raise ValueError("External references are not allowed.")
        if "media" in scene:
            referenced(scene["media"], "clip")
        if "reference_file" in scene:
            asset(scene["reference_file"], "reference")
        if scene.get("reference_strategy") != "none" and not q.image_conditioning:
            raise ValueError("This project requires an image-conditioned workspace.")
        if q.image_required and scene.get("reference_strategy") == "none":
            notices.append(f"Scene {index+1} needs an image for a new render. Existing clips stay in the timeline.")
            scene["reference_strategy"] = "previous_frame" if index else "upload"
    if "delivery" in project:
        referenced(project["delivery"], "export")
        if "original_index" in project["delivery"].get("enhancement", {}):
            raise ValueError("An individual clip cannot replace the project delivery.")
        spec = project["delivery"].get("output")
        if (not isinstance(spec, dict) or set(spec) != {"width","height","frames","fps"}
                or not all(type(n) is int and n > 0 for n in spec.values())
                or max(spec["width"],spec["height"]) > 3840 or spec["width"]*spec["height"] > 3840*2160
                or spec["fps"] > 60 or spec["frames"] > spec["fps"] * (timeline.LIMIT if "composition" in project else 180)):
            raise ValueError("Invalid export dimensions or playback duration.")
    options = project.get("export_options")
    if options is None:
        options = {}
    if not isinstance(options, dict) or not isinstance(options.get("audio", []), list):
        raise ValueError("Invalid project export settings.")
    for track in options.get("audio", []):
        if not isinstance(track, dict) or "file" in track:
            raise ValueError("Invalid audio metadata.")
        asset(track.get("asset"), "audio")
    composition = project.pop("composition", None)
    mapped, sources, inputs_by_clip = {}, {}, {}
    if manifest.get("version") == 2:
        if (not isinstance(composition, dict) or set(composition) != {"edit","videos"}
                or not isinstance(composition["videos"], list) or not isinstance(composition["edit"], dict)
                or not isinstance(composition["edit"].get("clips"), list)):
            raise ValueError("Invalid timeline manifest.")
        decode_seconds = 0
        for record in composition["videos"]:
            if not isinstance(record,dict) or not isinstance(record.get("title"), str) or len(record["title"]) > 90:
                raise ValueError("Invalid source description.")
            referenced({k:v for k,v in record.items() if k not in ("title","first","last","sound_index","source_info")}, "export")
            if "sound_index" in record and asset(record["sound_index"],"audio")["extension"]!=".wav":
                raise ValueError("Invalid source sound.")
            if "source_info" in record:
                info = record["source_info"]
                if (not isinstance(info,dict) or info.get("codec") not in ("vp8","vp9","h264")
                        or info.get("container") not in ("mov","mp4","webm") or len(json_value(info))>512
                        or type(info.get("audio")) is not bool or info["audio"] != ("sound_index" in record)
                        or (info["audio"] and info.get("audio_codec") not in ("aac","opus","vorbis","pcm_s16le"))
                        or not all(type(v) in (str,int,bool) for v in info.values())):
                    raise ValueError("Invalid source video details.")
            for part in ("first","last"):
                if part in record:
                    asset(record[part],part)
            spec_media = record.get("output")
            if (not isinstance(spec_media,dict) or set(spec_media) != {"width","height","frames","fps"}
                    or not all(type(v) is int and v > 0 for v in spec_media.values())
                    or max(spec_media["width"],spec_media["height"]) > 3840
                    or spec_media["width"]*spec_media["height"] > 3840*2160
                    or spec_media["fps"] > 60 or spec_media["frames"] > spec_media["fps"]*timeline.LIMIT
                    or record["file"] in mapped):
                raise ValueError("Invalid timeline media properties.")
            decode_seconds += spec_media["frames"]/spec_media["fps"]
            if decode_seconds > 900:
                raise ValueError("Portable video sources exceed fifteen minutes.")
            new = mapped[record["file"]] = str(uuid.uuid4())
            sources[new] = dict(id=new,kind="import",state="completed",output=spec_media)
        edit = composition["edit"]
        referenced_videos = set()
        for clip in edit["clips"]:
            if not isinstance(clip,dict) or "asset" in clip or "file" in clip:
                raise ValueError("External timeline references are not allowed.")
            if "input_index" in clip:
                index = clip.pop("input_index")
                graphic = clip.get("track") == "overlay"
                if not graphic and clip.get("track") not in timeline.SOUND:
                    raise ValueError("Invalid input track.")
                info = asset(index,"graphic" if graphic else "audio")
                inputs_by_clip[identifier(clip.get("id"))] = index
                clip["file"] = "input" + info.get("extension", ".png")
            if "media_index" in clip:
                index = clip.pop("media_index")
                if (type(index) is not int or index not in mapped or "file" in clip
                        or clip.get("track") not in ("video","overlay")):
                    raise ValueError("Unknown timeline video.")
                clip["asset"] = mapped[index]
                referenced_videos.add(index)
        records = {r["file"]:r for r in composition["videos"]}
        for index in tuple(referenced_videos):
            data = records[index].get("enhancement", {})
            if "original_index" in data:
                parent = data["original_index"]
                if parent not in mapped or "enhancement" in records[parent]:
                    raise ValueError("The original clip is missing or derived.")
                referenced_videos.add(parent)
        if referenced_videos != set(mapped):
            raise ValueError("Unused timeline video.")
        edit = timeline.validate(edit, sources.__getitem__)
    generated = {}
    origins = options.pop("generated_audio", [])
    if not isinstance(origins, list) or len(origins) > len(files):
        raise ValueError("Invalid generated audio list.")
    for entry in origins:
        if (not isinstance(entry, dict) or set(entry) != {"asset", "kind", "settings"}
                or type(entry["asset"]) is not int or entry["asset"] not in used
                or entry["asset"] in generated or entry["kind"] not in ("music", "effect")
                or not isinstance(entry["settings"], dict) or type(entry["settings"].get("seed")) is not int):
            raise ValueError("Invalid generated audio record.")
        engine = creator_effects if entry["kind"] == "effect" else creator_music
        values = engine.settings(entry["settings"])
        info = asset(entry["asset"], "audio")
        if (entry["settings"] != values or info["extension"] != ".wav"
                or info["size"] != values["seconds"] * 48000 * 4 + 44):
            raise ValueError("Generated audio metadata does not match the recorded take.")
        generated[entry["asset"]] = (entry["kind"], values)
    if len(used) != len(files):
        raise ValueError("Unreferenced project files.")
    if manifest["model"] != q.model:
        notices.insert(0, "Different renderer. New clips use this instance's qualified settings.")
    state_key = "portable:" + body["digest"]
    saved = q.db.execute("SELECT value FROM state WHERE name=?", (state_key,)).fetchone()
    existing = bool(saved and q.db.execute("SELECT 1 FROM projects WHERE id=?", (saved[0],)).fetchone())
    if inspect:
        if existing:
            notices.insert(0, "Already imported. Open the existing project without copying any files.")
        else:
            q._workspace_space(total, include_queue=True)
        return {"title": str(project.get("title",""))[:90], "model":manifest["model"], "scenes":len(scenes),
                "bytes":total, "notices":notices, "existing":existing}
    if body.get("confirm") is not True:
        raise ValueError("Review and confirm the project import.")
    if existing:
        return {"id": saved[0], "existing": True}
    q._workspace_space(total, include_queue=True)
    additions = sum("media" in s for s in scenes) + int("delivery" in project) + len(mapped) + len(generated)
    if q.db.execute("SELECT count(*) FROM jobs").fetchone()[0] + additions > MAX_HISTORY:
        raise ValueError("Generation history is full.")
    with contextlib.ExitStack() as directories, contextlib.ExitStack() as rollback:
        inputs, outputs, references, staging = [directories.enter_context(_directory(q.workspace, *path)) for path in
          ((q.base.name, "input"), (q.base.name, "output","creator-studio"), (q.private.name,"references"), (q.private.name,"staging"))]
        copied = {}

        def put(index, fd, filename):
            if index in copied:
                raise ValueError("A media record cannot be attached twice.")
            entry = files[index]
            with _create(fd, filename, rollback) as target:
                source.seek(entry["offset"])
                if _copy(source, entry["size"], target) != entry["sha256"]:
                    raise ValueError("Media changed during import.")
            copied[index] = filename

        def verify_image(fd, filename):
            with os.fdopen(os.open(filename,os.O_NOFOLLOW|os.O_RDONLY,dir_fd=fd),"rb") as file:
                return media.decode_reference(file).size

        with q.transaction():
            for i, entry in enumerate(files):
                if entry["kind"] == "audio":
                    prefix = ("Soundtrack" if generated[i][0] == "music" else "Effect") if i in generated else "audio"
                    put(i, inputs, prefix + "-" + str(uuid.uuid4()) + entry["extension"])
                    decoded = _check_audio(inputs, copied[i])
                    if i in generated and decoded != (generated[i][1]["seconds"] * 48000, 48000, 2):
                        raise ValueError("Unexpected generated audio format.")
                if entry["kind"] == "graphic":
                    put(i, inputs, "overlay-" + str(uuid.uuid4()) + ".png")
                    verify_image(inputs, copied[i])
                if entry["kind"] == "reference":
                    if q.db.execute("SELECT count(*) FROM references_owned").fetchone()[0] >= 1000:
                        raise ValueError("The reference library is full.")
                    ref = str(uuid.uuid4())
                    put(i, references, ref+".png")
                    w,h = verify_image(references, copied[i])
                    q.db.execute("INSERT INTO references_owned VALUES (?,?)", (ref,json_value(dict(
                        id=ref,name="Imported reference",category="general",stored_width=w,stored_height=h,width=w,height=h,
                        bytes=entry["size"],url=f"api/creator/media/{ref}/reference"))))
            for track in (project.get("export_options") or {}).get("audio", []):
                track["file"] = copied[track.pop("asset")]
            records = []
            for scene in scenes:
                records.append(scene.pop("media", None))
                if "reference_file" in scene:
                    scene["reference"] = copied[scene.pop("reference_file")][:-4]
            restored = q.save_project({**project, "request_id":str(uuid.uuid4())}, _in_transaction=True)
            # Completed history only. An import never queues inference or grants
            # access to a model on the receiving workspace.
            for index, (kind, values) in generated.items():
                job_id = str(uuid.uuid4())
                title = ("Soundtrack" if kind == "music" else "Effect") + " · " + values["prompt"][:58]
                job = dict(id=job_id, kind=kind, state="completed", imported=True, created_at=time.time(),
                           finished_at=None, settings=dict(values, title=title, project_id=restored["id"]),
                           output=dict(file=copied[index], duration_seconds=values["seconds"], sample_rate=48000, channels=2))
                q.db.execute("INSERT INTO jobs(id,state,data) VALUES (?,?,?)", (job_id,"completed",json_value(job)))
            prior = None
            for shot, record in zip(restored["scenes"], records):
                if not record:
                    prior = None
                    continue
                job_id = str(uuid.uuid4())
                filename = "import-" + job_id + ".mp4"
                put(record["file"], outputs, filename)
                settings = q._scene_settings(restored, shot, prior if shot["reference_strategy"] == "previous_frame" else None)
                _check_video(outputs, filename, settings)
                if not record.get("stale"):
                    settings["revision"] = q._revision(restored, shot, prior if shot["reference_strategy"] == "previous_frame" else None)
                output = dict(filename=filename,url=f"api/creator/media/{job_id}/video",
                    width=canvas["output_width"],height=canvas["output_height"],fps=canvas["fps"],
                    frames=shot["length"],duration_seconds=shot["length"]/canvas["fps"],bytes=files[record["file"]]["size"])
                if "last" in record or "first" in record:
                    os.mkdir(job_id, 0o700, dir_fd=staging)
                    rollback.callback(os.rmdir, job_id, dir_fd=staging)
                    folder = os.open(job_id,os.O_DIRECTORY|os.O_NOFOLLOW|os.O_RDONLY,dir_fd=staging)
                    directories.callback(os.close,folder)
                    for part, kind in (("first","start"),("last","last")):
                        if part in record:
                            frame_name = kind + "-frame.png"
                            put(record[part],folder,frame_name)
                            if verify_image(folder,frame_name) != (canvas["width"],canvas["height"]):
                                raise ValueError("Invalid native frame dimensions.")
                            output[kind+"_frame_url"] = f"api/creator/media/{job_id}/{kind}-frame"
                job = dict(id=job_id,kind="video",state="completed",settings=settings,output=output,
                           imported=True,origin=record["origin"],original_settings=record["settings"],
                           created_at=time.time(), finished_at=None)
                q.db.execute("INSERT INTO jobs(id,state,data) VALUES (?,?,?)", (job_id,"completed",json_value(job)))
                prior = shot["job_id"] = job_id
            delivery = project.get("delivery")
            if delivery:
                job_id = str(uuid.uuid4())
                base = "delivery-" + job_id
                output = dict(spec, filename=base+".mp4", url=f"api/creator/media/{job_id}/video",
                              bytes=files[delivery["file"]]["size"], duration_seconds=spec["frames"]/spec["fps"])
                if "enhancement" in delivery:
                    output["enhancement"] = delivery["enhancement"]
                for part, ext in (("file","mp4"),("srt","srt"),("vtt","vtt")):
                    if part in delivery:
                        put(delivery[part],outputs,base+"."+ext)
                        if part in ("srt","vtt"):
                            with media.open_owned(q.outputs, base+"."+ext) as captions:
                                text = captions.read(2**20 + 1).decode("utf-8-sig")
                                if not text.strip() or "\x00" in text or "-->" not in text:
                                    raise ValueError("Invalid subtitle file.")
                            output[ext+"_url"] = f"api/creator/media/{job_id}/{ext}"
                _check_video(outputs, output["filename"], dict(output_width=spec["width"], output_height=spec["height"],
                             length=spec["frames"], fps=spec["fps"]), delivery=True)
                # Keep the export as history. It may belong to a prior edit,
                # so it must never attest to the current project's render.
                settings = dict(project_id=restored["id"], title=restored["title"], clips=[], fps=spec["fps"])
                job = dict(id=job_id,kind="assembly",state="completed",settings=settings,output=output,
                           imported=True,origin=delivery["origin"],original_settings=delivery["settings"],
                           created_at=time.time(), finished_at=None)
                q.db.execute("INSERT INTO jobs(id,state,data) VALUES (?,?,?)", (job_id,"completed",json_value(job)))
                restored["assembly_id"] = job_id
            if composition:
                for record in composition["videos"]:
                    new = mapped[record["file"]]
                    spec_media = record["output"]
                    name = "source-" + new + ".mp4"
                    put(record["file"], outputs, name)
                    _check_video(outputs, name, dict(output_width=spec_media["width"], output_height=spec_media["height"],
                                 length=spec_media["frames"], fps=spec_media["fps"]), delivery=True)
                    output = dict(spec_media, filename=name, url=f"api/creator/media/{new}/video",
                                  duration_seconds=spec_media["frames"]/spec_media["fps"], bytes=files[record["file"]]["size"])
                    if "sound_index" in record:
                        output.update(audio_file=copied[record["sound_index"]], exported_audio=True)
                    if "source_info" in record:
                        output["source_info"] = record["source_info"]
                    if "first" in record or "last" in record:
                        os.mkdir(new, 0o700, dir_fd=staging)
                        rollback.callback(os.rmdir, new, dir_fd=staging)
                        folder = os.open(new,os.O_DIRECTORY|os.O_NOFOLLOW|os.O_RDONLY,dir_fd=staging)
                        directories.callback(os.close,folder)
                        for part, label in (("first","start"),("last","last")):
                            if part in record:
                                frame_name=label+"-frame.png"
                                put(record[part],folder,frame_name)
                                verify_image(folder,frame_name)
                                output[label+"_frame_url"]=f"api/creator/media/{new}/{label}-frame"
                    if "enhancement" in record:
                        data = output["enhancement"] = dict(record["enhancement"])
                        if "original_index" in data:
                            data["original"] = mapped[data.pop("original_index")]
                    original = record["settings"]
                    settings = dict(project_id=restored["id"], title=record["title"], fps=output["fps"],
                                    length=output["frames"],width=output["width"],height=output["height"],
                                    renderer=record["origin"]["model"])
                    for field in ("prompt","negative_prompt","aspect"):
                        if isinstance(original.get(field),str):
                            settings[field] = original[field][:2000]
                    if type(original.get("seed")) is int:
                        settings["seed"] = original["seed"]
                    job = dict(id=new, kind="import", state="completed", settings=settings, output=output,
                               imported=True, origin=record["origin"],original_settings=original,
                               created_at=time.time(), finished_at=None)
                    q.db.execute("INSERT INTO jobs(id,state,data) VALUES (?,?,?)", (new,"completed",json_value(job)))
                for clip in edit["clips"]:
                    if clip["id"] in inputs_by_clip:
                        clip["file"] = copied[inputs_by_clip[clip["id"]]]
                restored["timeline"] = timeline.validate(edit,q._get)
            if len(copied) != len(files):
                raise ValueError("Unrecognized media association.")
            restored["imported_from"] = manifest["model"]
            q._save(restored)
            q.db.execute("INSERT OR REPLACE INTO state VALUES (?,?)", (state_key,restored["id"]))
        rollback.pop_all()
        return {"id":restored["id"], "existing":False}
