"""Reject unexpected fields and unreviewed values before building the public inventory."""
import json
from pathlib import Path

MANIFEST = Path(__file__).resolve().parents[2] / "web/src/home/infrastructure.json"
MEMORY = {"RTX 4080": 16, "RTX 4080 SUPER": 16, "RTX 4090": 24, "RTX 5080": 16}
PROCESSORS = {"Intel Core i9-10980XE": (18, 36), "AMD EPYC 7402P": (24, 48), "AMD EPYC 7402": (24, 48)}
WORKLOADS = {"Image generation", "Creator Studio Pro", "Video generation", "CUDA development"}


def validate(data):
    def require(ok):
        if not ok:
            raise ValueError("Invalid or unreviewed public hardware specification")

    require(set(data) == {"country", "nodes"} and data["country"] == "Romania")
    require(isinstance(data["nodes"], list) and data["nodes"])
    for node in data["nodes"]:
        require(set(node) == {"gpus", "cpu", "cores", "threads", "ramGiB", "nvmeBytes", "workload"})
        require(node["workload"] in WORKLOADS)
        require(PROCESSORS.get(node["cpu"]) == (node["cores"], node["threads"]))
        require(all(type(node[key]) is int and node[key] > 0 for key in ("ramGiB", "nvmeBytes", "cores", "threads")))
        require(isinstance(node["gpus"], list) and node["gpus"])
        # Each node has a single displayed per-board capacity.
        require(len({gpu["vramGiB"] for gpu in node["gpus"]}) == 1)
        for gpu in node["gpus"]:
            require(set(gpu) == {"count", "model", "vramGiB"})
            require(type(gpu["count"]) is int and gpu["count"] > 0)
            require(type(gpu["vramGiB"]) is int and MEMORY.get(gpu["model"]) == gpu["vramGiB"])


if __name__ == "__main__":
    validate(json.loads(MANIFEST.read_text()))
