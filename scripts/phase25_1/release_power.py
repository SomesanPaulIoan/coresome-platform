"""Install only the power checks over an exact, idle, measured host baseline."""
import argparse
import json
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from scripts.phase22_3.release_agent import rollout,wan,package,exact_replace
from scripts.phase25_1.power_audit import audit
from tools.live_qualification import HOSTS,ssh_base,ControlBridge
BASE='fac52679a9fc93a9278cdc10e930fb2a5cc5149e'
RECORDS={'rig1':'roll-rig1','rig2':'roll-rig2','rig3':'source-canvas','rig4':'history-release'}


def prepare(directory, rig, remote, commit):
    evidence=json.loads((ROOT/'docs/evidence/phase24-3/paid'/(RECORDS[rig]+'.json')).read_bytes())
    release=evidence['release']
    version='0.4.53-power-'+rig
    rollout.verify_remote(remote,release,{})
    fetch=['sudo','-n','tar','-cf','-','-C','/opt/coresome/releases/'+release,'coresome','agent-entrypoint.py']
    data=subprocess.check_output(remote+[shlex.join(fetch)] if remote else fetch,timeout=45)
    source=directory/'source'
    source.mkdir(mode=0o700)
    subprocess.run(['tar','-xf','-','-C',str(source)],input=data,check=True)
    (source/'packaging').mkdir()
    (source/'agent-entrypoint.py').rename(source/'packaging/agent-entrypoint.py')
    if wan.digest(package(source,directory,release))!=evidence['archive_sha256']:
        raise RuntimeError('Installed archive differs from the verified release.')
    files=['coresome/__init__.py','coresome/agent.py','coresome/workloads.py']
    before={n:wan.digest(source/n) for n in files}
    patch=subprocess.check_output(['git','diff','--no-ext-diff',BASE,commit,'--',*files[1:]],cwd=ROOT)
    if not patch or b'PowerProfiles' not in patch:
        raise RuntimeError('Missing policy changes.')
    subprocess.run(['git','apply','--check','-'],cwd=source,input=patch,check=True)
    subprocess.run(['git','apply','-'],cwd=source,input=patch,check=True)
    exact_replace(source/files[0],release,version)
    files.append('coresome/power_profiles.py')
    with (source/files[-1]).open('xb') as f:
        f.write(rollout.git_file(commit,files[-1]))
    for name in files:
        compile((source/name).read_bytes(),name,'exec')
    subprocess.run([sys.executable,'-B','-c','from coresome import agent, power_profiles, workloads'],
                   cwd=source,check=True)
    return package(source,directory,version),release,version,before,{n:wan.digest(source/n) for n in files}


def execute(rig,commit,expected,prepare_fn=prepare,feature='host power profiles'):
    key=Path.home()/'.ssh/pcg-hostinger-edge-ed25519'
    auditor=Path.home()/'.ssh/pcg-rig-audit-ed25519'
    remote=[] if rig=='rig2' else ssh_base(auditor,*HOSTS[rig])
    with tempfile.TemporaryDirectory(prefix='coresome-profile-') as name:
        archive,previous,version,before,after=prepare_fn(Path(name),rig,remote,commit)
        record=dict(rig=rig,source=commit,release=version,baseline=previous,archive_sha256=wan.digest(archive),
                    changed_sha256=after,activated=False)
        if expected:
            if expected!=record['archive_sha256']:
                raise RuntimeError('The reviewed candidate changed.')
            controller=ssh_base(key,'root',wan.CONTROLLER)
            record['backup']=rollout.verify_agent_backup(controller)
            bridge=ControlBridge(key,wan.CONTROLLER)
            try:
                host,busy=rollout.status(bridge,rig)
                boards=audit(rig)[1]['boards']
                if (host['storage']['cache_outstanding_bytes'] or busy or
                        not all(row['current_w']==row['mining_w']==row['rental_w'] for row in boards)):
                    raise RuntimeError('Target host has pending work or a power deviation.')
                record.update(rollout.activate(bridge,remote,controller,auditor,archive,before,after,
                    rig=rig,baseline=previous,version=version,miner_count=len(boards),feature=feature))
                record['activated']=True
            finally:
                bridge.close()
        return record


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rig',choices=RECORDS)
    parser.add_argument('commit')
    parser.add_argument('--activate-reviewed-sha256')
    args=parser.parse_args()
    print(json.dumps(execute(args.rig,args.commit,args.activate_reviewed_sha256),indent=2))
