"""Generate private parity targets and separate observations from immutable signed studies."""
import argparse
import csv
from dataclasses import asdict
import io
import json
from pathlib import Path

from coresome import creator_parity as c

BASE = Path(__file__).resolve().parents[2] / "docs/evidence"
HD = BASE / "phase30"


def read(path):
    return json.loads(path.read_bytes())


def peaks(values):
    return "/".join(str(int(v["peak_mib"])) for v in values)


def seconds(value):
    return None if value is None else round(float(value), 4)


def observation(proof, rig, gpu, n, model, input, preset, arm, frame, fps, size, steps,
                seed, sha, *, peak=None, cold=None, duration=None, active=None, total=None,
                batch=None, outcome="technical control", notes=None):
    if not (proof.is_file() and len(sha) == 64 and n > 0 and frame > 0 and fps > 0):
        raise ValueError("Incomplete observation")
    if peak and len(peak.split("/")) != n:
        raise ValueError("Require one peak per participating device")
    return dict(host=rig, gpu=gpu, boards=n, model=model, input=input, preset=preset, precision=arm,
                width=size[0], height=size[1], decoded=frame, fps=fps, raw_s=seconds(frame/fps), steps=steps,
                seed=seed, peak_mib=peak, peak_scope="run" if peak and model == c.TINY else "session" if peak else None,
                cold_to_weights_s=seconds(cold), denoise_s=seconds(duration),
                denoise_decode_encode_s=seconds(active), generation_s=seconds(total),
                session_ready_s=seconds(batch), outcome=outcome, notes=notes, sha256=sha,
                source=str(proof.relative_to(BASE)))


def essential():
    for path, shape, version in (
            ("phase25-2/canvas-refined", c.SUPER, 20), ("phase25-2/canvas-super", c.SUPER, None),
            ("phase25-1/bw1", c.SINGLE, None), ("phase25-2/canvas-bw", c.SINGLE, None)):
        proof = BASE / path / "run.json"
        rec = read(proof)
        if not (rec["terminated"] and rec["closed_intervals"] and rec["exact_gpu_scope"] and
                rec["cache_revisions"]["wan2.2-ti2v-5b"] == c.REVISIONS[c.TINY]):
            raise ValueError("Unreconciled compact trial")
        for r in rec["workload"]["runs"]:
            if r.get("renderer") != "wan22-ti2v-5b" or r.get("fps") != 24:
                continue
            if not r["validated"] or r["states"][-1] != "completed":
                raise ValueError("Incomplete compact run")
            size = (480, 832) if r.get("aspect") == "9:16" else (832, 480)
            outcome = "reviewed compact format"
            if shape == c.SUPER and (r["frames"] == 81 or version is None):
                outcome = "withheld source profile" if not r["conditioned"] else (
                    "withheld without matching retest" if r["frames"] == 81 and size[0] == 480
                    else "rejected continuity")
            yield observation(proof, shape.host, shape.gpu, 1, c.TINY, "image" if r["conditioned"] else "text",
                              "compact", "fp16 denoiser", r["frames"], 24, size, r.get("steps", version),
                              r["seed"], r["sha256"], peak=str(int(r["peak_mib_c_w"][0][0])), total=r["elapsed"],
                              batch=rec["ready_seconds"], outcome=outcome,
                              notes="Image trials use a prior frame for continuation" if r["conditioned"] else None)


