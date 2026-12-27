#!/usr/bin/env python3
"""Install the signed-image Training Studio profiles on their exact idle hosts."""

import argparse
import json
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase22 import release_wan_blackwell as agent
from scripts.phase22 import release_wan_native as wan
from tools.live_qualification import ControlBridge, HOSTS, ssh_base


PROFILES = {
    "rig1": ("346db95", "0.4.18", "0.4.32-training-ada", "ada-qlora", "qlora", 4, "NVIDIA GeForce RTX 4080 SUPER"),
    "rig4": ("1ee2781", "0.4.22", "0.4.32-training-blackwell", "blackwell-lora", "lora", 5, "NVIDIA GeForce RTX 5080"),
}
EVIDENCE = ROOT / "docs/evidence/phase23-1"
PUBLICATION = ROOT / "docs/evidence/phase23/training-candidate-supply-chain/publication.json"


def verify_candidate(rig):
    _, _, _, filename, method, miners, gpu = PROFILES[rig]
    publication = json.loads(PUBLICATION.read_bytes())
    record = json.loads((EVIDENCE / f"guided-training-{filename}.json").read_bytes())
    job = record["workload"]
    if not (publication["image_publication_blockers"] == 0 and publication["signature_verified"]
            and publication["spdx_attestation_verified"] and record["registry_digest"] == publication["registry_digest"]
            and record["image_id"] == publication["host_image_ids"][rig] and record["rig"] == rig
            and record["gpu_count"] == 1 and record["gpu_models"] == [gpu] and record["terminated"]
            and record["preflight_target_claims"] == 0 and record["power_limits_unchanged"]
            and record["unrelated_miners_verified"] == miners - 1 and job["guided_routes"] and job["mode"] == method
            and job["dataset"]["invalid"] == 0 and job["resumed_from"] and job["final_step"] == 20
            and job["metrics"]["adapter_bytes"] > 0):
        raise RuntimeError("The exact signed guided training candidate did not pass its physical workflow.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--host", choices=PROFILES, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--activate", action="store_true")
    parser.add_argument("--replace-previous", type=Path,
                        help="Replace the exact previously installed training candidate.")
    args = parser.parse_args()
    if args.output.exists() or not re.fullmatch(r"[a-f0-9]{7,40}", args.source_commit):
        parser.error("Provide a committed source revision and a new evidence path.")
    verify_candidate(args.host)
    base, baseline, version, _, method, miners, _ = PROFILES[args.host]
    helpers = {name: agent.git_file(args.source_commit, f"coresome/{name}.py") for name in agent.HELPERS}
    with tempfile.TemporaryDirectory(prefix="coresome-training-release-") as directory:
        archive, before, after = agent.make_archive(
            Path(directory), args.source_commit, helpers, baseline=base, baseline_version=baseline, version=version,
            extra_helpers=("runtime_supervisor",),
        )
        if args.replace_previous:
            previous = json.loads(args.replace_previous.read_bytes())
            expected = version.replace("0.4.32", "0.4.31", 1)
            if (previous["release"] != expected or previous["source_commit"] != args.source_commit
                    or previous["rig"] != args.host or previous["activated"] is not True):
                raise RuntimeError("The previous installed release does not match the candidate.")
            baseline = expected
            before = {path: checksum for path, checksum in after.items()
                      if not path.startswith("coresome/training_helpers/")}
            original = agent.git_file(base, "coresome/__init__.py").replace(
                previous["baseline"].encode(), baseline.encode(),
            )
            before["coresome/__init__.py"] = agent.hashlib.sha256(original).hexdigest()
        result = {"source_commit": args.source_commit, "release": version, "activated": False,
                  "method": method, "archive_sha256": wan.digest(archive)}
        if args.activate:
            key = Path.home() / ".ssh/pcg-hostinger-edge-ed25519"
            audit = Path.home() / ".ssh/pcg-rig-audit-ed25519"
            controller = ssh_base(key, "root", wan.CONTROLLER)
            backup = agent.verify_agent_backup(controller)
            bridge = ControlBridge(key, wan.CONTROLLER)
            try:
                result.update(agent.activate(bridge, ssh_base(audit, *HOSTS[args.host]),
                                             controller, audit, archive, before, after,
                                             rig=args.host, baseline=baseline, version=version, miner_count=miners,
                                             feature="Training Studio"),
                              activated=True, backup=backup)
            finally:
                bridge.close()
        with args.output.open("x") as output:
            json.dump(result, output, indent=2)
            output.write("\n")


if __name__ == "__main__":
    main()
