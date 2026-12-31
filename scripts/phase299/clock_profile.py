"""Install mining-only graphics caps under an already fenced, witnessed Rig 3 test.

Run on the host as root with the reviewed miner_clock.py on standard input.
No GPU writes. Adopt the already measured ranges on the running miners. Reload
unit definitions without restarting services. Never edit a generic template.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys

DEST = Path("/usr/local/lib/coresome/miner_clock_299.py")
CLOCK = "/usr/bin/python3 -IB " + str(DEST)
DROP = f"[Service]\nExecStartPre={CLOCK} start %i\nExecStopPost={CLOCK} stop %i\n".encode()


def create(path, data):
    path.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
    st = path.parent.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid or st.st_mode & 0o022:
        raise PermissionError("Untrusted installation directory")
    with path.open("xb") as f:
        f.write(data)
        f.flush()
        os.fchmod(f.fileno(),0o644)
        os.fsync(f.fileno())
    if path.read_bytes()!=data:
        raise IOError("Failed to verify installed file")


def service(unit, field):
    return subprocess.check_output(["systemctl","show","--property="+field,"--value",unit],
                                   text=True,timeout=6).strip()


def install(code, expected, apply):
    if not __debug__ or os.geteuid()!=0 or hashlib.sha256(code).hexdigest()!=expected:
        raise PermissionError("Check host privileges, source digest and assertions")
    sys.path.insert(0,str(Path("/opt/coresome/current").resolve(strict=True)))
    from coresome import thermal_host as h
    module = {"__name__":"clock_profile_preflight"}
    exec(compile(code, str(DEST), "exec"),module)
    config=json.loads(h.CONFIG.read_bytes())
    assert config["host_id"]=="rig3" and not json.loads(Path(config["state_file"]).read_bytes())["gpu_claims"]
    snapshot, owners = h.snapshot(), h.ownership(config)
    assert snapshot.keys()==owners.keys() and all(v["role"]=="mining" for v in owners.values())
    plan={}
    for uid,b in snapshot.items():
        key=hashlib.sha256(uid.encode()).hexdigest()[:16]
        if key not in module["CEILINGS"]:
            continue
        assert module["identify"](uid,config["host_id"])==key
        limit=module["CEILINGS"][key]
        module["permit"](b,owners[uid],"adopt",limit)
        assert not b["blocked"] and b["core"]<=75 and limit-75<=b["graphics_mhz"]<=limit
        assert h.allowed(uid) and b["min_fan_rpm"]>0
        assert not any(b[k] for k in ("hw","sw","brake"))
        assert not (module["RUNTIME"]/key).exists()
        unit="coresome-miner@"+uid+".service"
        assert service(unit,"ActiveState")=="active"
        assert "allow-miner" in service(unit,"ExecCondition")
        path=Path("/etc/systemd/system")/(unit+".d")/"55-coresome-mining-clock.conf"
        assert not path.exists()
        plan[key]=(uid,unit,path,service(unit,"InvocationID"))
    assert plan.keys()==module["CEILINGS"].keys() and not DEST.exists()
    if apply:
        create(DEST,code)
        for uid,unit,path,invocation in plan.values():
            create(path,DROP)
            subprocess.run(["/usr/bin/python3","-IB",str(DEST),"adopt",uid],
                           capture_output=True,check=True,timeout=10)
        subprocess.run(["systemctl","daemon-reload"],check=True,timeout=30)
        for key,(uid,unit,path,invocation) in plan.items():
            assert service(unit,"InvocationID")==invocation==(module["RUNTIME"]/key).read_text()
            assert service(unit,"ActiveState")=="active"
            for field in ("ExecStartPre","ExecStopPost"):
                assert str(DEST) in service(unit,field)
            assert "allow-miner" in service(unit,"ExecCondition")
        assert h.ownership(config)==owners
    return dict(applied=apply,sha256=expected,limits=module["CEILINGS"],miner_count=len(owners))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("digest")
    p.add_argument("--adopt-current",action="store_true")
    args=p.parse_args()
    print(json.dumps(install(sys.stdin.buffer.read(),args.digest,args.adopt_current),indent=2))
