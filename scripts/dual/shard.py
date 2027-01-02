"""One bounded CPU buffer for the six hash-pinned, all-F32 LongCat DiT shards."""
import hashlib
import json
import math
import time
from pathlib import Path

import torch


MAX_BYTES = 10_000_000_000


class Buffer:
    def __init__(self, size):
        if not 8 < size <= MAX_BYTES:
            raise ValueError("Invalid shard capacity")
        self.data = bytearray(size)
        self.pos = 0

    def tell(self):
        return self.pos

    def write(self, chunk):
        end = self.pos + len(chunk)
        if end > len(self.data):
            raise ValueError("Buffer overflow")
        self.data[self.pos:end] = chunk
        self.pos = end
        return len(chunk)

    def tensors(self, size, expected):
        if self.pos != size or hashlib.sha256(memoryview(self.data)[:size]).hexdigest() != expected:
            raise ValueError("Incomplete or corrupt shard")
        offset = 8 + int.from_bytes(self.data[:8], "little")
        if not 8 < offset <= min(size, 1024**2) or offset % 8:
            raise ValueError("Unexpected safetensors header")
        header = json.loads(self.data[8:offset])
        layout = validate(header, size-offset)
        for key in sorted(layout):
            start, end, shape = layout[key]
            weight = torch.frombuffer(self.data, dtype=torch.float32, count=(end-start)//4, offset=offset+start)
            yield key, weight.view(shape)


def validate(header, length):
    if not isinstance(header, dict) or not header:
        raise ValueError("Missing header")
    layout = {}
    for key, desc in header.items():
        if key == "__metadata__":
            continue
        start, end = desc["data_offsets"]
        shape = desc["shape"]
        if (desc["dtype"] != "F32" or not shape or not all(type(v) is int and v > 0 for v in shape)
                or type(start) is not int or type(end) is not int or end-start != 4*math.prod(shape)):
            raise ValueError("Invalid FP32 tensor")
        layout[key] = start, end, shape
    boundary = 0
    for start, end, _ in sorted(layout.values()):
        if start != boundary or end > length:
            raise ValueError("Invalid tensor span")
        boundary = end
    if not layout or boundary != length:
        raise ValueError("Unexpected payload size")
    return layout


def load(tower, params, report, check):
    from arena import pressure, MARGIN
    from weights import receive

    repo, rev, files = params["checkpoint"]
    keys = sorted(k for k in files if k.startswith("dit--"))
    if len(keys) != 6 or tower.prefix != 24:
        raise ValueError("Expected the two-board 4090 control")
    size = max(files[k][1] for k in keys)
    stats = pressure()
    limit = int(Path("/sys/fs/cgroup/memory.max").read_text())
    base = stats["anon"] + stats["kernel"] + stats.get("shmem", 0)
    if base + size + tower.arena.maximum + MARGIN > limit:
        raise MemoryError("Insufficient bounded host space for DiT loading")
    check()
    buffer = Buffer(size)
    receipt = report["buffer"] = dict(capacity=size, before=stats, shards=[])
    total = 0
    for name in keys:
        check()
        buffer.pos = 0
        report["phase"] = "download " + name
        started = time.monotonic()
        receive([repo, rev, {name: files[name]}], check, buffer)
        report["downloads"][name] = time.monotonic() - started
        report["phase"] = "load " + name
        started = time.monotonic()
        _, length, expected = files[name]
        count = 0
        for key, weight in buffer.tensors(length, expected):
            check()
            tower.tensor(key, weight)
            total += weight.nbytes
            count += 1
            del weight
        report["loading_s"][name] = time.monotonic() - started
        receipt["shards"].append(dict(name=name, length=length, count=count, after=pressure()))
    if len(tower.shared) != 14 or not all(len(layer) == 21 for layer in tower.layers):
        raise ValueError("Changed layer census")
    report["source_bytes"] = {"torch.float32": total}
    report["placement"] = tower.order
