#!/usr/bin/env python3
"""Exercise every qualified GPU and same-host GPU count with Ubuntu + CUDA.

The operator runs this on Rig 2. Each generated case uses the authoritative
control-plane API, exact CDI GPU UUIDs, a real CUDA driver workload, and the
same mining-isolation/cleanup checks as the Phase 2B.2 qualification tool.
"""

from __future__ import annotations

import argparse
import json
import math
import shlex
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.live_qualification import ControlBridge, HOSTS  # noqa: E402


def run(command: list[str], *, timeout: float = 60) -> str:
    result = subprocess.run(
        command,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"{' '.join(command[:5])} failed ({result.returncode}): "
            + result.stderr[-1200:]
        )
    return result.stdout.strip()


def request_overview(bridge: ControlBridge) -> dict[str, Any]:
    status, payload = bridge.request("GET", "/api/v1/overview")
    if status != 200 or not isinstance(payload, dict):
        raise RuntimeError(f"overview returned HTTP {status}")
    return payload


def host_is_idle(overview: dict[str, Any], rig: str) -> bool:
    return all(
        gpu.get("state") in {"MINING", "AVAILABLE"}
        and not gpu.get("instance_id")
        and not gpu.get("orphaned_local_claim")
        for gpu in overview.get("gpus", [])
        if gpu.get("host_id") == rig
    )


def local_image_id(
    rig: str, image_ref: str, audit_key: Path
) -> str:
    if rig == "rig2":
        output = run(
            [
                "sudo",
                "-n",
                "docker",
                "image",
                "inspect",
                image_ref,
                "--format",
                "{{.Id}}",
            ]
        )
    else:
        user, host = HOSTS[rig]
        remote = "sudo docker image inspect " + shlex.quote(image_ref) + " --format '{{.Id}}'"
        output = run(
            [
                "ssh",
                "-i",
                str(audit_key),
                "-o",
                "IdentitiesOnly=yes",
                "-o",
                "BatchMode=yes",
                "-o",
                "StrictHostKeyChecking=yes",
                f"{user}@{host}",
                remote,
            ],
            timeout=30,
        )
    if not output.startswith("sha256:") or len(output) != 71:
        raise RuntimeError(f"{rig} returned an invalid local image ID")
    return output


