"""One isolated process group per GPU lane. Always drain and reap before returning."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time


def stop_group(processes, grace=2):
    for sig in (signal.SIGTERM,signal.SIGKILL):
        for proc in processes:
            try:
                os.killpg(proc.pid,sig)
            except ProcessLookupError:
                pass
        until=time.monotonic()+grace
        while any(p.poll() is None for p in processes) and time.monotonic()<until:
            time.sleep(.05)
    for proc in processes:
        proc.wait(timeout=5)


def group(jobs,devices,check):
    if len(jobs)>len(devices) or len(set(devices))!=len(devices):
        raise ValueError("Invalid worker placement")
    processes=[]
    try:
        for device,job in zip(devices,jobs):
            check()
            with open(job["output"]+".log","wb") as stream:
                proc=subprocess.Popen([sys.executable,"-B",job.get("worker","wan.py")],stdin=subprocess.PIPE,
                    stdout=subprocess.DEVNULL,stderr=stream,start_new_session=True,
                    env=dict(os.environ,CUDA_VISIBLE_DEVICES=device,OMP_NUM_THREADS="2",OPENBLAS_NUM_THREADS="1",
                             USE_HUB_KERNELS="NO",HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1"))
            processes.append(proc)
            with proc.stdin:
                proc.stdin.write(json.dumps(job).encode())
        while any(p.poll() is None for p in processes):
            check()
            time.sleep(.25)
        results=[]
        for proc,job in zip(processes,jobs):
            path=Path(job["output"])
            if proc.returncode:
                log=Path(str(path)+".log").read_text(errors="replace")[-4096:]
                types=[s.split(":")[0] for s in log.splitlines() if "Error:" in s and s.split(":")[0].isidentifier()]
                results.append(dict(job,error=types[-1:] or ["exit"+str(proc.returncode)],oom="out of memory" in log.lower()))
            else:
                results.append(dict(job,**json.loads(Path(str(path)+".json").read_bytes())))
        return results
    finally:
        stop_group(processes)
