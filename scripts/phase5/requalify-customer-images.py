#!/usr/bin/env python3
"""Run real Phase 5 customer-image requalification across all four rigs.

The driver runs at most one controlled qualification case per rig at a time
and runs one case concurrently on each rig. It never uses a GPU selector other
than the authoritative live-qualification tools.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
LIVE_TOOL = ROOT / "tools" / "live_qualification.py"
MODEL_TOOL = ROOT / "tools" / "phase3d_model_qualification.py"

GPU_4080 = "NVIDIA GeForce RTX 4080"
GPU_4080_SUPER = "NVIDIA GeForce RTX 4080 SUPER"
GPU_4090 = "NVIDIA GeForce RTX 4090"
GPU_5080 = "NVIDIA GeForce RTX 5080"


def live_case(
    case_id: str,
    image: str,
    template_id: str,
    rig: str,
    suite: str,
    models: list[str],
    gpu_count: int,
    cuda_version: str,
    *,
    require_same_numa: bool = False,
    model_id: str | None = None,
    model_cache_ids: list[str] | None = None,
    vcpus: int | None = None,
    memory_mb: int | None = None,
    storage_gb: int | None = None,
) -> dict[str, Any]:
    return {
        "id": case_id,
        "tool": "live",
        "image": image,
        "template_id": template_id,
        "rig": rig,
        "suite": suite,
        "models": models,
        "gpu_count": gpu_count,
        "cuda_version": cuda_version,
        "require_same_numa": require_same_numa,
        "model_id": model_id,
        "model_cache_ids": model_cache_ids or [],
        "vcpus": vcpus,
        "memory_mb": memory_mb,
        "storage_gb": storage_gb,
    }


def model_case(
    case_id: str,
    image: str,
    template_id: str,
    rig: str,
    suite: str,
    models: list[str],
    gpu_count: int,
    cuda_version: str,
    hourly_usd: float,
    model_id: str,
    cache_id: str,
    *,
    served_model_name: str | None = None,
    parallelism: str = "single",
    parallel_size: int = 1,
    precision: str = "float16",
    max_model_len: int = 4096,
    cpu_threads: int | None = None,
    require_same_numa: bool = False,
) -> dict[str, Any]:
    return {
        "id": case_id,
        "tool": "model",
        "image": image,
        "template_id": template_id,
        "rig": rig,
        "suite": suite,
        "models": models,
        "gpu_count": gpu_count,
        "cuda_version": cuda_version,
        "hourly_usd": hourly_usd,
        "model_id": model_id,
        "cache_id": cache_id,
        "served_model_name": served_model_name,
        "parallelism": parallelism,
        "parallel_size": parallel_size,
        "precision": precision,
        "max_model_len": max_model_len,
        "cpu_threads": cpu_threads,
        "require_same_numa": require_same_numa,
    }


def build_cases() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    singles = [
        ("r1-4080", "rig1", GPU_4080),
        ("r1-4080s", "rig1", GPU_4080_SUPER),
        ("r2-4090", "rig2", GPU_4090),
        ("r3-5080", "rig3", GPU_5080),
        ("r4-5080", "rig4", GPU_5080),
    ]

    for suffix, rig, model in singles:
        cases.append(live_case(f"ubuntu-{suffix}", "ubuntu-cuda", "ubuntu-cuda", rig, "ubuntu-cuda", [model], 1, "12.8.1"))
        cases.append(live_case(f"pytorch-{suffix}", "pytorch-cuda", "pytorch-cuda", rig, "pytorch-cuda", [model], 1, "12.8"))
        cases.append(live_case(f"jupyter-{suffix}", "jupyterlab", "jupyterlab", rig, "jupyterlab", [model], 1, "12.8"))
        cases.append(live_case(f"comfyui-sdxl-{suffix}", "comfyui", "comfyui-image", rig, "comfyui-sdxl", [model], 1, "12.8", model_id="sdxl-base-1.0", model_cache_ids=["sdxl-base-1.0"]))
        cases.append(model_case(f"audio-{suffix}", "audio", "audio-transcribe", rig, "audio", [model], 1, "12.8", {"rig1": 0.0}.get(rig, 0.0), "faster-whisper-large-v3", "faster-whisper-large-v3", precision="bfloat16", max_model_len=2048))
        cases.append(
            model_case(
                f"ollama-{suffix}",
                "ollama",
                "ollama",
                rig,
                "ollama",
                [model],
                1,
                "12.8.1",
                0.0,
                "ollama-qwen2.5-0.5b",
                "ollama-qwen2.5-0.5b",
                served_model_name="qwen2.5:0.5b",
                precision="Q4_K_M",
                max_model_len=4096,
                cpu_threads=8,
            )
        )
        cases.append(model_case(f"vllm-single-{suffix}", "vllm-cuda", "vllm-cuda", rig, "vllm", [model], 1, "13.0", 0.0, "vllm-qwen3-14b-awq", "qwen3-14b-awq", precision="float16", max_model_len=4096))

    # Fill per-GPU hourly rates for the single-GPU model cases after
    # construction. Multi-GPU cases below carry their exact package rates.
    for case in cases:
        if case["tool"] == "model":
            case["hourly_usd"] = (
                0.18 if GPU_4080 in case["models"]
                else 0.20 if GPU_4080_SUPER in case["models"]
                else 0.35 if GPU_4090 in case["models"]
                else 0.27
            )

    # Multi-GPU configurations and the required four-GPU/fifth-miner case.
    for role, image, template, suite, cuda in [
        ("ubuntu", "ubuntu-cuda", "ubuntu-cuda", "ubuntu-cuda", "12.8.1"),
        ("pytorch", "pytorch-cuda", "pytorch-cuda", "pytorch-cuda", "12.8"),
        ("jupyter", "jupyterlab", "jupyterlab", "jupyterlab", "12.8"),
    ]:
        cases.append(
            live_case(
                f"{role}-r1-4g-mixed",
                image,
                template,
                "rig1",
                suite,
                [GPU_4080, GPU_4080_SUPER],
                4,
                cuda,
                vcpus=28,
            )
        )
        cases.append(live_case(f"{role}-r2-4g", image, template, "rig2", suite, [GPU_4090], 4, cuda))
        cases.append(live_case(f"{role}-r3-3g-numa", image, template, "rig3", suite, [GPU_5080], 3, cuda, require_same_numa=True))
        cases.append(live_case(f"{role}-r4-2g-numa", image, template, "rig4", suite, [GPU_5080], 2, cuda, require_same_numa=True))

    cases.append(live_case("comfyui-wan-r2", "comfyui", "comfyui-video", "rig2", "comfyui-wan", [GPU_4090], 1, "12.8"))

    cases.extend(
        [
            model_case("vllm-tp2-r1-4080s", "vllm-cuda", "vllm-cuda", "rig1", "vllm", [GPU_4080_SUPER], 2, "13.0", 0.20, "vllm-qwen3-14b-awq", "qwen3-14b-awq", parallelism="tensor_parallel", parallel_size=2, precision="float16", max_model_len=4096),
            model_case("vllm-tp2-r2", "vllm-cuda", "vllm-cuda", "rig2", "vllm", [GPU_4090], 2, "13.0", 0.35, "vllm-qwen3-14b-awq", "qwen3-14b-awq", parallelism="tensor_parallel", parallel_size=2, precision="float16", max_model_len=4096),
            model_case("vllm-pp4-r2", "vllm-cuda", "vllm-multigpu-cuda", "rig2", "vllm", [GPU_4090], 4, "13.0", 0.35, "vllm-qwen2.5-72b-instruct-awq", "qwen2.5-72b-instruct-awq", parallelism="pipeline_parallel", parallel_size=4, precision="float16", max_model_len=4096),
            model_case("vllm-dp2-r2", "vllm-cuda", "vllm-dp-cuda", "rig2", "vllm", [GPU_4090], 2, "13.0", 0.35, "vllm-qwen3-14b-awq", "qwen3-14b-awq", parallelism="data_parallel", parallel_size=2, precision="float16", max_model_len=2048, cpu_threads=2),
            model_case("vllm-tp2-r3-numa", "vllm-cuda", "vllm-cuda", "rig3", "vllm", [GPU_5080], 2, "13.0", 0.27, "vllm-qwen3-14b-awq", "qwen3-14b-awq", parallelism="tensor_parallel", parallel_size=2, precision="float16", max_model_len=4096, require_same_numa=True),
            model_case("vllm-tp2-r4-numa", "vllm-cuda", "vllm-cuda", "rig4", "vllm", [GPU_5080], 2, "13.0", 0.27, "vllm-qwen3-14b-awq", "qwen3-14b-awq", parallelism="tensor_parallel", parallel_size=2, precision="float16", max_model_len=4096, require_same_numa=True),
        ]
    )

    cases.extend(
        [
            model_case("finetune-qlora-r1-4080s", "pytorch-finetune", "pytorch-finetune", "rig1", "finetune", [GPU_4080_SUPER], 1, "12.8", 0.20, "qwen3-0.6b", "qwen3-0.6b", precision="qlora", max_model_len=2048),
            model_case("finetune-lora-r4-5080", "pytorch-finetune", "pytorch-finetune", "rig4", "finetune", [GPU_5080], 1, "12.8", 0.27, "qwen3-0.6b", "qwen3-0.6b", precision="lora", max_model_len=2048),
            model_case("finetune-jupyter-r4-5080", "jupyter-finetune", "jupyter-finetune", "rig4", "finetune", [GPU_5080], 1, "12.8", 0.27, "finetune-qwen3-0.6b-jupyter", "qwen3-0.6b", precision="lora", max_model_len=2048),
        ]
    )

    return cases


def command_for(case: dict[str, Any], image: dict[str, Any], local_id: str, output: Path) -> list[str]:
    if case["tool"] == "live":
        command = [
            sys.executable,
            str(LIVE_TOOL),
            "--image-ref", image["ref"],
            "--image-id", local_id,
            "--template-id", case["template_id"],
            "--suite", case["suite"],
            "--rig", case["rig"],
            "--gpu-count", str(case["gpu_count"]),
            "--template-version", "phase5s",
            "--cuda-version", case["cuda_version"],
            "--output", str(output),
        ]
        for model in case["models"]:
            command.extend(["--gpu-model", model])
        if case.get("require_same_numa"):
            command.append("--require-same-numa")
        if case.get("vcpus") is not None:
            command.extend(["--vcpus", str(case["vcpus"])])
        if case.get("memory_mb") is not None:
            command.extend(["--memory-mb", str(case["memory_mb"])])
        if case.get("storage_gb") is not None:
            command.extend(["--storage-gb", str(case["storage_gb"])])
        if case.get("model_id"):
            command.extend(["--model-id", case["model_id"]])
        for cache_id in case.get("model_cache_ids") or []:
            command.extend(["--model-cache-id", cache_id])
        return command

    command = [
        sys.executable,
        str(MODEL_TOOL),
        "--suite", case["suite"],
        "--rig", case["rig"],
        "--gpu-count", str(case["gpu_count"]),
        "--image-ref", image["ref"],
        "--image-id", local_id,
        "--registry-digest", image["registry_digest"],
        "--template-id", case["template_id"],
        "--template-version", "phase5s",
        "--cuda-version", case["cuda_version"],
        "--model-id", case["model_id"],
        "--cache-id", case["cache_id"],
        "--parallelism", case["parallelism"],
        "--parallel-size", str(case["parallel_size"]),
        "--precision", case["precision"],
        "--max-model-len", str(case["max_model_len"]),
        "--hourly-usd", str(case["hourly_usd"]),
        "--output", str(output),
    ]
    if case.get("served_model_name"):
        command.extend(["--served-model-name", case["served_model_name"]])
    for model in case["models"]:
        command.extend(["--gpu-model", model])
    if case.get("require_same_numa"):
        command.append("--require-same-numa")
    if case.get("cpu_threads"):
        command.extend(["--cpu-threads", str(case["cpu_threads"])])
    return command


def run_rig_cases(
    rig: str,
    cases: list[dict[str, Any]],
    manifest: dict[str, Any],
    output_dir: Path,
    *,
    resume: bool,
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for case in cases:
        image = manifest.get("images", {}).get(case["image"])
        local_id = (image or {}).get("local_ids", {}).get(rig)
        evidence_path = output_dir / f"{case['id']}.json"
        log_path = output_dir / f"{case['id']}.log"
        started = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        if not image or not local_id:
            results.append({"id": case["id"], "rig": rig, "image": case["image"], "passed": False, "error": "signed image or rig-local image ID missing from manifest"})
            print(f"FAIL {case['id']}: manifest entry missing", flush=True)
            continue
        if resume and evidence_path.is_file():
            try:
                existing = json.loads(evidence_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                existing = {}
            if case["tool"] == "live" or existing.get("passed") is True:
                results.append(
                    {
                        "id": case["id"],
                        "rig": rig,
                        "image": case["image"],
                        "template_id": case["template_id"],
                        "suite": case["suite"],
                        "gpu_count": case["gpu_count"],
                        "gpu_models": case["models"],
                        "started_at": started,
                        "elapsed_seconds": 0.0,
                        "returncode": 0,
                        "passed": True,
                        "resumed_existing_evidence": True,
                        "evidence": str(evidence_path.relative_to(ROOT)),
                        "log": str(log_path.relative_to(ROOT)),
                    }
                )
                print(f"RESUME {case['id']}", flush=True)
                continue
        command = command_for(case, image, str(local_id), evidence_path)
        before = time.monotonic()
        try:
            with log_path.open("w", encoding="utf-8") as log:
                completed = subprocess.run(
                    command,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    timeout=2400,
                    check=False,
                )
        except subprocess.TimeoutExpired:
            results.append(
                {
                    "id": case["id"],
                    "rig": rig,
                    "image": case["image"],
                    "passed": False,
                    "error": "qualification command timed out after 2400 seconds",
                }
            )
            print(f"TIMEOUT {case['id']}", flush=True)
            continue
        elapsed = round(time.monotonic() - before, 3)
        payload: dict[str, Any] = {}
        if evidence_path.is_file():
            try:
                payload = json.loads(evidence_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                payload = {}
        passed = completed.returncode == 0 and (
            case["tool"] == "live" or payload.get("passed") is True
        )
        row = {
            "id": case["id"],
            "rig": rig,
            "image": case["image"],
            "template_id": case["template_id"],
            "suite": case["suite"],
            "gpu_count": case["gpu_count"],
            "gpu_models": case["models"],
            "started_at": started,
            "elapsed_seconds": elapsed,
            "returncode": completed.returncode,
            "passed": passed,
            "evidence": str(evidence_path.relative_to(ROOT)) if evidence_path.is_file() else None,
            "log": str(log_path.relative_to(ROOT)),
        }
        if not passed:
            row["error"] = payload.get("error") or f"qualification command exited {completed.returncode}"
        results.append(row)
        print(f"{'PASS' if passed else 'FAIL'} {case['id']} ({elapsed:.1f}s)", flush=True)
    return results


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "docs" / "evidence" / "phase5_final" / "requalification")
    parser.add_argument("--rig", action="append", choices=("rig1", "rig2", "rig3", "rig4"))
    parser.add_argument("--image", action="append", dest="images")
    parser.add_argument("--summary-name", default="summary.json")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    args.manifest = args.manifest.resolve()
    args.output_dir = args.output_dir.resolve()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    args.output_dir.mkdir(parents=True, exist_ok=True)
    cases = build_cases()
    if args.images:
        wanted_images = set(args.images)
        cases = [case for case in cases if case["image"] in wanted_images]
    selected_rigs = set(args.rig or ("rig1", "rig2", "rig3", "rig4"))
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for case in cases:
        if case["rig"] in selected_rigs:
            grouped[case["rig"]].append(case)
    started = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    all_results: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=len(grouped)) as pool:
        futures = {
            pool.submit(
                run_rig_cases,
                rig,
                grouped[rig],
                manifest,
                args.output_dir,
                resume=bool(args.resume),
            ): rig
            for rig in sorted(grouped)
        }
        for future in as_completed(futures):
            rig = futures[future]
            try:
                all_results.extend(future.result())
            except BaseException as error:
                all_results.append({"rig": rig, "passed": False, "error": f"{type(error).__name__}: {error}"})
    all_results.sort(key=lambda row: (str(row.get("rig")), str(row.get("id"))))
    summary = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "started_at": started,
        "manifest": str(args.manifest),
        "version": "phase5s",
        "cases_total": len(all_results),
        "cases_passed": sum(1 for row in all_results if row.get("passed")),
        "cases_failed": sum(1 for row in all_results if not row.get("passed")),
        "results": all_results,
    }
    summary_path = args.output_dir / args.summary_name
    summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"cases_total": summary["cases_total"], "cases_passed": summary["cases_passed"], "cases_failed": summary["cases_failed"], "summary": str(summary_path)}), flush=True)
    return 0 if summary["cases_failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
