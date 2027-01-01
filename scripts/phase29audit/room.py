"""Local private screening room. Only explicit project outputs and reviewed public evidence enter it."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile
import zipfile

from scripts.phase2912.quality import digest
from scripts.phase29audit.cases import read

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]
PHASE=REPO/"docs/evidence/phase30"
LABELS={"rig2":"4 × 4090","rig4":"5 × 5080"}
SUBJECTS={"cast":"Beach walk","speed":"Coastal drive","refraction":"Blue glass","entrance":"Courtyard",
          "stride":"Maré","terrace":"Casa Lume","glass":"Verre","citrus":"Orange blossom","linen":"Linen"}
FIRST={
    "arc-master-2":"Compare the view through the glass and the silhouette throughout the move.",
    "oblique-master-2":"Follow the façade corner, the projecting roof and the reflection in the lower windows.",
    "path-terrace-2":"Follow the white ledge against the timber screens. What becomes visible through the doorway?",
    "expert-2":"Watch each expression, then look at foot contact and the timing of the arm swings.",
    "direct-hd-4":"Which performance would you want to keep after the first two seconds?",
    "dolly-2":"Watch the wheels relative to the road and the shape of the front fender.",
    "exit-sweep-2":"Watch for turns, clothing changes or a disappearance before someone reaches the edge.",
    "reencode-2":"Look at the hairline, hands and palm trunks once movement begins.",
    "path-glass-2":"Watch the right edge of the glass, the cap and the color of the liquid.",
}
REFERENCES={
    "entrance.png":"coresome-phase28-2/Villa","Perfume-native.png":"coresome-phase28-1/Masters",
    "trio-0.png":"phase298/rig1-stills","car0.png":"phase2912/rig2-stills",
    "cast0.png":"phase2912/rig2-stills","house1.png":"phase2912/rig2-stills","glass0.png":"phase2912/rig2-stills",
}


class Room:
    def __init__(self,root,folder,compact):
        self.base=root.parent
        self.root=root
        self.folder=folder
        self.small=compact
        self.rows=[]
        self.hashes={}
        self.links=[]

    def add(self,path,sha=None,key=None):
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Missing regular file {path.name}")
        if key is None:
            key=path.relative_to(self.base) if path.is_relative_to(self.base) else path.relative_to(REPO)
        key=Path(key)
        if key.is_absolute() or ".." in key.parts or key.suffix not in (".mp4",".md",".csv",".json",".py",".png",".jsonl",".npz",".txt",".html",""):
            raise ValueError("Invalid archive entry")
        name=key.as_posix()
        if name in self.hashes:
            if sha is not None and sha!=self.hashes[name]:
                raise ValueError("Conflicting digests")
            return name
        actual=digest(path)
        if sha is not None and sha!=actual:
            raise ValueError(f"Changed media {name}")
        dest=self.folder/key
        dest.parent.mkdir(parents=True,exist_ok=True)
        if path.is_relative_to(REPO) or path.stat().st_dev!=dest.parent.stat().st_dev:
            import shutil
            with path.open("rb") as src,dest.open("xb") as target:
                shutil.copyfileobj(src,target)
        else:
            os.link(path,dest)
        self.hashes[name]=actual
        return name

    def single(self,group,title,subtitle,description,path,sha,note="",record=None):
        src=dict(name=title,file=self.add(path,sha),note=note)
        if record:
            src["record"]=self.add(record)
        self.rows.append(dict(group=group,title=title,subtitle=subtitle,description=description,sources=[src]))

    def pairs(self):
        rank={key:i for i,key in enumerate(FIRST)}
        for p in sorted((self.root/"Pairs").glob("*.json"),key=lambda x:(rank.get(x.stem,len(rank)),x.name)):
            data=read(p)
            is_grid=p.stem.startswith(("grid-2-","grid-4-"))
            preview=p.stem.startswith("preview-")
            if self.small and p.stem not in FIRST and not p.stem.startswith("grid-2-") and p.stem not in (
                    "longcat-4","paired-2","finishing-both-2","finishing-refined-2","arc-2","oblique-2"):
                continue
            if is_grid:
                _,rig,key=p.stem.split("-")
                title=SUBJECTS[key]
                tag="29.12 · "+LABELS["rig"+rig]
            elif preview:
                title="Maré" if p.stem.endswith("mare") else "Silk Coast"
                tag="Delivery copies"
            else:
                title=data.get("title","Maré")
                tag=data.get("subtitle","Opening · hardware control")
            files=[]
            if not preview:
                for j,s in enumerate(data["inputs"]):
                    f=(self.base/"phase2912" if is_grid else self.root)/s["file"]
                    if not f.resolve().is_relative_to(self.base.resolve()):
                        raise ValueError("Unexpected footage path")
                    label=s["label"] if is_grid else data["labels"][j]
                    note=" × ".join(str(x) for x in s["grid"][:2])+"  ·  "+str(s["fps"] if "fps" in s else 24)+" fps"
                    files.append(dict(name=label,file=self.add(f,s["sha256"]),record=self.add(p),note=note))
                group="Blind · regression" if is_grid else "Blind · new trials"
                if p.stem in FIRST:
                    group="Blind · first look"
                self.blind(group,title,files,data.get("note",""))
                if p.stem in FIRST:
                    self.rows[-1]["cue"]=FIRST[p.stem]
            if not self.small or is_grid or p.stem.startswith(("expert-2","longcat-2","direct-hd-2")):
                self.single("Synchronized crops",title,tag,"Full picture above and 1:1 delivery crop below. Use full screen.",
                        p.with_suffix(".mp4"),data["sha256"],data.get("note",""),p)

    def blind(self,group,title,files,note):
        serial=1+sum(row["group"]==group for row in self.rows)
        if len(files)!=2:
            raise ValueError("Two sources required")
        self.rows.append(dict(title=title,group=group,subtitle=f"Comparison {serial:02d}",sources=files,note=note))

    def long_views(self):
        long_runs=[]
        for rig,label in LABELS.items():
            path=self.root/f"{rig}-horizon"/"scene.mp4"
            if not path.is_file():
                continue
            record=read(path.parent/"trial.json")
            r=read(path.with_suffix(".json"))
            assert record["mining_restored"] and record["closed_intervals"]==1 and not record["guard"]
            assert r["sha256"]==record["artifacts"]["scene.mp4"] and r["latent_sha256"]==record["volume_sha256"]
            key=(record["input_sha256"]["cast0.png"],record["requests"],record["checkpoint"],record["vae"])
            if long_runs and key!=previous:
                raise ValueError("Mismatched full-rig scenes")
            previous=key
            long_runs.append(dict(name=label,file=self.add(path,r["sha256"]),
                                  record=self.add(path.with_suffix(".json")),note=r["note"]))
        if len(long_runs)==2:
            self.blind("Blind · continuity","Full-rig walk · 30 s",long_runs,
                       "Matched full-rig runs. Inspect each pass at the left edge and the direction of the turn.")
        changed=self.root/"rig2-retake"/"scene.mp4"
        if changed.exists():
            trial=read(changed.parent/"trial.json")
            r=read(changed.with_suffix(".json"))
            assert len(long_runs)==2 and r["parent"]==digest(self.root/"rig2-horizon"/"scene.mp4")
            assert r["parent"]==trial["retake"]["parent"] and trial["artifacts"]["scene.mp4"]==r["sha256"]
            fixed=dict(name="4 × 4090 · revised turn",file=self.add(changed,r["sha256"]),
                       record=self.add(changed.with_suffix(".json")),note=r["note"])
            self.blind("Blind · continuity","Direction · 30 s",[long_runs[0],fixed],
                       "Two versions of one scene. Compare headroom and the direction of travel after ten seconds.")
            long_runs.append(fixed)
        if not self.small:
            for entry in long_runs:
                scene=Path(entry["file"])
                p=self.root/"Masters"/(scene.parent.name+"-scene-4k.mp4")
                if not p.exists():
                    continue
                hd=read(p.with_name(p.name.replace("-4k.mp4","-hd.json")))
                record=p.with_suffix(".json")
                uhd=read(record)
                assert hd["source"]==digest(self.folder/scene) and uhd["source"]==hd["sha256"]
                assert hd["native"] is False and uhd["native"] is False
                self.blind("Blind · finishing","Shore · 30 s",[entry,dict(name="Enhanced 4K",
                        file=self.add(p,uhd["sha256"]),record=self.add(record),note=uhd["note"])],
                        "Full 720p source compared with its 4K derivative. Both at the original 15 fps.")
        if not self.small:
            for path in sorted((self.root/"Scenes").glob("*.mp4")):
                r=read(path.with_suffix(".json"))
                historical=False
                for source in r["inputs"]:
                    if "archive" in source:
                        if source["archive"]!="phase2912" or source["file"] not in ("silk-4090-guided.mp4","silk-5080-guided.mp4"):
                            raise ValueError("Unrecognized earlier edit")
                        self.add(self.base/"phase2912"/source["file"],source["sha256"])
                        historical=True
                    else:
                        self.add(self.root/source["file"],source["sha256"])
                group="Earlier edit vs raw scene" if historical else "Continuous scenes · side by side"
                self.single(group,"Beach walk · 30 s","    /    ".join(r["labels"]),
                            r["note"],path,r["sha256"],record=path.with_suffix(".json"))
        for kind,name in (("shore","Beach walk"),("tour","Poolside"),("drive","Coastal drive")):
            if self.small and kind!="shore":
                continue
            files=[]
            for rig,label in LABELS.items():
                path=self.root/"Sequences"/f"{rig}-memory-{kind}.mp4"
                if not path.exists():
                    break
                r=read(path.with_suffix(".json"))
                key=(r["origin"],[(s["prompt"],s["seed"],s["steps"],s["fixed_prefix"],s["offset"])
                                   for s in r["records"]])
                if len(key[1])!=6 or (files and previous!=key):
                    raise ValueError("Mismatched hardware comparison")
                previous=key
                files.append(dict(name=label+" · one card",file=self.add(path,r["sha256"]),
                                  record=self.add(path.with_suffix(".json")),note=r["note"]))
            if len(files)==2:
                self.blind("Blind · continuity",name+" · 30 s",files,
                           "Same prompts, original reference and seeds. Each rig ran independent workers.")
        for rig,label in LABELS.items():
            folder=self.root/"Sequences"
            files=[]
            for kind,name in (("shore","History and persistent reference"),("coast","History alone")):
                p=folder/f"{rig}-memory-{kind}.mp4"
                if not p.is_file():
                    break
                r=read(p.with_suffix(".json"))
                if [row["offset"] for row in r["records"]]!=[0,120,240,360,480,600]:
                    raise ValueError("Missing interval")
                key=[(row["seed"],row["prompt"],row["initial_sha"]) for row in r["records"]]
                if files and key!=previous:
                    raise ValueError("Unmatched beach scene")
                previous=key
                files.append(dict(name=name+" · "+label,file=self.add(p,r["sha256"]),
                                  record=self.add(p.with_suffix(".json")),note=r["note"]))
            if len(files)==2:
                self.blind("Blind · continuity","Beach walk · 30 s",files,
                           "Inspect all five boundaries and the last five seconds. Each side uses one worker.")
            scene=self.root/f"{rig}-horizon"/"scene.mp4"
            if scene.exists():
                audit=scene.with_suffix(".json")
                info=read(audit)
                self.single("Continuity","Beach walk · 30 s",label+" · whole rig",info["note"],
                            scene,info["sha256"],record=audit)
                if files:
                    record=read(scene.parent/"trial.json")
                    assert info["sha256"]==record["artifacts"]["scene.mp4"]
                    reference=read(Path(self.folder/files[0]["record"]))
                    assert reference["origin"]==record["input_sha256"]["cast0.png"]
                    assert [(s["seed"],s["prompt"]) for s in reference["records"]]==[
                        (s["seed"],s["prompt"]) for s in record["requests"]]
                    self.blind("Blind · continuity","Beach walk · 30 s",
                        [files[0],dict(name="LongCat · "+label,file=self.add(scene,info["sha256"]),
                                       record=self.add(audit),note=info["note"])],
                        "Same source, prompts and seeds. The 15 fps version changes windows at 5.07, 10.13, 15.20, 20.27 and 25.33 seconds.")
        if self.small:
            return
        folder=self.root/"Masters"
        for p in sorted(folder.glob("*-4k.mp4")):
            hd=p.with_name(p.name.removesuffix("-4k.mp4")+"-hd.mp4")
            files=[]
            for f,name in ((hd,"HD"),(p,"Enhanced 4K")):
                record=f.with_suffix(".json")
                r=read(record)
                if files and r["source"]!=source:
                    raise ValueError("Mismatched master")
                source=r["sha256"]
                files.append(dict(name=name,file=self.add(f,source),record=self.add(record),note=r["note"]))
            title="Shore" if any(k in p.stem for k in ("horizon","retake")) else "Verre" if "glass" in p.stem else "Casa Lume" if "terrace" in p.stem else "Maré"
            self.blind("Blind · finishing",title+" · detail",files,
                       "Check each original at actual size. The larger file uses temporal enhancement.")

    def history(self):
        lineage=read(PHASE/"lineage.json")
        for phase in ("phase299","phase2912"):
            old=phase=="phase299"
            base=self.base/phase
            for key,film in lineage[phase]["films"].items():
                title=key.replace("-"," ").title()
                tag="29.9" if old else "29.12"
                if self.small:
                    continue
                path=base/("Films" if old else "")/(key+".mp4")
                self.single(tag+" · historical cuts",title,"HD · historical edit",
                    "Earlier founder delivery with editorial choices intact. See the register for every source.",path,
                    film["sha256"],record=path.with_suffix(".json"))
                if "enhanced" in film:
                    master=base/("Films" if old else "finish")/(key+"-4k.mp4")
                    self.single("Historical 4K",title,tag+" · enhanced","Enhanced from the earlier HD edit.",
                                master,film["enhanced"]["sha256"],record=master.with_suffix(".json"))
            for k,s in lineage[phase]["takes"].items():
                if self.small or "sha256" not in s:
                    continue
                self.add(base/k,s["sha256"])

    def current(self):
        if self.small:
            return
        for path in sorted(self.root.glob("rig*/trial.json")):
            d=read(path)
            if "closed_intervals" not in d:
                continue
            if not d["mining_restored"] or not d["storage_released"]:
                raise ValueError("Incomplete closeout")
            for name,sha in d["input_sha256"].items():
                if name in REFERENCES:
                    self.add(self.base/REFERENCES[name]/name,sha,key=Path("References")/name)
            self.add(path)
            if path.with_name("telemetry.jsonl").exists():
                self.add(path.with_name("telemetry.jsonl"))
            jobs=d.get("requests") or ([d["request"]] if "request" in d else [j for b in d.get("batches",[]) for j in b["shots"]])
            for key,sha in d.get("artifacts",{}).items():
                if d["mode"] in ("horizon","retake") and key=="scene.mp4":
                    continue
                if Path(key).name!=key:
                    raise ValueError("Invalid artifact name")
                f=path.parent/key
                if f.suffix!=".mp4":
                    self.add(f,sha)
                    continue
                job=next((x for x in jobs if x["output"]==key),{})
                title=SUBJECTS.get(f.stem,f.stem.replace("-"," ").title())
                grid=job.get("target",[])[:2]
                method="Generative second pass" if job.get("refine") else "Raw window" if job.get("overlap") else "Original output"
                description=method+"  ·  "+" × ".join(map(str,grid))+"  ·  "+str(job.get("steps","?"))+" steps"
                self.single("Replays" if d["mode"]=="replay" else "Raw trials",title,path.parent.name,
                            description,f,sha,job.get("prompt",""),path)
        for folder,label in (("Sequences","Continuity"),("Masters","Finishing")):
            for path in sorted((self.root/folder).glob("*.mp4")):
                r=read(path.with_suffix(".json"))
                self.single(label,path.stem.replace("-"," ").title(),label,r["note"],path,r["sha256"],
                            record=path.with_suffix(".json"))
        for folder in ("Geometry","Motion","Exits","Exposure","RawDetections"):
            for path in (self.root/folder).glob("*.json"):
                self.add(path)

    def generate(self):
        for title,filename in [
            ("Founder review","docs/PHASE_30_SCREENING.md"),
            ("Investigation","docs/PHASE_30_REGRESSION.md"),("Production register","docs/evidence/phase30/productions.csv"),
            ("Findings","docs/PHASE_30_RESULTS.md"),("Test protocol","docs/PHASE_29_QUALITY_PROTOCOL.md"),
            ("Model rights","docs/PHASE_30_MODELS.md"),("Trials and costs","docs/evidence/phase30/accounting.json"),
            ("Performance","docs/evidence/phase30/measurements.json"),
            ("Continuity across rigs","docs/evidence/phase30/divergence.json"),
            ("Take register","docs/evidence/phase30/takes.csv"),
            ("Original settings","docs/evidence/phase30/lineage.json"),("Weight manifest","docs/evidence/phase30/weights.json"),
            ("Glass color","docs/evidence/phase30/glass.json")]:
            p=REPO/filename
            if p.exists():
                self.links.append([title,self.add(p)])
        for p in [*PHASE.glob("*.json"),*HERE.glob("*.json"),HERE/"NOTICES",REPO/"scripts/phase2912/lanes.py",
                REPO/"models/cache/wan2.2-ti2v-5b.json",REPO/"docs/PHASE_29_12_RIGHTS.md",
                REPO/"docs/PHASE_29_9_REPORT.md",REPO/"docs/PHASE_29_12_REPORT.md",
                *(REPO/f"docs/evidence/phase{phase}/accounting.json" for phase in ("299","2912"))]:
            self.add(p)
        self.pairs()
        self.long_views()
        self.current()
        self.history()
        from scripts.phase29audit.notes import reading_copies
        self.links=reading_copies(self.folder,self.links)
        for _,name in self.links:
            if name.endswith(".html"):
                self.hashes[name]=digest(self.folder/name)
        from scripts.phase29audit.inspector import build
        build(self)
        template=(HERE/"review.html").read_text()
        payload=json.dumps(dict(items=self.rows,links=self.links),ensure_ascii=False,allow_nan=False).replace("<","\\u003c")
        if not self.rows or template.count("__REVIEW__")!=1:
            raise ValueError("No views or incorrect template")
        home=self.folder/"index.html"
        home.write_text(template.replace("__REVIEW__",payload))
        self.hashes["index.html"]=digest(home)
        (self.folder/"SHA256SUMS").write_text("".join(f"{sha}  {name}\n" for name,sha in sorted(self.hashes.items())))
        print(len(self.rows),"views",len(self.hashes),"hashes")


def package(source,target):
    with zipfile.ZipFile(target,"x",allowZip64=True) as z:
        for path in sorted(source.rglob("*")):
            if path.is_file():
                z.write(path,path.relative_to(source),compress_type=zipfile.ZIP_STORED if path.suffix==".mp4" else zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(target) as z:
        if z.testzip() is not None:
            raise ValueError("Failed archive validation")
    print(target.name,target.stat().st_size,digest(target))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("folder",type=Path)
    parser.add_argument("--highlights",action="store_true")
    parser.add_argument("--package",action="store_true")
    args=parser.parse_args()
    args.folder.mkdir(mode=0o700)
    Room(args.root,args.folder,args.highlights).generate()
    if args.package:
        package(args.folder,args.folder.with_suffix(".zip"))
