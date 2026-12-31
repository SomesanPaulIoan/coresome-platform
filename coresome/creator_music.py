"""One disposable local ACE-Step process. Never execute model repository code."""
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import wave

MODEL = "ace-step-1.5-turbo"
REVISION = "371bb1680f8c88d8c1083f6ffb6330d3d55bff76"
SHA256 = "67b0f43aa5c51c840bd0228e6a935d8ff416ec87e5df2fc0637da17a561252bc"
SIZE = 10025478736
WEIGHTS = Path("/opt/coresome/models") / MODEL / "checkpoints/ace_step_1.5_turbo_aio.safetensors"


def _stage(code):
    if "CREATOR_PROGRESS_FD" in os.environ:
        os.write(int(os.environ["CREATOR_PROGRESS_FD"]), code)


def ready():
    try:
        return bool(WEIGHTS.is_file() and WEIGHTS.stat().st_size == SIZE and os.statvfs(WEIGHTS).f_flag & os.ST_RDONLY)
    except OSError:
        return False


def settings(body):
    prompt, seconds, seed = body.get("prompt"), body.get("seconds"), body.get("seed")
    if not isinstance(prompt, str) or not 1 <= len(prompt.strip()) <= 500:
        raise ValueError("Describe an original instrumental soundtrack in up to 500 characters.")
    if type(seconds) is not int or not 10 <= seconds <= 60:
        raise ValueError("Choose 10–60 seconds of music.")
    bpm = body.get("bpm", 88)
    if type(bpm) is not int or not 60 <= bpm <= 160:
        raise ValueError("Choose a tempo between 60 and 160 BPM.")
    if seed is None:
        seed = int.from_bytes(os.urandom(4), "big")
    if type(seed) is not int or not 0 <= seed < 2**32:
        raise ValueError("Choose a 32-bit seed.")
    values = dict(prompt=prompt.strip(), seconds=seconds, seed=seed, renderer=MODEL, revision=REVISION)
    # Legacy takes and signed portable projects predate the optional field.
    # Preserve their exact settings shape and apply 88 BPM at render time.
    if "bpm" in body:
        values["bpm"] = bpm
    return values


def render(values, target, weights=WEIGHTS):
    from pathlib import Path
    _stage(b"C")
    with Path(weights).open("rb") as stream:
        if os.fstat(stream.fileno()).st_size != SIZE or hashlib.file_digest(stream, "sha256").hexdigest() != SHA256:
            raise ValueError("The soundtrack checkpoint failed verification.")
    import numpy as np
    import torch

    sys.path.insert(0, "/opt/ComfyUI")
    sys.argv[1:] = []
    import comfy.sd
    import nodes
    from comfy_extras.nodes_ace import TextEncodeAceStepAudio15, EmptyAceStep15LatentAudio
    from comfy_extras.nodes_audio import VAEDecodeAudio
    from comfy_extras.nodes_model_advanced import ModelSamplingAuraFlow

    seed, seconds = values["seed"], values["seconds"]
    with torch.inference_mode():
        _stage(b"L")
        start = time.monotonic()
        model, clip, vae = comfy.sd.load_checkpoint_guess_config(str(weights), output_vae=True, output_clip=True)[:3]
        model = ModelSamplingAuraFlow().patch_aura(model, 3.0)[0]
        loaded = time.monotonic()
        _stage(b"P")
        positive = TextEncodeAceStepAudio15.execute(clip, "original instrumental, no vocals, " + values["prompt"],
            "[Instrumental]", seed, values.get("bpm", 88), seconds, "4", "unknown", "C major", True, 2., .85, .9, 0, 0.).result[0]
        negative = nodes.ConditioningZeroOut().zero_out(positive)[0]
        latent = EmptyAceStep15LatentAudio.execute(seconds, 1).result[0]
        _stage(b"M")
        sampled = nodes.KSampler().sample(model, seed, 8, 1., "euler", "simple", positive, negative, latent)[0]
        _stage(b"A")
        result = VAEDecodeAudio.execute(vae, sampled).result[0]
        samples = result["waveform"][0].detach().float().cpu().numpy()
        rate = result["sample_rate"]
        if (rate != 48000 or samples.ndim != 2 or samples.shape[0] != 2 or
                abs(samples.shape[1] - seconds * rate) > rate // 10 or not np.isfinite(samples).all()
                or np.max(np.abs(samples)) < .001):
            raise ValueError("No complete stereo soundtrack was produced.")
        samples = samples[:, :seconds * rate]
        samples = samples * (.93 / np.max(np.abs(samples)))
        with wave.open(str(target), "wb") as out:
            out.setparams((2, 2, rate, 0, "NONE", "NONE"))
            out.writeframes((samples.T * 32767).astype("<i2").tobytes())
        return dict(model_load_seconds=round(loaded-start, 3), render_seconds=round(time.monotonic()-start, 3),
                    sample_rate=rate, samples=samples.shape[1], rms=float(np.sqrt(np.mean(samples**2))),
                    peak_cuda_allocated_bytes=torch.cuda.max_memory_allocated())


if __name__ == "__main__":
    if not ready():
        raise SystemExit(1)
    stage = Path(sys.argv[1])
    metrics = render(settings(json.load(sys.stdin)), stage / "track.wav")
    with (stage / "runtime.json").open("x") as output:
        json.dump(metrics, output)
