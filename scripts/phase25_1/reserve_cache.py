"""Submit one reviewed, capacity-accounted cache import. Never grant a runtime or change a price."""
import argparse
import json
from pathlib import Path
import shlex
import subprocess
import sys
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from scripts.phase21_2.reserve_candidate import INSTALL, CONTROLLER, ControlBridge, request_ok, ssh_base, HOSTS
from coresome.model_cache import validate_manifest

TARGETS = {"birefnet-lite": ("rig1", "rig2", "rig3", "rig4"),
           "flux2-klein-base-4b": ("rig2", "rig3", "rig4"),
           "z-image-turbo-bf16": ("rig2", "rig3", "rig4"),
           "wan2.2-ti2v-5b":("rig1","rig3"),"wan2.2-i2v-a14b-fp8":("rig2",),
           "ace-step-1.5-turbo":("rig1","rig2","rig3")}


def upstream(manifest):
    key = manifest["model_id"]
    revision = manifest["revision"]
    url = f"https://huggingface.co/api/models/{key}/revision/{revision}?blobs=true"
    with urllib.request.urlopen(url,timeout=40) as response:
        info = json.load(response)
    if info["sha"] != revision or info.get("gated") or info.get("private"):
        raise ValueError("Unexpected upstream access or revision.")
    rows={x["rfilename"]:x for x in info["siblings"]}
    for entry in manifest["files"]:
        item=rows[entry["remote"]]
        if (item["size"] != entry["size_bytes"] or item["lfs"]["sha256"] != entry["sha256"]
                or not entry["remote"].endswith(".safetensors")):
            raise ValueError("Upstream LFS identity changed.")


def submit(rig, cache_id, *, sync=False):
    if rig not in TARGETS[cache_id]:
        raise ValueError("Unreviewed cache target.")
    collection = "cache" if cache_id == "wan2.2-ti2v-5b" else "candidates"
    raw=(ROOT/"models"/collection/(cache_id+".json")).read_bytes()
    m=json.loads(raw)
    upstream(m)
    vps=Path.home()/".ssh/pcg-hostinger-edge-ed25519"
    bridge=ControlBridge(vps,CONTROLLER)
    try:
        live=request_ok(bridge,"GET","/api/v1/overview")[1]
        host=next(x for x in live["hosts"] if x["host_id"]==rig)
        cache, storage=host["model_cache"],host["storage"]
        validate_manifest(m,budget_bytes=cache["budget_bytes"])
        if any(x["state"]=="ready" and x["cache_id"]==cache_id and x["revision"]==m["revision"] for x in cache["entries"]):
            return "ready"
        if (not host["scheduling_enabled"] or host["status"]!="ONLINE" or storage["cache_outstanding_bytes"]
                or any(x["host_id"]==rig and x["status"] not in ("TERMINATED","FAILED") for x in live["instances"])
                or min(cache["free_bytes"], storage["remaining_uncommitted_bytes"],
                       storage["physical_available_bytes"]-storage["mandatory_reserve_bytes"])<=m["total_bytes"]):
            raise RuntimeError("Host is busy or lacks uncommitted protected cache space.")
        if not sync:
            return "verified"
        def install(command,role):
            run=["python3","-c",INSTALL,role,cache_id,m["revision"]]
            if role=="agent":
                run=["sudo","-n",*run]
            result=subprocess.run(command+[shlex.join(run)] if command else run, input=raw,
                                  capture_output=True, timeout=40)
            if result.returncode:
                raise RuntimeError("Manifest or backup verification failed for "+role)
            return result.stdout.decode().strip()
        token=install(ssh_base(vps,"root",CONTROLLER),"controller")
        if collection!="cache":
            install([] if rig=="rig2" else ssh_base(Path.home()/".ssh/pcg-rig-audit-ed25519",*HOSTS[rig]),"agent")
        scoped=ControlBridge(vps,CONTROLLER,token_file=token)
        try:
            request_ok(scoped,"POST",f"/api/v1/model-cache/hosts/{rig}/sync",body={"cache_ids":[cache_id]})
        finally:
            scoped.close()
        return "submitted"
    finally:
        bridge.close()


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rig",choices=HOSTS)
    parser.add_argument("cache_id",choices=TARGETS)
    parser.add_argument("--sync",action="store_true")
    args=parser.parse_args()
    print(submit(args.rig,args.cache_id,sync=args.sync))
