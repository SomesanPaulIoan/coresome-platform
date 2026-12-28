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
import signal
import tempfile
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
    TrainerCallback,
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
    parser.add_argument("--dataset", type=Path)
    parser.add_argument("--columns", nargs=2, metavar=("INSTRUCTION", "RESPONSE"))
    parser.add_argument("--validation-percent", type=int, default=10)
    parser.add_argument("--batch-size", type=int, default=1)
    parser.add_argument("--accumulate", type=int, default=2)
    parser.add_argument("--learning-rate", type=float, default=2e-4)
    parser.add_argument("--rank", type=int, default=8)
    parser.add_argument("--alpha", type=int, default=16)
    parser.add_argument("--dropout", type=float, default=0.05)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--eval-prompt", default="Explain what a GPU lease is in one sentence.")
    args = parser.parse_args()
    if not (1 <= args.max_steps <= 10000 and 1 <= args.save_steps <= 1000 and 64 <= args.max_length <= 2048
            and 1 <= args.batch_size <= 2 and 1 <= args.accumulate <= 32
            and 1e-6 <= args.learning_rate <= 0.001 and args.rank in (4, 8, 16, 32)
            and 1 <= args.alpha <= 64 and 0 <= args.dropout <= 0.25
            and 0 <= args.seed < 2**31 and 0 <= args.validation_percent <= 40
            and 1 <= len(args.eval_prompt.strip()) <= 2000):
        parser.error("Choose settings within the supported bounds for this single-device example.")
    if args.columns and not args.dataset:
        parser.error("Provide a dataset to use column mapping.")
    if args.dataset and args.resume and args.resume != "latest":
        parser.error("Resume a dataset run from its own latest checkpoint.")
    return args


def latest_checkpoint(output_dir: Path) -> str:
    checkpoints = []
    for path in output_dir.glob("checkpoint-*"):
        try:
            if not path.is_symlink() and (path / "trainer_state.json").is_file() and (path / "adapter_model.safetensors").is_file():
                checkpoints.append((int(path.name.rsplit("-", 1)[-1]), path))
        except ValueError:
            continue
    if not checkpoints:
        return ""
    return str(max(checkpoints, key=lambda item: item[0])[1])


def write_json(path, value):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as staged:
        json.dump(value, staged, indent=2, sort_keys=True, allow_nan=False)
        staged.write("\n")
        temp = Path(staged.name)
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


class JobStatus(TrainerCallback):
    def __init__(self, path):
        self.path = path
        self.stop = False
        self.latest = {}

    def stage(self, stage, state=None):
        if state is not None:
            self.latest.update(step=state.global_step, planned_steps=state.max_steps, epoch=state.epoch)
        write_json(self.path, {**self.latest, "stage": stage})

    def on_step_begin(self, args, state, control, **kwargs):
        self.stage("training", state)

    def on_step_end(self, args, state, control, **kwargs):
        if self.stop:
            control.should_save = True
            control.should_training_stop = True
        if control.should_evaluate or control.should_save:
            self.stage("evaluating" if control.should_evaluate else "checkpoint", state)
        return control

    def on_evaluate(self, args, state, control, **kwargs):
        if control.should_save:
            self.stage("checkpoint", state)

    def on_save(self, args, state, control, **kwargs):
        self.stage("checkpoint_saved", state)

    def on_log(self, args, state, control, logs=None, **kwargs):
        values = {key: value for key, value in (logs or {}).items()
                  if type(value) in (int, float) and math.isfinite(value)}
        self.latest["metrics"] = values
        self.stage("evaluating" if control.should_evaluate or "eval_loss" in values else
                   "checkpoint" if control.should_save else "training", state)


