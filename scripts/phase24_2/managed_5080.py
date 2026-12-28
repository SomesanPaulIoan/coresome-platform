"""Qualify an exact Blackwell manifest through a private copy of the exact installed Studio service."""
import argparse
import json
from pathlib import Path
import signal
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase24_2.first_light import CLIENT, EXCLUDE, PROMPT, PROBE, SCOPES, interrupted, run

BASELINE = ROOT / "docs/evidence/phase22-3/agent-rig3.json"
BEFORE = "else {(832, 480): (49,)}"
AFTER = "else {(832, 480): (49, 81) if model == A14B_BLACKWELL[5] else (49,)}"
BOTH = "else {(832, 480): (49, 81)}"
SCOPE = SCOPES["t2v-5080-5"]
SERVER = """
import application_server as app
from pathlib import Path
app.APP_PORT = 8901
app.COMFY_BASE = Path.cwd() / "ComfyUI"
assert app._creator_selected() and app._creator_model() == app.creator_capabilities.A14B_BLACKWELL[5]
app.main()
"""
PRIVATE = r"""
import hashlib, json, os, signal, subprocess, sys, tempfile, urllib.request
from pathlib import Path

with urllib.request.urlopen("http://127.0.0.1:8899/api/meta", timeout=10) as response:
    original = json.load(response)
assert original["selected_model_id"] == RENDERER
assert original["creator_studio"]["native_sizes"] == [{"size":[832,480],"frames":[49]}]
with tempfile.TemporaryDirectory(dir="/workspace",prefix="managed-81-") as work:
    root = Path(work)
    installed = Path("/run/coresome")
    for filename, digest in HASHES.items():
        data = (installed / filename).read_bytes()
        assert hashlib.sha256(data).hexdigest() == digest
        if filename == "creator_capabilities.py":
            assert data.count(BEFORE) == 1
            data = data.replace(BEFORE, AFTER)
            measured_manifest = hashlib.sha256(data).hexdigest()
        (root / filename).write_bytes(data)
        (root / filename).chmod(0o444)
    with subprocess.Popen([sys.executable, "-B", "-c", SERVER], cwd=work, start_new_session=True,
            stdout=subprocess.DEVNULL, env={**os.environ, "CORESOME_APPLICATION_KIND":"comfyui",
                "CORESOME_COMFY_PROFILE":"video","CORESOME_UPSTREAM_PORT":"8188",
                "CORESOME_SELECTED_MODEL_ID":MODEL}) as service:
        try:
            exec(CHECK, globals())
        finally:
            if service.poll() is None:
                os.killpg(service.pid, signal.SIGTERM)
                try:
                    service.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(service.pid, signal.SIGKILL)
                    service.wait()
"""


def candidate(count=5):
    if count not in (5,6):
        raise ValueError("An exact Blackwell profile is required.")
    scope = SCOPES[f"t2v-5080-{count}"]
    baseline = json.loads(BASELINE.read_text())
    hashes = {Path(key).name: value for key, value in baseline["deployed_file_sha256"].items()
              if key.startswith("coresome/creator_") or key == "coresome/application_server.py"}
    check = CLIENT.replace("127.0.0.1:8899", "127.0.0.1:8901") + PROBE.replace(
        "if COUNT == 4:", """assert profile["native_sizes"] == [{"size":[832,480],"frames":[49,81]}]
if COUNT in (5,6):""").replace(
        '    for preset in profile["presets"]:', '''    try:
        request("api/creator/jobs", {"aspect":"16:9","length":121,"prompt":PROMPT})
    except RuntimeError as error:
        assert "returned 400" in str(error)
    else:
        raise RuntimeError("Unexpected 121-frame capability.")
    for preset in profile["presets"]:''').replace(
        'Path("/workspace/.coresome-creator/staging")', '(root / ".coresome-creator/staging")').replace(
        'emit({"visible_gpu_ids":', '''assert service.poll() is None and verified == [["16:9",49],["16:9",81]]
emit({"managed_candidate":True,"standard_121_rejected":True,"manifest_sha256":measured_manifest,"visible_gpu_ids":''')
    compile(check, "<managed-check>", "exec")
    values = dict(HASHES=hashes, BEFORE=BEFORE.encode(), AFTER=(AFTER if count==5 else BOTH).encode(),
                  SERVER=SERVER.replace("A14B_BLACKWELL[5]",f"A14B_BLACKWELL[{count}]"),
                  RENDERER=scope.renderer, MODEL=scope.model_id, CHECK=check,
                  COUNT=count, FRAMES=81, SEED=614275, PROMPT=PROMPT, EXCLUDE=EXCLUDE, DEADLINE=1050)
    script = "".join(f"{key}={value!r}\n" for key,value in values.items()) + PRIVATE
    compile(script, "<managed-candidate>", "exec")
    return script


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupted)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--six-after",type=Path,help="Use the six-card scope after a successful five-card run")
    args = parser.parse_args()
    if args.six_after:
        prior=json.loads((args.six_after/"run.json").read_bytes())
        work=prior["workload"]
        if not (prior["suite"]=="phase242-managed-bw81" and prior["gpu_count"]==5
                and prior["terminated"] and prior["exact_gpu_scope"] and prior["power_limits_unchanged"]
                and work["managed_candidate"] and work["frames"]==81 and work["fps"]==16
                and work["stages"][-1]=="completed" and work["standard_121_rejected"]
                and max(row[1] for row in work["driver_peak_mib_c_w"])<82):
            parser.error("Review the preceding physical and managed job before testing six cards.")
        run(SCOPES["t2v-5080-6"],candidate(6),"managed-six81",1160,args.output)
    else:
        run(SCOPE,candidate(),"managed-bw81",1160,args.output)
