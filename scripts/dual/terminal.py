"""Reproduce the observed 16-step output before testing three extra terminal evaluations."""
import json
from pathlib import Path
from types import SimpleNamespace

from scripts.phase29audit.cases import replace
from scripts.phase30.safepoint import digest, json_bytes, write_new
from scripts.phase30profile.receipts import require


EVIDENCE = Path(__file__).resolve().parents[2] / "docs/evidence/phase30/rig3-guided-b.json"
PIN = "2f732b393a694faccb8f81a8bc03769f67e745b02ca0f674effaccd83af00ea0"


def expected():
    raw = EVIDENCE.read_bytes()
    require(digest(raw) == PIN, "Changed two-board control")
    evidence = json.loads(raw)
    rows = [r for r in evidence["runs"] if r["name"].startswith("step16-")]
    return dict(control=evidence["receipt_sha256"], anchor=evidence["anchor"], text=evidence["text_sha256"],
                initial=[r["initial"] for r in rows], latent=[r["latent"] for r in rows])


def prepare(task):
    """Keep the original adapter and input. Only split its last integration interval."""
    task.mode = "terminal"
    task.limit = 3900
    task.params["replay"] = expected()
    files = task.files
    case = files["setup_case.py"].decode()
    i = case.index('    report["micro"]={}')
    j = case.index('    base=params["checkpoint"]', i)
    files["setup_case.py"] = (case[:i] + case[j:]).encode()
    code = files["guidance.py"].decode()
    code = code[:code.index("        for frames, order in")] + '''        import distill
        replay = params["replay"]
        if report["anchor_sha256"] != replay["anchor"] or report["text_hashes"] != replay["text"]:
            raise ValueError("Different conditioning")
        report["scope"] = "One-second terminal interval test"
        report["control"] = replay["control"]
        distill.trial(core, params, towers, pool, emb, initial, report,
                      artifact, check, measure, deadline, pending)
        return pending, report["adapter_outcome"] != "returned"
'''
    files["guidance.py"] = code.encode()
    code = files["distill.py"].decode()
    code = replace(code, 'grid = schedule(16, job["shift"])', '''grid = schedule(16, job["shift"])
        replay = params["replay"]
        # Restore the missing 3/50, 2/50 and 1/50 points on the same shifted grid.
        grid = grid[:-1] + [(12.0*i)/(50.0+11.0*i) for i in (3, 2, 1)] + [0.]''')
    code = replace(code, "publisher 50-grid distillation indices", "publisher 16 plus three terminal points")
    code = replace(code, 'f"step16-{seed}", seed=seed, steps=16', 'f"tail19-{seed}", seed=seed, steps=19')
    code = replace(code, "                prior = t.calls.copy()", '''                if core.latent_hash(out) != replay["initial"][i]:
                    raise ValueError("Input noise changed")
                prior = t.calls.copy()''')
    code = replace(code, '                    out[:, :, 1:] += (sigma-end)*result[:, :, 1:]',
                   '''                    if len(row["steps"]) == 15:
                        legacy = out.clone()
                        legacy[:, :, 1:] += sigma*result[:, :, 1:]
                        row["replayed"] = core.latent_hash(legacy)
                        if row["replayed"] != replay["latent"][i]:
                            raise ValueError("Original 16-step trajectory did not reproduce")
                        del legacy
                    out[:, :, 1:] += (sigma-end)*result[:, :, 1:]''')
    code = replace(code, 'row["blocks"][i]!=48*16 or sum(row["blocks"])!=48*16',
                   'row["blocks"][i]!=48*19 or sum(row["blocks"])!=48*19')
    files["distill.py"] = code.encode()
    for k, v in files.items():
        if k.endswith(".py"):
            compile(v, k, "exec")


def audit(folder):
    from scripts.dual.launch import Dual
    from scripts.dual.results import sample
    from scripts.phase30profile.adapter import schedule

    raw = (folder / "trial.json").read_bytes()
    d = json.loads(raw)
    worker = Dual(SimpleNamespace(mode="terminal", rig="rig3"))
    cfg = worker.params
    ref = cfg["replay"]
    require(d["mode"] == "terminal" and d["rig"] == "rig3" and d["count"] == 2 and
            d["billing_group"] == worker.prefix and d["pins"] == worker.pins and
            d["exact_devices"] and len(set(d["devices"])) == 2 and
            worker.digest == d["probe_sha256"] and {k: digest(v) for k, v in worker.files.items()} == d["input_sha256"]
            and all(d[k] == cfg[k] for k in ("checkpoint", "vae", "adapter", "seeds")) and
            d["requests"] == cfg["shots"] and d["control"] == ref["control"] and
            d["anchor_sha256"] == ref["anchor"] and d["text_hashes"] == ref["text"],
            "Wrong loader, host or control")
    require(d["phase"] == d["adapter_outcome"] == "returned" and not d.get("fault") and d["guard"] is False
            and not d["memory_events"]["oom_kill"] and d["closed_intervals"] == len(d["intervals"]) == 1
            and d["storage_released"] and d["mining_restored"] and d["intervals"][0]["count"] == 2
            and d["intervals"][0]["seconds"] == d["ready_seconds"] > 0, "Unreconciled trial")
    group, = d["profiles"]
    times = schedule(16, 12)[:-1] + [36/83, 24/72, 12/61]
    require(group["measure"]["done"] == [True, True] and len(group["runs"]) == d["setup"]["complete_samples"] == 2
            and len(d["artifacts"]) == 4, "Incomplete pair")
    runs = []
    for i, seed in enumerate(cfg["seeds"]):
        run = group["runs"][i]
        job = dict(cfg["shots"][0], output=f"tail19-{seed}", seed=seed, steps=19,
                   guidance=1., target=[1920, 1088, 17], negative_prompt_used=False,
                   scheduler="publisher 16 plus three terminal points")
        require(run["slot"] == i and run["blocks"] == ([912, 0] if i == 0 else [0, 912])
                and run["replayed"] == ref["latent"][i] and run["initial_sha256"] == ref["initial"][i]
                and [r["sigma"] for r in run["steps"]] == times
                and all(r["wall_s"] > 0 for r in run["steps"]), "Changed schedule or replay")
        name = job["output"] + ".npz"
        require(digest((folder / name).read_bytes()) == d["artifacts"][name], "Changed sample")
        runs.append(dict(**sample(folder, d, run, seed, job), diagnostic=False,
                         replayed=run["replayed"], seconds=run["elapsed_s"]))
    return dict(runs=runs, receipt_sha256=digest(raw), ready_seconds=d["ready_seconds"],
                batch_seconds=group["measure"]["wall_s"], creative_acceptance=None)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    write_new(args.folder / "audited.json", json_bytes(audit(args.folder)))
