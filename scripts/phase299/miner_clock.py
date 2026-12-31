"""Graphics ceiling for an individual miner. No fan, memory, power or safety writes."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

CEILINGS = {"a1b3d11aacd7eb7b": 2250, "b3bdfdbcfb1116bf": 2400}
RUNTIME = Path("/run/coresome-miner-clocks")


def identify(uid, host):
    key = hashlib.sha256(uid.encode()).hexdigest()[:16]
    if (host != "rig3" or key not in CEILINGS or
            not re.fullmatch(r"GPU-[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}", uid)):
        raise ValueError("Unqualified device")
    return key


def permit(sensor, owner, phase, limit):
    if (sensor.get("model") != "NVIDIA GeForce RTX 5080" or sensor.get("minimum") != 252
        or sensor.get("core_stop") != 80 or sensor.get("isolate") is not False
        or sensor.get("status") not in {"healthy","recovering","protecting"}
        or not 0 < sensor.get("core", 0) < 80
        or not 252 <= sensor["enforced"] == sensor["requested"] <= sensor["baseline"] <= 320):
        raise RuntimeError("Check cooling and driver power limits")
    if phase == "adopt":
        if owner.get("role") != "mining" or not owner.get("container") or not 300 <= sensor["graphics_mhz"] <= limit:
            raise RuntimeError("No matching capped miner")
    elif phase != "start" or owner:
        raise RuntimeError("GPU already reserved or in use")


def manage(operation, invocation, marker, limit, run, preflight):
    if not re.fullmatch("[a-f0-9]{32}", invocation):
        raise ValueError("Missing owning service invocation")
    if operation == "stop":
        # ExecStopPost may also run on a skipped condition or failed startup.
        # An unrelated invocation must never clear another service's settings.
        if not marker.exists() or marker.read_text() != invocation:
            return
        run("--reset-gpu-clocks")
        marker.unlink()
        return
    if operation not in {"start", "adopt"}:
        raise ValueError("Invalid clock operation")
    preflight()
    with marker.open("x") as f:
        f.write(invocation)
    if operation == "start":
        run("--lock-gpu-clocks=300," + str(limit))


def main(operation, uid):
    if os.geteuid() != 0:
        raise PermissionError("Requires the host miner service")
    sys.path.insert(0,str(Path("/opt/coresome/current").resolve(strict=True)))
    from coresome import thermal_host as h
    cfg = json.loads(h.CONFIG.read_bytes())
    key = identify(uid, cfg["host_id"])
    RUNTIME.mkdir(mode=0o700, exist_ok=True)
    st = RUNTIME.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid or st.st_mode & 0o077:
        raise RuntimeError("Invalid clock state directory")
    limit = CEILINGS[key]
    invocation = os.environ.get("INVOCATION_ID","")
    if operation == "adopt":
        invocation = subprocess.check_output(["systemctl","show","--property=InvocationID","--value",
            "coresome-miner@"+uid+".service"], text=True, timeout=4).strip()

    def preflight():
        if not h.ENABLED.exists() or not h.allowed(uid):
            raise RuntimeError("Thermal protection must authorize mining")
        sensor = h.snapshot()[uid]
        permit(sensor,h.ownership(cfg).get(uid,{}),operation,limit)
        if key == "a1b3d11aacd7eb7b" and sensor["baseline"] != 252:
            raise RuntimeError("Check the inspected board ceiling")

    def command(flag):
        subprocess.run(["/usr/bin/nvidia-smi","-i",uid,flag], timeout=6, check=True, capture_output=True)

    manage(operation, invocation, RUNTIME/key, limit, command, preflight)


if __name__ == "__main__":
    main(*sys.argv[1:])
