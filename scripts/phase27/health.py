"""Read-only, pseudonymous scheduler and miner reconciliation for Studio trials."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from scripts.phase25_3.eligibility import ControlBridge, request_ok, reason


def read(node, command):
    args = (["bash","-c"] if node=="rig2" else ["ssh","-oBatchMode=yes","-oStrictHostKeyChecking=yes",
                                               "coresome-"+node])
    return subprocess.check_output(args+[command],text=True,timeout=25).strip().splitlines()


def alias(value):
    return hashlib.sha256(value.encode()).hexdigest()[:16]


def snapshot():
    bridge = ControlBridge(Path.home()/".ssh/pcg-hostinger-edge-ed25519","100.119.169.43")
    try:
        data = request_ok(bridge,"GET","/api/v1/overview")[1]
    finally:
        bridge.close()
    hosts = {h["host_id"]:h for h in data["hosts"]}
    if set(hosts) != {"rig1","rig2","rig3","rig4"}:
        raise ValueError("Check fleet inventory")
    records = {}
    for node,host in sorted(hosts.items()):
        boards = {g["uuid"]:g for g in data["gpus"] if g["host_id"]==node}
        rows = read(node,"nvidia-smi --query-gpu=uuid,name,power.limit,power.draw,temperature.gpu,"
                         "pcie.link.gen.current,pcie.link.width.current --format=csv,noheader,nounits")
        active = read(node,"sudo -n docker ps --filter name=coresome-pearl- --no-trunc "
                           '''--format '{{.ID}} {{.Label "coresome.gpu.uuid"}}' ''')
        miners = {line.split()[1]:alias(line.split()[0]) for line in active}
        if len(active)!=len(miners) or not set(miners)<=set(boards) or {r.split(",")[0] for r in rows}!=set(boards):
            raise ValueError("Review miner membership")
        for raw in rows:
            key,model,limit,draw,temp,gen,width=raw.split(", ")
            gpu=boards[key]
            if model!=gpu["model"]:
                raise ValueError("Device identity changed")
            records[alias(key)] = dict(host=node,gpu=model,miner=miners.get(key),watts=draw,limit=limit,
                temperature=temp,pcie=[gen,width],claimed=bool(gpu.get("instance_id")),
                orphan=bool(gpu.get("orphaned_local_claim")),eligible=not reason(host,gpu),
                shares=gpu.get("accepted_shares"),hashrate=gpu.get("hashrate_hs"),
                thermal=(gpu.get("thermal") or {}).get("status"))
    return dict(utc=datetime.now(timezone.utc).isoformat(), boards=records)


if __name__=="__main__":
    print(json.dumps(snapshot(),indent=2))
