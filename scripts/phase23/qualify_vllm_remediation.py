#!/usr/bin/env python3
"""Requalify the signed vLLM replacement on each exact same-NUMA TP2 scope."""

import argparse
import json
import re
import shlex
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.live_qualification import HOSTS, ControlBridge, qualify_case, request_ok, ssh_base, wait_for


SCOPES = {
    "blackwell": ("rig4", "NVIDIA GeForce RTX 5080", "qwen3-14b-awq", 2048),
    "ada": ("rig1", "NVIDIA GeForce RTX 4080 SUPER", "qwen3-32b-awq", 4096),
}

PERSISTENCE = """
import json
import subprocess
from pathlib import Path

marker = Path("/workspace/vllm-qualification-result").read_text()
gpus = subprocess.check_output(["nvidia-smi", "--query-gpu=uuid", "--format=csv,noheader"],
                               timeout=10, text=True).splitlines()
if len(set(gpus)) != 2 or not marker:
    raise RuntimeError("The exact restored workspace or assigned GPU count is unavailable.")
print("CORESOME_QUALIFICATION_JSON=" + json.dumps({"outputs": {"qualification_marker": marker}}))
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", choices=SCOPES, required=True)
    parser.add_argument("--publication", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--wait", type=int, default=0, metavar="SECONDS",
                        help="Wait for the already-staged image and an idle, online host.")
    args = parser.parse_args()
    if not 0 <= args.wait <= 600:
        parser.error("Choose a preflight wait between 0 and 600 seconds.")
    if args.output.exists():
        parser.error("Choose a new qualification report path.")
    rig, gpu, cache, context = SCOPES[args.scope]
    publication = json.loads(args.publication.read_bytes())
    digest = publication["registry_digest"]
    local_image = publication["host_image_ids"][rig]
    if not (all(re.fullmatch(r"sha256:[a-f0-9]{64}", identity) for identity in (digest, local_image))
            and publication["signature_verified"] and publication["spdx_attestation_verified"]
            and publication["image_publication_blockers"] == 0):
        raise RuntimeError("The exact image must pass digest, signature, SPDX and scan verification.")
    cache_path = ROOT / f"models/cache/{cache}.json"
    revision = json.loads(cache_path.read_bytes())["revision"]
    script = f"CACHE={cache!r}\nCONTEXT={context}\n" + Path(__file__).with_name("probe_vllm_remediation.py").read_text()
    compile(script, "<vllm qualification>", "exec")
    audit_key = Path.home() / ".ssh/pcg-rig-audit-ed25519"
    image = "100.106.202.56:9500/phase23/vllm-cuda-remediated@" + digest
    bridge = ControlBridge(Path.home() / ".ssh/pcg-hostinger-edge-ed25519", "100.119.169.43")
    try:
        def preflight():
            overview = request_ok(bridge, "GET", "/api/v1/overview")[1]
            host = next(item for item in overview["hosts"] if item["host_id"] == rig)
            if host["status"] != "ONLINE" or not host["scheduling_enabled"] or any(
                card.get("instance_id") or card.get("orphaned_local_claim")
                for card in overview["gpus"] if card["host_id"] == rig
            ):
                return None
            inspect = shlex.join(["sudo", "-n", "docker", "image", "inspect", "--format", "{{.Id}}", image])
            cached = subprocess.run(ssh_base(audit_key, *HOSTS[rig]) + [inspect], text=True,
                                    capture_output=True, timeout=20)
            if cached.returncode != 0:
                return None
            if cached.stdout.strip() != local_image:
                raise RuntimeError("The preloaded image differs from the signed host image identity.")
            return host

        host = (wait_for(preflight, timeout=args.wait, interval=10, label="an idle host with the signed image cached")
                if args.wait else preflight())
        if host is None:
            raise RuntimeError("The target host must be idle, online and already have the signed image cached.")
        if not any(item["state"] == "ready" and item["cache_id"] == cache and item["revision"] == revision
                   for item in host["model_cache"]["entries"]):
            raise RuntimeError("The exact model cache must already be verified on the target host.")
        storage = host["storage"]
        if min(storage["physical_available_bytes"] - storage["mandatory_reserve_bytes"],
               storage["remaining_uncommitted_bytes"]) < 2 * publication["size_bytes"]:
            raise RuntimeError("The target host cannot import this image with its storage guarantees.")
        with tempfile.TemporaryDirectory(prefix="coresome-vllm-remediation-") as directory:
            key = Path(directory) / "key"
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
            result = qualify_case(
                bridge, audit_key, key,
                key.with_suffix(".pub").read_text().strip(),
                image_ref=image,
                image_id=local_image, registry_digest=digest, template_id="vllm-cuda",
                template_version="phase23-1-candidate", cuda_version="13.2",
                suite="vllm-remediated-tp2", rig=rig, gpu_models=[gpu], gpu_count=2, require_same_numa=True,
                model_id=f"vllm-{cache}", model_cache_ids=[cache], model_cache_revisions={cache: revision},
                custom_script=script, workload_timeout_s=400, persistent_output_probe=PERSISTENCE,
            )
        if set(result["workload"].pop("visible_gpu_ids")) != set(result["gpu_uuids"]):
            raise RuntimeError("The workload runtime did not see exactly the two reserved devices.")
        for field in ("deployment_id", "gpu_uuids", "gpu_topologies", "host_key_fingerprint", "image_ref", "name"):
            result.pop(field, None)
        result["gpu_driver_versions"] = sorted(set(result["gpu_driver_versions"].values()))
        result["cache_revision"] = revision
        result["preflight_target_claims"] = 0
        with args.output.open("x") as output:
            json.dump(result, output, indent=2)
            output.write("\n")
    finally:
        bridge.close()


def interrupted(*_):
    raise KeyboardInterrupt


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupted)
    main()
