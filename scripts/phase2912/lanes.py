"""Private chain runner. Preserve a causal latent tail in-process, never shared across devices."""
from scripts.phase299 import reuse


def worker(raw):
    code = reuse.reuse(raw, blend=True).decode()

    def change(old, new):
        nonlocal code
        if code.count(old) != 1:
            raise ValueError("Unexpected upstream worker")
        code = code.replace(old, new)

    change('second = first.pop("following")\npair = (first,second)\nassert first["output"]!=second["output"]',
           '''pair = [first, *first.pop("sequence")]
assert 1 <= len(pair) <= 6 and len(set(t["output"] for t in pair)) == len(pair)''')
    change('jitter, sudden cut, distorted architecture, text, watermark, flicker',
           'cross dissolve, ghosting, duplicated people, changing clothes, crowd, extra limbs, '
           'synchronized marching, static photograph, jitter, sudden cut, distorted architecture, text, watermark, flicker')
    change('    refinement = None', '''    inherited = None
    if settings.get("carry"):
        # The leading VAE slice has no temporal past. Re-encode its RGB anchor,
        # then copy only full four-picture cells from the verified parent.
        assert overlap == 17 and cache["parent"] == settings["source"]
        tail = cache["tail"]
        assert latent["samples"][:, :, 1:5].shape == tail.shape
        assert not latent["noise_mask"][:, :, :5].any() and latent["noise_mask"][:, :, 5:].all()
        latent["samples"][:, :, 1:5].copy_(tail)
        inherited = hashlib.sha256(tail.numpy().tobytes()).hexdigest()
    goal = None
    if settings.get("destination"):
        assert not settings.get("carry") and cache["parent"] == settings["destination"]
        assert overlap == 17 and length == 137
        # The preceding lane task is an independently sampled destination plate.
        # Hold its final four full temporal cells, leaving the middle fully generative.
        target = cache["tail"]
        assert latent["samples"][:, :, -4:].shape == target.shape
        latent["samples"][:, :, -4:].copy_(target)
        latent["noise_mask"][:, :, -4:].zero_()
        assert latent["noise_mask"][:, :, 5:-4].all()
        goal = hashlib.sha256(target.numpy().tobytes()).hexdigest()
    refinement = None''')
    change('    samples = generated["samples"]', '''    samples = generated["samples"]
    if settings.get("release_denoiser"):
        # A terminal decode has no next prompt. Evict the offloaded transformer
        # and condition tensors before allocating tiled RGB scratch buffers.
        assert number == len(pair)-1
        del cache["base"], cache["conditions"], cache["negative"]
        del positive, negative, latent, generated
        gc.collect()
        torch.cuda.empty_cache()''')
    change('        yield from coherent(samples,section)', '''        if settings.get("short_decode"):
            yield from coherent(samples,section,size=8,stride=5,warm=5)
        else:
            yield from coherent(samples,section)''')
    change('    tiling = settings.get("tiles")', '''    cache["parent"] = settings["output"]
    cache["tail"] = samples[:, :, -4:].detach().float().cpu().contiguous().clone()
    tail_digest = hashlib.sha256(cache["tail"].numpy().tobytes()).hexdigest()
    tiling = settings.get("tiles")''')
    change('return dict(warm=bool(number)', 'return dict(destination_sha256=goal, tail_sha256=tail_digest, inherited_tail=inherited, warm=bool(number)')
    change('row = dict(error=[type(exc).__name__]', '''import traceback
        row = dict(stage=[(Path(x.filename).name,x.lineno) for x in traceback.extract_tb(exc.__traceback__)[-5:]], error=[type(exc).__name__]''')
    for tag in ("preparing", "sampling", "decoding"):
        line = {"preparing": "    preparation = {}",
                "sampling": "    sampling = time.monotonic()", "decoding": "    tiling = settings.get"}[tag]
        change(line, '    Path(settings["output"]+".stage").write_text("'+tag+'")\n'+line)
    compile(code, "chain.py", "exec")
    return code.encode()


def probe(code):
    return (reuse.probe(code)
            .replace('following=first.pop("following")', 'following=first.pop("sequence")')
            .replace('assert len(rows) in (1,2)', 'assert 1 <= len(rows) <= 1+len(following)')
            .replace('enumerate((first,following))', 'enumerate([first,*following])')
            .replace('            if "error" not in take:', '''            stage = Path(take["output"]+".stage")
            if stage.is_file():
                take["last_stage"] = stage.read_text()
            if "error" not in take:''')
            .replace('            results.append(take)', '''                if take.get("destination"):
                    assert index and take["destination"] == results[-1]["output"]
                    assert take["destination_sha256"] == results[-1]["tail_sha256"]
                if take.get("carry"):
                    assert index and take["source"] == results[-1]["output"]
                    assert take["inherited_tail"] and take["inherited_tail"] == results[-1]["tail_sha256"]
            results.append(take)'''))


def schedule(trial, lanes):
    from pathlib import Path
    from scripts.phase2912.trials import HERE
    trial.add(HERE.parent/"phase299/window.py")
    trial.add(HERE.parent/"phase299/decode.py")
    trial.files["chain.py"] = worker(trial.files["wan.py"])
    trial.probe = probe(trial.probe)
    seen = set(trial.files)
    for lane in lanes:
        if not 1 <= len(lane) <= 6:
            raise ValueError("Unexpected lane length")
        prev = None
        for task in lane:
            source, name = task["source"], task["output"]
            if Path(name).name != name or name in seen:
                raise ValueError("Duplicate or invalid target")
            if source and source not in trial.files and source != prev:
                raise ValueError("Missing or cross-device input")
            if task.get("destination") and (not prev or task["destination"] != prev or task["carry"]):
                raise ValueError("Invalid destination")
            if task.get("carry") and (not prev or source != prev or task["overlap"] != 17):
                raise ValueError("Invalid history")
            seen.add(name)
            prev = name
    trial.batches = [[dict(lane[0], sequence=lane[1:]) for lane in lanes]]
