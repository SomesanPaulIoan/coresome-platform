"""Loopback application bridge for qualified Coresome browser applications.

The authenticated gateway is the only browser-facing component. This helper
runs inside the customer container and exposes a small, allowlisted API for
ComfyUI or Ollama. It never accepts arbitrary upstream URLs, model URLs, host
paths, or shell commands.
"""

from __future__ import annotations

import hashlib
import http.client
import math
import json
import mimetypes
import os
import queue
import re
import secrets
import shutil
import socket
import subprocess
import tempfile
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from contextlib import closing
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any


if __package__:
    from . import creator_a14b, creator_capabilities, creator_media, creator_qwen_image, creator_storyboard, creator_storyboard_cpu, creator_wan_i2v
    from .creator_queue import Conflict as CreatorConflict, CreatorQueue
    from . import creator_narration, creator_portability, creator_music, creator_effects
else:
    # The supervisor uses -I. Only import siblings from the verified,
    # read-only runtime helper directory.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        import creator_a14b
        import creator_capabilities
        import creator_media
        import creator_narration
        import creator_music
        import creator_effects
        import creator_portability
        import creator_qwen_image
        import creator_storyboard
        import creator_storyboard_cpu
        import creator_wan_i2v
        from creator_queue import Conflict as CreatorConflict, CreatorQueue
    finally:
        sys.path.pop(0)


WORKSPACE = Path("/workspace")
COMFY_BASE = WORKSPACE / "ComfyUI"
MODEL_CACHE_ROOT = Path(
    os.environ.get("CORESOME_MODEL_CACHE_ROOT", "/opt/coresome/models")
)
APP_PORT = 8899
MAX_JSON = 256 * 1024
MAX_UPLOAD = 32 * 1024 * 1024
FILE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._ -]{0,180}$")

COMFY_MODELS: dict[str, dict[str, Any]] = {
    "sd15": {
        "name": "Stable Diffusion 1.5",
        "description": "512 px image generation and image-to-image workflows.",
        "license": "CreativeML OpenRAIL-M",
        "profile": "image",
        "required_vram_gb": 8,
        "workflows": ["text_to_image", "image_to_image", "upscale"],
        "files": [
            {
                "repository": "stable-diffusion-v1-5/stable-diffusion-v1-5",
                "revision": "451f4fe16113bff5a5d2269ed5ad43b0592e9a14",
                "remote": "v1-5-pruned-emaonly.safetensors",
                "destination": "models/checkpoints/sd15.safetensors",
                "sha256": "6ce0161689b3853acaa03779ec93eafe75a02f4ced659bee03f50797806fa2fa",
                "size": 4_265_146_304,
            }
        ],
    },
    "sdxl-base-1.0": {
        "name": "Stable Diffusion XL Base 1.0",
        "description": "Higher-resolution 1024 px image generation with better prompt adherence.",
        "license": "OpenRAIL++-1.0",
        "profile": "image",
        "required_vram_gb": 12,
        "workflows": ["text_to_image", "image_to_image"],
        "checkpoint_name": "sd_xl_base_1.0.safetensors",
        "shared_cache_id": "sdxl-base-1.0",
        "shared_cache_file": "sd_xl_base_1.0.safetensors",
        "files": [
            {
                "repository": "stabilityai/stable-diffusion-xl-base-1.0",
                "revision": "462165984030d82259a11f4367a4eed129e94a7b",
                "remote": "sd_xl_base_1.0.safetensors",
                "destination": "models/checkpoints/sd_xl_base_1.0.safetensors",
                "sha256": "31e35c80fc4829d14f90153f4c74cd59c90b779f6afe05a74cd6120b893f7e5b",
                "size": 6_938_078_334,
            }
        ],
    },
    "wan21-t2v-1.3b": {
        "name": "Wan 2.1 T2V 1.3B",
        "description": "Short text-to-video clips with the ComfyUI native Wan workflow.",
        "license": "Apache-2.0",
        "profile": "video",
        "required_vram_gb": 8,
        "workflows": ["text_to_video"],
        "files": [
            {
                "repository": "Comfy-Org/Wan_2.1_ComfyUI_repackaged",
                "revision": "d6258323e18f14c60d37899da97ca555f3118259",
                "remote": "split_files/diffusion_models/wan2.1_t2v_1.3B_fp16.safetensors",
                "destination": "models/diffusion_models/wan2.1_t2v_1.3B_fp16.safetensors",
                "sha256": "be531024cd9018cb5b48c40cfbb6a6191645b1c792eb8bf4f8c1c6e10f924dc5",
                "size": 2_838_303_560,
            },
            {
                "repository": "Comfy-Org/Wan_2.1_ComfyUI_repackaged",
                "revision": "d6258323e18f14c60d37899da97ca555f3118259",
                "remote": "split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors",
                "destination": "models/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors",
                "sha256": "c3355d30191f1f066b26d93fba017ae9809dce6c627dda5f6a66eaa651204f68",
                "size": 6_735_906_897,
            },
            {
                "repository": "Comfy-Org/Wan_2.1_ComfyUI_repackaged",
                "revision": "d6258323e18f14c60d37899da97ca555f3118259",
                "remote": "split_files/vae/wan_2.1_vae.safetensors",
                "destination": "models/vae/wan_2.1_vae.safetensors",
                "sha256": "2fc39d31359a4b0a64f55876d8ff7fa8d780956ae2cb13463b0223e15148976b",
                "size": 253_815_318,
            },
        ],
    },
    "flux2-klein-4b": {
        "name": "FLUX.2 Klein 4B",
        "description": "Current Apache-2.0 fast image generation and instruction-based image editing at up to 1536 px.",
        "license": "Apache-2.0",
        "profile": "image",
        "required_vram_gb": 13,
        "workflows": ["text_to_image", "image_to_image"],
        "shared_cache_id": "flux2-klein-4b-fp8",
        "shared_cache_files": [
            {
                "cache_file": "diffusion_models/flux-2-klein-4b-fp8.safetensors",
                "destination": "models/diffusion_models/flux-2-klein-4b-fp8.safetensors",
            },
            {
                "cache_file": "text_encoders/qwen_3_4b.safetensors",
                "destination": "models/text_encoders/qwen_3_4b.safetensors",
            },
            {
                "cache_file": "vae/flux2-vae.safetensors",
                "destination": "models/vae/flux2-vae.safetensors",
            },
        ],
        "files": [
            {
                "repository": "black-forest-labs/FLUX.2-klein-4b-fp8",
                "revision": "5b4408e59397a4a37ccb46afe426d8ed86379441",
                "remote": "flux-2-klein-4b-fp8.safetensors",
                "destination": "models/diffusion_models/flux-2-klein-4b-fp8.safetensors",
                "sha256": "97ed34fe0567e436200f2faee3939b88f2b5d99f8af2a4dc16532c4245c0ccb6",
                "size": 4_070_624_520,
            },
            {
                "repository": "Comfy-Org/Flux-2-Klein-4B",
                "revision": "5b3abca5c0dc1ecd4eaf3340868d09063fc1c965",
                "remote": "split_files/text_encoders/qwen_3_4b.safetensors",
                "destination": "models/text_encoders/qwen_3_4b.safetensors",
                "sha256": "6c671498573ac2f7a5501502ccce8d2b08ea6ca2f661c458e708f36b36edfc5a",
                "size": 8_044_982_048,
            },
            {
                "repository": "Comfy-Org/Flux-2-Klein-4B",
                "revision": "5b3abca5c0dc1ecd4eaf3340868d09063fc1c965",
                "remote": "split_files/vae/flux2-vae.safetensors",
                "destination": "models/vae/flux2-vae.safetensors",
                "sha256": "868fe7b343cc8f3a19dbcfcafbc3d5f888802be3f89bd81b65b3621a066ce8f3",
                "size": 336_211_292,
            },
        ],
    },
    "wan22-ti2v-5b": {
        "name": "Wan 2.2 TI2V 5B",
        "description": "Apache-2.0 text-to-video and image-to-video with 24 fps output and 480p/720p workflows.",
        "license": "Apache-2.0",
        "profile": "video",
        "required_vram_gb": 20,
        "workflows": ["text_to_video", "image_to_video"],
        "shared_cache_id": "wan2.2-ti2v-5b",
        "shared_cache_files": [
            {
                "cache_file": "diffusion_models/wan2.2_ti2v_5B_fp16.safetensors",
                "destination": "models/diffusion_models/wan2.2_ti2v_5B_fp16.safetensors",
            },
            {
                "cache_file": "text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors",
                "destination": "models/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors",
            },
            {
                "cache_file": "vae/wan2.2_vae.safetensors",
                "destination": "models/vae/wan2.2_vae.safetensors",
            },
        ],
        "files": [
            {
                "repository": "Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
                "revision": "5df3a4a3ed0628002308022198249dbbbd045d09",
                "remote": "split_files/diffusion_models/wan2.2_ti2v_5B_fp16.safetensors",
                "destination": "models/diffusion_models/wan2.2_ti2v_5B_fp16.safetensors",
                "sha256": "456f901338bd9eadbded3828b819109a9b68e8a525ca5cf8d0049a69fcfeca1e",
                "size": 9_999_658_848,
            },
            {
                "repository": "Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
                "revision": "5df3a4a3ed0628002308022198249dbbbd045d09",
                "remote": "split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors",
                "destination": "models/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors",
                "sha256": "c3355d30191f1f066b26d93fba017ae9809dce6c627dda5f6a66eaa651204f68",
                "size": 6_735_906_897,
            },
            {
                "repository": "Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
                "revision": "5df3a4a3ed0628002308022198249dbbbd045d09",
                "remote": "split_files/vae/wan2.2_vae.safetensors",
                "destination": "models/vae/wan2.2_vae.safetensors",
                "sha256": "e40321bd36b9709991dae2530eb4ac303dd168276980d3e9bc4b6e2b75fed156",
                "size": 1_409_400_960,
            },
        ],
    },
}

OLLAMA_MODELS: dict[str, dict[str, Any]] = {
    "qwen2.5:0.5b": {
        "name": "Qwen 2.5 0.5B",
        "description": "Small Apache-2.0 instruct model for fast responses and quick tests.",
        "license": "Apache-2.0",
        "family": "Qwen",
        "cache_id": "ollama-qwen2.5-0.5b",
        "source_type": "ollama-oci",
        "revision": "sha256:a8b0c51577010a279d933d14c2a8ab4b268079d44c5c8830c0a93900f1827c67",
        "required_vram_gb": 2,
        "recommended_vram_gb": 8,
        "total_bytes": 397823196,
        "shared_only": True,
    },
    "qwen3:8b": {
        "name": "Qwen3 8B",
        "description": "Current Apache-2.0 multilingual model with reasoning and tool use.",
        "license": "Apache-2.0",
        "family": "Qwen",
        "cache_id": "ollama-qwen3-8b",
        "source_type": "ollama-oci",
        "revision": "sha256:500a1f067a9f782620b40bee6f7b0c89e17ae61f686b92c24933e4ca4b2b8b41",
        "required_vram_gb": 8,
        "recommended_vram_gb": 12,
        "total_bytes": 5225390045,
        "shared_only": True,
    },
    "qwen2.5-coder:7b": {
        "name": "Qwen 2.5 Coder 7B",
        "description": "Apache-2.0 coding, debugging and repository assistant model.",
        "license": "Apache-2.0",
        "family": "Qwen Coder",
        "cache_id": "ollama-qwen2.5-coder-7b",
        "source_type": "ollama-oci",
        "revision": "sha256:dae161e27b0e90dd1856c8bb3209201fd6736d8eb66298e75ed87571486f4364",
        "required_vram_gb": 6,
        "recommended_vram_gb": 10,
        "total_bytes": 4683089440,
        "shared_only": True,
    },
    "deepseek-r1:7b": {
        "name": "DeepSeek R1 Distill 7B",
        "description": "MIT-licensed reasoning model distilled into a compact 7B family.",
        "license": "MIT",
        "family": "DeepSeek R1 Distill",
        "cache_id": "ollama-deepseek-r1-7b",
        "source_type": "ollama-oci",
        "revision": "sha256:755ced02ce7befdb13b7ca74e1e4d08cddba4986afdb63a480f2c93d3140383f",
        "required_vram_gb": 6,
        "recommended_vram_gb": 10,
        "total_bytes": 4683077317,
        "shared_only": True,
    },
    "mistral:7b": {
        "name": "Mistral 7B",
        "description": "Apache-2.0 general-purpose instruct model for multilingual workloads.",
        "license": "Apache-2.0",
        "family": "Mistral",
        "cache_id": "ollama-mistral-7b",
        "source_type": "ollama-oci",
        "revision": "sha256:6577803aa9a036369e481d648a2baebb381ebc6e897f2bb9a766a2aa7bfbc1cf",
        "required_vram_gb": 6,
        "recommended_vram_gb": 10,
        "total_bytes": 4372826261,
        "shared_only": True,
    },
}

