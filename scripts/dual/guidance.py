"""Reproduce the exact dense equations at the approved spatial grid. No adapter or timestep reduction."""

import itertools
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import torch
from meters import clear, memory
from arena import pressure
from resident import Weights, predict
from overlap_trace import BlockCapture


def run(core, params, emb, anchor, load, report, artifact, check, measure, deadline, cold_start):
    base = params["shots"][0]
    assert (
        base["seed"] == 31100
        and base["target"] == [1920, 1088, 77]
        and base["steps"] == 50
    )
    core.placement = lambda n, role: [role] * 48
    ram = int(Path("/sys/fs/cgroup/memory.max").read_text())
    assert ram >= 30 * 2**30
    gpus = memory(True)
    prefix = 24 if min(r["total"] for r in gpus) > 22 * 2**30 else 12
    weights = Weights(prefix)
    # Stream each approved shard into a shared CPU tail. Do not retain both
    # copies of the resident prefix in the host cgroup during inference.
    load(weights, params, report, check)
    report["memory_before_build"] = pressure()
    start = time.monotonic()
    towers = weights.build(core)
    clear()
    report.update(
        build_s=time.monotonic() - start,
        cold_to_weights_s=time.monotonic() - cold_start,
        device_before=memory(True),
        resident_layers=prefix,
        prefix_bytes_verified_per_card=weights.verified_bytes,
        pinned_arena=weights.arena.record(),
        memory_after_build=pressure(),
        comparisons=[],
        scope="two independent dense BF16 CFG branches",
    )
    clock = core.step_schedule(50, base["shift"])
    pending = []
    with ThreadPoolExecutor(max_workers=2) as pool:

        def take(x, parallel, sigma):
            result, timing = predict(towers, pool, x, sigma, emb, check, parallel)
            hashes = [core.latent_hash(v) for v in result]
            output = core.guidance(*result, base["guidance"])
            assert output.isfinite().all()
            return output, dict(
                timing, hashes=hashes, velocity=core.latent_hash(output)
            )

        def initial(frames, seed):
            x = torch.randn(
                1,
                16,
                1 + (frames - 1) // 4,
                136,
                240,
                generator=torch.Generator().manual_seed(seed),
            )
            x[:, :, :1] = anchor
            return x

        for frames, order in [(17, (False, True, True, False)), (77, (True,))]:
            x = initial(frames, base["seed"])
            matches = []
            for paired in order:
                check()
                if time.monotonic() > deadline - 650:
                    return pending, True
                report["phase"] = f"comparison {frames} paired {paired}"
                prior = [t.calls.copy() for t in towers]
                memory(True)
                # Capture a single representative real block, without changing its inputs.
                capture = BlockCapture(core) if not report["comparisons"] else None
                if capture:
                    core.block = capture.capture
                try:
                    out, row = take(x, paired, clock[0])
                finally:
                    if capture:
                        core.block = capture.original
                after = x.clone()
                after[:, :, 1:] += (clock[0]-clock[1])*out[:, :, 1:]
                row["updated_sha256"] = core.latent_hash(after)
                del out, after
                if capture:
                    report["first_block"] = capture.profile(pool, check)
                    del capture
                counts = [
                    [new - old for new, old in zip(t.calls, p, strict=True)]
                    for t, p in zip(towers, prior, strict=True)
                ]
                assert counts == [[48, 0], [0, 48]]
                report["comparisons"].append(
                    dict(
                        row,
                        frames=frames,
                        memory=memory(),
                        blocks=counts,
                        noise=core.latent_hash(x),
                    )
                )
                matches.append((row["hashes"], row["velocity"], row["updated_sha256"]))
                if matches[0] != matches[-1]:
                    raise ValueError("Non-equivalent CFG output")
            for t in towers:
                t.rope.clear()
            clear()
        profiles = []
        report["profiles"].append({"precision": "BF16 dual CFG", "runs": profiles})
        for seed in params["seeds"]:
            x = initial(17, seed)
            job = dict(
                base,
                seed=seed,
                output=f"dual-{seed}",
                target=[1920, 1088, 17],
                diagnostic=False,
            )
            entry = {
                "job": job,
                "initial_sha256": core.latent_hash(x),
                "steps": [],
                "pre": memory(True),
            }
            profiles.append(entry)

            def process(seed=seed, x=x, entry=entry):
                for j, (sigma, end) in enumerate(itertools.pairwise(clock)):
                    check()
                    if time.monotonic() > deadline - 400:
                        return {"complete": False}
                    report["phase"] = f"native {seed} step {j}"
                    tick = time.monotonic()
                    result, row = take(x, True, sigma)
                    x[:, :, 1:] += (sigma - end) * result[:, :, 1:]
                    assert x.isfinite().all() and torch.equal(x[:, :, :1], anchor)
                    entry["steps"].append(dict(row, wall_s=time.monotonic() - tick))
                return {"complete": True}

            entry["measure"] = measure(process)
            entry["post"] = memory()
            if not entry["measure"]["complete"]:
                return pending, True
            entry["latent_sha256"] = core.latent_hash(x)
            path = job["output"] + ".npz"
            np.savez(path, samples=x.numpy())
            artifact(path)
            pending.append((x, entry))
        # Avoid a second download of the same transformer. The candidate runs last
        # and uses separate jobs. A failed adapter must not discard the BF16 takes.
        for tower in towers:
            tower.rope.clear()
        clear()
        import distill
        try:
            distill.trial(core, params, towers, pool, emb, initial, report, artifact,
                          check, measure, deadline, pending)
        except (ValueError, RuntimeError, OSError, MemoryError) as exc:
            import traceback
            check()
            report["adapter_outcome"] = "failed"
            report["adapter_error"] = dict(
                kind=type(exc).__name__, phase=report["phase"],
                frames=[(Path(t.filename).name, t.lineno) for t in traceback.extract_tb(exc.__traceback__)[-6:]])
            return pending, True
    return pending, False
