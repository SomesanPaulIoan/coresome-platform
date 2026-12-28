"""Guided generation limits and the browser's capability contract."""

from dataclasses import dataclass

if __package__:
    from . import creator_qwen_image, creator_wan_i2v
else:
    import creator_qwen_image
    import creator_wan_i2v

WAN = "wan22-ti2v-5b"
WAN_SCOPE = "comfyui-video-wan22-ti2v-5b"
A14B = "wan22-t2v-a14b-fp8"
A14B_SCOPE = "comfyui-video-wan22-t2v-a14b-fp8"
A14B_CACHE = "wan2.2-t2v-a14b-fp8"
A14B_BLACKWELL = {5: "wan22-t2v-a14b-fp8-5gpu", 6: "wan22-t2v-a14b-fp8-6gpu"}

WAN_IMAGE = "sha256:d4bd50c5e0caaee46e736fbee1cdc55d5a6f246654bb958f8ed20bdccaff8488"
CLASSIC_CREATIVE_IMAGE = "sha256:ae219d61034c5c35b328a6a801dc923356b4412c7920ee31ff675aa17d09998d"
WAN_REVISION = "5df3a4a3ed0628002308022198249dbbbd045d09"


VOICE_IMAGE = "sha256:dda9932d1ccb2484f9803c1ea324a9c1e13152dea348cc9bad153ec0f86b9278"
NARRATION_BUNDLE = "creator-narration-" + VOICE_IMAGE.removeprefix("sha256:")
UNIVERSAL_VIDEO_FEATURES = {
    "project_management": True,
    "project_deletion": True,
    "edited_exports": True,
    "advanced_exports": True,
    "ambient_loop": True,
}


@dataclass(frozen=True)
class StudioScope:
    host: str
    gpu: str
    count: int
    model_id: str
    renderer: str
    vcpus: int
    memory_mb: int
    caches: tuple[tuple[str, str], ...]
    image_id: str
    registry_digest: str = WAN_IMAGE

    def matches(self, host, spec):
        contract = spec.get("template_qualification") or {}
        revisions = {mount.get("cache_id"): mount.get("revision") for mount in spec.get("model_cache_mounts") or ()}
        gpus = spec.get("gpu_uuids") or ()
        return (
            host == self.host and spec.get("model_id") == self.model_id
            and len(gpus) == len(set(gpus)) == self.count
            and (spec.get("image_id"), contract.get("registry_digest")) in self.runtime_images
            and contract.get("template_id") == ("comfyui-image" if self.model_id == creator_qwen_image.SCOPE else "comfyui-video")
            and contract.get("gpu_model") == "NVIDIA GeForce " + self.gpu
            and _signed_creative_runtime(contract)
            and int(spec.get("memory_mb") or 0) >= self.memory_mb
            and int(spec.get("vcpus") or 0) >= self.vcpus
            and all(revisions.get(cache_id) == revision for cache_id, revision in self.caches)
        )

    @property
    def runtime_images(self):
        images = {(self.image_id, self.registry_digest)}
        if self.model_id == WAN_SCOPE and self.host == "rig2":
            images.add((VOICE_IMAGE, VOICE_IMAGE))
        return images


WAN_CACHE = ("wan2.2-ti2v-5b", WAN_REVISION)
A14B_WEIGHTS = (A14B_CACHE, WAN_REVISION)
I2V_WEIGHTS = (creator_wan_i2v.CACHE, creator_wan_i2v.REVISION)
VIDEO_SCOPES = (
    StudioScope("rig2", "RTX 4090", 1, WAN_SCOPE, WAN, 8, 20480, (WAN_CACHE,), WAN_IMAGE),
    StudioScope("rig2", "RTX 4090", 4, A14B_SCOPE, A14B, 32, 81920, (WAN_CACHE, A14B_WEIGHTS), WAN_IMAGE),
    *(StudioScope("rig3", "RTX 5080", count, A14B_SCOPE, renderer, 7 * count, 16384 * count,
                 (A14B_WEIGHTS, I2V_WEIGHTS), CLASSIC_CREATIVE_IMAGE)
      for count, renderer in A14B_BLACKWELL.items()),
    StudioScope("rig3", "RTX 5080", 5, creator_wan_i2v.SCOPE, creator_wan_i2v.MODEL, 35, 81920,
                (I2V_WEIGHTS,), CLASSIC_CREATIVE_IMAGE),
)
STUDIO_MODELS = {scope.model_id: scope.renderer for scope in reversed(VIDEO_SCOPES)}
IMAGE_SCOPE = StudioScope("rig4", "RTX 5080", 4, creator_qwen_image.SCOPE, creator_qwen_image.MODEL, 32, 65536,
                          ((creator_qwen_image.MODEL, creator_qwen_image.REVISION),), CLASSIC_CREATIVE_IMAGE)


