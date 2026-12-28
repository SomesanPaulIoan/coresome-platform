"""Read-only, per-UUID thermal service and power audit. Output uses stable redacted aliases."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import shlex
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.live_qualification import HOSTS, run, ssh_base

PROBE = """
import sys,os,time,json,subprocess,hashlib
from pathlib import Path
os.chdir("/opt/coresome/current")
sys.path.insert(0,os.getcwd())
from coresome import thermal_host as h
def cmd(*args):
    return subprocess.check_output(args,text=True,timeout=12).strip()
def unit(name):
    fields='ActiveState,UnitFileState,Result,NRestarts,MemoryCurrent,CPUUsageNSec,ActiveEnterTimestampMonotonic'
    return dict(row.split('=',1) for row in cmd('systemctl','show',name,'-p',fields).splitlines())
cfg=json.loads(h.CONFIG.read_bytes())
policies=h.policy(cfg)
owners=h.ownership(cfg)
boards=h.snapshot()
raw=h.query()
if not set(raw)==set(boards)==set(policies):
    raise RuntimeError("Inventory mismatch or stale controller")
data={}
for uid,r in boards.items():
    u=hashlib.sha256(uid.encode()).hexdigest()[:12]
    if (r['role']!=owners.get(uid,{'role':'idle'})['role'] or raw[uid]['requested']!=r.get('requested')
            or raw[uid]['enforced']!=r.get('enforced') or r['requested']>min(320,r['baseline'],r['maximum'])
            or r['enforced']>r['cap']):
        raise RuntimeError("Workload or thermal profile changed, verify again")
    data[u]=dict(r,profiles=policies[uid])
svc=unit("coresome-thermal.service")
watch=unit("coresome-thermal-guard.timer")
age=time.monotonic()-int(svc["ActiveEnterTimestampMonotonic"])/1e6
if (svc["ActiveState"]!=watch["ActiveState"] or watch["ActiveState"]!="active"
    or svc["UnitFileState"]!="enabled" or watch["UnitFileState"]!="enabled" or age<=0):
    raise RuntimeError("Controller or guard inactive")
print(json.dumps(dict(boards=data,epoch=time.time(),unit=svc,timer=watch,
    watchdog_result=unit("coresome-thermal-guard.service")['Result'],
    avg_cpu_pct_of_one_core=round(int(svc["CPUUsageNSec"])/1e7/age,3),uptime_s=round(age,2))))
"""


def audit(rig):
    cmd = ["sudo", "-n", "python3", "-IB", "-"]
    if rig != "rig2":
        cmd = ssh_base(Path.home() / ".ssh/pcg-rig-audit-ed25519", *HOSTS[rig]) + [shlex.join(cmd)]
    return rig, json.loads(run(cmd, input_text=PROBE, timeout=30))


if __name__ == "__main__":
    with ThreadPoolExecutor(4) as pool:
        report = dict(pool.map(audit, HOSTS))
    print(json.dumps(report, indent=2))
