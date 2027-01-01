"""Two-device diagnostic on synthetic Q/K/V with LongCat's exact one-second token boundary."""

import statistics
import time

import torch
from timeline import trace
from torch.nn.attention import SDPBackend, sdpa_kernel
from torch.nn.functional import scaled_dot_product_attention as sdpa


def flush():
    for i in range(2):
        torch.cuda.synchronize(i)


def attention(q, k, v, clean):
    def group(q, k, v):
        h = lambda a: a.transpose(0, 1).unsqueeze(0)
        return sdpa(h(q), h(k), h(v)).squeeze(0).transpose(0, 1)

    if clean == 0:
        return group(q, k, v)
    return torch.cat([group(q[:clean], k[:clean], v[:clean]), group(q[clean:], k, v)])


def compare(output, targets):
    result = []
    for a, b in zip(output, targets, strict=True):
        assert a.shape == b.shape and a.device == b.device and a.dtype == b.dtype
        d = a.float() - b.float()
        result.append(
            {
                "max_error": d.abs().max().item(),
                "relative_l2": (d.norm() / b.float().norm()).item(),
                "equal": torch.equal(a, b),
            }
        )
        assert torch.isfinite(d).all()
    return result


class Exchange:
    """Independent D2H lanes and event-gated H2D. No peer access assumption."""

    def __init__(self):
        self.payload = 0
        self.host = {}

    def exchange(self, parts):
        self.payload += sum(a.nbytes for a in parts)
        stamps = []
        for i, a in enumerate(parts):
            with torch.cuda.device(i):
                slot = self.host.get((i, a.shape))
                if slot is None:
                    slot = torch.empty(
                        a.shape, device="cpu", dtype=a.dtype, pin_memory=True
                    )
                    self.host[i, a.shape] = slot
                slot.copy_(a.contiguous(), non_blocking=True)
                stamps.append(torch.cuda.current_stream().record_event())
        out = []
        for i in [0, 1]:
            with torch.cuda.device(i):
                torch.cuda.current_stream().wait_event(stamps[1 - i])
                out.append(
                    self.host[1 - i, parts[1 - i].shape].to(i, non_blocking=True)
                )
        return out


def measure(fn, check, reps=3):
    runs = []
    for n in range(reps + 1):
        check()
        flush()
        start = time.perf_counter()
        values = fn()
        flush()
        dt = (time.perf_counter() - start) * 1000
        del values
        if n:
            runs.append(dt)

    def perform():
        values = fn()
        flush()
        del values

    return {
        "warm_ms": runs,
        "median_ms": statistics.median(runs),
        "timeline": trace(perform),
    }


@torch.inference_mode()
def prepare(params, batches, report, artifact, check):
    assert torch.cuda.device_count() == 2 and not batches
    report["peer"] = [torch.cuda.can_device_access_peer(i, 1 - i) for i in [0, 1]]
    area = 68 * 120
    length = 5 * area
    heads = params["heads"]
    temporal = area if heads == 32 else 0
    shape = (length, heads, 128)
    seed = 31100

    def rand(device, seed):
        gen = torch.Generator(device=device).manual_seed(seed)
        return torch.randn(
            3, *shape, device=device, dtype=torch.bfloat16, generator=gen
        )

    report.update(shape=list(shape), clean=temporal, seed=seed, tests={})
    orig = [rand(i, seed + i) for i in range(2)]

    def call(i):
        with torch.cuda.device(i):
            return attention(*orig[i], temporal)

    def sequential():
        results = []
        for i in range(2):
            results.append(call(i))
            torch.cuda.synchronize(i)
        return results

    def paired():
        return [call(i) for i in range(2)]

    with sdpa_kernel(SDPBackend.FLASH_ATTENTION):
        targets = sequential()
        tests = report["tests"]
        for title, fn in [("serial_cfg", sequential), ("parallel_cfg", paired)]:
            report["phase"] = title
            tests[title] = measure(fn, check)
            tests[title]["errors"] = compare(fn(), targets)
        report["phase"] = "ulysses"
        base = orig[0]
        chunks = [c.contiguous().cpu().to(i) for i, c in enumerate(base.chunk(2, dim=1))]
        reference = [c.contiguous().cpu().to(i) for i, c in enumerate(targets[0].chunk(2))]
        flush()
        ex = Exchange()

        def ulysses():
            ex.payload = 0
            others = ex.exchange(
                [c.chunk(2, dim=2)[1 - i] for i, c in enumerate(chunks)]
            )
            local = []
            for i, c in enumerate(chunks):
                with torch.cuda.device(i):
                    pair = [c.chunk(2, dim=2)[i], others[i]]
                    expanded = torch.cat(pair if i == 0 else pair[::-1], dim=1)
                    local.append(attention(*expanded, temporal))
            others = ex.exchange([x.chunk(2)[1 - i] for i, x in enumerate(local)])
            out = []
            for i, x in enumerate(local):
                parts = [x.chunk(2)[i], others[i]]
                out.append(torch.cat(parts if i == 0 else parts[::-1], 1))
            return out

        tests["ulysses"] = measure(ulysses, check)
        tests["ulysses"].update(
            errors=compare(ulysses(), reference), logical_bytes=ex.payload
        )
        report["phase"] = "key_value_exchange"

        def kv():
            ex.payload = 0
            others = ex.exchange([x[1:] for x in chunks])
            out = []
            for i, c in enumerate(chunks):
                with torch.cuda.device(i):
                    parts = [c[1:], others[i]]
                    k, v = torch.cat(parts if i == 0 else parts[::-1], 1)
                    out.append(attention(c[0], k, v, temporal if i == 0 else 0))
            return out

        tests["key_value_exchange"] = measure(kv, check)
        tests["key_value_exchange"].update(
            errors=compare(kv(), reference), logical_bytes=ex.payload
        )
        report["phase"] = "replay"
        streams = [torch.cuda.Stream(i) for i in range(2)]
        graphs = []
        captured = []
        for i, stream in enumerate(streams):
            with torch.cuda.device(i), torch.cuda.stream(stream):
                for _ in range(3):
                    call(i)
                stream.synchronize()
                graph = torch.cuda.CUDAGraph()
                with torch.cuda.graph(graph, stream=stream):
                    captured.append(call(i))
                graphs.append(graph)

        def replay():
            for i, g in enumerate(graphs):
                with torch.cuda.device(i), torch.cuda.stream(streams[i]):
                    g.replay()
            return captured

        tests["cuda_graph"] = measure(replay, check)
        flush()
        tests["cuda_graph"]["errors"] = compare(captured, targets)
    report["phase"] = "projection"
    from precision import multiply, pack

    d = heads * 128
    ws = [torch.randn(d, d, dtype=torch.bfloat16, device=i) / d**0.5 for i in range(2)]
    xs = [row[0, :3072].flatten(1) for row in orig]
    packed = [pack(w) for w in ws]
    bf = lambda: [torch.nn.functional.linear(x, w) for x, w in zip(xs, ws, strict=True)]
    quant = lambda: [multiply(x, w) for x, w in zip(xs, packed, strict=True)]
    tests["bf16"] = measure(bf, check, 7)
    tests["scaled_mm_including_pack"] = measure(quant, check, 7)
    tests["scaled_mm_including_pack"]["errors"] = compare(quant(), bf())
    from partition import projections
    report["phase"] = "tensor partition"
    report["projection_layouts"] = projections(xs[0], ws[0], measure, compare, Exchange, check)
    report["phase"] = "done"
    return {"tests": len(tests)}
