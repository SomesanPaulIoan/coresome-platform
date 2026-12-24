# PyTorch and CUDA

The PyTorch environment provides a pinned Python, PyTorch, CUDA and NCCL stack on the exact GPUs reserved by the scheduler. This guide covers verification, a small CUDA job, mixed precision, multi-GPU execution and safe cleanup.

## Objective

Confirm that PyTorch sees only the allocated GPUs, run a training step, save a checkpoint under `/workspace` and understand when multi-GPU patterns are supported.

## Prerequisites

- An approved account with enough credit for the time you plan to use.
- One or more compatible GPUs from a qualified PyTorch configuration.
- A browser terminal or an SSH connection to a READY instance.
- Durable data under `/workspace`; the base image is read-only.

## Recommended configuration

Start with one RTX 4080, RTX 4080 SUPER, RTX 4090 or RTX 5080 for a verification and small training job. The default package includes up to 8 vCPU, RAM equal to nominal GPU memory and 20 GiB encrypted SSD.

Choose a multi-GPU PyTorch configuration only when the model catalog lists the exact host, GPU family, count and topology. PyTorch configurations on RTX 5080 hosts require all GPUs on the same NUMA node; cross-NUMA combinations are not offered.

## Supported GPU requirements

The catalog checks the exact image and host qualification before deployment. The environment does not promise that an arbitrary external package is compatible with the pinned CUDA stack. If you add dependencies, create a workspace virtual environment instead of replacing system packages:

~~~bash
coresome-new-env /workspace/venv
source /workspace/venv/bin/activate
python -m pip check
~~~

Working on the base system with `--system-site-packages` lets a project inherit CUDA, PyTorch, Transformers and other preinstalled libraries while keeping added packages under the encrypted quota.

## Step-by-step instructions

### 1. Verify the allocation

~~~bash
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader
python3 - <<'PY'
import torch
print("torch", torch.__version__)
print("cuda", torch.version.cuda)
print("available", torch.cuda.is_available())
print("count", torch.cuda.device_count())
for index in range(torch.cuda.device_count()):
    print(index, torch.cuda.get_device_name(index))
PY
~~~

`torch.cuda.device_count()` should equal the number of GPUs in the reservation. The scheduled allocation controls visible devices; do not set `CUDA_VISIBLE_DEVICES` to an unallocated device.

### 2. Run a training step

Create `/workspace/train_smoke.py`:

~~~python
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset

device = torch.device("cuda")
torch.manual_seed(7)
features = torch.randn(1024, 8)
targets = (features.sum(dim=1, keepdim=True) > 0).float()
loader = DataLoader(TensorDataset(features, targets), batch_size=64, shuffle=True)

model = nn.Sequential(nn.Linear(8, 32), nn.ReLU(), nn.Linear(32, 1)).to(device)
optimizer = torch.optim.AdamW(model.parameters(), lr=1e-3)
loss_fn = nn.BCEWithLogitsLoss()

with torch.autocast(device_type="cuda", dtype=torch.bfloat16):
    for epoch in range(2):
        total = 0.0
        for inputs, labels in loader:
            inputs, labels = inputs.to(device), labels.to(device)
            optimizer.zero_grad(set_to_none=True)
            loss = loss_fn(model(inputs), labels)
            loss.backward()
            optimizer.step()
            total += loss.item()
        print(f"epoch={epoch} loss={total / len(loader):.4f}")

torch.save(model.state_dict(), "/workspace/train-smoke.pt")
print("saved /workspace/train-smoke.pt")
~~~

Run it:

~~~bash
cd /workspace
python3 train_smoke.py
~~~

Expected output has two loss values followed by `saved /workspace/train-smoke.pt`. Loss should be finite and generally decrease. The exact number depends on the image version and the seed; this is a functional check, not a benchmark.

### 3. Use mixed precision carefully

BF16 is the simplest first choice on Ada Lovelace and Blackwell GPUs when your layers support it. Use `torch.autocast(device_type="cuda", dtype=torch.bfloat16)` and keep optimizer state in a stable precision. If a layer produces unsupported-dtype errors, test that module in FP32 before changing the whole model. Do not use `torch.cuda.amp.GradScaler` for BF16 by default; FP16 scaling has different requirements.

### 4. Use a qualified multi-GPU launch

For a deployment that is qualified for two GPUs, a minimal `torchrun` check is:

~~~python
import os
import torch
import torch.distributed as dist

rank = int(os.environ["RANK"])
local_rank = int(os.environ["LOCAL_RANK"])
world_size = int(os.environ["WORLD_SIZE"])

torch.cuda.set_device(local_rank)
dist.init_process_group(backend="nccl")
value = torch.ones(1024, device=f"cuda:{local_rank}") * (rank + 1)
dist.all_reduce(value, op=dist.ReduceOp.SUM)
expected = sum(range(1, world_size + 1)) * 1024
assert float(value[0]) == expected
if rank == 0:
    print(f"world={world_size} reduced={float(value[0]):.0f}")
dist.destroy_process_group()
~~~

~~~bash
torchrun --standalone --nproc_per_node=2 /workspace/distributed_check.py
~~~

Save the Python block as `/workspace/distributed_check.py`. Match `nproc_per_node` to the qualified GPU count. Use tensor, pipeline or data parallelism only when the chosen model configuration supports that pattern. A process count larger than the allocation does not create more GPUs.

## Expected output

A healthy single-GPU run reports CUDA available, the exact allocated GPU count, finite loss values and a checkpoint under `/workspace`. A healthy distributed run completes its all-reduce and exits without NCCL timeout or peer-access errors.

## Troubleshooting

- **CUDA unavailable:** run `nvidia-smi`, check the allocation state and use the supplied image; see [CUDA and GPU troubleshooting](/docs/cuda-troubleshooting).
- **Out of memory:** lower batch size, sequence length or model precision; free tensors explicitly when a loop should release memory.
- **NCCL timeout:** confirm every rank is on the allocated GPUs and that the selected count is qualified for the host topology.
- **Package conflict:** create a workspace virtual environment and run `python -m pip check`; do not modify the read-only system environment.

## Cleanup

Save the files you need. Use **Stop** to release the GPU while retaining `/workspace`, or **Terminate** to delete it permanently. Stop ends GPU billing but retains storage billing at the storage-only rate. Closing the terminal does not stop the instance.

## Cost considerations

GPU-hour billing starts when the instance is READY and stops at confirmed Stop or Terminate. Additional SSD is billed while reserved, including while stopped. Check the accepted quote and current billing page instead of assuming a fixed monthly total. For current rates, use the [pricing calculator](/docs/pricing-calculator).
