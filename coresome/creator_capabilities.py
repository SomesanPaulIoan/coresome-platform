"""Guided generation limits and the browser's capability contract."""

from dataclasses import dataclass

if __package__:
    from . import creator_qwen_image, creator_wan_i2v
else:
    import creator_qwen_image
    import creator_wan_i2v


def _enhancement():
    # The generation-only isolated worker does not bundle Studio postprocessing.
    if __package__:
        from . import creator_enhancement
    else:
        import creator_enhancement
    return creator_enhancement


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
# Distinct host image IDs and resource contracts. These are candidate scopes,
# never catalog entries by themselves. Do not infer access from VRAM or PCI family.
ESSENTIAL_16 = (
    StudioScope("rig1", "RTX 4080 SUPER", 1, WAN_SCOPE, WAN, 7, 16384, (WAN_CACHE,), WAN_IMAGE),
    StudioScope("rig3", "RTX 5080", 1, WAN_SCOPE, WAN, 7, 16384, (WAN_CACHE,), CLASSIC_CREATIVE_IMAGE),
)
VIDEO_SCOPES = (
    StudioScope("rig2", "RTX 4090", 1, WAN_SCOPE, WAN, 8, 20480, (WAN_CACHE,), WAN_IMAGE),
    StudioScope("rig2", "RTX 4090", 4, A14B_SCOPE, A14B, 32, 81920, (WAN_CACHE, A14B_WEIGHTS), WAN_IMAGE),
    *(StudioScope("rig3", "RTX 5080", count, A14B_SCOPE, renderer, 7 * count, 16384 * count,
                 (A14B_WEIGHTS, I2V_WEIGHTS), CLASSIC_CREATIVE_IMAGE)
      for count, renderer in A14B_BLACKWELL.items()),
    StudioScope("rig3", "RTX 5080", 5, creator_wan_i2v.SCOPE, creator_wan_i2v.MODEL, 35, 81920,
                (I2V_WEIGHTS,), CLASSIC_CREATIVE_IMAGE),
    *ESSENTIAL_16,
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
    if (spec.get("template_qualification") or {}).get("image_studio"):
        return image_runtime_config(host, spec)
    scope = _qualified_scope(host, spec)
    if scope is None:
        return {}
    config = {"creator_studio": True}
    if scope in ESSENTIAL_16:
        # A browser cannot change this read-only, host-issued rendering profile.
        config["creator_device"] = scope.gpu
    # A saved deployment opt-in cannot extend eligibility to a different
    # signed image, host, cache, renderer, or number of distinct GPUs.
    contract = spec["template_qualification"]
    if (scope in VIDEO_SCOPES and contract.get("creator_portability") is True
            and contract.get("gpu_count") == scope.count):
        config["creator_portability"] = True
    if (scope in VIDEO_SCOPES and contract.get("creator_editor") == EDITOR_RELEASE
            and contract.get("gpu_count") == scope.count):
        config["creator_editor"] = EDITOR_RELEASE
        mounts = {m["cache_id"]: m.get("revision") for m in spec.get("model_cache_mounts", ()) if m.get("cache_id")}
        pins = contract.get("cache_revisions") or {}
        def authorized(key, revision):
            return mounts.get(key) == pins.get(key) == revision
        if contract.get("creator_enhancement"):
            enhancement = _enhancement()
            profile = enhancement.admitted(scope, contract.get("registry_digest"))
            if (profile and contract.get("creator_enhancement") == profile.key
                    and all(authorized(k, pin[1]) for k, pin in profile.caches.items())):
                config["creator_enhancement"] = profile.key
        if scope in SWITCHING_RELEASES:
            extra = SWITCHING_RELEASES[scope]
            required = [I2V_WEIGHTS if renderer == creator_wan_i2v.MODEL else WAN_CACHE for renderer in extra]
            if all(authorized(*item) for item in required):
                config["creator_models"] = [scope.renderer, *extra]
        for grants, key in ((MUSIC_RELEASES, "creator_music"), (EFFECT_RELEASES, "creator_effects")):
            if scope in grants:
                cache_id, revision, digest = grants[scope]
                if contract.get("registry_digest") == digest and authorized(cache_id, revision):
                    config[key] = revision
    if scope.renderer != STUDIO_MODELS.get(scope.model_id, scope.renderer):
        config["creator_model"] = scope.renderer
    return config


def studio_controls(model, *, storyboard, voices, device=None):
    native = capability(model, studio=True, device=device)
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


def video_scope(model, device=None):
    for scope in VIDEO_SCOPES:
        if scope.renderer == model and (not device or device == scope.gpu):
            return scope
    raise ValueError("This device has no approved generation profile.")


# Separate from the 24 GiB matrix. Additional canvases need paired physical runs.
COMPACT_NATIVE = {
    "RTX 4080 SUPER": {(832, 480): (49,), (480, 832): (49,)},
    "RTX 5080": {(832, 480): (49, 81), (480, 832): (49, 81)},
}


def capability(model, *, studio=False, device=None):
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
        native = COMPACT_NATIVE[device] if video_scope(model, device) in ESSENTIAL_16 else WAN_NATIVE
        return {
            **({"fixed_steps": 20} if device == "RTX 4080 SUPER" else {}),
            "alignment": 32, "default": (832, 480), "fps": 24, "default_frames": 49,
            "name": "Wan 2.2 TI2V 5B", "image_conditioning": True,
            "native_sizes": [{"size": size, "frames": frames} for size, frames in native.items()],
            "presets": [_preset(*preset) for preset in WAN_ASPECTS if preset[2] in native],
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


def dimensions(model, body, *, studio=False, device=None):
    caps = capability(model, studio=studio, device=device)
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


def studio_resolution(body, model=WAN, *, device=None):
    profile = capability(model, studio=True, device=device)
    preset_id = body.get("aspect", "16:9")
    if preset_id == "custom":
        width, height, length = dimensions(model, body, studio=True, device=device)
        output = (width, height)
    else:
        preset = next((p for p in profile["presets"] if p["id"] == preset_id), None)
        if preset is None:
            raise ValueError("Choose an available aspect ratio.")
        native = preset["native"]
        width, height, length = dimensions(
            model, {**body, "width": native[0], "height": native[1]}, studio=True, device=device,
        )
        output = preset["output"]
    return {"aspect": preset_id, "width": width, "height": height, "length": length,
            "output_width": output[0], "output_height": output[1], "fps": profile["fps"]}


EDITOR_RELEASE = "studio-25.1"


def profile_enabled(policy, user_id, host, model_id, count):
    """Canaries are an intersection with existing membership, never an alternate entitlement."""
    if (not user_id or not isinstance(policy, dict) or not isinstance(policy.get("allow_account_ids"), list)
            or user_id not in policy["allow_account_ids"] or not isinstance(policy.get("profiles"), list)):
        return False
    target = {"host": host, "model": model_id, "gpu_count": count}
    if target in policy["profiles"]:
        return True
    pilot = policy.get("canary")
    return (isinstance(pilot, dict) and isinstance(pilot.get("profiles"), list)
            and isinstance(pilot.get("allow_account_ids"), list)
            and user_id in pilot["allow_account_ids"] and target in pilot["profiles"])


def compact_workspace(host, model_id, count):
    return any((host, model_id, count) == (s.host, s.model_id, s.count) for s in ESSENTIAL_16)


def editor_contract(config, user_id, host, model_id, count, contract):
    """New rentals only. Operator-approved accounts, signed immutable images and reviewed profiles."""
    policy = config.get("creator_editor")
    if (not profile_enabled(policy, user_id, host, model_id, count) or policy.get("release") != EDITOR_RELEASE
            or contract.get("template_id") != "comfyui-video" or contract.get("gpu_count") != count
            or not _signed_creative_runtime(contract)):
        return contract
    scope = next((s for s in VIDEO_SCOPES if (s.host, s.model_id, s.count) == (host, model_id, count)
                  and (contract.get("image_digest"), contract.get("registry_digest")) in s.runtime_images
                  and contract.get("gpu_model") == "NVIDIA GeForce " + s.gpu), None)
    pins = contract.get("cache_revisions")
    if not scope or not isinstance(pins, dict) or not all(pins.get(k) == v for k,v in scope.caches):
        return contract
    # An approved bundle may add only reviewed, public, read-only media weights
    # to the same allocation. Never override an accepted revision or image.
    additional = {}
    if policy.get("acceptance") is True or policy.get("bundle") == EDITOR_RELEASE:
        for renderer in SWITCHING_RELEASES.get(scope, ()):
            if renderer == WAN:
                additional.update([WAN_CACHE])
            elif renderer == creator_wan_i2v.MODEL:
                additional.update([I2V_WEIGHTS])
        for releases in (MUSIC_RELEASES, EFFECT_RELEASES):
            if scope in releases and releases[scope][2] == contract["registry_digest"]:
                key, revision, _ = releases[scope]
                additional[key] = revision
    grant = {}
    if isinstance(policy.get("enhancement_profiles"), list) and policy["enhancement_profiles"]:
        enhancement = _enhancement()
        profile = enhancement.admitted(scope, contract["registry_digest"])
        if profile and profile.key in policy.get("enhancement_profiles", []):
            additional.update({k: pin[1] for k, pin in profile.caches.items()})
            grant["creator_enhancement"] = profile.key
    if any(key in pins and pins[key] != revision for key, revision in additional.items()):
        return contract
    return {**contract, **grant, "creator_editor": EDITOR_RELEASE, "cache_revisions": {**pins, **additional}}


def model_controls(primary, model, *, device=None):
    controls = capability(model, studio=True, device=device if primary == model else None)
    if primary != model:
        # Additional renderers have a separate, smaller evidence set than standalone offers.
        controls["presets"] = [p for p in controls["presets"] if p["id"] == "16:9"]
        controls["native_sizes"] = [{"size": (832, 480), "frames": (49,)}]
        controls["frames"] = (49,)
        controls["default_frames"] = 49
    return controls


# Additional renderer grants are made only on a specific verified StudioScope.
# A matching GPU count or the mere presence of weights never grants access.
# Only an operator-approved, signed acceptance contract can unlock these profiles.
# The same GPU count on another host, an older deployment or the six-card offer cannot.
PRO_WORKSPACES = tuple(s for s in VIDEO_SCOPES if (s.host, s.renderer, s.count) in (
    ("rig2", A14B, 4), ("rig3", A14B_BLACKWELL[5], 5)))
SWITCHING_RELEASES = {s: (creator_wan_i2v.MODEL, WAN) for s in PRO_WORKSPACES}
ESSENTIAL_4090 = next(s for s in VIDEO_SCOPES if s.renderer == WAN and s.host == "rig2")
AUDIO_IMAGES = {**{s: s.registry_digest for s in (*PRO_WORKSPACES, *ESSENTIAL_16)}, ESSENTIAL_4090: VOICE_IMAGE}
MUSIC_RELEASES = {s: ("ace-step-1.5-turbo", "371bb1680f8c88d8c1083f6ffb6330d3d55bff76", image)
                  for s, image in AUDIO_IMAGES.items()}
MUSIC_SECONDS = {s.renderer: (10, 30, 60) for s in AUDIO_IMAGES}
EFFECT_RELEASES = {s: ("qwen3-0.6b", "c1899de289a04d12100db370d81485cdf75e47ca", image)
                   for s, image in AUDIO_IMAGES.items()}
CACHE_BYTES = {WAN_CACHE[0]: 18144966705, A14B_CACHE: 28841662582, I2V_WEIGHTS[0]: 35579207879}


def workspace_models(primary, config):
    scope = next((s for s in VIDEO_SCOPES if s.renderer == primary), None)
    if scope is None:
        raise ValueError("This Studio runtime has no qualified video profile.")
    extra = SWITCHING_RELEASES.get(scope, ())
    if config.get("creator_editor") != EDITOR_RELEASE or config.get("creator_models") != list((primary, *extra)):
        return (primary,)
    return (primary, *extra)


def model_registry(primary, models, ready, *, device=None):
    scope = video_scope(primary, device)
    rows = []
    for model in models:
        controls = model_controls(primary, model, device=device)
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


def catalog_workspace(host, gpu_model, count, model_id, revisions, cache_ready, *, grant=None):
    """Project only a matching, already qualified catalog row into customer controls."""
    for scope in VIDEO_SCOPES:
        if ((scope.host, "NVIDIA GeForce " + scope.gpu, scope.count, scope.model_id)
                != (host, gpu_model, count, model_id)):
            continue
        if not all(revisions.get(k) == v for k, v in scope.caches):
            return None
        enabled = (grant and grant.get("creator_editor") == EDITOR_RELEASE
                   and (grant.get("image_digest"), grant.get("registry_digest")) in scope.runtime_images
                   and _signed_creative_runtime(grant) and grant.get("cache_revisions") == revisions)
        extra = SWITCHING_RELEASES.get(scope, ()) if enabled else ()
        required = [I2V_WEIGHTS if renderer == creator_wan_i2v.MODEL else WAN_CACHE for renderer in extra]
        models = (scope.renderer, *extra) if all(revisions.get(k) == v for k, v in required) else (scope.renderer,)
        result = {"tier": "Essential" if scope.renderer == WAN else "Pro",
                  "models": model_registry(scope.renderer, models, lambda _: cache_ready, device=scope.gpu)}
        if enabled:
            result["editor"] = EDITOR_RELEASE
            for grants, key in ((MUSIC_RELEASES, "music"), (EFFECT_RELEASES, "effects")):
                if scope in grants:
                    cache, pin, image = grants[scope]
                    if grant["registry_digest"] == image and revisions.get(cache) == pin:
                        result[key] = True
        return result
    return None


def video_edition(gpu, count):
    """Commercial shape only. An edition never grants a host, runtime or account access."""
    if type(count) is not int:
        return None
    if count == 1 and gpu in ("RTX 4080", "RTX 4080 SUPER", "RTX 5080", "RTX 4090"):
        return "Essential"
    if (gpu, count) in (("RTX 4090", 4), ("RTX 5080", 5)):
        return "Pro"
    return None


def studio_package(config, host, model_id, count, contract):
    """Describe a released hardware package. This never issues an editor grant."""
    policy = config.get("creator_editor")
    profile = {"host": host, "model": model_id, "gpu_count": count}
    if (not isinstance(policy, dict) or policy.get("release") != EDITOR_RELEASE
            or policy.get("bundle") != EDITOR_RELEASE or not isinstance(policy.get("profiles"), list)
            or profile not in policy["profiles"] or contract.get("template_id") != "comfyui-video"
            or contract.get("gpu_count") != count or not _signed_creative_runtime(contract)):
        return None
    scope = next((s for s in AUDIO_IMAGES if (s.host, s.model_id, s.count) == (host, model_id, count)
                  and contract.get("gpu_model") == "NVIDIA GeForce " + s.gpu
                  and (contract.get("image_digest"), contract.get("registry_digest")) in s.runtime_images
                  and contract.get("registry_digest") == AUDIO_IMAGES[s]), None)
    pins = contract.get("cache_revisions")
    if (not scope or video_edition(scope.gpu, count) != ("Pro" if scope in PRO_WORKSPACES else "Essential")
            or not isinstance(pins, dict) or not all(pins.get(k) == v for k, v in scope.caches)):
        return None
    required = dict(scope.caches)
    if scope in PRO_WORKSPACES:
        required.update((I2V_WEIGHTS, WAN_CACHE))
    for release in (MUSIC_RELEASES, EFFECT_RELEASES):
        key, revision, digest = release[scope]
        if digest != contract["registry_digest"]:
            return None
        required[key] = revision
    if any(key in pins and pins[key] != revision for key, revision in required.items()):
        return None
    return scope, required


def complete_studio_package(package, grant):
    if not package or not grant or grant.get("creator_editor") != EDITOR_RELEASE:
        return False
    scope, required = package
    return ((scope not in PRO_WORKSPACES or SWITCHING_RELEASES.get(scope) == (creator_wan_i2v.MODEL, WAN))
            and all(grant["cache_revisions"].get(k) == v for k, v in required.items()))


def studio_comparison(package, ready, granted):
    """Return display capabilities only, separate from the deployment authority."""
    scope, _ = package
    rows = model_registry(scope.renderer, (scope.renderer, *SWITCHING_RELEASES.get(scope, ())),
                          lambda _: ready, device=scope.gpu)
    fields = ("id", "name", "fps", "text_to_video", "image_conditioning", "native_sizes")
    return {"tier": video_edition(scope.gpu, scope.count),
            "models": [{key: row[key] for key in fields} for row in rows],
            "music": True, "effects": True, "studio_package": True,
            **({"editor": EDITOR_RELEASE} if granted else {})}


IMAGE_RELEASE = "image-28.2"
IMAGE_PREVIOUS = "image-28.1"
IMAGE_PRIMARY = "comfyui-image-flux2-klein-4b"
IMAGE_PINS = {
    "flux2-klein-4b-fp8": "5b4408e59397a4a37ccb46afe426d8ed86379441",
    "sdxl-base-1.0": "462165984030d82259a11f4367a4eed129e94a7b",
}
IMAGE_ADDITIONS = {
    "segment": ("birefnet-lite","2ae66b9b0d60c56f52edeb37328a1fa5e425bfcc"),
    "zimage": ("z-image-turbo-bf16","6fc90a3b1b653e935a0d175e260736de25b84df5"),
    "base": ("flux2-klein-base-4b","a3b4f4849157f664bdbc776fd7453c2783562f4d"),
}
IMAGE_DEVICES = {
    ("rig2", "NVIDIA GeForce RTX 4090"): WAN_IMAGE,
    ("rig4", "NVIDIA GeForce RTX 5080"): CLASSIC_CREATIVE_IMAGE,
    ("rig1", "NVIDIA GeForce RTX 4080"): WAN_IMAGE,
    ("rig1", "NVIDIA GeForce RTX 4080 SUPER"): WAN_IMAGE,
    ("rig3", "NVIDIA GeForce RTX 5080"): CLASSIC_CREATIVE_IMAGE,
}


def _image_scope(host, model, contract):
    identity = IMAGE_DEVICES.get((host, contract.get("gpu_model")))
    return (identity and model == IMAGE_PRIMARY and contract.get("template_id") == "comfyui-image"
            and contract.get("gpu_count") == 1 and contract.get("image_digest") == identity
            and contract.get("registry_digest") == WAN_IMAGE and _signed_creative_runtime(contract)
            and contract.get("cuda_version") == "12.8" and contract.get("template_version") == "phase5s")


def _approved_image_audience(policy):
    # The caller authenticates and checks deployment eligibility on every
    # request. This switch applies only to the current Image Studio release.
    return (policy.get("release") == IMAGE_RELEASE and policy.get("audience") == "approved"
            and not any(k in policy for k in ("previous", "temporary", "expires")))


def image_access(config, user_id):
    import time
    policy = config.get("image_studio")
    if not isinstance(policy, dict) or policy.get("release") not in (IMAGE_RELEASE,IMAGE_PREVIOUS) or not user_id:
        return False
    accounts = policy.get("allow_account_ids")
    if not _approved_image_audience(policy) and (not isinstance(accounts, list) or user_id not in accounts):
        return False
    temporary = policy.get("temporary", [])
    expiry = policy.get("expires", 0)
    return isinstance(temporary, list) and (user_id not in temporary or
            (type(expiry) is int and time.time() < expiry))


# The signed configuration, host and exact GPU must all match. Enabling
# public admission also requires the separate, reviewed commercial policy.
IMAGE_PRO_CONFIGURATION = "mc-image281-pro-rig2-4090-1g"
IMAGE_PRO_QUALIFIED = {
    (IMAGE_PRO_CONFIGURATION, "rig2", "NVIDIA GeForce RTX 4090"):
        ("creative", "qwen-edit", "creative-base", "portable"),
}
IMAGE_PRO_CACHE = ("qwen-image-edit-2511-fp8mixed", "f68ace85e60b4a02a323e394253731947657b7d2")
IMAGE_PRO_REQUIRED = frozenset(("creative", "qwen-edit", "portable"))


def _image_pro_features(configuration, host, gpu, requested, features):
    if not isinstance(configuration, str) or not configuration.startswith("mc-image281-pro-"):
        return []
    flags = IMAGE_PRO_QUALIFIED.get((configuration, host, gpu), ())
    if not IMAGE_PRO_REQUIRED.issubset(flags) or "portable" not in features:
        return []
    extra = [s for s in ("creative", "qwen-edit", "creative-base") if s in requested and s in flags]
    if "creative-base" in extra and "base" not in features:
        return []
    return extra if IMAGE_PRO_REQUIRED.issubset(features + extra) else []


def image_contract(config, user_id, host, model, count, contract, *, configuration_id=""):
    policy = config.get("image_studio")
    if not image_access(config, user_id):
        return contract
    # Keep the existing founder scope intact during a time-limited QA rollout.
    previous = policy.get("previous")
    if previous is not None and user_id not in policy.get("temporary", []):
        if (not isinstance(previous, dict) or previous.get("release") != IMAGE_PREVIOUS
                or not image_access({"image_studio": previous}, user_id)):
            return contract
        policy = previous
    if not isinstance(configuration_id, str):
        return contract
    profiles = policy.get("profiles")
    approved_placement = (_approved_image_audience(policy) and isinstance(profiles, list)
                          and {"host": host, "model": model, "gpu_count": count} in profiles)
    if (count != 1 or not (approved_placement or profile_enabled(policy, user_id, host, model, count))
            or policy.get("release") not in (IMAGE_RELEASE,IMAGE_PREVIOUS) or not _image_scope(host, model, contract)
            or contract.get("gpu_model") not in policy.get("devices", [])
            or contract.get("cache_revisions") != {"flux2-klein-4b-fp8": IMAGE_PINS["flux2-klein-4b-fp8"]}):
        return contract
    legacy=policy["release"]==IMAGE_PREVIOUS or "qualified" not in policy
    if legacy and host not in ("rig1","rig3"):
        return contract
    requested=policy.get("features",[])
    if "qualified" in policy:
        # Never reuse a host's trial results on a similar board.
        rows=policy["qualified"]
        key=host+"/"+contract["gpu_model"]
        if not isinstance(rows,dict) or not isinstance(rows.get(key),list):
            return contract
        requested=[s for s in requested if s in rows[key]]
    features=_image_features(host,requested,legacy)
    portable = config.get("creator_portability") or {}
    if portable.get("enabled") is True and policy.get("signed_projects") is True:
        features.append("portable")
    if configuration_id.startswith("mc-image281-pro-"):
        extra = _image_pro_features(configuration_id, host, contract["gpu_model"], requested, features)
        accounts = policy.get("pro_account_ids")
        published = approved_placement and policy.get("pro_audience") == "approved"
        if legacy or not extra or not (published or isinstance(accounts, list) and user_id in accounts):
            return contract
        features.extend(extra)
        contract = {**contract, "image_pro_configuration": configuration_id}
    return {**contract, "image_studio": policy["release"], "image_features": features,
            "cache_revisions": _image_pins(features)}


def _image_pins(features):
    return {**IMAGE_PINS, **(dict([IMAGE_PRO_CACHE]) if "qwen-edit" in features else {}), **dict(item for name,item in IMAGE_ADDITIONS.items() if name in features)}


def _image_features(host, requested, legacy):
    allowed=["inpaint","remove","expand","enhance"]
    if not legacy or host=="rig3":
        allowed.append("large")
        if "enhance" in requested:
            allowed.append("photo")
            if "photo" in requested:
                if not legacy:
                    allowed.append("resolve")
                if legacy or "resolve" in requested:
                    allowed.append("ultra")
    if not legacy:
        allowed.append("segment")
        if host in ("rig2","rig3","rig4"):
            allowed.extend(("zimage","base"))
    result=[s for s in allowed if s in requested]
    if host in ("rig3","rig4") and ("zimage" in result or "base" in result):
        result.append("compact")
    return result


def image_runtime_config(host, spec):
    contract = spec.get("template_qualification") or {}
    release=contract.get("image_studio")
    legacy=release==IMAGE_PREVIOUS
    if release not in (IMAGE_RELEASE,IMAGE_PREVIOUS) or legacy and host not in ("rig1","rig3"):
        return {}
    requested=contract.get("image_features",[])
    if not isinstance(requested,list) or not all(isinstance(s,str) for s in requested):
        return {}
    features=_image_features(host,requested,legacy)
    if "portable" in requested:
        features.append("portable")
    if "image_pro_configuration" in contract:
        extra = _image_pro_features(contract["image_pro_configuration"], host, contract.get("gpu_model"), requested, features)
        if legacy or not extra:
            return {}
        features.extend(extra)
    if set(features)!=set(requested) or len(features)!=len(requested):
        return {}
    entries=spec.get("model_cache_mounts") or ()
    mounts={m["cache_id"]:m.get("revision") for m in entries}
    if (not _image_scope(host, spec.get("model_id"), contract)
            or spec.get("image_id") != contract["image_digest"] or len(spec.get("gpu_uuids") or []) != 1
            or len(mounts)!=len(entries) or mounts != _image_pins(features) or contract.get("cache_revisions") != mounts
            or int(spec.get("memory_mb") or 0) < (20480 if host=="rig2" else 16384)
            or int(spec.get("vcpus") or 0) < int(contract.get("min_vcpus") or 1)):
        return {}
    models=["flux2-klein-4b", "sdxl-base-1.0"]
    models.extend(IMAGE_ADDITIONS[name][0] for name in ("zimage","base") if name in features)
    if "qwen-edit" in features:
        models.append(IMAGE_PRO_CACHE[0])
    return {"image_studio":release,"image_models":models,"image_device":contract["gpu_model"],
            "image_features":features}
