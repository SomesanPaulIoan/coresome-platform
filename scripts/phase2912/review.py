"""Portable, private file:// screening. All local claims and assets must resolve before publication."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from html import escape
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import zipfile

import av
from scripts.phase2912.catalog import programme
from scripts.phase2912.quality import digest

HERE=Path(__file__).resolve().parent
DOCS=HERE.parents[1]/"docs"
FILES=("PHASE_29_12_REPORT.md","PHASE_29_12_RIGHTS.md","PHASE_29_10_PROTOCOL.md","PHASE_29_8_GATES.md",
       "PHASE_29_7_MODELS.md","PHASE_29_8_MODELS.md","PHASE_29_9_MODELS.md",
       "PHASE_28_MODELS.md","PHASE_25_AUDIO_GENERATION_QUALIFICATION.md")
VIDEO={".mp4",".wav",".png"}
ATTACHMENTS={"Chains","Edits","Guides","Maquette","Product","Panorama","PanoramaB","Browser","Retiming","finish","compare"}
DANGER=re.compile(r"-----BEGIN |[?&](?:token|secret|signature|key)=|/home/|/root/|authorization:|bearer |GPU-[0-9a-f]{8}-|ssh-ed25519 AAA|[A-Za-z0-9_]{20,}@[A-Za-z0-9_.-]+",re.I)


def jread(path):
    def invalid(value):
        raise ValueError(f"{path.name} has an invalid number")
    return json.loads(path.read_bytes(),parse_constant=invalid)


def check_name(name):
    if (not name or name.startswith("/") or not re.fullmatch(r"[a-zA-Z0-9_/.-]+",name)
            or any(t in (".","..","") for t in name.split("/"))):
        raise ValueError("Invalid archive entry")


def files(root,small):
    out={}
    def include(src,key=None):
        key=key or str(src.relative_to(root))
        check_name(key)
        if src.is_symlink() or not src.is_file() or src.stat().st_size==0 or key in out:
            raise ValueError("Invalid source "+key)
        if src.suffix==".json":
            jread(src)
        if src.suffix in (".json",".md") and DANGER.search(src.read_text()):
            raise ValueError(f"Check private content in {key}")
        out[key]=src
    for name in FILES:
        include(DOCS/name,"Evidence/"+name)
    for name in ("accounting.json","regression.json","creative.json","reconciliation.json","receipts.json"):
        if not small or name not in ("receipts.json","reconciliation.json"):
            include(DOCS/"evidence/phase2912"/name,"Evidence/"+name)
    for video in sorted(root.glob("*.mp4")):
        if small and not (root/"Small"/video.name).is_file():
            continue
        receipt=video.with_suffix(".json")
        if digest(video)!=jread(receipt)["sha256"]:
            raise ValueError("Master changed")
        include(receipt)
        if small:
            proxy=root/"Small"/video.name
            proof=proxy.with_suffix(".source.json")
            assert jread(proof)["source"]==digest(video) and jread(proof)["sha256"]==digest(proxy)
            include(proxy)
            include(proof)
        else:
            include(video)
    if small:
        return out
    for folder in sorted(root.glob("rig*")):
        if not (folder/"trial.json").is_file():
            continue
        record=jread(folder/"trial.json")
        for name,value in record.get("artifacts",{}).items():
            check_name(name)
            assert Path(name).name==name and digest(folder/name)==value and Path(name).suffix in VIDEO
            include(folder/name)
        for name in ("quality.json","cast.json"):
            if (folder/name).is_file():
                include(folder/name)
    for name in sorted(ATTACHMENTS):
        for file in sorted((root/name).rglob("*")):
            if file.is_file() and file.suffix in VIDEO|{".json"} and not any(
                    part.startswith("tmp") for part in file.relative_to(root).parts):
                include(file)
    for name in ("exit-4090","exit-5080","follow-5080"):
        include(root.parent/"phase299/HD"/(name+".mp4"),"History/"+name+".mp4")
    include(root.parent/"phase29/rig2-4/caribbean.mp4","History/island.mp4")
    for name in ("insert","remove","replace","tracking"):
        include(root.parent/"phase297/rig4-vace"/(name+".mp4"),"History/vace-"+name+".mp4")
    return out


def inspect(src,cache):
    sha=digest(src)
    jpg=cache/(sha+".jpg")
    measurement=cache/(sha+".json")
    if jpg.is_file() and measurement.is_file():
        value=jread(measurement)
        if digest(jpg)==value["poster_sha256"] and value["sha256"]==sha:
            return value
    with av.open(str(src)) as f:
        v,=f.streams.video
        v.codec_context.thread_count=2
        fps=v.average_rate
        assert v.frames and fps and v.codec_context.name=="h264" and v.duration
        pts=None
        for n,frame in enumerate(f.decode(video=0)):
            assert (frame.width,frame.height)==(v.width,v.height) and frame.pts is not None
            if pts is not None and frame.pts<=pts:
                raise ValueError("Non-monotone video "+src.name)
            pts=frame.pts
            if n==int(v.frames*.36):
                img=frame.to_image()
                img.thumbnail((900,540))
                img.save(jpg,"JPEG",quality=88)
        assert n+1==v.frames and jpg.is_file()
        value=dict(fps=float(fps),frames=n+1,seconds=float(v.duration*v.time_base),width=v.width,height=v.height,
                   sha256=sha,poster_sha256=digest(jpg),sound=bool(f.streams.audio))
    if value["sound"]:
        with av.open(str(src)) as f:
            a,=f.streams.audio
            assert sum(p.samples for p in f.decode(audio=0))>0
    measurement.write_text(json.dumps(value)+"\n")
    return value


def inspect_many(entries,cache):
    cache.mkdir(exist_ok=True)
    by_hash={}
    for path in entries:
        if path.suffix==".mp4":
            by_hash.setdefault(digest(path),[]).append(path)
    result={}
    with ThreadPoolExecutor(max_workers=3) as pool:
        for i,(group,meta) in enumerate(zip(by_hash.values(),pool.map(lambda paths:inspect(paths[0],cache),by_hash.values()),strict=True)):
            for path in group:
                result[path]=meta
            if (i+1)%25==0:
                print("Verified",i+1,"distinct video files",flush=True)
    return result


def preflight(root):
    # Warm the verification cache while later studies finish. Skip any in-progress render.
    paths=[p for p in root.rglob("*.mp4") if p.is_file() and not p.is_symlink() and
           not any(t.startswith(("tmp","Review","Highlights")) for t in p.relative_to(root).parts)
           and (not p.parent.name.startswith("rig") or jread(p.parent/"trial.json").get("storage_released"))]
    inspect_many(paths,root/"Posters")


def archive(room,output):
    assert not output.exists()
    entries=sorted(p for p in room.rglob("*") if p.is_file())
    names={str(f.relative_to(room)):digest(f) for f in entries}
    (room/"SHA256SUMS.txt").write_text("".join(f"{h}  {k}\n" for k,h in names.items()))
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        path=Path(tmp)/"screening.zip"
        with zipfile.ZipFile(path,"x",allowZip64=True) as z:
            for src in entries+[room/"SHA256SUMS.txt"]:
                method=zipfile.ZIP_STORED if src.suffix in VIDEO|{".jpg"} else zipfile.ZIP_DEFLATED
                z.write(src,arcname=room.name+"/"+str(src.relative_to(room)),compress_type=method)
        with zipfile.ZipFile(path) as z:
            assert len(z.infolist())==len(names)+1 and z.testzip() is None
            for key,expected in names.items():
                import hashlib
                with z.open(room.name+"/"+key) as f:
                    assert hashlib.file_digest(f,"sha256").hexdigest()==expected
        os.link(path,output)
    print(output.name,len(names)+1,output.stat().st_size,digest(output))


def index(entries,meta,small,cache):
    items=[]
    def add(group,title,status,file,note,credit,other=None,labels=None,receipt=None):
        def video(path):
            m=meta[entries[path]]
            poster="Posters/"+m["sha256"]+".jpg"
            entries[poster]=cache/Path(poster).name
            return m,poster
        m,pic=video(file)
        if receipt:
            assert receipt in entries,receipt
        seconds=m["seconds"]
        side=None
        if other:
            right,side=video(other)
            if abs(seconds-right["seconds"])>.05:
                raise ValueError("Comparison duration mismatch "+title)
        description=f'{m["width"]} × {m["height"]}   ·   {m["fps"]:.2f} fps   ·   {m["frames"]} frames'
        chapters=[]
        if group=="Premieres" and receipt:
            from scripts.phase2912.reel import CASES,TRACKED
            titles={slug:title for slug,title,_ in CASES+TRACKED}
            for i,cut in enumerate(jread(entries[receipt])["cuts"]):
                name=titles.get(cut.get("case"),f"Shot {i+1:02d}")
                chapters.append([cut["at"]/24,name])
        if file.startswith("Chains/") or file.endswith(("silk-final.mp4","silk-coast.mp4","-guided.mp4")):
            chapters=[[t,label] for t,label in zip(range(0,30,5),
                ["Approach","Tracking","Slowdown","Turn","Coast","Extension"]) if t<seconds]
        assert all(0<=t<seconds for t,label in chapters)
        items.append(dict(group=group,title=title,status=status,file=file,other=other,labels=labels,poster=pic,chapters=chapters,
            poster2=side,seconds=seconds,fps=m["fps"],meta=description,note=note,credit=credit,receipt=receipt))
    programme(add,lambda key:key in entries,small)
    ledger=jread(entries["Evidence/accounting.json"])
    hd=sum(ledger["runs"][k]["returned"] for k in ("rig2-native-2","rig3-native-2","rig4-native"))
    stats=[[str(len([i for i in items if i["group"]=="Premieres"])),"Screening cuts including variants"],
           [str(hd),"Direct HD takes on the revised run"],[f'${float(ledger["internal_usd"]):.4f}',"Internal rental equivalent"],
           [str(ledger["fleet"]["open_test_intervals"]),"Open test intervals"]]
    docs=[["Founder report","Evidence/PHASE_29_12_REPORT.md"],["Cost and hardware","Evidence/accounting.json"],
          ["Model rights","Evidence/PHASE_29_12_RIGHTS.md"],["Creative findings","Evidence/creative.json"],
          ["Test results","Evidence/regression.json"],["Complete file index","Library.html"]]
    if not small:
        docs.extend([["Raw generation receipts","Evidence/receipts.json"],["Fleet reconciliation","Evidence/reconciliation.json"]])
    rows=[[key,str(r["boards"])+" × "+r["model"].removeprefix("RTX "),f'{r["ready_s"]:.1f}',
           r["peak_c"] or "—",r["peak_mib"] or "—",f'{r["usd"]:.6f}',r["outcome"]] for key,r in ledger["runs"].items()]
    edition="Highlights   /   540p previews" if small else "Founder screening   /   Full collection"
    data=dict(edition=edition,items=items,stats=stats,ledger=rows,documents=docs,
        decision="Internal candidate. Hold public release. The generated exits, exact identity across new angles and unrestricted video edits remain unqualified. The full collection separates editorial solutions, generated takes and prior inputs.")
    html=(HERE/"room.html").read_text().replace("__DATA__",json.dumps(data,ensure_ascii=False,allow_nan=False).replace("<","\\u003c"))
    paths=[p for p in sorted(entries) if not p.startswith("Posters/")]
    links=["<!doctype html><meta charset=utf-8><title>Screening files</title><style>body{background:#12181d;color:#eef;font:16px/1.7 system-ui;max-width:980px;margin:6vw}a{color:#f4c593;overflow-wrap:anywhere}h2{font-weight:500}li{margin:5px 0}</style><a href='index.html'>← Screening room</a><h1>Coresome Video Studio</h1><p>Raw files, editorial versions and evidence. History contains prior inputs.</p>"]
    for folder in sorted({str(Path(p).parent) for p in paths}):
        links.append("<h2>"+escape(folder if folder!="." else "Screening cuts")+"</h2><ul>")
        for p in paths:
            if str(Path(p).parent)==folder:
                links.append(f'<li><a href="{escape(p)}">{escape(Path(p).name)}</a></li>')
        links.append("</ul>")
    return html,"".join(links),items


def build(root,output,small):
    entries=files(root,small)
    cache=root/"Posters"
    meta=inspect_many(entries.values(),cache)
    html,library,items=index(entries,meta,small,cache)
    output.mkdir()
    for key,src in entries.items():
        check_name(key)
        dst=output/key
        dst.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(src,dst)
    (output/"index.html").write_text(html)
    (output/"Library.html").write_text(library)
    (output/"Evidence/playback.json").write_text(json.dumps({key:meta[p] for key,p in entries.items() if p in meta},indent=2)+"\n")
    print(output.name,len(items),"selections",len(meta),"videos")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("action",choices=("preflight","build","zip"))
    p.add_argument("--small",action="store_true")
    p.add_argument("--destination",type=Path)
    a=p.parse_args()
    if not __debug__:
        p.error("Enabled assertions required")
    if a.action=="preflight":
        preflight(a.root)
    elif a.action=="build":
        build(a.root,a.destination,a.small)
    else:
        archive(a.root,a.destination)
