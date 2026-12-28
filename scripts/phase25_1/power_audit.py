"""Read each host's administrator policy and correlate per-UUID live telemetry locally."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import shlex
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from tools.live_qualification import HOSTS, run, ssh_base

PROBE=(ROOT/"coresome/power_profiles.py").read_text()+'''
import hashlib,json,subprocess
from datetime import datetime,timezone
config=json.loads(Path("/etc/coresome-agent/config.json").read_text())
profiles=policy(config)
cmd=["nvidia-smi","--query-gpu=uuid,name,power.limit,power.default_limit,power.draw,temperature.gpu,power.min_limit,power.max_limit","--format=csv,noheader,nounits"]
boards={}
for row in csv.reader(subprocess.check_output(cmd,text=True,timeout=10).splitlines(),skipinitialspace=True):
    uid,name,*values=row
    current,default,draw,temp,minimum,maximum=map(float,values)
    assert uid not in boards and minimum<=profiles[uid]["ai"]<=profiles[uid]["mining"]<=maximum
    boards[uid]=dict(board=hashlib.sha256(uid.encode()).hexdigest()[:12],gpu=name.removeprefix('NVIDIA GeForce '),
        current_w=current,default_w=default,draw_w=draw,temperature_c=temp,
        mining_w=profiles[uid]["mining"],rental_w=profiles[uid]["ai"],rental_override=uid in config.get("ai_power_limit_w_by_uuid",{}))
assert boards.keys()==profiles.keys()
print(json.dumps(dict(utc=datetime.now(timezone.utc).isoformat(),
    agent_policy_installed=Path("/opt/coresome/current/coresome/power_profiles.py").is_file(),
    boards=sorted(boards.values(),key=lambda x:x["board"]))))
'''

def audit(rig):
    cmd=["sudo","-n","python3","-I","-"]
    if rig!="rig2":
        cmd=ssh_base(Path.home()/".ssh/pcg-rig-audit-ed25519",*HOSTS[rig])+[shlex.join(cmd)]
    return rig,json.loads(run(cmd,input_text=PROBE,timeout=45))

if __name__=="__main__":
    with ThreadPoolExecutor(4) as pool:
        print(json.dumps(dict(pool.map(audit,HOSTS)),indent=2))
