"""Offline screening copies of the verified Pro takes. No customer assets or remote playback."""
import argparse
import json
from pathlib import Path
import shutil

from scripts.phase2912.quality import digest
from scripts.phase29audit.cases import read
from scripts.phase29audit.room import package
from scripts.phase30.native import HERE,controls
from scripts.phase30.sync import playback,SELECTED


def room(root,dest,stage,*,completed_walk=False):
    if completed_walk and stage!="walk":
        raise ValueError("The single-take review is only for the completed 4090 walk")
    seconds={"opening":5,"walk":15,"scene":30}[stage]
    pairs=[]
    rows=[]
    hashes={}
    links=[]
    dest.mkdir(mode=0o700)
    def copy(path,key,expected=None):
        target=dest/key
        if key in hashes:
            if hashes[key]!=digest(path):
                raise ValueError("Changed source")
            return key
        if target.exists() or path.is_symlink() or not path.is_file() or not target.resolve().is_relative_to(dest.resolve()):
            raise ValueError("Unexpected screening input")
        target.parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(path,target)
        hashes[key]=digest(target)
        if hashes[key]!=(expected or digest(path)):
            raise ValueError("Screening file mismatch")
        return key
    def add(path,title):
        meta=path.with_suffix(".json")
        d=read(meta)
        video=d.get("video",d)
        spec={"native-1080.mp4":({"opening":76,"walk":228,"scene":450}[path.parent.name.rsplit("-",1)[1]],15,[1920,1080]),
              "native-15.mp4":(225,15,[1920,1080]),
              "view-15.mp4":(225,15,[1920,1080]),
              "playback-symmetric-30.mp4":(seconds*30,30,[1920,1080]),
              "rate.mp4":(450,30,[1920,656]),"benchmark.mp4":(150,30,[1920,656]),"both.mp4":(seconds*30,30,[1920,656])}
        if (video["frames"],video["fps"],video["grid"])!=spec[path.name] or video["repeats"]:
            raise ValueError("Invalid clock or duplicate pictures")
        return dict(name=title,file=copy(path,str(path.relative_to(root)),video["sha256"]),
                    record=copy(meta,str(meta.relative_to(root))),note=f'{video["frames"]} pictures at {video["fps"]} fps')
    def item(group,title,note,*sources):
        if len(sources)==2:
            index=1+sum(r["group"]==group for r in pairs)
            data=pairs
            subtitle=f"Comparison {index:02d}"
        else:
            data=rows
            subtitle="Synchronized viewing copy"
        data.append(dict(group=group,title=title,sources=sources,note=note if len(sources)==2 else "",
                         description=note,subtitle=subtitle))
    def document(title,path,key):
        links.append([title,copy(path,key)])
    ref=root/"rig2-opening/native-1080.mp4"
    if digest(ref)!=SELECTED:
        raise ValueError("Unrecognized approved reference")
    first=add(ref,"Founder benchmark · 4 × 4090 · original 15 fps")
    recipe=controls(root)
    samples={"opening":1,"walk":3,"scene":6}[stage]
    key="generation.json"
    (dest/key).write_text(json.dumps(dict(scene=True,shots=recipe["shots"][:samples],
            context="Original reference latent and the preceding three generated temporal cells after the opening.",
            presentation="Four rows hidden at each horizontal edge. 15 fps generation. Symmetric RIFE 4.26 at 30 fps."),
            indent=2,allow_nan=False)+"\n")
    hashes[key]=digest(dest/key)
    links.append(["Prompts, sampling and motion history",key])
    sources=[]
    rigs=(("rig2","4 × 4090"),("rig4","5 × 5080"))
    for rig,label in (rigs[:1] if completed_walk else rigs):
        folder=root/(rig+"-"+stage)
        delivery,n=playback(folder)
        if n!=seconds*30:
            raise ValueError("Incorrect playback duration")
        final=add(delivery,label+" · 30 fps playback")
        if stage=="walk":
            trim=read(folder/"native-15.json")
            full=read(folder/"native-1080.json")
            if (trim["source_sha256"]!=full["sha256"] or trim["yuv420p_sha256"]!=full["yuv420p_sha256"][:225]):
                raise ValueError("Invalid 15-second presentation")
            viewing=read(folder/"view-15.json")
            if viewing["source_sha256"]!=full["sha256"] or viewing["peak_y"]>=1 or viewing["crf"]!=7:
                raise ValueError("Wrong viewing copy")
            native=add(folder/"view-15.mp4",label+" · 15 fps native · viewing copy")
            archive=add(folder/"native-15.mp4",label+" · lossless native frames")
            links.append([archive["name"],archive["file"]])
            document(label+" · original aperture",folder/"native-1080.json",folder.name+"/native-1080.json")
        else:
            native=add(folder/"native-1080.mp4",label+" · 15 fps native")
        sources.append(final)
        item("Motion","Timing on "+label,"Watch the hand movements, footfalls and water. Playback stops at the shorter duration.",native,final)
        if stage!="opening":
            item("Reference","Opening performance on "+label,"The common clock covers the opening only.",first,final)
        expected=read(folder/"benchmark.json")
        if expected["inputs"]!=[SELECTED,digest(delivery)] or expected["frames"]!=150:
            raise ValueError("Invalid synchronized reference")
        title="Approved 15 fps and "+label+" playback"
        item("Matched views",title,"Five seconds at original speed. The left panel is always the approved 4090 source.",
             add(folder/"benchmark.mp4",title))
        trial=read(folder/"trial.json")
        chain=["opening","walk","scene"]
        if "window" in trial:
            from scripts.phase30.window import WINDOWS
            w=WINDOWS[trial["window"]]
            chain=list(dict.fromkeys((*w.sources,w.mode)))
        for mode in chain:
            name=rig+"-"+mode
            src=root/name
            document(label+" · "+mode+" execution record",src/"trial.json",name+"/trial.json")
            document(label+" · "+mode+" GPU samples",src/"telemetry.jsonl",name+"/telemetry.jsonl")
            if mode==stage:
                break
        document(label+" · midpoint test",root/"Timing"/rig/"holdout.json",rig+"-holdout.json")
    if completed_walk:
        if read(folder/"rate.json")["inputs"]!=[full["sha256"],hashes[final["file"]]]:
            raise ValueError("Wrong walk sources")
        item("Matched views","4090 walk at 15 and 30 fps","Same native trajectory, synchronized for all 15 seconds.",
             add(folder/"rate.mp4","Motion comparison"))
    else:
        both=root/("rig4-"+stage)/"both.mp4"
        if read(both.with_suffix(".json"))["inputs"]!=[hashes[x["file"]] for x in sources]:
            raise ValueError("Mismatched rigs")
        item("Matched views","Pro hardware side by side","Both sources at the same time and display size.",add(both,"Pro comparison"))
        main="Blind · continuity" if stage=="scene" else "Blind · performance"
        pairs.insert(0,dict(group=main,title=f"Shore  ·  {seconds} seconds",sources=sources,subtitle="Comparison 01",
             note="Both versions come from full-grid generation at 15 fps with two-pass interpolation for 30 fps playback. Judge movement and consistency at normal speed."))
    document("Model notice",root/"Baseline/NOTICES","LongCat.txt")
    document("Interpolation notice",HERE.parents[1]/"docs/licenses/Practical-RIFE-MIT.txt","RIFE.txt")
    content=json.dumps(dict(items=pairs+rows,links=links,boundaries=[i*76/15 for i in range(1,samples)]),
                       allow_nan=False,ensure_ascii=False).replace("<","\\u003c")
    html=(HERE.parent/"phase29audit/review.html").read_text()
    if html.count("__REVIEW__")!=1:
        raise ValueError("Unexpected template")
    (dest/"index.html").write_text(html.replace("__REVIEW__",content).replace("Private screening","Masterpiece · private screening"))
    hashes["index.html"]=digest(dest/"index.html")
    (dest/"SHA256SUMS").write_text("".join(f"{h}  {name}\n" for name,h in sorted(hashes.items())))
    print(len(pairs),"paired views",len(rows),"synchronized copies",len(hashes),"hashes")
    package(dest,dest.with_suffix(".zip"))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("dest",type=Path)
    p.add_argument("stage",choices=("opening","walk","scene"))
    p.add_argument("--completed-walk",action="store_true")
    args=p.parse_args()
    room(args.root,args.dest,args.stage,completed_walk=args.completed_walk)
