"""Audit one signed Dual job. Keep dense guidance latency separate from two-seed throughput."""
import argparse
import json
from pathlib import Path
from statistics import median
from types import SimpleNamespace

import torch

from scripts.dual.arena import LAYER_BYTES
from scripts.dual.launch import Dual
from scripts.phase30.safepoint import digest, json_bytes, read_latent, write_new
from scripts.phase30.verify import verify_video
from scripts.phase30profile.adapter import schedule
from scripts.phase30profile.launch import RATE, q
from scripts.phase30profile.receipts import require


def transport(rows, prefix):
    expected = (48 - prefix) * LAYER_BYTES
    require(prefix in (12, 24) and len(rows) == 2, "Wrong tower layout")
    for slot, r in enumerate(rows):
        require(r["device"] == slot and r["h2d_bytes"] == expected and
                0 <= r["start"] < r["end"] and r["span_ms"] > 0 and
                r["copy_engine_ms"] > 0 and r["copy_wait_ms"] >= 0, "Invalid stream")


def controls(rows, prefix):
    require([(r["frames"], r["parallel"]) for r in rows] ==
            [(17, False), (17, True), (17, True), (17, False), (77, True)], "Wrong control order")
    for r in rows:
        transport(r["streams"], prefix)
        require(r["blocks"] == [[48, 0], [0, 48]] and r["seconds"] > 0 and len(r["hashes"]) == 2,
                "Missing guidance branch")
        if r["frames"] == 17:
            for field in ("hashes", "noise", "velocity", "updated_sha256"):
                require(r[field] == rows[0][field], "Non-equivalent update " + field)
    # First serial pass retains block zero for CUPTI replay. Never time the replay as generation.
    parallel = median(r["seconds"] for r in rows[1:3])
    return dict(serial_s=rows[3]["seconds"], parallel_s=parallel,
                same_towers_step_ratio=rows[3]["seconds"] / parallel,
                diagnostic_77_step_s=rows[-1]["seconds"], diagnostic_77_updated=rows[-1]["updated_sha256"])


def dense_run(run, prefix):
    steps = run["steps"]
    require(run["measure"]["complete"] and len(steps) == 50, "Incomplete guided sample")
    for step in steps:
        require(step["parallel"] and 0 < step["seconds"] <= step["wall_s"], "Wrong step timing")
        transport(step["streams"], prefix)
    both = [r["streams"] for r in steps]
    stats = []
    for i, board in enumerate(run["measure"]["boards"]):
        stats.append(dict(h2d_bytes=sum(r[i]["h2d_bytes"] for r in both),
                          copy_engine_s=sum(r[i]["copy_engine_ms"] for r in both) / 1000,
                          exposed_copy_wait_s=sum(r[i]["copy_wait_ms"] for r in both) / 1000,
                          peak_allocated_bytes=run["post"][i]["peak_allocated"],
                          peak_reserved_bytes=run["post"][i]["peak_reserved"], **board))
    require(len(stats) == 2, "Missing telemetry")
    return dict(denoise_s=run["measure"]["wall_s"], median_step_s=median(s["wall_s"] for s in steps),
                boards=stats, role="one trajectory with two guidance branches")


def independent(group, prefix):
    require(group["measure"]["done"] == [True, True] and len(group["runs"]) == 2,
            "Incomplete adapter group")
    total = group["measure"]["wall_s"]
    times = []
    for slot, r in enumerate(group["runs"]):
        require(r["slot"] == slot and r["blocks"] == ([768, 0] if slot == 0 else [0, 768]),
                "Wrong adapter assignment")
        require([s["sigma"] for s in r["steps"]] == schedule(16, 12)[:-1] and
                all(s["wall_s"] > 0 and s["h2d_bytes"] == (48-prefix)*LAYER_BYTES for s in r["steps"]),
                "Changed adapter schedule or transport")
        times.append(r["elapsed_s"])
    require(0 < min(times) and max(times) <= total + .001, "Impossible two-seed time")
    return dict(batch_s=total, individual_denoise_s=times, samples_per_hour=7200 / total,
                boards=group["measure"]["boards"], role="two independent trajectories sharing host weights")


