"""Shared policy for the Phase 17 commercial resource package."""

from datetime import datetime
from typing import Any

GIB = 1024**3
VCPUS_PER_GPU = 8
MIN_WORKSPACE_GIB = 5
SYSTEM_RAM_POLICY_KEY = "included_system_ram_effective_at"
RIG2_GPU_MODEL = "NVIDIA GeForce RTX 4090"
RIG2_SYSTEM_RAM_GIB = 20


def effective_at(
    config: dict[str, Any], now: float, key: str = "included_resources_effective_at"
) -> str | None:
    raw = config.get(key)
    if not raw:
        return None
    timestamp = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    if timestamp.utcoffset() is None:
        raise ValueError(f"{key} requires an explicit timezone")
    return timestamp.isoformat() if now >= timestamp.timestamp() else None


def nominal_vram_gib(vram_mb: int) -> int:
    return max(1, (max(0, vram_mb) + 512) // 1024)


def included_system_ram_gib(
    host_id: str, model: str, vram_mb: int, policy_active: bool
) -> int:
    if policy_active and host_id == "rig2" and model == RIG2_GPU_MODEL:
        return RIG2_SYSTEM_RAM_GIB
    return nominal_vram_gib(vram_mb)


def filesystem_reserve(total_bytes: int) -> int:
    return (total_bytes + 4) // 5


def allocatable_storage_bytes(
    total: int, available: int, infrastructure: int, outstanding: int = 0
) -> int:
    if total <= 0 or not 0 <= available <= total:
        return 0
    return max(0, available - filesystem_reserve(total) - infrastructure - outstanding)


def workspace_gib_per_gpu(free_bytes: int, eligible_gpus: int) -> int:
    if eligible_gpus <= 0:
        return 0
    return min(8192, free_bytes // eligible_gpus // GIB)


# Ubuntu + CUDA is qualified from two vCPUs. Other environments add their
# own host / count / image / model-specific lower bound in the quote.
CPU_FLOOR = 2


def cpu_range(free: int, candidates: int, count: int, required: int = 0) -> tuple[int, int, int]:
    """Total CPU range for a request, leaving each other feasible GPU its floor.

    Return minimum, balanced default and maximum. An inverted interval is
    infeasible. Compute only with unclaimed devices and uncommitted vCPUs.
    """
    slots = min(candidates, max(0, free) // CPU_FLOOR)
    minimum = max(CPU_FLOOR * count, required)
    if not 0 < count <= slots:
        return minimum, 0, 0
    maximum = min(256, free - (slots - count) * CPU_FLOOR)
    balanced = max(minimum, min(maximum, (free // slots) * count))
    return minimum, balanced, maximum
