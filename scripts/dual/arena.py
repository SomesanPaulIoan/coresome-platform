"""Bound the shared, pinned CPU tail. Never raise host limits or request additional privileges."""
import resource
from pathlib import Path

import torch

MIB = 2**20
LAYER_BYTES = 589497344
SHARED_BYTES = 87093504
SLAB = 512 * MIB
MARGIN = 3072 * MIB


def pressure():
    vals = Path("/sys/fs/cgroup/memory.stat").read_text().splitlines()
    stats = {k: int(v) for k, v in (x.split() for x in vals)}
    return {k: stats[k] for k in ("anon", "file", "kernel", "shmem", "unevictable") if k in stats}


def budget(prefix, limit, stats):
    if prefix not in (12, 24) or not {"anon", "kernel"} <= stats.keys():
        raise ValueError("Check host accounting and placement")
    # File cache is reclaimable. Count shared memory in addition to private RSS.
    occupied = stats["anon"] + stats["kernel"] + stats.get("shmem", 0)
    requested = (48 - prefix) * LAYER_BYTES + SHARED_BYTES
    # Allocate in power-of-two slabs. Leave space for a partial slab and packing gaps.
    maximum = ((requested + SLAB - 1) // SLAB + 2) * SLAB
    if occupied + maximum + MARGIN > limit:
        raise MemoryError("Insufficient cgroup headroom for the shared host tail")
    return maximum


class Arena:
    def __init__(self, prefix):
        self.limit = int(Path("/sys/fs/cgroup/memory.max").read_text())
        self.maximum = budget(prefix, self.limit, pressure())
        self.lock_limit = resource.getrlimit(resource.RLIMIT_MEMLOCK)
        self.pages = []
        self.end = []
        self.live = 0

    def allocate(self, tensor, dtype):
        size = tensor.numel() * torch.empty((), dtype=dtype).element_size()
        if not 0 < size <= SLAB:
            raise ValueError("Oversized tensor")
        for i, pos in enumerate(self.end):
            if pos + size <= SLAB:
                break
        else:
            stats = pressure()
            used = stats["anon"] + stats["kernel"] + stats.get("shmem", 0)
            if (len(self.pages) + 1) * SLAB > self.maximum or used + SLAB + MARGIN > self.limit:
                raise MemoryError("Stop before consuming the cgroup margin")
            # An actual CUDA pinned allocation is the check. RLIMIT_MEMLOCK alone
            # does not establish whether the configured driver permits the operation.
            page = torch.empty(SLAB, dtype=torch.uint8, pin_memory=True)
            if not page.is_pinned():
                raise RuntimeError("Host page is not pinned")
            self.pages.append(page)
            self.end.append(0)
            i = len(self.pages) - 1
            pos = 0
        self.end[i] = (pos + size + 255) // 256 * 256
        self.live += size
        result = self.pages[i][pos:pos+size].view(dtype).view(tensor.shape)
        result.copy_(tensor)
        return result

    def record(self):
        return dict(memory_max=self.limit, lock_limit=self.lock_limit, slab_bytes=SLAB,
                    allocated=len(self.pages)*SLAB, used=self.live, upper_bound=self.maximum)
