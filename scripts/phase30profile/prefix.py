"""Reproduce the Masterpiece random field before shortening the time axis."""
import argparse
import json
from pathlib import Path

import torch

from scripts.phase29audit.cases import replace
from scripts.phase30.safepoint import digest, json_bytes, read_latent, write_new
from scripts.phase30.verify import verify_video
from scripts.phase30profile.receipts import gather, require, trace


OPENING = "8b411fc8a40430684a818594f75ab897180599878f2068fb7dfa81caed4fea7a"
CONTROL = "565f4a5702ea972589b1e20c22aea70124e28e93cfb4dc0a452906d492eab41f"


def field(anchor, seed, cells):
    noise = torch.randn(1, 16, cells, *anchor.shape[-2:], dtype=torch.float32,
                        generator=torch.Generator(device="cpu").manual_seed(seed), device="cpu")
    noise[:, :, :1] = anchor
    return noise


def fingerprint(x):
    return digest(x.contiguous().numpy().tobytes())


def compare(short, full):
    require(short.shape[2] == 5 and full.shape[2] == 20 and short.shape == full[:, :, :5].shape
            and torch.equal(short[:, :, :1], full[:, :, :1]), "Different conditioning or layout")
    a, b = short[:, :, 1:], full[:, :, 1:5]
    same = [j for j in range(16) if torch.equal(a[0, j], b[0, j])]
    correlation = float(torch.corrcoef(torch.stack([x.double().flatten() for x in (a, b)]))[0, 1])
    return dict(matched_channels=same, correlation=correlation, short=fingerprint(short),
                full=fingerprint(full), prefix=fingerprint(full[:, :, :5]))


def control(root):
    parent = root / "rig2-opening"
    raw = (parent / "trial.json").read_bytes()
    require(digest(raw) == OPENING, "Changed Masterpiece receipt")
    opening = json.loads(raw)
    sample = root / "Profile/rig2-2-cat-pair"
    serial = gather(sample)
    require(serial["receipt_sha256"] == CONTROL, "Changed serial control")
    d = json.loads((sample / "trial.json").read_bytes())
    require(all(opening[k] == d[k] for k in ("checkpoint", "vae", "requests", "anchor_sha256")),
            "Different controls")
    blob = (parent / "latent0.npz").read_bytes()
    require(digest(blob) == opening["artifacts"]["latent0.npz"], "Changed saved field")
    anchor = torch.from_numpy(read_latent(blob, 20)[:, :, :1].copy())
    require(fingerprint(anchor) == serial["anchor"], "Anchor mismatch")
    seed = opening["requests"][0]["seed"]
    result = compare(field(anchor, seed, 5), field(anchor, seed, 20))
    for kind, frames in (("short", 17), ("full", 77)):
        rows = [r for r in serial["runs"] if r["seed"] == seed and r["shape"][2] == frames]
        require(len(rows) == 3 and all(r["initial"] == result[kind] for r in rows),
                "Local RNG does not reproduce the recorded input")
    return dict(**result, seed=seed, anchor=serial["anchor"], opening=OPENING, control=CONTROL,
                text=d["text_hashes"], qualification=False)


def prepare(task, root):
    """Keep the original signed worker and the serial comparison untouched."""
    data = control(root)
    require(task.params["boards"] == 2 and task.params["shots"][0]["seed"] == data["seed"],
            "Wrong placement or seed")
    task.params.update(seeds=[data["seed"]], prefix_control=data)
    source = task.files["setup_case.py"].decode()
    source = replace(source, 'for kind in ("bf16","mixed","fp8"):', 'for kind in ("bf16",):')
    source = replace(source, '[(77,s["seed"])]+[(17,z) for z in params["seeds"]]', '[(17,s["seed"])]')
    source = replace(source, "77-frame single-step probe, 17-frame complete samples",
                     "first five cells of the 77-picture input, single BF16 sample")
    source = replace(source, "    x=torch.randn(1,16,1+(frames-1)//4,h//8,w//8,generator=rng)",
                     """    assert frames==17 and job["seed"]==31100
    x=torch.randn(1,16,20,h//8,w//8,generator=rng)[:,:,:5].contiguous()""")
    source = replace(source, "    x[:,:,:1]=anchor",
                     f'    x[:,:,:1]=anchor\n    assert core.latent_hash(x)=={data["prefix"]!r}')
    source = replace(source, "    tower=core.Tower(n,0,threading.Lock())", """    match=params["prefix_control"]
    assert report["anchor_sha256"]==match["anchor"] and report["text_hashes"]==match["text"]
    report["prefix_control"]=match
    tower=core.Tower(n,0,threading.Lock())""")
    compile(source, "setup_case.py", "exec")
    task.files["setup_case.py"] = source.encode()


