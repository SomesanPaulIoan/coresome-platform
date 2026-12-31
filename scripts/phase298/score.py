"""Generate new, local instrumental stems with the previously approved ACE runtime."""
import os
from pathlib import Path
import subprocess
import json
import sys
import time


def prepare(params,batches,report,artifact,check):
    report["scores"]={}
    for name,prompt,seed,length,bpm in params["cues"]:
        check()
        start=time.monotonic()
        root=Path(name)
        root.mkdir()
        request=dict(prompt=prompt,seed=seed,seconds=length,bpm=bpm)
        proc=subprocess.run([sys.executable,"-B","creator_music.py",str(root)],input=json.dumps(request),text=True,
            env=dict(os.environ,OMP_NUM_THREADS="2",OPENBLAS_NUM_THREADS="1"),timeout=150,
            stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
        if proc.returncode:
            report["scores"][name]={"error":proc.returncode,"types":[s.split(":")[0] for s in proc.stderr.splitlines() if
                "Error:" in s and s.split(":")[0].isidentifier()][-2:]}
            continue
        report["scores"][name]=dict(request,**json.loads((root/"runtime.json").read_bytes()),wall_s=time.monotonic()-start)
        (root/"track.wav").rename(name+".wav")
        artifact(name+".wav")
    return dict(tracks=len(report["scores"]))
