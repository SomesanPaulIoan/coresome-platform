"""Combine decoded media checks with host and cgroup memory measurements for a qualification run."""
import argparse
import hashlib
import json
from pathlib import Path


def summarize(directory):
    record = json.loads((directory / "run.json").read_bytes())
    review = json.loads((directory / "qa.json").read_bytes())
    work = record["workload"]
    name = "master.mp4" if "master.mp4" in work["sha256"] else "sample.mp4"
    digest = hashlib.sha256((directory / name).read_bytes()).hexdigest()
    if not (record["terminated"] and record["exact_gpu_scope"] and digest == work["sha256"][name]
            and review["decoded"] == work["frames"] and review["timestamps_exact"]
            and review["rate"] == work["fps"] and review["size"] == work.get("export",work.get("encoded"))):
        raise ValueError(f"Check media, scope and timing in {directory.name}.")
    result = dict(suite=record["suite"],gpu_count=record["gpu_count"],native=work["native"],
                  steps=work.get("steps"),seed=work.get("seed"),sha256=digest,stream=review,
                  host_ram_sampled_peak_bytes=None,container_memory_peak_bytes=work["container_peak_bytes"])
    memory = directory.with_name(directory.name+"-host-ram")
    if memory.is_file():
        samples = list(map(int,memory.read_text().split()))
        if not samples or min(samples)<=0:
            raise ValueError("Check host memory readings.")
        result.update(host_ram_sampled_peak_bytes=max(samples),samples=len(samples))
    if (directory/"motion.json").is_file():
        motion=json.loads((directory/"motion.json").read_text())
        result["transitions"]=[row[0] for row in motion["per_clip"][1:]]
    return result


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("take",nargs="+",type=Path)
    args=parser.parse_args()
    reports={folder.name:summarize(folder) for folder in args.take}
    if len(reports)!=len(args.take):
        parser.error("Use distinct take names.")
    method = ("MemTotal minus MemAvailable at intervals of 2 s on 4090, 4 s on 5080, including provisioning "
              "and cleanup. Host totals include unrelated system use. Cgroups include charged cache. "
              "Host baseline for the opening sample was unavailable.")
    print(json.dumps(dict(host_ram_method=method,samples=reports),indent=2))
