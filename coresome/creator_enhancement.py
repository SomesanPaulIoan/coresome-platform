"""Server-owned Studio delivery profiles and immutable render plans."""
from contextlib import contextmanager
from dataclasses import dataclass
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import uuid

if __package__:
    from . import creator_inference as inference, creator_timeline as timeline
else:
    import creator_inference as inference
    import creator_timeline as timeline

RELEASE = "studio-enhance-27.1.1"
PINS = {"studio-rife426": inference.RIFE}
CACHE = Path("/opt/coresome/models")
# Promotion requires a reviewed, hardware-specific record. Never infer approval
# from installed hardware, an available checkpoint or the presence of a UI.
QUALIFIED = frozenset()
PRESETS = {"fast": (24, 16), "balanced": (19, 26), "high": (16, 32)}
EDGES = (720, 1080, 1440, 2160)
RATES = (24, 25, 30, 50, 60)


@dataclass(frozen=True)
class Profile:
    host: str
    gpu: str
    count: int
    renderer: str
    image: str
    min_free_mib: int = 8192
    memory_mib: int = 10240
    precision: str = "float32"
    tile: int = 320
    lanes: int = 1
    max_seconds: int = 30
    max_pixels: int = 1280 * 720
    inputs: tuple = (16, 24, 25, 30)
    edges: tuple = EDGES
    rates: tuple = RATES
    presets: tuple = ("balanced",)
    modes: tuple = ("spatial", "motion", "combined")
    # Opt in separately for each tested noise-removal combination.
    restoration: tuple = ()

    @property
    def caches(self):
        return PINS if set(self.modes).intersection(("motion","combined")) else {}

    def __post_init__(self):
        # Even operator profiles may only narrow the bounds exercised by this implementation.
        def subset(values, accepted):
            return isinstance(values, tuple) and bool(values) and set(values) <= set(accepted)
        if (type(self.lanes) is not int or not 1 <= self.lanes <= min(5, max(1, self.count))
                or self.precision not in ("float32", "float16") or self.tile not in (128, 192, 256, 320)
                or not 1 <= self.max_seconds <= 30 or not 4096 <= self.max_pixels <= 1280*720
                or not 1024 <= self.min_free_mib <= self.memory_mib <= 24576
                or not subset(self.inputs, (16,24,25,30)) or not subset(self.edges, EDGES)
                or not subset(self.rates, RATES) or not subset(self.presets, PRESETS)
                or not subset(self.modes, ("spatial","motion","combined","restore"))
                or not isinstance(self.restoration, tuple)
                or not set(self.restoration) <= set(self.modes) - {"restore"}):
            raise ValueError("Invalid Studio enhancement profile.")

    @property
    def fingerprint(self):
        # A queued or previously cached job must never silently pick up a new
        # model, encoding recipe, hardware policy or image under the same name.
        data = json.dumps([RELEASE, vars(self), self.caches, inference.DETAIL, inference.NOISE, PRESETS], sort_keys=True, separators=(",",":"))
        return hashlib.sha256(data.encode()).hexdigest()

    @property
    def key(self):
        return f"{RELEASE}/{self.host}/{self.renderer}/{self.count}/{self.fingerprint[:16]}"

    def public(self):
        return dict(id=self.key, modes=self.modes, resolutions=self.edges, rates=self.rates,
                    inputs=self.inputs, max_pixels=self.max_pixels, max_seconds=self.max_seconds,
                    presets=self.presets, max_mbps={key:PRESETS[key][1] for key in self.presets},
                    restoration=self.restoration,
                    models={"spatial":"Coresome Detail 1 · 4×", "motion":"RIFE 4.26", "restore":"Coresome Noise 1"})


def candidates(scopes):
    return tuple(Profile(s.host, s.gpu, s.count, s.renderer, image) for s, image in scopes.items())


def admitted(scope, digest):
    return next((p for p in QUALIFIED if (p.host, p.gpu, p.count, p.renderer, p.image) ==
                 (scope.host, scope.gpu, scope.count, scope.renderer, digest)), None)


def runtime(key, renderer):
    profile = next((p for p in QUALIFIED if p.key == key and p.renderer == renderer), None)
    if profile:
        try:
            for name, pin in profile.caches.items():
                root = CACHE/name
                if not os.statvfs(root).f_flag & os.ST_RDONLY or (root/pin[2]).stat().st_size != pin[3]:
                    return None
            return profile
        except OSError:
            pass
    return None


