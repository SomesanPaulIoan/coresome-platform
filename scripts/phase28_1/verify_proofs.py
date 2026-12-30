"""Decode the actual browser downloads, reconcile private receipts and export matched pixel crops."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
from PIL import Image, ImageDraw

POINTS={
    "Caribbean":[(.52,.46),(.48,.74),(.89,.73)],
    "Alpine":[(.51,.42),(.18,.22),(.26,.75)],
    "Villa":[(.41,.36),(.65,.62),(.72,.79)],
    "Portrait":[(.432,.286),(.559,.282),(.284,.49)],
    "Perfume":[(.429,.115),(.634,.516),(.502,.195)],
    "Lucerne":[(.51,.58),(.72,.57),(.31,.31)]
}


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def inspect(path):
    # Local QA evidence only. The gateway independently enforces owner binding on import.
    with path.open("rb") as f:
        magic,digest,_,n=struct.Struct(">8s64s64sI").unpack(f.read(140))
        assert magic==b"CORESI01" and 0<n<=524288
        raw=f.read(n)
        assert hashlib.sha256(raw).hexdigest()==digest.decode()
        data=json.loads(raw)
        for expected,size in data["files"]:
            assert 0<size<=268*1024**2
            check=hashlib.sha256()
            while size:
                part=f.read(min(1024**2,size))
                assert part
                check.update(part)
                size-=len(part)
            assert check.hexdigest()==expected
        assert not f.read(1)
        return data["project"]


def verify(folder,out,name):
    out.mkdir(exist_ok=True,parents=True)
    records={r["name"]:r for r in json.loads((folder/"receipt.json").read_bytes())["files"]}
    project=folder/(name+("-final" if name=="Caribbean" else "")+".csproject")
    doc=inspect(project)
    assert doc["title"]==name and sha(project)==records[project.name]["sha256"]
    report={"project":name,"archive_sha256":sha(project),"layers":[x["type"] for x in doc["layers"]],
            "images":[],"jobs":[]}
    sources=set()
    for a in doc["assets"]:
        sources.add(a["src"])
        s=a.get("settings")
        if s:
            report["jobs"].append(dict(sha256=a["src"],width=a["width"],height=a["height"],
                                        seconds=a.get("seconds"),settings={k:v for k,v in s.items() if k not in ("id","project")}))
    if name=="Perfume":
        assert report["layers"].count("text")>=2
    source=folder/("Alps.jpg" if name=="Lucerne" else name+("-composition" if name=="Perfume" else "-native")+".png")
    paths=[source,folder/(name+"-4k.png")]
    if name!="Lucerne":
        paths.append(folder/(name+("-master" if name=="Caribbean" else "")+"-8k.png"))
    crops=[]
    for i,p in enumerate(paths):
        filehash=sha(p)
        if p.suffix==".png":
            assert records[p.name]["sha256"]==filehash
        if i:
            assert filehash in sources
        with Image.open(p) as im:
            im.load()
            assert im.size==([(1024,775),(4096,3100)][i] if name=="Lucerne" else (2048<<i,)*2)
            result=dict(file=p.name,pixels=list(im.size),channels=im.mode,bytes=p.stat().st_size,sha256=filehash)
            report["images"].append(result)
            scale=im.width/paths_width if i else 1
            if not i:
                paths_width=im.width
            windows=[]
            for j,(u,v) in enumerate(POINTS[name]):
                a,b=int(u*paths_width),int(v*im.height/scale)
                left,top,right,bottom=[int(t*scale) for t in (a-94,b-94,a+94,b+94)]
                shot=im.crop((left,top,right,bottom)).convert("RGB")
                shot.save(out/f"{name}-{j+1}-{im.width}.png")
                windows.append(shot)
            crops.append(windows)
    for j in range(len(POINTS[name])):
        images=[c[j] for c in crops]
        side=images[-1].width
        images.insert(1,images[0].resize((side,side),Image.Resampling.LANCZOS))
        labels=["Source","Lanczos baseline","Resolve 4K","Resolve 8K"]
        chart=Image.new("RGB",(len(images)*224,3*224+28),"#181920")
        for idx,img in enumerate(images):
            ImageDraw.Draw(chart).text((idx*224+6,5),labels[idx],fill="white")
            # All columns show the same field of view. A single pixel in the
            # largest output occupies exactly 1, 2 or 4 screen pixels.
            full=img.resize((side,side),Image.Resampling.NEAREST)
            for k,zoom in enumerate((1,2,4)):
                l=(side-224//zoom)//2
                shot=full.crop((l,l,side-l,side-l)).resize((224,224),Image.Resampling.NEAREST)
                chart.paste(shot,(idx*224,28+k*224))
        chart.save(out/f"{name}-{j+1}-review.png")
    (out/(name+".json")).write_text(json.dumps(report,indent=2)+"\n")
    print(name,[a["pixels"] for a in report["images"]],report["layers"],flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    parser.add_argument("out",type=Path)
    parser.add_argument("projects",nargs="+",choices=list(POINTS))
    args=parser.parse_args()
    if not __debug__:
        parser.error("Enable asserts for proof verification")
    for title in args.projects:
        verify(args.folder,args.out,title)
