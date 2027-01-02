"""Single 16/24 GiB device or matched 5080 pair comparison with explicit SSH staging inside a new encrypted QA volume.

The normal canary only supports mounted caches. Use the same signed placement, host
authentication and release checks, with a bounded binary stream for review-only weights.
"""

import hashlib
import json
import shlex
import signal
import subprocess
import time
import uuid
from pathlib import Path

from scripts.phase29 import qualify as q
from tools.live_qualification import ssh_base


def transfer(key, ready, known, manifest, root):
    ssh = ready["ssh"]
    start = time.monotonic()
    for entry in manifest["files"]:
        src = root / Path(entry["path"]).name
        # Only synthetic starter ZIPs may enter the input directory here.
        folder = "models"
        if manifest.get("samples"):
            assert entry["path"] in ("Costa.zip", "Cast.zip")
            folder = "input"
        else:
            assert entry["path"].endswith(".safetensors")
            assert Path(entry["path"]).parts[0] in (
                "text_encoders",
                "diffusion_models",
                "vae",
            )
            assert len(Path(entry["path"]).parts) == 2
        program = f"""
import hashlib,os,sys,shutil
from pathlib import Path
path=Path("/workspace/ComfyUI")/{folder!r}/{entry["path"]!r}
assert path.resolve()==path and shutil.disk_usage("/workspace").free>{entry["size_bytes"]}+2**30
path.parent.mkdir(parents=True,exist_ok=True)
h=hashlib.sha256()
with path.open("xb") as f:
    while data:=sys.stdin.buffer.read(2**20):
        f.write(data)
        h.update(data)
    assert f.tell()=={entry["size_bytes"]} and h.hexdigest()=={entry["sha256"]!r}
    f.flush()
    os.fsync(f.fileno())
path.chmod(0o400)
"""
        cmd = ssh_base(key, ssh["user"], ssh["host"], int(ssh["port"]), known) + [
            "python3 -c " + shlex.quote(program)
        ]
        with src.open("rb") as f:
            proc = subprocess.run(
                cmd,
                check=False,
                stdin=f,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=max(10, 1100 - (time.monotonic() - start)),
            )
            if proc.returncode:
                raise RuntimeError("Encrypted staging failed for " + src.name)
        print("Verified in rental", src.name, flush=True)
    return time.monotonic() - start


def select(candidates, count):
    if count == 1:
        return sorted(candidates, key=lambda g: g["temperature_c"])[:1]
    assert count == 2
    from itertools import combinations

    pairs = []
    for a, b in combinations(candidates, 2):
        node = (a.get("topology") or {}).get("numa_node")
        if (
            type(node) is int
            and node >= 0
            and type((b.get("topology") or {}).get("numa_node")) is int
            and node == (b.get("topology") or {}).get("numa_node")
            and a["uuid"] != b["uuid"]
            and a["model"] == b["model"] == "NVIDIA GeForce RTX 5080"
        ):
            pairs.append([a, b])
    return min(
        pairs,
        key=lambda pair: sorted((g["temperature_c"] for g in pair), reverse=True),
        default=[],
    )