def sample(folder, d, run, seed, expected):
    require(run["job"] == expected, "Changed generation settings")
    name = expected["output"]
    latent = read_latent((folder / (name + ".npz")).read_bytes(), 5)
    anchor = latent[:, :, :1]
    require(digest(latent.tobytes()) == run["latent_sha256"] and
            digest(anchor.tobytes()) == d["anchor_sha256"], "Changed latent or anchor")
    z = torch.randn(latent.shape, generator=torch.Generator().manual_seed(seed))
    z[:, :, :1] = torch.from_numpy(anchor)
    require(digest(z.numpy().tobytes()) == run["initial_sha256"], "Wrong initial noise")
    video = verify_video(folder / (name + ".mp4"), 16, 15, [1920, 1088])
    require(video["sha256"] == d["artifacts"][name + ".mp4"], "Video digest mismatch")
    return dict(name=name, seed=seed, initial=run["initial_sha256"], latent=run["latent_sha256"],
                video=video, decode_s=run["decode_s"], encode_s=run["video"]["encode_s"])


def audit(folder):
    raw = (folder / "trial.json").read_bytes()
    d = json.loads(raw)
    require(d["mode"] in ("guided", "guided-buffer"), "Expected the paired guidance trial")
    task = Dual(SimpleNamespace(mode=d["mode"], rig=d["rig"]))
    cfg = task.params
    expected_image = q.caps.WAN_IMAGE if d["rig"] == "rig2" else q.caps.CLASSIC_CREATIVE_IMAGE
    require(not folder.is_symlink() and d["rig"] in ("rig2", "rig3", "rig4") and
            d["manifest"] == q.caps.WAN_IMAGE and d["local"] == expected_image and
            d["count"] == 2 and d["billing_group"] == task.prefix and
            d["pins"] == task.pins and d["probe_sha256"] == task.digest and
            d["input_sha256"] == {k: digest(v) for k, v in task.files.items()}, "Different worker")
    require(d["closed_intervals"] == len(d["intervals"]) == 1 and d["intervals"][0]["count"] == 2 and
            d["intervals"][0]["seconds"] == d["ready_seconds"] > 0 and d["storage_released"] and
            d["mining_restored"] and d["exact_devices"] and len(set(d["devices"])) == 2 and
            d["guard"] is False and not d.get("fault") and not d["memory_events"]["oom_kill"],
            "Reconcile failed or open trial")
    require(d["phase"] in ("partial", "returned") and d["requests"] == cfg["shots"] and
            all(d[k] == cfg[k] for k in ("checkpoint", "vae", "seeds")), "Changed baseline")
    prefix = d["resident_layers"]
    if d["mode"] == "guided-buffer":
        files = cfg["checkpoint"][2]
        expected = [(k, files[k][1]) for k in sorted(files) if k.startswith("dit--")]
        buf = d["buffer"]
        require(buf["capacity"] == max(n for _, n in expected)
                and [(s["name"], s["length"]) for s in buf["shards"]] == expected
                and sum(s["count"] for s in buf["shards"]) == 1022, "Unverified buffered DiT")
    require(prefix == (24 if d["rig"] == "rig2" else 12) and
            d["prefix_bytes_verified_per_card"] == prefix*LAYER_BYTES, "Incomplete resident matrices")
    stats = controls(d["comparisons"], prefix)
    first = d["first_block"]
    require(first["exact_replays"] in (0, 2) and
            (not first["timeline"]["available"] or first["exact_replays"] == 2), "Missing block replay")
    complete = d.get("adapter_outcome") == "returned"
    groups = d["profiles"]
    require(groups[0]["precision"] == "BF16 dual CFG" and len(groups[0]["runs"]) == 2, "Missing dense pair")
    if complete:
        require(d["adapter"] == cfg["adapter"] and len(groups) == 2, "Adapter revision changed")
        stats["adapter"] = independent(groups[1], prefix)
    expected_files = {f"{arm}-{s}.{ext}" for arm in (["dual", "step16"] if complete else ["dual"])
                      for s in cfg["seeds"] for ext in ("mp4", "npz")}
    require(set(d["artifacts"]) == expected_files and d["setup"]["complete_samples"]*2 == len(expected_files),
            "Check partial media before reporting")
    for name in expected_files:
        path = folder / name
        require(not path.is_symlink() and digest(path.read_bytes()) == d["artifacts"][name], "Changed artifact")
    runs = []
    for i, seed in enumerate(cfg["seeds"]):
        base = dict(cfg["shots"][0], seed=seed, target=[1920, 1088, 17])
        guided = groups[0]["runs"][i]
        job = dict(base, output=f"dual-{seed}", diagnostic=False)
        runs.append(dict(**sample(folder, d, guided, seed, job), **dense_run(guided, prefix)))
        if i == 0:
            require(guided["initial_sha256"] == d["comparisons"][0]["noise"] and
                    guided["steps"][0]["hashes"] == d["comparisons"][0]["hashes"] and
                    guided["steps"][0]["velocity"] == d["comparisons"][0]["velocity"],
                    "The timed run did not reproduce the warm control")
        if complete:
            fast = groups[1]["runs"][i]
            job = dict(base, output=f"step16-{seed}", steps=16, guidance=1., negative_prompt_used=False,
                       scheduler="publisher 50-grid distillation indices")
            item = sample(folder, d, fast, seed, job)
            require(item["initial"] == runs[-1]["initial"], "Unpaired adapter")
            runs.append(dict(**item, denoise_s=fast["elapsed_s"], role="one independent conditioned branch"))
    return dict(rig=d["rig"], receipt_sha256=digest(raw), anchor=d["anchor_sha256"], first_block=first,
                source_sha256=d["input_sha256"]["cast0.png"], text_sha256=d["text_hashes"],
                model=d["checkpoint"][:2], diagnostic_77_initial=d["comparisons"][-1]["noise"],
                comparisons=stats, adapter_outcome=d.get("adapter_outcome"), runs=runs,
                ready_s=d["ready_seconds"], usd_equivalent=d["ready_seconds"]*2*float(RATE[d["rig"]])/3600,
                setup=d["setup"], cold_to_weights_s=d["cold_to_weights_s"], creative_acceptance=None)