def audit(folder):
    require(folder.name == "rig2-2-cat-prefix", "Expected one two-board control")
    d, task, receipt = trace(folder)
    data = task.params["prefix_control"]
    require(d["prefix_control"] == data and d["setup"]["complete_samples"] == 1
            and d["anchor_sha256"] == data["anchor"] and d["text_hashes"] == data["text"],
            "Conditioning changed")
    group, = d["profiles"]
    r, = group["runs"]
    name = "bf16-31100"
    job = dict(task.params["shots"][0], target=[1920, 1088, 17], output=name, diagnostic=False)
    require(group["precision"] == "bf16" and r["job"] == job and r["initial_sha256"] == data["prefix"]
            and r["blocks"] == [2400, 2400] and r["measure"]["complete"] and len(r["steps"]) == 50
            and set(d["artifacts"]) == {name+".npz", name+".mp4"}, "Unexpected trajectory")
    z = read_latent((folder / (name+".npz")).read_bytes(), 5)
    require(digest(z.tobytes()) == r["latent_sha256"] and digest(z[:, :, :1].tobytes()) == data["anchor"],
            "Changed result or anchor")
    video = verify_video(folder / (name+".mp4"), 16, 15, [1920, 1088])
    require(not video["repeats"] and video["sha256"] == d["artifacts"][name+".mp4"], "Check native video")
    return dict(receipt_sha256=receipt, prefix_control=data, ready_seconds=d["ready_seconds"],
                denoise_s=sum(step["wall_s"] for step in r["steps"]), creative_acceptance=None,
                runs=[dict(name=name, diagnostic=False, video=video)])


def screen(root, ffmpeg, weights):
    """Display the first second of the original, short control and prefix control in order."""
    import subprocess
    from scripts.phase30profile.blind import render, synchronized
    from scripts.phase30profile.stride import REFERENCE

    parent = root / "Profile"
    folder = parent / "rig2-2-cat-prefix"
    record = audit(folder)
    original = root / "rig2-opening" / REFERENCE[30][0]
    require(digest(original.read_bytes()) == REFERENCE[30][1], "Different Masterpiece playback")
    control_folder = parent / "rig2-2-cat-pair/Review"
    serial = control_folder / "bf16-31100-play.mp4"
    old = json.loads((control_folder / "bf16-31100.json").read_bytes())
    require(digest(serial.read_bytes()) == old["playback"]["video"]["sha256"]
            and old["method"] == "RIFE 4.26 symmetric FP32 CPU", "Different serial playback")
    render(folder, ffmpeg, weights, record)
    short = folder / "Review/bf16-31100-play.mp4"
    reference = folder / "opening-second.mp4"
    subprocess.run([str(ffmpeg), "-nostdin", "-v", "error", "-n", "-threads", "2", "-i", str(original),
                    "-map", "0:v", "-frames:v", "30", "-an", "-map_metadata", "-1", "-threads", "2",
                    "-c:v", "libx264", "-qp", "0", str(reference)], check=True, timeout=120)
    synchronized([reference, serial, short], folder / "comparison.mp4", ffmpeg)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--completed", action="store_true")
    parser.add_argument("--screen", type=Path, nargs=2, metavar=("FFMPEG", "WEIGHTS"))
    args = parser.parse_args()
    if args.screen:
        screen(args.root, *args.screen)
    elif args.completed:
        folder = args.root / "Profile/rig2-2-cat-prefix"
        write_new(folder / "audit.json", json_bytes(audit(folder)))
    else:
        print(json_bytes(control(args.root)).decode())
