#!/usr/bin/env python3
"""Qualify one GPU through the Phase 1 control-plane lifecycle.

Run this script on the controller host as root. For remote rigs, pass the
controller's SSH alias with --ssh-target. The script never copies or prints
mining credentials; it reads only non-secret GPU telemetry.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from coresome.cli import admin_request, load_control_config, wait_for_instance
from coresome.common import load_json, utc_now


def run_command(
    args: list[str], *, timeout: float = 60
) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        args,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
        check=False,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()[-2000:]
        raise RuntimeError(
            f"command failed ({result.returncode}): {shlex.join(args[:4])}: {detail}"
        )
    return result


class HostRunner:
    def __init__(
        self,
        ssh_target: str | None,
        ssh_config: str | None = None,
        known_hosts: str | None = None,
        ssh_run_as: str | None = None,
    ) -> None:
        self.ssh_target = ssh_target
        self.ssh_config = ssh_config
        self.known_hosts = known_hosts
        self.ssh_run_as = ssh_run_as

    def run(self, command: list[str], timeout: float = 60) -> str:
        if self.ssh_target:
            remote = shlex.join(["sudo", *command])
            args: list[str] = []
            if self.ssh_run_as and os.geteuid() == 0:
                args.extend(["sudo", "-u", self.ssh_run_as, "--"])
            args.extend([
                "ssh",
                "-o",
                "BatchMode=yes",
                "-o",
                "ConnectTimeout=10",
            ])
            if self.ssh_config:
                args.extend(["-F", self.ssh_config])
            if self.known_hosts:
                args.extend(["-o", f"UserKnownHostsFile={self.known_hosts}"])
            args.extend([self.ssh_target, remote])
        else:
            args = ["sudo", *command] if os.geteuid() != 0 else command
        return run_command(args, timeout=timeout).stdout

    def containers(self) -> dict[str, str]:
        output = self.run(
            ["docker", "ps", "--format", "{{.ID}}|{{.Names}}"]
        )
        result: dict[str, str] = {}
        for line in output.splitlines():
            container_id, separator, name = line.partition("|")
            if separator and container_id and name:
                result[container_id] = name
        return result

    def power_limits(self) -> dict[str, float]:
        output = self.run(
            [
                "nvidia-smi",
                "--query-gpu=uuid,power.limit",
                "--format=csv,noheader,nounits",
            ]
        )
        limits: dict[str, float] = {}
        for line in output.splitlines():
            gpu_uuid, separator, value = line.partition(",")
            if separator and gpu_uuid.strip():
                try:
                    limits[gpu_uuid.strip()] = float(value.strip())
                except ValueError:
                    pass
        return limits

    def mining_telemetry(self) -> dict[str, dict[str, Any]]:
        raw = self.run(["cat", "/run/coresome/gpu-status.json"], timeout=15)
        value = json.loads(raw)
        result: dict[str, dict[str, Any]] = {}
        for gpu in value.get("gpus", []):
            gpu_uuid = str(gpu.get("uuid") or "")
            if not gpu_uuid:
                continue
            result[gpu_uuid] = {
                "service_active": gpu.get("service_active"),
                "container_status": gpu.get("container_status"),
                "hashrate_hs": gpu.get("hashrate_hs"),
                "accepted": gpu.get("accepted"),
                "temperature_c": gpu.get("temperature_c"),
                "power_draw_w": gpu.get("power_draw_w"),
            }
        return result

    def gpu_sample(self, gpu_uuid: str) -> dict[str, Any]:
        output = self.run(
            [
                "nvidia-smi",
                "-i",
                gpu_uuid,
                "--query-gpu=uuid,pcie.link.gen.current,"
                "pcie.link.width.current,temperature.gpu,power.draw,memory.used",
                "--format=csv,noheader,nounits",
            ],
            timeout=15,
        ).strip()
        parts = [part.strip() for part in output.split(",")]
        if len(parts) != 6:
            return {"raw": output}
        return {
            "uuid": parts[0],
            "pcie_gen": int(float(parts[1])) if parts[1] != "[N/A]" else None,
            "pcie_width": int(float(parts[2])) if parts[2] != "[N/A]" else None,
            "temperature_c": float(parts[3]) if parts[3] != "[N/A]" else None,
            "power_draw_w": float(parts[4]) if parts[4] != "[N/A]" else None,
            "memory_used_mib": float(parts[5]) if parts[5] != "[N/A]" else None,
        }


def parse_json_objects(text: str) -> list[dict[str, Any]]:
    decoder = json.JSONDecoder()
    objects: list[dict[str, Any]] = []
    offset = 0
    while offset < len(text):
        while offset < len(text) and text[offset].isspace():
            offset += 1
        if offset >= len(text):
            break
        value, offset = decoder.raw_decode(text, offset)
        if not isinstance(value, dict):
            raise ValueError("benchmark output was not a JSON object")
        objects.append(value)
    return objects


def run_container_workload(
    ssh_key: Path,
    ssh_host: str,
    ssh_port: int,
    command: str,
) -> str:
    return run_command(
        [
            "ssh",
            "-o",
            "StrictHostKeyChecking=no",
            "-o",
            "UserKnownHostsFile=/dev/null",
            "-o",
            "ConnectTimeout=10",
            "-i",
            str(ssh_key),
            "-p",
            str(ssh_port),
            f"root@{ssh_host}",
            command,
        ],
        timeout=180,
    ).stdout


def qualify(args: argparse.Namespace) -> dict[str, Any]:
    config = load_control_config(args.config)
    ssh_run_as = args.ssh_run_as or os.environ.get("SUDO_USER")
    host_runner = HostRunner(
        args.ssh_target,
        args.ssh_config,
        args.known_hosts,
        ssh_run_as,
    )
    started = time.monotonic()
    with tempfile.TemporaryDirectory(
        prefix="coresome-qualify-", dir="/var/tmp"
    ) as temporary:
        temporary_path = Path(temporary)
        os.chmod(temporary_path, 0o700)
        key_path = temporary_path / "instance-key"
        run_command(
            [
                "ssh-keygen",
                "-q",
                "-t",
                "ed25519",
                "-N",
                "",
                "-f",
                str(key_path),
            ],
            timeout=30,
        )
        public_key = (temporary_path / "instance-key.pub").read_text(
            encoding="utf-8"
        ).strip()

        before_containers = host_runner.containers()
        before_limits = host_runner.power_limits()
        before_telemetry = host_runner.mining_telemetry()
        target_miner = (
            "coresome-pearl-"
            + args.gpu_uuid.removeprefix("GPU-").replace("-", "")[:8]
        )
        unaffected_before = {
            container_id: name
            for container_id, name in before_containers.items()
            if name != target_miner and not name.startswith("coresome-instance-")
        }

        instance = admin_request(
            config,
            "POST",
            "/api/v1/instances",
            {
                "name": f"qualify-{args.gpu_uuid[-8:]}",
                "image": args.image,
                "gpu_count": 1,
                "gpu_uuids": [args.gpu_uuid],
                "preferred_host": args.host_id,
                "vcpus": args.vcpus,
                "memory_mb": args.memory_mb,
                "storage_gb": args.storage_gb,
                "ssh_public_key": public_key,
                "owner": "internal-qualification",
                "env": {"CORESOME_QUALIFICATION": "phase1"},
            },
            headers={"Idempotency-Key": f"qualify-{uuid.uuid4()}"},
        )
        instance_id = instance["id"]
        terminated = False
        try:
            ready = wait_for_instance(
                config, instance_id, {"READY"}, args.timeout
            )
            if ready.get("status") != "READY":
                raise RuntimeError(
                    "qualification instance failed before READY: "
                    + str(
                        ready.get("error")
                        or ready.get("status_reason")
                        or ready.get("status")
                    )
                )
            provisioning_seconds = time.monotonic() - started
            runner = HostRunner(
                args.ssh_target,
                args.ssh_config,
                args.known_hosts,
                ssh_run_as,
            )
            during_containers = runner.containers()
            changed = {
                container_id: name
                for container_id, name in unaffected_before.items()
                if during_containers.get(container_id) != name
            }
            if changed:
                raise RuntimeError(
                    "unrelated containers changed before qualification: "
                    + json.dumps(changed, sort_keys=True)
                )

            samples: list[dict[str, Any]] = []
            process = subprocess.Popen(
                [
                    "ssh",
                    "-o",
                    "StrictHostKeyChecking=no",
                    "-o",
                    "UserKnownHostsFile=/dev/null",
                    "-o",
                    "ConnectTimeout=10",
                    "-i",
                    str(key_path),
                    "-p",
                    str(ready["ssh"]["port"]),
                    f"root@{ready['ssh']['host']}",
                    args.workload_command,
                ],
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            while process.poll() is None:
                sample = runner.gpu_sample(args.gpu_uuid)
                samples.append(sample)
                time.sleep(0.15)
            stdout, stderr = process.communicate(timeout=30)
            if process.returncode != 0:
                raise RuntimeError(
                    f"container workload failed: {stderr.strip()[-2000:]}"
                )
            benchmarks = parse_json_objects(stdout)
            if not benchmarks:
                raise RuntimeError("container workload returned no JSON result")
            during_telemetry = runner.mining_telemetry()
            during_samples = [runner.gpu_sample(args.gpu_uuid) for _ in range(3)]
            samples.extend(during_samples)

            during_limits = runner.power_limits()
            changed_limits = {
                gpu_uuid: {"before": limit, "during": during_limits.get(gpu_uuid)}
                for gpu_uuid, limit in before_limits.items()
                if gpu_uuid != args.gpu_uuid
                and (
                    during_limits.get(gpu_uuid) is None
                    or abs(during_limits[gpu_uuid] - limit) > 2.0
                )
            }
            if changed_limits:
                raise RuntimeError(
                    "unrelated GPU power limits changed: "
                    + json.dumps(changed_limits, sort_keys=True)
                )

            ready_at = ready.get("ready_at")
            termination_started = time.monotonic()
            admin_request(
                config,
                "POST",
                f"/api/v1/instances/{instance_id}/terminate",
                {},
            )
            terminated_result = wait_for_instance(
                config, instance_id, {"TERMINATED", "FAILED"}, args.timeout
            )
            termination_seconds = time.monotonic() - termination_started
            terminated = True

            recovery_deadline = time.monotonic() + args.timeout
            after_containers = runner.containers()
            after_limits = runner.power_limits()
            after_telemetry = runner.mining_telemetry()
            changed_after = {
                container_id: name
                for container_id, name in unaffected_before.items()
                if after_containers.get(container_id) != name
            }
            if changed_after:
                raise RuntimeError(
                    "unrelated containers changed after termination: "
                    + json.dumps(changed_after, sort_keys=True)
                )
            while time.monotonic() < recovery_deadline:
                telemetry = runner.mining_telemetry()
                target = telemetry.get(args.gpu_uuid, {})
                if (
                    target.get("service_active") == "active"
                    and "Up" in str(target.get("container_status") or "")
                ):
                    after_telemetry = telemetry
                    break
                time.sleep(1)
            else:
                raise RuntimeError("mining did not recover for target GPU")

            unique_links = sorted(
                {
                    (
                        sample.get("pcie_gen"),
                        sample.get("pcie_width"),
                    )
                    for sample in samples
                    if sample.get("pcie_gen") is not None
                }
            )
            adjacent = {}
            for gpu_uuid in sorted(before_telemetry):
                if gpu_uuid == args.gpu_uuid:
                    continue
                adjacent[gpu_uuid] = {
                    "before": before_telemetry[gpu_uuid],
                    "during": during_telemetry.get(gpu_uuid),
                    "after": after_telemetry.get(gpu_uuid),
                }
            return {
                "generated_at": utc_now(),
                "host_id": args.host_id,
                "gpu_uuid": args.gpu_uuid,
                "image": args.image,
                "workload": args.workload_command,
                "instance_id": instance_id,
                "instance_status": terminated_result["status"],
                "billable_gpu_seconds": terminated_result.get(
                    "billable_gpu_seconds"
                ),
                "provisioning_seconds": provisioning_seconds,
                "ready_at": ready_at,
                "visible_gpu_uuids": [
                    gpu["gpu_uuid"] for gpu in ready.get("gpus", [])
                ],
                "benchmarks": benchmarks,
                "pcie_under_load_unique": unique_links,
                "host_samples": samples,
                "unaffected_running_containers": len(unaffected_before),
                "unaffected_containers_unchanged": True,
                "unaffected_power_limits_unchanged": True,
                "adjacent_mining": adjacent,
                "termination_seconds": termination_seconds,
                "total_validation_seconds": time.monotonic() - started,
            }
        finally:
            if not terminated:
                try:
                    admin_request(
                        config,
                        "POST",
                        f"/api/v1/instances/{instance_id}/terminate",
                        {},
                    )
                    wait_for_instance(
                        config, instance_id, {"TERMINATED", "FAILED"}, 240
                    )
                except Exception:
                    pass


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config",
        default="/etc/coresome-control-plane/config.json",
    )
    parser.add_argument("--host-id", required=True)
    parser.add_argument("--gpu-uuid", required=True)
    parser.add_argument("--ssh-target")
    parser.add_argument(
        "--ssh-config",
        help="OpenSSH config file when --ssh-target uses an alias",
    )
    parser.add_argument(
        "--known-hosts",
        help="Validated OpenSSH known_hosts file for the SSH alias",
    )
    parser.add_argument(
        "--ssh-run-as",
        help="Local Unix user for SSH; defaults to SUDO_USER when invoked by sudo",
    )
    parser.add_argument(
        "--image", default="coresome/cuda-ubuntu:phase1"
    )
    parser.add_argument(
        "--workload-command",
        default="python3 /opt/coresome/cuda_probe.py",
    )
    parser.add_argument("--vcpus", type=int, default=2)
    parser.add_argument("--memory-mb", type=int, default=4096)
    parser.add_argument("--storage-gb", type=float, default=5)
    parser.add_argument("--timeout", type=float, default=300)
    parser.add_argument("--output")
    args = parser.parse_args()
    result = qualify(args)
    text = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.output:
        output = Path(args.output)
        output.write_text(text, encoding="utf-8")
        os.chmod(output, 0o600)
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
