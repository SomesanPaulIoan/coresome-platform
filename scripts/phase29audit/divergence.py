"""Compare matched beach trajectories over time. Do not rank the hardware by pixel error."""
import argparse
import json
from pathlib import Path

import numpy as np

from scripts.phase2912.quality import digest
from scripts.phase29audit.cases import read
from scripts.phase29audit.device_compare import frame
from scripts.phase29audit.duet import source
from scripts.phase29audit.horizon import verify


def new_cells(left, right, inherited):
    """Relative L2 difference using the quadratic mean energy as a symmetric reference."""
    if left.shape != right.shape or left.ndim != 5 or not 0 < inherited < left.shape[2]:
        raise ValueError("Incompatible latent history")
    a, b = (x[:, :, inherited:].astype(np.float64) for x in (left, right))
    energy = (np.mean(a*a) + np.mean(b*b)) / 2
    if not np.isfinite(energy) or energy <= 0:
        raise ValueError("Missing signal")
    return dict(cells=a.shape[2], relative_rms=float(np.sqrt(np.mean((a-b)**2)/energy)))


def compare_frames(left, right, fps):
    differences = []
    for a, b in zip(left, right, strict=True):
        if a.shape != b.shape or a.ndim != 2 or a.dtype != np.uint8 or b.dtype != np.uint8:
            raise ValueError("Unmatched luma planes")
        differences.append(round(float(np.mean(np.abs(a.astype(np.int16)-b))), 6))
    if fps not in (15, 24) or len(differences) != fps*30:
        raise ValueError("Expected complete unretimed scenes")
    periods = np.reshape(differences, (6, fps*5))
    return dict(fps=fps, mean_luma_error=float(np.mean(periods)),
                five_second_mae=np.mean(periods, axis=1).round(5).tolist(),
                worst_frame=int(np.argmax(differences)), luma_mae=differences)


def evidence(root, path, entry):
    name = path.parent.name+"-"+path.stem
    exposure = read(root/"Exposure"/(name+".json"))
    bodies = read(root/"Exits"/((path.parent.name if entry["fps"] == 15 else path.stem)+".json"))
    motion = root/"Motion"/(name+".json")
    if (bodies["sha256"] != exposure["sha256"] or exposure["sha256"] != entry["sha256"]
            or bodies["pose_digest"] != digest(motion) or read(motion)["sha256"] != entry["sha256"]
            or exposure["fps"] != entry["fps"] or exposure["frames"] != 30*entry["fps"]):
        raise ValueError("Wrong movement or exposure audit")
    return dict(file=entry["file"], sha256=entry["sha256"], body_runs=bodies["body_runs"],
                empty_tail_frames=bodies["empty_tail_frames"], extras=bodies["extras"],
                white_by_second=[row["white"] for row in exposure["seconds"]])


def compare(root, whole):
    (left, a), (right, b) = (source(root, rig, whole) for rig in ("rig2", "rig4"))
    if any(a[k] != b[k] for k in ("instructions", "origin", "fps")):
        raise ValueError("Mismatched recipe")
    logs = [read(root/(rig+("-horizon" if whole else "-memory"))/"trial.json") for rig in ("rig2", "rig4")]
    if whole:
        if any(logs[0][k] != logs[1][k] for k in ("requests", "checkpoint", "vae")):
            raise ValueError("Unmatched model or sampling controls")
        if any(verify(p.parent)["sha256"] != item["sha256"] for p, item in ((left,a), (right,b))):
            raise ValueError("Unverified clip")
    else:
        def recipe(data):
            return [[s[k] for k in ("target", "steps", "sampling", "shift", "fixed_prefix", "overlap")]
                    for batch in data["batches"] for s in batch["shots"] if s["output"].startswith("shore")]
        if recipe(logs[0]) != recipe(logs[1]) or logs[0]["pins"] != logs[1]["pins"]:
            raise ValueError("Different one-board settings")
    report = compare_frames(frame(left), frame(right), a["fps"])
    report["inputs"] = [evidence(root, left, a), evidence(root, right, b)]
    report["origin"] = a["origin"]
    report["instructions"] = a["instructions"]
    if whole:
        segments = []
        for i in range(6):
            name = f"latent{i}.npz"
            with np.load(left.parent/name, allow_pickle=False) as x, np.load(right.parent/name, allow_pickle=False) as y:
                segments.append(new_cells(x["samples"], y["samples"], 4 if i else 1))
        report["new_latent_cells"] = segments
    return report


def audit(root):
    small, large = (compare(root, whole) for whole in (False, True))
    if any(small[k] != large[k] for k in ("instructions", "origin")):
        raise ValueError("Unmatched across architectures")
    return dict(one_card=small, full_rig=large,
                note="Each distance compares two rigs within a model. Five-second picture intervals use wall time. "
                     "Latent intervals follow actual conditioning boundaries and omit carried cells. "
                     "Body boxes can include foliage or miss partial people. Pixel distances measure divergence, "
                     "not quality or identity. No causal attribution to hardware.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("target", type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Verification requires assertions")
    result = audit(args.root)
    args.target.write_text(json.dumps(result, indent=2, allow_nan=False)+"\n")
    for key in ("one_card", "full_rig"):
        print(key, result[key]["five_second_mae"])
