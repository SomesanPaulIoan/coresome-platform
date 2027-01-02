"""Reconcile both expert paths with a returned Wan trial before publishing timings."""
import argparse
import csv
from io import StringIO
from pathlib import Path

from scripts.phase30.safepoint import json_bytes, write_new
from scripts.phase30profile.receipts import ARMS, gather, require, trace
from scripts.phase30profile.scorecard import compare, device_table, summary


def verify_stages(trial, *, replay=False):
    n = trial["count"]
    if replay:
        require(trial["mode"] == "i2v-replay" and trial["rig"] == "rig3" and n == 2, "Wrong replay")
    precisions = ("fp8",) if replay else ARMS
    names = ("high", "low")
    releases = trial["release_checks"]
    require([r["before"] for r in releases] == list(names), "Missing expert release")
    for item in releases:
        require(len(item["after"]) == n and all(0 <= g["allocated"] <= 2**30 for g in item["after"]),
                "Verify all ranks dropped the previous expert")
    require([(r["expert"], r["precision"]) for r in trial["conversions"]] ==
            [(name, arm) for name in names for arm in precisions], "Changing precision order")
    require([item["expert"] for item in trial["experts"]] == list(names), "Missing source weights")
    for item in trial["experts"]:
        require(len(item["order"]) == 40 and sorted(set(item["order"])) == list(range(n)) and
                sorted(item["order"]) == item["order"], "Invalid block placement")
        require(sorted(r["name"] for r in item["shards"]) ==
                [f'{item["expert"]}-{i}.safetensors' for i in range(1, 7)], "Wrong expert shards")
    hops = list(zip(range(n - 1), range(1, n))) * 2
    for run in trial["runs"]:
        cursor = 0
        require(len(run["stages"]) == 2, "Require both experts")
        for stage, model in zip(run["stages"], trial["experts"], strict=True):
            steps = stage["steps"]
            require(stage["first"] == cursor and stage["expert"] == model["expert"] and steps and
                    all(row["expert"] == stage["expert"] for row in steps), "Expert switch mismatch")
            require(stage["blocks"] == [2 * len(steps) * model["order"].count(i) for i in range(n)],
                    "Missing guided block evaluations")
            for row in steps:
                require([(h["src"], h["dst"]) for h in row["hops"]] == hops and
                        all(h["one_way"] > 0 and h["seconds"] > 0 for h in row["hops"]),
                        "Incomplete staged path")
            cursor += len(steps)
        require(cursor == trial["shot"]["steps"], "Incomplete solver")


def report(folder):
    group = gather(folder)
    trial, _, checksum = trace(folder)
    require(group["receipt_sha256"] == checksum and group["family"] in ("t2v", "i2v"), "Different trial")
    verify_stages(trial)
    fields = ("rig", "mode", "count", "cpu", "ram_mib", "torch", "cuda", "probe_sha256", "exact_devices",
              "closed_intervals", "storage_released", "mining_restored", "unaffected_miners", "adaptive_changes",
              "memory_events", "guard", "text_sha256", "shot")
    out = {k: trial[k] for k in fields}
    for key in ("model", "receipt_sha256", "scope", "ready_seconds", "usd_equivalent", "cold_to_weights_s",
                "download_s", "text_s", "anchor_s", "anchor", "seeds", "setup"):
        out[key] = group[key]
    out["summary"] = summary(group)
    if "cuda_to_selection" in group:
        out["cuda_to_selection"] = group["cuda_to_selection"]
    out["observed_kWh"] = sum(b["profile"]["observed_joules"] for b in group["setup"]["boards"]) / 3.6e6
    out["after_expert_allocated_bytes"] = [[g["allocated"] for g in s["after"]] for s in group["releases"]]
    out["weights_by_slot_bytes"] = group["weights"]
    out["expert_transfer_and_load_s"] = {m["expert"]: sum(r["transfer_and_load_s"] for r in m["shards"])
                                         for m in group["expert_load"]}
    out["reference_sha256"] = trial["input_sha256"].get("cast0.png")
    out["text_peak_allocated_bytes"] = [s["peak_allocated"] for s in trial["text_after"]]
    out["conditioning_peak_allocated_bytes"] = [s["peak_allocated"] for s in trial["anchor_after"]]
    out["takes"] = {}
    for run in trial["runs"]:
        name = f'{run["precision"]}-{run["seed"]}'
        measurement, = [r for r in group["runs"] if r["name"] == name]
        take = dict(initial=measurement["initial"], latent=measurement["latent"], decode_s=measurement["decode_s"],
                    encode_s=measurement["encode_s"], original_sha256=measurement["video"]["sha256"],
                    clock_review=measurement["video"].get("verified_by", "strict original"),
                    decode_peak_allocated_bytes=[s["peak_allocated"] for s in run["decode_memory"]])
        for stage in run["stages"]:
            take[stage["expert"]] = dict(steps=len(stage["steps"]), guidance=stage["steps"][0]["cfg"],
                                         seconds=stage["measure"]["wall_s"], blocks=stage["blocks"],
                                         peak_cgroup_bytes=stage["measure"]["peak_cgroup_bytes"],
                                         final=stage["latent_sha256"])
        out["takes"][name] = take
    out["creative_acceptance"] = None
    rows = compare(group)
    buf = StringIO()
    table = csv.DictWriter(buf, fieldnames=rows[0].keys(), lineterminator="\n")
    table.writeheader()
    table.writerows(rows)
    require(buf.getvalue().encode() == (folder / "Scorecard/paired.csv").read_bytes() and
            json_bytes(group) == (folder / "Scorecard/measurements.json").read_bytes() and
            json_bytes(out["summary"]) == (folder / "Scorecard/summary.json").read_bytes(), "Check saved measurements")
    return json_bytes(out), buf.getvalue().encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    evidence, table = report(args.trial)
    args.destination.mkdir(mode=0o700)
    write_new(args.destination / "review.json", evidence)
    write_new(args.destination / "paired.csv", table)
    write_new(args.destination / "devices.csv", device_table(gather(args.trial)))
