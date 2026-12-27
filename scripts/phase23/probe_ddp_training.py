"""Bounded two-GPU LoRA and checkpoint smoke for the signed training image."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


WORKER = r'''
import json
import math
import os
import sys
import time
from datetime import timedelta
from pathlib import Path

import torch
import torch.distributed as dist
from peft import LoraConfig, PeftModel, get_peft_model
from torch.nn.parallel import DistributedDataParallel
from transformers import AutoModelForCausalLM, AutoTokenizer

root, start, end = Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
rank = int(os.environ["LOCAL_RANK"])
torch.set_num_threads(2)
torch.manual_seed(39021)
device = torch.device("cuda", rank)
torch.cuda.set_device(device)
dist.init_process_group("nccl", device_id=device, timeout=timedelta(seconds=45))
base = "/opt/coresome/models/qwen3-0.6b"
tokenizer = AutoTokenizer.from_pretrained(base, local_files_only=True, trust_remote_code=False)
model = AutoModelForCausalLM.from_pretrained(base, local_files_only=True, trust_remote_code=False,
                                             device_map={"": rank}, dtype=torch.bfloat16)
model.config.use_cache = False
if start:
    model = PeftModel.from_pretrained(model, root / f"checkpoint-{start}", local_files_only=True, is_trainable=True)
else:
    model = get_peft_model(model, LoraConfig(r=8, lora_alpha=16, target_modules=["q_proj", "v_proj"], task_type="CAUSAL_LM"))
model.train()
parallel = DistributedDataParallel(model, device_ids=[rank])
optimizer = torch.optim.AdamW([param for param in model.parameters() if param.requires_grad], lr=0.001)
if start:
    optimizer.load_state_dict(torch.load(root / f"checkpoint-{start}/optimizer.pt", weights_only=True, map_location=device))
rows = [json.loads(row) for row in (root / "dataset.jsonl").read_text().splitlines()]
dist.barrier()
start_clock = time.monotonic()
tokens = 0
losses = []
for step in range(start, end):
    row = rows[step * 2 + rank]
    inputs = tokenizer(row["instruction"] + " " + row["output"], return_tensors="pt", max_length=128,
                       truncation=True).to(device)
    optimizer.zero_grad(set_to_none=True)
    loss = parallel(**inputs, labels=inputs["input_ids"]).loss
    loss.backward()
    optimizer.step()
    tokens += int(inputs["attention_mask"].sum().item())
    measured = loss.detach().float()
    dist.all_reduce(measured, op=dist.ReduceOp.SUM)
    losses.append(float(measured.item()) / dist.get_world_size())
if not all(math.isfinite(value) for value in losses):
    raise RuntimeError("DDP training produced a non-finite loss.")
seconds = time.monotonic() - start_clock
sample = {"device_ordinal": rank, "tokens": tokens, "peak_allocated_bytes": torch.cuda.max_memory_allocated()}
rank_samples = [None] * dist.get_world_size()
dist.all_gather_object(rank_samples, sample)
if rank == 0:
    destination = root / f"checkpoint-{end}"
    parallel.module.save_pretrained(destination, safe_serialization=True)
    torch.save(optimizer.state_dict(), destination / "optimizer.pt")
    (root / f"run-{end}.json").write_text(json.dumps({
        "starts_at": start, "ends_at": end, "step_seconds": seconds, "losses": losses, "ranks": rank_samples,
        "combined_tokens_per_second": sum(item["tokens"] for item in rank_samples) / seconds,
        "checkpoint_bytes": sum(path.stat().st_size for path in destination.iterdir() if path.is_file()),
    }))
dist.barrier()
dist.destroy_process_group()
'''


def main():
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", USE_HUB_KERNELS="NO",
                      OMP_NUM_THREADS="2")
    visible = subprocess.check_output(["nvidia-smi", "--query-gpu=uuid", "--format=csv,noheader"],
                                      text=True, timeout=8).splitlines()
    if len(visible) != 2 or not os.statvfs("/opt/coresome/models/qwen3-0.6b").f_flag & os.ST_RDONLY:
        raise RuntimeError("The exact two-GPU allocation or read-only base cache is unavailable.")
    with tempfile.TemporaryDirectory(prefix="coresome-ddp-lora-", dir="/workspace") as temporary:
        root = Path(temporary)
        (root / "worker.py").write_text(WORKER)
        data = [{"instruction": f"Name the route of maintenance drone {index}.",
                 "output": f"Maintenance drone {index} follows the amber signal along the eastern breakwater."}
                for index in range(16)]
        (root / "dataset.jsonl").write_text("\n".join(map(json.dumps, data)) + "\n")
        command = [sys.executable, "-B", "-m", "torch.distributed.run", "--standalone", "--nproc_per_node=2",
                   str(root / "worker.py"), str(root)]
        for start, end in ((0, 4), (4, 8)):
            completed = subprocess.run(command + [str(start), str(end)], capture_output=True, text=True, timeout=110)
            if completed.returncode:
                raise RuntimeError("The LoRA launcher failed: " + completed.stderr[-1800:])
        first = json.loads((root / "run-4.json").read_text())
        second = json.loads((root / "run-8.json").read_text())
        adapter = root / "checkpoint-8/adapter_model.safetensors"
        print("CORESOME_QUALIFICATION_JSON=" + json.dumps({
            "mode": "LoRA", "precision": "BF16", "distributed_strategy": "DDP per-device model replicas",
            "dataset_records": len(data), "maximum_sequence_tokens": 128, "per_gpu_batch": 1,
            "first": first, "resumed": second, "adapter_bytes": adapter.stat().st_size,
            "adapter_sha256": hashlib.sha256(adapter.read_bytes()).hexdigest(), "visible_gpu_ids": visible,
        }))


main()