AUDIO_MODELS: dict[str, dict[str, Any]] = {
    "faster-whisper-large-v3": {
        "name": "Whisper Large v3",
        "description": "Multilingual speech recognition with timestamps, including Romanian, SRT and VTT export.",
        "license": "MIT",
        "cache_id": "faster-whisper-large-v3",
        "required_vram_gb": 4,
        "weights_bytes": 3_090_835_702,
        "compute_type": "float16",
    }
}
OLLAMA_THINKING_MODELS = {"qwen3:8b", "deepseek-r1:7b"}
AUDIO_INPUT = WORKSPACE / "audio" / "input"
AUDIO_OUTPUT = WORKSPACE / "audio" / "output"
AUDIO_EXTENSIONS = {".wav", ".mp3", ".m4a", ".flac", ".ogg", ".opus", ".webm", ".mp4"}
AUDIO_LOADED: dict[str, Any] = {"model_id": "", "model": None}
AUDIO_LOAD_LOCK = threading.Lock()


def _ollama_chat_payload(
    model: str,
    prompt: str,
    *,
    max_tokens: int,
    context_length: int,
    allow_thinking: bool = False,
) -> dict[str, Any]:
    max_output_tokens = 2048 if model.startswith("deepseek-r1:") else 512
    payload: dict[str, Any] = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
        "options": {
            "num_predict": max(1, min(max_output_tokens, int(max_tokens))),
            "num_ctx": max(512, min(32768, int(context_length))),
        },
    }
    if model in OLLAMA_THINKING_MODELS:
        payload["think"] = bool(allow_thinking)
    return payload

STATE_LOCK = threading.Lock()
MODEL_STATES: dict[str, dict[str, Any]] = {}
JOBS: dict[str, dict[str, Any]] = {}
CREATOR: CreatorQueue | None = None
STORYBOARD_MODELS = {"qwen2.5-coder:7b"}
STORYBOARD_LOCK = threading.Lock()
CHAT_LOCK = threading.Lock()
ACTIVE_CHAT: dict[str, Any] = {}
CHAT_DEADLINE = 180
CHAT_HISTORY_FILE = ".coresome-playground.json"
CHAT_HISTORY_LIMIT = 256 * 1024
TRAINING = None


def _training_studio():
    global TRAINING
    with STATE_LOCK:
        if TRAINING is None:
            if __package__:
                from . import training_studio
            else:
                sys.path.insert(0, str(Path(__file__).resolve().parent))
                try:
                    import training_studio
                finally:
                    sys.path.pop(0)
            TRAINING = training_studio.TrainingStudio(
                WORKSPACE / "Training", Path(__file__).with_name("finetune_lora.py"), method=_training_method(),
            )
        return TRAINING


def _playground_payload(body, available):
    allowed = {"model", "messages", "max_tokens", "temperature", "top_p", "seed"}
    model = body.get("model")
    if set(body) - allowed or not isinstance(model, str) or model not in available:
        raise ValueError("Select an installed model and supported generation settings.")
    messages = body.get("messages")
    if not isinstance(messages, list) or not 1 <= len(messages) <= 25:
        raise ValueError("Send one to 25 messages.")
    roles = []
    total = 0
    for entry in messages:
        if not isinstance(entry, dict) or set(entry) != {"role", "content"}:
            raise ValueError("Messages may contain only a role and text.")
        role, content = entry["role"], entry["content"]
        if role not in ("system", "user", "assistant") or not isinstance(content, str) or not content.strip():
            raise ValueError("Each message needs a supported role and non-empty text.")
        total += len(content)
        roles.append(role)
    conversation = roles[1:] if roles[0] == "system" else roles
    if total > 12_000 or conversation != ["user", "assistant"] * (len(conversation) // 2) + ["user"]:
        raise ValueError("Send alternating user and assistant messages ending with a user message, up to 12,000 characters.")
    limit = 2048 if model.startswith("deepseek-r1:") else 512
    tokens = body.get("max_tokens", 128)
    if type(tokens) is not int or not 1 <= tokens <= limit:
        raise ValueError(f"Choose between 1 and {limit} output tokens for this model.")
    context_limit = 1024 if model == "qwen2.5:0.5b" else 4096
    payload = _ollama_chat_payload(model, messages[-1]["content"], max_tokens=tokens, context_length=context_limit,
                                   allow_thinking=model.startswith("deepseek-r1:"))
    payload.update(messages=messages, stream=True)
    for key, low, high in (("temperature", 0, 2), ("top_p", 0.01, 1)):
        if key in body:
            value = body[key]
            if type(value) not in (int, float) or not low <= value <= high:
                raise ValueError(f"{key} must be between {low} and {high}.")
            payload["options"][key] = value
    if "seed" in body:
        seed = body["seed"]
        if type(seed) is not int or not 0 <= seed < 2**31:
            raise ValueError("Seed must be an integer between 0 and 2147483647.")
        payload["options"]["seed"] = seed
    return payload


def _playground_history():
    try:
        with creator_media.open_owned(WORKSPACE, CHAT_HISTORY_FILE) as source:
            data = source.read(CHAT_HISTORY_LIMIT + 1)
        if len(data) > CHAT_HISTORY_LIMIT:
            raise ValueError("The conversation library exceeds the workspace history limit.")
        decoded = json.loads(data)
        if not isinstance(decoded, dict):
            raise ValueError("Invalid conversation library.")
        return decoded
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, RecursionError) as error:
        raise ValueError("Cannot load conversation history. Preserve the workspace file for recovery.") from error


def _save_playground_history(records):
    data = json.dumps(records, ensure_ascii=False, allow_nan=False).encode()
    storage = shutil.disk_usage(WORKSPACE)
    if len(data) > CHAT_HISTORY_LIMIT or storage.free - len(data) < storage.total // 5:
        raise ValueError("There is insufficient workspace storage for the conversation history.")
    with tempfile.NamedTemporaryFile(dir=WORKSPACE, prefix=".playground-", delete=False) as source:
        temporary = Path(source.name)
        try:
            source.write(data)
            source.flush()
            os.fsync(source.fileno())
            os.replace(temporary, WORKSPACE / CHAT_HISTORY_FILE)
        finally:
            temporary.unlink(missing_ok=True)


def _chat_book(records, model):
    # The original single chat stays readable until the first successful write.
    item = records.get(model, [])
    if isinstance(item, list):
        item = {"active": "main", "version": "initial",
                "chats": {"main": {"name": "First conversation", "messages": item}}}
    if (not isinstance(item, dict) or not isinstance(item.get("chats"), dict)
            or not isinstance(item.get("active"), str) or item["active"] not in item["chats"]
            or not isinstance(item.get("version"), str) or len(item["chats"]) > 24):
        raise ValueError("This conversation library cannot be read. Preserve the workspace file for recovery.")
    for key, chat in item["chats"].items():
        if (not re.fullmatch(r"main|[a-f0-9]{32}", key) or not isinstance(chat, dict)
                or not isinstance(chat.get("name"), str) or not 1 <= len(chat["name"]) <= 64
                or not isinstance(chat.get("messages"), list) or len(chat["messages"]) > 26
                or any(not isinstance(message, dict) or not isinstance(message.get("content"), str)
                       or message.get("role") not in ("system", "user", "assistant") for message in chat["messages"])):
            raise ValueError("Invalid conversation in workspace. Preserve the history file for recovery.")
    return item


def _chat_view(book):
    return {"messages": book["chats"][book["active"]]["messages"], "active": book["active"],
            "version": book["version"], "chats": [{"id": key, "name": item["name"]}
                                                  for key, item in book["chats"].items()]}


def _chat_mutation(model, body):
    with CHAT_LOCK:
        if ACTIVE_CHAT:
            raise CreatorConflict("Stop the active response before changing conversations.")
        records = _playground_history()
        book = _chat_book(records, model)
        chats = book["chats"]
        if body.get("version") != book["version"]:
            raise CreatorConflict("Conversation changed. Reload before editing.")
        action = body.get("action")
        if action in ("create", "rename"):
            value = body.get("name")
            if not isinstance(value, str) or not 1 <= len(value.strip()) <= 64 or not value.strip().isprintable():
                raise ValueError("Enter a conversation name of up to 64 characters.")
            name = value.strip()
            if any(row["name"].casefold() == name.casefold() for row in chats.values()):
                raise ValueError("Choose a different conversation name.")
            if action == "create":
                if len(chats) >= 24:
                    raise ValueError("This model has 24 conversations. Delete an unused one to make room.")
                book["active"] = uuid.uuid4().hex
                chats[book["active"]] = {"name": name, "messages": []}
            else:
                chats[book["active"]]["name"] = name
        elif action == "open" and isinstance(body.get("id"), str) and body["id"] in chats:
            book["active"] = body["id"]
        elif action == "delete" and body.get("id") == book["active"]:
            del chats[book["active"]]
            if not chats:
                chats["main"] = {"name": "First conversation", "messages": []}
            book["active"] = next(reversed(chats))
        else:
            raise ValueError("Choose a saved conversation for this model.")
        book["version"] = uuid.uuid4().hex
        records[model] = book
        _save_playground_history(records)
        return _chat_view(book)


def _remember_playground(payload, answer, version=None):
    model = payload["model"]
    messages = [*payload["messages"], {"role": "assistant", "content": answer[:12000]}]
    with CHAT_LOCK:
        histories = _playground_history()
        book = _chat_book(histories, model)
        if version is not None and version != book["version"]:
            raise ValueError("Conversation changed during generation.")
        book["chats"][book["active"]]["messages"] = messages
        book["version"] = uuid.uuid4().hex
        histories[model] = book
        _save_playground_history(histories)
        return book["version"]


def _playground_events(payload, upstream, started):
    content_seen = False
    size = 0
    while raw := upstream.readline(65537):
        size += len(raw)
        if len(raw) > 65536 or size > 1024 * 1024:
            raise ValueError("The model response exceeded its stream limit.")
        event = json.loads(raw)
        if not isinstance(event, dict) or event.get("error"):
            raise ValueError("The inference engine returned an error.")
        message = event.get("message") or {}
        token = message.get("content")
        if isinstance(token, str) and token:
            delta = {"type": "delta", "text": token}
            if not content_seen:
                delta["first_text_seconds"] = round(time.monotonic() - started, 3)
                content_seen = True
            yield delta
        if event.get("done") is True:
            metrics = {"type": "done", "context_limit": payload["options"]["num_ctx"]}
            for source, target in (("eval_count", "output_tokens"), ("prompt_eval_count", "input_tokens"),
                                   ("load_duration", "load_seconds"), ("eval_duration", "evaluation_seconds")):
                value = event.get(source)
                if type(value) is int and value >= 0:
                    metrics[target] = value if source.endswith("_count") else round(value / 1e9, 6)
            if metrics.get("evaluation_seconds") and metrics.get("output_tokens"):
                metrics["tokens_per_second"] = round(metrics["output_tokens"] / metrics["evaluation_seconds"], 2)
            yield metrics
            return
    raise ValueError("The inference stream ended before completion.")


def _run_playground(payload, port, session):
    events, stopped = session["events"], session["stopped"]

    def send(event):
        while not stopped.is_set():
            try:
                events.put(event, timeout=0.25)
                return
            except queue.Full:
                continue

    def connect(timeout):
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
        connection.connect()
        with CHAT_LOCK:
            session["socket"] = connection.sock
            if stopped.is_set():
                connection.close()
                raise ConnectionAbortedError
        return connection

    started = time.monotonic()
    try:
        status, processes = _upstream_json("/api/ps", timeout=5)
        if status != 200:
            raise ValueError
        resident = any(row.get("model", row.get("name")) == payload["model"]
                       and row.get("context_length") == payload["options"]["num_ctx"]
                       for row in processes.get("models", []))
        if not resident:
            send({"type": "loading"})
        with closing(connect(CHAT_DEADLINE)) as connection:
            connection.request("POST", "/api/chat", json.dumps(payload).encode(),
                               {"Content-Type": "application/json", "Connection": "close"})
            with connection.getresponse() as upstream:
                if upstream.status != 200:
                    raise ValueError
                answer = ""
                for event in _playground_events(payload, upstream, started):
                    if event["type"] == "delta" and len(answer) < 12000:
                        answer += event["text"][:12000 - len(answer)]
                    if event["type"] == "done" and answer.strip() and not stopped.is_set():
                        try:
                            event["history_version"] = _remember_playground(payload, answer, session.get("version"))
                        except (OSError, ValueError, RecursionError):
                            event["history_saved"] = False
                    send(event)
                    if stopped.is_set():
                        break
    except (OSError, ValueError, TypeError, AttributeError, http.client.HTTPException):
        send({"type": "error", "message": "Inference ended early. Try a shorter prompt or retry."})
    finally:
        with CHAT_LOCK:
            if ACTIVE_CHAT.get("session") is session:
                ACTIVE_CHAT.clear()


