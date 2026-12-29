"""Fixed-interval paired evaluation on signed, previously generated internal shots."""

from collections import defaultdict
import hashlib
import json
from pathlib import Path
import sys

import av
import numpy as np
from PIL import Image

from coresome import creator_inference as inference


def scores(truth, result, previous, key):
    error = np.asarray(result, dtype=np.float32) - np.asarray(truth, dtype=np.float32)
    a, b = [np.asarray(p.convert("L"), dtype=np.float32) for p in (truth, result)]
    h, w = a.shape

    def blocks(p):
        return (
            p[: h // 8 * 8, : w // 8 * 8].reshape(h // 8, 8, w // 8, 8).transpose(0, 2, 1, 3).reshape(-1, 64)
        )

    x, y = blocks(a), blocks(b)
    u, v = x.mean(1), y.mean(1)
    cov = ((x - u[:, None]) * (y - v[:, None])).mean(1)
    ssim = (
        (2 * u * v + 6.5025)
        * (2 * cov + 58.5225)
        / ((u * u + v * v + 6.5025) * (x.var(1) + y.var(1) + 58.5225))
    )
    metrics = dict(
        psnr_db=10 * np.log10(255**2 / max(error.var() + error.mean() ** 2, 1e-8)),
        ssim8=ssim.mean(),
        edge_mae=np.mean([np.abs(np.diff(a - b, axis=i)).mean() for i in (0, 1)]),
    )
    if key in previous:
        metrics["delta_mae"] = np.abs(error - previous[key]).mean()
    previous[key] = error
    return metrics


def main(ridge, other, weights):
    import torch

    torch.set_num_threads(2)

    def model(pin):
        return inference.Engine({pin: weights}, device="cpu", tile=192, check=lambda: None)

    detail, noise, span = [model(pin) for pin in (inference.DETAIL, inference.NOISE, inference.SPAN)]
    rng = np.random.default_rng(271)
    results, seen = {}, set()
    for key, ids in (
        ("ridge", range(1, 7)),
        ("tide", range(1, 10, 2)),
        ("arc", range(1, 4)),
        ("glass", range(1, 3)),
        ("ember2", range(1, 3)),
        ("summit", range(1, 16, 2)),
        ("tide", range(2, 13, 2)),
    ):
        root = ridge if key == "ridge" else other / key
        receipt = json.loads(
            (
                Path("docs/evidence/phase25-4/mountain-provenance.json")
                if key == "ridge"
                else root / "receipt.json"
            ).read_bytes()
        )
        if key != "ridge" and not (receipt["signed"] and receipt["production"]):
            raise ValueError("Unsigned source.")
        hashes = {j["file"]: j["sha256"] for j in receipt["jobs"]}
        for number in ids:
            path = root / f"scene-{number:02d}.mp4"
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if digest != hashes[path.name]:
                raise ValueError("Unverified take.")
            if digest in seen:
                continue
            seen.add(digest)
            rows, previous = defaultdict(lambda: defaultdict(list)), {}
            with av.open(str(path)) as clip:
                clip.streams.video[0].codec_context.thread_count = 1
                for index, frame in enumerate(clip.decode(video=0)):
                    if index < 8:
                        continue
                    if index >= 16:
                        break
                    truth = frame.to_image()
                    w, h = truth.size
                    truth = truth.crop((0, 0, w // 4 * 4, h // 4 * 4))
                    low = truth.resize((w // 4, h // 4), Image.Resampling.LANCZOS)
                    degraded = Image.fromarray(
                        np.uint8(
                            np.clip(np.array(low) + rng.normal(0, 8, (low.height, low.width, 1)), 0, 255)
                        )
                    )
                    for name, result in (
                        ("lanczos", low.resize(truth.size, Image.Resampling.LANCZOS)),
                        ("span", span.render(low)),
                        ("detail", detail.render(low)),
                        ("noisy", degraded),
                        ("denoised", noise.render(degraded)),
                        ("clean_filter", noise.render(low)),
                    ):
                        for metric, value in scores(
                            low if name in ("noisy", "denoised", "clean_filter") else truth,
                            result,
                            previous,
                            name,
                        ).items():
                            rows[name][metric].append(value)
            if len(rows["detail"]["psnr_db"]) != 8:
                raise ValueError("Incomplete shot.")
            results[f"{key}-{number}"] = {
                k: {m: round(float(np.mean(nums)), 5) for m, nums in row.items()} for k, row in rows.items()
            }
            print(key, number, file=sys.stderr, flush=True)

    def aggregate(group):
        return {
            k: {m: round(float(np.mean([row[k][m] for row in group])), 5) for m in cols}
            for k, cols in group[0].items()
        }

    rows = list(results.values())
    print(
        json.dumps(
            dict(
                frames_per_shot=8,
                start=8,
                matched=aggregate(rows[:11]),
                additional=aggregate(rows[11:]),
                overall=aggregate(rows),
                shots=results,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
