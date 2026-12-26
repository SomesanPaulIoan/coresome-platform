#!/usr/bin/env python3
"""Check production availability while a short, isolated two-GPU canary holds capacity."""

import argparse
import json
import re
import signal
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase20_1.deploy_creative_scopes import public_json
from scripts.phase21_2.catalog import A14B_SCOPE, CONFIGURATION
from scripts.phase21_2.catalog_ubuntu import DIGEST, NEW_IMAGE
from tools.live_qualification import ControlBridge, qualify_case, request_ok, wait_for

PROBE = """
import time

time.sleep(15)
print('CORESOME_QUALIFICATION_JSON={"workload_reached_ready":true}')
"""


def public(path, **params):
    for attempt in range(3):
        try:
            return public_json(path, **params)
        except HTTPError:
            raise
        except URLError:
            if attempt == 2:
                raise
            time.sleep(2)


def live_model():
    return next(row for row in public("models", v=time.time_ns())["models"] if row["id"] == A14B_SCOPE)


def observe_capacity(params):
    model = live_model()
    if model["compatibility_status"] != "temporarily_unavailable" or model["deployable"]:
        return None
    if any(row["available"] or row["recommended"] for row in model["configurations"]):
        raise RuntimeError("An unavailable model exposed a recommendation.")
    try:
        public("pricing/quote", **params)
    except HTTPError as error:
        if error.code != 409:
            raise
        result = json.load(error)
        code = result.get("code") or result.get("error")
        if isinstance(code, dict):
            code = code["code"]
        if not isinstance(code, str) or not code:
            raise RuntimeError("The capacity rejection was missing its error code.")
        return {"compatibility": model["compatibility_status"], "deployable": False,
                "quote_http_status": 409, "quote_error_code": code}
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    model = live_model()
    configuration, = model["configurations"]
    assert model["deployable"] and configuration["configuration_id"] == CONFIGURATION
    params = {"offer_id": configuration["offer_id"], "gpu_count": 4, "template_id": "comfyui-video",
              "model_configuration_id": CONFIGURATION}

    def signed_quote():
        quote = public("pricing/quote", **params)
        return quote if re.fullmatch(r"[a-f0-9]{64}", quote["quote_signature"]) else None

    assert signed_quote(), "The model must be quotable before the canary."
    bridge = ControlBridge(Path.home() / ".ssh/pcg-hostinger-edge-ed25519", "100.119.169.43")
    try:
        overview = request_ok(bridge, "GET", "/api/v1/overview")[1]
        if any(row["host_id"] == "rig2" and row["status"] not in {"FAILED", "TERMINATED"}
               for row in overview["instances"]):
            raise RuntimeError("Rig 2 already has a workload.")
        with tempfile.TemporaryDirectory(prefix="coresome-phase21-2-apps-") as directory:
            key = Path(directory) / "key"
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
            with ThreadPoolExecutor(max_workers=1) as pool:
                canary = pool.submit(
                    qualify_case, bridge, Path.home() / ".ssh/pcg-rig-audit-ed25519", key,
                    key.with_suffix(".pub").read_text().strip(), image_ref=NEW_IMAGE, image_id=DIGEST,
                    registry_digest=DIGEST, template_id="ubuntu-cuda", template_version="phase5s", cuda_version="12.8.1",
                    suite="phase21-2-apps-capacity", rig="rig2", gpu_models=["NVIDIA GeForce RTX 4090"], gpu_count=2,
                    custom_script=PROBE, workload_timeout_s=40,
                )
                observed = wait_for(lambda: observe_capacity(params), timeout=80, interval=4,
                                    label="public quote rejection during the two-GPU reservation")
                result = canary.result()
        def recovered():
            try:
                return signed_quote()
            except HTTPError as error:
                if error.code != 409:
                    raise
                return False
        wait_for(recovered, timeout=45, interval=3, label="live signed quote after capacity recovery")
        summary = {"model": A14B_SCOPE, "configuration": CONFIGURATION, "signed_quote_before": True,
                   "held_gpu_count": result["gpu_count"], "other_miners_unchanged": result["unrelated_miners_verified"],
                   "power_limits_unchanged": result["power_limits_unchanged"], "while_held": observed,
                   "signed_quote_after": True, "canary_terminated": result["terminated"]}
        args.output.write_text(json.dumps(summary, indent=2) + "\n")
    finally:
        bridge.close()


def interrupted(*_):
    raise KeyboardInterrupt


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupted)
    main()
