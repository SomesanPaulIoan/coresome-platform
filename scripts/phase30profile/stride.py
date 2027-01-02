"""Private first-second gait checks for the three-person beach shot. No identity score."""
import argparse
import json
import math
from pathlib import Path

from scripts.phase2912.quality import digest
from scripts.phase29audit.performance import describe, MODEL, POSE
from scripts.phase30.safepoint import json_bytes, write_new


REFERENCE = {
    15: ("native-1080.mp4", "87821bd5a45b4034a2f04690828363587fb9e6e1edb430e638aff35382e6c0f6"),
    30: ("playback-symmetric-30.mp4", "c2226188d5ccf03ab1606b378e933f690adaed55a653fb7db060e2b0910cb09e"),
}


def one_second(record, fps):
    rows = record["observations"]
    if (fps not in REFERENCE or record["fps"] != fps or
            (record["body"], record["face"]) != (POSE, MODEL) or
            record["frames"] != len(rows) or len(rows) < fps or
            any(r["frame"] != i for i, r in enumerate(rows))):
        raise ValueError("Check detector, frame order, coverage and clock")
    # Do not let the lookahead needed for RIFE count as additional motion.
    return describe(rows[:fps], fps)


def read(video, audit, fps, expected=None):
    sidecar = audit / f"{video.parent.name}-{video.stem}.json"
    record = json.loads(sidecar.read_bytes())
    if (record["source"] != f"{video.parent.name}/{video.name}" or
            record["sha256"] != digest(video) or
            (expected is not None and record["sha256"] != expected)):
        raise ValueError("Video and detector receipt do not match")
    return dict(sha256=record["sha256"], stats=one_second(record, fps))


def compare(control, candidate, fps):
    """Report low movement only with adequate support in both inputs."""
    labels = []
    for a, b in zip(control["tracks"], candidate["tracks"], strict=True):
        if any(t["ankle_coverage"] < math.ceil(.9*fps) or t["vertical_spread"] is None
               for t in (a, b)) or not a["changes"] or not a["vertical_spread"]:
            labels.append(dict(ratio=None, review="insufficient coverage or reference motion"))
            continue
        ratio = b["vertical_spread"] / a["vertical_spread"]
        if not b["changes"] and ratio < .5:
            review = "check held stride"
        elif not b["changes"]:
            review = "check missing ankle reversal"
        else:
            review = "inspect foot contact"
        labels.append(dict(ratio=round(ratio, 4), review=review))
    if len(labels) != 3:
        raise ValueError("Expected three left-to-right slots")
    return labels


def summarize(root, sample):
    reference, takes = {}, {}
    recovery = sample.parent.name == "Recovery-FP32"
    if recovery:
        names = [sample.name]
        if not (sample / "recovered.json").is_file():
            raise ValueError("Missing recovery receipt")
    else:
        verified = json.loads((sample / "Review" / "verified.json").read_bytes())
        if digest(sample / "trial.json") != verified["receipt_sha256"]:
            raise ValueError("Changed trial")
        names = [r["name"] for r in verified["runs"] if not r["diagnostic"]]
        if not names or len(set(names)) != len(names):
            raise ValueError("No complete study or duplicate takes")
    for fps, (name, ref_hash) in REFERENCE.items():
        original = read(root / "rig2-opening" / name, root / "Motion", fps, ref_hash)
        reference[fps] = original
        for take in names:
            if recovery:
                src = sample / ("native.mp4" if fps == 15 else "motion-30.mp4")
                receipt = json.loads((sample / ("recovered.json" if fps == 15 else "motion.json")).read_bytes())
                expected = receipt["video" if fps == 15 else "playback"]
            else:
                src = sample / "Review" / (take + ("-native.mp4" if fps == 15 else "-play.mp4"))
                receipt = json.loads((sample / "Review" / (take + ".json")).read_bytes())
                expected = receipt["native" if fps == 15 else "playback"]
            sha = (expected if fps == 15 else expected["video"])["sha256"]
            candidate = read(src, sample / "Audit", fps, sha)
            candidate["relative_ankle_spread"] = compare(original["stats"], candidate["stats"], fps)
            takes.setdefault(take, {})[fps] = candidate
    return dict(reference=reference, takes=takes, recovery=recovery, creative_acceptance=None,
                note="First second only. Ankle height reversals are review cues. Check occlusion, perspective, "
                     "weight transfer, toes and expressions visually. Interpolated frames are dependent samples.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference_root", type=Path)
    parser.add_argument("sample", type=Path)
    args = parser.parse_args()
    result = summarize(args.reference_root, args.sample)
    write_new(args.sample / "Audit" / "stride.json", json_bytes(result))
    for take, rates in result["takes"].items():
        print(take, [r["review"] for r in rates[15]["relative_ankle_spread"]])
