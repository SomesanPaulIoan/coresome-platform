"""Evaluate the cached Qwen3 0.6B checkpoint for local storyboard planning."""

import json
import re
import time
from pathlib import Path

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer


def main():
    torch.set_num_threads(4)
    torch.set_num_interop_threads(1)
    source = "/opt/coresome/models/qwen3-0.6b"
    started = time.monotonic()
    tokenizer = AutoTokenizer.from_pretrained(source, local_files_only=True, trust_remote_code=False)
    model = AutoModelForCausalLM.from_pretrained(
        source, local_files_only=True, trust_remote_code=False, dtype=torch.float32,
    )
    loaded = time.monotonic()
    instructions = (
        'Write exactly three shots for a silent short film. Keep the same subject and place. '
        'Return a JSON object with "scenes", an array of three objects. Every object must have only '
        'the string keys "title", "visual_prompt", "camera". Each visual prompt should describe '
        'specific visible action, lighting and surroundings. No markdown or commentary.'
    )
    idea = (
        "A clay courier in a yellow raincoat cycles through an empty cobalt-blue market at dawn, "
        "delivers a glowing glass seed to a greenhouse keeper, and watches a tiny plant emerge."
    )
    messages = [{"role": "system", "content": instructions}, {"role": "user", "content": idea}]
    tokens = tokenizer.apply_chat_template(
        messages, tokenize=True, add_generation_prompt=True, enable_thinking=False, return_tensors="pt",
        return_dict=True,
    )
    with torch.inference_mode():
        generated = model.generate(**tokens, max_new_tokens=440, do_sample=False)
    completion = tokenizer.decode(generated[0][tokens["input_ids"].shape[1]:], skip_special_tokens=True).strip()
    block = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", completion, re.DOTALL)
    plan = json.loads(block.group(1) if block else completion)
    assert set(plan) == {"scenes"} and len(plan["scenes"]) == 3
    for scene in plan["scenes"]:
        assert set(scene) == {"title", "visual_prompt", "camera"}
        assert all(isinstance(value, str) and value.strip() for value in scene.values())
    print(json.dumps({
        "load_seconds": round(loaded - started, 3), "inference_seconds": round(time.monotonic() - loaded, 3),
        "peak_cgroup_memory_bytes": int(Path("/sys/fs/cgroup/memory.peak").read_text()),
        "cuda_visible": torch.cuda.is_available(), "scene_count": len(plan["scenes"]), "synthetic_storyboard": plan,
    }, indent=2))


main()
