"""Private dense attention control. Keep projected queries for one layer and one step."""
from statistics import median
import time

import torch


def retained(core, x, rope, clean, area, weights, bias, scale, gate):
    """Same projection/chunk shapes as dense.attend_in_place, at the cost of one tensor."""
    if not 0 < clean < len(x) or clean % area or len(x) % area or x.size(-1) % 128:
        raise ValueError("Check conditioning boundary and head dimension")
    heads = x.size(-1) // 128
    query = x.new_empty((len(x), heads, 128))
    key = torch.empty_like(query)
    value = torch.empty_like(query)

    def chunks():
        for start in range(0, len(x), core.BATCH):
            end = min(start + core.BATCH, len(x))
            yield slice(start, end), torch.arange(start, end, device=x.device) // area

    for sl, pos in chunks():
        z = core.modified(x[sl], bias, scale, pos)
        q, k, v = core.linear(z, weights, "attn.qkv").reshape(-1, 3, heads, 128).unbind(1)
        key[sl] = core.rotation(core.rms(k, weights["attn.k_norm.weight"]), rope[sl])
        value[sl] = v
        query[sl] = core.rotation(core.rms(q, weights["attn.q_norm.weight"]), rope[sl])
        del q, k, v, z

    for sl, pos in chunks():
        block = query[sl]
        stop = max(0, min(clean, sl.stop) - sl.start)
        if stop:
            block[:stop] = core.attend(block[:stop], key[:clean], value[:clean])
        if stop < len(block):
            block[stop:] = core.attend(block[stop:], key, value)
        update = core.linear(block.flatten(1), weights, "attn.proj")
        x[sl] = x[sl].float() + gate[pos] * update
        del block, update


def fixture(core, device, frames):
    """Synthetic dimensions from the short and opening probes. No checkpoints."""
    gen = torch.Generator(device=device).manual_seed(31100)
    cells, width = 1 + (frames - 1) // 4, 4096
    area = 68 * 120

    def rand(*shape, dtype=torch.bfloat16):
        return torch.randn(*shape, device=device, generator=gen, dtype=dtype)

    x = rand(cells * area, width)
    rope = core.rotary((cells, 68, 120), device)
    weights = {}
    for name, channels in (("attn.qkv", 3 * width), ("attn.proj", width)):
        weights[name + ".weight"] = rand(channels, width).mul_(width**-.5)
        weights[name + ".bias"] = rand(channels).mul_(.01)
    for name in ("attn.k_norm", "attn.q_norm"):
        weights[name + ".weight"] = rand(128)
    modulation = [rand(cells, width, dtype=torch.float32).mul_(.1) for _ in range(3)]
    return x, (rope, area, area, weights, *modulation)


def trial(core, dense, device, frames, check):
    x, inputs = fixture(core, device, frames)
    rows = []
    baseline = None
    target = torch.empty_like(x)
    for mode in ("original", "retained", "original", "retained", "retained", "original"):
        check()
        if mode == "original":
            fn = dense.attend_in_place
        else:
            fn = retained
        target.copy_(x)
        torch.cuda.synchronize(device)
        torch.cuda.reset_peak_memory_stats(device)
        before = torch.cuda.memory_allocated(device)
        start = time.perf_counter()
        fn(core, target, *inputs)
        torch.cuda.synchronize(device)
        elapsed = time.perf_counter() - start
        peak = torch.cuda.max_memory_allocated(device)
        if baseline is None:
            baseline = target.clone()
        # Check in chunks so comparison scratch does not dominate the memory reading.
        exact = True
        maximum = 0.
        for a, b in zip(target.split(3072), baseline.split(3072), strict=True):
            if not torch.isfinite(a).all():
                raise ValueError("Non-finite attention output")
            exact &= torch.equal(a, b)
            maximum = max(maximum, (a.float() - b.float()).abs().max().item())
        rows.append(dict(mode=mode, seconds=elapsed, extra_bytes=peak - before,
                         exact=exact, max_error=maximum))
    warm = {k: median(r["seconds"] for r in rows[2:] if r["mode"] == k)
            for k in ("original", "retained")}
    return dict(slot=device, frames=frames, tokens=len(x), query_bytes=x.nbytes, rows=rows,
                equivalent=all(r["exact"] for r in rows), warm_ratio=warm["original"]/warm["retained"])


@torch.inference_mode()
def prepare(params, batches, report, artifact, check):
    import core
    import dense
    if params != {"boards": 2} or batches or torch.cuda.device_count() != 2 or core.BATCH != 3072:
        raise ValueError("Unexpected canary configuration")
    report.update(scope="isolated synthetic BF16 self-attention, independent boards, no video",
                  seed=31100, measurements=[])
    for frames in (17, 77):
        for slot in (0, 1):
            with torch.cuda.device(slot):
                report["phase"] = f"{frames} pictures on device {slot}"
                check()
                data = trial(core, dense, slot, frames, check)
                report["measurements"].append(data)
                torch.cuda.empty_cache()
    report["phase"] = "returned"
    return {"tests": len(report["measurements"])}
