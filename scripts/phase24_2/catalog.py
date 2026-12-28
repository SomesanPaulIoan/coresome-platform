"""Generate the public capability matrix from a saved public models response."""
import argparse
from decimal import Decimal
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from coresome import creator_capabilities as caps
from coresome.inference_profiles import PROFILES


# The catalog can list both pipeline and tensor parallelism for identical
# hardware. Mark only the configuration actually admitted during acceptance.
MANAGED_CONFIGS = {
    "vllm-deepseek-r1-distill-qwen-7b": "mc-phase23-2-deepseek-r1-distill-qwen-7b-rtx4090-single",
    "vllm-qwen3-14b-awq": "mc-qwen3-14b-awq-blackwell-tp2-remediated",
    "vllm-qwen3-32b-awq": "mc-qwen3-32b-awq-ada-tp2-remediated",
    "vllm-qwen2.5-72b-instruct-awq": "mc-phase3d-vllm-qwen2.5-72b-instruct-awq-rig2-4090-4g-tp4",
}


def details(model, config):
    app = model["template_id"]
    limits = model["limits"]
    if not config:
        return ("Pending qualification", "No deployable configuration or price", "—", "—", "—")
    if app == "comfyui-video":
        if model["id"] == "comfyui-video-wan21-1.3b":
            return ("Guided text to video", "240–832 × 240–480, step 16. 9/17/25/33 frames at 16 fps (0.5625–2.0625 s)",
                    "Guided video only", "None", "None")
        scope, = [s for s in caps.VIDEO_SCOPES if s.model_id == model["id"] and s.count == config["gpu_count"]
                  and config["gpu_model"] == "NVIDIA GeForce " + s.gpu]
        native = caps.capability(scope.renderer, studio=True)
        mode = "Image required" if native.get("image_required") else (
            "Text or image" if native["image_conditioning"] else "Text only")
        fps = native["fps"]
        sizes = []
        for entry in native["native_sizes"]:
            choices = ", ".join(f"{n}f ({n/fps:.4f} s)" for n in entry["frames"])
            sizes.append("×".join(map(str, entry["size"])) + " · " + choices)
        return (f"{mode} · {fps} fps", "<br>".join(sizes), "Studio MP4¹",
                "One final frame" if native["image_conditioning"] else "No conditioning", "Studio audio²")
    if app == "comfyui-image":
        mode = ", ".join(w.replace("_", " ") for w in limits["workflows"])
        if "verified_resolutions" in limits:
            sizes = ", ".join(limits["verified_resolutions"]) + " verified"
        elif "verified_width" in limits:
            sizes = f'{limits["verified_width"]}×{limits["verified_height"]}'
        else:
            sizes = f'{limits.get("min_width", 256)}–{limits["max_width"]} per side, step 64'
        return mode, sizes, "Still image", "—", "—"
    if app == "audio-transcribe":
        return "Transcription", "Speech with timestamps", "TXT, SRT, VTT", "—", "Input audio"
    if app.endswith("finetune"):
        variant, = re.findall(r"(?<![a-z])q?lora", config["id"].lower())
        return variant.upper(), "Pinned base and adapter", "Checkpoints, adapter", "Resume", "—"
    if app == "ollama":
        context = limits.get("configured_context_window")
        return "Playground chat", f"{context} configured tokens" if context else "Runtime context applies", "Text", "History", "—"
    if app != "vllm-cuda":
        raise ValueError("Review new application")
    mode = re.search(r"-(dp|tp|pp)([0-9]+)", config["id"])
    context = limits.get("tested_contexts") or ([limits["tested_context_length"]] if "tested_context_length" in limits else [])
    bound = "Tested tokens " + "/".join(map(str, context)) if context else "Profile context applies"
    label = "Private inference"
    if config["id"].partition(":")[0] == MANAGED_CONFIGS.get(model["id"]):
        profile = PROFILES[model["id"]]
        if (config["gpu_model"], config["gpu_count"], config.get("template_id", app)) != (
                profile.gpu, profile.gpu_count, profile.template_id):
            raise ValueError("Managed profile changed. Review production eligibility.")
        label = "Managed API³"
        bound = f"{profile.context} context · {profile.output_limit} max output tokens"
    return label + (" " + mode[0][1:].upper() if mode else ""), bound, "Text", "Client context", "—"


def render(data):
    lines = ["# Coresome capabilities and rental rates", "",
             f'Public catalog snapshot at {data["generated_at"]}. Each line represents one listed hardware choice. '
             'Availability can change. Rates are USD per hour for the entire configuration. The signed quote controls the final price and storage policy.',
             "", "A dash means the feature does not apply or is unavailable. Frame counts describe native generation. "
             "Only rows marked for final-frame conditioning can extend a video. A new workspace always requires a separate deployment.",
             "", "| Model | Application | GPU and location | USD/h | Mode | Native generation or limits | Output | Continuation | Audio |",
             "|---|---|---|---:|---|---|---|---|---|"]
    for model in data["models"]:
        for config in model["configurations"] or [None]:
            gpu = price = "—"
            if config:
                gpu = f'{config["gpu_count"]} × {config["gpu_model"].removeprefix("NVIDIA GeForce ")} · {config["location"].split(",")[0]}'
                price = f'{Decimal(str(config["hourly_usd"])):.2f}'
            row = (model["name"], model["template_name"], gpu, price, *details(model, config))
            lines.append("| " + " | ".join(x.replace("|", "&#124;") for x in row) + " |")
    lines.extend(["", "¹ Studio MP4 can retain project dimensions or use a delivery preset. A 16:9 export from 832×480 crops to 832×468. "
                  "HD 1280×720 is native only on the indicated 49-frame profile. Other larger deliveries use scaling. "
                  "1080p and 4K are upscaled. 4K requires 16:9 or 9:16, up to 30 seconds and 30 fps. "
                  "60 fps is interpolation for eligible 480p-class clips up to 180 frames each, 30 seconds total and 720p output. "
                  "Choosing a different export rate never generates additional native action.",
                  "", "² Studio audio is optional. Mix background sound and narration, choose a licensed German, English, Spanish, French or Romanian voice, "
                  "and export captions as SRT or VTT. A native Wan take has no generated soundtrack.",
                  "", "³ [Managed API](INSTANCE_INFERENCE_API.md) requires an explicitly enabled Founding Beta account and a matching new deployment. "
                  "Private model servers and Ollama Playground do not grant an external API key. "
                  "DP and TP identify data and tensor parallelism. Fine-tuning requires a compatible dataset and base model.",
                  ""])
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    args = parser.parse_args()
    print(render(json.loads(args.snapshot.read_text())), end="")
