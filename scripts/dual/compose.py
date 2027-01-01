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
    task.limit = 8300
    task.mode = "guided"
    task.pins = dict([q.caps.WAN_CACHE])
    task.batches = []
    receipt = json.loads(archived(ROOT, "trial.json"))
    assert receipt["pins"] == task.pins and receipt["manifest"] == q.caps.WAN_IMAGE
    task.params = dict(controls(ROOT), boards=2, seeds=[31100, 72103])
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
    for name in ("precision.py", "meters.py"):
        task.add(original / name)
    task.add(here.parent / "phase30/dense.py")
    task.add(here / "resident.py")
    task.add(here / "guidance.py")
    src = (original / "cat.py").read_text()
    i = src.index("    tower=core.Tower(")
    j = src.index("    clear()", src.index("    del tower", i))
    src = (
        src[:i]
        + """    from guidance import run as run_paired
    pending,stop=run_paired(core,params,emb,anchor,load,report,artifact,check,measure,deadline)
"""
        + src[j:]
    )
    task.files["setup_case.py"] = src.encode()
