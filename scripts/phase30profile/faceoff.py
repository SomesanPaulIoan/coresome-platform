"""Blind 48 GB comparison of complete image-conditioned probes, including every seed."""
import argparse
import json
from pathlib import Path
import secrets

from scripts.phase30.safepoint import digest, json_bytes, write_new
from scripts.phase30.verify import verify_video
from scripts.phase30profile.blind import package, synchronized
from scripts.phase30profile.collection import HERE, read
from scripts.phase30profile.receipts import ARMS, gather, require, trace
from scripts.phase30profile.wan_evidence import verify_stages

TRIALS = ("rig2-2-cat-pair", "rig2-2-i2v-pair", "rig3-3-i2v-pair")
SEEDS = (31100, 72103)
CASES = [(arm, seed) for arm in ARMS for seed in SEEDS]
LETTERS = "ABC"


def ballot():
    # Keep matched precision and seed together. Randomize both study and column order.
    random = secrets.SystemRandom()
    cases = CASES.copy()
    random.shuffle(cases)
    return {f"{i:02}": dict(precision=arm, seed=seed, order=random.sample(TRIALS, len(TRIALS)))
            for i, (arm, seed) in enumerate(cases, 1)}


def validate_ballot(key):
    require(list(key) == [f"{i:02}" for i in range(1, len(CASES) + 1)], "Missing screen")
    require(sorted((r["precision"], r["seed"]) for r in key.values()) == sorted(CASES),
            "Repeated or omitted case")
    require(all(sorted(r["order"]) == sorted(TRIALS) for r in key.values()), "Wrong column membership")


def compare(data):
    reference, left, right = [data[k] for k in TRIALS]
    require([(r["family"], r["rig"], r["boards"]) for r in (reference, left, right)] ==
            [("longcat", "rig2", 2), ("i2v", "rig2", 2), ("i2v", "rig3", 3)], "Wrong configurations")
    for item in data.values():
        require(item["source"] == reference["source"] and item["source"] and
                item["prompts"] == reference["prompts"] and item["seeds"] == list(SEEDS),
                "Different source, prompt pair or seed set")
        require(set(item["samples"]) == {f"{p}-{s}" for p, s in CASES}, "Incomplete panel")
    require(left["model"] == right["model"] and left["shot"] == right["shot"], "Different Wan recipe")
    rows = {}
    for p, s in CASES:
        name = f"{p}-{s}"
        a, b = [study["samples"][name] for study in (left, right)]
        times = [a["denoising"]["wall_s"], b["denoising"]["wall_s"]]
        require(all(0 < t < float("inf") for t in times), "Missing denoising time")
        rows[name] = dict(wan_initial_equal=a["initial"] == b["initial"],
                          wan_latent_equal=a["latent"] == b["latent"],
                          wan_source_mp4_equal=a["video"]["sha256"] == b["video"]["sha256"],
                          wan_seconds_pair_then_trio=times, wan_ratio_trio_over_pair=times[1]/times[0])
    return dict(receipts={k: v["receipt_sha256"] for k, v in data.items()},
                source=reference["source"], wan_text_equal=left["text"] == right["text"],
                wan_anchor_equal=left["anchor"] == right["anchor"], cases=rows,
                note="Matched source pixels, prompt pair and named seeds. The two families use different "
                     "conditioning, noise fields, solvers and step counts. Ratios cover only Wan denoising. "
                     "Array differences do not measure perceived quality.", creative_acceptance=None)


def study(folder):
    trial, _, fingerprint = trace(folder)
    group = gather(folder)
    require(fingerprint == group["receipt_sha256"] and
            read(folder / "Review/verified.json") == json_bytes(group), "Unverified playback sources")
    if group["family"] == "i2v":
        verify_stages(trial)
        shot = trial["shot"]
    else:
        shot = trial["requests"][0]
    samples = {r["name"]: r for r in group["runs"] if not r["diagnostic"]}
    require(all(r["shape"] == [1920, 1088, 17] and r["video"]["fps"] == 15 for r in samples.values()),
            "Incompatible source clock or dimensions")
    return dict(group, prompts=[shot["prompt"], shot["negative_prompt"]], shot=shot,
                source=trial["input_sha256"]["cast0.png"], text=trial["text_sha256"] if group["family"] == "i2v"
                else trial["text_hashes"], samples=samples)


def write_screen(root, dest, ffmpeg):
    ffmpeg = ffmpeg.resolve(strict=True)
    binary_hash = digest(read(ffmpeg))
    key_path = dest.with_suffix(".private.json")
    out = dest.with_suffix(".zip")
    stats = dest.with_suffix(".metrics.json")
    require(not root.is_symlink() and all(not p.exists() and not p.is_symlink() for p in (dest, key_path, out, stats)),
            "Use a fresh destination")
    groups = {name: study(root / name) for name in TRIALS}
    metrics = compare(groups)
    key = ballot()
    validate_ballot(key)
    room = digest(json_bytes(dict(key=key, receipts=metrics["receipts"])))[:12]
    dest.mkdir(mode=0o700)
    write_new(key_path, json_bytes(dict(room=room, assignments=key)))
    write_new(stats, json_bytes(metrics))
    files = {}
    for group, spec in key.items():
        name = f'{spec["precision"]}-{spec["seed"]}'
        view = dest / group
        view.mkdir(mode=0o700)
        play = []
        for code, trial in zip(LETTERS, spec["order"], strict=True):
            source = root / trial / "Review"
            receipt = json.loads(read(source / f"{name}.json"))
            original = groups[trial]["samples"][name]["video"]
            require(receipt["native"]["source_sha256"] == original["sha256"] and
                    receipt["method"] == "RIFE 4.26 symmetric FP32 CPU" and receipt["spatial_scale"] == 1 and
                    receipt["native"]["ffmpeg_sha256"] == binary_hash, "Presentation drift")
            for kind, rate, count in (("native", 15, original["frames"]), ("play", 30, 30)):
                movie = source / f"{name}-{kind}.mp4"
                expected = receipt["native"] if kind == "native" else receipt["playback"]["video"]
                rendered = verify_video(movie, count, rate, [1920, 1080])
                raw = read(movie)
                require(not rendered["repeats"] and rendered["sha256"] == digest(raw) == expected["sha256"],
                        "Changed video")
                target = view / f"{code}-{kind}.mp4"
                write_new(target, raw)
                files[target] = digest(raw)
                if kind == "play":
                    play.append(target)
        grid = view / "ABC.mp4"
        synchronized(play, grid, ffmpeg)
        files[grid] = digest(read(grid))
    page = read(HERE / "blind.html").decode().replace("__CODES__", LETTERS)
    page = page.replace("__GROUPS__", json.dumps(list(key))).replace("__ROOM__", room)
    page = page.replace("Mișcare și continuitate", "Aceeași scenă pe trei configurații")
    page = page.replace("Privește mersul", "În fiecare probă, aceeași imagine și aceleași indicații. Privește mersul")
    write_new(dest / "index.html", page.encode())
    files[dest / "index.html"] = digest(page.encode())
    write_new(dest / "SHA256SUMS", "".join(f"{h}  {f.relative_to(dest)}\n" for f, h in sorted(files.items())).encode())
    package(dest, out)
    print(room, len(key), len(files), digest(read(out)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("ffmpeg", type=Path)
    args = parser.parse_args()
    write_screen(args.profile, args.destination, args.ffmpeg)
