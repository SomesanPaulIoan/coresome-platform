"""Audit signed rotation artifacts, independent of the worker's own success flag."""
from dataclasses import asdict
import argparse
import json
from pathlib import Path

import torch

from scripts.dual.results import dense_run
from scripts.phase30.safepoint import digest, json_bytes, read_latent, write_new
from scripts.phase30.verify import verify_video
from scripts.phase30parity.launch import Rotation, PREFIX, q
from scripts.phase30parity.recipes import CAST, longcat, wan
from scripts.phase30profile.device_order import validate_order
from scripts.phase30profile.flow import schedule, RECIPES
from scripts.phase30profile.receipts import measure_steps, require
from scripts.phase30profile.launch import RATE
from scripts.phase30profile.wan_inputs import model


def wan_run(worker, family, archive):
    run, = worker["runs"]
    require(family in RECIPES and worker["task"] == family and worker["checkpoint"] == model(family)
            and run["precision"] == "fp8" and run["seed"] == 31100, "Wrong Wan pins or precision")
    require((worker.get("anchor_sha256") is not None) == (family == "i2v"), "Wrong conditioning")
    experts = ["high", "low"]
    require([r["expert"] for r in worker["experts"]] == experts and
            [r["expert"] for r in run["stages"]] == experts and
            [(r["expert"], r["precision"]) for r in worker["conversions"]] ==
            [(name, "fp8") for name in experts], "Missing expert")
    require([r["before"] for r in worker["release_checks"]] == experts and
            all(len(x["after"]) == 2 and max(g["allocated"] for g in x["after"]) <= 2**30
                for x in worker["release_checks"]), "Retained expert")
    cursor, state = 0, run["initial_sha256"]
    _, routes = schedule(family)
    for expert, stage in zip(worker["experts"], run["stages"], strict=True):
        order = expert["order"]
        name = expert["expert"]
        require(sorted(set(order)) == [0,1] and order == sorted(order) and len(order) == 40 and
                sorted(s["name"] for s in expert["shards"]) ==
                [f"{name}-{j}.safetensors" for j in range(1,7)], "Invalid expert layout")
        require(stage["first"] == cursor and stage["initial_sha256"] == state and
                stage["blocks"] == [2*len(stage["steps"])*order.count(i) for i in range(2)],
                "Discontinuous trajectory")
        for step in stage["steps"]:
            require(routes[cursor].items() <= step.items() and step["expert"] == name, "Wrong CFG or scheduler")
            cursor += 1
        state = stage["latent_sha256"]
    require(cursor == 40 and state == digest(archive.tobytes()), "Invalid final sample")
    measures = measure_steps(run["stages"], 2, family)
    return dict(denoise_s=measures["wall_s"], median_step_s=measures["median_step_s"],
                stages=[len(s["steps"]) for s in run["stages"]], recipe=asdict(RECIPES[family]),
                boards=measures["boards"], staged_bytes_each_way=measures["staged_bytes_each_direction"],
                bridges_s=measures["bridges_s"], initial=run["initial_sha256"], latent=state,
                decode_s=run["decode_s"], encode_s=run["video"]["encode_s"])


def cat_run(worker, rig, archive, *, frames=33):
    spec = longcat(rig, frames).params
    require(worker["checkpoint"] == spec["checkpoint"] and worker["vae"] == spec["vae"] and
            worker["resident_layers"] == (24 if rig == "rig2" else 12), "Wrong LongCat pins or placement")
    profile, = worker["profiles"]
    run, = profile["runs"]
    expected = dict(spec["shots"][0], seed=31100, output="dual-31100", target=[1920,1088,frames], diagnostic=False)
    require(profile["precision"] == "BF16 dual CFG" and run["job"] == expected, "Wrong LongCat method")
    anchor = archive[:, :, :1]
    require(digest(archive.tobytes()) == run["latent_sha256"] and
            digest(anchor.tobytes()) == worker["anchor_sha256"], "Lost reference or changed latent")
    initial = torch.randn(archive.shape, generator=torch.Generator().manual_seed(expected["seed"]))
    initial[:, :, :1] = torch.from_numpy(anchor)
    require(digest(initial.numpy().tobytes()) == run["initial_sha256"], "Unexpected initial field")
    measures = dense_run(run, worker["resident_layers"])
    overlap = 0
    for step in run["steps"]:
        require(len(step["hashes"]) == len(set(step["hashes"])) == 2, "Missing or identical CFG predictions")
        a, b = step["streams"]
        seconds = min(a["end"],b["end"]) - max(a["start"],b["start"])
        require(seconds > 0, "No overlap between GPU streams")
        overlap += seconds
    return dict(measures, recipe=expected, branch_span_overlap_s=overlap,
                initial=run["initial_sha256"], latent=run["latent_sha256"],
                decode_s=run["decode_s"], encode_s=run["video"]["encode_s"])