def source_info(source):
    return {k:source[k] for k in ("width", "height", "fps", "frames")}


def plan(project, resolve, title, raw, profile, native):
    if not profile or not isinstance(raw, dict) or raw.get("profile") != profile.key:
        raise ValueError("This workspace has no matching qualified enhancement profile. Use standard export.")
    if set(raw) - {"profile", "mode", "quality", "resolution", "fps", "preset", "burn", "asset", "preview", "preview_start", "restore", "framing"}:
        raise ValueError("Unsupported enhancement setting.")
    mode = timeline.choice(raw.get("mode"), profile.modes)
    quality = timeline.choice(raw.get("quality"), profile.presets)
    edge = timeline.choice(timeline.number(raw.get("resolution"), 0, 2160), (0, *profile.edges))
    fps = timeline.choice(timeline.number(raw.get("fps"), 0, 60), (0, *profile.rates))
    options = dict(resolution=edge, fps=fps, quality=quality, burn=timeline.flag(raw.get("burn", True)),
                   preset=timeline.choice(raw.get("preset"), ("project", "landscape", "vertical", "square")))
    preview = timeline.flag(raw.get("preview", False))
    restore = timeline.flag(raw.get("restore", False))
    if restore and mode not in profile.restoration:
        raise ValueError("Noise reduction has not been qualified for this combination.")
    restore = restore or mode == "restore"
    asset = raw.get("asset")
    start = timeline.number(raw.get("preview_start",0),0,3600)
    if start and not (preview and asset):
        raise ValueError("A preview start applies only to a clip sample.")
    if "framing" in raw and not asset:
        raise ValueError("Choose framing on each timeline clip.")
    if "asset" in raw:
        job = resolve(timeline.key(asset))
        out = job.get("output") or {}
        if (job["kind"] not in ("video", "import") or job["state"] != "completed"
                or out.get("enhancement") or (out.get("exported_audio") and not out.get("audio_file"))):
            raise ValueError("Choose an original video clip. Export edited audio through the timeline.")
        # An individual derivative covers the complete source. Trim, speed and
        # framing belong to the timeline reference and survive replacement.
        if start >= out["frames"]:
            raise ValueError("Choose a preview start inside the clip.")
        count = min(out["frames"]-start, 2*out["fps"]) if preview else out["frames"]
        clips = [dict(id=str(uuid.uuid4()), track="video", at=0, offset=start, duration=count,
                      framing=timeline.choice(raw.get("framing","contain"), ("contain","cover")), asset=asset)]
        if out.get("audio_file"):
            clips.append(dict(id=str(uuid.uuid4()), track="music", at=0, offset=start, duration=count,
                              file=out["audio_file"], gain=1))
        project = dict(project, canvas=dict(output_width=out["width"], output_height=out["height"]),
                       timeline=dict(schema=1, fps=out["fps"], tracks={}, clips=clips))
    settings = timeline.render_settings(project, resolve, title, options, enhanced=True)
    sources = settings["sources"]
    w, h, rate = settings["output_width"], settings["output_height"], settings["fps"]
    if not sources or max(w, h) > 3840 or w*h > 3840*2160 or min(w, h) < 64:
        raise ValueError("Choose a video and an aspect ratio that fits inside UHD.")
    if preview:
        if not asset:
            raise ValueError("Preview one source clip at a time.")
        settings["length"] = min(settings["length"], 2*rate)
    if settings["length"] > profile.max_seconds * rate:
        raise ValueError(f"Shorten this export to {profile.max_seconds} seconds or preview a clip.")
    spatial = mode in ("combined", "spatial")
    motion = mode in ("combined", "motion")
    originals = []
    for key, source in sources.items():
        job = resolve(key)
        if job["kind"] not in ("video", "import") or job["output"].get("enhancement"):
            raise ValueError("Enhance original takes only. Restore originals before enhancing the timeline.")
        sw, sh, sr = source["width"], source["height"], source["fps"]
        if (sr not in profile.inputs or min(sw, sh) < 64 or max(sw, sh) > 1920
                or sw*sh > profile.max_pixels or not 1 <= source["frames"] <= 120*sr):
            raise ValueError("Source dimensions, rate or duration exceed this profile.")
        spec = source_info(source)
        spec["native"] = native(job)
        if spec not in originals:
            originals.append(spec)
    if motion and not any(c.get("asset") and c["speed"] and rate > sources[c["asset"]]["fps"] * c["speed"]
                          for c in settings["layers"]):
        raise ValueError("Choose an output rate above the playback rate for interpolation.")
    if spatial and not any(w*h > src["width"]*src["height"] for src in originals):
        raise ValueError("Choose a larger delivery size for super resolution.")
    if not spatial and (max(w, h) > 1920 or min(w, h) > 1080):
        raise ValueError("Enable super resolution for QHD or UHD.")
    if not motion and rate > 30:
        raise ValueError("Enable frame interpolation for 50 or 60 fps.")
    crf, limit = PRESETS[quality]
    label = {"combined":"AI-upscaled and frame-interpolated", "spatial":"AI-upscaled",
             "motion":"AI frame-interpolated", "restore":"AI noise reduction"}[mode]
    if restore and mode != "restore":
        label += " with AI noise reduction"
    details = dict(profile=profile.key, mode=mode, label=label, quality=quality, preview=preview,
                   restore=restore, preview_start=start, framing=raw.get("framing","contain") if asset else "timeline",
                   models=[dict(name=profile.public()["models"][key], revision=pin[1], sha256=pin[4])
                           for key, pin, enabled in (("restore", inference.NOISE, restore), ("motion", inference.RIFE, motion),
                                                    ("spatial", inference.DETAIL, spatial)) if enabled],
                   sources=originals, width=w, height=h, fps=rate, clock=settings["clock"],
                   precision=profile.precision, tile=profile.tile, lanes=profile.lanes, crf=crf, max_mbps=limit)
    settings["edit"].update(crf=crf, max_mbps=limit, provenance=json.dumps(details, separators=(",", ":")))
    if asset:
        details["original"] = asset
    settings.update(enhancement=details, request=dict(raw))
    return settings


