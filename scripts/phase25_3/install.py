"""Install host protection on a reviewed, maintenance-fenced agent. Run through enable.py only."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

SYSTEMD = Path("/etc/systemd/system")
POWER = Path("/usr/local/sbin/coresome-gpu-power-limit")
BASE = "d0e45ad9130f366af046986a67de535fa9462915ca1bcf3a6a15d1f0c4d9f852"
UNITS = [
    "coresome-thermal.service",
    "coresome-thermal-guard.service",
    "coresome-thermal-guard.timer",
]
DROPIN = SYSTEMD / "coresome-miner@.service.d/50-thermal.conf"


def install_file(path, data, mode):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        os.fchmod(f.fileno(), mode)
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


def checked(cmd):
    return subprocess.check_output(cmd, text=True, timeout=45).strip()


def main(bundle):
    current = Path("/opt/coresome/current").resolve(strict=True)
    if os.geteuid() or current != Path("/opt/coresome/releases") / bundle["release"]:
        raise RuntimeError("Unexpected deployment target")
    os.chdir(current)
    sys.path.insert(0, str(current))
    from coresome import thermal_host as h

    cfg = json.loads(h.CONFIG.read_bytes())
    profiles = h.policy(cfg)
    previous = h.ownership(cfg)
    rows = h.sensors({}, time.time())
    if (
        set(profiles) != set(previous)
        or set(profiles) != set(rows)
        or any(owner["role"] != "mining" for owner in previous.values())
        or json.loads(Path(cfg["state_file"]).read_bytes())["gpu_claims"]
    ):
        raise RuntimeError("Expected complete unclaimed mining inventory")
    for u, r in rows.items():
        s = h.decide({}, r, profiles[u]["mining"], time.monotonic())
        if (
            s["isolate"]
            or s["status"] == "unavailable"
            or r["requested"] > min(320, profiles[u]["mining"])
        ):
            raise RuntimeError("Review sensor or power profile")
    if POWER.is_symlink() or hashlib.sha256(POWER.read_bytes()).hexdigest() != BASE:
        raise RuntimeError("Power launcher changed")
    files = {SYSTEMD / name: bundle[name].encode() for name in UNITS}
    files[DROPIN] = bundle["miner.conf"].encode()
    original = h.ROOT / "power-launcher.before"
    if any(p.exists() or p.is_symlink() for p in [*files, original, h.ENABLED, h.ROOT, h.RUNTIME]):
        raise RuntimeError("Host protection paths already exist")
    receipt = dict(boards=len(rows), baseline_verified=True, unchanged=True)
    if not bundle["apply"]:
        return receipt
    h.ROOT.mkdir(mode=0o700)
    install_file(original, POWER.read_bytes(), 0o600)
    for path, data in files.items():
        install_file(path, data, 0o644)
    checked(["systemd-analyze", "verify", *map(str, [SYSTEMD / n for n in UNITS])])
    install_file(POWER, bundle["gpu-power-limit.sh"].encode(), 0o755)
    checked(["systemctl", "daemon-reload"])
    install_file(h.ENABLED, bundle["release"].encode(), 0o600)
    checked(["systemctl", "enable", "--now", UNITS[0], UNITS[2]])
    first = h.snapshot()
    time.sleep(11)
    boards = h.snapshot()
    if not (
        set(boards) == set(profiles) == set(first)
        and h.ownership(cfg) == previous
        and all(
            b["role"] == "mining"
            and b["sample_at"] > first[u]["sample_at"]
            and not b["isolate"]
            and b["status"] != "unavailable"
            and 0 < b["enforced"] <= b["cap"] <= profiles[u]["mining"]
            for u, b in boards.items()
        )
    ):
        raise RuntimeError("Inspect local thermal state before restoring admission")
    for name in (UNITS[0], UNITS[2], "coresome-agent.service"):
        checked(["systemctl", "is-active", name])
    for u in boards:
        checked(["/usr/bin/python3", "-B", "-m", "coresome.thermal_host", "allow-miner", u])
    return dict(
        receipt,
        uninterrupted_miners=len(previous),
        autonomous=True,
        sample_span_s=round(
            min(b["sample_at"] - first[u]["sample_at"] for u, b in boards.items()), 2
        ),
        measured_caps_w=sorted(b["cap"] for b in boards.values()),
        systemd_verified=True,
        watchdog_enabled=True,
    )


if __name__ == "__main__":
    print(json.dumps(main(json.loads(sys.argv[1]))))