def legacy():
    proof = BASE / "phase25-2/production-browser.json"
    for session in read(proof):
        n = session["count"]
        if n not in (4, 5):
            continue
        if session["final_state"] != "TERMINATED" or session["open_usage_usd"]:
            raise ValueError("Prior session not closed")
        for r, model in zip(session["jobs"][:3], (c.TEXT, c.IMAGE, c.TINY), strict=True):
            prefix = {c.TEXT:"wan22-t2v-", c.IMAGE:"wan22-i2v-", c.TINY:"wan22-ti2v-"}[model]
            if not r["renderer"].startswith(prefix) or r["output_frames"] != 49:
                raise ValueError("Old renderer changed")
            yield observation(proof, "rig2" if n == 4 else "rig3", session["gpu"], n, model,
                              "image" if r["conditioned"] else "text", "legacy browser",
                              "fp16 denoiser" if model == c.TINY else "fp8 checkpoint", 49,
                              r["output_fps"], (832,480), None if model == c.TINY else 20,
                              None, r["sha256"], total=r["elapsed_seconds"], batch=session["ready_seconds"],
                              outcome="historical rotation", notes="Old workspace, no LongCat")


def trials():
    for name in ("longcat-4090-pair", "wan-i2v-4090-pair", "wan-i2v-5080-trio", "wan-t2v-5080-trio",
                 "rig2-buffer", "rig3-guided-b", "rig3-terminal", "wan-i2v-5080-pair"):
        proof = HD / (name+".json")
        d = read(proof)
        if not all(d[key] for key in ("mining_restored", "storage_released", "closed_intervals")):
            raise ValueError("Unreconciled HD trial")
        rig = d.get("rig", "rig2")
        boards = d["setup"]["boards"]
        wan = name.startswith("wan")
        model = c.CAT if not wan else c.TEXT if "t2v" in name else c.IMAGE
        if "model" in d and c.REVISIONS[model] != d["model"][1]:
            raise ValueError("Upstream changed")
        def take(mode, precision, steps, seed, sha, elapsed, active, notes=None):
            return observation(proof, rig, "RTX 4090" if rig == "rig2" else "RTX 5080",
                               len(boards), model, "text" if model == c.TEXT else "image", mode, precision,
                               17 if wan else 16, 15, (1920,1088), steps, seed, sha,
                               peak=peaks(boards), cold=d["cold_to_weights_s"], duration=elapsed,
                               active=active, batch=d.get("ready_s", d.get("ready_seconds")),
                               notes=notes or "Short control, no sustained creative acceptance")
        scorecard = proof.with_suffix(".csv")
        if scorecard.exists():
            with scorecard.open() as f:
                rows = [r for r in csv.DictReader(f) if r["row_type"] == "run" and r["scope"] == "one_second"]
            if len(rows) != d["setup"]["complete_samples"]:
                raise ValueError("Incomplete pair")
            for r in rows:
                yield take("dual expert" if wan else "serial CFG", r["precision"], int(r["steps"]),
                           int(r["seed"]), r["sha256"], r["denoise_s"], r["active_s"])
        else:
            for r in d["runs"]:
                slug = r["name"].split("-")[0]
                preset, steps = {"dual":("Masterpiece Dual",50), "step16":("distilled",16),
                                 "tail19":("terminal control",19), "fp8":("dual expert",40)}[slug]
                duration = (r["denoising"]["wall_s"] if wan else r.get("denoise_s", r.get("seconds")))
                yield take(preset, "fp8" if wan else "bf16", steps, r["seed"], r["video"]["sha256"], duration,
                           duration + r["decode_s"] + r["encode_s"])


def targets():
    for shape in c.CANDIDATES:
        for p in c.profiles(shape):
            yield dict(tier=shape.tier, host=shape.host, gpu=shape.gpu, boards=shape.boards, **asdict(p),
                       revision=c.REVISIONS[p.model], delivery_seconds=round(p.delivery_frames/p.delivery_fps, 4),
                       decision="pending exact-scope review")


def serialize(rows):
    rows = list(rows)
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=rows[0], lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return out.getvalue()


def reports():
    return {"parity-targets.csv": serialize(targets()),
            "parity-observations.csv": serialize([*essential(), *legacy(), *trials()])}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    for name, result in reports().items():
        path = HD / name
        if args.check:
            if path.read_text() != result:
                raise ValueError("Review stale matrix")
        else:
            with path.open("x") as file:
                file.write(result)
        print(name, len(result.splitlines())-1)
