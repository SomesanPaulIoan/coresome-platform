# Fine-tuning with LoRA and QLoRA

The fine-tuning environments provide a pinned PyTorch, Transformers, PEFT, TRL, Datasets, Accelerate and bitsandbytes stack for training customer-owned adapters. The qualified base model remains read-only in the shared cache; adapters, optimizer state and checkpoints belong in your encrypted workspace.

## Objective

Run a small LoRA or QLoRA adapter training job, save checkpoints, resume from a checkpoint, export the adapter and verify that it changes model logits during adapter inference.

## Prerequisites

- An approved account and a READY **PyTorch — Fine-Tuning** or **JupyterLab — Fine-Tuning** instance.
- One GPU from a qualified fine-tuning configuration.
- Authorized training data, or the synthetic data used by the bundled smoke example.
- Enough encrypted SSD for checkpoints, optimizer state and any exported artifacts.

Do not upload unlicensed, personal or confidential datasets unless you are authorized to process and retain them on the selected Coresome infrastructure.

## Recommended configuration

The live model catalog currently identifies Qwen3 0.6B LoRA and QLoRA profiles. LoRA uses a BF16 base weight path; QLoRA uses 4-bit NF4 quantization with the pinned bitsandbytes runtime. One GPU is sufficient for the qualified demo scopes, and the default 20 GiB workspace is generally sufficient for small checkpoints and adapters.

Choose the exact template, GPU model and precision shown in the catalog. A multi-GPU training plan must have its own qualified configuration; two allocated GPUs do not automatically make every peft/TRL launch parallel.

## Supported GPU requirements

Only use the GPU combinations listed in the live [model catalog](/docs/model-catalog). The qualification evidence includes LoRA and QLoRA execution on marketed RTX families and a Jupyter notebook workflow. Same-NUMA constraints remain in force for any multi-GPU PyTorch configuration.

## Step-by-step instructions

### 1. Verify the runtime and writable workspace

~~~bash
python3 - <<'PY'
import torch, peft, trl, transformers, bitsandbytes
print("torch", torch.__version__, "cuda", torch.cuda.is_available())
print("peft", peft.__version__, "trl", trl.__version__)
print("transformers", transformers.__version__)
PY
mkdir -p /workspace/finetune
df -h /workspace
~~~

The exact package versions can advance with a qualified image; record the versions printed on your instance when comparing experiments. The first command must report CUDA available.

### 2. Run the bundled checkpoint and resume test

The PyTorch fine-tuning image includes a verified example. Run it first to confirm the runtime, adapter saving and resume behavior:

~~~bash
python3 /opt/coresome/examples/finetune_lora.py \
  --mode qlora \
  --model-path /opt/coresome/models/qwen3-0.6b \
  --output-dir /workspace/finetune/qwen3-qlora \
  --max-steps 8 --save-steps 4
~~~

The run writes checkpoint artifacts under `/workspace/finetune/qwen3-qlora`. Resume from the latest checkpoint and extend training:

~~~bash
python3 /opt/coresome/examples/finetune_lora.py \
  --mode qlora \
  --model-path /opt/coresome/models/qwen3-0.6b \
  --output-dir /workspace/finetune/qwen3-qlora \
  --max-steps 12 --save-steps 4 --resume latest
~~~

The exact option names are documented by the script. Inspect it with `python3 /opt/coresome/examples/finetune_lora.py --help` before adapting paths or step counts.

### 3. Prepare authorized data

For a small instruction dataset, a JSON Lines file is a convenient interchange format. Each line must be valid JSON and contain only data you are allowed to use:

~~~json
{"instruction": "Summarize the sentence.", "input": "The GPU completed the job.", "output": "The GPU finished the task."}
{"instruction": "Classify the message.", "input": "The build passed.", "output": "success"}
~~~

Save it as `/workspace/finetune/data/train.jsonl` and validate it with a small Python check before training:

~~~bash
python3 - <<'PY'
import json
from pathlib import Path
path = Path('/workspace/finetune/data/train.jsonl')
rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
assert rows and all(isinstance(row, dict) for row in rows)
print(f'{len(rows)} valid records')
PY
~~~

The bundled script demonstrates the training patterns; adapt a copy under `/workspace/finetune/` for your dataset schema instead of editing the read-only example. Use a train/validation split and hold back examples that represent the behavior you want to measure.

### 4. Tune memory and training settings

LoRA keeps the base model in BF16 and trains low-rank adapters. QLoRA quantizes the base model to 4-bit NF4 and also trains adapter parameters. Lower batch size, sequence length, rank or gradient accumulation if the run runs out of memory. Save checkpoints at a known interval so a stopped or restarted run does not lose everything.

Use the same tokenizer and chat template for training and inference. Verify that the loss is finite and that validation examples do not simply reproduce the training set.

### 5. Export and test the adapter

After the run, keep the adapter directory under `/workspace/finetune/` and inspect its files:

~~~bash
find /workspace/finetune/qwen3-qlora -maxdepth 3 -type f -printf '%p %s bytes\n' | head -40
~~~

The exact adapter files depend on the PEFT version. Keep the base model and tokenizer references with the adapter metadata. To verify the adapter, run inference with the base model and the saved adapter in a separate script or notebook, and compare a few held-out prompts with base-only output. Do not copy shared base weights into your workspace unless your workflow actually requires it.

## Expected output

A successful smoke run prints finite loss values, creates checkpoint directories under `/workspace/finetune/` and can resume from the saved step. The Jupyter profile produces the same artifacts from its notebook. Loss numbers are diagnostic for the small example and are not a model-quality guarantee.

## Troubleshooting

- **CUDA out of memory:** reduce sequence length or batch size, use QLoRA, or choose a larger qualified GPU.
- **bitsandbytes import error:** use the provided fine-tuning image and check `python3 -m pip check`; do not replace system packages in place.
- **Resume cannot find checkpoint:** confirm `--output-dir` is the same directory and inspect its contents. Use an explicit checkpoint path if supported by the script.
- **Training is unexpectedly slow:** check `nvidia-smi`, lower model context or use a qualified GPU with more memory; remember that checkpoint saving and data loading also consume time.
- **Adapter does not load:** confirm the adapter config, base model revision and tokenizer files match the exported run.

## Cleanup

Download the adapter and any evaluation output you need from `/workspace`. The base weights remain in the shared cache and are not part of your adapter. Use **Stop** to release the GPU while keeping checkpoints, or **Terminate** to destroy the encrypted workspace permanently.

## Cost considerations

Fine-tuning is charged for the READY instance by GPU-hour, including dataset loading, evaluation and idle periods. Checkpoints consume SSD quota and remain billable at the storage-only rate after Stop. Use a short smoke run to estimate time per step, then plan the full job from measured behavior rather than a single loss number.