def closed(d):
    require(d["mode"] == "rotation" and d["billing_group"] == PREFIX and d["rig"] in ("rig2","rig3")
            and d["count"] == len(set(d["devices"])) == len(d["devices"]) == 2 and d["exact_devices"]
            and d["manifest"] == q.caps.WAN_IMAGE and d["pins"] == dict([q.caps.WAN_CACHE])
            and d["local"] == (q.caps.WAN_IMAGE if d["rig"] == "rig2" else q.caps.CLASSIC_CREATIVE_IMAGE)
            and d["mining_restored"] and d["storage_released"]
            and d["unaffected_miners"] == (3 if d["rig"] == "rig2" else 4)
            and d["closed_intervals"] == len(d["intervals"]) == 1, "Scope or closure mismatch")
    interval, = d["intervals"]
    require(interval["stopped_at"] and interval["count"] == 2
            and 0 < float(interval["seconds"]) == d["ready_seconds"], "Incomplete billing reconciliation")
    return float(RATE[d["rig"]]) * 2 * d["ready_seconds"] / 3600


def audit(folder):
    raw = (folder/"trial.json").read_bytes()
    d = json.loads(raw)
    cost = closed(d)
    rig = d["rig"]
    job = Rotation(rig)
    require(d["probe_sha256"] == job.digest and d["input_sha256"] == {k:digest(v) for k,v in job.files.items()}
            and d["result"] == "returned" and d["guard"] is False and not d.get("fault"),
            "Incomplete session or program drift")
    assets = {"cast0.png":CAST}
    results = []
    for index, (turn, plan) in enumerate(zip(d["steps"], job.plans, strict=True), 1):
        family, preset, src, limit, stem, pictures = plan
        w = turn["worker"]
        require(turn["number"] == index and turn["family"] == family and turn["preset"] == preset
                and turn["program"] == digest(src.encode()) and turn["status"] == "complete"
                and turn["previous"] == assets and w["guard"] is False and w["phase"] == "returned"
                and w["exact_devices"] and w["setup"]["complete_samples"] == 1 and not w.get("fault")
                and not w["memory_events"]["oom_kill"] and 0 < turn["worker_s"] <= limit, "Incomplete worker")
        order = validate_order(w["cuda_to_selection"],2)
        for readings in (turn["before_mib"],turn["after_mib"]):
            require(len(readings) == len(d["initial_mib"]) == 2 and
                    all(0 <= current <= baseline + 64 and 0 <= baseline < 512
                        for current,baseline in zip(readings,d["initial_mib"])), "Unreleased GPU")
        name = f"{index:02d}-{family}-"+stem
        for suffix in (".mp4",".npz"):
            path = folder / (name+suffix)
            require(path.is_file() and not path.is_symlink() and
                    digest(path.read_bytes()) == w["artifacts"][stem+suffix] == d["artifacts"][name+suffix],
                    "Changed artifact")
            assets[name+suffix] = d["artifacts"][name+suffix]
        require(turn["project_after"] == assets, "Project history mismatch")
        sample = read_latent((folder/(name+".npz")).read_bytes(), 9)
        media = verify_video(folder/(name+".mp4"),pictures,15,[1920,1088])
        require(not media["repeats"], "Repeated decoded frame")
        if family == "longcat":
            stats = cat_run(w,rig,sample)
        else:
            require(w["shot"] == wan(rig,2,family,33,"fp8").params["shot"], "Changed Wan settings")
            stats = wan_run(w,family,sample)
        require(len(w["setup"]["boards"]) == 2 and all(b["peak_c"] < 80 for b in w["setup"]["boards"]),
                "Missing board telemetry or thermal trip")
        results.append(dict(name=name, family=family, preset=preset, media=media, worker_s=turn["worker_s"],
                            before_mib=turn["before_mib"], after_mib=turn["after_mib"], cuda_to_selection=order,
                            setup=w["setup"], cold_to_weights_s=w["cold_to_weights_s"],
                            text_s=w["text_s"], anchor_s=w["anchor_s"], fetch_s=sum(w["downloads"].values()),
                            text=w.get("text_hashes",w.get("text_sha256")), anchor=w.get("anchor_sha256"), **stats))
    require(d["project"] == assets and len(d["artifacts"]) == 8, "Unexpected project content")
    match = {k:results[0][k] == results[2][k] for k in ("initial","anchor","text","latent","media")}
    return dict(receipt_sha256=digest(raw), rig=rig, count=2, ready_s=d["ready_seconds"],
                equivalent_usd=round(cost,8), storage_released=True, mining_restored=True,
                unchanged_miners=d["unaffected_miners"], comparison=match, runs=results, creative_acceptance=None)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    folder = parser.parse_args().folder
    result = audit(folder)
    write_new(folder / "audit.json", json_bytes(result))
    print(result["rig"], len(result["runs"]), result["comparison"])
