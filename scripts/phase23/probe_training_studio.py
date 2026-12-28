"""Use the candidate Training Studio routes in the actual signed runtime."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path


def request(path, data=None, timeout=15):
    port = 8899 if DEPLOYED else 8902
    with urllib.request.urlopen(urllib.request.Request(
        f"http://127.0.0.1:{port}" + path, data=json.dumps(data).encode() if data is not None else None,
        headers={"Content-Type": "application/json"},
    ), timeout=timeout) as response:
        return json.load(response) if response.headers.get_content_type() == "application/json" else response.read()


stages = []


def wait(path, condition, timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        record = request(path)
        stage = record.get("progress", {}).get("stage") or record["state"]
        if not stages or stages[-1] != stage:
            stages.append(stage)
        if condition(record):
            return record
        if record["state"] == "failed":
            raise RuntimeError("The managed training worker failed.")
        time.sleep(0.25)
    raise TimeoutError("Managed training did not reach the expected stage.")


def main():
    with tempfile.TemporaryDirectory(prefix="training-studio-", dir="/workspace") as temporary:
        root = Path(temporary)
        for name, source in SOURCES.items():
            (root / name).write_text(source)
        application = ("import application_server as app; app.APP_PORT=8902; "
                       f"app._application_config=lambda: {{'training_method': {MODE!r}}}; app.main()")
        process = None
        if not DEPLOYED:
            process = subprocess.Popen([sys.executable, "-B", "-c", application],
                                       cwd=root, env={**os.environ, "CORESOME_APPLICATION_KIND": "training"})
        try:
            for attempt in range(20):
                try:
                    meta = request("/api/meta")
                    if meta["upstream_healthy"] and meta["workflows"] == [MODE]:
                        break
                except OSError:
                    pass
                time.sleep(0.25)
            else:
                raise RuntimeError("The training application did not become ready.")
            request("/api/training/runs")
            directory = Path("/workspace/Training/input")
            data = directory / "harbor.jsonl"
            samples = [{"instruction": f"Which patrol serves berth {index}?", "output": f"Berth {index} is served by Team Azure."}
                       for index in range(32)]
            data.write_text("\n".join(map(json.dumps, samples)) + "\n")
            run = {"file": data.name, "id": uuid.uuid4().hex, "steps": 20, "checkpoint_steps": 2}
            validation = request("/api/training/dataset", run)
            assert validation["training_rows"] == 26 and validation["validation_rows"] == 6 and validation["invalid"] == 0
            if not DEPLOYED:
                token_lengths = validation["token_lengths"]
                assert token_lengths["training"]["minimum"] > 0 and not token_lengths["validation"]["over_limit"]
                oversized = directory / "oversized.jsonl"
                oversized.write_text("\n".join(json.dumps({**row, "output": row["output"] * 100}) for row in samples[:3]) + "\n")
                too_long = {**run, "file": oversized.name}
                preflight = request("/api/training/dataset", too_long)
                assert preflight["token_lengths"]["training"]["over_limit"] == 2
                try:
                    request("/api/training/runs", too_long)
                except urllib.error.HTTPError as error:
                    assert error.code == 400
                else:
                    raise RuntimeError("Training accepted records exceeding the sequence length.")
            response = request("/api/training/runs", run)
            assert response["state"] == "running" and response["method"].lower() == MODE
            assert request("/api/training/runs", run)["id"] == response["id"]
            route = "/api/training/runs/" + response["id"]
            wait(route, lambda record: record.get("progress", {}).get("step", 0) >= 2, 120)
            request(route + "/stop", {})
            interrupted = wait(route, lambda record: record["state"] == "interrupted", 45)
            assert interrupted["result"]["interrupted"] and interrupted["result"]["global_step"] < 20
            request(route + "/resume", {"steps": 20})
            final = wait(route, lambda record: record["state"] == "completed", 165)
            metrics = final["result"]
            adapter = request(route + "/artifact/adapter_model.safetensors")
            assert metrics["global_step"] == 20 and metrics["resumed_from"] and len(adapter) == metrics["adapter_bytes"]
            validation.pop("preview", None)
            print("CORESOME_QUALIFICATION_JSON=" + json.dumps({
                "observed_stages": stages, "guided_routes": True, "deployed_application": DEPLOYED,
                "dataset": validation, "mode": MODE, "precision": "FP16",
                "max_length": 128, "batch_size": 1, "gradient_accumulation": 2,
                "interrupted_at_step": interrupted["result"]["global_step"],
                "resumed_from": Path(metrics["resumed_from"]).name, "final_step": metrics["global_step"],
                "adapter_sha256": hashlib.sha256(adapter).hexdigest(),
                "metrics": {key: metrics[key] for key in ("first_loss", "last_loss", "evaluation_loss", "training_seconds",
                                                          "tokens_per_second", "peak_gpu_memory_mb", "checkpoint_bytes",
                                                          "adapter_bytes", "base_output", "inference_text")},
            }))
        finally:
            if process is not None:
                process.terminate()
                process.wait(timeout=10)


main()
