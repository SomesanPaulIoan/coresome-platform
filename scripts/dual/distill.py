"""Separate two-seed speed trial after full validation. Each device handles one independent seed."""
import time

import numpy as np
import torch
from safetensors import safe_open

from adapter import apply, read, schedule
from meters import clear, memory, stream


def trial(core, params, towers, pool, emb, initial, report, artifact, check, measure, deadline, pending):
    if time.monotonic() > deadline - 1200:
        report["adapter_outcome"] = "deferred at time guard"
        return
    report["phase"] = "adapter acquisition"
    report["adapter"] = params["adapter"]
    path = stream(params["adapter"], "step.safetensors", check, report["downloads"], report)
    start = time.monotonic()
    adapter_sizes = []
    for tower in towers:
        pages = tower.layers
        extras = []
        with safe_open(path, framework="pt", device="cpu") as src:
            keys = set(src.keys())
            def get(name):
                keys.remove(name)
                return src.get_tensor(name)
            for i in range(48):
                check()
                shapes = pages.resident[i] if i < pages.prefix else pages.pages[i % 2]
                extras.append(read(i, shapes, get))
            if keys:
                raise ValueError("Unexpected adapter keys")
        pages.additions = extras
        adapter_sizes.append(sum(t.nbytes for layer in extras for d, u, g in layer.values() for t in (d, *u, g)))
    clear()
    report.update(adapter_load_s=time.monotonic()-start, adapter_bytes=adapter_sizes)
    base = core.linear
    def linear(x, p, name):
        v = base(x, p, name)
        e = p.get("_adapter", {}).get(name)
        return v if e is None else v + apply(x, e)
    core.linear = linear
    try:
        job = params["shots"][0]
        grid = schedule(16, job["shift"])
        trials = []
        sample = dict(precision="BF16 publisher CFG step adapter", runs=trials,
                      scope="two independent seeds, one GPU per seed, no paired guidance")
        report["profiles"].append(sample)
        inputs = []
        for slot, seed in enumerate(params["seeds"]):
            x = initial(17, seed)
            inputs.append(x)
            brief = dict(job, output=f"step16-{seed}", seed=seed, steps=16, guidance=1.,
                         target=[1920,1088,17], negative_prompt_used=False,
                         scheduler="publisher 50-grid distillation indices")
            trials.append(dict(slot=slot, job=brief, steps=[], initial_sha256=core.latent_hash(x)))
        if len(inputs)!=len(towers) or len(inputs)!=2:
            raise ValueError("Require one independent seed per tower")
        report["phase"] = "independent adapter candidates"
        def candidate(i):
            with torch.inference_mode(), torch.cuda.device(i):
                out, t, row = inputs[i], towers[i], trials[i]
                prior = t.calls.copy()
                started = time.monotonic()
                for sigma, end in zip(grid[:-1], grid[1:], strict=True):
                    check()
                    if time.monotonic() > deadline - 350:
                        return False
                    tick = time.monotonic()
                    result = t.predict(out, sigma * 1000, 1, emb[0], check)
                    out[:, :, 1:] += (sigma-end)*result[:, :, 1:]
                    copy = t.layers.flush()
                    row["steps"].append(dict(wall_s=time.monotonic()-tick, sigma=sigma, **copy))
                row["elapsed_s"] = time.monotonic()-started
                row["blocks"] = [v-u for u,v in zip(prior,t.calls,strict=True)]
                if (row["blocks"][i]!=48*16 or sum(row["blocks"])!=48*16 or
                        not out.isfinite().all() or core.latent_hash(out[:,:,:1])!=report["anchor_sha256"]):
                    raise ValueError("Invalid candidate")
                row["latent_sha256"] = core.latent_hash(out)
                return True
        def generate():
            tasks = [pool.submit(candidate,i) for i in range(2)]
            # Always join both streams before removing the adapter.
            from concurrent.futures import wait
            wait(tasks)
            return dict(done=[f.result() for f in tasks])
        sample["pre"] = memory(True)
        sample["measure"] = measure(generate)
        sample["post"] = memory()
        for x, row, done in zip(inputs, trials, sample["measure"]["done"], strict=True):
            if not done:
                continue
            name = row["job"]["output"] + ".npz"
            np.savez(name, samples=x.numpy())
            artifact(name)
            pending.append((x, row))
        report["adapter_outcome"] = "returned" if all(sample["measure"]["done"]) else "partial"
    finally:
        core.linear = base
        for t in towers:
            t.layers.additions = None