def _signed_creative_runtime(contract):
    return (
        contract.get("driver_min") == "580.178.04" and contract.get("driver_max_exclusive") == "581.0.0"
        and contract.get("signature_required") is True and contract.get("sbom_required") is True
    )


def _qualified_scope(host, spec):
    return next((scope for scope in (*VIDEO_SCOPES, IMAGE_SCOPE) if scope.matches(host, spec)), None)


def qualified_scope(host, spec):
    return _qualified_scope(host, spec) is not None


def runtime_config(host, spec):
    scope = _qualified_scope(host, spec)
    if scope is None:
        return {}
    config = {"creator_studio": True}
    # A saved deployment opt-in cannot extend eligibility to a different
    # signed image, host, cache, renderer, or number of distinct GPUs.
    contract = spec["template_qualification"]
    if (scope in VIDEO_SCOPES and contract.get("creator_portability") is True
            and contract.get("gpu_count") == scope.count):
        config["creator_portability"] = True
    if scope in SWITCHING_RELEASES and contract.get("gpu_count") == scope.count:
        config["creator_models"] = [scope.renderer, *SWITCHING_RELEASES[scope]]
    if scope in MUSIC_RELEASES and contract.get("gpu_count") == scope.count:
        cache_id, revision, digest = MUSIC_RELEASES[scope]
        if (contract.get("registry_digest") == digest and any(
                mount.get("cache_id") == cache_id and mount.get("revision") == revision
                for mount in spec.get("model_cache_mounts", ()))):
            config["creator_music"] = revision
    if scope.renderer != STUDIO_MODELS.get(scope.model_id, scope.renderer):
        config["creator_model"] = scope.renderer
    return config


def studio_controls(model, *, storyboard, voices):
    native = capability(model, studio=True)
    return {
        **native,
        **UNIVERSAL_VIDEO_FEATURES,
        "local_storyboard": storyboard,
        "video_extension": native["image_conditioning"],
        "narration_voices": voices,
    }


# Native inference and encoded output are independent. Post-processing never
# enlarges the inference canvas or changes the playback rate.
WAN_NATIVE = {
    (832, 480): (49,), (480, 832): (49, 81), (672, 896): (49,),
}
# Four RTX 4090s, pinned FP8 worker and signed ComfyUI image. Each pair
# records a fully decoded physical run of the exact native canvas.
A14B_NATIVE = {
    (832, 480): (49, 81, 121), (480, 832): (81,), (384, 672): (161, 193),
    (288, 512): (241, 321), (1280, 720): (49,),
}
WAN_ASPECTS = (
    ("16:9", "Landscape", (832, 480), (832, 468)),
    ("9:16", "Vertical", (480, 832), (468, 832)),
    ("3:4", "Portrait", (672, 896), (672, 896)),
    ("1:1", "Square", (832, 480), (480, 480)),
    ("4:5", "Portrait", (480, 832), (480, 600)),
    ("4:3", "Landscape", (832, 480), (640, 480)),
    ("2.39:1", "Cinema", (832, 480), (832, 348)),
)
LEGACY = {
    "wan21-t2v-1.3b": (16, (240, 240), (832, 480), (480, 320), 16, (9, 17, 25, 33)),
    "sd15": (64, (256, 256), (1024, 1024), (512, 512), None, ()),
    "sdxl-base-1.0": (64, (512, 512), (1536, 1536), (1024, 1024), None, ()),
    "flux2-klein-4b": (64, (512, 512), (1536, 1536), (1024, 1024), None, ()),
}
RATIOS = (("1:1", "Square", 1, 1), ("4:3", "Landscape", 4, 3),
          ("16:9", "Landscape", 16, 9), ("3:4", "Portrait", 3, 4))


