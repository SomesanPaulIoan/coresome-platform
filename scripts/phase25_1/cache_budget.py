"""One-host, bounded cache ceiling change for the new protected I2V and music weights.
Run as root only after a fresh offsite restore test. Consumed space remains scheduler-accounted.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import stat
import time
from tempfile import NamedTemporaryFile

CONFIG=Path('/etc/coresome-agent/config.json')
SAVED=CONFIG.with_name('config.before-studio-cache-251')
GIB=1024**3


def resize(restore):
    if os.geteuid()!=0 or CONFIG.is_symlink() or CONFIG.stat().st_uid or stat.S_IMODE(CONFIG.stat().st_mode)!=0o600:
        raise RuntimeError('Unexpected agent configuration.')
    initial=CONFIG.read_bytes()
    config=json.loads(initial)
    if config.get('host_id')!='rig2' or config.get('model_cache_dir','/var/lib/coresome-model-cache')!='/var/lib/coresome-model-cache':
        raise RuntimeError('Wrong cache host.')
    root=Path('/var/lib/coresome-model-cache')
    if root.is_symlink() or (root/'.staging').is_dir() and any(p.stat().st_mtime > time.time()-3600 for p in (root/'.staging').rglob("*")):
        raise RuntimeError('Check pending cache work before changing the ceiling.')
    if restore:
        if SAVED.is_symlink() or SAVED.stat().st_uid or stat.S_IMODE(SAVED.stat().st_mode)!=0o600:
            raise RuntimeError('Invalid rollback file.')
        source=SAVED.read_bytes()
        if {**json.loads(source),'model_cache_budget_gib':232}!=config:
            raise RuntimeError('The host configuration changed. Keep the more recent changes.')
        used=sum(p.lstat().st_size for p in root.rglob('*') if p.is_file())
        if used>200*GIB:
            raise RuntimeError('First drain the additional approved caches through the scheduler.')
    else:
        if config.get('model_cache_budget_gib',200)!=200 or shutil.disk_usage(root).free<600*GIB:
            raise RuntimeError('Unexpected cache policy or free space.')
        if SAVED.exists():
            if SAVED.is_symlink() or SAVED.read_bytes()!=initial:
                raise RuntimeError('Conflicting backup.')
        else:
            os.link(CONFIG,SAVED)
        config['model_cache_budget_gib']=232
        source=(json.dumps(config,indent=2)+'\n').encode()
    with NamedTemporaryFile(dir=CONFIG.parent) as temp:
        temp.write(source)
        temp.flush()
        os.fsync(temp.fileno())
        target=CONFIG.with_name('config.next-studio-cache-251')
        if CONFIG.read_bytes()!=initial:
            raise RuntimeError('The source configuration changed.')
        os.link(temp.name,target)
        os.replace(target,CONFIG)
        fd=os.open(CONFIG.parent,os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    if CONFIG.read_bytes()!=source:
        raise RuntimeError('Configuration verification failed.')
    print('Host cache ceiling staged for next agent launch:',200 if restore else 232)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--apply',action='store_true')
    mode.add_argument('--restore',action='store_true')
    resize(parser.parse_args().restore)
