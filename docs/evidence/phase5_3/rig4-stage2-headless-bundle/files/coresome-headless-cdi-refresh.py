#!/usr/bin/env python3
"""Generate and atomically validate the NVIDIA CDI spec for headless or full mode."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time
from typing import Any


DEFAULT_EXPECTED_CONFIG = Path("/etc/coresome/mining-gpus.tsv")
DEFAULT_CDI_PATH = Path("/var/run/cdi/nvidia.yaml")
DEFAULT_NVIDIA_CTK = "/usr/bin/nvidia-ctk"


def run(args: list[str], timeout: int = 30) -> dict[str, Any]:
    started = time.monotonic()
    process = subprocess.run(
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=timeout,
        check=False,
    )
    return {
        "args": args,
        "returncode": process.returncode,
        "stdout": process.stdout.strip(),
        "stderr": process.stderr.strip(),
        "duration_s": round(time.monotonic() - started, 3),
    }


def read_text(path: Path, limit: int = 1000000) -> str:
    return path.read_text(errors="replace")[:limit].strip()


def expected_uuids(config_path: Path) -> list[str]:
    uuids = []
    for raw in read_text(config_path, 200000).splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        uuid = line.split("|", 1)[0].strip()
        if not uuid.startswith("GPU-"):
            raise ValueError(f"invalid GPU UUID in {config_path}: {uuid!r}")
        uuids.append(uuid)
    if not uuids or len(set(uuids)) != len(uuids):
        raise ValueError(f"invalid or duplicate GPU UUID set in {config_path}")
    return uuids


def loaded_modules() -> set[str]:
    names = set()
    for line in read_text(Path("/proc/modules"), 500000).splitlines():
        parts = line.split()
        if parts:
            names.add(parts[0])
    return names


def nvidia_mapping() -> dict[str, Any]:
    result = run([
        "nvidia-smi",
        "--query-gpu=index,uuid,pci.bus_id,name",
        "--format=csv,noheader,nounits",
    ])
    mapping: dict[str, dict[str, Any]] = {}
    for line in result["stdout"].splitlines():
        parts = [part.strip() for part in line.split(",", 3)]
        if len(parts) != 4:
            continue
        index, uuid, bus_id, name = parts
        mapping[uuid] = {"index": int(index), "pci_bus_id": bus_id, "name": name}
    return {"returncode": result["returncode"], "mapping": mapping, "stderr": result["stderr"]}


def parse_cdi(path: Path) -> dict[str, Any]:
    text = read_text(path)
    blocks: dict[str, list[str]] = {}
    all_paths: set[str] = set()
    current: str | None = None
    for line in text.splitlines():
        name_match = re.match(r'^    - name:\s+"?([^"]+)"?\s*$', line)
        if name_match:
            current = name_match.group(1).strip()
            blocks[current] = []
            continue
        path_match = re.match(r'^(\s*)- path:\s+(/dev/\S+)\s*$', line)
        if path_match:
            indent = len(path_match.group(1))
            device_path = path_match.group(2)
            if indent in (8, 12):
                all_paths.add(device_path)
            if indent == 12 and current:
                blocks[current].append(device_path)
    return {
        "sha256": hashlib.sha256(text.encode()).hexdigest(),
        "blocks": blocks,
        "all_device_paths": sorted(all_paths),
    }


def validate_cdi(
    path: Path,
    expected: list[str],
    mapping: dict[str, dict[str, Any]],
    *,
    mode: str,
    check_device_paths: bool = True,
) -> dict[str, Any]:
    parsed = parse_cdi(path)
    errors: list[str] = []
    missing_blocks = sorted(uuid for uuid in expected if uuid not in parsed["blocks"])
    if missing_blocks:
        errors.append(f"CDI is missing GPU blocks: {missing_blocks}")
    for uuid in expected:
        index = mapping[uuid]["index"]
        expected_node = f"/dev/nvidia{index}"
        paths = parsed["blocks"].get(uuid, [])
        if expected_node not in paths:
            errors.append(f"{uuid} does not map {expected_node}")
        if mode == "headless":
            extra = sorted(node for node in paths if node != expected_node)
            if extra:
                errors.append(f"{uuid} has non-compute device nodes in headless CDI: {extra}")
    if mode == "headless":
        forbidden = [
            node for node in parsed["all_device_paths"]
            if node.startswith("/dev/dri/") or node == "/dev/nvidia-modeset"
        ]
        if forbidden:
            errors.append(f"headless CDI still contains display/KMS nodes: {forbidden}")
    missing_paths = [
        node for node in parsed["all_device_paths"] if not Path(node).exists()
    ] if check_device_paths else []
    if missing_paths:
        errors.append(f"CDI references missing device paths: {missing_paths}")
    return {
        "path": str(path),
        "mode": mode,
        "sha256": parsed["sha256"],
        "all_device_paths": parsed["all_device_paths"],
        "uuid_device_nodes": {uuid: parsed["blocks"].get(uuid, []) for uuid in expected},
        "missing_device_paths": missing_paths,
        "errors": errors,
        "valid": not errors,
    }


def wait_until_ready(
    expected: list[str],
    deadline_monotonic: float,
) -> dict[str, Any]:
    last: dict[str, Any] = {}
    while time.monotonic() < deadline_monotonic:
        modules = loaded_modules()
        smi = nvidia_mapping()
        mapping = smi["mapping"]
        mode = "full" if ("nvidia_drm" in modules or "nvidia_modeset" in modules) else "headless"
        problems = []
        if "nvidia" not in modules:
            problems.append("nvidia module is not loaded")
        if "nvidia_uvm" not in modules:
            problems.append("nvidia_uvm module is not loaded")
        if set(mapping) != set(expected):
            problems.append(f"GPU UUID set mismatch: observed={sorted(mapping)} expected={sorted(expected)}")
        needed = [Path("/dev/nvidiactl"), Path("/dev/nvidia-uvm")]
        for uuid in expected:
            if uuid in mapping:
                needed.append(Path(f"/dev/nvidia{mapping[uuid]['index']}"))
        missing_nodes = [str(path) for path in needed if not path.exists()]
        if missing_nodes:
            problems.append(f"missing NVIDIA nodes: {missing_nodes}")
        if mode == "headless" and Path("/dev/nvidia-modeset").exists():
            problems.append("headless mode still has /dev/nvidia-modeset")
        last = {"modules": sorted(modules), "mapping": mapping, "mode": mode, "problems": problems}
        if not problems:
            return last
        time.sleep(0.5)
    raise TimeoutError("NVIDIA CDI prerequisites did not become ready: " + json.dumps(last, sort_keys=True))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--expected-config", type=Path, default=DEFAULT_EXPECTED_CONFIG)
    parser.add_argument("--cdi-path", type=Path, default=DEFAULT_CDI_PATH)
    parser.add_argument("--nvidia-ctk", default=DEFAULT_NVIDIA_CTK)
    parser.add_argument("--wait-seconds", type=float, default=60.0)
    parser.add_argument("--require-headless", action="store_true")
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()

    expected = expected_uuids(args.expected_config)
    if args.check_only:
        state = wait_until_ready(expected, time.monotonic() + args.wait_seconds)
        if args.require_headless and state["mode"] != "headless":
            raise SystemExit("headless mode required, but NVIDIA display/KMS modules are loaded")
        current = validate_cdi(args.cdi_path, expected, state["mapping"], mode=state["mode"])
        print(json.dumps({"check_only": True, "state": state, "current_cdi": current}, indent=2, sort_keys=True))
        return 0 if current["valid"] else 1

    state = wait_until_ready(expected, time.monotonic() + args.wait_seconds)
    if args.require_headless and state["mode"] != "headless":
        raise SystemExit("headless mode required, but NVIDIA display/KMS modules are loaded")
    args.cdi_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.cdi_path.with_name(args.cdi_path.name + f".tmp.{os.getpid()}")
    try:
        generated = run([args.nvidia_ctk, "cdi", "generate", "--output", str(temporary)], timeout=90)
        if generated["returncode"] != 0:
            raise RuntimeError("nvidia-ctk CDI generation failed")
        validation = validate_cdi(temporary, expected, state["mapping"], mode=state["mode"])
        if not validation["valid"]:
            raise RuntimeError("generated CDI validation failed: " + json.dumps(validation["errors"], sort_keys=True))
        os.chmod(temporary, 0o644)
        os.replace(temporary, args.cdi_path)
    finally:
        if temporary.exists():
            temporary.unlink()
    final_validation = validate_cdi(args.cdi_path, expected, state["mapping"], mode=state["mode"])
    if not final_validation["valid"]:
        raise RuntimeError("installed CDI validation failed: " + json.dumps(final_validation["errors"], sort_keys=True))
    print(json.dumps({
        "cdi": final_validation,
        "mode": state["mode"],
        "modules": state["modules"],
        "gpu_count": len(state["mapping"]),
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
