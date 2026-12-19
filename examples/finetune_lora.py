#!/usr/bin/env python3
"""Deterministic LoRA/QLoRA fine-tuning, resume and adapter inference smoke.

This example uses only a public shared-cache base model and synthetic local
data. It is intended to prove the training stack and lifecycle without sending
customer data to an external service.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import time
from pathlib import Path

import torch
from datasets import Dataset
from peft import LoraConfig, PeftModel, get_peft_model, prepare_model_for_kbit_training
from transformers import (
    AutoModelForCausalLM,
    AutoTokenizer,
    DataCollatorForLanguageModeling,
    Trainer,
    TrainingArguments,
)


EXAMPLES = [
    ("Explain what a GPU lease is in one sentence.", "A GPU lease gives one workload exclusive use of allocated GPUs for its lifetime."),
    ("What should happen when a customer stops an instance?", "Stop should release compute while preserving the encrypted workspace."),
    ("Why identify GPUs by UUID?", "A UUID remains stable when PCI bus ordering changes after a reboot."),
    ("Why are model weights mounted read-only?", "A read-only shared cache prevents tenants from modifying common base weights."),
    ("What is the purpose of an SSH host key check?", "It confirms the remote server identity before credentials or data are sent."),
    ("How should a fine-tuning run store checkpoints?", "Checkpoints belong in encrypted workspace storage and should be resumable."),
    ("What does a storage-only stop preserve?", "It preserves the encrypted local SSD and bills only that retained storage."),
    ("Why should reserved GPUs stay masked from mining?", "Mining must not race with a customer workload that owns the GPU."),
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model-path", default="/opt/coresome/models/qwen3-0.6b")
    parser.add_argument("--output-dir", default="/workspace/finetune/qwen3-lora")
    parser.add_argument("--mode", choices=("lora", "qlora"), default="lora")
    parser.add_argument("--max-steps", type=int, default=8)
    parser.add_argument("--save-steps", type=int, default=4)
    parser.add_argument("--max-length", type=int, default=128)
    parser.add_argument("--resume", default="")
    return parser.parse_args()


def latest_checkpoint(output_dir: Path) -> str:
    checkpoints = []
    for path in output_dir.glob("checkpoint-*"):
        try:
            checkpoints.append((int(path.name.rsplit("-", 1)[-1]), path))
        except ValueError:
            continue
    if not checkpoints:
        return ""
    return str(max(checkpoints, key=lambda item: item[0])[1])


def main() -> int:
    args = parse_args()
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is required for this training example")
    if args.mode == "qlora":
        try:
            import bitsandbytes  # noqa: F401
        except ImportError as error:
            raise RuntimeError("QLoRA requires the pinned Phase 3D bitsandbytes runtime") from error

    model_path = Path(args.model_path)
    if not (model_path / "config.json").is_file():
        raise RuntimeError(f"base model is not available at {model_path}")
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    tokenizer = AutoTokenizer.from_pretrained(
        model_path,
        local_files_only=True,
        trust_remote_code=False,
    )
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    tokenizer.padding_side = "right"

    load_kwargs = {
        "torch_dtype": torch.float16,
        "device_map": {"": 0},
        "local_files_only": True,
        "trust_remote_code": False,
    }
    if args.mode == "qlora":
        from transformers import BitsAndBytesConfig

        load_kwargs["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=torch.float16,
            bnb_4bit_use_double_quant=True,
        )
    model = AutoModelForCausalLM.from_pretrained(model_path, **load_kwargs)
    if args.mode == "qlora":
        model = prepare_model_for_kbit_training(model)

    lora = LoraConfig(
        r=8,
        lora_alpha=16,
        lora_dropout=0.05,
        bias="none",
        task_type="CAUSAL_LM",
        target_modules=[
            "q_proj",
            "k_proj",
            "v_proj",
            "o_proj",
            "gate_proj",
            "up_proj",
            "down_proj",
        ],
    )
    model = get_peft_model(model, lora)
    model.train()

    rows = []
    for instruction, answer in EXAMPLES * 8:
        prompt = f"<|im_start|>user\n{instruction}<|im_end|>\n<|im_start|>assistant\n{answer}<|im_end|>"
        rows.append({"text": prompt})

    def tokenize(batch):
        encoded = tokenizer(
            batch["text"],
            truncation=True,
            max_length=args.max_length,
            padding="max_length",
        )
        encoded["labels"] = [list(values) for values in encoded["input_ids"]]
        return encoded

    dataset = Dataset.from_list(rows).map(
        tokenize, batched=True, remove_columns=["text"]
    )
    collator = DataCollatorForLanguageModeling(tokenizer=tokenizer, mlm=False)

    probe = tokenizer(
        "Explain what a GPU lease is in one sentence.",
        return_tensors="pt",
    )
    probe = {key: value.to("cuda") for key, value in probe.items()}
    model.eval()
    with torch.inference_mode():
        before = model(**probe).logits[0, -1, :].float().cpu()
    model.train()

    resume_checkpoint = None
    if args.resume:
        resume_checkpoint = (
            latest_checkpoint(output_dir)
            if args.resume in {"latest", "auto"}
            else args.resume
        )
        if not resume_checkpoint or not Path(resume_checkpoint).is_dir():
            raise RuntimeError("requested resume checkpoint is unavailable")

    training_seconds = time.perf_counter()
    training_args = TrainingArguments(
        output_dir=str(output_dir),
        max_steps=args.max_steps,
        save_steps=args.save_steps,
        save_total_limit=2,
        per_device_train_batch_size=1,
        gradient_accumulation_steps=2,
        learning_rate=2e-4,
        logging_steps=1,
        report_to=[],
        remove_unused_columns=False,
        fp16=True,
        gradient_checkpointing=True,
        gradient_checkpointing_kwargs={"use_reentrant": False},
        dataloader_pin_memory=False,
        optim="paged_adamw_8bit" if args.mode == "qlora" else "adamw_torch_fused",
    )
    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=dataset,
        data_collator=collator,
    )
    train_result = trainer.train(resume_from_checkpoint=resume_checkpoint)
    training_seconds = time.perf_counter() - training_seconds
    model.save_pretrained(output_dir)
    tokenizer.save_pretrained(output_dir)
    trainer.save_state()

    model.eval()
    with torch.inference_mode():
        after = model(**probe).logits[0, -1, :].float().cpu()
        max_logit_difference = float((after - before).abs().max().item())
        prompt = tokenizer(
            "Explain what a GPU lease is in one sentence.",
            return_tensors="pt",
        )
        prompt = {key: value.to("cuda") for key, value in prompt.items()}
        generated = model.generate(
            **prompt,
            max_new_tokens=32,
            do_sample=False,
            pad_token_id=tokenizer.eos_token_id,
        )
    inference_text = tokenizer.decode(
        generated[0][prompt["input_ids"].shape[1] :],
        skip_special_tokens=True,
    ).strip()
    losses = [
        float(item["loss"])
        for item in trainer.state.log_history
        if "loss" in item and math.isfinite(float(item["loss"]))
    ]
    if not losses:
        raise RuntimeError("training produced no finite loss samples")
    if max_logit_difference <= 0:
        raise RuntimeError("trained adapter did not change model logits")
    result = {
        "mode": args.mode,
        "base_model": str(model_path),
        "resumed_from": resume_checkpoint,
        "global_step": int(trainer.state.global_step),
        "max_steps": args.max_steps,
        "loss_samples": losses,
        "first_loss": losses[0],
        "last_loss": losses[-1],
        "adapter_logit_max_difference": max_logit_difference,
        "training_seconds": training_seconds,
        "train_runtime_seconds": float(train_result.metrics.get("train_runtime") or 0),
        "adapter_path": str(output_dir),
        "checkpoints": sorted(path.name for path in output_dir.glob("checkpoint-*")),
        "inference_text": inference_text,
        "peak_gpu_memory_mb": round(torch.cuda.max_memory_allocated() / 1024**2, 1),
        "torch_version": torch.__version__,
        "cuda_version": torch.version.cuda,
    }
    (output_dir / "training-result.json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print("CORESOME_TRAINING_RESULT=" + json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
