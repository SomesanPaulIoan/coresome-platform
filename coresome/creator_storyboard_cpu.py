"""Use the mounted Qwen3 checkpoint without reaching a model service."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

MODEL = Path("/opt/coresome/models/qwen3-0.6b")
REVISION = "c1899de289a04d12100db370d81485cdf75e47ca"
FIELDS = ("title", "visual_prompt", "camera")


def available():
    try:
        weights = MODEL / "model.safetensors"
        return weights.is_file() and bool(os.statvfs(weights).f_flag & os.ST_RDONLY)
    except OSError:
        return False


def propose(prompt, count, retry):
    env = dict(os.environ, CUDA_VISIBLE_DEVICES="", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", USE_HUB_KERNELS="NO",
               TOKENIZERS_PARALLELISM="false", OPENBLAS_NUM_THREADS="4", OMP_NUM_THREADS="4", MKL_NUM_THREADS="4")
    try:
        result = subprocess.run(
            [sys.executable, "-I", "-B", str(Path(__file__))],
            input=json.dumps({"prompt": prompt, "count": count, "retry": retry}), env=env, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=100, check=True,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise RuntimeError("The local planner did not finish. Try a shorter story idea.") from error
    try:
        plan = json.loads(result.stdout)
    except ValueError:
        return None
    if not isinstance(plan, dict) or set(plan) != {"scenes"}:
        return None
    scenes = plan["scenes"]
    if not isinstance(scenes, list) or len(scenes) != count:
        return None
    for scene in scenes:
        if not isinstance(scene, dict) or set(scene) != set(FIELDS):
            return None
        if not all(isinstance(value, str) and value.strip() for value in scene.values()):
            return None
    return scenes


def _worker():
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    request = json.load(sys.stdin)
    count = request["count"]
    torch.set_num_threads(4)
    torch.set_num_interop_threads(1)
    tokenizer = AutoTokenizer.from_pretrained(MODEL, local_files_only=True, trust_remote_code=False)
    model = AutoModelForCausalLM.from_pretrained(
        MODEL, local_files_only=True, trust_remote_code=False, dtype=torch.float32,
    )
    instructions = (
        f'Write exactly {count} shots for a silent short film. Keep the same subject and place. '
        f'Return a JSON object with "scenes", an array of {count} objects. Every object must have only '
        'the string keys "title", "visual_prompt", "camera". Each visual prompt should describe '
        'specific visible action, lighting and surroundings. No markdown or commentary.'
    )
    if request["retry"]:
        instructions += ' Use one short sentence per field. End the last object and close the JSON array.'
    tokens = tokenizer.apply_chat_template(
        [{"role": "system", "content": instructions}, {"role": "user", "content": request["prompt"]}],
        tokenize=True, add_generation_prompt=True, enable_thinking=False, return_tensors="pt", return_dict=True,
    )
    if tokens["input_ids"].shape[1] > 1700:
        raise ValueError("The storyboard prompt exceeds the supported context.")
    with torch.inference_mode():
        generated = model.generate(**tokens, max_new_tokens=440, do_sample=False)
    completion = tokenizer.decode(generated[0][tokens["input_ids"].shape[1]:], skip_special_tokens=True).strip()
    block = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", completion, re.DOTALL)
    print(block.group(1) if block else completion)


if __name__ == "__main__":
    _worker()
