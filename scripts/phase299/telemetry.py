"""Read-only, exact-UUID thermal reporting with no raw journal or container data in output."""
import argparse
import ctypes as ct
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import time

ALIAS="a1b3d11aacd7eb7b"
FIELDS=("role","core","margin","fan","min_fan_rpm","draw","minimum","requested","enforced",
        "memory","hotspot","sw_us","hw_us","brake_us","blocked","isolate","status","trend","core_stop")


def alias(uid):
    return hashlib.sha256(uid.encode()).hexdigest()[:16]


def stamp(t):
    return datetime.fromtimestamp(t,timezone.utc).isoformat(timespec="milliseconds")


def journal(unit, start, end):
    return [json.loads(v) for v in subprocess.check_output(
        ["journalctl","-u",unit,"--since",start,"--until",end,"-o","json","--no-pager",
         "--output-fields=__REALTIME_TIMESTAMP,MESSAGE,_PID"],timeout=30,text=True).splitlines()]


def readings(lines):
    rows,proofs,changes=[],[],[]
    for entry in lines:
        msg=entry.get("MESSAGE","")
        if not isinstance(msg,str):
            continue
        t=stamp(int(entry["__REALTIME_TIMESTAMP"])/1e6)
        if "event=submit.ack" in msg and (m:=re.search(r'\baccepted=(true|false)\b',msg)):
            proofs.append(dict(utc=t,accepted=m[1]=="true"))
        if entry.get("_PID")=="1" and msg.startswith(("Started ","Stopped ")):
            changes.append(dict(utc=t,action=msg.split()[0]))
        if "RTX 5080" not in msg or "|" not in msg:
            continue
        parts=[s.strip() for s in msg.split("|")]
        if len(parts)<12:
            continue
        form=re.fullmatch(r'([\d.]+)T\s+\d+/\d+/\d+\s+(\d+)/(\d+)\(\d+\)\s+(\d+)C\s+(\d+)/(\d+)W\s+(\d+)%'," ".join(parts[5:11]))
        if form:
            rows.append(dict(utc=t,**dict(zip(("ths","session_accepted","session_rejected","core","draw","limit","fan_percent"),
                                         map(float,form.groups())))))
    return dict(records=rows,submissions=proofs,transitions=changes)


def evidence(host,uid):
    start,end="2026-12-31 11:35:00 UTC","2026-12-31 12:48:00 UTC"
    report=readings(journal("coresome-miner@"+uid+".service",start,end))
    events=[]
    for line in journal("coresome-thermal.service",start,end):
        msg=line["MESSAGE"]
        if not isinstance(msg,str) or uid not in msg or "{" not in msg:
            continue
        event=json.loads(msg[msg.index("{"):])
        events.append(dict(utc=stamp(event["at"]),**{k:event.get(k) for k in ("kind","reason","role","core","margin","draw","cap","xid")}))
    data=host.snapshot()[uid]
    report.update(alias=alias(uid),bus=data["bus"],events=events,observed=stamp(time.time()),
                  role=data["role"],nominal=data["baseline"],driver_minimum=data["minimum"],
                  limits=data["limits"],independent_stop=data["core_stop"])
    return report


def channels(lib,dev):
    class Speed(ct.Structure):
        _fields_=[("version",ct.c_uint),("channel",ct.c_uint),("rpm",ct.c_uint)]
    count=ct.c_uint()
    if lib.nvmlDeviceGetNumFans(dev,ct.byref(count)) or not 1<=count.value<=16:
        raise RuntimeError("No verifiable fan count")
    result=[]
    for i in range(count.value):
        speed=Speed(ct.sizeof(Speed)|(1<<24),i,0)
        rc=lib.nvmlDeviceGetFanSpeedRPM(dev,ct.byref(speed))
        row=dict(rpm=speed.rpm if not rc else None)
        for key,name in (("target","nvmlDeviceGetTargetFanSpeed"),("policy","nvmlDeviceGetFanControlPolicy_v2"),
                         ("duty","nvmlDeviceGetFanSpeed_v2")):
            out=ct.c_uint()
            row[key]=None if getattr(lib,name)(dev,i,ct.byref(out)) else out.value
        result.append(row)
    return result


def trace(host, uid, seconds):
    lib=ct.CDLL("libnvidia-ml.so.1")
    dev=ct.c_void_p()
    if lib.nvmlInit_v2() or lib.nvmlDeviceGetHandleByUUID(uid.encode(),ct.byref(dev)):
        raise RuntimeError("Could not verify NVML device")
    first=time.monotonic()
    try:
        for i in range(seconds+1):
            time.sleep(max(0,first+i-time.monotonic()))
            row=host.snapshot().get(uid)
            if not row or row.get("bus","").lower()[-7:]!="81:00.0":
                raise ValueError("Missing or stale target")
            sensors=dict(sample_at=row["sample_at"],**{k:row.get(k) for k in FIELDS})
            instant={}
            for key,fn in (("core","nvmlDeviceGetTemperature"),("milliwatts","nvmlDeviceGetPowerUsage"),
                           ("enforced_mw","nvmlDeviceGetEnforcedPowerLimit")):
                out=ct.c_uint()
                args=[dev,0] if key=="core" else [dev]
                instant[key]=None if getattr(lib,fn)(*args,ct.byref(out)) else out.value
            print(json.dumps(dict(utc=stamp(time.time()),alias=ALIAS,fans=channels(lib,dev),
                                  instant=instant,host=sensors)),flush=True)
    finally:
        lib.nvmlShutdown()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=("incident","fans","fleet","recovery"))
    parser.add_argument("--seconds",type=int,default=120)
    args=parser.parse_args()
    if not 0<=args.seconds<=14400:
        parser.error("Use a bounded diagnostic period")
    sys.path.insert(0,str(Path("/opt/coresome/current").resolve(strict=True)))
    from coresome import thermal_host as host
    if args.mode=="fleet":
        previous=None
        for _ in range(args.seconds//5+1):
            rows=host.snapshot()
            at=max((x["sample_at"] for x in rows.values()),default=None)
            if at is None or at!=previous:
                print(json.dumps(dict(utc=stamp(time.time()),at=at,fields=FIELDS,
                     boards={alias(uid):[row.get(k) for k in FIELDS] for uid,row in rows.items()})),flush=True)
            previous=at
            time.sleep(5)
        return
    uid,= [key for key in host.snapshot() if alias(key)==ALIAS]
    if args.mode=="incident":
        print(json.dumps(evidence(host,uid),indent=2))
    elif args.mode=="recovery":
        print(json.dumps(readings(journal("coresome-miner@"+uid+".service",
                                          "2026-12-31 14:01:02 UTC","now"))))
    else:
        trace(host,uid,args.seconds)


if __name__=="__main__":
    main()
