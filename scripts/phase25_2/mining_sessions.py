"""Read-only, bounded journal checks for the unallocated board in each Pro run."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shlex
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.live_qualification import HOSTS, run, ssh_base

PROBE = r"""
import hashlib, json, re, subprocess, sys
from pathlib import Path

start, end = map(float, sys.argv[1:])
gpus = json.loads(Path('/run/coresome/gpu-status.json').read_bytes())['gpus']
out = []
for gpu in gpus:
    uuid = gpu['uuid']
    if not re.fullmatch(r'GPU-[0-9a-fA-F-]{36}', uuid):
        raise ValueError('Check UUID format.')
    args = ['journalctl', '-u', 'coresome-miner@' + uuid + '.service', '--no-pager',
            '--since', '@' + str(int(start)-300), '--until', '@' + str(int(end)+90),
            '--output-fields=__REALTIME_TIMESTAMP,_SYSTEMD_INVOCATION_ID,MESSAGE', '-o', 'json']
    logs = subprocess.check_output(args, timeout=15)
    sessions = {}
    for line in logs.splitlines():
        obj = json.loads(line)
        key = obj.get('_SYSTEMD_INVOCATION_ID')
        msg = obj.get('MESSAGE', '')
        if not key or not isinstance(msg, str):
            continue
        t = int(obj['__REALTIME_TIMESTAMP']) / 1e6
        s = sessions.setdefault(key, [[], 0])
        if 'event=large.progress' in msg or 'event=device.table' in msg:
            s[0].append(t)
        if start <= t <= end and 'event=submit.ack' in msg and 'accepted=true' in msg:
            s[1] += 1
    for progress, shares in sessions.values():
        if progress and min(progress) < start < end < max(progress):
            inner = [v for v in progress if start <= v <= end]
            out.append(dict(board=hashlib.sha256(uuid.encode()).hexdigest()[:12],
                first_progress=min(progress), last_progress=max(progress),
                in_interval_readings=len(inner), in_interval_accepted=shares,
                maximum_gap_seconds=max((b-a for a,b in zip(progress,progress[1:])),default=0)))
print(json.dumps(dict(boards=len(gpus), continuous=out)))
"""


def inspect(trial):
    count = trial['count']
    rig = {4: 'rig2', 5: 'rig3'}[count]
    ready = [i for i in trial['storage_and_compute'] if i['kind'] == 'COMPUTE_RUNNING']
    interval = max(ready, key=lambda x: x['seconds'])
    start, end = float(interval['start']), float(interval['stop'])
    if len(ready) != 2 or not (600 < end - start < 1800):
        raise ValueError('Expected the main Pro generation interval.')
    cmd = ['sudo', '-n', 'python3', '-I', '-', str(start), str(end)]
    if rig != 'rig2':
        cmd = ssh_base(Path.home()/'.ssh/pcg-rig-audit-ed25519', *HOSTS[rig])+[shlex.join(cmd)]
    result = json.loads(run(cmd, input_text=PROBE, timeout=70))
    return dict(host=rig, trial=trial['trial'], reserved=count, start=start, end=end, **result)


if __name__ == '__main__':
    rows = json.loads((ROOT/'docs/evidence/phase25-2/production-browser.json').read_bytes())
    pro = [row for row in rows if row['count'] in (4, 5)]
    if sorted(row['count'] for row in pro) != [4, 5]:
        raise ValueError('Expected both qualified Pro runs.')
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(inspect, pro))
    print(json.dumps(results, indent=2))
    for result in results:
        if result['boards'] != result['reserved'] + 1 or len(result['continuous']) != 1:
            raise RuntimeError('Check unallocated board activity.')
        board = result['continuous'][0]
        if not board['in_interval_accepted'] or board['maximum_gap_seconds'] > 60:
            raise RuntimeError('Review progress and accepted shares.')
