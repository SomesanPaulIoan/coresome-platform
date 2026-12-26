"""Guided generation limits and the browser's capability contract."""

WAN = "wan22-ti2v-5b"
WAN_SCOPE = "comfyui-video-wan22-ti2v-5b"

WAN_IMAGE = "sha256:d4bd50c5e0caaee46e736fbee1cdc55d5a6f246654bb958f8ed20bdccaff8488"
WAN_REVISION = "5df3a4a3ed0628002308022198249dbbbd045d09"


def qualified_scope(host, spec):
    contract = spec.get("template_qualification") or {}
    return (
        host == "rig2"
        and spec.get("model_id") == WAN_SCOPE
        and len(spec.get("gpu_uuids") or ()) == 1
        and spec.get("image_id") == WAN_IMAGE
        and contract.get("registry_digest") == WAN_IMAGE
        and contract.get("template_id") == "comfyui-video"
        and contract.get("gpu_model") == "NVIDIA GeForce RTX 4090"
        and contract.get("driver_min") == "580.178.04"
        and contract.get("driver_max_exclusive") == "581.0.0"
        and contract.get("signature_required") is True
        and contract.get("sbom_required") is True
        and int(spec.get("memory_mb") or 0) >= 20480
        and int(spec.get("vcpus") or 0) >= 8
        and any(mount.get("cache_id") == "wan2.2-ti2v-5b" and mount.get("revision") == WAN_REVISION
                for mount in spec.get("model_cache_mounts") or ())
    )


# Native inference and encoded output are independent. Post-processing never
# enlarges the inference canvas or changes the playback rate.
WAN_NATIVE = {
    (832, 480): (49,), (480, 832): (49, 81), (672, 896): (49,),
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
    if model == WAN and studio:
        return {
            "alignment": 32, "default": (832, 480), "fps": 24, "default_frames": 49,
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
    if studio:
        allowed = WAN_NATIVE.get((width, height))
        if not allowed:
            available = ", ".join(f"{w} × {h}" for w, h in WAN_NATIVE)
            raise ValueError(f"Choose a measured Wan native canvas for this GPU: {available}.")
    else:
        alignment = caps["alignment"]
        if not all(lo <= n <= hi and n % alignment == 0 for lo, n, hi in
                   zip(caps["minimum"], (width, height), caps["maximum"])):
            low, high = caps["minimum"], caps["maximum"]
            raise ValueError(
                f"Use {alignment}-pixel multiples. Width {low[0]}–{high[0]}, height {low[1]}–{high[1]}."
            )
        allowed = caps["frames"]
    length = None
    if caps["fps"]:
        length = integer(body.get("length", caps["default_frames"]), "Frame count")
        if length not in allowed:
            raise ValueError(f"Choose a supported frame count for these dimensions: {', '.join(map(str, allowed))}.")
    return width, height, length


def studio_resolution(body):
    preset_id = body.get("aspect", "16:9")
    if preset_id == "custom":
        width, height, length = dimensions(WAN, body, studio=True)
        output = (width, height)
    else:
        preset = next((p for p in capability(WAN, studio=True)["presets"] if p["id"] == preset_id), None)
        if preset is None:
            raise ValueError("Choose an available aspect ratio.")
        native = preset["native"]
        width, height, length = dimensions(
            WAN, {**body, "width": native[0], "height": native[1]}, studio=True,
        )
        output = preset["output"]
    return {"aspect": preset_id, "width": width, "height": height, "length": length,
            "output_width": output[0], "output_height": output[1], "fps": 24}