def _preset(ratio, name, native, output):
    return {"id": ratio, "label": name, "native": native, "output": output,
            "processing": "native" if native == output else "center_crop"}


def capability(model, *, studio=False):
    if model == creator_wan_i2v.MODEL:
        return {
            "alignment": 32, "default": (832, 480), "fps": 16, "default_frames": 49,
            "native_sizes": [{"size": size, "frames": (49,)} for size in ((832, 480), (480, 832))],
            "presets": [_preset(*preset) for preset in WAN_ASPECTS if preset[0] in ("16:9", "9:16")],
            "name": "Wan 2.2 I2V-A14B FP8", "image_conditioning": True,
            "image_required": True, "fixed_steps": 20,
        }
    if model == creator_qwen_image.MODEL:
        size = (creator_qwen_image.SIZE,) * 2
        return {"alignment": 64, "minimum": size, "maximum": size, "default": size, "fps": None,
                "presets": [_preset("1:1", "Square", size, size)], "fixed_steps": creator_qwen_image.STEPS,
                "image_conditioning": False}
    if model == A14B or model in A14B_BLACKWELL.values():
        native = A14B_NATIVE if model == A14B else {(832, 480): (49, 81)}
        presets = [_preset(*preset) for preset in WAN_ASPECTS
                   if preset[0] in ("16:9", "9:16") and preset[2] in native]
        if model == A14B:
            presets.extend((_preset("9:16 Compact", "Vertical", (384, 672), (378, 672)),
                            _preset("9:16 Long", "Vertical long", (288, 512), (288, 512)),
                            _preset("16:9 HD", "720p landscape", (1280, 720), (1280, 720))))
        return {
            "alignment": 32, "default": (832, 480), "fps": 16, "default_frames": 49,
            "native_sizes": [{"size": size, "frames": frames} for size, frames in native.items()],
            "presets": presets,
            "name": "Wan 2.2 T2V-A14B FP8", "image_conditioning": False, "fixed_steps": 20,
        }
    if model == WAN and studio:
        return {
            "alignment": 32, "default": (832, 480), "fps": 24, "default_frames": 49,
            "name": "Wan 2.2 TI2V 5B", "image_conditioning": True,
            "native_sizes": [{"size": size, "frames": frames} for size, frames in WAN_NATIVE.items()],
            "presets": [_preset(*preset) for preset in WAN_ASPECTS if preset[2] in WAN_NATIVE],
        }
    if model == WAN:
        # Keep the existing guided API compatible on older or generic deployments.
        step, minimum, maximum, default, fps, frames = (
            32, (320, 320), (1280, 704), (832, 480), 24, (9, 17, 25, 33, 49, 81)
        )
        presets = [("1:1", "Square", (512, 512)), ("4:3", "Landscape", (640, 480)),
                   ("16:9", "Landscape", (832, 480))]
    else:
        step, minimum, maximum, default, fps, frames = LEGACY[model]
        if fps:
            presets = [("4:3", "Landscape", (640, 480)), ("16:9", "Landscape", (832, 464)),
                       ("3:4", "Portrait", (368, 480))]
        else:
            width = default[0]
            presets = [(ratio, name, (width, round(width * y / x / step) * step))
                       for ratio, name, x, y in RATIOS]
    return {"alignment": step, "minimum": minimum, "maximum": maximum, "default": default,
            "fps": fps, "frames": frames, "default_frames": 49 if model == WAN else 17,
            "presets": [_preset(ratio, name, size, size) for ratio, name, size in presets]}


def integer(value, label):
    if type(value) is not int:
        raise ValueError(f"{label} must be a whole number.")
    return value


