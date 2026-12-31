"""Restrict one witnessed Rig 2 board at a time during the idle transition only."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import tempfile

TARGET="ec074a8c3c5a9c66"
IDLE_W=190
FIELD="idle_power_limit_w_by_uuid"


def identity(profile):
    return {"original":(TARGET,"82:00.0"),"return-1":("95cc03f1ddc913c9","c1:00.0"),
            "return-2":("74d03a90e62a3ae9","01:00.0")}[profile]


def config_delta(raw,uid,*,undo=False,profile="original"):
    if hashlib.sha256(uid.encode()).hexdigest()[:16]!=identity(profile)[0]:
        raise ValueError("Check board")
    config=json.loads(raw)
    if config["host_id"]!="rig2":
        raise ValueError("Wrong host")
    values=config.setdefault(FIELD,{})
    if undo:
        if values.get(uid)!=IDLE_W:
            raise ValueError("Override changed")
        del values[uid]
        if not values:
            del config[FIELD]
    else:
        if uid in values:
            raise ValueError("Override already present")
        values[uid]=IDLE_W
    return (json.dumps(config,indent=2)+"\n").encode()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply",action="store_true")
    parser.add_argument("--undo",action="store_true")
    parser.add_argument("--profile",choices=("original","return-1","return-2"),default="original")
    args=parser.parse_args()
    alias,bus=identity(args.profile)
    if not __debug__ or os.geteuid()!=0 or not sys.flags.isolated:
        raise ValueError("Use the isolated root interpreter")
    sys.path.insert(0,str(Path("/opt/coresome/current").resolve(strict=True)))
    from coresome import thermal_host as h
    with h.lock():
        path=h.CONFIG
        st=path.lstat()
        assert path==Path("/etc/coresome-agent/config.json")==path.resolve()
        assert stat.S_ISREG(st.st_mode) and st.st_uid==st.st_gid==0 and stat.S_IMODE(st.st_mode)==0o600
        assert st.st_nlink==1 and not os.listxattr(path)
        assert path.parent.stat().st_uid==0 and stat.S_IMODE(path.parent.stat().st_mode)==0o700
        raw=path.read_bytes()
        cfg=json.loads(raw)
        owners=h.ownership(cfg)
        before=h.snapshot()
        assert len(owners)==len(before)==5 and set(owners)==set(before)
        assert all(m["role"]=="mining" for m in owners.values())
        uid,=[k for k in before if hashlib.sha256(k.encode()).hexdigest()[:16]==alias]
        row=before[uid]
        assert row["model"]=="NVIDIA GeForce RTX 4090" and row["bus"].lower().endswith(":"+bus)
        assert row["minimum"]<=IDLE_W<row["baseline"] and row["role"]=="mining" and not row["isolate"]
        updated=config_delta(raw,uid,undo=args.undo,profile=args.profile)
        assert h.policy(json.loads(updated))==h.policy(cfg)
        delta={k for k in set(cfg)|set(json.loads(updated)) if cfg.get(k)!=json.loads(updated).get(k)}
        assert delta=={FIELD}
        if args.apply:
            suffix="" if args.profile=="original" else "-"+args.profile
            saved=path.with_name("config.json.before-299-"+("undo" if args.undo else "idle")+suffix)
            fd=os.open(saved,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
            with os.fdopen(fd,"wb") as copy:
                copy.write(raw)
                copy.flush()
                os.fsync(copy.fileno())
            assert saved.read_bytes()==raw
            with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as out:
                out.write(updated)
                out.flush()
                os.fsync(out.fileno())
            assert path.read_bytes()==raw and h.ownership(cfg)==owners
            os.replace(out.name,path)
            assert path.read_bytes()==updated
            parent=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
            try:
                os.fsync(parent)
            finally:
                os.close(parent)
        print(json.dumps(dict(alias=alias,idle_w=None if args.undo else IDLE_W,
            unchanged_workload_profiles=5,miner_count=len(owners),applied=args.apply,
            prior_requested=row["requested"],prior_core=row["core"],prior_margin=row["margin"])))


if __name__=="__main__":
    main()
