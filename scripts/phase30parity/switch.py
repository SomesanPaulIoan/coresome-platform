"""One private workspace. Worker lifetimes are shorter than the project lifetime."""
import base64
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def boards(expected):
    raw = subprocess.check_output([
        "nvidia-smi", "--query-gpu=uuid,memory.used,temperature.gpu", "--format=csv,noheader,nounits"
    ], text=True, timeout=7)
    values = {}
    for line in raw.splitlines():
        uid, used, temp = line.split(", ")
        require(uid not in values and 0 < float(temp) < 80, "Temperature or UUID check failed")
        values[uid] = int(used)
    require(set(expected) == set(values) and len(values) == len(expected), "Reservation mismatch")
    return [values[k] for k in expected]


def quiescent(expected, baseline, until, sample=boards):
    while True:
        current = sample(expected)
        if all(x <= y + 64 for x, y in zip(current, baseline, strict=True)):
            return current
        if time.monotonic() >= until:
            raise TimeoutError("GPU memory not released")
        time.sleep(1)


def verify_project(root, assets):
    for name, sha in assets.items():
        path = root / name
        require(path.name == name and not path.is_symlink() and path.is_file()
                and digest(path.read_bytes()) == sha, "Existing project asset changed")


def commit_asset(root, assets, name, data):
    require(name not in assets and Path(name).name == name and name not in ("", ".", ".."),
            "Unsafe or repeated project asset")
    with (root / name).open("xb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    assets[name] = digest(data)


def worker(source, duration, directory):
    # The worker is an internal, revision-pinned bundle. A browser never supplies a command.
    mark = "CORESOME_QUALIFICATION_JSON="
    with tempfile.TemporaryFile(dir=directory) as stdout:
        with subprocess.Popen([sys.executable, "-"], stdin=subprocess.PIPE, stdout=stdout,
                              stderr=subprocess.DEVNULL, start_new_session=True, cwd=directory) as proc:
            try:
                proc.communicate(source.encode(), timeout=duration)
            finally:
                if proc.poll() is None:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait()
            require(proc.returncode == 0, "Inference process did not exit cleanly")
        require(stdout.tell() <= 180 * 2**20, "Oversized worker receipt")
        stdout.seek(0)
        lines = [line[len(mark):] for line in stdout if line.startswith(mark.encode())]
    require(len(lines) == 1, "Missing worker report")
    return json.loads(lines[0])


def run(plans, expected, limit, project, reference, sample=boards, launch=worker):
    started = time.monotonic()
    deadline = started + limit
    assets = {}
    commit_asset(project, assets, "cast0.png", reference)
    initial = sample(expected)
    require(max(initial) < 512, "Unexpected residual device allocation")
    report = dict(exact_devices=True, initial_mib=initial, steps=[], artifacts={}, files={}, batches=[],
                  guard=False, project={}, result="partial")
    for number, (family, preset, source, requested, stem, pictures) in enumerate(plans, 1):
        turn = dict(number=number, family=family, preset=preset, status="started",
                    program=digest(source.encode()), previous=dict(assets))
        report["steps"].append(turn)
        t = time.monotonic()
        try:
            verify_project(project, assets)
            turn["before_mib"] = quiescent(expected, initial, min(t + 20, deadline), sample)
            remaining = min(requested, int(deadline - time.monotonic()) - 90)
            require(remaining > 420, "Insufficient time before the signed deadline")
            raw = launch(f"expected={expected!r}\nlimit={remaining - 50}\n" + source, remaining, project)
            files = raw.pop("files")
            turn.update(worker=raw, worker_s=time.monotonic()-t)
            report["guard"] = bool(raw.get("guard", True))
            turn["after_mib"] = quiescent(expected, initial, min(time.monotonic()+25, deadline), sample)
            verify_project(project, assets)
            for name in sorted(files):
                require(name in (stem+".mp4", stem+".npz"), "Unexpected output")
                data = base64.b64decode(files[name], validate=True)
                require(len(data) > 0 and digest(data) == raw["artifacts"][name], "Changed asset")
                dest = f"{number:02d}-{family}-" + name
                commit_asset(project, assets, dest, data)
                report["artifacts"][dest] = assets[dest]
                report["files"][dest] = files[name]
            require(raw.get("exact_devices") is True and not report["guard"] and
                    raw["time_remaining"] > 0 and not raw.get("fault") and raw.get("phase") == "returned"
                    and raw["setup"].get("complete_samples") == 1 and not raw["memory_events"]["oom_kill"],
                    "Incomplete inference")
            require(set(files) == set(raw["artifacts"]) == {stem+".mp4", stem+".npz"}, "Missing assets")
            runs = raw["profiles"][0]["runs"] if family == "longcat" else raw["runs"]
            take, = runs
            video = take["video"]
            require(video["frames"] == video["distinct"] == pictures and
                    video["output"] == stem+".mp4", "Incomplete video")
            verify_project(project, assets)
            turn.update(status="complete", elapsed_s=time.monotonic()-t, project_after=dict(assets),
                        expected_frames=pictures)
        except Exception as exc:
            turn.update(status="failed", fault=type(exc).__name__, elapsed_s=time.monotonic()-t)
            report["fault"] = type(exc).__name__
            break
    else:
        report["result"] = "returned"
    report.update(project=assets, elapsed_s=time.monotonic()-started)
    return report


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir="/workspace", prefix="switch-") as directory:
        os.chmod(directory, 0o700)
        result = run(plans, expected, limit, Path(directory), base64.b64decode(reference, validate=True))
        print("CORESOME_QUALIFICATION_JSON=" + json.dumps(result))