def run(args, bridge, tmp, task):
    rig = args.rig
    count = args.count
    assert count == 1 or (
        count == 2
        and rig in ("rig3", "rig4")
        and task.params.get("dual")
        and args.mode == "fp8mixed"
    )
    pins = task.pins
    files = task.params["staging"]["files"]
    for entry in files:
        src = args.weights / Path(entry["path"]).name
        assert (
            src.resolve() == src
            and src.is_file()
            and src.stat().st_size == entry["size_bytes"]
        )
        with src.open("rb") as f:
            assert hashlib.file_digest(f, "sha256").hexdigest() == entry["sha256"]

    def api(path, body=None, label=None):
        code, data = bridge.request(
            "GET" if body is None else "POST",
            "/api/v1/" + path,
            body=body,
            idempotency=label,
        )
        if not 200 <= code < 300:
            raise RuntimeError(f"Scheduler status {code} during {path.split('/')[0]}")
        return data

    def inventory():
        view = api("overview")
        return (
            next(h for h in view["hosts"] if h["host_id"] == rig),
            [g for g in view["gpus"] if g["host_id"] == rig],
            view["instances"],
        )

    def wait(path, status):
        def read():
            state = api(path)
            if state["status"] == status:
                return state
            if status == "READY" and state["status"] in (
                "INTERRUPTED",
                "TERMINATED",
                "FAILED",
            ):
                raise RuntimeError("Provisioning stopped")

        return q.wait_for(read, timeout=360, interval=3, label=status)

    from scripts.creative.trial import Trial

    Trial.reserve(task, api("usage")["intervals"], rig, count, task.limit)

    def eligible_snapshot():
        before = q.host_snapshot(rig, q.AUDIT)
        h, boards, instances = inventory()
        assert all(
            i["status"] == "TERMINATED" for i in instances if i["host_id"] == rig
        )
        assert all(
            g["state"] == "MINING"
            and not g.get("instance_id")
            and not g.get("orphaned_local_claim")
            for g in boards
        )
        assert set(before["miners"]) == {q.miner_name(g["uuid"]) for g in boards}
        candidates = [
            g
            for g in boards
            if not q.reason(h, g)
            and g["commercial_qualified"]
            and (
                rig != "rig1"
                or g["model"].endswith("4080" if args.base4080 else "4080 SUPER")
            )
        ]
        candidates = select(candidates, count)
        if (
            candidates
            and count * h["storage"]["included_workspace_gib_per_gpu"] * 1024**3
            > task.params["staging"]["total_bytes"] + 5 * 1024**3
        ):
            return before, h, boards, candidates
        return None

    # After an independent rental closes, the controller can briefly have a
    # mining heartbeat without a fresh filesystem sample. Reserve nothing until both pass.
    before, h, boards, candidates = q.wait_for(
        eligible_snapshot, timeout=185, interval=10, label="qualified capacity"
    )
    device = candidates[0]
    assert (rig, device["model"]) in q.caps.IMAGE_DEVICES and len(boards) == len(
        {g["uuid"] for g in boards}
    )
    selected = [g["uuid"] for g in candidates]
    assert len(set(selected)) == count
    current = {
        x["cache_id"]: x["revision"]
        for x in h["model_cache"]["entries"]
        if x["state"] == "ready"
    }
    assert pins.items() <= current.items()
    storage = h["storage"]
    cpu = q.cpu_range(
        storage["free_vcpus"], len(storage["included_eligible_gpu_uuids"]), count
    )[1]
    memory = 1024 * sum(
        q.included_system_ram_gib(rig, g["model"], g["vram_mb"], True)
        for g in candidates
    )
    disk = count * storage["included_workspace_gib_per_gpu"]
    assert (
        cpu
        and disk * 1024**3 > task.params["staging"]["total_bytes"] + 5 * 1024**3
        and storage["cpu_policy_version"] == 2
    )
    unaffected = {
        k: v
        for k, v in before["miners"].items()
        if k not in {q.miner_name(uid) for uid in selected}
    }
    digest = q.caps.WAN_IMAGE
    image = "100.106.202.56:9500/phase20/comfyui-remediated@" + digest
    label = task.prefix + rig + "-" + uuid.uuid4().hex[:12]
    local = digest if rig in ("rig1", "rig2") else q.caps.CLASSIC_CREATIVE_IMAGE
    contract = {
        "qualification_id": label,
        "template_id": "comfyui-image",
        "template_version": "phase5s",
        "image": image,
        "registry_digest": digest,
        "image_digest": local,
        "gpu_count": count,
        "gpu_model": device["model"],
        "gpu_models": [device["model"]],
        "driver_min": "580.178.04",
        "driver_max_exclusive": "581.0.0",
        "cuda_version": "12.8",
        "allow_shared_pcie": True,
        "allow_shared_iommu": True,
        "require_same_numa": count == 2,
        "signature_required": True,
        "sbom_required": True,
        "cache_revisions": pins,
    }
    key = tmp / "probe"
    subprocess.run(
        ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True
    )
    body = {
        k: storage[k]
        for k in (
            "included_resources_effective_at",
            "adaptive_cpu_effective_at",
            "included_system_ram_effective_at",
        )
    }
    body.update(
        owner="customer:" + label,
        name=label,
        preferred_host=rig,
        gpu_uuids=selected,
        gpu_count=count,
        image=image,
        vcpus=cpu,
        memory_mb=memory,
        storage_gb=disk,
        stop_mode="storage_only",
        same_model_only=True,
        template_qualification=contract,
        model_id=task.scope,
        ssh_public_key=key.with_suffix(".pub").read_text().strip(),
        model_cache_ids=list(pins),
    )
    report = {
        "rig": rig,
        "count": count,
        "mode": args.mode,
        "models": [device["model"]],
        "cpu": cpu,
        "ram_mib": memory,
        "ssd_gib": disk,
        "manifest": digest,
        "local": local,
        "pins": pins,
        "staging": task.params["staging"],
        "devices": [hashlib.sha256(uid.encode()).hexdigest()[:16] for uid in selected],
        "input_sha256": {
            k: hashlib.sha256(v).hexdigest() for k, v in task.files.items()
        },
        "probe_sha256": task.digest,
    }

    def save():
        (args.output / "trial.json").write_text(json.dumps(report, indent=2) + "\n")

    save()
    created = None
    try:
        created = api("instances", body, label)
        path = "instances/" + created["id"]
        print("Reserved", count, device["model"], flush=True)
        ready = wait(path, "READY")
        assert (
            len(ready["gpus"]) == count
            and {g["gpu_uuid"] for g in ready["gpus"]} == set(selected)
            and q.host_snapshot(rig, q.AUDIT)["miners"] == unaffected
        )
        known = tmp / "hosts"
        q.verify_instance_host_key(key, ready, known)
        report["transfer_seconds"] = transfer(
            key, ready, known, task.params["staging"], args.weights
        )
        save()
        result = q.remote_script(
            key, ready, task.script(selected), known, timeout=task.limit + 90
        )
        media = result.pop("files")
        report.update(result)
        save()
        task.collect(args.output, result, media)
    finally:
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        if created is None:
            matches = [i for i in inventory()[2] if i["name"] == label]
            assert len(matches) <= 1
            if matches:
                created = matches[0]
        if created:
            path = "instances/" + created["id"]
            if api(path)["status"] != "TERMINATED":
                api(path + "/terminate", {})
            closed = wait(path, "TERMINATED")
            assert closed["storage_state"] == "RELEASED"

            def restored():
                return set(selected) <= {
                    g["uuid"]
                    for g in inventory()[1]
                    if g["state"] == "MINING"
                    and not g.get("instance_id")
                    and not g.get("orphaned_local_claim")
                }

            q.wait_for(restored, timeout=180, interval=3, label="mining recovery")
            after = q.host_snapshot(rig, q.AUDIT)
            assert unaffected.items() <= after["miners"].items() and set(
                before["miners"]
            ) == set(after["miners"])
            usage = [
                i
                for i in api("usage")["intervals"]
                if i["instance_id"] == created["id"]
            ]
            assert all(i["stopped_at"] for i in usage)
            report.update(
                ready_seconds=sum(float(i["billable_seconds"]) for i in usage),
                closed_intervals=len(usage),
                mining_restored=True,
                storage_released=True,
                unaffected_miners=len(unaffected),
                adaptive_changes=sum(
                    after["power_limits"][k] != v
                    for k, v in before["power_limits"].items()
                ),
            )
            save()
            print(rig, "released", round(report["ready_seconds"], 2), flush=True)
