"""Generate stereo foley locally. Qwen scores acoustic layers, then a bounded DSP voice renders each layer."""
import json
import os
import re
from pathlib import Path
import sys
import time
import wave

MODEL = "coresome-foley-qwen3-v1"
PLANNER = "qwen3-0.6b"
REVISION = "c1899de289a04d12100db370d81485cdf75e47ca"
ROOT = Path("/opt/coresome/models") / PLANNER
LAYERS = ("ocean surf", "wind", "rain", "birds", "footsteps", "thunder", "cinematic whoosh", "cinematic impact")
RATE = 48000


def _stage(code):
    if "CREATOR_PROGRESS_FD" in os.environ:
        os.write(int(os.environ["CREATOR_PROGRESS_FD"]), code)


def ready():
    try:
        return bool((ROOT / "model.safetensors").is_file() and os.statvfs(ROOT).f_flag & os.ST_RDONLY)
    except OSError:
        return False


def settings(body):
    prompt, seconds = body.get("prompt"), body.get("seconds")
    seed = body.get("seed")
    intensity = body.get("intensity", 50)
    if not isinstance(prompt, str) or not 1 <= len(prompt.strip()) <= 360:
        raise ValueError("Describe an effect in up to 360 characters.")
    if type(seconds) is not int or not 1 <= seconds <= 60:
        raise ValueError("Choose 1 to 60 seconds of sound.")
    if type(intensity) is not int or not 1 <= intensity <= 100:
        raise ValueError("Choose an intensity from 1 to 100.")
    if seed is None:
        seed = int.from_bytes(os.urandom(4), "big")
    if type(seed) is not int or not 0 <= seed < 2**32:
        raise ValueError("Use a 32-bit seed.")
    return dict(prompt=prompt.strip(), seconds=seconds, seed=seed, intensity=intensity,
                renderer=MODEL, revision=REVISION)


def score(prompt):
    """Constrain the language model to one token per acoustic family, without executing generated code."""
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    torch.set_num_threads(4)
    torch.set_num_interop_threads(1)
    tokenizer = AutoTokenizer.from_pretrained(ROOT, local_files_only=True, trust_remote_code=False)
    model = AutoModelForCausalLM.from_pretrained(ROOT, local_files_only=True, trust_remote_code=False,
                                                use_safetensors=True, dtype=torch.float32)
    letters = "ABCDEFGH"
    categories = ", ".join(f"{letter} = {layer}" for letter, layer in zip(letters, LAYERS, strict=True))
    # Explicit family names constrain timbre. The planner still scores each named layer
    # and its envelope. This avoids turning a named ocean into a generic impact.
    aliases = ("sea|ocean|surf|waves?|beach|coast|shore", "wind|gusts?|breeze", "rain|rainfall|drizzle",
               "birds?|chirps?|birdsong|gulls?", "footsteps?|steps?|walking", "thunder|thunderclap",
               "whoosh|swoosh|flyby", "impact|boom|hit|collision")
    explicit = [i for i, pattern in enumerate(aliases) if re.search(r"\b(?:" + pattern + r")\b", prompt, re.I)]
    questions = [
        "Which sound is described? " + categories,
        "What is the acoustic energy? A = gentle, B = moderate, C = powerful",
        "What is the rhythm? A = slow, B = natural, C = fast",
    ]
    requests = [[dict(role="user",content=q + ". Answer with one letter. Description: " + prompt)] for q in questions]
    tokenizer.padding_side = "left"
    tokens = tokenizer.apply_chat_template(requests, tokenize=True, add_generation_prompt=True, padding=True,
                                           enable_thinking=False, return_tensors="pt", return_dict=True)
    if tokens["input_ids"].shape[1] > 1700:
        raise ValueError("Use a shorter description.")
    ids = [tokenizer.encode(c, add_special_tokens=False) for c in letters]
    if any(len(x) != 1 for x in ids):
        raise ValueError("Unexpected sound planner tokenizer.")
    with torch.inference_mode():
        logits = model(**tokens, logits_to_keep=1).logits[:, -1, [x[0] for x in ids]].float()
        values = torch.softmax(logits[0], dim=0).tolist()
        tone, pace = (torch.softmax(logits[1:, :3], dim=1) @ torch.tensor([.78,1.,1.24])).tolist()
    ordered = sorted(((LAYERS[i], values[i]) for i in explicit or range(len(LAYERS))),key=lambda x:x[1],reverse=True)
    layers = {name: round(max(.22 if explicit else 0, value/max(ordered[0][1],1e-12)), 4)
              for name,value in ordered[:2] if explicit or value >= ordered[0][1]*.18}
    return layers, round(tone, 4), round(pace, 4)