def check_dispatch(settings, resolve, profile):
    d = settings["enhancement"]
    if not profile or profile.key != d["profile"] or d["mode"] not in profile.modes or d["quality"] not in profile.presets:
        raise ValueError("Enhancement qualification changed. Reopen Export.")
    raw = settings.get("request", {})
    if (raw.get("profile") != profile.key or raw.get("mode") != d["mode"]
            or raw.get("quality") != d["quality"] or d.get("tile") != profile.tile
            or d.get("precision") != profile.precision or d.get("lanes") != profile.lanes
            or (d["crf"], d["max_mbps"]) != PRESETS[d["quality"]]
            or (settings["edit"]["crf"], settings["edit"]["max_mbps"]) != PRESETS[d["quality"]]
            or raw.get("resolution") not in (0, *profile.edges)
            or raw.get("fps") not in (0, *profile.rates)
            or d.get("preview") != raw.get("preview", False)
            or d.get("preview_start") != raw.get("preview_start",0)
            or d.get("restore") != (raw.get("restore",False) or d["mode"]=="restore")
            or (raw.get("restore") and d["mode"] not in profile.restoration)
            or (d.get("original") and (settings["layers"][0]["offset"] != d["preview_start"]
                or settings["layers"][0]["framing"] != d["framing"]))
            or bool(d.get("original")) != ("asset" in raw) or d.get("original") != raw.get("asset")):
        raise ValueError("The saved enhancement profile changed. Reopen Export.")
    pins = weights_for(d["mode"], d["restore"])
    expected = [pin for pin in (inference.NOISE, inference.RIFE, inference.DETAIL) if pin in pins]
    if ([pin[-1] for pin in expected] != [row.get("sha256") for row in d["models"]]
            or [pin[1] for pin in expected] != [row.get("revision") for row in d["models"]]
            or (raw.get("fps") or settings["clock"]) != d["fps"]
            or (raw.get("resolution") and min(d["width"],d["height"]) != raw["resolution"])
            or d["framing"] != (raw.get("framing", "contain") if d.get("original") else "timeline")
            or (d["preview"] and not d.get("original"))
            or (d["mode"] not in ("combined", "motion") and d["fps"] > 30)
            or (d["mode"] not in ("combined", "spatial") and
                (max(d["width"],d["height"]) > 1920 or min(d["width"],d["height"]) > 1080))):
        raise ValueError("The saved delivery recipe has changed. Reopen Export.")
    if (not 1 <= settings["length"] <= (2 if d["preview"] else profile.max_seconds)*settings["fps"] or settings["fps"] != d["fps"]
            or (settings["output_width"], settings["output_height"]) != (d["width"], d["height"])
            or max(d["width"], d["height"]) > 3840 or d["width"]*d["height"] > 3840*2160
            or d["fps"] not in (*profile.inputs, *profile.rates)):
        raise ValueError("The saved delivery settings have changed.")
    for key, source in settings["sources"].items():
        job = resolve(key)
        if (job["state"] != "completed" or job["kind"] not in ("video", "import")
                or job["output"].get("enhancement") or min(source["width"],source["height"]) < 64
                or max(source["width"],source["height"]) > 1920
                or not 1 <= source["frames"] <= source["fps"]*120
                or source["width"]*source["height"] > profile.max_pixels
                or source["fps"] not in profile.inputs or any(job["output"].get(k) != v for k,v in source.items())):
            raise ValueError("The original media changed. Reopen Export.")


