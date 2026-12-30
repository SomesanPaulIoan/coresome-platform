"""Verify lossless attended 5080 exports, their signed project members and contact sheets."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import shutil

from PIL import Image, ImageChops
from founder import PROJECTS, verified

SUBJECTS = ("caribbean","alpine","villa","portrait","perfume","lucerne")


def check(src, out, label, receipt):
    project = src / (label+"-high.csproject")
    doc, blobs = verified(project)
    candidates = {a["settings"]["edge"]:a for a in doc["assets"] if a.get("settings",{}).get("edge")}
    assert 4096 in candidates and 8192 in candidates
    assert candidates[4096]["source"] == candidates[8192]["source"]
    original = candidates[4096]["source"]
    for path in [project,src/(label+"-4k.png"),src/(label+"-8k.png"),src/(label+"-before.png" if label in ("perfume","lucerne") else label+"-2048.png")]:
        r = next(f for f in receipt["files"] if f["name"]==path.name)
        assert r["bytes"] == path.stat().st_size
        with path.open("rb") as stream:
            assert hashlib.file_digest(stream,"sha256").hexdigest()==r["sha256"]
        if path!=project:
            edge = {"4k":4096,"8k":8192}.get(path.stem.split("-")[-1])
            digest = candidates[edge]["src"] if edge else original
            with Image.open(path) as a, Image.open(io.BytesIO(blobs[digest])) as b:
                a.load()
                b.load()
                assert list(a.size)==r["size"] and a.size==b.size
                assert not edge or max(a.size)==edge
                if digest!=r["sha256"]:
                    assert all(pair==(0,0) for pair in ImageChops.difference(
                        a.convert("RGBA"),b.convert("RGBA")).getextrema())
        if out:
            shutil.copyfile(path,out/path.name)
    timing = [dict(seconds=a["seconds"],equivalent_usd=round(a["seconds"]*receipt["rate"]/3600,8),
                   width=a["width"],height=a["height"],operation=a["settings"]["operation"])
              for a in doc["assets"] if a.get("seconds")]
    if out:
        (out/(label+".json")).write_text(json.dumps(dict(gpu=receipt["gpu"],rate=receipt["rate"],
            project=doc,timing=timing),indent=2,ensure_ascii=False)+"\n")
        for suffix in ("-4k-fit","-8k-fit","-8k-inspect","-enhance-size"):
            filename=label+suffix+".png"
            shutil.copyfile(src/filename,out/filename)
        for crop in (src.parent/"contact").glob(label+"*.png"):
            shutil.copyfile(crop,out/"Crops"/crop.name)
        assert (out/"Crops"/(label+".png")).is_file()
    return timing


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("src",type=Path)
    parser.add_argument("subjects",nargs="+",choices=SUBJECTS)
    parser.add_argument("--out",type=Path)
    args=parser.parse_args()
    if not __debug__:
        parser.error("Verification is required")
    os.umask(0o077)
    record=json.loads((args.src/"receipt.json").read_bytes())
    assert record["signed"] and record["production"] and record["launches"]==1 and record["gpu"]=="5080"
    if args.out:
        assert record["logout"] and record["final_state"]=="TERMINATED" and record["open_usage_usd"]==0
        assert not record["unexpected"]
        args.out.mkdir(mode=0o700,exist_ok=False)
        (args.out/"Crops").mkdir()
        for filename in ("workspace-0.webm","hardware.png","review.png","transfer.png","receipt.json"):
            shutil.copyfile(args.src/filename,args.out/filename)
    review={}
    for label in args.subjects:
        jobs=check(args.src,args.out,label,record)
        review[label]=dict(title=PROJECTS[label][0],jobs=jobs)
        print(label,jobs,flush=True)
    if args.out:
        page=Path(__file__).with_name("quality_review.html").read_text()
        (args.out/"Review.html").write_text(page.replace("/*DATA*/{}",json.dumps(review,ensure_ascii=False)))