def synthesize(values, layers, output, tone=1., pace=1.):
    import numpy as np
    # Short independent overlapping noise windows keep memory bounded for a full minute.
    rng = np.random.default_rng(values["seed"])
    samples = RATE*values["seconds"]
    strength = min(1., values["intensity"]/100*tone)
    stereo = np.zeros((2, samples), dtype=np.float32)
    t = np.arange(samples, dtype=np.float32)/RATE
    win = 32768
    envelope = np.sqrt(np.hanning(win)).astype(np.float32)
    frequencies = np.fft.rfftfreq(win, 1/RATE)

    def noise(low, high):
        band = np.minimum(1, frequencies/low)**2 / (1 + (frequencies/high)**4)
        band /= np.sqrt(np.mean(band**2))
        result = np.zeros(samples, dtype=np.float32)
        for pos in range(-win//2, samples, win//2):
            wavelet = np.fft.irfft(np.fft.rfft(rng.standard_normal(win))*band)*envelope
            begin, end = max(0, pos), min(samples, pos+win)
            result[begin:end] += wavelet[begin-pos:end-pos]
        return result

    def modulation(period):
        period /= pace
        points = np.arange(0,values["seconds"]+period,period)
        return np.interp(t,points,rng.uniform(.25,1,len(points))).astype(np.float32)

    for name,gain in layers.items():
        if name not in LAYERS or not 0 < gain <= 1:
            raise ValueError("Invalid sound layer.")
        if name in ("ocean surf","wind","rain","thunder","cinematic whoosh","cinematic impact"):
            if name == "ocean surf":
                phase = t*pace*(.82 + .28*strength) + .8*np.sin(t*.43) + rng.uniform(-1,1)
                swell = (.5+.5*np.cos(phase))**2
                spray = (.5+.5*np.cos(phase-.73))**3
                low = noise(32, 235)*(.22+.57*swell)
                for channel in stereo:
                    channel += gain*(low+noise(185,1400)*(.12+.42*swell)*modulation(.45)
                                     +noise(1800,6800)*(.028+.24*spray)*modulation(.14))
            elif name == "rain":
                body = noise(90,790)*.12
                for channel in stereo:
                    channel += gain*(body+noise(600,9300)*(.17+.16*modulation(.35)))
                    for _ in range(round(values["seconds"]*(80+115*strength))):
                        pos = int(rng.integers(samples))
                        u=t[:min(1450,samples-pos)]
                        channel[pos:pos+len(u)] += gain*np.exp(-u*235)*rng.uniform(.35,1.9)*np.sin(
                            u*(rng.uniform(2400,19000)+200000*u))
            elif name == "wind":
                gusts = modulation(1.7)
                base = noise(32,350)*gusts
                for channel in stereo:
                    channel += gain*(base*.57+noise(140,1800)*gusts**2*modulation(.26))
            elif name == "cinematic whoosh":
                progress = t/values["seconds"]
                body = noise(50,550)
                for i,channel in enumerate(stereo):
                    x = (progress-.51-.055*i)*6
                    channel += gain*np.exp(-x*x)*(body+noise(500,5000)*np.exp(-2*x*x))
            else:
                thunder = name == "thunder"
                local = np.maximum(0,t-min(.3,values["seconds"]*.12))
                decay = 1.0 if thunder else 3.8
                body = noise(24,125)*modulation(.13)*np.exp(-decay*local)
                for channel in stereo:
                    crack = noise(140,3500)*np.exp(-local*(8 if thunder else 26))
                    channel += gain*(1-np.exp(-1500*local))*(body+.33*crack+
                              .34*np.sin((295+410*np.exp(-local*9))*local)*np.exp(-local*5))
        else:
            moment = .07
            bird = name == "birds"
            while moment < values["seconds"]:
                pos = int(moment*RATE)
                u = t[:min(samples-pos, int(RATE*rng.uniform(.08,.27)))]
                if bird:
                    phrase = 2*np.pi*u*(rng.uniform(1900,3800)+rng.uniform(-1800,4100)*u)+3*np.sin(u*72)
                    note = np.sin(phrase)+.12*np.sin(2*phrase)
                else:
                    note = np.sin(u*(520-380*u))*np.exp(-u*25)+.38*rng.standard_normal(len(u))*np.exp(-u*21)
                pan = rng.uniform(.22,.78)
                shape = np.hanning(len(u)) if bird else (1-np.exp(-800*u))
                stereo[:,pos:pos+len(u)] += gain*note*shape*np.array([[pan],[1-pan]])
                moment += rng.uniform(.23,1.35) if bird else rng.uniform(.48,.62)-.16*strength

    peak = np.max(np.abs(stereo))
    if not np.isfinite(peak) or peak < 1e-5:
        raise ValueError("The sound engine returned no usable samples.")
    stereo *= (.18+.71*strength)/peak
    fade = min(RATE//20, samples//4)
    stereo[:,:fade] *= np.linspace(0,1,fade)
    stereo[:,-fade:] *= np.linspace(1,0,fade)
    with wave.open(str(output),"wb") as file:
        file.setparams((2,2,RATE,0,"NONE","NONE"))
        file.writeframes((stereo.T*32767).astype("<i2").tobytes())
    return dict(layers=layers, samples=samples, sample_rate=RATE, rms=float(np.sqrt(np.mean(stereo**2))))


if __name__ == "__main__":
    os.environ.update(CUDA_VISIBLE_DEVICES="", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                      USE_HUB_KERNELS="NO", TOKENIZERS_PARALLELISM="false")
    if not os.statvfs(ROOT).f_flag & os.ST_RDONLY:
        raise SystemExit(1)
    target=Path(sys.argv[1])
    values=settings(json.load(sys.stdin))
    start=time.monotonic()
    _stage(b"L")
    mix,tone,pace=score(values["prompt"])
    planned=time.monotonic()
    _stage(b"S")
    metrics=synthesize(values, mix, target/"track.wav", tone, pace)
    metrics.update(tone=tone, pace=pace)
    metrics.update(planner_seconds=round(planned-start,3),render_seconds=round(time.monotonic()-planned,3))
    with (target/"runtime.json").open("x") as file:
        json.dump(metrics,file)
