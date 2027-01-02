"""Private qualification only. Compose frozen workers without modifying saved trial code."""
import base64
import hashlib
import inspect
from pathlib import Path
from types import SimpleNamespace

from scripts.dual.compose import buffered
from scripts.dual.launch import Dual
from scripts.phase29audit.cases import replace
from scripts.phase30profile.device_order import align
from scripts.phase30profile.launch import Profile
from scripts.phase30profile.wan_replay import pack_arriving

HERE = Path(__file__).parent
CAST = "1409d650c373b713156c03db305903fe9825c7395bff4c1516c072e04a9effed"


def retain(model, check):
    """Reuse exact publisher bytes within one encrypted, ephemeral rental only."""
    # The qualified worker makes a fresh /workspace/tmp... per job. The parent
    # supplies a separate private project directory with no external writers.
    cache = Path(os.environ["VIDEO_TRIAL_SHARDS"])
    assert cache.is_absolute() and cache.parent == Path("/workspace") and not cache.is_symlink()
    name, = model[2]
    remote, size, sha = model[2][name]
    assert Path(name).name == name and not Path(name).exists() and len(sha) == 64
    path = cache / sha
    if not path.exists():
        receive_original(model, check)
        os.link(name, path)
        return
    assert path.is_file() and not path.is_symlink() and path.stat().st_size == size
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(4 * 1024**2):
            check()
            h.update(chunk)
    if h.hexdigest() != sha:
        raise ValueError("Changed cached shard")
    os.link(path, name)


def longcat(rig, frames):
    job = Dual(SimpleNamespace(rig=rig, mode="guided"))
    del job.params["adapter"]
    job.params.update(seeds=[31100], pictures=frames)
    if rig == "rig2":
        # The Ada transport avoids the previously measured cgroup OOM.
        buffered(job)
    else:
        src = job.files["weights.py"].decode()
        src = replace(src, "def receive(model, check):", "def receive_original(model, check):")
        job.files["weights.py"] = (src + "\n" + inspect.getsource(retain) + "\nreceive = retain\n").encode()
    code = job.files["guidance.py"].decode()
    code = code[:code.index("        for frames, order in")] + code[code.index("        profiles = []"):]
    code = code[:code.index("        # Avoid a second download")] + "    return pending, False\n"
    code = replace(code, "x = initial(17, seed)", 'x = initial(params["pictures"], seed)')
    code = replace(code, "target=[1920, 1088, 17]", 'target=[1920, 1088, params["pictures"]]')
    job.files["guidance.py"] = code.encode()
    code = job.files["setup_case.py"].decode()
    code = code[:code.index('    report["micro"]={}')] + code[code.index('    base=params["checkpoint"]'):]
    code = replace(code, 'frames.cpu().view(17,1088,1920,3)[1:]',
                   'frames.cpu().view(params["pictures"],1088,1920,3)[1:]')
    job.files["setup_case.py"] = code.encode()
    # Do not include an adapter or its loader in the qualification capsule.
    for name in ("adapter.py", "distill.py"):
        job.files.pop(name)
    return align(job)


def wan(rig, n, task, frames, precision):
    if task not in ("t2v", "i2v") or precision not in ("fp8", "bf16", "mixed"):
        raise ValueError("Unknown image or text trajectory")
    if n == 2 and rig == "rig3" and precision != "fp8":
        raise ValueError("No complete two-board Blackwell BF16 loading control")
    job = Profile(rig, 3 if rig == "rig3" else 2, task+"-pair")
    job.params.update(boards=n, seeds=[31100], precisions=[precision])
    job.params["shot"]["target"] = [1920, 1088, frames]
    code = job.files["setup_case.py"].decode()
    code = replace(code, "frames in (17,77)", "frames in (33,77)")
    if precision == "fp8":
        code = replace(code, "def load(params,stage,report,check,meter):",
                       inspect.getsource(pack_arriving) + "\n\ndef load(params,stage,report,check,meter):")
        code = replace(code, "                expert.tensor(k,w)",
                       "                expert.tensor(k,w)\n                pack_arriving(k,expert)")
    if task == "i2v":
        # Untiled 17-frame conditioning already reached 15,119 MiB. Keep
        # resolution, temporal cells and the anchor. Record the change explicitly.
        code = replace(code, "z=fmt.process_in(vae.encode(video)).float().cpu()",
                       "z=fmt.process_in(vae.encode_tiled(video,tile_x=448,tile_y=384,"
                       "overlap=64,tile_t=33,overlap_t=8)).float().cpu()")
        job.params["shot"]["conditioning"] = "tiled 448x384 overlap 64, temporal 33 overlap 8"
    job.files["setup_case.py"] = code.encode()
    return align(job)


def capsule(job, n):
    if "cast0.png" in job.files and hashlib.sha256(job.files["cast0.png"]).hexdigest() != CAST:
        raise ValueError("Unexpected source")
    # Read the same project asset at every image-conditioned invocation.
    meter = job.files["meters.py"].decode()
    job.files["meters.py"] = replace(meter, '{"movflags":"+faststart"}',
        '{"movflags":"+faststart","movie_timescale":"15360","video_track_timescale":"15360"}').encode()
    source = job.script(["test"] * n)
    lines = source.splitlines(keepends=True)
    assert lines[0].startswith("expected=") and lines[3].startswith("limit=")
    setup = ("import os,base64,hashlib\n"
             "from pathlib import Path\n"
             "os.environ['VIDEO_TRIAL_SHARDS']=str(Path.cwd())\n")
    if "cast0.png" in job.files:
        setup += (f"assert hashlib.sha256(Path('cast0.png').read_bytes()).hexdigest()=={CAST!r}\n"
                  "payload['cast0.png']=base64.b64encode(Path('cast0.png').read_bytes()).decode()\n")
        # No second image copy in the command, even for the returning worker.
        lines[1] = replace(lines[1], base64.b64encode(job.files["cast0.png"]).decode(), "")
    source = "".join(lines[1:3]) + setup + "".join(lines[4:])
    compile(source, "qualification", "exec")
    if "max(x[2] for x in values.values()) < 80" not in source or "or trip.is_set()" not in source:
        raise ValueError("Telemetry guard required")
    return source


def comparison(rig, count):
    if (rig, count) not in (("rig2", 2), ("rig3", 2)):
        raise ValueError("Two-board comparison only")
    pictures = 33
    primary = longcat(rig, pictures)
    clip = ("longcat", "Masterpiece", capsule(primary, count), 8200, "dual-31100", pictures-1)

    def alternative(task):
        entry = wan(rig, count, task, pictures, "fp8")
        return (task, "Quality", capsule(entry, count), 11200, "fp8-31100", pictures)

    return primary.files["cast0.png"], [clip, alternative("t2v"), clip, alternative("i2v")]
