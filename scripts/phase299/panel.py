"""Private, device-masked review sheets. Only two independently completed ballots can agree."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path


def sources(bench):
    entries={}
    for run,r in bench.items():
        if r["configuration"] not in (4,5):
            continue
        for file,t in r["takes"].items():
            if "error" in t:
                raise ValueError("Keep the failed attempt in the denominator before preparing a new panel")
            key=t["sha256"]
            if key in entries or Path(file).name!=file or not file.endswith(".mp4"):
                raise ValueError("Duplicate or invalid original")
            entries[key]=(run,file,t)
    if not entries:
        raise ValueError("Missing Pro study")
    return entries


def order(keys,seat):
    # A stable independent permutation lets each reviewer reopen their own notes.
    return sorted(keys,key=lambda k:hashlib.sha256((seat+k).encode()).digest())


def sheets(bench,root,out,page,items,files,add,digest):
    entries=sources(bench)
    views={}
    for key,(run,file,t) in entries.items():
        src=root/run/file
        if digest(src)!=key:
            raise ValueError("Changed original")
        start,end=t["delivery"]
        if end-start not in (120,240) or end>t["decoded"]:
            raise ValueError("Invalid source interval")
        add("Independent review",key,"Original take",src,t["prompt"])
        view=items.pop()
        if view["fps"]!=24 or abs(view["duration"]*24-t["decoded"])>.001:
            raise ValueError("Original clock mismatch")
        context=f"The first {start} pictures provide context. " if start else ""
        view.update(contentHash=key,note=context+t["prompt"],details=None,
                    chapters=[dict(at=i/24,title=title) for i,title in
                              [(start,"First new frame"),((start+end)//2,"Middle"),(end-1,"Last selected frame")]])
        views[key]=view
    for seat in "AB":
        rows=[dict(views[k],title=f"Take {i:02d}") for i,k in enumerate(order(entries,seat),1)]
        content=json.dumps(rows,ensure_ascii=False).replace("<","\\u003c")
        path=out/("Review-"+seat+".html")
        copy=page.replace("<body>",f'<body data-reviewer="{seat}">').replace("Private screening room",f"Reviewer {seat}")
        copy=copy.replace("Browse the collection","Assess movement, anatomy, geometry and continuity")
        copy=copy.replace("Verdict for this take","Your verdict")
        path.write_text(copy.replace("__FILMS__",content))
        files.add(path)


def tally(bench,left,right):
    entries=sources(bench)
    def validate(doc,seat):
        votes={}
        if doc.get("reviewer")!=seat or doc.get("phase")!="29.9" or not isinstance(doc.get("votes"),list):
            raise ValueError("Incorrect ballot")
        labels={k:f"Take {i:02d}" for i,k in enumerate(order(entries,seat),1)}
        for v in doc["votes"]:
            k=v["source"]
            if (k not in entries or k in votes or labels[k]!=v["title"] or v["comparison"] is not None
                    or v["verdict"] not in ("Unreviewed","Accept","Hold","Reject")):
                raise ValueError("Unmatched or duplicate vote")
            votes[k]=v["verdict"]
        return votes
    a,b=validate(left,"A"),validate(right,"B")
    summary={}
    for key,(run,file,t) in entries.items():
        pair=[votes.get(key,"Unreviewed") for votes in (a,b)]
        verdict="Unreviewed" if "Unreviewed" in pair else (pair[0] if pair[0]==pair[1] else "Hold")
        config=str(bench[run]["configuration"])
        stats=summary.setdefault(config,Counter())
        stats["attempts"]+=1
        stats[verdict]+=1
    return dict(counts=summary,release=False,
                limitation="Requires independent human review. Reviewers and viewing conditions cannot be authenticated offline.")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("bench","a","b"):
        p.add_argument(key,type=Path)
    args=p.parse_args()
    print(json.dumps(tally(*(json.loads(path.read_bytes()) for path in (args.bench,args.a,args.b))),indent=2))
