"""Private 4x spatial and adjacent-frame tests against the same source pictures."""
import argparse
import hashlib
import json
from pathlib import Path

import av
import numpy as np
from PIL import Image

from compare_orders import psnr
from ridge import ROOT, inference


PRETRAIN = ("Phips/4xSPAN_pretrains", "e831aeca4b8baa5de427616c74c3f562a420c8cf")
EXPERIMENTS = {
    "pixel": (*PRETRAIN, "4xpix_span_pretrain.safetensors", 8965812,
              "5b654da0254c5e28196de2c660460a5b167d48aa5289e47345e209f6f8a8333c"),
    "mssim": (*PRETRAIN, "4xmssim_span_pretrain.safetensors", 8965812,
              "e0468355ee34977c73394d3068a98703aa9601e51f2ded6569f371b17d64fe68"),
}


def predict(picture, weights, transform):
    import torch
    with torch.inference_mode():
        return transform.image(inference.span4(transform.tensor(picture), weights, normalize=False))


def sample(path, digest, model, alternatives):
    with path.open("rb") as stream:
        assert hashlib.file_digest(stream, "sha256").hexdigest() == digest
    scores = {name: [] for name in ("lanczos", "span", *alternatives)}
    errors = {key: [] for key in scores}
    previous = {}
    with av.open(str(path)) as clip:
        clip.streams.video[0].codec_context.thread_count = 1
        for index, frame in enumerate(clip.decode(video=0)):
            if index < 8:
                continue
            if index == 16:
                break
            truth = frame.to_image()
            assert truth.size == (832, 468)
            low = truth.resize((208, 117), Image.Resampling.LANCZOS)
            results = {"lanczos": low.resize(truth.size, Image.Resampling.LANCZOS), "span": model.render(low)}
            results.update((key, predict(low, weights, model)) for key, weights in alternatives.items())
            for key, result in results.items():
                scores[key].append(psnr(result, truth))
                residual = np.asarray(result, dtype=np.int16) - np.asarray(truth, dtype=np.int16)
                if key in previous:
                    errors[key].append(float(np.abs(residual - previous[key]).mean()))
                previous[key] = residual
    assert all(len(s) == 8 for s in scores.values())
    return {key: dict(psnr_db=round(float(np.mean(scores[key])), 4),
                      delta_mae=round(float(np.mean(errors[key])), 4)) for key in scores}


def main(args):
    ridge = json.loads((ROOT / "docs/evidence/phase25-4/mountain-provenance.json").read_bytes())
    tide = json.loads((args.tide / "receipt.json").read_bytes())
    assert tide["production"] and tide["signed"] and tide["mode"] == "tide"
    model = inference.Engine({inference.SPAN: args.weights}, device="cpu", tile=320, check=lambda: None)
    from safetensors.torch import load
    alternatives = {}
    for key, pin in EXPERIMENTS.items():
        state = load(inference.verified(args.weights, pin))
        assert "no_norm" in state
        alternatives[key] = inference.fuse_span(state)
    rows = {}
    for key, root, record, numbers in (("ridge", args.ridge, ridge, range(1, 7)),
                                       ("coast", args.tide, tide, range(1, 10, 2))):
        digests = {j["file"]: j["sha256"] for j in record["jobs"]}
        for number in numbers:
            name = f"scene-{number:02d}.mp4"
            rows[f"{key}_{number}"] = sample(root / name, digests[name], model, alternatives)
    print(json.dumps(dict(frames_per_shot=8, start_frame=8, shots=rows), indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("ridge", "tide", "weights"):
        parser.add_argument(name, type=Path)
    if not __debug__:
        parser.error("Verification requires assertions")
    main(parser.parse_args())