def nominal_vram_gib(vram_mb: int) -> int:
    return max(1, int((int(vram_mb) + 512) // 1024))


def select_for_count(
    gpus: list[dict[str, Any]], count: int
) -> list[dict[str, Any]]:
    by_model: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for gpu in sorted(gpus, key=lambda item: str(item["uuid"])):
        by_model[str(gpu["model"])].append(gpu)
    selected: list[dict[str, Any]] = []
    for model in sorted(by_model):
        if gpus and len(selected) < min(count, len(by_model)):
            selected.append(by_model[model][0])
    selected_ids = {str(gpu["uuid"]) for gpu in selected}
    for gpu in sorted(gpus, key=lambda item: str(item["uuid"])):
        if len(selected) >= count:
            break
        if str(gpu["uuid"]) not in selected_ids:
            selected.append(gpu)
            selected_ids.add(str(gpu["uuid"]))
    return selected[:count]


def adaptive_resources(
    host: dict[str, Any],
    selected: list[dict[str, Any]],
    *,
    standard_vcpus_per_gpu: int = 8,
    ram_ratio: float = 1.0,
    included_storage_gib: int = 20,
) -> tuple[int, int, int]:
    count = len(selected)
    usable_cpu = int(host.get("usable_vcpus") or 0)
    usable_memory_mb = int(host.get("usable_memory_mb") or 0)
    standard_vcpus = min(standard_vcpus_per_gpu, usable_cpu // count)
    standard_memory_mb = sum(
        int(
            math.ceil(
                nominal_vram_gib(int(gpu.get("vram_mb") or 0))
                * ram_ratio
            )
        )
        * 1024
        for gpu in selected
    )
    memory_mb_per_gpu = min(
        standard_memory_mb // (count * 1024),
        usable_memory_mb // (count * 1024),
    )
    if standard_vcpus < 2 or memory_mb_per_gpu < 8:
        raise RuntimeError(
            "host cannot safely support the configured minimum package"
        )
    return (
        standard_vcpus * count,
        memory_mb_per_gpu * count * 1024,
        included_storage_gib * count,
    )


def run_case(
    *,
    rig: str,
    selected: list[dict[str, Any]],
    host: dict[str, Any],
    image_ref: str,
    image_id: str,
    audit_key: Path,
    vps_key: Path,
    vps_host: str,
    output_dir: Path,
    case_name: str,
) -> dict[str, Any]:
    vcpus, memory_mb, storage_gb = adaptive_resources(host, selected)
    models = sorted({str(gpu["model"]) for gpu in selected})
    case_output = output_dir / f"{case_name}.json"
    command = [
        sys.executable,
        str(ROOT / "tools" / "live_qualification.py"),
        "--image-ref",
        image_ref,
        "--image-id",
        image_id,
        "--template-id",
        "ubuntu-cuda",
        "--suite",
        "ubuntu-cuda",
        "--rig",
        rig,
        "--gpu-count",
        str(len(selected)),
        "--vcpus",
        str(vcpus),
        "--memory-mb",
        str(memory_mb),
        "--storage-gb",
        str(storage_gb),
        "--output",
        str(case_output),
        "--audit-key",
        str(audit_key),
        "--vps-key",
        str(vps_key),
        "--vps-host",
        vps_host,
    ]
    for model in models:
        command.extend(["--gpu-model", model])
    for gpu in selected:
        command.extend(["--gpu-uuid", str(gpu["uuid"])])
    print(
        json.dumps(
            {
                "case": case_name,
                "state": "starting",
                "rig": rig,
                "gpu_count": len(selected),
                "models": models,
                "gpu_uuids": [str(gpu["uuid"]) for gpu in selected],
                "resources": {
                    "vcpus": vcpus,
                    "memory_mb": memory_mb,
                    "storage_gb": storage_gb,
                },
            },
            sort_keys=True,
        ),
        flush=True,
    )
    completed = subprocess.run(
        command,
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=900,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            f"case {case_name} failed ({completed.returncode}): "
            + (completed.stderr or completed.stdout)[-1600:]
        )
    result = json.loads(case_output.read_text(encoding="utf-8"))
    print(
        json.dumps(
            {
                "case": case_name,
                "state": "passed",
                "provisioning_seconds": result.get("provisioning_seconds"),
                "unrelated_miners_verified": result.get(
                    "unrelated_miners_verified"
                ),
            },
            sort_keys=True,
        ),
        flush=True,
    )
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--image-ref", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--rig",
        action="append",
        dest="rigs",
        help="Limit this run to an exact host; may be repeated",
    )
    parser.add_argument(
        "--audit-key",
        type=Path,
        default=Path.home() / ".ssh/pcg-rig-audit-ed25519",
    )
    parser.add_argument(
        "--vps-key",
        type=Path,
        default=Path.home() / ".ssh/pcg-hostinger-edge-ed25519",
    )
    parser.add_argument("--vps-host", default="100.119.169.43")
    args = parser.parse_args()
    args.output = args.output.resolve()
    args.output.mkdir(parents=True, exist_ok=True)
    bridge = ControlBridge(args.vps_key, args.vps_host)
    evidence: dict[str, Any] = {
        "phase": "3C-full-fleet",
        "started_at": int(time.time()),
        "image_ref": args.image_ref,
        "cases": [],
        "credentials_recorded": False,
    }
    try:
        overview = request_overview(bridge)
        summary = overview.get("summary") or {}
        hosts = {str(host["host_id"]): host for host in overview.get("hosts", [])}
        gpus_by_host: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for gpu in overview.get("gpus", []):
            if (
                gpu.get("commercial_qualified")
                and gpu.get("health_status") in {"ok", "warning", "unknown"}
            ):
                gpus_by_host[str(gpu["host_id"])].append(gpu)
        all_gpus = [gpu for values in gpus_by_host.values() for gpu in values]
        if len(all_gpus) != int(summary.get("gpus_total") or 0):
            raise RuntimeError(
                "not every physical GPU is commercially qualified; "
                f"qualified={len(all_gpus)} total={summary.get('gpus_total')}"
            )
        selected_rigs = (
            sorted(set(args.rigs))
            if args.rigs
            else sorted(gpus_by_host)
        )
        unknown_rigs = sorted(set(selected_rigs) - set(gpus_by_host))
        if unknown_rigs:
            raise RuntimeError(
                "requested host(s) have no qualified GPUs: "
                + ", ".join(unknown_rigs)
            )
        if not args.rigs and (
            int(summary.get("instances_active") or 0) != 0
            or int(summary.get("gpus_rented") or 0) != 0
        ):
            raise RuntimeError(
                "full-fleet qualification requires an idle commercial fleet"
            )
        for rig in selected_rigs:
            if not host_is_idle(overview, rig):
                raise RuntimeError(f"{rig} is not idle before qualification")
        image_ids = {
            rig: local_image_id(rig, args.image_ref, args.audit_key)
            for rig in selected_rigs
        }
        for rig in selected_rigs:
            host = hosts.get(rig)
            gpus = sorted(
                gpus_by_host[rig], key=lambda item: str(item["uuid"])
            )
            if host is None or not gpus:
                continue
            for index, gpu in enumerate(gpus, 1):
                case_name = f"{rig}-gpu-{index}-{str(gpu['uuid'])[-8:]}"
                evidence["cases"].append(
                    run_case(
                        rig=rig,
                        selected=[gpu],
                        host=host,
                        image_ref=args.image_ref,
                        image_id=image_ids[rig],
                        audit_key=args.audit_key,
                        vps_key=args.vps_key,
                        vps_host=args.vps_host,
                        output_dir=args.output,
                        case_name=case_name,
                    )
                )
                overview = request_overview(bridge)
                if not host_is_idle(overview, rig):
                    raise RuntimeError(f"allocation remained after {case_name}")
            for count in range(2, len(gpus) + 1):
                selected = select_for_count(gpus, count)
                case_name = f"{rig}-count-{count}"
                evidence["cases"].append(
                    run_case(
                        rig=rig,
                        selected=selected,
                        host=host,
                        image_ref=args.image_ref,
                        image_id=image_ids[rig],
                        audit_key=args.audit_key,
                        vps_key=args.vps_key,
                        vps_host=args.vps_host,
                        output_dir=args.output,
                        case_name=case_name,
                    )
                )
        final = request_overview(bridge)
        summary = final.get("summary") or {}
        selected_gpus = [
            gpu
            for rig in selected_rigs
            for gpu in gpus_by_host[rig]
        ]
        if any(
            gpu.get("state") != "MINING"
            or gpu.get("instance_id")
            for gpu in final.get("gpus", [])
            if gpu.get("host_id") in selected_rigs
            and gpu.get("uuid") in {item["uuid"] for item in selected_gpus}
        ):
            raise RuntimeError(
                "selected hosts did not return to zero allocations and full mining"
            )
        tested_single = {
            gpu_uuid
            for case in evidence["cases"]
            if int(case.get("gpu_count") or 0) == 1
            for gpu_uuid in case.get("gpu_uuids") or []
        }
        expected_single = {str(gpu["uuid"]) for gpu in selected_gpus}
        if tested_single != expected_single:
            raise RuntimeError("one or more physical GPUs were not tested individually")
        evidence.update(
            {
                "passed": True,
                "qualified_fleet_gpu_count": len(all_gpus),
                "gpu_count": len(selected_gpus),
                "host_count": len(selected_rigs),
                "hosts": selected_rigs,
                "tested_counts_by_host": {
                    rig: [1] + list(range(2, len(values) + 1))
                    for rig, values in sorted(gpus_by_host.items())
                    if rig in selected_rigs
                },
                "all_physical_gpus_individually_tested": True,
                "final_summary": summary,
                "finished_at": int(time.time()),
            }
        )
    finally:
        bridge.close()
        (args.output / "summary.json").write_text(
            json.dumps(evidence, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    print(
        json.dumps(
            {
                "passed": evidence.get("passed", False),
                "cases": len(evidence["cases"]),
                "gpu_count": evidence.get("gpu_count"),
                "output": str(args.output),
            },
            sort_keys=True,
        )
    )
    return 0 if evidence.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