def matched(result, reference):
    """Compare full trajectories only against a complete, verified BF16 serial control."""
    require(result["rig"] == reference["rig"] and reference["family"] == "longcat" and
            result["anchor"] == reference["anchor"] and result["model"] == reference["model"],
            "Different hardware family, model or anchor")
    pairs = []
    for r in reference["runs"]:
        if r["precision"] != "bf16":
            continue
        if r["diagnostic"]:
            require(result["diagnostic_77_initial"] == r["initial"], "Unmatched diagnostic")
            pairs.append(dict(diagnostic=True, seed=r["seed"],
                              same_update=result["comparisons"]["diagnostic_77_updated"] == r["latent"]))
            continue
        dual, = [a for a in result["runs"] if a["name"] == "dual-" + str(r["seed"])]
        require(dual["initial"] == r["initial"], "Different random field")
        pairs.append(dict(diagnostic=False, seed=r["seed"], identical_latent=dual["latent"] == r["latent"],
                          same_file=dual["video"]["sha256"] == r["video"]["sha256"],
                          serial_denoise_s=r["denoising"]["wall_s"], dual_denoise_s=dual["denoise_s"],
                          ratio=r["denoising"]["wall_s"]/dual["denoise_s"]))
    require(len(pairs) == 3 and sum(p["diagnostic"] for p in pairs) == 1 and
            sorted(p["seed"] for p in pairs if not p["diagnostic"]) == [31100, 72103], "Incomplete reference")
    return dict(source_receipt=reference["receipt_sha256"], pairs=pairs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--control", type=Path)
    args = parser.parse_args()
    result = audit(args.folder)
    if args.control:
        from scripts.phase30profile.receipts import gather
        control = gather(args.control)
        raw = json.loads((args.control / "trial.json").read_bytes())
        require(raw["text_hashes"] == result["text_sha256"] and
                raw["input_sha256"]["cast0.png"] == result["source_sha256"], "Different conditioning")
        result["against_contiguous"] = matched(result, control)
    write_new(args.folder / "audited.json", json_bytes(result))
    print(result["rig"], result["comparisons"]["same_towers_step_ratio"], result["adapter_outcome"])