def dimensions(model, body, *, studio=False):
    caps = capability(model, studio=studio)
    width = integer(body.get("width", caps["default"][0]), "Width")
    height = integer(body.get("height", caps["default"][1]), "Height")
    if studio or model in (A14B, creator_wan_i2v.MODEL, *A14B_BLACKWELL.values()):
        native = {tuple(entry["size"]): entry["frames"] for entry in caps["native_sizes"]}
        allowed = native.get((width, height))
        if not allowed:
            available = ", ".join(f"{w} × {h}" for w, h in native)
            raise ValueError(f"Choose a measured Wan native canvas for this GPU: {available}.")
    else:
        alignment = caps["alignment"]
        if not all(lo <= n <= hi and n % alignment == 0 for lo, n, hi in
                   zip(caps["minimum"], (width, height), caps["maximum"])):
            low, high = caps["minimum"], caps["maximum"]
            raise ValueError(
                f"Use {alignment}-pixel multiples. Width {low[0]}–{high[0]}, height {low[1]}–{high[1]}."
            )
        allowed = caps.get("frames", ())
    length = None
    if caps["fps"]:
        default = caps["default_frames"]
        if default not in allowed:
            default = allowed[0]
        length = integer(body.get("length", default), "Frame count")
        if length not in allowed:
            raise ValueError(f"Choose a supported frame count for these dimensions: {', '.join(map(str, allowed))}.")
    return width, height, length


def studio_resolution(body, model=WAN):
    profile = capability(model, studio=True)
    preset_id = body.get("aspect", "16:9")
    if preset_id == "custom":
        width, height, length = dimensions(model, body, studio=True)
        output = (width, height)
    else:
        preset = next((p for p in profile["presets"] if p["id"] == preset_id), None)
        if preset is None:
            raise ValueError("Choose an available aspect ratio.")
        native = preset["native"]
        width, height, length = dimensions(
            model, {**body, "width": native[0], "height": native[1]}, studio=True,
        )
        output = preset["output"]
    return {"aspect": preset_id, "width": width, "height": height, "length": length,
            "output_width": output[0], "output_height": output[1], "fps": profile["fps"]}


# Additional renderer grants are made only on a specific verified StudioScope.
# A matching GPU count or the mere presence of weights never grants access.
SWITCHING_RELEASES: dict[StudioScope, tuple[str, ...]] = {}
MUSIC_RELEASES: dict[StudioScope, tuple[str, str, str]] = {}
CACHE_BYTES = {WAN_CACHE[0]: 18144966705, A14B_CACHE: 28841662582, I2V_WEIGHTS[0]: 35579207879}


def workspace_models(primary, config):
    scope = next((s for s in VIDEO_SCOPES if s.renderer == primary), None)
    if scope is None:
        raise ValueError("This Studio runtime has no qualified video profile.")
    extra = SWITCHING_RELEASES.get(scope, ())
    if config.get("creator_models") != list((primary, *extra)):
        return (primary,)
    return (primary, *extra)


def model_registry(primary, models, ready):
    scope = next(s for s in VIDEO_SCOPES if s.renderer == primary)
    rows = []
    for model in models:
        controls = capability(model, studio=True)
        weights = (WAN_CACHE,) if model == WAN else (I2V_WEIGHTS,) if model == creator_wan_i2v.MODEL else scope.caches
        rows.append({
            **controls, "id": model, "version": "2.2", "license": "Apache-2.0",
            "runtime": "ComfyUI" if model == WAN else "Wan FP8 worker",
            "text_to_video": not controls.get("image_required", False),
            "continuation": controls["image_conditioning"], "video_conditioning": False, "audio": False,
            "reference_frames": ["first", "last"] if controls["image_conditioning"] else [],
            "gpu": scope.gpu, "gpu_count": scope.count, "memory_mb": scope.memory_mb,
            "weights": dict(weights), "cache_bytes": sum(CACHE_BYTES[k] for k, _ in weights),
            "cache_ready": ready(model),
        })
    return rows


def catalog_workspace(host, gpu_model, count, model_id, revisions, cache_ready):
    """Project only a matching, already qualified catalog row into customer controls."""
    for scope in VIDEO_SCOPES:
        if ((scope.host, "NVIDIA GeForce " + scope.gpu, scope.count, scope.model_id)
                != (host, gpu_model, count, model_id)):
            continue
        if not all(revisions.get(k) == v for k, v in scope.caches):
            return None
        models = (scope.renderer, *SWITCHING_RELEASES.get(scope, ()))
        return {"tier": "Essential" if scope.renderer == WAN else "Pro",
                "models": model_registry(scope.renderer, models, lambda _: cache_ready)}
    return None
