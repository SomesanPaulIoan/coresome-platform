"""Private in-rental probe. Input is supplied by qualify.py, never by a customer."""
import base64
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

import av
import torch


def sample():
    out = subprocess.check_output(["nvidia-smi","--query-gpu=uuid,memory.used,utilization.gpu,temperature.gpu,"
                                   "power.draw,pcie.link.gen.current,pcie.link.width.current",
                                   "--format=csv,noheader,nounits"], text=True, timeout=6)
    values = {}
    for line in out.splitlines():
        uid, *rest = line.split(", ")
        values[uid] = list(map(float, rest))
    assert set(values) == set(expected) and max(x[2] for x in values.values()) < 82
    return [values[k] for k in expected]


def safety():
    try:
        while not stop.is_set():
            samples.append(sample())
            stop.wait(1)
    except Exception:
        trip.set()


def check():
    if time.monotonic() > deadline or trip.is_set():
        raise RuntimeError("Probe stopped by telemetry or time guard")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def measure(op):
    start = time.monotonic()
    index = len(samples)
    data = op()
    values = samples[index:] or [sample()]
    data.update(wall_s=round(time.monotonic()-start, 4), samples=len(values),
                peak_cgroup_bytes=int(Path("/sys/fs/cgroup/memory.peak").read_text()),
                boards=[dict(peak_mib=max(s[i][0] for s in values),
                             mean_driver_util=round(sum(s[i][1] for s in values)/len(values), 2),
                             peak_c=max(s[i][2] for s in values), peak_w=max(s[i][3] for s in values),
                             pcie_gen_width=values[-1][i][4:]) for i in range(len(expected))])
    check()
    return data


def transfer():
    # Synchronised 16 MiB copies. Cross-NUMA collectives and resets are never attempted.
    rows = []
    for i in range(len(expected)):
        with torch.cuda.device(i):
            x = torch.ones(4*1024**2, device="cuda")
            host = torch.empty_like(x, device="cpu", pin_memory=True)
            host.copy_(x)
            start = time.monotonic()
            for _ in range(8):
                host.copy_(x)
                x.copy_(host)
            torch.cuda.synchronize(i)
            rows.append(dict(roundtrip_ms=(time.monotonic()-start)*125, sm=torch.cuda.get_device_capability(i)))
    return rows



def artifact(name):
    raw=Path(name).read_bytes()
    assert len(raw)<104*1024**2 and name not in report["files"]
    report["artifacts"][name]=sha(raw)
    report["files"][name]=base64.b64encode(raw).decode()


def batch(jobs):
    from supervisor import group
    results=group(jobs,expected,check)
    for item in results:
        if "error" not in item:
            artifact(item["output"])
            item["sha256"]=report["artifacts"][item["output"]]
    return dict(shots=results)


assert __debug__ and torch.cuda.device_count()==len(expected)
deadline=time.monotonic()+limit
stop,trip=threading.Event(),threading.Event()
samples=[sample()]
threading.Thread(target=safety,daemon=True).start()
report=dict(exact_devices=True,files={},artifacts={},torch=torch.__version__,cuda=torch.version.cuda,batches=[])
import importlib.metadata
report["packages"]={}
for package in ("torch","transformers","diffusers","pillow","numpy","sentencepiece","av","safetensors","xformers","flash-attn","sageattention","triton","accelerate","einops","torchvision"):
    try:
        report["packages"][package]=importlib.metadata.version(package)
    except importlib.metadata.PackageNotFoundError:
        report["packages"][package]=None
torch.set_num_threads(2)
with tempfile.TemporaryDirectory(dir="/workspace") as work:
    os.chdir(work)
    sys.path.insert(0,work)
    for name,value in payload.items():
        Path(name).write_bytes(base64.b64decode(value,validate=True))
    del payload
    report["transfer"]=transfer()
    try:
        if Path("setup_case.py").is_file():
            from setup_case import prepare
            report["setup"]=measure(lambda:prepare(params,batches,report,artifact,check))
        for jobs in batches:
            check()
            report["batches"].append(measure(lambda:batch(jobs)))
    except Exception as e:
        import traceback
        report.update(fault=type(e).__name__,frames=[(Path(x.filename).name,x.lineno) for x in traceback.extract_tb(e.__traceback__)[-6:]])
    os.chdir("/workspace")
stop.set()
report.update(guard=trip.is_set(),time_remaining=deadline-time.monotonic())
print("CORESOME_QUALIFICATION_JSON="+json.dumps(report))
