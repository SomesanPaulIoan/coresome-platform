"""One-second I2V replay on the same host with two 5080s instead of three."""
from collections import Counter
import hashlib
import inspect
import json
from pathlib import Path

from scripts.phase29audit.cases import replace


CONTROL = Path(__file__).resolve().parents[2] / "docs/evidence/phase30/wan-i2v-5080-trio.json"
PIN = "0ff3b85fd8f3a7b1c53350f91cfc80fb91adcda02beb9af935eb932d1d270450"


def control():
    data = CONTROL.read_bytes()
    if CONTROL.is_symlink() or hashlib.sha256(data).hexdigest() != PIN:
        raise ValueError("Check prior I2V evidence")
    return json.loads(data)


def pack_arriving(name, expert):
    """Use exactly the original BF16 cast and row scales before accepting another tensor."""
    from precision import pack, selected
    if not name.startswith("blocks."):
        return
    _, number, key = name.split(".", 2)
    if not key.endswith(".weight") or not selected("fp8", "wan", int(number), key[:-7]):
        return
    layer = expert.layers[int(number)]
    layer[key] = pack(layer[key])


def adapt(task):
    base = control()
    if (task.params["boards"] != 2 or task.params["task"] != "i2v" or task.params["shot"] != base["shot"] or
            task.params["checkpoint"][:2] != base["model"] or task.params["seeds"] != base["seeds"] or
            hashlib.sha256(task.files["cast0.png"]).hexdigest() != base["reference_sha256"]):
        raise ValueError("Require the identical reference, two seeds and both experts")
    initial = [base["takes"][f"fp8-{s}"]["initial"] for s in base["seeds"]]
    task.params.update(precisions=["fp8"], match=dict(receipt=base["receipt_sha256"], initial=initial,
                                                      anchor=base["anchor"], text=base["text_sha256"]))
    code = task.files["setup_case.py"].decode()
    code = replace(code, "def load(params,stage,report,check,meter):",
                   inspect.getsource(pack_arriving) + "\n\ndef load(params,stage,report,check,meter):")
    code = replace(code, "                expert.tensor(k,w)",
                   "                expert.tensor(k,w)\n                pack_arriving(k,expert)")
    code = replace(code, '    for stage in ("high","low"):', '''    match=report["match"]=params["match"]
    assert report["text_sha256"]==match["text"] and report["anchor_sha256"]==match["anchor"]
    assert [s.info["initial_sha256"] for s in scenes]==match["initial"]
    for stage in ("high","low"):''')
    task.files["setup_case.py"] = code.encode()


def totals(parts):
    combined = Counter()
    for part in parts:
        combined.update(part)
    return dict(combined)


