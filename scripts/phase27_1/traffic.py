"""Small moving objects in a camera pan. Internal metrics only. See the visual report for source rights."""

from collections import defaultdict
from collections import deque
import hashlib
import json
from pathlib import Path
import sys

import av
import numpy as np
from PIL import Image
import torch

from coresome import creator_inference as inference
from coresome.creator_timeline import scene_cut
from scripts.phase27_1.quality import scores


def main(folder, weights):
    path = folder / "A1_Koeln_Zeitraffer.webm"
    digest = "efe169bb62f3c7175d7a6cdf4d4e46e6e28743d819ea8b8f051d08503b169e24"
    if path.stat().st_size != 19648767 or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError("Check the original licensed source")
    torch.set_num_threads(2)

    def model(pin):
        return inference.Engine({pin: weights}, device="cpu", tile=192, check=lambda: None)

    flow, detail, span = [model(pin) for pin in (inference.RIFE, inference.DETAIL, inference.SPAN)]
    previous, means = {}, defaultdict(list)
    values = []

    def track(name, truth, predicted):
        result = scores(truth, predicted, previous, name)
        for k, v in result.items():
            means[name + "_" + k].append(float(v))
        return round(float(result["psnr_db"]), 5)

    region = (240, 350, 1680, 590)
    items = deque(maxlen=3)
    with path.open("rb") as src, av.open(src, format="webm", options={"protocol_whitelist": "pipe"}) as clip:
        (stream,) = clip.streams
        if stream.codec_context.name != "vp9" or stream.average_rate != 25:
            raise ValueError("Unexpected codec or clock")
        stream.codec_context.thread_count = 2
        for i, picture in enumerate(clip.decode(video=0)):
            if i < 82:
                continue
            if i > 102:
                break
            frame = picture.to_image()
            small = frame.resize((480, 270), Image.Resampling.LANCZOS)
            for name, image in (
                ("lanczos", small.resize(frame.size, Image.Resampling.LANCZOS)),
                ("span", span.render(small)),
                ("detail", detail.render(small)),
            ):
                track(name, frame, image)
                if i == 99:
                    image.crop(region).save(folder / (name + ".png"))
            items.append(frame)
            if i <= 82 or i % 2:
                continue
            left, truth, right = items
            # 960p-wide motion inputs stay inside the candidate profile's source budget.
            a, b, c = [x.resize((960, 540), Image.Resampling.LANCZOS) for x in items]
            cut = scene_cut(a, c)
            generated = a if cut else flow.render(a, c, 0.5)
            entry = dict(
                index=i - 1, cut=cut, hold=track("hold", b, a), interpolation=track("rife", b, generated)
            )
            road = (120, 175, 840, 295)
            for label, image in (("road_hold", a), ("road_rife", generated)):
                entry[label] = track(label, b.crop(road), image.crop(road))
            values.append(entry)
            if i == 100:
                for key, image in (("truth", b), ("earlier", a), ("later", c), ("prediction", generated)):
                    image.crop(road).save(folder / (key + ".png"))
                truth.crop(region).save(folder / "native.png")
    if len(values) != 10:
        raise ValueError("Missing frames")
    print(
        json.dumps(
            dict(
                author="Superbass",
                license="CC BY-SA 4.0",
                source="https://commons.wikimedia.org/wiki/File:A1_Koeln_Zeitraffer.webm",
                sha256=digest,
                first=82,
                last=102,
                road_box=road,
                samples=values,
                averages={key: round(float(np.mean(vals)), 6) for key, vals in means.items()},
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
