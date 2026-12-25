"""Shared policy for the Phase 17 commercial resource package."""

from datetime import datetime
from typing import Any

GIB = 1024**3
VCPUS_PER_GPU = 8
MIN_WORKSPACE_GIB = 5


def effective_at(config: dict[str, Any], now: float) -> str | None:
    raw = config.get("included_resources_effective_at")
    if not raw:
        return None
    timestamp = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    if timestamp.utcoffset() is None:
        raise ValueError("included_resources_effective_at requires an explicit timezone")
    return timestamp.isoformat() if now >= timestamp.timestamp() else None


def nominal_vram_gib(vram_mb: int) -> int:
    return max(1, (max(0, vram_mb) + 512) // 1024)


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
