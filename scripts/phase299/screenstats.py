"""Consolidate complete local playback passes, without counting replays as new films."""
import argparse
import json
from pathlib import Path
import re


def records(room):
    text=(room/"index.html").read_text()
    entries=json.JSONDecoder().raw_decode(text.split("const films=",1)[1])[0]
    if not entries or len(entries)!=len({v["title"] for v in entries}):
        raise ValueError("Check screening index")
    return entries


def summarize(room,folder):
    index=records(room)
    results={}
    sessions=[]
    for d in sorted(folder.glob("watch[0-9]*"),key=lambda p:p.stat().st_mtime):
        if not (re.fullmatch(r"watch[0-9]+",d.name) and (d/"phone.jpg").is_file() and (d/"screen.json").is_file()):
            continue
        rows=json.loads((d/"screen.json").read_bytes())
        sessions.append(dict(run=d.name,completed=len(rows)))
        for r in rows:
            if r["full"]:
                results[r["name"]]=r
    checks=[]
    missing=[]
    for item in index:
        name=item["title"]
        r=results.get(name)
        if (not r or r["count"]!=1+int(bool(item["second"])) or r["speed"]!=item["speed"]
                or abs(item["duration"]-r["seconds"])>.01 or r["fps"]!=item["fps"]):
            missing.append(name)
            continue
        if (r["status"] or len(r["decode"])!=r["count"] or abs(r["position"]-r["seconds"])>.01
                or any(n<=0 or drop<0 or drop>n for n,drop in r["decode"])):
            raise ValueError("Review failed playback of "+name)
        checks.append({k:r[k] for k in ("name","count","speed","seconds","fps","position","samples",
                                          "drift95ms","presented","display95ms","decode")})
    if missing:
        raise ValueError("Require completed playback for "+str(missing))
    displays=[x["display95ms"] for x in checks if x["display95ms"] is not None]
    return dict(method="Latest full desktop Chrome playback per distinct screening title, using a local offline room. "
                "Clocks, display callback timing and drops are playback diagnostics. No human acceptance is inferred.",
                runs=sessions,entries=len(checks),paired=sum(x["count"]==2 for x in checks),
                display_pairs=len(displays),max_pair_display_p95_ms=max(displays,default=None),
                max_pair_clock_p95_ms=max((x["drift95ms"] for x in checks),default=None),
                total_presentations=sum(n for x in checks for n,_ in x["decode"]),
                dropped=sum(d for x in checks for _,d in x["decode"]),
                entries_with_drop=sum(any(d for _,d in x["decode"]) for x in checks),
                seconds=round(sum(x["seconds"] for x in checks),3),checks=checks)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("room","folder","output"):
        p.add_argument(key,type=Path)
    a=p.parse_args()
    result=summarize(a.room,a.folder)
    a.output.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print({k:v for k,v in result.items() if k not in ("runs","checks","method")})