def main() -> int:
    args = parse_args()
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", USE_HUB_KERNELS="NO",
                      TOKENIZERS_PARALLELISM="false")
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
    status = JobStatus(output_dir / "training-progress.json")
    report = None
    dataset_rows = validation_rows = []
    if args.dataset:
        import numpy as np
        from training_dataset import load_dataset, rendered_chat_rows

        # Trainer checkpoints contain PyTorch tensor states and NumPy's RNG
        # array. Force restricted deserialization even on resume paths that
        # request a regular torch.load().
        os.environ["TORCH_FORCE_WEIGHTS_ONLY_LOAD"] = "1"
        torch.serialization.add_safe_globals([
            (np._core.multiarray._reconstruct, "numpy._core.multiarray._reconstruct"),
            np.ndarray, np.dtype, np.dtypes.UInt32DType,
        ])

        if not args.resume and any(output_dir.iterdir()):
            raise ValueError("Choose an empty output directory for a new dataset training run.")
        if not args.resume:
            status.stage("preparing")
        dataset_rows, validation_rows, report = load_dataset(
            args.dataset, columns=args.columns, validation_percent=args.validation_percent, seed=args.seed,
        )
        if report["invalid"] or len(dataset_rows) < 2:
            raise ValueError("Validate the dataset first. Training needs at least two unique valid training records.")
        if torch.cuda.device_count() != 1:
            raise RuntimeError("The dataset training workflow requires exactly one assigned GPU.")
        contract = {
            "dataset": report, "base": str(model_path.resolve()), "mode": args.mode, "max_length": args.max_length,
            "batch_size": args.batch_size, "accumulate": args.accumulate, "seed": args.seed, "columns": args.columns,
            "learning_rate": args.learning_rate, "rank": args.rank, "alpha": args.alpha,
            "dropout": args.dropout, "validation_percent": args.validation_percent,
        }
        contract_path = output_dir / "training-contract.json"
        if args.resume:
            if not contract_path.is_file() or json.loads(contract_path.read_text()) != contract:
                raise ValueError("The dataset or training settings changed. Resume uses the original run settings.")
        else:
            write_json(contract_path, contract)
        status.stage("loading")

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
        r=args.rank,
        lora_alpha=args.alpha,
        lora_dropout=args.dropout,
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

    def input_rows(chats):
        encoded_rows, lengths = rendered_chat_rows(tokenizer, chats)
        if any(length > args.max_length for length in lengths):
            raise ValueError(f"{sum(length > args.max_length for length in lengths)} records exceed the selected token length.")
        if lengths:
            report["token_lengths"] = {**report.get("token_lengths", {}),
                                       "training" if chats is dataset_rows else "validation": {
                                           "minimum": min(lengths), "maximum": max(lengths),
                                           "mean": round(sum(lengths) / len(lengths), 2),
                                       }}
        return encoded_rows

    rows = input_rows(dataset_rows) if args.dataset else [
        {"text": f"<|im_start|>user\n{instruction}<|im_end|>\n<|im_start|>assistant\n{answer}<|im_end|>"}
        for instruction, answer in EXAMPLES * 8
    ]

    def tokenize(batch):
        encoded = tokenizer(
            batch["text"],
            truncation=True,
            max_length=args.max_length,
            padding="max_length",
            add_special_tokens=not bool(args.dataset),
        )
        encoded["labels"] = [list(values) for values in encoded["input_ids"]]
        return encoded

    dataset = Dataset.from_list(rows).map(
        tokenize, batched=True, remove_columns=["text"]
    )
    validation = Dataset.from_list(input_rows(validation_rows)).map(
        tokenize, batched=True, remove_columns=["text"],
    ) if validation_rows else None
    collator = DataCollatorForLanguageModeling(tokenizer=tokenizer, mlm=False)

    probe = tokenizer(
        args.eval_prompt,
        return_tensors="pt",
    )
    probe = {key: value.to("cuda") for key, value in probe.items()}
    model.eval()
    with torch.inference_mode():
        before = model(**probe).logits[0, -1, :].float().cpu()
        if args.dataset:
            with model.disable_adapter():
                baseline = model.generate(**probe, max_new_tokens=32, do_sample=False, pad_token_id=tokenizer.eos_token_id)
            baseline_text = tokenizer.decode(baseline[0][probe["input_ids"].shape[1]:], skip_special_tokens=True).strip()
    model.train()

    resume_checkpoint = None
    previous_tokens = 0
    if args.resume:
        resume_checkpoint = (
            latest_checkpoint(output_dir)
            if args.resume in {"latest", "auto"}
            else args.resume
        )
        if not resume_checkpoint or not Path(resume_checkpoint).is_dir():
            raise RuntimeError("requested resume checkpoint is unavailable")
        if args.dataset:
            previous_tokens = int(json.loads((Path(resume_checkpoint) / "trainer_state.json").read_text())
                                  .get("num_input_tokens_seen", 0))

    training_seconds = time.perf_counter()
    training_args = TrainingArguments(
        output_dir=str(output_dir),
        max_steps=args.max_steps,
        save_steps=args.save_steps,
        save_total_limit=2,
        per_device_train_batch_size=args.batch_size,
        gradient_accumulation_steps=args.accumulate,
        learning_rate=args.learning_rate,
        logging_steps=1,
        report_to=[],
        remove_unused_columns=False,
        fp16=True,
        gradient_checkpointing=True,
        gradient_checkpointing_kwargs={"use_reentrant": False},
        dataloader_pin_memory=False,
        optim="paged_adamw_8bit" if args.mode == "qlora" else "adamw_torch_fused",
        seed=args.seed,
        include_num_input_tokens_seen="non_padding",
        eval_strategy="steps" if validation is not None else "no",
        eval_steps=args.save_steps,
    )
    if args.dataset:
        def stop_after_step(*_):
            status.stop = True

        signal.signal(signal.SIGINT, stop_after_step)
        signal.signal(signal.SIGTERM, stop_after_step)
    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=dataset,
        eval_dataset=validation,
        data_collator=collator,
        callbacks=[status] if args.dataset else [],
    )
    train_result = trainer.train(resume_from_checkpoint=resume_checkpoint)
    training_seconds = time.perf_counter() - training_seconds
    if args.dataset:
        status.stage("exporting", trainer.state)
    model.save_pretrained(output_dir)
    if not args.dataset:
        tokenizer.save_pretrained(output_dir)
    trainer.save_state()

    if args.dataset:
        status.stage("evaluating", trainer.state)
    model.eval()
    with torch.inference_mode():
        after = model(**probe).logits[0, -1, :].float().cpu()
        max_logit_difference = float((after - before).abs().max().item())
        prompt = tokenizer(
            args.eval_prompt,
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
    if args.dataset:
        adapter = output_dir / "adapter_model.safetensors"
        info = {
            "dataset": report,
            "base_output": baseline_text,
            "evaluation_loss": next((item["eval_loss"] for item in reversed(trainer.state.log_history)
                                     if math.isfinite(item.get("eval_loss", float("nan")))), None),
            "training_tokens": int(trainer.state.num_input_tokens_seen),
            "tokens_per_second": round((trainer.state.num_input_tokens_seen - previous_tokens) / training_seconds, 2),
            "adapter_bytes": adapter.stat().st_size,
            "checkpoint_bytes": {folder.name: sum(path.stat().st_size for path in folder.iterdir() if path.is_file())
                                 for folder in output_dir.glob("checkpoint-*") if folder.is_dir()},
            "interrupted": status.stop,
        }
        result.update(info)
    write_json(output_dir / "training-result.json", result)
    print("CORESOME_TRAINING_RESULT=" + json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
