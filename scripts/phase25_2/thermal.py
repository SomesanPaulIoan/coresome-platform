"""Read-only board samples. Never store raw device IDs or rely on index across boots."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import shlex
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from tools.live_qualification import HOSTS, run, ssh_base

PROBE="""
import csv, hashlib, json, subprocess, time
columns = ['uuid','index','name','temperature.gpu','temperature.gpu.tlimit','fan.speed','power.draw','power.limit']
for key in ('hw_thermal_slowdown','sw_thermal_slowdown','hw_power_brake_slowdown'):
    columns.extend(['clocks_event_reasons.'+key,'clocks_event_reasons_counters.'+key])
out = subprocess.check_output(['nvidia-smi','--query-gpu='+','.join(columns),'--format=csv,noheader,nounits'],
                              text=True, timeout=15)
rows=[]
def value(s):
    if s in ('Active','Not Active'):
        return s=='Active'
    return float(s) if s not in ('[N/A]','N/A','[Not Supported]') else None
for row in csv.reader(out.splitlines(), skipinitialspace=True):
    uid,index,name,*sensors=row
    rows.append(dict(board=hashlib.sha256(uid.encode()).hexdigest()[:12],index=int(index),
                     gpu=name.removeprefix('NVIDIA GeForce '),**dict(zip(columns[3:],map(value,sensors),strict=True))))
print(json.dumps(dict(epoch=time.time(),boot=hashlib.sha256(open('/proc/sys/kernel/random/boot_id','rb').read()).hexdigest()[:12],
                      boards=rows)))
"""


def snapshot(rig):
    cmd=["python3","-I","-"]
    if rig!="rig2":
        cmd=ssh_base(Path.home()/".ssh/pcg-rig-audit-ed25519",*HOSTS[rig])+[shlex.join(cmd)]
    return rig,json.loads(run(cmd,input_text=PROBE,timeout=40))


if __name__=="__main__":
    with ThreadPoolExecutor(4) as pool:
        result=dict(pool.map(snapshot,HOSTS))
    if len({b["board"] for v in result.values() for b in v["boards"]}) != 20:
        raise RuntimeError("Review fleet membership.")
    print(json.dumps(result,indent=2))
