"""Instrument the hash-pinned private worker without changing the shipped engine."""
import hashlib
from scripts.phase298.trials import BRACKET


def instrument(raw):
    if hashlib.sha256(raw).hexdigest() != BRACKET:
        raise ValueError("Review worker revision")
    source = raw.decode()

    def insert(line, extra):
        nonlocal source
        if source.count(line) != 1:
            raise ValueError("Unrecognized stage")
        source = source.replace(line, line + "\n" + extra)

    insert("    assert torch.cuda.device_count() == 1", """    from window import install, MODEL_SHA256
    counters = install()
    peak = {}
    def checkpoint(stage):
        torch.cuda.synchronize()
        peak[stage] = dict(allocated=torch.cuda.max_memory_allocated(), reserved=torch.cuda.max_memory_reserved())
        torch.cuda.reset_peak_memory_stats()""")
    insert("    sampling = time.monotonic()", '    checkpoint("prepare")')
    insert("    sampled = time.monotonic()", '    checkpoint("diffusion")')
    insert('        frame.to_image().save(settings["output"]+".png")', '''    checkpoint("decode")
    assert counters["ffn"] and counters["rotary"]''')
    source = source.replace("torch_peak_bytes=torch.cuda.max_memory_reserved(),",
        'token_blocks=counters, runtime_digest=MODEL_SHA256, stage_peak=peak, torch_peak_bytes=max(p["reserved"] for p in peak.values()),')
    compile(source, "bounded.py", "exec")
    return source.encode()


def paired(raw):
    """Emit the baseline and the aligned reconstruction from one exact latent."""
    source = instrument(raw).decode()
    start = source.index('    with av.open(settings["output"], "w",')
    stop = source.index('    with av.open(settings["output"]) as src:', start)
    writer = source[start:stop].replace('av.open(settings["output"],', 'av.open(filename,')
    writer = writer.replace('enumerate(decoded_frames())','enumerate(frames)')
    writer = '\n'.join('    '+line for line in writer.splitlines())
    code = '''    from decode import coherent
    def write(filename, frames):
''' + writer + '''
        assert n + 1 == length
    write(settings["control"], decoded_frames())
    checkpoint("baseline_decode")
    with av.open(settings["control"]) as check:
        assert check.streams.video[0].frames == length
    def section(chunk):
        return vae.decode_tiled(chunk, **tiling).reshape(-1, height, width, 3)
    write(settings["output"], coherent(samples,section))
'''
    source = source[:start]+code+source[stop:]
    compile(source,"paired.py","exec")
    return source.encode()


def paired_probe(probe):
    line = '            artifact(item["output"])'
    if probe.count(line)!=1:
        raise ValueError("Check probe")
    return probe.replace(line,line+'''
            artifact(item["control"])
            item["control_sha256"]=report["artifacts"][item["control"]]''')
