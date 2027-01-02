"""Evaluate the pinned step adapter with a single trajectory split across both GPUs."""
import time
from concurrent.futures import wait
from pathlib import Path

import numpy as np
import torch

from adapter import schedule
from arena import MARGIN, pressure
from meters import clear, memory
from sequence import Relay


def test(core, params, towers, pool, emb, initial, report, artifact, check, measure, deadline, pending):
    base = params["shots"][0]
    grid = schedule(16, base["shift"])
    block = core.block
    report["cooperative"] = {}
    report["scope"] = "One positive branch split across two devices, no CFG, 16-step publisher adapter"

    def predict(x, sigma, shared):
        def branch(i):
            try:
                with torch.inference_mode(), torch.cuda.device(i):
                    t = towers[i]
                    before = t.calls.copy()
                    out = t.predict(x, sigma * 1000, 1, emb[0], check)
                    delta = [v-u for u, v in zip(before, t.calls, strict=True)]
                    if delta[i] != 48 or sum(delta) != 48 or not out.isfinite().all():
                        raise ValueError("Unexpected branch work")
                    return out, t.layers.flush()
            except BaseException:
                if shared is not None:
                    shared.barrier.abort()
                raise

        tick = time.monotonic()
        if shared is None:
            value, paging = branch(0)
            return value, dict(wall_s=time.monotonic()-tick, paging=[paging])
        shared.stats = [[], []]
        core.block = lambda x, *args: shared.run(x.device.index, block, x, *args)
        try:
            jobs = [pool.submit(branch, i) for i in range(2)]
            wait(jobs)
            values, paging = zip(*(j.result() for j in jobs), strict=True)
            if not torch.equal(*values):
                raise ValueError("Disagreement between the two assembled residuals")
            return values[0], dict(wall_s=time.monotonic()-tick, paging=paging, relay=shared.summary(48))
        finally:
            core.block = block

    def setup(frames):
        length = (1 + (frames-1)//4) * 8160
        ram = int(Path("/sys/fs/cgroup/memory.max").read_text())
        stats = pressure()
        used = stats["anon"] + stats["kernel"] + stats.get("shmem", 0)
        if used + length*4096*2 + MARGIN > ram:
            raise MemoryError("Insufficient space for the staged residual")
        return Relay(length, 8160, 4096, core.DT, core.BATCH)

    def compare(frames, modes, relay):
        x = initial(frames, base["seed"])
        target = None
        rows = report["cooperative"][str(frames)] = []
        for two in modes:
            check()
            if time.monotonic() > deadline - (620 if frames == 77 else 420):
                return False
            report["phase"] = f"sample {frames} paired {two}"
            memory(True)
            out, row = predict(x, grid[0], relay if two else None)
            h = core.latent_hash(out)
            rows.append(dict(row, split=two, initial=core.latent_hash(x), prediction=h, post=memory()))
            if target is None:
                target = h
            elif h != target:
                raise ValueError("Split changed predicted velocity")
            del out
        return True

    clear()
    small = setup(17)
    if not compare(17, [False, True, True, False], small):
        return True
    runs = []
    report["profiles"].append(dict(precision="BF16 publisher adapter sequence split", runs=runs))
    for seed in params["seeds"]:
        check()
        x = initial(17, seed)
        job = dict(base, output=f"split16-{seed}", seed=seed, steps=16, guidance=1.,
                   target=[1920,1088,17], negative_prompt_used=False,
                   scheduler="publisher 50-grid distillation indices")
        row = dict(job=job, initial_sha256=core.latent_hash(x), steps=[], pre=memory(True))
        runs.append(row)

        def generate():
            for i, (sigma, end) in enumerate(zip(grid[:-1], grid[1:], strict=True)):
                check()
                if time.monotonic() > deadline-380:
                    return dict(complete=False)
                report["phase"] = f"split trajectory {seed} step {i}"
                prediction, sample = predict(x, sigma, small)
                if i == 0 and seed == base["seed"] and core.latent_hash(prediction) != report["cooperative"]["17"][0]["prediction"]:
                    raise ValueError("Warm replay differs")
                x[:, :, 1:] += (sigma-end)*prediction[:, :, 1:]
                row["steps"].append(dict(sample, sigma=sigma))
            return dict(complete=True)

        row["measure"] = measure(generate)
        if not row["measure"]["complete"]:
            return True
        if not x.isfinite().all() or core.latent_hash(x[:, :, :1]) != report["anchor_sha256"]:
            raise ValueError("Broken reference")
        row.update(post=memory(), latent_sha256=core.latent_hash(x))
        path = job["output"] + ".npz"
        np.savez(path, samples=x.numpy())
        artifact(path)
        pending.append((x, row))
    # Never pay for a five-second trajectory here. Test just the corresponding first update.
    del small
    for tower in towers:
        tower.rope.clear()
    clear()
    report["diagnostic_77"] = "time guard"
    if time.monotonic() < deadline-900:
        try:
            if compare(77, [False, True], setup(77)):
                report["diagnostic_77"] = "identical first update"
        except (MemoryError, torch.cuda.OutOfMemoryError) as error:
            report["diagnostic_77"] = type(error).__name__
    return False
