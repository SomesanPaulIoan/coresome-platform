#!/usr/bin/env python3
"""Probe managed streaming and compare fixed direct Ollama routes on timeout."""

import argparse
import json
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase21_2.qualify_ollama_remediation import CACHE, DIGEST, IMAGE, SCOPES
from tools.live_qualification import ControlBridge, qualify_case, request_ok


DEPLOYED_HISTORY = r"""
import json
import time
import urllib.request

model = "qwen2.5:0.5b"

def managed(path, payload=None):
    body = None if payload is None else json.dumps(payload).encode()
    request = urllib.request.Request("http://127.0.0.1:8899" + path, data=body,
                                     headers={"Content-Type": "application/json"})
    return urllib.request.urlopen(request, timeout=165)

with managed("/api/meta") as result:
    metadata = json.load(result)
assert metadata["chat_history"] and any(item["id"] == model and item["state"] == "ready" for item in metadata["models"])
messages = [{"role": "system", "content": "Answer very briefly."},
            {"role": "user", "content": "Name one color found in a rainbow."}]
path = "/api/chat/history?model=qwen2.5%3A0.5b"
with managed(path) as result:
    assert json.load(result)["messages"] == []
first = None
packets = 0
answer = []
started = time.monotonic()
with managed("/api/chat/stream", {"model": model, "messages": messages, "max_tokens": 16}) as stream:
    for line in stream:
        event = json.loads(line)
        if event["type"] == "delta":
            packets += 1
            answer.append(event["text"])
            if first is None:
                first = time.monotonic() - started
        elif event["type"] in ("done", "error"):
            assert event["type"] == "done" and event.get("history_saved") is not False
            metrics = {name: event.get(name) for name in
                       ("input_tokens", "output_tokens", "context_limit", "tokens_per_second")}
            break
    else:
        raise RuntimeError("The live stream ended before its terminal event.")
assert first is not None and packets > 0 and metrics["output_tokens"] > 0
with managed(path) as result:
    saved = json.load(result)["messages"]
    assert saved == [*messages, {"role": "assistant", "content": "".join(answer)}]
named = metadata.get("named_conversations") is True
if named:
    def change(action, **changes):
        with managed(path) as response:
            version = json.load(response)["version"]
        with managed("/api/chat/history", {"model": model, "version": version,
                                           "action": action, **changes}) as response:
            return json.load(response)

    new = change("create", name="Second conversation")
    assert not new["messages"] and len(new["chats"]) == 2
    assert change("rename", name="Travel")["chats"][-1]["name"] == "Travel"
    assert change("open", id="main")["messages"] == saved
    assert not change("open", id=new["active"])["messages"]
    assert change("delete", id=new["active"])["messages"] == saved
with managed("/api/chat/history/clear", {"model": model}) as result:
    assert json.load(result)["cleared"]
with managed(path) as result:
    assert json.load(result)["messages"] == []
print("CORESOME_QUALIFICATION_JSON=" + json.dumps({
    "measured_deployed_workload_helper": True, "stream_delta_events": packets,
    "first_visible_text_seconds": round(first, 3), "terminal_metrics": metrics,
    "durable_history_roundtrip_and_clear": True, "named_create_rename_switch_delete": named,
}))
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", choices=SCOPES, required=True)
    parser.add_argument("--replacement", action="store_true")
    parser.add_argument("--direct-cold-first", action="store_true",
                        help="Measure the first native request, then test the managed stream with a resident runner.")
    parser.add_argument("--deployed-history", action="store_true", help="Exercise the installed workload helper.")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--phase243", action="store_true", help="Use the dedicated Phase 24.3 ledger prefix and sublimit.")
    args = parser.parse_args()
    if args.phase243 and (not args.replacement or args.scope not in ("rig3", "rig4")
                          or (args.deployed_history and args.scope != "rig3")):
        parser.error("Use only the isolated signed RTX 5080 candidate for this probe.")
    rig, gpu, local_id, same_numa = SCOPES[args.scope]
    revision = json.loads((ROOT / "models/cache" / (CACHE + ".json")).read_text())["revision"]
    image, digest = IMAGE, DIGEST
    if not args.replacement:
        evidence = {"rig1-4080": "r1-4080", "rig1-4080-super": "r1-4080s",
                    "rig2": "r2-4090", "rig3": "r3-5080", "rig4": "r4-5080"}[args.scope]
        previous = json.loads((ROOT / f"docs/evidence/phase5_final/requalification/ollama-{evidence}.json").read_text())["result"]
        image, local_id, digest = (previous[field] for field in ("image_ref", "image_id", "registry_digest"))
    if args.deployed_history:
        if args.direct_cold_first:
            parser.error("Choose either the deployed history or the isolated direct-cold-first probe.")
        probe = DEPLOYED_HISTORY
    else:
        names = ("application_server", "creator_a14b", "creator_capabilities", "creator_media", "creator_narration", "creator_portability",
                 "creator_queue", "creator_qwen_image", "creator_wan_i2v", "creator_storyboard", "creator_storyboard_cpu")
        modules = {name + ".py": (ROOT / "coresome" / (name + ".py")).read_text() for name in names}
        probe = f"MODULES = {modules!r}\nNATIVE_FIRST = {args.direct_cold_first!r}\n" + Path(__file__).with_name(
            "probe_playground.py"
        ).read_text()
    if args.output.exists():
        parser.error("Choose a new evidence path.")
    bridge = ControlBridge(Path.home() / ".ssh/pcg-hostinger-edge-ed25519", "100.119.169.43")
    try:
        if args.phase243:
            from scripts.phase24_3.budget import check_host
            check_host(bridge, rig, 320)
        overview = request_ok(bridge, "GET", "/api/v1/overview")[1]
        host = next(item for item in overview["hosts"] if item["host_id"] == rig)
        if args.phase243 and args.deployed_history and (
                host["agent_version"] != "0.4.47-playground-blackwell" or host["status"] != "ONLINE"
                or not host["scheduling_enabled"]):
            raise RuntimeError("The qualified Playground release is unavailable.")
        if any(card.get("instance_id") for card in overview["gpus"] if card["host_id"] == rig):
            raise RuntimeError("The chosen Ollama host already has active claims.")
        if not any(item["cache_id"] == CACHE and item["state"] == "ready" and item["revision"] == revision
                   for item in host["model_cache"]["entries"]):
            raise RuntimeError("The exact Ollama checkpoint is unavailable on the target host.")
        with tempfile.TemporaryDirectory(prefix="coresome-playground-") as directory:
            key = Path(directory) / "key"
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
            result = qualify_case(
                bridge, Path.home() / ".ssh/pcg-rig-audit-ed25519", key,
                key.with_suffix(".pub").read_text().strip(),
                image_ref=image, image_id=local_id, registry_digest=digest,
                template_id="ollama", template_version="phase5s", cuda_version="12.8.1",
                suite="phase243-playground" if args.phase243 else "phase23-2-playground-history" if args.deployed_history else
                "ollama-playground-replacement" if args.replacement else "ollama-playground",
                rig=rig, gpu_models=[gpu], gpu_count=1, require_same_numa=same_numa,
                model_id=CACHE, model_cache_ids=[CACHE], model_cache_revisions={CACHE: revision},
                custom_script=probe, workload_timeout_s=320,
            )
        for field in ("deployment_id", "gpu_uuids", "gpu_topologies", "host_key_fingerprint", "image_ref", "name"):
            result.pop(field, None)
        if args.deployed_history:
            result.pop("rig", None)
            if args.phase243 and not result["workload"]["named_create_rename_switch_delete"]:
                raise RuntimeError("The installed helper did not expose named conversations.")
        result["gpu_driver_versions"] = sorted(set(result["gpu_driver_versions"].values()))
        result["base_model_revision"] = revision
        result["preflight_target_claims"] = 0
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2) + "\n")
    finally:
        bridge.close()


def interrupted(*_):
    raise KeyboardInterrupt


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupted)
    main()
