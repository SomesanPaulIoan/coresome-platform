"""Private HD held-out test. Read only the bounded raw public-domain prefixes."""

from collections import defaultdict
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import sys
import time

import av
import numpy as np
from PIL import Image
import torch

from coresome import creator_inference as inference
from scripts.phase27_1.quality import scores


def raw(path):
    if path.stat().st_size != 22120001:
        raise ValueError("Use byte range 0-22120000 from Xiph's public domain Y4M files.")
    with path.open("rb") as stream:
        if stream.readline(100) != b"YUV4MPEG2 W1280 H720 F60:1 Ip A0:0 C420jpeg XYSCSS=420JPEG\n":
            raise ValueError("Unexpected format.")
        for _ in range(15):
            if stream.read(6) != b"FRAME\n":
                raise ValueError("Invalid picture boundary.")
            pix = np.frombuffer(stream.read(1280 * 1080), dtype=np.uint8).reshape(1080, 1280)
            yield av.VideoFrame.from_ndarray(pix, format="yuv420p").to_image()


def main(folder, weights, out):
    torch.set_num_threads(2)
    out.mkdir(mode=0o700, exist_ok=False)

    def engine(*models):
        return inference.Engine({pin: weights for pin in models}, device="cpu", tile=192, check=lambda: None)

    flow = engine(inference.RIFE)
    detail = engine(inference.DETAIL)
    span = engine(inference.SPAN)
    both = engine(inference.DETAIL, inference.RIFE)
    records = {}
    for path in sorted(folder.glob("*.y4m")):
        values = defaultdict(list)
        previous = {}

        def track(k, truth, image):
            for name, value in scores(truth, image, previous, k).items():
                values[k + "_" + name].append(float(value))

        truth = list(raw(path))
        lo = [im.resize((320, 180), Image.Resampling.LANCZOS) for im in truth]
        for i, frame in enumerate(truth):
            for label, prediction in (
                ("lanczos", lo[i].resize(frame.size, Image.Resampling.LANCZOS)),
                ("span", span.render(lo[i])),
                ("detail", detail.render(lo[i])),
            ):
                track(label, frame, prediction)
                if i == 7:
                    prediction.save(out / f"{path.stem}-{label}.png")
            if i % 2:
                hold = truth[i - 1]
                track("hold", frame, hold)
                pred = flow.render(hold, truth[i + 1], Fraction(1, 2))
                track("rife", frame, pred)
                a, b = lo[i - 1], lo[i + 1]
                for order in ["rife_first", "detail_first"]:
                    start = time.perf_counter()
                    combined = (
                        both.render(a, b, 0.5)
                        if order == "rife_first"
                        else flow.render(detail.render(a), detail.render(b), 0.5)
                    )
                    values[order + "_seconds"].append(time.perf_counter() - start)
                    track(order, frame, combined)
                if i == 7:
                    frame.save(out / f"{path.stem}-reference.png")
                    pred.save(out / f"{path.stem}-rife.png")
        averages = {k: round(sum(v) / len(v), 6) for k, v in values.items()}
        records[path.name] = dict(sha256=hashlib.sha256(path.read_bytes()).hexdigest(), means=averages)
        print(path.name, averages["lanczos_psnr_db"], averages["detail_psnr_db"], file=sys.stderr, flush=True)
    if len(records) != 6:
        raise ValueError("Expected the six public domain HD samples.")
    print(
        json.dumps(
            dict(
                source="https://media.xiph.org/video/derf/y4m/",
                byte_range=[0, 22120000],
                frames_per_clip=15,
                held_midpoints_per_clip=7,
                width=1280,
                height=720,
                fps=60,
                measurements=records,
                mean={
                    k: round(float(np.mean([r["means"][k] for r in records.values()])), 6) for k in averages
                },
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
