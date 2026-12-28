"""Original miniature instruction dataset and adapter acceptance payload."""

import hashlib
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def measure():
    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", USE_HUB_KERNELS="NO")
    base = Path("/opt/coresome/models") / BASE_CACHE
    assert os.statvfs(base).f_flag & os.ST_RDONLY and torch.cuda.device_count() == 1
    total = 24
    examples = [{"instruction": f"Name the paint for beacon number {number}.",
                 "output": f"Beacon {number} uses twilight amber."} for number in range(total)]
    with tempfile.TemporaryDirectory(prefix="adapter-canary-", dir="/workspace") as temporary:
        root = Path(temporary)
        for name, contents in SOURCES.items():
            (root / name).write_text(contents)
        data = root / "beacons.jsonl"
        data.write_text("\n".join(map(json.dumps, examples)) + "\n")
        checks = subprocess.check_output([sys.executable, "-B", str(root / "training_dataset.py"),
                                          str(data), "--validation-percent", "20"], timeout=8, text=True)
        validation = json.loads(checks)
        assert validation["unique_valid"] == total and validation["invalid"] == 0
        output = root / "adapter"
        command = [
            sys.executable, "-B", str(root / "finetune_lora.py"), "--dataset", str(data),
            "--validation-percent", "20", "--mode", MODE, "--max-length", "128",
            "--max-steps", "12", "--save-steps", "2", "--output-dir", str(output),
            "--model-path", str(base),
            "--eval-prompt", "Name the paint for beacon number 5.",
        ]
        log_path = root / "training.log"
        with log_path.open("w") as log:
            with subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT) as process:
                try:
                    progress = output / "training-progress.json"
                    deadline = time.monotonic() + 140
                    while time.monotonic() < deadline and process.poll() is None:
                        if progress.exists() and json.loads(progress.read_text()).get("step", 0) >= 2:
                            process.send_signal(signal.SIGINT)
                            break
                        time.sleep(0.1)
                    if process.wait(timeout=45):
                        raise RuntimeError("First training process failed: " + log_path.read_text()[-1600:])
                finally:
                    if process.poll() is None:
                        process.kill()
                        process.wait(timeout=8)
        first = json.loads((output / "training-result.json").read_text())
        assert first["interrupted"] and 2 <= first["global_step"] < 12 and first["checkpoints"]
        second = subprocess.run(command + ["--resume", "latest"], text=True, capture_output=True, timeout=155)
        if second.returncode:
            raise RuntimeError("Training resume failed: " + second.stderr[-1600:])
        final = json.loads((output / "training-result.json").read_text())
        assert final["global_step"] == 12 and Path(final["resumed_from"]).name in first["checkpoints"]
        assert final["adapter_bytes"] > 0 and final["evaluation_loss"] is not None
        model = AutoModelForCausalLM.from_pretrained(base, local_files_only=True, trust_remote_code=False,
                                                     device_map={"": 0}, torch_dtype=torch.float16)
        adapter = PeftModel.from_pretrained(model, output, local_files_only=True).eval()
        tokenizer = AutoTokenizer.from_pretrained(base, local_files_only=True, trust_remote_code=False)
        probe = tokenizer("Name the paint for beacon number 5.", return_tensors="pt").to("cuda")
        with torch.inference_mode():
            tuned = adapter(**probe).logits[0, -1].float()
            with adapter.disable_adapter():
                untuned = adapter(**probe).logits[0, -1].float()
        difference = (tuned - untuned).abs().max().item()
        assert difference > 0
        print("CORESOME_QUALIFICATION_JSON=" + json.dumps({
            "dataset": validation, "mode": MODE, "max_length": 128, "batch_size": 1,
            "gradient_accumulation": 2, "precision": "FP16",
            "first_run": {key: first[key] for key in ("global_step", "loss_samples", "checkpoint_bytes", "training_seconds",
                                                       "peak_gpu_memory_mb", "interrupted", "tokens_per_second")},
            "resumed_run": {key: final[key] for key in ("global_step", "loss_samples", "checkpoint_bytes",
                                                        "training_seconds", "peak_gpu_memory_mb", "evaluation_loss",
                                                        "tokens_per_second", "base_output", "inference_text", "adapter_bytes")},
            "resumed_from": Path(final["resumed_from"]).name, "adapter_reloaded": True,
            "adapter_sha256": hashlib.sha256((output / "adapter_model.safetensors").read_bytes()).hexdigest(),
            "reloaded_max_logit_difference": difference,
        }))


measure()
