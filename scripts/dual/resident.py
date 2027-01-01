"""One independent guidance stream on each GPU. Shared immutable host tail with bounded lookahead."""

import threading
import time
from collections import Counter
from arena import Arena, LAYER_BYTES, SHARED_BYTES

import torch


class Pages:
    """Two fixed device slots. A copy stream may replace a page only after its last reader."""

    def __init__(self, layers, prefix, device):
        self.layers = layers
        self.prefix = prefix
        self.device = device
        self.additions = None
        self.events = []
        self.number = 0
        self.h2d = 0
        with torch.cuda.device(device):
            self.copy = torch.cuda.Stream(device=device)
            self.pages = []
            self.ready = [None, None]
            self.used = [None, None]
            if prefix < len(layers):
                self.pages = [
                    {
                        k: torch.empty_like(v, device=device)
                        for k, v in layers[prefix].items()
                    }
                    for _ in range(2)
                ]
            self.copy.wait_stream(torch.cuda.current_stream())
        self.resident = [
            {k: v[device] for k, v in p.items()} for p in layers[:prefix]
        ]

    def load(self, i):
        k = i % 2
        with torch.cuda.stream(self.copy):
            if self.used[k] is not None:
                self.copy.wait_event(self.used[k])
            start = torch.cuda.Event(enable_timing=True)
            start.record()
            for name, v in self.layers[i].items():
                assert v.is_pinned()
                self.pages[k][name].copy_(v, non_blocking=True)
                self.h2d += v.nbytes
            self.ready[k] = torch.cuda.Event(enable_timing=True)
            self.ready[k].record()
            self.events.append(("h2d", start, self.ready[k]))

    def __getitem__(self, i):
        # Tower.predict asks once per index, in strict forward order.
        if self.number != i or torch.cuda.current_device() != self.device:
            raise RuntimeError("Unexpected block schedule")
        self.number = (i + 1) % len(self.layers)
        current = torch.cuda.current_stream()
        if i == 0 and self.prefix < len(self.layers):
            self.load(self.prefix)
        if i < self.prefix:
            return self.parameters(i, self.resident[i])
        if i > self.prefix:
            self.used[(i - 1) % 2] = current.record_event()
        if i + 1 < len(self.layers):
            self.load(i + 1)
        a, b = (
            torch.cuda.Event(enable_timing=True),
            torch.cuda.Event(enable_timing=True),
        )
        a.record()
        current.wait_event(self.ready[i % 2])
        b.record()
        self.events.append(("exposed_wait", a, b))
        return self.parameters(i, self.pages[i % 2])

    def parameters(self, i, original):
        if self.additions is None:
            return original
        return dict(original, _adapter=self.additions[i])

    def flush(self):
        # The tower returns a blocking CPU result at the end of each pass.
        assert self.number == 0
        if self.h2d != LAYER_BYTES * (len(self.layers) - self.prefix):
            raise ValueError("Incorrect streamed weight count")
        ms = Counter()
        for k, a, b in self.events:
            assert b.query()
            ms[k] += a.elapsed_time(b)
        row = {
            "copy_engine_ms": ms["h2d"],
            "copy_wait_ms": ms["exposed_wait"],
            "h2d_bytes": self.h2d,
        }
        self.events.clear()
        self.h2d = 0
        return row


class Weights:
    def __init__(self, prefix):
        self.arena = Arena(prefix)
        self.verified_bytes = 0
        self.order = ["resident"] * prefix + ["shared_cpu"] * (48 - prefix)
        self.layers = [{} for _ in self.order]
        self.shared = {}
        self.prefix = prefix

    def tensor(self, k, v):
        if v.dtype != torch.float32:
            raise ValueError("Require original FP32 DiT")
        if k.startswith("blocks."):
            _, layer, name = k.split(".", 2)
            target = self.layers[int(layer)]
        else:
            name = k
            target = self.shared
        assert name not in target
        fp32 = name.startswith(
            ("adaLN_modulation.", "t_embedder.", "pre_crs_attn_norm.", "final_layer.")
        )
        dtype = torch.float32 if fp32 else torch.bfloat16
        if k.startswith("blocks.") and int(layer) < self.prefix:
            # Materialize each prefix from CPU, independently of peer connectivity.
            # Do not let a cross-device copy silently depend on peer access.
            cpu = v.to(dtype=dtype)
            copies = tuple(cpu.to(device=i) for i in range(2))
            if not all(torch.equal(t.cpu(), cpu) for t in copies):
                raise ValueError("Inconsistent resident weights")
            self.verified_bytes += cpu.nbytes
            target[name] = copies
            return
        target[name] = self.arena.allocate(v, dtype)

    def build(self, core):
        if (self.verified_bytes != self.prefix * LAYER_BYTES or
                self.arena.live != (48 - self.prefix) * LAYER_BYTES + SHARED_BYTES):
            raise ValueError("Weight census changed")
        shared_size = sum(v.nbytes for v in self.shared.values())
        if shared_size != SHARED_BYTES:
            raise ValueError("Unexpected shared components")
        shapes = [{k: (v.shape, v.dtype) for k, v in layer.items()}
                  for layer in self.layers[self.prefix:]]
        if not shapes or not all(shape == shapes[0] for shape in shapes):
            raise ValueError("Incompatible paged layer")
        towers = []
        for i in range(2):
            with torch.cuda.device(i):
                t = core.Tower(2, i, threading.Lock())
                assert t.order == [i] * 48
                t.shared = {k: v.to(i) for k, v in self.shared.items()}
                if not all(torch.equal(t.shared[k].cpu(), v) for k, v in self.shared.items()):
                    raise ValueError("Shared projection mismatch")
                t.layers = Pages(self.layers, self.prefix, i)
                towers.append(t)
        # Keep a single locked host image of the nonresident weights.
        self.layers[: self.prefix] = [{} for _ in range(self.prefix)]
        self.shared.clear()
        return towers


def predict(towers, pool, latent, sigma, emb, check, paired):
    def one(i):
        with torch.inference_mode(), torch.cuda.device(i):
            t = towers[i]
            stream = torch.cuda.current_stream()
            begin, end = (
                torch.cuda.Event(enable_timing=True),
                torch.cuda.Event(enable_timing=True),
            )
            tick = time.monotonic()
            begin.record(stream)
            output = t.predict(latent, sigma * 1000, 1, emb[i], check)
            end.record(stream)
            end.synchronize()
            finish = time.monotonic()
            receipt = t.layers.flush()
            receipt.update(
                device=i, span_ms=begin.elapsed_time(end), start=tick, end=finish
            )
            return output, receipt

    start = time.monotonic()
    if paired:
        futures = [pool.submit(one, i) for i in range(2)]
        both = [f.result() for f in futures]
    else:
        both = [one(i) for i in range(2)]
    elapsed = time.monotonic() - start
    rows = [row for _, row in both]
    for r in rows:
        r["start"] -= start
        r["end"] -= start
        r["tail_wait_ms"] = 1000 * (elapsed - r["end"])
    return [x for x, _ in both], {
        "seconds": elapsed,
        "streams": rows,
        "parallel": paired,
    }
