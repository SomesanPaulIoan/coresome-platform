from __future__ import annotations

import base64
import concurrent.futures
import hashlib
import json
import os
import re
import secrets
import shutil
import socket
import tempfile
import threading
import time
from functools import wraps
from pathlib import Path
from typing import Any

from .common import redact, run, utc_now
from .inventory import pcie_topology
from .network_policy import (
    ensure_container_egress_policy,
    ensure_instance_rate_limit,
    remove_instance_rate_limit,
)
from .state import AgentState
from .storage import LocalEncryptedStorage, StorageError
from .template_qualification import (
    registry_digest_from_reference,
    version_in_range,
)


class WorkloadError(RuntimeError):
    pass


ENTRYPOINT = """#!/bin/sh
set -eu
mkdir -p /run/sshd
mkdir -p \\
  /workspace/.cache/pip \\
  /workspace/.cache/huggingface \\
  /workspace/.cache/torch \\
  /workspace/.cache/torch_extensions \\
  /workspace/.cache/triton \\
  /workspace/.cache/torchinductor \\
  /workspace/.cache/cuda \\
  /workspace/.cache/vllm \\
  /workspace/.cache/flashinfer \\
  /workspace/.config/jupyter \\
  /workspace/.config/matplotlib \\
  /workspace/.local/share/jupyter \\
  /workspace/.runtime/jupyter \\
  /workspace/.tmp \\
  /workspace/projects \\
  /workspace/notebooks
chmod 0755 /run/sshd
export LD_PRELOAD=/run/coresome/sshd-audit-compat.so
exec /usr/sbin/sshd -D -e \\
  -h /run/coresome/ssh_host_ed25519_key \\
  -o AuthorizedKeysFile=/run/coresome/authorized_keys \\
  -o StrictModes=no \\
  -o PermitUserEnvironment=yes \\
  -o PasswordAuthentication=no \\
  -o KbdInteractiveAuthentication=no \\
  -o PermitRootLogin=prohibit-password \\
  -o AllowUsers=root \\
  -o UsePAM=no \\
  -o DisableForwarding=yes \\
  -o AllowTcpForwarding=no \\
  -o AllowStreamLocalForwarding=no \\
  -o AllowAgentForwarding=no \\
  -o X11Forwarding=no \\
  -o GatewayPorts=no \\
  -o PermitTunnel=no \\
  -o ForceCommand=/run/coresome/ssh-session.sh \\
  -o PrintMotd=no
"""

SSH_SESSION_WRAPPER = """#!/bin/sh
set -eu
unset LD_PRELOAD
if [ "${SSH_ORIGINAL_COMMAND+x}" = "x" ]; then
  exec /bin/bash -c "$SSH_ORIGINAL_COMMAND"
fi
exec /bin/bash -l
"""

MINER_CONTAINER_RE = re.compile(r"^coresome-pearl-")
SIZE_RE = re.compile(r"^([0-9.]+)([kKMGTP]?i?B|B)$")
IMAGE_ID_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
SIGNED_IMAGE_RE = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9._:-]*(?:/[A-Za-z0-9._:-]+)+@sha256:[0-9a-f]{64}$"
)
CONTAINER_CACHE_ENV = {
    "XDG_CONFIG_HOME": "/workspace/.config",
    "XDG_CACHE_HOME": "/workspace/.cache",
    "XDG_DATA_HOME": "/workspace/.local/share",
    "HF_HOME": "/workspace/.cache/huggingface",
    "PIP_CACHE_DIR": "/workspace/.cache/pip",
    "TORCH_HOME": "/workspace/.cache/torch",
    "TORCH_EXTENSIONS_DIR": "/workspace/.cache/torch_extensions",
    "CUDA_CACHE_PATH": "/workspace/.cache/cuda",
    "VLLM_CACHE_ROOT": "/workspace/.cache/vllm",
    "FLASHINFER_WORKSPACE_DIR": "/workspace/.cache/flashinfer",
    "TRITON_CACHE_DIR": "/workspace/.cache/triton",
    "TORCHINDUCTOR_CACHE_DIR": "/workspace/.cache/torchinductor",
    "JUPYTER_CONFIG_DIR": "/workspace/.config/jupyter",
    "JUPYTER_DATA_DIR": "/workspace/.local/share/jupyter",
    "JUPYTER_RUNTIME_DIR": "/workspace/.runtime/jupyter",
    "MPLCONFIGDIR": "/workspace/.config/matplotlib",
    "TMPDIR": "/workspace/.tmp",
    "VLLM_NO_USAGE_STATS": "1",
    # Transformers 5 can fetch arbitrary remote kernel packages while loading
    # a model. Keep qualified workloads on the PyTorch implementations shipped
    # in the reviewed image and cached model snapshot.
    "USE_HUB_KERNELS": "NO",
}
CONTAINER_CAPABILITIES = (
    "CHOWN",
    "DAC_OVERRIDE",
    "FOWNER",
    "KILL",
    "SETGID",
    "SETUID",
    "SYS_CHROOT",
    "NET_BIND_SERVICE",
)
CONTAINER_SECURITY_PROFILE = "v3"
SUPPORTED_SECURITY_PROFILES = {"v2", "v3"}
SSH_AUDIT_SHIM_PATH = "/run/coresome/sshd-audit-compat.so"
SSH_SESSION_WRAPPER_PATH = "/run/coresome/ssh-session.sh"
SSH_AUDIT_SHIM_SHA256 = (
    "5b2870cf4242cf7fd21daf8b02039d2fb6373d5e6f6823c7da9c7af22422798a"
)


def _serialized_lifecycle(method):
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        with self.lifecycle_lock:
            return method(self, *args, **kwargs)

    return wrapped


def _size_to_bytes(value: str) -> int:
    match = SIZE_RE.fullmatch(value.strip().split()[0])
    if not match:
        return 0
    amount = float(match.group(1))
    unit = match.group(2)
    factors = {
        "B": 1,
        "kB": 1000,
        "KB": 1000,
        "KiB": 1024,
        "MB": 1000**2,
        "MiB": 1024**2,
        "GB": 1000**3,
        "GiB": 1024**3,
        "TB": 1000**4,
        "TiB": 1024**4,
        "PB": 1000**5,
        "PiB": 1024**5,
    }
    return int(amount * factors.get(unit, 1))