def content_hash(root, filename, check, *, sound=False):
    suffix = ".wav" if sound else ".mp4"
    limit = inference.media.MAX_AUDIO_BYTES if sound else inference.media.MAX_MEDIA_BYTES
    with inference.media.open_owned(root, timeline.filename(filename, (suffix,))) as stream:
        digest = hashlib.sha256()
        size = 0
        while chunk := stream.read(1024**2):
            check()
            size += len(chunk)
            if size > limit:
                raise ValueError("Source exceeds the Studio media limit.")
            digest.update(chunk)
    return digest.hexdigest()


def validate_device(profile, names, free_mib):
    if len(names) != profile.count or any(name != "NVIDIA GeForce "+profile.gpu for name in names):
        raise ValueError("The workspace GPU configuration changed. Reopen Studio.")
    if free_mib < profile.min_free_mib:
        raise ValueError("Insufficient free GPU memory. Finish other workspace jobs and retry.")


def weights_for(mode, restore, cache=CACHE):
    pins = {}
    if mode in ("motion","combined"):
        pins[inference.RIFE] = cache/"studio-rife426"
    if mode in ("spatial","combined"):
        pins[inference.DETAIL] = None
    if mode == "restore" or restore:
        pins[inference.NOISE] = None
    return pins


@contextmanager
def worker(profile, mode, check, *, restore=False):
    """Keep the queue execution slot until every allocation-local lane is drained."""
    import torch
    names = [torch.cuda.get_device_name(i) for i in range(torch.cuda.device_count())]
    validate_device(profile, names, min((torch.cuda.mem_get_info(i)[0]//2**20
                    for i in range(min(profile.lanes, len(names)))), default=0))
    pins = weights_for(mode, restore)
    engines = []
    def bounded(device):
        check()
        if torch.cuda.max_memory_reserved(device) > profile.memory_mib*2**20:
            raise ValueError("GPU memory budget reached. Choose a smaller source.")
    try:
        try:
            for i in range(profile.lanes):
                torch.cuda.reset_peak_memory_stats(i)
                engines.append(inference.Engine(pins, device=f"cuda:{i}", tile=profile.tile,
                               check=lambda device=i: bounded(device), precision=profile.precision))
        except torch.cuda.OutOfMemoryError:
            raise
        except (OSError, ImportError, RuntimeError, KeyError) as error:
            raise ValueError("Enhancement model loading failed. Check the workspace cache and GPU memory.") from error
        primary = engines[0]
        primary.additional_lanes = engines[1:]
        yield primary
        for i in range(profile.lanes):
            bounded(i)
        for key in tuple(primary.metrics):
            primary.metrics[key] = sum(engine.metrics[key] for engine in engines)
        primary.metrics["peak_reserved_bytes"] = max(torch.cuda.max_memory_reserved(i) for i in range(profile.lanes))
    except torch.cuda.OutOfMemoryError as error:
        raise ValueError("GPU memory exhausted. Choose a smaller source or retry after other tasks finish.") from error
    finally:
        for engine in engines:
            engine.models.clear()
        torch.cuda.empty_cache()
