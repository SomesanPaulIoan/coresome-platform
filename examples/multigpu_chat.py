#!/usr/bin/env python3
"""Run a minimal public-model chatbot distributed across allocated GPUs."""

from __future__ import annotations

import argparse
import json
import time

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer, TextIteratorStreamer


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--model", default="Qwen/Qwen2.5-7B-Instruct"
    )
    parser.add_argument("--revision", default=None)
    parser.add_argument("--prompt", default="Explain GPU tensor parallelism in two sentences.")
    parser.add_argument("--max-new-tokens", type=int, default=128)
    args = parser.parse_args()
    if not torch.cuda.is_available():
        raise SystemExit("CUDA is not available in this instance")

    dtype = (
        torch.bfloat16
        if torch.cuda.is_bf16_supported()
        else torch.float16
    )
    tokenizer = AutoTokenizer.from_pretrained(
        args.model,
        revision=args.revision,
    )
    model = AutoModelForCausalLM.from_pretrained(
        args.model,
        revision=args.revision,
        torch_dtype=dtype,
        device_map="auto",
        low_cpu_mem_usage=True,
    )
    messages = [{"role": "user", "content": args.prompt}]
    inputs = tokenizer.apply_chat_template(
        messages,
        add_generation_prompt=True,
        return_tensors="pt",
    ).to(model.device)
    streamer = TextIteratorStreamer(
        tokenizer,
        skip_prompt=True,
        skip_special_tokens=True,
    )
    generation = {
        **inputs,
        "max_new_tokens": args.max_new_tokens,
        "do_sample": False,
        "streamer": streamer,
    }
    started = time.perf_counter()
    import threading

    thread = threading.Thread(
        target=model.generate,
        kwargs=generation,
        daemon=True,
    )
    thread.start()
    generated = ""
    first_token_at = None
    for text in streamer:
        if first_token_at is None:
            first_token_at = time.perf_counter()
        generated += text
        print(text, end="", flush=True)
    thread.join()
    elapsed = time.perf_counter() - started
    output_tokens = len(
        tokenizer(generated, add_special_tokens=False).input_ids
    )
    print()
    print(
        json.dumps(
            {
                "model": args.model,
                "model_revision": args.revision,
                "dtype": str(dtype).replace("torch.", ""),
                "generated_output_tokens": output_tokens,
                "seconds": elapsed,
                "tokens_per_second": output_tokens / elapsed,
                "time_to_first_token_s": (
                    first_token_at - started
                    if first_token_at is not None
                    else None
                ),
                "model_vram_allocated_mib": {
                    str(index): torch.cuda.memory_allocated(index) / 1024**2
                    for index in range(torch.cuda.device_count())
                },
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
