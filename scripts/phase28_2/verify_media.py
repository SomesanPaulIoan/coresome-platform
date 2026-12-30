"""Decode the QA downloads separately from the browser and verify the source digest chain."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile
from PIL import Image, ImageChops, ImageStat


def digest(path):
    with path.open('rb') as f:
        h=sha256()
        while data:=f.read(1<<20):
            h.update(data)
        return h.hexdigest()


def pixels(path):
    with Image.open(path) as im:
        im.load()
        return im.convert("RGB")


def inspect(folder):
    record=json.loads((folder/"receipt.json").read_bytes())
    proof={}
    for file in record["files"]:
        path=folder/file["name"]
        assert path.parent==folder and digest(path)==file["sha256"]
        if path.suffix not in (".png",".jpeg",".tiff",".webp"):
            continue
        with Image.open(path) as im:
            im.load()
            assert im.format.lower()==path.suffix[1:]
            if file.get("size"):
                assert list(im.size)==file["size"]
            proof[path.name]=dict(format=im.format,size=im.size,bytes=file["bytes"],sha256=file["sha256"])
    return proof


def tour(folder):
    proof=inspect(folder)
    record=json.loads((folder/"receipt.json").read_bytes())
    assert len(record["villas"])==len(set(r["src"] for r in record["villas"]))==9
    rows=record["pixels"]
    assert len(rows)==len(set(r["canvas"] for r in rows))==20
    assert all(r["expected"]==r["canvas"] for r in rows+record["villas"])
    assert rows[-1]["src"]==proof["villa-0.png"]["sha256"]
    assert all(j["source"]==rows[-1]["src"] for j in record["requests"][4:])
    for name,ids in (("selected",[18,11,1]),("all",range(19,-1,-1))):
        with ZipFile(folder/(name+".zip")) as z:
            hashes=[sha256(z.read(p)).hexdigest() for p in z.namelist()]
            assert hashes==[rows[i]["src"] for i in ids]
            proof[name]=len(hashes)
    source=pixels(folder/"villa-0.png")
    for kind in ("png","jpeg","webp","tiff"):
        name="active."+kind
        export=pixels(folder/name)
        assert export.size==source.size==(1024,1024)
        delta=ImageChops.difference(source,export)
        mean=sum(ImageStat.Stat(delta).mean)/3
        assert mean==0 if kind in ("png","tiff") else mean<10
        proof[name]["mean_absolute_error_8bit"]=round(mean,5)
    return proof


def masters(folder):
    proof=inspect(folder)
    record=json.loads((folder/"receipt.json").read_bytes())
    for edge in (4096,8192):
        name=f"master-{edge}.png"
        assert proof[name]["size"]==(edge,edge)
        assert any(j["profile"]=="preserve" and j["edge"]==edge and j["source"]==record["original"] for j in record["requests"])
    assert ImageChops.difference(pixels(folder/"master-4096.png"),pixels(folder/"composition-4096.png")).getbbox() is None
    proof["composition_matches_4k"]=True
    return proof


def local_changes(folder,fixtures):
    proof=inspect(folder)
    source=pixels(fixtures/"beach.png")
    for name in ("removed.png","paint.png"):
        delta=ImageChops.difference(source,pixels(folder/name))
        left,top,right,bottom=delta.getbbox()
        assert 220<left<right<490 and 330<top<bottom<630
        proof[name]["changed_bounds"]=[left,top,right,bottom]
    with Image.open(folder/"cutout.png") as im:
        assert im.getchannel("A").getextrema()==(0,255)
        proof["cutout.png"]["alpha_extrema"]=im.getchannel("A").getextrema()
    rows=json.loads((folder/"receipt.json").read_bytes())["portfolio"]
    assert len(rows)==len(set(r["canvas"] for r in rows))==20
    assert all(r["expected"]==r["canvas"] for r in rows)
    proof["independent_portfolio_matches"]=len(rows)
    assert proof["expanded.png"]["size"]==(1024,768)
    return proof


def reproduction(before,after):
    baseline=json.loads((before/"receipt.json").read_bytes())
    fixed=json.loads((after/"receipt.json").read_bytes())
    originals=inspect(before)
    assert baseline["seeds"]==[j["seed"] for j in fixed["requests"][:4]]
    previous=baseline["pixels"]
    current=fixed["villas"][:4]
    assert len(previous)==len(current)==4
    assert len({r["canvas"] for r in previous})==1
    assert sum(r["canvas"]==r["expected"] for r in previous)==1
    assert len({r["canvas"] for r in current})==4
    pairs=[]
    for i,(old,new) in enumerate(zip(previous,current,strict=True)):
        assert old["src"]==new["src"]==originals[f"original-{i}.png"]["sha256"]==digest(after/f"villa-{3-i}.png")
        assert old["expected"]==new["expected"]==new["canvas"]
        pairs.append(dict(seed=baseline["seeds"][3-i],file_sha256=new["src"],
                          previous_rgba=old["canvas"],expected_rgba=old["expected"],current_rgba=new["canvas"]))
    return pairs


def models(folder,sequence):
    record=json.loads((folder/"receipt.json").read_bytes())
    proof=inspect(folder)
    assert record["modelChecks"] and record["launches"]==1 and record["final_state"]=="TERMINATED"
    assert [r["model"] for r in record["requests"] if r["operation"]=="generate"]==sequence
    assert all(proof[f"model-{i}.png"]["size"]==(1024,1024) for i in range(len(sequence)))
    if "fullSize" in record:
        image=proof["verified-8192.png"]
        assert image["size"]==(8192,8192) and record["recovered"]
        assert record["fullSize"]==dict(width=8192,height=8192,src=image["sha256"])
    else:
        assert len({a["src"] for a in record["alternates"]})==6
        for item in record["alternates"]:
            assert item["canvas"]==item["expected"]
            assert proof["angle-"+item["name"]+".png"]["sha256"]==item["src"]
    return proof


def cross_master(first,second):
    a,b=(json.loads((folder/"receipt.json").read_bytes())for folder in (first,second))
    job,=[req for req in a["requests"] if req.get("edge")==8192]
    assert job==b["requests"][-1]
    with Image.open(first/"master-8192.png") as original, Image.open(second/"verified-8192.png") as repeat:
        assert original.size==repeat.size==(8192,8192) and original.mode==repeat.mode=="RGBA"
        # Bound intermediate comparison buffers to one horizontal band.
        total=[0]*4
        peak=[0]*4
        for y in range(0,8192,256):
            box=(0,y,8192,y+256)
            stats=ImageStat.Stat(ImageChops.difference(original.crop(box),repeat.crop(box)))
            for i in range(4):
                total[i]+=int(stats.sum[i])
                peak[i]=max(peak[i],stats.extrema[i][1])
        return dict(request=job,mean_abs_rgba=[n/8192**2 for n in total],peak_abs_rgba=peak)


def recovery(folder,originals):
    report=json.loads((folder/"receipt.json").read_bytes())
    assert report["archiveHash"]==digest(originals/"palm-house.csproject")
    assert report["transfer"] and report["recovered"] and report["final_state"]=="TERMINATED"
    assert len(report["afterStart"])==2 and report["beforeStop"]==report["afterStart"][::-1]
    verified=inspect(folder)
    for index,name in [(0,"night.png"),(8,"villa-0.png")]:
        before=folder/f"canvas-{index}.png"
        after=folder/f"restored-{index}.png"
        original=originals/name
        assert digest(before)==digest(after)
        assert ImageChops.difference(pixels(before),pixels(original)).getbbox()
        assert not ImageChops.difference(pixels(before),pixels(after)).getbbox()
        assert any(r["source"]==digest(original) and r["file"]==digest(after) for r in report["afterStart"])
    return verified


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("tour",type=Path)
    p.add_argument("masters",type=Path)
    p.add_argument("retouch",type=Path)
    p.add_argument("fixtures",type=Path)
    p.add_argument("baseline",type=Path)
    p.add_argument("rig3",type=Path)
    p.add_argument("rig4",type=Path)
    p.add_argument("recovery",type=Path)
    args=p.parse_args()
    if not __debug__:
        p.error("Checks require assertions")
    klein="flux2-klein-4b"
    core=[klein,"sdxl-base-1.0"]
    print(json.dumps(dict(reproduction=reproduction(args.baseline,args.tour),
                          tour=tour(args.tour),masters=masters(args.masters),
                          localized=local_changes(args.retouch,args.fixtures),
                          rig3=models(args.rig3,core+["z-image-turbo-bf16","flux2-klein-base-4b",klein]),
                          rig4=models(args.rig4,core+[klein]),
                          recovery=recovery(args.recovery,args.tour),
                          cross_master=cross_master(args.masters,args.rig4)),indent=2))