def _stop_playground(session):
    with CHAT_LOCK:
        session["stopped"].set()
        if session.get("socket") is not None:
            try:
                session["socket"].shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


def _creator_selected() -> bool:
    if (
        _kind() != "comfyui"
        or _comfy_profile() != "video"
        or os.environ.get("CORESOME_SELECTED_MODEL_ID") not in creator_capabilities.STUDIO_MODELS
    ):
        return False
    return _studio_enabled()


def _application_config() -> dict:
    try:
        config = json.loads(Path("/run/coresome/application.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return config if isinstance(config, dict) else {}


def _studio_enabled() -> bool:
    return _application_config().get("creator_studio") is True


def _training_method() -> str:
    return _application_config().get("training_method", "lora")


def _creator_model() -> str:
    model = creator_capabilities.STUDIO_MODELS[os.environ["CORESOME_SELECTED_MODEL_ID"]]
    if model == creator_capabilities.A14B:
        configured = _application_config().get("creator_model")
        if configured in creator_capabilities.A14B_BLACKWELL.values():
            return configured
    return model


def _qwen_image_selected() -> bool:
    return (
        _kind() == "comfyui" and _comfy_profile() == "image"
        and os.environ.get("CORESOME_SELECTED_MODEL_ID") == creator_qwen_image.SCOPE
        and _studio_enabled()
    )


def _music_enabled(model):
    return (_application_config().get("creator_music") == creator_music.REVISION
            and any(s.renderer == model and grant[:2] == (creator_music.MODEL, creator_music.REVISION)
                    for s, grant in creator_capabilities.MUSIC_RELEASES.items())
            and creator_music.ready())


def _effects_enabled(model):
    return (_application_config().get("creator_effects") == creator_effects.REVISION
            and any(s.renderer == model and grant[:2] == (creator_effects.PLANNER, creator_effects.REVISION)
                    for s, grant in creator_capabilities.EFFECT_RELEASES.items())
            and creator_effects.ready())


def _creator_controls(model):
    device = _application_config().get("creator_device")
    controls = creator_capabilities.studio_controls(
        model, storyboard=creator_storyboard_cpu.available(), voices=creator_narration.public_voices(), device=device,
    )
    def ready(renderer):
        if renderer == creator_capabilities.WAN:
            return _comfy_model_state(renderer).get("state") == "ready"
        if renderer == creator_wan_i2v.MODEL:
            return creator_wan_i2v.cache_ready()
        return creator_a14b.cache_ready(renderer)

    models = creator_capabilities.workspace_models(model, _application_config())
    if _application_config().get("creator_editor") == creator_capabilities.EDITOR_RELEASE:
        controls["timeline_schema"] = 1
    if _music_enabled(model):
        controls["music"] = {"id": creator_music.MODEL, "revision": creator_music.REVISION,
                             "name": "ACE-Step 1.5 Turbo", "seconds": list(creator_capabilities.MUSIC_SECONDS.get(model, (30,))),
                             "instrumental": True}
    if _effects_enabled(model):
        controls["effects"] = {"id": creator_effects.MODEL, "revision": creator_effects.REVISION,
                               "layers": creator_effects.LAYERS, "max_seconds": 60}
    controls["models"] = creator_capabilities.model_registry(model, models, ready, device=device)
    if _application_config().get("creator_portability") is True:
        controls["project_portability"] = True
        if _application_config().get("creator_asset_packages") is True:
            controls["asset_packages"] = True
        controls["image_reference_transfer"] = True
    return controls


IMAGES = None


def _image_enabled():
    return (_kind() == "comfyui" and _comfy_profile() == "image"
            and os.environ.get("CORESOME_SELECTED_MODEL_ID") == creator_capabilities.IMAGE_PRIMARY
            and _application_config().get("image_studio") in (creator_capabilities.IMAGE_RELEASE, creator_capabilities.IMAGE_PREVIOUS))


def _images():
    global IMAGES
    if not _image_enabled():
        raise FileNotFoundError
    with STATE_LOCK:
        if IMAGES is None:
            if __package__:
                from . import image_studio
            else:
                sys.path.insert(0, str(Path(__file__).resolve().parent))
                try:
                    import image_studio
                finally:
                    sys.path.pop(0)
            config = _application_config()
            IMAGES = image_studio.Store(COMFY_BASE, sys.modules[__name__], config["image_models"],
                                        features=config["image_features"])
        return IMAGES


def _creator() -> CreatorQueue:
    global CREATOR
    if not _creator_selected():
        raise FileNotFoundError("Creator Studio is unavailable for this model configuration.")
    with STATE_LOCK:
        if CREATOR is None:
            CREATOR = CreatorQueue(
                COMFY_BASE, _upstream_json, lambda body: _comfy_workflow(body, studio=True),
                model=_creator_model(), models=creator_capabilities.workspace_models(_creator_model(), _application_config()),
                device=_application_config().get("creator_device"),
                enhancement_key=_application_config().get("creator_enhancement"),
                local_edits=_application_config().get("creator_local_edits") is True,
                music_enabled=_music_enabled(_creator_model()), effects_enabled=_effects_enabled(_creator_model()),
                music_seconds=creator_capabilities.MUSIC_SECONDS.get(_creator_model(), (30,)), progress_port=_upstream_port(),
            )
        return CREATOR



def _kind() -> str:
    return os.environ.get("CORESOME_APPLICATION_KIND", "")


def _comfy_profile() -> str:
    value = os.environ.get("CORESOME_COMFY_PROFILE", "")
    return value if value in {"image", "video"} else ""


def _comfy_model_ids() -> list[str]:
    profile = _comfy_profile()
    return [
        model_id
        for model_id, manifest in COMFY_MODELS.items()
        if not profile or manifest["profile"] == profile
    ]


def _selected_comfy_model_id() -> str:
    raw = os.environ.get("CORESOME_SELECTED_MODEL_ID", "")
    for model_id in _comfy_model_ids():
        if raw == model_id or raw.endswith("-" + model_id):
            return model_id
    return ""


def _comfy_model_allowed(model_id: str) -> bool:
    return model_id in _comfy_model_ids()


def _upstream_port() -> int:
    raw = os.environ.get("CORESOME_UPSTREAM_PORT", "")
    return int(raw) if raw.isdigit() else (8188 if _kind() == "comfyui" else 11434)


def _upstream_url(path: str) -> str:
    return f"http://127.0.0.1:{_upstream_port()}{path}"


def _upstream_json(
    path: str,
    *,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
    timeout: float = 15,
) -> tuple[int, Any]:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(
        _upstream_url(path), data=data, headers=headers, method=method
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
            return response.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as error:
        raw = error.read()
        try:
            value = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            value = {}
        return error.code, value


def _healthy() -> bool:
    if _kind() == "training":
        model = MODEL_CACHE_ROOT / "qwen3-0.6b" / "model.safetensors"
        return model.is_file() and bool(os.statvfs(model).f_flag & os.ST_RDONLY)
    if _kind() == "audio":
        return _audio_model_state()["state"] == "ready"
    path = "/system_stats" if _kind() == "comfyui" else "/api/version"
    try:
        status, _ = _upstream_json(path, timeout=3)
        return status == 200
    except Exception:
        return False


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while True:
            chunk = stream.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _comfy_model_state(model_id: str) -> dict[str, Any]:
    manifest = COMFY_MODELS[model_id]
    total = sum(int(item["size"]) for item in manifest["files"])
    shared_files = _comfy_shared_files(model_id)
    if (
        shared_files
        and all(shared.is_file() for shared, _ in shared_files)
        and _ensure_comfy_shared_links(model_id, shared_files)
    ):
        return {
            "state": "ready",
            "readiness": "pre_downloaded",
            "source": "shared-cache",
            "bytes_downloaded": total,
            "total_bytes": total,
        }
    with STATE_LOCK:
        state = dict(MODEL_STATES.get(model_id) or {})
    if state.get("state") in {"downloading", "verifying"}:
        return state
    complete = True
    partial = 0
    for item in manifest["files"]:
        final = COMFY_BASE / item["destination"]
        part = final.with_suffix(final.suffix + ".part")
        if final.is_file() and final.stat().st_size == int(item["size"]):
            continue
        complete = False
        if part.is_file():
            partial += min(part.stat().st_size, int(item["size"]))
    if complete:
        return {
            "state": "ready",
            "bytes_downloaded": total,
            "total_bytes": total,
        }
    if state.get("state") == "failed":
        return state
    return {
        "state": "not_downloaded",
        "bytes_downloaded": partial,
        "total_bytes": total,
    }


def _comfy_shared_files(model_id: str) -> list[tuple[Path, str]]:
    manifest = COMFY_MODELS[model_id]
    cache_id = str(manifest.get("shared_cache_id") or "")
    if not cache_id:
        return []
    root = MODEL_CACHE_ROOT.resolve()
    entries: list[tuple[Path, str]] = []
    declared = manifest.get("shared_cache_files") or []
    if not declared and manifest.get("shared_cache_file"):
        checkpoint = str(
            manifest.get("checkpoint_name")
            or Path(str(manifest["files"][0]["destination"])).name
        )
        declared = [
            {
                "cache_file": str(manifest["shared_cache_file"]),
                "destination": f"models/checkpoints/{checkpoint}",
            }
        ]
    for item in declared:
        relative = Path(str(item.get("cache_file") or ""))
        destination = str(item.get("destination") or "")
        if (
            not destination
            or relative.is_absolute()
            or ".." in relative.parts
            or Path(destination).is_absolute()
            or ".." in Path(destination).parts
        ):
            return []
        candidate = (root / cache_id / relative).resolve()
        if root not in candidate.parents or candidate.is_symlink():
            return []
        entries.append((candidate, destination))
    return entries


def _ensure_comfy_shared_links(
    model_id: str, shared_files: list[tuple[Path, str]]
) -> bool:
    del model_id
    for shared, destination in shared_files:
        base = (COMFY_BASE / "models").resolve()
        target = COMFY_BASE / destination
        parent = target.parent.resolve(strict=False)
        if base != parent and base not in parent.parents:
            return False
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.is_symlink():
            if target.resolve() == shared:
                continue
            target.unlink()
        elif target.exists():
            return False
        target.symlink_to(shared)
    return True


def _ensure_comfy_checkpoint_visible(model_id: str) -> str:
    manifest = COMFY_MODELS[model_id]
    checkpoint_name = str(
        manifest.get("checkpoint_name")
        or Path(str(manifest["files"][0]["destination"])).name
    )
    if manifest.get("shared_cache_files"):
        _ensure_comfy_shared_links(model_id, _comfy_shared_files(model_id))
    else:
        shared_files = _comfy_shared_files(model_id)
        if shared_files:
            shared, _ = shared_files[0]
            if shared.is_file():
                target = COMFY_BASE / "models" / "checkpoints" / checkpoint_name
                target.parent.mkdir(parents=True, exist_ok=True)
                if target.is_symlink() and target.resolve() != shared:
                    target.unlink()
                if not target.exists() and not target.is_symlink():
                    target.symlink_to(shared)
    return checkpoint_name


def _download_file(item: dict[str, Any], model_id: str, completed_before: int, total: int) -> None:
    final = COMFY_BASE / item["destination"]
    final.parent.mkdir(parents=True, exist_ok=True)
    part = final.with_suffix(final.suffix + ".part")
    expected = int(item["size"])
    existing = part.stat().st_size if part.is_file() else 0
    if existing > expected:
        part.unlink(missing_ok=True)
        existing = 0
    url = "https://huggingface.co/{}/resolve/{}/{}?download=true".format(
        item.get("repository") or COMFY_MODELS[model_id]["files"][0].get("repository"),
        item.get("revision")
        or COMFY_MODELS[model_id]["files"][0].get("revision"),
        urllib.parse.quote(item["remote"], safe="/"),
    )
    headers = {"User-Agent": "CoresomeApp/1.0"}
    if existing:
        headers["Range"] = f"bytes={existing}-"
    request = urllib.request.Request(url, headers=headers)
    try:
        response = urllib.request.urlopen(request, timeout=60)
    except urllib.error.HTTPError as error:
        if error.code == 416 and existing == expected:
            response = None
        else:
            raise RuntimeError(f"model download failed with HTTP {error.code}") from error
    if response is not None:
        with response:
            # Resume only when the server confirms the exact requested offset.
            # A CDN may ignore Range and return the whole object with HTTP 200;
            # in that case restart the partial file rather than appending it.
            mode = "wb"
            if existing and response.status == 206:
                content_range = str(response.headers.get("Content-Range") or "")
                expected_range = f"bytes {existing}-"
                if not content_range.startswith(expected_range):
                    raise RuntimeError("model server returned an unexpected resume range")
                mode = "ab"
            if mode == "wb":
                existing = 0
            with part.open(mode) as stream:
                last_update = 0.0
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    stream.write(chunk)
                    existing += len(chunk)
                    if existing > expected:
                        raise RuntimeError("model file exceeded its expected size")
                    now = time.monotonic()
                    if now - last_update >= 0.3:
                        with STATE_LOCK:
                            MODEL_STATES[model_id] = {
                                "state": "downloading",
                                "bytes_downloaded": completed_before + existing,
                                "total_bytes": total,
                                "file": item["destination"],
                            }
                        last_update = now
    if not part.is_file() or part.stat().st_size != expected:
        raise RuntimeError("model download did not complete")
    with STATE_LOCK:
        MODEL_STATES[model_id] = {
            "state": "verifying",
            "bytes_downloaded": completed_before + expected,
            "total_bytes": total,
            "file": item["destination"],
        }
    if _sha256_file(part) != item["sha256"]:
        raise RuntimeError("model checksum verification failed")
    part.replace(final)


def _download_comfy_model(model_id: str) -> None:
    manifest = COMFY_MODELS[model_id]
    total = sum(int(item["size"]) for item in manifest["files"])
    completed = 0
    try:
        remaining = 0
        for item in manifest["files"]:
            final = COMFY_BASE / item["destination"]
            part = final.with_suffix(final.suffix + ".part")
            existing = part.stat().st_size if part.is_file() else 0
            if final.is_file() and final.stat().st_size == int(item["size"]):
                continue
            remaining += max(0, int(item["size"]) - existing)
        free = shutil.disk_usage(WORKSPACE).free
        safety = 256 * 1024 * 1024
        if free < remaining + safety:
            raise RuntimeError(
                "Not enough free workspace storage for this model. "
                "Increase encrypted SSD capacity or remove unused files."
            )
        for item in manifest["files"]:
            final = COMFY_BASE / item["destination"]
            if final.is_file() and final.stat().st_size == int(item["size"]):
                completed += int(item["size"])
                continue
            _download_file(item, model_id, completed, total)
            completed += int(item["size"])
        with STATE_LOCK:
            MODEL_STATES[model_id] = {
                "state": "ready",
                "bytes_downloaded": total,
                "total_bytes": total,
            }
    except Exception as error:
        with STATE_LOCK:
            previous = MODEL_STATES.get(model_id) or {}
            MODEL_STATES[model_id] = {
                **previous,
                "state": "failed",
                "error": str(error),
            }


def _start_comfy_download(model_id: str) -> bool:
    if not _comfy_model_allowed(model_id):
        raise ValueError("model is not approved for this application profile")
    initial = _comfy_model_state(model_id)
    if initial.get("state") == "ready":
        return False
    with STATE_LOCK:
        current = MODEL_STATES.get(model_id) or {}
        if current.get("state") in {"downloading", "verifying"}:
            return False
        MODEL_STATES[model_id] = {
            "state": "downloading",
            "bytes_downloaded": initial.get("bytes_downloaded", 0),
            "total_bytes": sum(
                int(item["size"]) for item in COMFY_MODELS[model_id]["files"]
            ),
        }
    threading.Thread(
        target=_download_comfy_model,
        args=(model_id,),
        name=f"comfy-download-{model_id}",
        daemon=True,
    ).start()
    return True


def _ollama_models() -> list[dict[str, Any]]:
    try:
        status, payload = _upstream_json("/api/tags", timeout=5)
    except Exception:
        status, payload = 0, {}
    installed = payload.get("models", []) if status == 200 else []
    by_name = {str(item.get("name") or item.get("model") or ""): item for item in installed}
    shared_store = str(os.environ.get("OLLAMA_MODELS") or "").startswith(
        "/run/coresome/ollama-models"
    )
    result: list[dict[str, Any]] = []
    for model_id, manifest in OLLAMA_MODELS.items():
        with STATE_LOCK:
            state = dict(MODEL_STATES.get(model_id) or {})
        item = by_name.get(model_id) or by_name.get(model_id + ":latest")
        library, _, tag = model_id.partition(":")
        cache = MODEL_CACHE_ROOT / str(manifest["cache_id"])
        cache_ready = bool(
            (cache / "blobs").is_dir()
            and (
                cache
                / "manifests"
                / "registry.ollama.ai"
                / "library"
                / library
                / (tag or "latest")
            ).is_file()
        )
        ready = bool(item and (cache_ready or not shared_store))
        if shared_store:
            effective_state = (
                "ready" if ready else "preparing" if cache_ready else "unavailable"
            )
            readiness = "pre_downloaded" if ready else "temporarily_unavailable"
            source = "shared-cache" if cache_ready else "none"
            bytes_downloaded = int(manifest.get("total_bytes") or 0) if ready else 0
        else:
            effective_state = ("ready" if item else state.get("state", "not_downloaded"))
            readiness = "installed" if item else "requires_download"
            source = "workspace" if item else "none"
            bytes_downloaded = int(state.get("bytes_downloaded") or 0)
        result.append(
            {
                "id": model_id,
                **manifest,
                "state": effective_state,
                "readiness": readiness,
                "source": source,
                "shared_only": bool(manifest.get("shared_only")) and shared_store,
                "bytes_downloaded": bytes_downloaded,
                "total_bytes": int(manifest.get("total_bytes") or 0),
                "size_bytes": int(item.get("size") or 0) if item else 0,
                "error": state.get("error") or (
                    "The approved model is not present in this host's read-only cache."
                    if shared_store and not cache_ready
                    else None
                ),
            }
        )
    return result


def _pull_ollama(model_id: str) -> None:
    with STATE_LOCK:
        MODEL_STATES[model_id] = {
            "state": "downloading",
            "bytes_downloaded": 0,
            "total_bytes": 0,
        }
    try:
        request = urllib.request.Request(
            _upstream_url("/api/pull"),
            data=json.dumps({"model": model_id, "stream": True}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=1800) as response:
            for raw_line in response:
                if not raw_line.strip():
                    continue
                event = json.loads(raw_line)
                if event.get("error"):
                    raise RuntimeError(str(event["error"]))
                with STATE_LOCK:
                    MODEL_STATES[model_id] = {
                        "state": "downloading",
                        "status": str(event.get("status") or "Downloading model"),
                        "bytes_downloaded": int(event.get("completed") or 0),
                        "total_bytes": int(event.get("total") or 0),
                    }
                if event.get("status") == "success":
                    break
        with STATE_LOCK:
            MODEL_STATES[model_id] = {
                "state": "ready",
                "status": "Model installed",
                "bytes_downloaded": (MODEL_STATES.get(model_id) or {}).get("total_bytes", 0),
                "total_bytes": (MODEL_STATES.get(model_id) or {}).get("total_bytes", 0),
            }
    except Exception as error:
        with STATE_LOCK:
            previous = MODEL_STATES.get(model_id) or {}
            MODEL_STATES[model_id] = {**previous, "state": "failed", "error": str(error)}


def _start_ollama_download(model_id: str) -> bool:
    shared_store = str(os.environ.get("OLLAMA_MODELS") or "").startswith(
        "/run/coresome/"
    )
    if shared_store or (OLLAMA_MODELS.get(model_id) or {}).get("shared_only"):
        raise ValueError(
            "approved Ollama models are prepared in the read-only host cache"
        )
    with STATE_LOCK:
        if (MODEL_STATES.get(model_id) or {}).get("state") == "downloading":
            return False
    threading.Thread(
        target=_pull_ollama,
        args=(model_id,),
        name=f"ollama-pull-{model_id}",
        daemon=True,
    ).start()
    return True


def _audio_model_state() -> dict[str, Any]:
    manifest = AUDIO_MODELS["faster-whisper-large-v3"]
    cache = MODEL_CACHE_ROOT / str(manifest["cache_id"])
    required = (
        "config.json",
        "model.bin",
        "preprocessor_config.json",
        "tokenizer.json",
        "vocabulary.json",
    )
    ready = cache.is_dir() and all((cache / name).is_file() for name in required)
    return {
        "state": "ready" if ready else "missing",
        "readiness": "pre_downloaded" if ready else "unavailable",
        "source": "shared-cache" if ready else "none",
        "total_bytes": int(manifest["weights_bytes"]),
        "cache_path": str(cache),
    }


def _safe_audio_input(value: object) -> Path:
    name = str(value or "").strip()
    if (
        not name
        or Path(name).name != name
        or not FILE_NAME_RE.fullmatch(name)
        or Path(name).suffix.lower() not in AUDIO_EXTENSIONS
    ):
        raise ValueError("choose an uploaded WAV, MP3, M4A, FLAC, OGG, Opus, WebM, or MP4 file")
    root = AUDIO_INPUT.resolve()
    path = (root / name).resolve()
    if root not in path.parents or not path.is_file():
        raise ValueError("uploaded audio file was not found")
    return path


def _audio_timestamp(seconds: float, *, comma: bool) -> str:
    milliseconds = max(0, int(round(float(seconds) * 1000)))
    hours, milliseconds = divmod(milliseconds, 3_600_000)
    minutes, milliseconds = divmod(milliseconds, 60_000)
    whole_seconds, milliseconds = divmod(milliseconds, 1000)
    separator = "," if comma else "."
    return f"{hours:02d}:{minutes:02d}:{whole_seconds:02d}{separator}{milliseconds:03d}"


def _audio_peak_gpu_mb() -> int | None:
    try:
        completed = subprocess.run(
            [
                "nvidia-smi",
                "--query-compute-apps=used_memory",
                "--format=csv,noheader,nounits",
            ],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=10,
            check=False,
        )
        values = [
            int(float(line.strip()))
            for line in completed.stdout.splitlines()
            if line.strip()
        ]
        return max(values) if values else None
    except Exception:
        return None


def _run_audio_job(
    job_id: str,
    audio_path: Path,
    model_id: str,
    language: str,
) -> None:
    started = time.perf_counter()
    try:
        with STATE_LOCK:
            JOBS[job_id].update({"state": "running", "stage": "loading model"})
        manifest = AUDIO_MODELS[model_id]
        cache = MODEL_CACHE_ROOT / str(manifest["cache_id"])
        with AUDIO_LOAD_LOCK:
            from faster_whisper import WhisperModel

            if (
                AUDIO_LOADED.get("model_id") != model_id
                or AUDIO_LOADED.get("model") is None
            ):
                AUDIO_LOADED["model"] = WhisperModel(
                    str(cache),
                    device="cuda",
                    compute_type=str(manifest["compute_type"]),
                    local_files_only=True,
                )
                AUDIO_LOADED["model_id"] = model_id
            model = AUDIO_LOADED["model"]
            with STATE_LOCK:
                JOBS[job_id]["stage"] = "transcribing"
            segments_iter, info = model.transcribe(
                str(audio_path),
                language=None if language == "auto" else language,
                vad_filter=True,
                beam_size=5,
                condition_on_previous_text=True,
                word_timestamps=False,
            )
            segments: list[dict[str, Any]] = []
            for segment in segments_iter:
                item = {
                    "start": round(float(segment.start), 3),
                    "end": round(float(segment.end), 3),
                    "text": str(segment.text or "").strip(),
                }
                segments.append(item)
                with STATE_LOCK:
                    JOBS[job_id]["segments_completed"] = len(segments)
                    JOBS[job_id]["processed_seconds"] = item["end"]
        detected_language = str(info.language or language)
        language_probability = float(info.language_probability or 0.0)
        duration = float(info.duration or 0.0)
        full_text = "\n".join(item["text"] for item in segments if item["text"]).strip()
        AUDIO_OUTPUT.mkdir(parents=True, exist_ok=True)
        srt_lines: list[str] = []
        vtt_lines = ["WEBVTT", ""]
        for index, item in enumerate(segments, start=1):
            srt_lines.extend(
                [
                    str(index),
                    f"{_audio_timestamp(item['start'], comma=True)} --> {_audio_timestamp(item['end'], comma=True)}",
                    item["text"],
                    "",
                ]
            )
            vtt_lines.extend(
                [
                    f"{_audio_timestamp(item['start'], comma=False)} --> {_audio_timestamp(item['end'], comma=False)}",
                    item["text"],
                    "",
                ]
            )
        outputs: list[dict[str, Any]] = []
        files = {
            f"{job_id}.txt": (full_text + "\n").encode("utf-8"),
            f"{job_id}.srt": ("\n".join(srt_lines).rstrip() + "\n").encode("utf-8"),
            f"{job_id}.vtt": ("\n".join(vtt_lines).rstrip() + "\n").encode("utf-8"),
        }
        for name, payload in files.items():
            target = AUDIO_OUTPUT / name
            target.write_bytes(payload)
            outputs.append(
                {
                    "filename": name,
                    "path": f"/audio/output/{name}",
                    "format": target.suffix.removeprefix("."),
                    "bytes": len(payload),
                    "sha256": hashlib.sha256(payload).hexdigest(),
                }
            )
        with STATE_LOCK:
            JOBS[job_id].update(
                {
                    "state": "succeeded",
                    "stage": "complete",
                    "language": detected_language,
                    "language_probability": round(language_probability, 4),
                    "duration_seconds": round(duration, 3),
                    "segments": segments,
                    "segments_completed": len(segments),
                    "text": full_text,
                    "outputs": outputs,
                    "inference_seconds": round(time.perf_counter() - started, 3),
                    "peak_gpu_memory_mb": _audio_peak_gpu_mb(),
                    "finished_at": time.time(),
                }
            )
    except Exception as error:
        with STATE_LOCK:
            JOBS[job_id].update(
                {
                    "state": "failed",
                    "stage": "failed",
                    "error": str(error)[:500],
                    "finished_at": time.time(),
                }
            )


def _submit_audio(body: dict[str, Any]) -> dict[str, Any]:
    model_id = str(body.get("model_id") or "faster-whisper-large-v3")
    if model_id not in AUDIO_MODELS:
        raise ValueError("model is not approved for transcription")
    if _audio_model_state()["state"] != "ready":
        raise PermissionError("the shared transcription model is not available on this host")
    language = str(body.get("language") or "auto").strip().lower()
    if language != "auto" and not re.fullmatch(r"[a-z]{2,3}", language):
        raise ValueError("language must be auto or a two/three-letter ISO code such as ro")
    audio_path = _safe_audio_input(body.get("audio_name"))
    job_id = uuid.uuid4().hex
    with STATE_LOCK:
        JOBS[job_id] = {
            "id": job_id,
            "kind": "audio-transcription",
            "model_id": model_id,
            "language_requested": language,
            "audio_name": audio_path.name,
            "state": "queued",
            "stage": "queued",
            "created_at": time.time(),
            "segments_completed": 0,
            "outputs": [],
        }
        snapshot = dict(JOBS[job_id])
    threading.Thread(
        target=_run_audio_job,
        args=(job_id, audio_path, model_id, language),
        name=f"audio-job-{job_id[:8]}",
        daemon=True,
    ).start()
    return snapshot


def _comfy_workflow(body: dict[str, Any], *, studio: bool = False) -> tuple[str, dict[str, Any]]:
    model_id = str(body.get("model_id") or "sd15")
    workflow = str(body.get("workflow") or "text_to_image")
    if not _comfy_model_allowed(model_id):
        raise ValueError("model is not available in this application")
    if workflow not in COMFY_MODELS[model_id]["workflows"]:
        raise ValueError("workflow is not available for this model")
    if (
        workflow != "upscale"
        and _comfy_model_state(model_id).get("state") != "ready"
    ):
        raise PermissionError("download the model before generating")
    seed = int(body["seed"]) if body.get("seed") is not None else secrets.randbelow(2**31 - 1)
    prompt = str(body.get("prompt") or "").strip()
    negative = str(body.get("negative_prompt") or "").strip()
    if (
        (workflow != "upscale" and not prompt)
        or len(prompt) > 2000
        or len(negative) > 2000
    ):
        raise ValueError("prompt must be between 1 and 2000 characters")
    if workflow in {"text_to_video", "image_to_video"}:
        if model_id == "wan22-ti2v-5b":
            width, height, length = creator_capabilities.dimensions(
                model_id, body, studio=studio, device=_application_config().get("creator_device"),
            )
            steps = max(4, min(40, int(body.get("steps") or 20)))
            cfg = max(1.0, min(12.0, float(body.get("cfg") or 5.0)))
            graph: dict[str, Any] = {
                "3": {
                    "class_type": "KSampler",
                    "inputs": {
                        "model": ["48", 0], "positive": ["6", 0], "negative": ["7", 0],
                        "latent_image": ["40", 0], "seed": seed, "steps": steps,
                        "cfg": cfg, "sampler_name": "uni_pc", "scheduler": "simple", "denoise": 1,
                    },
                },
                "6": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["38", 0]}},
                "7": {"class_type": "CLIPTextEncode", "inputs": {"text": negative, "clip": ["38", 0]}},
                "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["39", 0]}},
                "37": {"class_type": "UNETLoader", "inputs": {"unet_name": "wan2.2_ti2v_5B_fp16.safetensors", "weight_dtype": "default"}},
                "38": {"class_type": "CLIPLoader", "inputs": {"clip_name": "umt5_xxl_fp8_e4m3fn_scaled.safetensors", "type": "wan", "device": "default"}},
                "39": {"class_type": "VAELoader", "inputs": {"vae_name": "wan2.2_vae.safetensors"}},
                "40": {"class_type": "Wan22ImageToVideoLatent", "inputs": {"vae": ["39", 0], "width": width, "height": height, "length": length, "batch_size": 1}},
                "47": {"class_type": "SaveWEBM", "inputs": {"images": ["8", 0], "filename_prefix": "coresome-video", "codec": "vp9", "fps": 24, "crf": 32}},
                "48": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["37", 0], "shift": 8}},
            }
            if workflow == "image_to_video":
                image_name = _safe_input_name(body.get("image_name"))
                graph["56"] = {"class_type": "LoadImage", "inputs": {"image": image_name}}
                graph["40"]["inputs"]["start_image"] = ["56", 0]
            return model_id, graph
        if workflow != "text_to_video" or model_id != "wan21-t2v-1.3b":
            raise ValueError("workflow is not available for this model")
        width, height, length = creator_capabilities.dimensions(model_id, body)
        steps = max(4, min(40, int(body.get("steps") or 20)))
        cfg = max(1.0, min(12.0, float(body.get("cfg") or 6.0)))
        return model_id, {
            "3": {
                "class_type": "KSampler",
                "inputs": {
                    "model": ["48", 0], "positive": ["6", 0], "negative": ["7", 0],
                    "latent_image": ["40", 0], "seed": seed, "steps": steps,
                    "cfg": cfg, "sampler_name": "uni_pc", "scheduler": "simple", "denoise": 1,
                },
            },
            "6": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["38", 0]}},
            "7": {"class_type": "CLIPTextEncode", "inputs": {"text": negative, "clip": ["38", 0]}},
            "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["39", 0]}},
            "37": {"class_type": "UNETLoader", "inputs": {"unet_name": "wan2.1_t2v_1.3B_fp16.safetensors", "weight_dtype": "default"}},
            "38": {"class_type": "CLIPLoader", "inputs": {"clip_name": "umt5_xxl_fp8_e4m3fn_scaled.safetensors", "type": "wan", "device": "default"}},
            "39": {"class_type": "VAELoader", "inputs": {"vae_name": "wan_2.1_vae.safetensors"}},
            "40": {"class_type": "EmptyHunyuanLatentVideo", "inputs": {"width": width, "height": height, "length": length, "batch_size": 1}},
            "47": {"class_type": "SaveWEBM", "inputs": {"images": ["8", 0], "filename_prefix": "coresome-video", "codec": "vp9", "fps": 16, "crf": 32}},
            "48": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["37", 0], "shift": 8}},
        }

    if model_id == "flux2-klein-4b":
        _ensure_comfy_shared_links(model_id, _comfy_shared_files(model_id))
        width, height, _ = creator_capabilities.dimensions(model_id, body)
        steps = max(1, min(20, int(body.get("steps") or 4)))
        graph: dict[str, Any] = {
            "9": {"class_type": "SaveImage", "inputs": {"images": ["65", 0], "filename_prefix": "coresome-image"}},
            "61": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}},
            "63": {"class_type": "CFGGuider", "inputs": {"model": ["70", 0], "positive": ["74", 0], "negative": ["76", 0], "cfg": 1.0}},
            "64": {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": ["73", 0], "guider": ["63", 0], "sampler": ["61", 0], "sigmas": ["62", 0], "latent_image": ["66", 0]}},
            "65": {"class_type": "VAEDecode", "inputs": {"samples": ["64", 0], "vae": ["72", 0]}},
            "66": {"class_type": "EmptyFlux2LatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}},
            "70": {"class_type": "UNETLoader", "inputs": {"unet_name": "flux-2-klein-4b-fp8.safetensors", "weight_dtype": "default"}},
            "71": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen_3_4b.safetensors", "type": "flux2", "device": "default"}},
            "72": {"class_type": "VAELoader", "inputs": {"vae_name": "flux2-vae.safetensors"}},
            "73": {"class_type": "RandomNoise", "inputs": {"noise_seed": seed}},
            "74": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["71", 0]}},
            "76": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["74", 0]}},
            "62": {"class_type": "Flux2Scheduler", "inputs": {"steps": steps, "width": width, "height": height}},
        }
        if workflow == "image_to_image":
            image_name = _safe_input_name(body.get("image_name"))
            graph["62"]["inputs"]["width"] = ["99", 0]
            graph["62"]["inputs"]["height"] = ["99", 1]
            graph["66"]["inputs"]["width"] = ["99", 0]
            graph["66"]["inputs"]["height"] = ["99", 1]
            graph.update(
                {
                    "80": {"class_type": "LoadImage", "inputs": {"image": image_name}},
                    "81": {"class_type": "ImageScale", "inputs": {"image": ["80", 0], "upscale_method": "lanczos", "width": width, "height": height, "crop": "center"}},
                    "99": {"class_type": "GetImageSize", "inputs": {"image": ["81", 0]}},
                    "122": {"class_type": "VAEEncode", "inputs": {"pixels": ["81", 0], "vae": ["72", 0]}},
                    "123": {"class_type": "ReferenceLatent", "inputs": {"conditioning": ["74", 0], "latent": ["122", 0]}},
                    "121": {"class_type": "ReferenceLatent", "inputs": {"conditioning": ["76", 0], "latent": ["122", 0]}},
                }
            )
            graph["63"]["inputs"]["positive"] = ["123", 0]
            graph["63"]["inputs"]["negative"] = ["121", 0]
        return model_id, graph

    if workflow == "upscale":
        image_name = _safe_input_name(body.get("image_name"))
        scale_by = max(1.25, min(4.0, float(body.get("scale_by") or 2.0)))
        return model_id, {
            "10": {"class_type": "LoadImage", "inputs": {"image": image_name}},
            "11": {"class_type": "ImageScaleBy", "inputs": {"image": ["10", 0], "upscale_method": "lanczos", "scale_by": scale_by}},
            "9": {"class_type": "SaveImage", "inputs": {"images": ["11", 0], "filename_prefix": "coresome-upscale"}},
        }

    if model_id not in {"sd15", "sdxl-base-1.0"}:
        raise ValueError("workflow is not available for this model")
    sdxl = model_id == "sdxl-base-1.0"
    checkpoint_name = _ensure_comfy_checkpoint_visible(model_id)
    width, height, _ = creator_capabilities.dimensions(model_id, body)
    steps = max(4, min(40, int(body.get("steps") or (25 if sdxl else 20))))
    cfg = max(1.0, min(15.0, float(body.get("cfg") or 7.5)))
    graph: dict[str, Any] = {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": checkpoint_name}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": negative, "clip": ["4", 1]}},
        "3": {
            "class_type": "KSampler",
            "inputs": {
                "model": ["4", 0], "positive": ["6", 0], "negative": ["7", 0],
                "latent_image": ["5", 0], "seed": seed, "steps": steps,
                "cfg": cfg, "sampler_name": "euler", "scheduler": "normal",
                "denoise": max(0.1, min(1.0, float(body.get("denoise") or 1.0)))
                if workflow == "image_to_image" else 1.0,
            },
        },
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage", "inputs": {"images": ["8", 0], "filename_prefix": "coresome-image"}},
    }
    if workflow == "image_to_image":
        image_name = _safe_input_name(body.get("image_name"))
        graph["10"] = {"class_type": "LoadImage", "inputs": {"image": image_name}}
        graph["12"] = {
            "class_type": "ImageScale",
            "inputs": {
                "image": ["10", 0],
                "upscale_method": "lanczos",
                "width": width,
                "height": height,
                "crop": "center",
            },
        }
        graph["11"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["12", 0], "vae": ["4", 2]}}
        graph["3"]["inputs"]["latent_image"] = ["11", 0]
    else:
        graph["5"] = {"class_type": "EmptyLatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}}
    return model_id, graph


def _safe_input_name(value: Any) -> str:
    raw = str(value or "")
    name = Path(raw).name
    if name != raw:
        raise ValueError("uploaded image name is invalid")
    if not FILE_NAME_RE.fullmatch(name):
        raise ValueError("upload an image before using this workflow")
    path = (COMFY_BASE / "input" / name).resolve()
    root = (COMFY_BASE / "input").resolve()
    if root not in path.parents or not path.is_file():
        raise ValueError("uploaded image was not found")
    return name


def _queue_state(prompt_id: str) -> str:
    try:
        status, queue = _upstream_json("/queue", timeout=5)
    except Exception:
        return "running"
    if status == 200:
        running = json.dumps(queue.get("queue_running", []))
        pending = json.dumps(queue.get("queue_pending", []))
        if prompt_id in running:
            return "running"
        if prompt_id in pending:
            return "queued"
    return "running"


def _collect_outputs(value: Any, found: list[dict[str, Any]]) -> None:
    if isinstance(value, dict):
        filename = value.get("filename")
        if isinstance(filename, str) and Path(filename).suffix.lower() in {
            ".png", ".jpg", ".jpeg", ".webp", ".webm", ".mp4", ".gif"
        }:
            item = {
                "filename": filename,
                "subfolder": str(value.get("subfolder") or ""),
                "type": str(value.get("type") or "output"),
            }
            if item not in found:
                found.append(item)
        for child in value.values():
            _collect_outputs(child, found)
    elif isinstance(value, list):
        for child in value:
            _collect_outputs(child, found)


def _run_comfy_job(job_id: str, prompt_id: str) -> None:
    deadline = time.time() + 1800
    while time.time() < deadline:
        with STATE_LOCK:
            if JOBS[job_id].get("cancelled"):
                return
        try:
            status, history = _upstream_json(f"/history/{prompt_id}", timeout=15)
        except Exception:
            status, history = 0, {}
        with STATE_LOCK:
            JOBS[job_id]["state"] = _queue_state(prompt_id)
        result = history.get(prompt_id) if status == 200 and isinstance(history, dict) else None
        if result:
            state = result.get("status") or {}
            if state.get("status_str") == "error":
                with STATE_LOCK:
                    JOBS[job_id].update({"state": "failed", "error": "The generation workflow failed. Reduce resolution or check the downloaded model.", "finished_at": time.time()})
                return
            files: list[dict[str, Any]] = []
            _collect_outputs(result.get("outputs") or {}, files)
            if files:
                for item in files:
                    query = urllib.parse.urlencode({
                        "filename": item["filename"],
                        "subfolder": item["subfolder"],
                        "type": item["type"],
                    })
                    item["url"] = "api/output?" + query
                    item["kind"] = "video" if Path(item["filename"]).suffix.lower() in {".webm", ".mp4", ".gif"} else "image"
                with STATE_LOCK:
                    JOBS[job_id].update({"state": "succeeded", "outputs": files, "finished_at": time.time()})
                return
        time.sleep(0.5)
    with STATE_LOCK:
        JOBS[job_id].update({"state": "failed", "error": "The generation timed out.", "finished_at": time.time()})


def _submit_comfy(job_kind: str, body: dict[str, Any]) -> dict[str, Any]:
    try:
        model_id, graph = _comfy_workflow(body)
    except PermissionError as error:
        raise ValueError(str(error)) from error
    client_id = uuid.uuid4().hex
    status, response = _upstream_json(
        "/prompt", method="POST", payload={"prompt": graph, "client_id": client_id}, timeout=60
    )
    if status != 200 or not response.get("prompt_id"):
        raise RuntimeError("ComfyUI did not accept the workflow")
    job_id = uuid.uuid4().hex
    prompt_id = str(response["prompt_id"])
    with STATE_LOCK:
        JOBS[job_id] = {
            "id": job_id,
            "kind": job_kind,
            "model_id": model_id,
            "state": "queued",
            "created_at": time.time(),
            "outputs": [],
        }
    threading.Thread(target=_run_comfy_job, args=(job_id, prompt_id), daemon=True).start()
    return JOBS[job_id]


def _run_qwen_image(job_id: str, prompt: str, seed: int) -> None:
    worker = Path(__file__).with_name("creator_qwen_image.py")
    try:
        with tempfile.TemporaryDirectory(prefix="creator-image-", dir=COMFY_BASE) as folder:
            stage = Path(folder)
            subprocess.run(
                [sys.executable, "-I", "-B", str(worker), str(stage)],
                input=json.dumps({"prompt": prompt, "seed": seed}), text=True,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=600, check=True,
            )
            metrics = json.loads((stage / "runtime.json").read_bytes())
            output = COMFY_BASE / "output" / "creator-studio"
            output.mkdir(exist_ok=True)
            if output.is_symlink() or not output.is_dir():
                raise ValueError("The output folder is invalid.")
            filename = "qwen-image-" + job_id + ".png"
            os.link(stage / "image.png", output / filename)
        item = {"filename": filename, "subfolder": output.name, "type": "output", "kind": "image"}
        item["url"] = "api/output?" + urllib.parse.urlencode({key: item[key] for key in ("filename", "subfolder", "type")})
        with STATE_LOCK:
            JOBS[job_id].update(state="succeeded", outputs=[item], metrics=metrics, finished_at=time.time())
    except (OSError, ValueError, subprocess.SubprocessError):
        with STATE_LOCK:
            JOBS[job_id].update(state="failed", finished_at=time.time(),
                                error="The image could not be generated. Try again when the workspace is ready.")


def _submit_qwen_image(body: dict[str, Any]) -> dict[str, Any]:
    model = creator_qwen_image.MODEL
    if (body.get("model_id") != model or body.get("workflow") != "text_to_image"
            or body.get("image_name") or body.get("negative_prompt")):
        raise ValueError("Use the selected Qwen model with a text prompt.")
    if not creator_qwen_image.cache_ready():
        raise CreatorConflict("The shared image model is unavailable on this instance.")
    creator_capabilities.dimensions(model, body)
    if creator_capabilities.integer(body.get("steps", creator_qwen_image.STEPS), "Steps") != creator_qwen_image.STEPS:
        raise ValueError("This image model uses 28 sampling steps.")
    prompt = body.get("prompt")
    if not isinstance(prompt, str) or not 1 <= len(prompt.strip()) <= 2000:
        raise ValueError("Enter an image prompt between 1 and 2000 characters.")
    seed = creator_capabilities.integer(body.get("seed", secrets.randbits(32)), "Seed")
    if not 0 <= seed < 2**32:
        raise ValueError("Seed must be between 0 and 4294967295.")
    usage = shutil.disk_usage(WORKSPACE)
    if usage.free - usage.total // 5 < 192 * 1024**2:
        raise CreatorConflict("Free some workspace storage before generating another image.")
    job_id = uuid.uuid4().hex
    with STATE_LOCK:
        if any(job["state"] == "running" for job in JOBS.values()):
            raise CreatorConflict("Wait for the current image to finish.")
        if len(JOBS) >= 5000:
            raise CreatorConflict("The workspace reached the current generation history limit.")
        job = {"id": job_id, "kind": "text_to_image", "model_id": model,
               "state": "running", "created_at": time.time(), "outputs": []}
        JOBS[job_id] = job
    threading.Thread(target=_run_qwen_image, args=(job_id, prompt.strip(), seed), daemon=True).start()
    return dict(job)


def _meta() -> dict[str, Any]:
    usage = shutil.disk_usage(WORKSPACE)
    if _kind() == "training":
        return {
            "kind": "training", "name": "Training Studio", "models": [], "workflows": [_training_method()],
            "upstream_healthy": _healthy(),
            "storage": {"total_bytes": usage.total, "used_bytes": usage.used, "free_bytes": usage.free},
        }
    if _kind() == "audio":
        models = [
            {
                "id": model_id,
                **{key: value for key, value in manifest.items() if key != "files"},
                **_audio_model_state(),
            }
            for model_id, manifest in AUDIO_MODELS.items()
        ]
        return {
            "kind": "audio",
            "name": "Audio Studio",
            "profile": "transcription",
            "selected_model_id": "faster-whisper-large-v3",
            "upstream_healthy": _healthy(),
            "models": models,
            "workflows": ["transcribe"],
            "languages": ["auto", "ro", "en", "fr", "de", "es", "it", "pt", "nl", "pl", "uk", "ru"],
            "storage": {"total_bytes": usage.total, "used_bytes": usage.used, "free_bytes": usage.free},
        }
    if _kind() == "comfyui":
        if _image_enabled():
            studio = _images()
            models = []
            for model in studio.models:
                if model == "qwen-image-edit-2511-fp8mixed":
                    models.append(dict(id=model,name="Qwen-Image-Edit-2511",
                                       state="ready" if studio.model_ready(model) else "unavailable",
                                       required_vram_gb=None, workflows=["image_to_image"]))
                    continue
                if model in ("z-image-turbo-bf16","flux2-klein-base-4b"):
                    available=studio.model_ready(model)
                    models.append(dict(id=model,name="Z-Image Turbo" if model=="z-image-turbo-bf16" else "FLUX.2 Klein Base",
                                       state="ready" if available else "unavailable",required_vram_gb=16,
                                       workflows=["text_to_image"]))
                    continue
                manifest = COMFY_MODELS[model]
                state = _comfy_model_state(model)
                available = state.get("source") == "shared-cache" and state.get("state") == "ready"
                models.append(dict(id=model, name=manifest["name"], state="ready" if available else "unavailable",
                                   required_vram_gb=manifest["required_vram_gb"], workflows=manifest["workflows"]))
            return dict(kind="comfyui", name="Coresome Image Studio", profile="image", models=models,
                        upstream_healthy=_healthy(), selected_model_id=_selected_comfy_model_id(),
                        image_studio=dict(features=sorted(studio.features), device=_application_config()["image_device"]),
                        storage=dict(free_bytes=usage.free, total_bytes=usage.total))
        if _qwen_image_selected():
            model = creator_qwen_image.MODEL
            ready = creator_qwen_image.cache_ready()
            return {
                "kind": "comfyui", "name": "Creator Studio", "profile": "image", "selected_model_id": model,
                "upstream_healthy": ready and _healthy(), "workflows": ["text_to_image"],
                "models": [{"id": model, "name": "Qwen-Image-2512 FP8", "state": "ready" if ready else "unavailable",
                            "source": "shared-cache", "shared_only": True, "workflows": ["text_to_image"],
                            "resolution": creator_capabilities.capability(model)}],
                "storage": {"total_bytes": usage.total, "used_bytes": usage.used, "free_bytes": usage.free},
            }
        if _creator_selected() and _creator_model() != creator_capabilities.WAN:
            model = _creator_model()
            capability = _creator_controls(model)
            image_only = model == creator_wan_i2v.MODEL
            ready = creator_wan_i2v.cache_ready() if image_only else creator_a14b.cache_ready(model)
            workflows = ["image_to_video"] if image_only else ["text_to_video"]
            return {
                "kind": "comfyui", "name": "Creator Studio", "creator_studio": capability,
                "profile": "video", "selected_model_id": model,
                "upstream_healthy": ready and _healthy(),
                "models": [{"id": model, "name": capability["name"], "state": "ready" if ready
                            else "unavailable", "source": "shared-cache", "workflows": workflows,
                            "resolution": capability}],
                "workflows": workflows,
                "storage": {"total_bytes": usage.total, "used_bytes": usage.used, "free_bytes": usage.free},
            }
        models = []
        allowed_models = _comfy_model_ids()
        for model_id in allowed_models:
            manifest = COMFY_MODELS[model_id]
            state = _comfy_model_state(model_id)
            models.append({
                "id": model_id, **{k: v for k, v in manifest.items() if k != "files"}, **state,
                "resolution": creator_capabilities.capability(model_id),
            })
        workflows = sorted(
            {
                workflow
                for model_id in allowed_models
                for workflow in COMFY_MODELS[model_id]["workflows"]
            }
        )
        return {
            "kind": "comfyui",
            "name": "Creator Studio" if _creator_selected() else "ComfyUI Studio",
            "creator_studio": _creator_controls(_creator_model())
            if _creator_selected() else None,
            "profile": _comfy_profile(),
            "selected_model_id": _selected_comfy_model_id(),
            "upstream_healthy": _healthy(),
            "models": models,
            "workflows": workflows,
            "storage": {"total_bytes": usage.total, "used_bytes": usage.used, "free_bytes": usage.free},
        }
    return {
        "kind": "ollama",
        "name": "Ollama",
        "streaming_chat": True,
        "chat_history": True,
        "named_conversations": True,
        "upstream_healthy": _healthy(),
        "models": _ollama_models(),
        "storyboard_models": sorted(STORYBOARD_MODELS),
        "workflows": ["chat"],
        "storage": {"total_bytes": usage.total, "used_bytes": usage.used, "free_bytes": usage.free},
    }


def _safe_output_path(filename: str, subfolder: str) -> Path:
    if not FILE_NAME_RE.fullmatch(filename):
        raise ValueError("invalid output filename")
    root = (COMFY_BASE / "output").resolve()
    pieces = [part for part in Path(subfolder).parts if part]
    if any(part in {".", ".."} or not re.fullmatch(r"[A-Za-z0-9._-]{1,100}", part) for part in pieces):
        raise ValueError("invalid output folder")
    path = (root.joinpath(*pieces) / filename).resolve()
    if root not in path.parents or not path.is_file():
        raise ValueError("output file was not found")
    return path


def _storyboard(body: dict[str, Any]) -> dict[str, Any]:
    model = body.get("model")
    if not isinstance(model, str) or model not in STORYBOARD_MODELS or not any(
        item["id"] == model and item.get("state") == "ready" for item in _ollama_models()
    ):
        raise ValueError("Select an installed model that supports structured storyboards.")
    durations = [round(frames / 24, 4) for frames in (49, 81)]
    allowed = body.get("durations", durations)
    if not isinstance(allowed, list) or not allowed or any(
        type(item) not in (int, float) or not math.isfinite(item) or item not in durations for item in allowed
    ):
        raise ValueError("Choose supported Creator Studio durations.")

    def invoke(system, instruction, output_schema):
        try:
            status, response = _upstream_json("/api/chat", method="POST", timeout=100, payload={
                "model": model, "stream": False, "format": "json",
                "messages": [
                    {"role": "system", "content": system + " Keep each field concise. Schema: "
                     + json.dumps(output_schema, separators=(",", ":"))},
                    {"role": "user", "content": instruction},
                ],
                "options": {"temperature": 0.1, "num_ctx": 4096, "num_predict": 192 + 288 * body["count"]},
            })
        except TimeoutError as error:
            raise ValueError("The local planner timed out. Try fewer scenes.") from error
        except (OSError, ValueError) as error:
            raise ValueError("The local planner connection failed. Check whether Ollama is ready.") from error
        if status != 200 or not isinstance(response, dict):
            raise ValueError("The local Ollama model could not plan this storyboard.")
        return (response.get("message") or {}).get("content")

    if not STORYBOARD_LOCK.acquire(blocking=False):
        raise CreatorConflict("The local storyboard planner is busy.")
    try:
        return creator_storyboard.plan_storyboard(invoke, body.get("prompt"), body.get("count"), allowed)
    finally:
        STORYBOARD_LOCK.release()


class Handler(BaseHTTPRequestHandler):
    server_version = "CoresomeApplication/1.0"

    def log_message(self, _format: str, *_args: object) -> None:
        return

    def _json(self, status: int, payload: object) -> None:
        body = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self, maximum: int = MAX_JSON) -> bytes:
        length = int(self.headers.get("Content-Length") or "0")
        if length < 0 or length > maximum:
            raise ValueError("request body is too large")
        return self.rfile.read(length)

    def _json_body(self) -> dict[str, Any]:
        raw = self._body()
        if not raw:
            return {}
        value = json.loads(raw.decode("utf-8"))
        if not isinstance(value, dict):
            raise ValueError("JSON body must be an object")
        return value

    def do_HEAD(self) -> None:
        self.do_GET()

    def do_GET(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        try:
            if parsed.path.startswith("/api/training/") and _kind() == "training":
                self._get_training(parsed.path)
                return
            if parsed.path.startswith("/api/creator/"):
                if parsed.path.startswith("/api/creator/image/"):
                    return _images().get(self, parsed.path.removeprefix("/api/creator/image/"))
                self._get_creator(parsed)
                return
            if parsed.path == "/api/meta":
                self._json(200, _meta())
                return
            if parsed.path == "/api/chat/history" and _kind() == "ollama":
                model = urllib.parse.parse_qs(parsed.query).get("model", [""])[0]
                if model not in {record["id"] for record in _ollama_models()}:
                    raise ValueError("Choose an installed model.")
                with CHAT_LOCK:
                    saved = _chat_view(_chat_book(_playground_history(), model))
                self._json(200, saved)
                return
            if parsed.path.startswith("/api/jobs/"):
                job_id = parsed.path.rsplit("/", 1)[-1]
                with STATE_LOCK:
                    job = JOBS.get(job_id)
                if job is None and _creator_selected():
                    job = _creator().get_job(job_id)
                    if job["state"] == "completed":
                        output = job["output"]
                        job = {**job, "state": "succeeded", "outputs": [{**output, "kind": "video"}]}
                    elif job["state"] in {"preparing", "generating", "encoding"}:
                        job = {**job, "state": "running"}
                    elif job["state"] == "cancelled":
                        job = {**job, "state": "failed", "error": "The job was cancelled."}
                if job is None:
                    self._json(404, {"error": "job not found"})
                    return
                self._json(200, job)
                return
            if parsed.path == "/api/output":
                query = urllib.parse.parse_qs(parsed.query)
                filename = (query.get("filename") or [""])[0]
                subfolder = (query.get("subfolder") or [""])[0]
                path = _safe_output_path(filename, subfolder)
                self._serve_file(path)
                return
            self._json(404, {"error": "not found"})
        except FileNotFoundError:
            self._json(404, {"error": "application resource not found"})
        except ValueError as error:
            self._json(400, {"error": str(error)})
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception:
            self._json(500, {"error": "application request failed"})

    def do_POST(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        try:
            if _kind() == "training":
                self._post_training(parsed.path)
                return
            if parsed.path.startswith("/api/creator/"):
                if parsed.path.startswith("/api/creator/image/"):
                    return _images().post(self, parsed.path.removeprefix("/api/creator/image/"))
                if parsed.path.startswith("/api/creator/portable/") and _image_enabled():
                    body = self._json_body()
                    body["seal"] = self.headers.get("X-Project-Receipt")
                    store = _images()
                    with store.io_slots:
                        result = store.archive(body, parsed.path.removeprefix("/api/creator/portable/"))
                    return self._json(200, result)
                self._post_creator(parsed.path)
                return
            if _image_enabled() and parsed.path in {"/api/generate", "/api/models/download", "/api/upload"}:
                raise ValueError("Use the Image Studio queue for this rental.")
            if _creator_selected() and (_creator_model() != creator_capabilities.WAN or _application_config().get("creator_device")) and parsed.path in {
                "/api/upload", "/api/models/download", "/api/generate",
            }:
                raise ValueError("Use Creator Studio to queue a clip for the selected model.")
            if parsed.path == "/api/storyboard" and _kind() == "ollama":
                self._json(200, _storyboard(self._json_body()))
                return
            if parsed.path == "/api/chat/stream" and _kind() == "ollama":
                self._stream_playground(self._json_body())
                return
            if parsed.path == "/api/chat/history" and _kind() == "ollama":
                body = self._json_body()
                model = body.get("model")
                if not isinstance(model, str) or model not in {record["id"] for record in _ollama_models()}:
                    raise ValueError("Choose an installed model.")
                self._json(200, _chat_mutation(model, body))
                return
            if parsed.path == "/api/chat/history/clear" and _kind() == "ollama":
                body = self._json_body()
                model = body.get("model")
                if not isinstance(model, str) or model not in {record["id"] for record in _ollama_models()}:
                    raise ValueError("Choose an installed model.")
                with CHAT_LOCK:
                    if ACTIVE_CHAT:
                        raise CreatorConflict("Stop the active response before clearing its history.")
                    saved = _playground_history()
                    if model in saved:
                        book = _chat_book(saved, model)
                        if len(book["chats"]) > 1:
                            raise CreatorConflict("Reload to manage named conversations separately.")
                        saved.pop(model)
                        _save_playground_history(saved)
                self._json(200, {"cleared": True})
                return
            if parsed.path == "/api/models/download":
                if _qwen_image_selected():
                    raise ValueError("This image model is prepared by the verified host cache.")
                body = self._json_body()
                model_id = str(body.get("model_id") or "")
                if _kind() == "audio":
                    raise ValueError("shared transcription models are prepared by the host cache")
                if _kind() == "comfyui":
                    if not _comfy_model_allowed(model_id):
                        raise ValueError("model is not approved")
                    started = _start_comfy_download(model_id)
                else:
                    if model_id not in OLLAMA_MODELS:
                        raise ValueError("model is not approved")
                    started = _start_ollama_download(model_id)
                self._json(202 if started else 200, {"started": started, "model_id": model_id})
                return
            if parsed.path == "/api/upload" and _kind() == "comfyui":
                if _qwen_image_selected():
                    raise ValueError("The selected image model takes text prompts.")
                query = urllib.parse.parse_qs(parsed.query)
                original = Path((query.get("name") or ["upload.png"])[0]).name
                suffix = Path(original).suffix.lower()
                if suffix not in {".png", ".jpg", ".jpeg", ".webp"}:
                    raise ValueError("upload a PNG, JPEG, or WebP image")
                raw = self._body(MAX_UPLOAD)
                if not raw:
                    raise ValueError("uploaded image is empty")
                import io

                image = creator_media.decode_reference(io.BytesIO(raw))
                input_dir = COMFY_BASE / "input"
                input_dir.mkdir(parents=True, exist_ok=True)
                name = f"upload-{uuid.uuid4().hex}.png"
                with (input_dir / name).open("xb") as stream:
                    image.save(stream, format="PNG")
                self._json(201, {"name": name, "bytes": len(raw), "width": image.width, "height": image.height})
                return
            if parsed.path == "/api/transcribe":
                if _kind() != "audio":
                    raise ValueError("audio transcription is unavailable in this application")
                self._json(202, _submit_audio(self._json_body()))
                return
            if parsed.path == "/api/generate":
                body = self._json_body()
                if _kind() == "audio":
                    raise ValueError("use the transcription endpoint for audio")
                if _kind() == "comfyui":
                    if _qwen_image_selected():
                        self._json(202, _submit_qwen_image(body))
                        return
                    job_kind = str(body.get("workflow") or "text_to_image")
                    if _creator_selected() and body.get("model_id") == creator_capabilities.WAN:
                        queue = _creator()
                        body["aspect"] = "custom"
                        body.setdefault("request_id", str(uuid.uuid4()))
                        if job_kind == "image_to_video" and not body.get("reference"):
                            reference = queue.import_reference(source={"folder": "input", "name": body.get("image_name")})
                            body["reference"] = reference["id"]
                        self._json(202, queue.submit(body))
                    elif _creator_selected() and job_kind in {"text_to_video", "image_to_video"}:
                        raise ValueError("Use the Wan 2.2 model for this Creator Studio instance.")
                    else:
                        self._json(202, _submit_comfy(job_kind, body))
                    return
                model = str(body.get("model") or "")
                prompt = str(body.get("prompt") or "").strip()
                context_length = max(
                    512, min(32768, int(body.get("num_ctx") or 4096))
                )
                if not model or not prompt or len(prompt) > 32_000:
                    raise ValueError("choose a model and enter a prompt")
                installed = {item["id"] for item in _ollama_models() if item.get("state") == "ready"}
                if model not in installed and model + ":latest" not in installed:
                    raise ValueError("download the model before generating")
                upstream_body = _ollama_chat_payload(
                    model,
                    prompt,
                    max_tokens=max(1, int(body.get("max_tokens") or 128)),
                    context_length=context_length,
                    allow_thinking=bool(body.get("allow_thinking", False)),
                )
                status, payload = _upstream_json(
                    "/api/chat",
                    method="POST",
                    payload=upstream_body,
                    timeout=600,
                )
                if status != 200:
                    raise RuntimeError("Ollama could not complete the request")
                eval_count = int(payload.get("eval_count") or 0)
                eval_duration = int(payload.get("eval_duration") or 0)
                prompt_eval_count = int(payload.get("prompt_eval_count") or 0)
                prompt_eval_duration = int(
                    payload.get("prompt_eval_duration") or 0
                )
                load_duration = int(payload.get("load_duration") or 0)
                total_duration = int(payload.get("total_duration") or 0)
                message = payload.get("message") or {}
                response_text = str(message.get("content") or "")
                self._json(200, {
                    "model": model,
                    "response": response_text,
                    "done": bool(payload.get("done")),
                    "eval_count": eval_count,
                    "tokens_per_second": round(eval_count / (eval_duration / 1e9), 2) if eval_duration and eval_count else None,
                    "prompt_eval_count": prompt_eval_count,
                    "prompt_tokens_per_second": (
                        round(prompt_eval_count / (prompt_eval_duration / 1e9), 2)
                        if prompt_eval_duration and prompt_eval_count
                        else None
                    ),
                    "load_duration_s": round(load_duration / 1e9, 3),
                    "prompt_eval_duration_s": round(prompt_eval_duration / 1e9, 3),
                    "eval_duration_s": round(eval_duration / 1e9, 3),
                    "total_duration_s": round(total_duration / 1e9, 3),
                    "time_to_first_token_estimate_s": round(
                        (load_duration + prompt_eval_duration) / 1e9, 3
                    ),
                    "num_ctx": context_length,
                })
                return
            self._json(404, {"error": "not found"})
        except CreatorConflict as error:
            self._json(409, {"error": str(error)})
        except FileNotFoundError:
            self._json(404, {"error": "application resource not found"})
        except (ValueError, json.JSONDecodeError) as error:
            self._json(400, {"error": str(error)})
        except Exception:
            self._json(502, {"error": "application operation failed"})

    def _get_training(self, path):
        studio = _training_studio()
        if path == "/api/training/runs":
            self._json(200, studio.list())
            return
        route = re.fullmatch(r"/api/training/runs/([a-f0-9]{32})(?:/artifact/([a-z0-9_.-]+))?", path)
        if not route:
            raise FileNotFoundError
        run_id, filename = route.groups()
        if filename is None:
            self._json(200, studio.detail(run_id))
        else:
            with studio.artifact(run_id, filename) as stream:
                self._serve_stream(stream, filename, download=True)

    def _post_training(self, path):
        if not _healthy():
            raise FileNotFoundError("The training model is unavailable.")
        studio = _training_studio()
        if path == "/api/training/dataset":
            self._json(200, studio.validate(self._json_body()))
            return
        if path == "/api/training/runs":
            self._json(202, studio.start(self._json_body()))
            return
        route = re.fullmatch(r"/api/training/runs/([a-f0-9]{32})/(stop|resume)", path)
        if not route:
            raise FileNotFoundError
        run_id, action = route.groups()
        body = self._json_body()
        self._json(202, studio.cancel(run_id) if action == "stop" else studio.resume(run_id, body))

    def _stream_playground(self, body):
        available = {item["id"] for item in _ollama_models() if item["state"] == "ready"}
        version = body.pop("history_version", None)
        payload = _playground_payload(body, available)
        session = {"events": queue.Queue(maxsize=24), "stopped": threading.Event()}
        worker = threading.Thread(target=_run_playground, args=(payload, _upstream_port(), session), daemon=True)
        with CHAT_LOCK:
            if ACTIVE_CHAT:
                raise CreatorConflict("A generation is already running in this instance.")
            book = _chat_book(_playground_history(), payload["model"])
            if ((version is not None and version != book["version"])
                    or (version is None and len(book["chats"]) > 1)):
                raise CreatorConflict("Conversation changed. Reload before sending.")
            session["version"] = book["version"]
            ACTIVE_CHAT["session"] = session
            try:
                worker.start()
            except RuntimeError:
                ACTIVE_CHAT.clear()
                raise
        self.close_connection = True
        deadline = time.monotonic() + CHAT_DEADLINE
        try:
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Accel-Buffering", "no")
            self.send_header("Connection", "close")
            self.end_headers()
            while True:
                try:
                    event = session["events"].get(timeout=1)
                except queue.Empty:
                    event = {"type": "ping"} if worker.is_alive() and time.monotonic() < deadline else {
                        "type": "error", "message": "Inference did not finish in time.",
                    }
                self.wfile.write(json.dumps(event, separators=(",", ":")).encode() + b"\n")
                if event["type"] in ("done", "error"):
                    break
                if time.monotonic() >= deadline:
                    self.wfile.write(b'{"type":"error","message":"Inference reached the request time limit."}\n')
                    break
        except OSError:
            pass
        finally:
            _stop_playground(session)

    def _get_creator(self, parsed) -> None:
        queue = _creator()
        parts = parsed.path.removeprefix("/api/creator/").split("/")
        if parts == ["queue"]:
            self._json(200, queue.snapshot())
        elif parts == ["waveform"]:
            name = urllib.parse.parse_qs(parsed.query).get("file", [""])[0]
            self._json(200, queue.audio_waveform(name))
        elif parts == ["references"]:
            self._json(200, queue.reference_library())
        elif len(parts) == 2 and parts[0] == "projects":
            self._json(200, queue.project(parts[1]))
        elif len(parts) == 2 and parts[0] == "jobs":
            self._json(200, queue.get_job(parts[1]))
        elif len(parts) == 2 and parts[0] == "references":
            self._json(200, queue.get_reference(parts[1]))
        elif len(parts) == 3 and parts[0] == "media":
            stream_context, filename = queue.open_media(parts[1], parts[2])
            with stream_context as stream:
                download = urllib.parse.parse_qs(parsed.query).get("download") == ["1"]
                self._serve_stream(stream, filename, download=download)
        else:
            raise FileNotFoundError

    def _post_creator(self, path: str) -> None:
        queue = _creator()
        route = path.removeprefix("/api/creator/")
        if route == "references/upload":
            self._json(201, queue.import_reference(data=self._body(creator_media.MAX_REFERENCE_BYTES)))
            return
        body = self._json_body()
        if route.startswith("portable/"):
            if _application_config().get("creator_portability") is not True:
                raise FileNotFoundError
            # The gateway discards any client-supplied receipt and derives a
            # fresh expected value from the active session on each transfer.
            body["seal"] = self.headers.get("X-Project-Receipt")
            try:
                if route in ("portable/prepare", "portable/export"):
                    if body.get("format") == "media-zip":
                        if _application_config().get("creator_asset_packages") is not True:
                            raise FileNotFoundError
                        handler = creator_portability.export_media
                    elif "format" in body:
                        raise ValueError("Unknown export format.")
                    else:
                        handler = creator_portability.export
                    result = handler(queue, body, prepare=route == "portable/prepare")
                elif route in ("portable/inspect", "portable/import") and body.get("kind") == "image-v1":
                    if __package__:
                        from .image_studio import archive_index
                    else:
                        sys.path.insert(0, str(Path(__file__).resolve().parent))
                        try:
                            from image_studio import archive_index
                        finally:
                            sys.path.pop(0)
                    result = creator_portability.image_references(queue, body, archive_index,
                                                                  inspect=route == "portable/inspect")
                elif route in ("portable/inspect", "portable/import"):
                    result = creator_portability.restore(queue, body, inspect=route == "portable/inspect")
                else:
                    raise FileNotFoundError
            except (TypeError, KeyError, AttributeError, OSError, OverflowError, RecursionError) as error:
                raise ValueError("Project media is unavailable or malformed.") from error
            self._json(200, result)
            return
        if route == "narration":
            if not creator_narration.public_voices():
                raise FileNotFoundError("Narration is unavailable for this model configuration.")
            self._json(201, queue.narrate(body, creator_narration.synthesize))
            return
        if route == "references/import":
            self._json(201, queue.import_reference(source=body))
            return
        if route == "storyboard/generate":
            try:
                self._json(200, queue.plan_storyboard(body))
            except RuntimeError as error:
                self._json(503, {"error": str(error)})
            return
        if route == "storyboard/validate":
            canvas = creator_capabilities.studio_resolution(body.get("canvas") or {}, queue.model, device=queue.device)
            lengths = next(item["frames"] for item in queue.capabilities["native_sizes"]
                           if tuple(item["size"]) == (canvas["width"], canvas["height"]))
            plan = body.get("plan")
            scenes = plan.get("scenes") if isinstance(plan, dict) else None
            if not isinstance(scenes, list) or not 1 <= len(scenes) <= 8:
                raise ValueError("An AI storyboard needs one to eight scenes.")
            result = creator_storyboard.validate(
                plan, len(scenes), [round(length / canvas["fps"], 4) for length in lengths],
            )
            if not queue.image_conditioning:
                for scene in result["scenes"]:
                    scene["reference_strategy"] = "none"
            elif queue.image_required:
                for index, scene in enumerate(result["scenes"]):
                    if scene["reference_strategy"] == "none":
                        scene["reference_strategy"] = "previous_frame" if index else "upload"
            self._json(200, result)
            return
        handlers = {
            "jobs": (queue.submit, 202),
            "projects/save": (queue.save_project, 200),
            "projects/manage": (queue.manage_project, 200),
            "projects/select-variant": (queue.select_variant, 200),
            "projects/estimate": (queue.estimate, 200),
            "projects/generate": (queue.generate_project, 202),
            "projects/assemble": (queue.assemble, 202),
            "projects/soundtrack": (queue.soundtrack, 202),
            "projects/effect": (queue.sound_effect, 202),
            "projects/local-edit": (queue.local_edit, 202),
            "projects/import-video": (queue.import_video, 202),
            "projects/export-timeline": (queue.export_timeline, 202),
            "extensions/estimate": (queue.estimate_extension, 200),
            "extensions": (queue.extend, 202),
            "exports/loop": (queue.ambient_loop, 202),
            "exports/loop-estimate": (queue.estimate_loop, 200),
        }
        if route in handlers:
            handler, status = handlers[route]
            self._json(status, handler(body))
            return
        queue_actions = {"queue/resume": queue.resume, "queue/pause": queue.pause,
                         "queue/cancel-queued": queue.cancel_queued}
        if route in queue_actions:
            self._json(200, queue_actions[route]())
            return
        action = re.fullmatch(r"jobs/([0-9a-f-]{36})/(cancel|retry)", route)
        if not action:
            raise FileNotFoundError
        job_id, name = action.groups()
        self._json(200, queue.cancel(job_id) if name == "cancel" else queue.retry(job_id, body))

    def _serve_file(self, path: Path) -> None:
        with path.open("rb") as stream:
            self._serve_stream(stream, path.name)

    def _serve_stream(self, stream, filename: str, *, download: bool = False) -> None:
        size = os.fstat(stream.fileno()).st_size
        start = 0
        end = size - 1
        status = HTTPStatus.OK
        raw_range = self.headers.get("Range", "")
        if raw_range:
            match = re.fullmatch(r"bytes=(\d*)-(\d*)", raw_range.strip())
            if not match:
                self.send_error(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                return
            if match.group(1):
                start = int(match.group(1))
                if match.group(2):
                    end = min(int(match.group(2)), size - 1)
            elif match.group(2):
                start = max(0, size - int(match.group(2)))
            if start > end or start >= size:
                self.send_error(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                return
            status = HTTPStatus.PARTIAL_CONTENT
        length = end - start + 1
        self.send_response(status)
        content_type = "text/vtt; charset=utf-8" if filename.endswith(".vtt") else (
            mimetypes.guess_type(filename)[0] or "application/octet-stream"
        )
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if download:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        if status == HTTPStatus.PARTIAL_CONTENT:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        if self.command == "HEAD":
            return
        stream.seek(start)
        remaining = length
        while remaining:
            chunk = stream.read(min(65_536, remaining))
            if not chunk:
                break
            self.wfile.write(chunk)
            remaining -= len(chunk)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main() -> int:
    kind = _kind()
    if kind not in {"comfyui", "ollama", "audio", "training"}:
        raise SystemExit("unsupported CORESOME_APPLICATION_KIND")
    server = Server(("127.0.0.1", APP_PORT), Handler)
    if _creator_selected():
        _creator()
    server.serve_forever(poll_interval=0.5)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
