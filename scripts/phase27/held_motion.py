"""Reconstruct withheld real frames at three different points within a known interval."""
import argparse
from fractions import Fraction
import hashlib
import json
from pathlib import Path

import av
from PIL import Image

from compare_orders import psnr
from ridge import ROOT, inference, timeline


def inspect(path, digest, engine):
    with path.open("rb") as stream:
        assert hashlib.file_digest(stream, "sha256").hexdigest() == digest
    evaluations = []
    with av.open(str(path)) as clip:
        clip.streams.video[0].codec_context.thread_count = 1
        frames = clip.decode(video=0)
        for index in range(29):
            frame = next(frames)
            if index not in (8, 20, 28):
                continue
            pictures = [frame.to_image()] + [next(frames).to_image() for _ in range(4)]
            start, end = pictures[0], pictures[-1]
            cut = bool(timeline.scene_cut(start, end))
            for part in (1, 2, 3):
                t = Fraction(part, 4)
                truth = pictures[part]
                middle = start if cut else engine.render(start, end, t)
                nearest = start if part <= 2 else end
                evaluations.append(dict(start_seconds=float(frame.pts * frame.time_base), fraction=float(t), cut=cut,
                    hold_db=psnr(start, truth), nearest_db=psnr(nearest, truth), rife_db=psnr(middle, truth),
                    blend_db=psnr(Image.blend(start, end, float(t)), truth)))
    return evaluations


def main(args):
    ridge = json.loads((ROOT / "docs/evidence/phase25-4/mountain-provenance.json").read_bytes())
    tide = json.loads((args.tide / "receipt.json").read_bytes())
    assert tide["production"] and tide["signed"] and tide["mode"] == "tide"
    model = inference.Engine({inference.RIFE: args.weights}, device="cpu", tile=320, check=lambda: None)
    rows = {}
    for key, root, record, numbers in (("ridge", args.ridge, ridge, range(1, 7)),
                                       ("coast", args.tide, tide, range(1, 10, 2))):
        digests = {j["file"]: j["sha256"] for j in record["jobs"]}
        for number in numbers:
            name = f"scene-{number:02d}.mp4"
            rows[f"{key}_{number}"] = inspect(root / name, digests[name], model)
    print(json.dumps(dict(metrics=model.metrics, shots=rows), indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("ridge", "tide", "weights"):
        parser.add_argument(name, type=Path)
    if not __debug__:
        parser.error("Verification requires assertions")
    main(parser.parse_args())
