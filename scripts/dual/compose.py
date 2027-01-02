"""Build only from the verified original opening and unchanged native model implementation."""

import hashlib
import json
from pathlib import Path

from scripts.phase29audit.cases import replace
from scripts.phase30.native import archived, controls, worker
from scripts.phase30.trial import ROOT
from scripts.phase30profile.launch import augment, q


def prepare(task):
    here = Path(__file__).parent
    original = here.parent / "phase30profile"
    task.limit = 10800
    task.mode = "guided"
    task.pins = dict([q.caps.WAN_CACHE])
    task.batches = []
    receipt = json.loads(archived(ROOT, "trial.json"))
    assert receipt["pins"] == task.pins and receipt["manifest"] == q.caps.WAN_IMAGE
    task.params = dict(controls(ROOT), boards=2, seeds=[31100, 72103])
    from scripts.phase30profile.challenger import pin_adapter
    pin_adapter(task)
    task.probe = replace(
        augment(archived(ROOT, "inputs/probe.py").decode()),
        "prepare(params,batches,report,artifact,check)",
        "prepare(params,batches,report,artifact,check,measure,deadline)",
    )
    task.digest = hashlib.sha256(task.probe.encode()).hexdigest()
    task.files = {
        name: archived(ROOT, "inputs/" + name)
        for name in ("traffic.py", "weights.py", "upstream.py", "cast0.png")
    }
    task.files["core.py"] = worker(archived(ROOT, "inputs/setup_case.py"))
    for name in ("precision.py", "meters.py", "adapter.py"):
        task.add(original / name)
    task.add(here.parent / "phase30/dense.py")
    for name in ("arena.py","resident.py","micro.py","partition.py","timeline.py","overlap_trace.py","distill.py"):
        task.add(here/name)
    task.add(here / "guidance.py")
    src = (original / "cat.py").read_text()
    i = src.index("    tower=core.Tower(")
    j = src.index("    clear()", src.index("    del tower", i))
    src = (
        src[:i]
        + """    from guidance import run as run_paired
    pending,stop=run_paired(core,params,emb,anchor,load,report,artifact,check,measure,deadline,start)
"""
        + src[j:]
    )
    src = replace(src, "    install(meter)", """    install(meter)
    import micro
    from arena import pressure,budget
    from pathlib import Path
    mb = memory(True)
    expected_prefix=24 if min(v["total"] for v in mb)>22*2**30 else 12
    budget(expected_prefix,int(Path("/sys/fs/cgroup/memory.max").read_text()),pressure())
    report["micro"]={}
    component_start=time.monotonic()
    report["phase"]="component preflight"
    micro.prepare({"heads":32}, [], report["micro"], artifact, check)
    report["component_s"]=time.monotonic()-component_start
    clear()
    """.rstrip())
    task.files["setup_case.py"] = src.encode()


def buffered(task):
    """Same signed inputs and equations, separate transport for the six DiT shards."""
    task.mode = "guided-buffer"
    task.add(Path(__file__).with_name("shard.py"))
    src = task.files["setup_case.py"].decode()
    src = replace(src, "    from guidance import run as run_paired",
                  "    from shard import load\n    from guidance import run as run_paired")
    task.files["setup_case.py"] = src.encode()
    source = task.files["weights.py"].decode()
    source = replace(source, "def receive(model, check):",
                     "from contextlib import nullcontext\n\ndef receive(model, check, sink=None):")
    source = replace(source, 'with open(name+".partial", "xb") as out:',
                     'with (open(name+".partial", "xb") if sink is None else nullcontext(sink)) as out:')
    source = replace(source, '        Path(name+".partial").rename(name)',
                     '        if sink is None:\n            Path(name+".partial").rename(name)')
    task.files["weights.py"] = source.encode()