class InstancesManager:
    def __init__(
        self, config: dict[str, Any], state: AgentState
    ) -> None:
        self.config = config
        self.state = state
        self.docker = config.get("docker_bin", "/usr/bin/docker")
        self.miner_cli = config.get(
            "miner_cli", "/usr/local/sbin/coresome-gpu-miner"
        )
        self.instances_dir = Path(
            config.get(
                "instances_dir", "/var/lib/coresome-agent/instances"
            )
        )
        self.network = config.get("docker_network", "coresome-instances")
        self.tailscale_ip = config.get("tailscale_ip")
        self.port_min = int(config.get("instance_port_min", 22000))
        self.port_max = int(config.get("instance_port_max", 22999))
        self.instances_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(self.instances_dir, 0o700)
        self.storage = LocalEncryptedStorage(self.instances_dir)
        self.lifecycle_lock = threading.RLock()

    def _cmd(
        self,
        args: list[str],
        *,
        timeout: float = 60,
        check: bool = True,
        env: dict[str, str] | None = None,
    ):
        result = run(args, timeout=timeout, env=env)
        if check and result.returncode != 0:
            raise WorkloadError(
                f"command failed ({result.returncode}): "
                + " ".join(args[:5])
                + f": {redact(result.stderr, 1000)}"
            )
        return result

    def _docker(
        self,
        *args: str,
        timeout: float = 60,
        check: bool = True,
        env: dict[str, str] | None = None,
    ):
        return self._cmd(
            [self.docker, *args], timeout=timeout, check=check, env=env
        )

    def _miner_container(self, gpu_uuid: str) -> str:
        return f"coresome-pearl-{gpu_uuid.removeprefix('GPU-')[:8]}"

    def _container_name(self, instance_id: str) -> str:
        return f"coresome-instance-{instance_id.removeprefix('inst-')[:16]}"

    def local_claims(self) -> list[dict[str, Any]]:
        return self.state.local_claims()

    def _running_containers(self) -> dict[str, str]:
        output = self._docker(
            "ps",
            "--format",
            "{{.ID}}|{{.Names}}",
            timeout=20,
        ).stdout
        values: dict[str, str] = {}
        for line in output.splitlines():
            container_id, _, name = line.partition("|")
            if container_id and name:
                values[container_id] = name
        return values

    def _power_limits(self) -> dict[str, float]:
        output = self._cmd(
            [
                "nvidia-smi",
                "--query-gpu=uuid,power.limit",
                "--format=csv,noheader,nounits",
            ],
            timeout=15,
        ).stdout
        values: dict[str, float] = {}
        for line in output.splitlines():
            uuid, _, limit = line.partition(",")
            if uuid.strip() and limit.strip():
                values[uuid.strip()] = float(limit.strip())
        return values

    def _unaffected_snapshot(
        self,
        gpu_uuids: list[str],
        exclude_names: set[str] | None = None,
    ) -> tuple[dict[str, str], dict[str, float]]:
        excluded = {self._miner_container(uuid) for uuid in gpu_uuids}
        excluded.update(exclude_names or set())
        containers = {
            container_id: name
            for container_id, name in self._running_containers().items()
            if name not in excluded
        }
        limits = {
            uuid: value
            for uuid, value in self._power_limits().items()
            if uuid not in gpu_uuids
        }
        return containers, limits

    def _verify_unaffected(
        self,
        before_containers: dict[str, str],
        before_limits: dict[str, float],
        gpu_uuids: list[str],
    ) -> dict[str, Any]:
        current = set(self._running_containers())
        changed = [
            {"container_id": container_id, "name": name}
            for container_id, name in before_containers.items()
            if container_id not in current
        ]
        if changed:
            raise WorkloadError(
                "unrelated container changed during GPU lifecycle: "
                + json.dumps(changed, sort_keys=True)
            )
        after_limits = self._power_limits()
        changed_limits = {}
        for uuid, before in before_limits.items():
            after = after_limits.get(uuid)
            if after is None or abs(after - before) > 2.0:
                changed_limits[uuid] = {"before": before, "after": after}
        if changed_limits:
            raise WorkloadError(
                "unrelated GPU power limit changed: "
                + json.dumps(changed_limits, sort_keys=True)
            )
        return {
            "unaffected_containers_verified": len(before_containers),
            "unaffected_power_limits_verified": len(before_limits),
        }

    def _compute_apps(self, gpu_uuid: str) -> list[dict[str, Any]]:
        output = self._cmd(
            [
                "nvidia-smi",
                "--query-compute-apps=pid,process_name,used_memory,gpu_uuid",
                "--format=csv,noheader,nounits",
            ],
            timeout=15,
        ).stdout
        rows = []
        for line in output.splitlines():
            pid, name, memory, uuid = [part.strip() for part in line.split(",")]
            if uuid == gpu_uuid:
                rows.append(
                    {
                        "pid": int(pid),
                        "process_name": name,
                        "used_memory_mib": float(memory),
                    }
                )
        return rows

    def _gpu_memory_used(self, gpu_uuid: str) -> float:
        output = self._cmd(
            [
                "nvidia-smi",
                "-i",
                gpu_uuid,
                "--query-gpu=memory.used",
                "--format=csv,noheader,nounits",
            ],
            timeout=15,
        ).stdout.strip()
        return float(output)

    def _validate_template_qualification(
        self,
        contract: dict[str, Any] | None,
        gpu_uuids: list[str],
        image_id: str,
        image_reference: str | None = None,
    ) -> None:
        """Recheck the scheduler's accepted qualification on real host state."""
        if not contract:
            return
        if (
            image_reference is not None
            and str(contract.get("image") or "") != image_reference
        ):
            raise WorkloadError(
                "container image reference differs from the qualified template"
            )
        expected_digest = contract.get("image_digest")
        if expected_digest and image_id != expected_digest:
            raise WorkloadError(
                "resolved image ID differs from the qualified immutable digest"
            )
        if contract.get("signature_required"):
            reference_digest = registry_digest_from_reference(
                contract.get("image")
            )
            if (
                reference_digest is None
                or str(contract.get("registry_digest") or "")
                != reference_digest
                or not expected_digest
                or not IMAGE_ID_RE.fullmatch(str(expected_digest))
            ):
                raise WorkloadError(
                    "signed template qualification has an invalid registry "
                    "or local image digest"
                )
            if not contract.get("sbom_required"):
                raise WorkloadError(
                    "signed template qualification does not require SBOM verification"
                )
        if int(contract.get("gpu_count") or 0) != len(gpu_uuids):
            raise WorkloadError(
                "qualified GPU count differs from the allocated GPU set"
            )
        expected_model = str(contract.get("gpu_model") or "")
        topologies: list[dict[str, Any]] = []
        for gpu_uuid in gpu_uuids:
            details = self._cmd(
                [
                    "nvidia-smi",
                    "-i",
                    gpu_uuid,
                    "--query-gpu=name,driver_version,pci.bus_id",
                    "--format=csv,noheader,nounits",
                ],
                timeout=15,
            ).stdout.strip()
            try:
                model, driver, bus_id = [
                    item.strip() for item in details.split(",", 2)
                ]
            except ValueError as error:
                raise WorkloadError(
                    "could not read model and driver for an allocated GPU"
                ) from error
            if model != expected_model:
                raise WorkloadError(
                    "allocated GPU model differs from the qualified template scope"
                )
            if not version_in_range(
                driver,
                contract.get("driver_min"),
                contract.get("driver_max_exclusive"),
            ):
                raise WorkloadError(
                    "allocated GPU driver is outside the qualified template range"
                )
            if contract.get("require_same_numa"):
                topologies.append(pcie_topology(bus_id))
        if contract.get("require_same_numa"):
            nodes = [
                topology.get("numa_node") for topology in topologies
            ]
            if (
                any(
                    isinstance(node, bool)
                    or not isinstance(node, int)
                    or node < 0
                    for node in nodes
                )
                or len(set(nodes)) != 1
            ):
                raise WorkloadError(
                    "allocated GPUs are not on one NUMA node as required by the qualification"
                )

    @_serialized_lifecycle
    def prepare_gpus(self, payload: dict[str, Any]) -> dict[str, Any]:
        allocation_id = str(payload["allocation_id"])
        instance_id = str(payload["instance_id"])
        fence_token = str(payload["fence_token"])
        gpu_uuids = sorted(set(payload["gpu_uuids"]))
        if not gpu_uuids or any(not item.startswith("GPU-") for item in gpu_uuids):
            raise WorkloadError("prepare_gpus requires exact GPU UUIDs")
        existing = self.state.allocation(allocation_id)
        if existing and existing.get("fence_token") != fence_token:
            raise WorkloadError("stale fence token for allocation")
        requested_port = payload.get("ssh_port")
        port = (
            int(requested_port)
            if requested_port is not None
            else (
                int(existing["ssh_port"])
                if existing and existing.get("ssh_port")
                else self._choose_port()
            )
        )
        self._validate_port(port, allocation_id)
        for gpu_uuid in gpu_uuids:
            owner = self.state.claim_owner(gpu_uuid)
            if owner and owner != allocation_id:
                raise WorkloadError(
                    f"GPU {gpu_uuid} is already claimed by allocation {owner}"
                )
        now = utc_now()
        record = existing or {
            "allocation_id": allocation_id,
            "instance_id": instance_id,
            "fence_token": fence_token,
            "gpu_uuids": gpu_uuids,
            "desired_state": "PROVISIONING",
            "prepared": False,
            "ssh_port": port,
            "created_at": now,
        }
        record.update(
            {
                "instance_id": instance_id,
                "gpu_uuids": gpu_uuids,
                "desired_state": "PROVISIONING",
                "ssh_port": port,
                "restart_mining_by_gpu": dict(
                    payload.get("restart_mining_by_gpu") or {}
                ),
                "updated_at": now,
            }
        )
        # Persist claims before touching mining so a crash or outage cannot
        # accidentally resurrect mining on a reserved GPU.
        self.state.put_allocation(allocation_id, record)
        before_containers, before_limits = self._unaffected_snapshot(gpu_uuids)
        started = time.monotonic()
        stop_latencies: dict[str, float] = {}

        def stop_one(gpu_uuid: str) -> None:
            start = time.monotonic()
            unit = f"coresome-miner@{gpu_uuid}.service"
            self._cmd(
                ["systemctl", "unmask", "--runtime", unit],
                timeout=30,
                check=False,
            )
            self._cmd(
                [self.miner_cli, "stop", gpu_uuid],
                timeout=75,
            )
            self._cmd(
                [
                    "systemctl",
                    "mask",
                    "--runtime",
                    unit,
                ],
                timeout=30,
            )
            stop_latencies[gpu_uuid] = time.monotonic() - start

        with concurrent.futures.ThreadPoolExecutor(
            max_workers=min(4, len(gpu_uuids))
        ) as pool:
            futures = [pool.submit(stop_one, uuid) for uuid in gpu_uuids]
            for future in futures:
                future.result()

        release: dict[str, Any] = {}
        release_deadline = time.monotonic() + 15
        while True:
            pending = []
            for gpu_uuid in gpu_uuids:
                miner_id = self._docker(
                    "ps",
                    "-q",
                    "--filter",
                    f"label=coresome.gpu.uuid={gpu_uuid}",
                    check=False,
                ).stdout.strip()
                apps = self._compute_apps(gpu_uuid)
                memory = self._gpu_memory_used(gpu_uuid)
                release[gpu_uuid] = {
                    "mining_container_present": bool(miner_id),
                    "compute_apps": apps,
                    "memory_used_mib": memory,
                }
                if miner_id or apps or memory >= 128:
                    pending.append(gpu_uuid)
            if not pending:
                break
            if time.monotonic() >= release_deadline:
                raise WorkloadError(
                    "GPU release verification failed for " + ", ".join(pending)
                )
            time.sleep(0.5)

        unaffected = self._verify_unaffected(
            before_containers, before_limits, gpu_uuids
        )
        total_latency = time.monotonic() - started
        result = {
            "prepared_at": utc_now(),
            "ssh_port": port,
            "latencies_s": {
                "mining_stop_total": total_latency,
                "mining_stop_by_gpu": stop_latencies,
            },
            "release": release,
            **unaffected,
        }
        record["prepared"] = True
        record["prepared_at"] = result["prepared_at"]
        record["prepare_result"] = result
        record["updated_at"] = utc_now()
        self.state.put_allocation(allocation_id, record)
        return result

    def _ensure_network(self) -> None:
        result = self._docker(
            "network", "inspect", self.network, check=False, timeout=20
        )
        if result.returncode != 0:
            self._docker(
                "network",
                "create",
                "--driver",
                "bridge",
                "--opt",
                "com.docker.network.bridge.enable_icc=false",
                "--opt",
                "com.docker.network.bridge.name=coresome-inst0",
                self.network,
                timeout=30,
            )
        if self.config.get("container_egress_policy_enabled", True):
            ensure_container_egress_policy(
                self.docker,
                str(self.config.get("iptables_bin", "/usr/sbin/iptables")),
                self.network,
                self.config.get("egress_deny_cidrs") or [],
                callback=lambda args: self._cmd(args, timeout=30, check=False),
            )

    def _rate_limit_config(self) -> tuple[int, int]:
        upload = int(self.config.get("instance_upload_limit_mbps", 250))
        download = int(self.config.get("instance_download_limit_mbps", 1000))
        if not (1 <= upload <= 100_000) or not (1 <= download <= 100_000):
            raise WorkloadError("configured instance network rate is invalid")
        return upload, download

    def _ensure_instance_rate_limit(
        self,
        allocation_id: str,
        container_name: str,
    ) -> dict[str, Any]:
        if not self.config.get("instance_rate_limit_enabled", True):
            return {"enabled": False}
        inspect = self._inspect_container(container_name)
        if inspect is None:
            raise WorkloadError("cannot apply rate policy to missing container")
        network = (inspect.get("NetworkSettings") or {}).get("Networks", {}).get(
            self.network,
            {},
        )
        address = str(network.get("IPAddress") or "")
        if not address:
            raise WorkloadError("customer container has no IPv4 address")
        upload, download = self._rate_limit_config()
        return ensure_instance_rate_limit(
            str(self.config.get("nft_bin", "/usr/sbin/nft")),
            allocation_id,
            address,
            upload,
            download,
            str(self.config.get("docker_bridge_name", "coresome-inst0")),
            callback=lambda args: self._cmd(args, timeout=30, check=False),
        )

    def _remove_instance_rate_limit(self, allocation_id: str) -> bool:
        if not self.config.get("instance_rate_limit_enabled", True):
            return False
        return remove_instance_rate_limit(
            str(self.config.get("nft_bin", "/usr/sbin/nft")),
            allocation_id,
            callback=lambda args: self._cmd(args, timeout=30, check=False),
        )

    def _choose_port(self) -> int:
        snapshot = self.state.snapshot()
        used = {
            int(value["ssh_port"])
            for value in snapshot["allocations"].values()
            if value.get("desired_state") != "TERMINATED"
            if value.get("ssh_port")
        }
        if not self.tailscale_ip:
            raise WorkloadError("tailscale_ip is not configured on agent")
        for port in range(self.port_min, self.port_max + 1):
            if port in used:
                continue
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                try:
                    probe.bind((self.tailscale_ip, port))
                    return port
                except OSError:
                    continue
        raise WorkloadError("no free instance SSH port in configured range")

    def _validate_port(self, port: int, allocation_id: str) -> None:
        if not (self.port_min <= port <= self.port_max):
            raise WorkloadError(
                f"assigned SSH port outside configured range: {port}"
            )
        if not self.tailscale_ip:
            raise WorkloadError("tailscale_ip is not configured on agent")
        snapshot = self.state.snapshot()
        for other_allocation, value in snapshot["allocations"].items():
            if other_allocation == allocation_id:
                continue
            if value.get("desired_state") == "TERMINATED":
                continue
            if value.get("ssh_port") and int(value["ssh_port"]) == port:
                raise WorkloadError(
                    f"SSH port {port} is already claimed by {other_allocation}"
                )
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                probe.bind((self.tailscale_ip, port))
            except OSError as error:
                raise WorkloadError(
                    f"assigned SSH port {port} is unavailable"
                ) from error

    def _prepare_runtime(
        self,
        paths: dict[str, str],
        ssh_public_key: str,
        env: dict[str, str],
        instance_id: str,
    ) -> str:
        runtime = Path(paths["runtime_dir"])
        runtime.mkdir(mode=0o700, exist_ok=True, parents=False)
        authorized = runtime / "authorized_keys"
        authorized.write_text(ssh_public_key.strip() + "\n", encoding="utf-8")
        os.chmod(authorized, 0o600)
        host_key = runtime / "ssh_host_ed25519_key"
        if not host_key.exists():
            self._cmd(
                [
                    "ssh-keygen",
                    "-q",
                    "-t",
                    "ed25519",
                    "-N",
                    "",
                    "-f",
                    str(host_key),
                ],
                timeout=30,
            )
            os.chmod(host_key, 0o600)
            os.chmod(runtime / "ssh_host_ed25519_key.pub", 0o644)
        entrypoint = runtime / "entrypoint.sh"
        entrypoint.write_text(ENTRYPOINT, encoding="utf-8")
        os.chmod(entrypoint, 0o755)
        session_wrapper = runtime / "ssh-session.sh"
        session_wrapper.write_text(SSH_SESSION_WRAPPER, encoding="utf-8")
        os.chmod(session_wrapper, 0o755)
        shim_source = Path(__file__).with_name("sshd_audit_compat.so")
        if not shim_source.is_file():
            raise WorkloadError("SSH audit compatibility shim is missing")
        shim_bytes = shim_source.read_bytes()
        if hashlib.sha256(shim_bytes).hexdigest() != SSH_AUDIT_SHIM_SHA256:
            raise WorkloadError("SSH audit compatibility shim checksum mismatch")
        shim = runtime / "sshd-audit-compat.so"
        shim.write_bytes(shim_bytes)
        os.chmod(shim, 0o644)
        root_home = runtime / "root-home"
        ssh_home = root_home / ".ssh"
        ssh_home.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(root_home, 0o700)
        os.chmod(ssh_home, 0o700)
        for cache_directory in (".cache", ".config", ".triton"):
            (root_home / cache_directory).mkdir(mode=0o700, exist_ok=True)
        environment = ssh_home / "environment"
        lines = [
            f"{key}={value}"
            for key, value in sorted(
                self._container_environment(env, instance_id).items()
            )
        ]
        environment.write_text("\n".join(lines) + "\n", encoding="utf-8")
        os.chmod(environment, 0o600)
        return self._ssh_host_key_fingerprint(runtime)

    @staticmethod
    def _ssh_host_key_fingerprint(runtime: Path) -> str:
        public_key = runtime / "ssh_host_ed25519_key.pub"
        try:
            parts = public_key.read_text(encoding="utf-8").strip().split()
        except OSError as error:
            raise WorkloadError("SSH host public key is unavailable") from error
        if len(parts) < 2 or parts[0] != "ssh-ed25519":
            raise WorkloadError("SSH host public key has an unexpected format")
        try:
            raw = base64.b64decode(parts[1], validate=True)
        except ValueError as error:
            raise WorkloadError("SSH host public key is malformed") from error
        digest = base64.b64encode(hashlib.sha256(raw).digest()).decode(
            "ascii"
        ).rstrip("=")
        return "SHA256:" + digest

    def _container_environment(
        self,
        env: dict[str, str] | None,
        instance_id: str,
    ) -> dict[str, str]:
        return {
            **CONTAINER_CACHE_ENV,
            **(env or {}),
            "CORESOME_INSTANCE_ID": instance_id,
        }

    def _container_run_args(
        self,
        spec: dict[str, Any],
        container_name: str,
        ssh_port: int,
    ) -> list[str]:
        paths = spec["paths"]
        args = [
            self.docker,
            "run",
            "-d",
            "--pull=never",
            "--name",
            container_name,
            "--hostname",
            container_name,
        ]
        for gpu_uuid in spec["gpu_uuids"]:
            args.extend(["--device", f"nvidia.com/gpu={gpu_uuid}"])
        args.extend(
            [
                "--cpus",
                str(spec["vcpus"]),
                "--memory",
                f"{spec['memory_mb']}m",
                "--memory-swap",
                f"{spec['memory_mb']}m",
                "--shm-size",
                f"{min(2048, max(256, len(spec['gpu_uuids']) * 512))}m",
                "--pids-limit",
                "512",
                "--oom-score-adj",
                "500",
                "--ulimit",
                "nofile=65536:65536",
                "--read-only",
                "--ipc",
                "private",
                "--cgroupns",
                "private",
                "--tmpfs",
                "/tmp:rw,size=64m,mode=1777",
                "--tmpfs",
                "/run:rw,size=16m,mode=755",
                "--tmpfs",
                "/root/.cache:rw,size=512m,mode=700,exec",
                "--tmpfs",
                "/root/.config:rw,size=64m,mode=700",
                "--tmpfs",
                "/root/.triton:rw,size=512m,mode=700,exec",
                "--mount",
                f"type=bind,src={paths['runtime_dir']},dst=/run/coresome,readonly",
                "--mount",
                f"type=bind,src={paths['runtime_dir']}/root-home,dst=/root,readonly",
                "--mount",
                f"type=bind,src={paths['workspace_mount']},dst=/workspace",
                "--network",
                self.network,
                "-p",
                f"{self.tailscale_ip}:{ssh_port}:22",
                "--cap-drop",
                "ALL",
            ]
        )
        for capability in CONTAINER_CAPABILITIES:
            args.extend(["--cap-add", capability])
        args.extend(
            [
                "--security-opt",
                "no-new-privileges=true",
                "--security-opt",
                "seccomp=builtin",
                "--security-opt",
                "apparmor=docker-default",
                "--restart",
                "no",
                "--log-driver",
                "local",
                "--log-opt",
                "max-size=10m",
                "--log-opt",
                "max-file=2",
                "--label",
                "coresome.managed=true",
                "--label",
                "coresome.kind=instance",
                "--label",
                f"coresome.instance.id={spec['instance_id']}",
                "--label",
                f"coresome.allocation.id={spec['allocation_id']}",
                "--label",
                f"coresome.gpu.uuids={','.join(spec['gpu_uuids'])}",
                "--label",
                f"coresome.image.id={spec.get('image_id') or spec['image']}",
                "--label",
                (
                    "coresome.security.profile="
                    + str(
                        spec.get("security_profile_version")
                        or CONTAINER_SECURITY_PROFILE
                    )
                ),
            ]
        )
        for key, value in sorted(
            self._container_environment(
                spec.get("env") or {},
                spec["instance_id"],
            ).items()
        ):
            args.extend(["--env", f"{key}={value}"])
        args.extend(
            [
                "--entrypoint",
                "/bin/sh",
                spec.get("image_id") or spec["image"],
                "-c",
                "exec /run/coresome/entrypoint.sh",
            ]
        )
        return args

    def _verify_signed_image(
        self,
        image: str,
        *,
        required: bool = False,
        sbom_required: bool = False,
    ) -> dict[str, Any]:
        require_signature = bool(
            required or self.config.get("image_signature_required", False)
        )
        if not require_signature:
            return {"required": False}
        if not SIGNED_IMAGE_RE.fullmatch(image):
            raise WorkloadError(
                "signed commercial images must be referenced by immutable digest"
            )
        cosign = Path(
            self.config.get(
                "cosign_bin",
                "/opt/coresome-security-tools/cosign",
            )
        )
        public_key = Path(
            self.config.get(
                "image_verification_key",
                "/etc/coresome-agent/image-signing.pub",
            )
        )
        registry_ca = Path(
            self.config.get(
                "registry_ca_file",
                "/etc/coresome-agent/registry-ca.crt",
            )
        )
        docker_config = Path(
            self.config.get(
                "registry_docker_config",
                "/etc/coresome-agent/registry-config/config.json",
            )
        )
        for required in (cosign, public_key, registry_ca, docker_config):
            try:
                available = required.is_file()
            except OSError:
                available = False
            if not available:
                raise WorkloadError(
                    f"signed-image verification dependency is missing: {required}"
                )
        environment = {
            **os.environ,
            "DOCKER_CONFIG": str(docker_config.parent),
            "SSL_CERT_FILE": str(registry_ca),
        }
        verification_timeout = float(
            self.config.get("image_verification_timeout_s", 300)
        )
        verify = run(
            [
                str(cosign),
                "verify",
                "--key",
                str(public_key),
                "--insecure-ignore-tlog=true",
                image,
            ],
            timeout=verification_timeout,
            env=environment,
        )
        if verify.returncode != 0:
            raise WorkloadError(
                "container image signature verification failed: "
                + redact(verify.stderr, 1000)
            )
        sbom_verified = False
        if sbom_required or self.config.get(
            "image_sbom_required", False
        ):
            attestation = run(
                [
                    str(cosign),
                    "verify-attestation",
                    "--key",
                    str(public_key),
                    "--insecure-ignore-tlog=true",
                    "--type",
                    "spdxjson",
                    image,
                ],
                timeout=verification_timeout,
                env=environment,
            )
            if attestation.returncode != 0:
                raise WorkloadError(
                    "container image SBOM attestation verification failed: "
                    + redact(attestation.stderr, 1000)
                )
            sbom_verified = True
        return {
            "required": True,
            "signature_verified": True,
            "sbom_verified": sbom_verified,
        }

    def _registry_client_environment(self) -> dict[str, str]:
        docker_config = Path(
            self.config.get(
                "registry_docker_config",
                "/etc/coresome-agent/registry-config/config.json",
            )
        )
        registry_ca = Path(
            self.config.get(
                "registry_ca_file",
                "/etc/coresome-agent/registry-ca.crt",
            )
        )
        if not docker_config.is_file() or not registry_ca.is_file():
            raise WorkloadError(
                "private registry client credentials or CA are unavailable"
            )
        return {
            **os.environ,
            "DOCKER_CONFIG": str(docker_config.parent),
            "SSL_CERT_FILE": str(registry_ca),
        }

    def _verify_runtime_ssh_profile(self, spec: dict[str, Any]) -> None:
        if spec.get("runtime_ssh_profile_version") != CONTAINER_SECURITY_PROFILE:
            return
        runtime = Path((spec.get("paths") or {}).get("runtime_dir") or "")
        if not runtime.is_dir():
            raise WorkloadError("SSH runtime directory is unavailable")
        try:
            entrypoint = (runtime / "entrypoint.sh").read_text(encoding="utf-8")
            wrapper = (runtime / "ssh-session.sh").read_text(encoding="utf-8")
            shim = (runtime / "sshd-audit-compat.so").read_bytes()
        except OSError as error:
            raise WorkloadError(
                "SSH runtime profile v3 files are incomplete"
            ) from error
        if entrypoint != ENTRYPOINT:
            raise WorkloadError("SSH entrypoint diverges from runtime profile v3")
        if wrapper != SSH_SESSION_WRAPPER:
            raise WorkloadError("SSH session wrapper diverges from profile v3")
        if hashlib.sha256(shim).hexdigest() != SSH_AUDIT_SHIM_SHA256:
            raise WorkloadError("SSH audit compatibility shim checksum mismatch")

    def _verify_container_security(
        self,
        container_name: str,
        spec: dict[str, Any],
    ) -> None:
        inspect = self._inspect_container(container_name)
        if inspect is None:
            raise WorkloadError("container disappeared during security verification")
        profile = str(
            spec.get("security_profile_version")
            or CONTAINER_SECURITY_PROFILE
        )
        if profile not in SUPPORTED_SECURITY_PROFILES:
            raise WorkloadError(
                f"unsupported customer security profile: {profile}"
            )
        labels = (inspect.get("Config") or {}).get("Labels") or {}
        if labels.get("coresome.security.profile") != profile:
            raise WorkloadError("container security profile label mismatch")
        image_id = inspect.get("Image")
        expected_image_id = spec.get("image_id")
        if expected_image_id and image_id != expected_image_id:
            raise WorkloadError(
                f"container image ID mismatch: {image_id} != {expected_image_id}"
            )
        host = inspect.get("HostConfig") or {}
        if host.get("Privileged"):
            raise WorkloadError("privileged customer container is forbidden")
        if host.get("Devices"):
            raise WorkloadError("direct host device mounts are forbidden; use CDI")
        if not host.get("ReadonlyRootfs"):
            raise WorkloadError("customer container root filesystem is writable")
        if host.get("Runtime") != "runc":
            raise WorkloadError("customer container must use the native runc runtime")
        if host.get("IpcMode") != "private":
            raise WorkloadError("customer IPC namespace is not private")
        if host.get("CgroupnsMode") != "private":
            raise WorkloadError("customer cgroup namespace is not private")
        if host.get("PidMode") == "host":
            raise WorkloadError("host PID namespace is forbidden")
        if host.get("UsernsMode") == "host" or host.get("UTSMode") == "host":
            raise WorkloadError("host user/UTS namespace is forbidden")
        if host.get("NetworkMode") != self.network:
            raise WorkloadError("customer container network mismatch")
        if host.get("Memory") != int(spec["memory_mb"]) * 1024 * 1024:
            raise WorkloadError("customer memory limit mismatch")
        if host.get("MemorySwap") != int(spec["memory_mb"]) * 1024 * 1024:
            raise WorkloadError("customer swap limit mismatch")
        if host.get("NanoCpus") != int(spec["vcpus"]) * 1_000_000_000:
            raise WorkloadError("customer CPU limit mismatch")
        if host.get("PidsLimit") != 512:
            raise WorkloadError("customer PID limit mismatch")
        if host.get("OomScoreAdj") != 500:
            raise WorkloadError("customer OOM priority mismatch")
        tmpfs = host.get("Tmpfs") or {}
        for destination, expected in {
            "/tmp": "size=64m",
            "/run": "size=16m",
            "/root/.cache": "size=512m",
            "/root/.config": "size=64m",
            "/root/.triton": "size=512m",
        }.items():
            options = str(tmpfs.get(destination) or "")
            if expected not in options:
                raise WorkloadError(
                    f"customer tmpfs limit missing at {destination}"
                )
        capabilities = {
            str(value).removeprefix("CAP_")
            for value in host.get("CapAdd") or []
        }
        if capabilities != set(CONTAINER_CAPABILITIES):
            raise WorkloadError("customer capability set diverges from policy")
        security_options = set(host.get("SecurityOpt") or [])
        required_security = {
            "no-new-privileges=true",
            "seccomp=builtin",
            "apparmor=docker-default",
        }
        if not required_security.issubset(security_options):
            raise WorkloadError("required seccomp/AppArmor/no-new-privileges policy missing")
        mounts = {
            mount.get("Destination"): mount
            for mount in inspect.get("Mounts") or []
            if isinstance(mount, dict)
        }
        expected_mounts = {
            "/run/coresome": False,
            "/root": False,
            "/workspace": True,
        }
        for destination, writable in expected_mounts.items():
            mount = mounts.get(destination)
            if mount is None or bool(mount.get("RW")) != writable:
                raise WorkloadError(
                    f"customer mount policy mismatch at {destination}"
                )
        if any(
            destination not in expected_mounts
            and not str(destination).startswith("/root/.cache")
            and not str(destination).startswith("/root/.config")
            for destination in mounts
        ):
            raise WorkloadError("unexpected customer bind/volume mount")
        self._verify_runtime_ssh_profile(spec)

    def _verify_container_gpus(
        self, container_name: str, gpu_uuids: list[str]
    ) -> list[str]:
        output = self._docker(
            "exec",
            container_name,
            "nvidia-smi",
            "--query-gpu=uuid",
            "--format=csv,noheader",
            timeout=30,
        ).stdout
        visible = sorted(line.strip() for line in output.splitlines() if line.strip())
        expected = sorted(gpu_uuids)
        if visible != expected:
            raise WorkloadError(
                f"container GPU visibility mismatch: expected={expected} visible={visible}"
            )
        return visible

    def _wait_ssh(self, port: int, timeout: float | None = None) -> float:
        deadline = time.monotonic() + float(
            timeout or self.config.get("ssh_ready_timeout_s", 45)
        )
        started = time.monotonic()
        while time.monotonic() < deadline:
            try:
                with socket.create_connection(
                    (self.tailscale_ip, port), timeout=1
                ):
                    return time.monotonic() - started
            except OSError:
                time.sleep(0.25)
        raise WorkloadError(f"SSH port did not become ready: {port}")

    def _verify_ssh_session(
        self,
        port: int,
        runtime_dir: str,
    ) -> float:
        """Validate an authenticated PTY session, not just a TCP listener."""
        runtime = Path(runtime_dir)
        authorized = runtime / "authorized_keys"
        if not authorized.is_file():
            raise WorkloadError("SSH authorized_keys file is unavailable")
        original_authorized = authorized.read_bytes()
        ssh_keygen = str(
            self.config.get("ssh_keygen_bin", "/usr/bin/ssh-keygen")
        )
        ssh_client = str(self.config.get("ssh_client_bin", "/usr/bin/ssh"))
        timeout = max(
            5.0,
            min(float(self.config.get("ssh_session_timeout_s", 20)), 60.0),
        )
        started = time.monotonic()
        try:
            with tempfile.TemporaryDirectory(
                prefix="coresome-ssh-probe-"
            ) as temporary:
                private_key = Path(temporary) / "probe_ed25519"
                generated = run(
                    [
                        ssh_keygen,
                        "-q",
                        "-t",
                        "ed25519",
                        "-N",
                        "",
                        "-C",
                        "coresome-readiness-probe",
                        "-f",
                        str(private_key),
                    ],
                    timeout=15,
                )
                if generated.returncode != 0:
                    raise WorkloadError(
                        "failed to generate SSH readiness probe key"
                    )
                public_key = Path(str(private_key) + ".pub").read_text(
                    encoding="utf-8"
                ).strip()
                separator = b"" if original_authorized.endswith(b"\n") else b"\n"
                authorized.write_bytes(
                    original_authorized
                    + separator
                    + public_key.encode("utf-8")
                    + b"\n"
                )
                os.chmod(authorized, 0o600)
                result = run(
                    [
                        ssh_client,
                        "-tt",
                        "-p",
                        str(port),
                        "-i",
                        str(private_key),
                        "-o",
                        "IdentitiesOnly=yes",
                        "-o",
                        "BatchMode=yes",
                        "-o",
                        "PreferredAuthentications=publickey",
                        "-o",
                        "PasswordAuthentication=no",
                        "-o",
                        "KbdInteractiveAuthentication=no",
                        "-o",
                        "ClearAllForwardings=yes",
                        "-o",
                        "ConnectTimeout=5",
                        "-o",
                        "StrictHostKeyChecking=no",
                        "-o",
                        "GlobalKnownHostsFile=/dev/null",
                        "-o",
                        "UserKnownHostsFile=/dev/null",
                        "-o",
                        "LogLevel=ERROR",
                        f"root@{self.tailscale_ip}",
                        "/usr/bin/printf CORESOME_SSH_SESSION_OK",
                    ],
                    input_text="",
                    timeout=timeout,
                )
        except WorkloadError:
            raise
        except Exception as error:
            raise WorkloadError(
                f"authenticated SSH PTY session validation failed: {error}"
            ) from error
        finally:
            authorized.write_bytes(original_authorized)
            os.chmod(authorized, 0o600)
        combined = (result.stdout or "") + "\n" + (result.stderr or "")
        if (
            result.returncode != 0
            or "CORESOME_SSH_SESSION_OK" not in result.stdout
        ):
            detail = redact(combined, 300).strip().replace("\n", " ")
            raise WorkloadError(
                "authenticated SSH PTY session validation failed"
                + (f": {detail}" if detail else "")
            )
        return time.monotonic() - started

    @_serialized_lifecycle
    def provision_instance(self, payload: dict[str, Any]) -> dict[str, Any]:
        allocation_id = str(payload["allocation_id"])
        instance_id = str(payload["instance_id"])
        fence_token = str(payload["fence_token"])
        gpu_uuids = sorted(set(payload["gpu_uuids"]))
        record = self.state.allocation(allocation_id)
        if not record:
            raise WorkloadError("allocation is not prepared locally")
        if record.get("fence_token") != fence_token:
            raise WorkloadError("stale fence token")
        if sorted(record.get("gpu_uuids", [])) != gpu_uuids:
            raise WorkloadError("allocated GPU UUID set mismatch")
        if not record.get("prepared"):
            raise WorkloadError("GPUs have not been released before provisioning")
        if not self.tailscale_ip:
            raise WorkloadError("tailscale_ip is not configured")

        started = time.monotonic()
        container_name = self._container_name(instance_id)
        existing_container = self._docker(
            "container", "inspect", container_name, check=False, timeout=15
        )
        if existing_container.returncode == 0:
            inspect = self._docker(
                "inspect",
                "-f",
                "{{.State.Running}}|{{.State.Status}}",
                container_name,
                timeout=15,
            ).stdout.strip()
            if inspect.endswith("|running"):
                self._verify_container_gpus(container_name, gpu_uuids)
                rate_policy = self._ensure_instance_rate_limit(
                    allocation_id,
                    container_name,
                )
                provision_spec = record.get("provision_spec") or {}
                if provision_spec.get("security_profile_version") in (
                    SUPPORTED_SECURITY_PROFILES
                ):
                    self._verify_container_security(
                        container_name,
                        provision_spec,
                    )
                port = int(record["ssh_port"])
                ssh_ready = self._wait_ssh(port)
                try:
                    ssh_session = self._verify_ssh_session(
                        port,
                        str(
                            (provision_spec.get("paths") or {}).get(
                                "runtime_dir"
                            )
                            or ""
                        ),
                    )
                except WorkloadError:
                    ssh_session = None
                if ssh_session is not None:
                    runtime_dir = str(
                        (provision_spec.get("paths") or {}).get("runtime_dir")
                        or ""
                    )
                    return {
                        "ready_at": utc_now(),
                        "ssh_host": self.tailscale_ip,
                        "ssh_port": port,
                        "ssh_host_key_fingerprint": (
                            self._ssh_host_key_fingerprint(
                                Path(runtime_dir)
                            )
                        ),
                        "container_name": container_name,
                        "container_id": existing_container.stdout.split()[0],
                        "image_cached": True,
                        "rate_limit": rate_policy,
                        "gpu_uuids": gpu_uuids,
                        "latencies_s": {
                            "idempotent": True,
                            "ssh_ready": ssh_ready,
                            "ssh_session": ssh_session,
                        },
                    }
                # An in-flight pre-v3 container cannot satisfy the
                # authenticated SSH readiness contract. Recreate it while
                # retaining its encrypted workspace and exact GPU claim.
                self._docker("rm", "-f", container_name, check=False, timeout=30)
            self._docker("rm", "-f", container_name, check=False, timeout=30)

        before_containers, before_limits = self._unaffected_snapshot(gpu_uuids)
        self._ensure_network()
        template_qualification = payload.get("template_qualification") or {}
        signature_required = bool(
            template_qualification.get("signature_required", False)
        )
        sbom_required = bool(
            template_qualification.get("sbom_required", False)
        )
        image_verification = self._verify_signed_image(
            payload["image"],
            required=signature_required,
            sbom_required=sbom_required,
        )

        image_started = time.monotonic()
        cached = (
            self._docker(
                "image", "inspect", payload["image"], check=False, timeout=20
            ).returncode
            == 0
        )
        if not cached:
            self._docker(
                "pull",
                payload["image"],
                timeout=float(self.config.get("image_pull_timeout_s", 1800)),
                env=(
                    self._registry_client_environment()
                    if image_verification.get("required")
                    else None
                ),
            )
        image_id = self._docker(
            "image",
            "inspect",
            "--format",
            "{{.Id}}",
            payload["image"],
            timeout=20,
        ).stdout.strip()
        if not IMAGE_ID_RE.fullmatch(image_id):
            raise WorkloadError("cached image did not resolve to a SHA-256 ID")
        self._validate_template_qualification(
            template_qualification,
            gpu_uuids,
            image_id,
            payload["image"],
        )
        image_time = time.monotonic() - image_started

        paths = record.get("paths") or self.storage.paths(
            instance_id, allocation_id
        )
        port = int(
            payload.get("ssh_port")
            or record.get("ssh_port")
            or self._choose_port()
        )
        if record.get("ssh_port") and int(record["ssh_port"]) != port:
            raise WorkloadError("assigned SSH port does not match local claim")
        spec = {
            "instance_id": instance_id,
            "allocation_id": allocation_id,
            "fence_token": fence_token,
            "image": payload["image"],
            "image_id": image_id,
            "image_verification": image_verification,
            "template_qualification": template_qualification,
            "security_profile_version": CONTAINER_SECURITY_PROFILE,
            "runtime_ssh_profile_version": CONTAINER_SECURITY_PROFILE,
            "gpu_uuids": gpu_uuids,
            "vcpus": int(payload["vcpus"]),
            "memory_mb": int(payload["memory_mb"]),
            "disk_gb": int(payload.get("storage_gb", payload.get("disk_gb", 40))),
            "storage_bytes": int(payload["storage_bytes"]),
            "ssh_public_key": payload["ssh_public_key"],
            "env": payload.get("env") or {},
            "paths": paths,
        }
        record.update(
            {
                "paths": paths,
                "ssh_port": port,
                "provision_spec": spec,
                "container_name": container_name,
                "updated_at": utc_now(),
            }
        )
        self.state.put_allocation(allocation_id, record)

        workspace_started = time.monotonic()
        attachment = self.storage.prepare(
            instance_id,
            allocation_id,
            int(payload["storage_bytes"]),
        )
        storage_record = self.storage.as_record(attachment)
        paths = {
            "instance_dir": attachment.instance_dir,
            "runtime_dir": attachment.runtime_dir,
            "workspace_mount": attachment.mount_path,
            "workspace_image": attachment.backend_state["workspace_image"],
            "workspace_key": attachment.backend_state["workspace_key"],
            "mapper": attachment.backend_state["mapper"],
        }
        record["storage"] = storage_record
        record["paths"] = paths
        record["provision_spec"]["paths"] = paths
        self.state.put_allocation(allocation_id, record)
        ssh_host_key_fingerprint = self._prepare_runtime(
            paths,
            payload["ssh_public_key"],
            payload.get("env") or {},
            instance_id,
        )
        workspace_time = time.monotonic() - workspace_started

        create_started = time.monotonic()
        args = self._container_run_args(spec, container_name, port)
        try:
            container_id = self._cmd(
                args, timeout=180
            ).stdout.strip()
            create_time = time.monotonic() - create_started
            verify_started = time.monotonic()
            rate_policy = self._ensure_instance_rate_limit(
                allocation_id,
                container_name,
            )
            visible = self._verify_container_gpus(
                container_name, gpu_uuids
            )
            self._verify_container_security(container_name, spec)
            verify_time = time.monotonic() - verify_started
            ssh_ready = self._wait_ssh(port)
            ssh_session = self._verify_ssh_session(
                port,
                str(paths["runtime_dir"]),
            )
            unaffected = self._verify_unaffected(
                before_containers, before_limits, gpu_uuids
            )
        except Exception:
            self._docker("rm", "-f", container_name, check=False, timeout=30)
            raise

        ready_at = utc_now()
        total = time.monotonic() - started
        result = {
            "ready_at": ready_at,
            "ssh_host": self.tailscale_ip,
            "ssh_port": port,
            "ssh_host_key_fingerprint": ssh_host_key_fingerprint,
            "container_name": container_name,
            "container_id": container_id,
            "image_cached": cached,
            "image_id": image_id,
            "rate_limit": rate_policy,
            "gpu_uuids": visible,
            "latencies_s": {
                "image_pull": image_time,
                "workspace": workspace_time,
                "container_create": create_time,
                "gpu_verify": verify_time,
                "ssh_ready": ssh_ready,
                "ssh_session": ssh_session,
                "provision_total": total,
            },
            **unaffected,
        }
        record["desired_state"] = "RUNNING"
        record["provision_result"] = result
        record["container_id"] = container_id
        record["updated_at"] = ready_at
        self.state.put_allocation(allocation_id, record)
        return result

    def _inspect_container(self, name: str) -> dict[str, Any] | None:
        result = self._docker(
            "inspect", name, check=False, timeout=15
        )
        if result.returncode != 0:
            return None
        try:
            return json.loads(result.stdout)[0]
        except (json.JSONDecodeError, IndexError):
            return None

    @_serialized_lifecycle
    def stop_instance(self, payload: dict[str, Any]) -> dict[str, Any]:
        allocation_id = str(payload["allocation_id"])
        record = self.state.allocation(allocation_id)
        if not record or record.get("fence_token") != payload.get("fence_token"):
            raise WorkloadError("stale or unknown allocation")
        container = record.get("container_name") or self._container_name(
            record["instance_id"]
        )
        self.state.set_desired_state(allocation_id, "STOPPED")
        before_containers, before_limits = self._unaffected_snapshot(
            record["gpu_uuids"], exclude_names={container}
        )
        started = time.monotonic()
        if self._inspect_container(container):
            self._docker("stop", "--time", "20", container, timeout=40)
        self._remove_instance_rate_limit(allocation_id)
        unaffected = self._verify_unaffected(
            before_containers, before_limits, record["gpu_uuids"]
        )
        return {
            "stopped_at": utc_now(),
            "latencies_s": {"stop_total": time.monotonic() - started},
            **unaffected,
        }

    @_serialized_lifecycle
    def start_instance(self, payload: dict[str, Any]) -> dict[str, Any]:
        allocation_id = str(payload["allocation_id"])
        record = self.state.allocation(allocation_id)
        if not record or record.get("fence_token") != payload.get("fence_token"):
            raise WorkloadError("stale or unknown allocation")
        container = record.get("container_name") or self._container_name(
            record["instance_id"]
        )
        self.state.set_desired_state(allocation_id, "RUNNING")
        before_containers, before_limits = self._unaffected_snapshot(
            record["gpu_uuids"], exclude_names={container}
        )
        started = time.monotonic()
        provision_spec = record.get("provision_spec") or {}
        paths = record.get("paths") or provision_spec.get("paths") or {}
        if not paths.get("runtime_dir") or not provision_spec.get("ssh_public_key"):
            raise WorkloadError("instance runtime metadata is incomplete")
        ssh_host_key_fingerprint = self._prepare_runtime(
            paths,
            provision_spec["ssh_public_key"],
            provision_spec.get("env") or {},
            record["instance_id"],
        )
        provision_spec["runtime_ssh_profile_version"] = (
            CONTAINER_SECURITY_PROFILE
        )
        record["provision_spec"] = provision_spec
        self.state.put_allocation(allocation_id, record)
        self._docker("start", container, timeout=30)
        rate_policy = self._ensure_instance_rate_limit(
            allocation_id,
            container,
        )
        if provision_spec.get("security_profile_version") in (
            SUPPORTED_SECURITY_PROFILES
        ):
            self._verify_container_security(container, provision_spec)
        visible = self._verify_container_gpus(
            container, record["gpu_uuids"]
        )
        inspect = self._inspect_container(container)
        if inspect:
            self._validate_template_qualification(
                provision_spec.get("template_qualification"),
                list(record["gpu_uuids"]),
                str(inspect.get("Image") or ""),
                str(provision_spec.get("image") or ""),
            )
        port = int(record["ssh_port"])
        ssh_ready = self._wait_ssh(port)
        ssh_session = self._verify_ssh_session(
            port,
            str(paths["runtime_dir"]),
        )
        if visible != sorted(record["gpu_uuids"]):
            raise WorkloadError("started container has wrong GPU set")
        unaffected = self._verify_unaffected(
            before_containers, before_limits, record["gpu_uuids"]
        )
        return {
            "started_at": utc_now(),
            "ssh_host": self.tailscale_ip,
            "ssh_port": port,
            "ssh_host_key_fingerprint": ssh_host_key_fingerprint,
            "rate_limit": rate_policy,
            "latencies_s": {
                "start_total": time.monotonic() - started,
                "ssh_ready": ssh_ready,
                "ssh_session": ssh_session,
            },
            **unaffected,
        }

    def container_logs(self, payload: dict[str, Any]) -> dict[str, Any]:
        container = payload.get("container_name")
        if not container:
            allocation = self.state.allocation(str(payload.get("allocation_id") or ""))
            container = allocation.get("container_name") if allocation else None
        if not container:
            raise WorkloadError("instance has no container")
        tail = max(1, min(int(payload.get("tail") or 200), 2000))
        result = self._docker(
            "logs", "--tail", str(tail), container, check=False, timeout=30
        )
        text = (result.stdout + result.stderr)[-262144:]
        return {"logs": redact(text, 262144)}

    def _cleanup_provider_objects(self, record: dict[str, Any]) -> None:
        container = record.get("container_name") or self._container_name(
            record["instance_id"]
        )
        if self._inspect_container(container):
            self._docker("rm", "-f", container, timeout=60)
        self._remove_instance_rate_limit(record["allocation_id"])
        attachment = record.get("storage")
        if attachment:
            self.storage.remove(attachment)
        else:
            paths = record.get("paths") or self.storage.paths(
                record["instance_id"], record["allocation_id"]
            )
            self.storage.remove({"backend_state": paths})

    def _start_mining_independent(
        self, gpu_uuids: list[str]
    ) -> tuple[bool, dict[str, Any]]:
        started = time.monotonic()
        if not gpu_uuids:
            return True, {
                "mining_recovery_s": 0.0,
                "mining_recovered_by_gpu": {},
            }

        def start_one(gpu_uuid: str) -> None:
            self._cmd(
                [
                    "systemctl",
                    "unmask",
                    "--runtime",
                    f"coresome-miner@{gpu_uuid}.service",
                ],
                timeout=30,
                check=False,
            )
            self._cmd(
                [self.miner_cli, "start", gpu_uuid],
                timeout=60,
            )

        with concurrent.futures.ThreadPoolExecutor(
            max_workers=min(4, len(gpu_uuids))
        ) as pool:
            futures = [pool.submit(start_one, uuid) for uuid in gpu_uuids]
            for future in futures:
                future.result()

        deadline = time.monotonic() + float(
            self.config.get("mining_recovery_timeout_s", 75)
        )
        recovered: dict[str, bool] = {uuid: False for uuid in gpu_uuids}
        while time.monotonic() < deadline:
            try:
                status = json.loads(
                    Path("/run/coresome/gpu-status.json").read_text(
                        encoding="utf-8"
                    )
                )
                entries = {gpu["uuid"]: gpu for gpu in status.get("gpus", [])}
            except (FileNotFoundError, json.JSONDecodeError, OSError):
                entries = {}
            for gpu_uuid in gpu_uuids:
                entry = entries.get(gpu_uuid, {})
                if (
                    entry.get("service_active") == "active"
                    and entry.get("container_status") != "stopped"
                ):
                    recovered[gpu_uuid] = True
            if all(recovered.values()):
                break
            time.sleep(0.5)
        elapsed = time.monotonic() - started
        return all(recovered.values()), {
            "mining_recovery_s": elapsed,
            "mining_recovered_by_gpu": recovered,
        }

    @_serialized_lifecycle
    def cleanup_allocation(
        self, payload: dict[str, Any], *, terminated: bool
    ) -> dict[str, Any]:
        allocation_id = str(payload["allocation_id"])
        record = self.state.allocation(allocation_id)
        if (
            record
            and payload.get("fence_token")
            and record.get("fence_token") != payload.get("fence_token")
        ):
            raise WorkloadError("stale fence token for cleanup")
        gpu_uuids = sorted(
            set(
                payload.get("gpu_uuids")
                or (record.get("gpu_uuids") if record else [])
                or []
            )
        )
        if not gpu_uuids:
            raise WorkloadError("cleanup has no GPU UUIDs")
        target_container = (
            record.get("container_name")
            if record
            else self._container_name(payload.get("instance_id", "missing"))
        )
        before_containers, before_limits = self._unaffected_snapshot(
            gpu_uuids,
            exclude_names={target_container} if target_container else set(),
        )
        started = time.monotonic()
        if record:
            self.state.set_desired_state(allocation_id, "TERMINATED")
            self._cleanup_provider_objects(record)
            self.state.remove_allocation(allocation_id)
        else:
            # Retry after a crash may find local claims already removed.
            for gpu_uuid in gpu_uuids:
                owner = self.state.claim_owner(gpu_uuid)
                if owner and owner != allocation_id:
                    raise WorkloadError(
                        f"GPU {gpu_uuid} belongs to another local allocation"
                    )
        cleanup_s = time.monotonic() - started
        mining_started = time.monotonic()
        restart_map = payload.get("restart_mining_by_gpu")
        if not isinstance(restart_map, dict) and record:
            restart_map = record.get("restart_mining_by_gpu")
        if isinstance(restart_map, dict):
            restart_uuids = sorted(
                gpu_uuid
                for gpu_uuid in gpu_uuids
                if bool(restart_map.get(gpu_uuid))
            )
        else:
            restart_uuids = (
                list(gpu_uuids)
                if bool(payload.get("restart_mining", True))
                else []
            )
        for gpu_uuid in sorted(set(gpu_uuids) - set(restart_uuids)):
            self._cmd(
                [
                    "systemctl",
                    "unmask",
                    "--runtime",
                    f"coresome-miner@{gpu_uuid}.service",
                ],
                timeout=30,
                check=False,
            )
        mining_recovered, mining_detail = self._start_mining_independent(
            restart_uuids
        )
        mining_recovery_s = time.monotonic() - mining_started
        unaffected = self._verify_unaffected(
            before_containers, before_limits, gpu_uuids
        )
        return {
            "terminated_at": utc_now(),
            "mining_recovered": mining_recovered,
            "mining_started_by_gpu": {
                gpu_uuid: bool(
                    gpu_uuid in restart_uuids
                    and mining_detail.get("mining_recovered_by_gpu", {}).get(
                        gpu_uuid
                    )
                )
                for gpu_uuid in gpu_uuids
            },
            "gpu_uuids": gpu_uuids,
            "latencies_s": {
                "cleanup": cleanup_s,
                "mining_recovery": mining_recovery_s,
                "total": time.monotonic() - started,
            },
            **mining_detail,
            **unaffected,
        }

    def terminate_instance(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self.cleanup_allocation(payload, terminated=True)

    @_serialized_lifecycle
    def ensure_miners_disabled_for_claims(self) -> None:
        snapshot = self.state.snapshot()
        for gpu_uuid in snapshot["gpu_claims"]:
            miner = self._miner_container(gpu_uuid)
            unit = f"coresome-miner@{gpu_uuid}.service"
            enabled = self._cmd(
                ["systemctl", "is-enabled", unit],
                timeout=15,
                check=False,
            ).stdout.strip()
            if self._inspect_container(miner) or enabled in {
                "enabled",
                "enabled-runtime",
            }:
                self._cmd(
                    ["systemctl", "unmask", "--runtime", unit],
                    timeout=30,
                    check=False,
                )
                self._cmd([self.miner_cli, "stop", gpu_uuid], timeout=75)
                enabled = self._cmd(
                    ["systemctl", "is-enabled", unit],
                    timeout=15,
                    check=False,
                ).stdout.strip()
            if enabled != "masked":
                self._cmd(
                    ["systemctl", "mask", "--runtime", unit],
                    timeout=30,
                )

    @_serialized_lifecycle
    def reconcile_local(self) -> dict[str, Any]:
        """Restore local customer workloads without touching mining outside claims."""
        snapshot = self.state.snapshot()
        report: dict[str, Any] = {"running": [], "stopped": [], "errors": []}
        self.ensure_miners_disabled_for_claims()
        if any(
            record.get("desired_state") == "RUNNING"
            for record in snapshot["allocations"].values()
        ):
            self._ensure_network()
        for allocation_id, record in snapshot["allocations"].items():
            desired = record.get("desired_state")
            container = record.get("container_name") or self._container_name(
                record["instance_id"]
            )
            try:
                if desired == "TERMINATED":
                    self._cleanup_provider_objects(record)
                    self.state.remove_allocation(allocation_id)
                    restart_map = record.get("restart_mining_by_gpu") or {}
                    restart_uuids = [
                        gpu_uuid
                        for gpu_uuid in record["gpu_uuids"]
                        if not isinstance(restart_map, dict)
                        or bool(restart_map.get(gpu_uuid, True))
                    ]
                    for gpu_uuid in set(record["gpu_uuids"]) - set(
                        restart_uuids
                    ):
                        self._cmd(
                            [
                                "systemctl",
                                "unmask",
                                "--runtime",
                                f"coresome-miner@{gpu_uuid}.service",
                            ],
                            timeout=30,
                            check=False,
                        )
                    self._start_mining_independent(restart_uuids)
                    continue
                if record.get("storage") or (
                    record.get("provision_spec") or {}
                ).get("storage_bytes"):
                    spec = record.get("provision_spec") or {}
                    capacity = int(
                        spec.get("storage_bytes")
                        or record.get("storage_bytes")
                        or (record.get("storage") or {}).get(
                            "capacity_bytes", 0
                        )
                    )
                    attachment = self.storage.prepare(
                        record["instance_id"],
                        allocation_id,
                        capacity,
                    )
                    record["storage"] = self.storage.as_record(attachment)
                    record["paths"] = {
                        **((record.get("paths") or {})),
                        "instance_dir": attachment.instance_dir,
                        "runtime_dir": attachment.runtime_dir,
                        "workspace_mount": attachment.mount_path,
                    }
                    if record.get("provision_spec"):
                        record["provision_spec"]["paths"] = record["paths"]
                    self.state.put_allocation(allocation_id, record)
                inspect = self._inspect_container(container)
                if desired == "STOPPED":
                    if inspect and inspect.get("State", {}).get("Running"):
                        self._docker("stop", "--time", "20", container)
                    report["stopped"].append(allocation_id)
                    continue
                if inspect:
                    spec = record.get("provision_spec") or {}
                    if not inspect.get("State", {}).get("Running"):
                        self._prepare_runtime(
                            record["paths"],
                            spec["ssh_public_key"],
                            spec.get("env") or {},
                            record["instance_id"],
                        )
                        spec["runtime_ssh_profile_version"] = (
                            CONTAINER_SECURITY_PROFILE
                        )
                        record["provision_spec"] = spec
                        self.state.put_allocation(allocation_id, record)
                        self._docker("start", container, timeout=30)
                    self._ensure_instance_rate_limit(
                        allocation_id,
                        container,
                    )
                    if spec.get("security_profile_version") in (
                        SUPPORTED_SECURITY_PROFILES
                    ):
                        self._verify_container_security(container, spec)
                    port = int(record["ssh_port"])
                    self._wait_ssh(port)
                    if (
                        spec.get("runtime_ssh_profile_version")
                        == CONTAINER_SECURITY_PROFILE
                    ):
                        self._verify_ssh_session(
                            port,
                            str(record["paths"]["runtime_dir"]),
                        )
                    report["running"].append(allocation_id)
                elif record.get("provision_spec"):
                    spec = record["provision_spec"]
                    port = int(record["ssh_port"])
                    self._prepare_runtime(
                        record["paths"],
                        spec["ssh_public_key"],
                        spec.get("env") or {},
                        record["instance_id"],
                    )
                    spec["runtime_ssh_profile_version"] = (
                        CONTAINER_SECURITY_PROFILE
                    )
                    record["provision_spec"] = spec
                    self.state.put_allocation(allocation_id, record)
                    args = self._container_run_args(spec, container, port)
                    self._docker(*args[1:], timeout=180)
                    self._ensure_instance_rate_limit(
                        allocation_id,
                        container,
                    )
                    self._verify_container_gpus(
                        container, record["gpu_uuids"]
                    )
                    self._verify_container_security(container, spec)
                    self._wait_ssh(port)
                    self._verify_ssh_session(
                        port,
                        str(record["paths"]["runtime_dir"]),
                    )
                    report["running"].append(allocation_id)
                else:
                    report["errors"].append(
                        {
                            "allocation_id": allocation_id,
                            "error": "allocation has no container or provision_spec",
                        }
                    )
            except Exception as error:
                report["errors"].append(
                    {"allocation_id": allocation_id, "error": str(error)}
                )
        return report

    @_serialized_lifecycle
    def reconcile_running_containers(self) -> dict[str, Any]:
        report: dict[str, Any] = {"restarted": [], "errors": []}
        snapshot = self.state.snapshot()
        if any(
            record.get("desired_state") == "RUNNING"
            for record in snapshot["allocations"].values()
        ):
            try:
                self._ensure_network()
            except Exception as error:
                report["errors"].append(
                    {"allocation_id": "*", "error": str(error)}
                )
                return report
        for allocation_id, record in snapshot["allocations"].items():
            if record.get("desired_state") != "RUNNING":
                continue
            container = record.get("container_name")
            if not container:
                continue
            try:
                inspect = self._inspect_container(container)
                if inspect and inspect.get("State", {}).get("Running"):
                    self._ensure_instance_rate_limit(
                        allocation_id,
                        container,
                    )
                    continue
                storage_record = record.get("storage")
                if storage_record:
                    mount = Path(storage_record["mount_path"])
                    if not mount.is_mount():
                        attachment = self.storage.prepare(
                            record["instance_id"],
                            allocation_id,
                            int(storage_record["capacity_bytes"]),
                        )
                        record["storage"] = self.storage.as_record(attachment)
                        record["paths"]["workspace_mount"] = attachment.mount_path
                        self.state.put_allocation(allocation_id, record)
                if inspect:
                    self._docker("start", container, timeout=30)
                elif record.get("provision_spec"):
                    spec = record["provision_spec"]
                    self._prepare_runtime(
                        record["paths"],
                        spec["ssh_public_key"],
                        spec.get("env") or {},
                        record["instance_id"],
                    )
                    args = self._container_run_args(
                        spec, container, int(record["ssh_port"])
                    )
                    self._docker(*args[1:], timeout=180)
                else:
                    continue
                report["restarted"].append(allocation_id)
            except Exception as error:
                report["errors"].append(
                    {"allocation_id": allocation_id, "error": str(error)}
                )
        return report

    def collect_instance_metrics(self) -> list[dict[str, Any]]:
        snapshot = self.state.snapshot()
        metrics: list[dict[str, Any]] = []
        for record in snapshot["allocations"].values():
            container = record.get("container_name")
            if not container:
                continue
            inspect = self._inspect_container(container)
            running = bool(inspect and inspect.get("State", {}).get("Running"))
            container_state = (
                inspect.get("State", {}).get("Status")
                if inspect
                else "missing"
            )
            cpu_percent = None
            memory_mb = None
            pids = None
            network_rx_bytes = None
            network_tx_bytes = None
            block_read_bytes = None
            block_write_bytes = None
            if running:
                stats = self._docker(
                    "stats",
                    "--no-stream",
                    "--format",
                    "{{.CPUPerc}}|{{.MemUsage}}|{{.PIDs}}|{{.NetIO}}|{{.BlockIO}}",
                    container,
                    check=False,
                    timeout=20,
                ).stdout.strip()
                parts = stats.split("|")
                if len(parts) == 5:
                    cpu_percent = float(parts[0].rstrip("%") or 0)
                    match = re.match(
                        r"([0-9.]+)([KMG]i?B)", parts[1].split("/")[0].strip()
                    )
                    if match:
                        amount = float(match.group(1))
                        unit = match.group(2)
                        factor = {
                            "B": 1 / 1024**2,
                            "KiB": 1 / 1024,
                            "MiB": 1,
                            "GiB": 1024,
                            "KB": 1 / 1000,
                            "MB": 1,
                            "GB": 1000,
                        }.get(unit)
                        if factor:
                            memory_mb = amount * factor
                    pids = int(parts[2] or 0)
                    network = parts[3].split("/")
                    if len(network) == 2:
                        network_rx_bytes = _size_to_bytes(network[0])
                        network_tx_bytes = _size_to_bytes(network[1])
                    block = parts[4].split("/")
                    if len(block) == 2:
                        block_read_bytes = _size_to_bytes(block[0])
                        block_write_bytes = _size_to_bytes(block[1])
            storage_used_bytes = (
                self.storage.usage_bytes(record["storage"])
                if record.get("storage")
                else 0
            )
            metrics.append(
                {
                    "instance_id": record["instance_id"],
                    "allocation_id": record["allocation_id"],
                    "container_name": container,
                    "container_state": container_state,
                    "running": running,
                    "cpu_percent": cpu_percent,
                    "memory_mb": memory_mb,
                    "disk_used_gb": storage_used_bytes / 1024**3,
                    "storage_used_bytes": storage_used_bytes,
                    "pids": pids,
                    "network_rx_bytes": network_rx_bytes,
                    "network_tx_bytes": network_tx_bytes,
                    "block_read_bytes": block_read_bytes,
                    "block_write_bytes": block_write_bytes,
                }
            )
        return metrics

    def docker_storage_usage(self) -> dict[str, int]:
        result = self._docker(
            "system",
            "df",
            "--format",
            "{{json .}}",
            check=False,
            timeout=30,
        )
        values = {
            "images_bytes": 0,
            "containers_bytes": 0,
            "volumes_bytes": 0,
            "build_cache_bytes": 0,
        }
        for line in result.stdout.splitlines():
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            kind = str(row.get("Type") or "").lower()
            size = _size_to_bytes(str(row.get("Size") or "0B"))
            if kind == "images":
                values["images_bytes"] = size
            elif kind == "containers":
                values["containers_bytes"] = size
            elif kind == "local volumes":
                values["volumes_bytes"] = size
            elif kind == "build cache":
                values["build_cache_bytes"] = size
        docker_root = Path(
            self.config.get("docker_root", "/var/lib/docker")
        )
        try:
            stats = os.statvfs(docker_root)
            values["docker_filesystem_used_bytes"] = max(
                0, (stats.f_blocks - stats.f_bfree) * stats.f_frsize
            )
        except OSError:
            values["docker_filesystem_used_bytes"] = 0
        try:
            backing = Path(
                self.config.get(
                    "docker_loop_file", "/var/lib/docker-loop.xfs"
                )
            ).stat()
            values["docker_backing_physical_bytes"] = (
                backing.st_blocks * 512
            )
        except OSError:
            values["docker_backing_physical_bytes"] = 0
        return values

    def storage_inventory(
        self, total_bytes: int, available_bytes: int
    ) -> dict[str, int | float]:
        snapshot = self.state.snapshot()
        reserved_bytes = 0
        actual_bytes = 0
        materialized_bytes = 0
        for record in snapshot["allocations"].values():
            if record.get("desired_state") == "TERMINATED":
                continue
            spec = record.get("provision_spec") or {}
            reservation = int(
                spec.get("storage_bytes")
                or record.get("storage_bytes")
                or 0
            )
            reserved_bytes += reservation
            if record.get("storage"):
                actual_bytes += self.storage.usage_bytes(record["storage"])
                materialized_bytes += self.storage.materialized_bytes(
                    record["storage"]
                )
        unmaterialized_bytes = max(
            0, reserved_bytes - materialized_bytes
        )
        docker = self.docker_storage_usage()
        root_used = max(0, total_bytes - available_bytes)
        infrastructure_used = max(
            0,
            root_used
            - int(docker["docker_backing_physical_bytes"])
            - materialized_bytes,
        )
        infra_reserve = int(
            float(
                self.config.get(
                    "storage_infrastructure_reserve_gb", 50
                )
            )
            * 1024**3
        )
        uncommitted = max(
            0,
            available_bytes
            - infra_reserve
            - unmaterialized_bytes,
        )
        return {
            "unit": "bytes",
            "physical_total_bytes": total_bytes,
            "physical_available_bytes": available_bytes,
            "root_used_bytes": root_used,
            "infrastructure_used_bytes": infrastructure_used,
            "infrastructure_reserve_bytes": infra_reserve,
            "customer_reserved_bytes": reserved_bytes,
            "customer_actual_bytes": actual_bytes,
            "customer_materialized_bytes": materialized_bytes,
            "unmaterialized_reserved_bytes": unmaterialized_bytes,
            "unused_reserved_bytes": max(0, reserved_bytes - actual_bytes),
            "remaining_uncommitted_bytes": uncommitted,
            **docker,
            "captured_at": utc_now(),
        }