def audit(folder):
    import av
    import numpy as np
    from scripts.phase30profile.flow import schedule
    from scripts.phase30profile.launch import RATE
    from scripts.phase30profile.receipts import trace, measure_steps, require, sha
    from scripts.phase30profile.wan_clock import check
    from scripts.phase30profile.wan_evidence import verify_stages

    base = control()
    trial, job, fingerprint = trace(folder)
    reference = folder.parent / "rig3-3-i2v-pair"
    old, _, prior = trace(reference)
    verify_stages(old)
    verify_stages(trial, replay=True)
    require(fingerprint != prior == base["receipt_sha256"] and job.mode == "i2v-replay" and
            job.params["match"] == trial["match"] and trial["setup"]["complete_samples"] == len(trial["runs"]) == 2,
            "Incomplete two-board repeat")
    require(trial["task"] == "i2v" and old["shot"] == trial["shot"] == base["shot"] and
            trial["checkpoint"] == old["checkpoint"] and trial["input_sha256"]["cast0.png"] == base["reference_sha256"]
            and trial["anchor_sha256"] == base["anchor"] and trial["text_sha256"] == base["text_sha256"],
            "Mismatched inputs")
    previous = [s for s in old["conversions"] if s["precision"] == "fp8"]
    for new, earlier in zip(trial["conversions"], previous, strict=True):
        require(totals(new["weights"]) == totals(earlier["weights"]), "Weight census changed")
    require(all(x["order"] == [0] * 20 + [1] * 20 for x in trial["experts"]), "Unexpected block ownership")
    require(set(trial["artifacts"]) == {f"fp8-{s}.{ext}" for s in base["seeds"] for ext in ("mp4", "npz")},
            "Incomplete source media")
    _, route = schedule("i2v")
    results = []
    for row, seed in zip(trial["runs"], base["seeds"], strict=True):
        name = f"fp8-{seed}"
        before = base["takes"][name]
        stages = row["stages"]
        require(row["seed"] == seed and row["precision"] == "fp8" and
                row["initial_sha256"] == before["initial"] == stages[0]["initial_sha256"] and
                stages[0]["latent_sha256"] == stages[1]["initial_sha256"], "Changed initial or handoff state")
        require([{k: item[k] for k in ("expert", "t", "cfg")} for s in stages for item in s["steps"]] == route,
                "Changed routing")
        with np.load(folder / (name + ".npz"), allow_pickle=False) as archive:
            samples = archive["samples"]
            require(samples.shape == (1, 16, 5, 136, 240) and samples.dtype == np.float32 and
                    np.isfinite(samples).all() and sha(samples.tobytes()) == stages[1]["latent_sha256"],
                    "Changed final samples")
        video = check(folder / (name + ".mp4"))
        require(not video["repeats"] and video["sha256"] == trial["artifacts"][name + ".mp4"] and
                before["original_sha256"] == old["artifacts"][name + ".mp4"], "Changed media")
        with av.open(str(folder / (name + ".mp4"))) as a, av.open(str(reference / (name + ".mp4"))) as b:
            for clip in (a, b):
                clip.streams.video[0].codec_context.thread_count = 2
            checks = [np.array_equal(f.to_ndarray(), g.to_ndarray())
                      for f, g in zip(a.decode(video=0), b.decode(video=0), strict=True)]
        require(len(checks) == 17, "Missing picture")
        details = measure_steps(stages, 2, "wan")
        results.append(dict(name=name, seed=seed, video=video, diagnostic=False, denoising=details,
                            high_equal=stages[0]["latent_sha256"] == before["high"]["final"],
                            low_equal=stages[1]["latent_sha256"] == before["low"]["final"],
                            original_sha256=before["original_sha256"], yuv_equal=checks,
                            trio_s=sum(before[k]["seconds"] for k in ("high", "low")),
                            decode_s=row["decode_s"], encode_s=row["video"]["encode_s"]))
    keys = ("rig", "count", "cuda_to_selection", "probe_sha256", "input_sha256", "closed_intervals",
            "storage_released", "mining_restored", "unaffected_miners", "adaptive_changes", "setup",
            "conversions", "memory_events", "torch", "cuda", "cold_to_weights_s", "ready_seconds")
    return dict(**{k: trial[k] for k in keys}, runs=results, receipt_sha256=fingerprint, control_sha256=prior,
                download_s=sum(trial["downloads"].values()), text_s=trial["text_s"], anchor_s=trial["anchor_s"],
                equivalent_usd=trial["ready_seconds"] * 2 * float(RATE["rig3"]) / 3600,
                observed_kWh=sum(b["profile"]["observed_joules"] for b in trial["setup"]["boards"]) / 3.6e6,
                creative_acceptance=None)


if __name__ == "__main__":
    import argparse
    from scripts.phase30.safepoint import json_bytes, write_new
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    folder = parser.parse_args().folder
    result = audit(folder)
    write_new(folder / "audit.json", json_bytes(result))
    for run in result["runs"]:
        print(run["name"], run["trio_s"], run["denoising"]["wall_s"], sum(run["yuv_equal"]))
