"""Verify attended downloads and assemble an offline review with an explicit file allowlist."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import struct
import zipfile

from PIL import Image, ImageChops

PROJECTS={
    "perfume":("SÉRAC · Amber light","perfume-composite-native",1,
               "Three packshots and a separate environment. Inspect glass fringes near the collar. The rejected shadow edit stays in the archive."),
    "caribbean":("Long Bay","caribbean-edit",0,
                 "Matched Klein and SDXL prompts. The chosen Klein result was edited to add a sailboat, then adjusted for color."),
    "alpine":("Bernese Oberland","alpine-native",0,
              "Look for repeated texture in snow. The stronger enhancement emphasizes the source pattern."),
    "villa":("Villa Salò","villa-native",0,
             "Stone edges and vertical battens are the best comparison points. Check the fine planting along the wall."),
    "portrait":("Iris","portrait-native",0,
                "A generated adult portrait. No face replacement or identity restoration. Check shadow grain and lip texture."),
    "lucerne":("Lucerne · Archive print","lucerne-original",0,
               "Library of Congress photochrom LC-DIG-ppmsc-07206. Reduced noise and stronger edges come with some loss of fine foliage.")
}
HEADER=struct.Struct(">8s64s64sI")
SCREENSHOTS=("hardware","review","product-selection","product-typography","product-inpaint","product-variations",
             "caribbean-models","sailboat-edit","alpine-generation","villa-generation","portrait-generation",
             "signed-import","refresh","recovered-layers","mobile-gallery","projects","gallery")

def sha(data):
    return hashlib.sha256(data).hexdigest()

def verified(project):
    with project.open("rb") as f:
        magic,digest,_,n=HEADER.unpack(f.read(HEADER.size))
        assert magic==b"CORESI01" and n<1024**2
        manifest=f.read(n)
        assert sha(manifest)==digest.decode()
        m=json.loads(manifest)
        assert m["kind"]=="image-v1"
        assets={}
        for key,size in m["files"]:
            assert 0<size<=268*1024**2
            data=f.read(size)
            assert sha(data)==key
            with Image.open(io.BytesIO(data),formats=["PNG"]) as im:
                im.load()
            assets[key]=data
        assert not f.read(1)
    return m["project"],assets

def run(root,output):
    src=root/"pilot1"
    r=json.loads((src/"receipt.json").read_bytes())
    assert r["logout"] and r["final_state"]=="TERMINATED" and not r["open_usage_usd"] and r["recovered"]
    assert r["signed"] and not r["unexpected"] and r["launches"]==1
    for f in r["files"]:
        assert Path(f["name"]).name==f["name"]
        data=(src/f["name"]).read_bytes()
        assert len(data)==f["bytes"] and sha(data)==f["sha256"]
    assert (src/"recovered.png").read_bytes()==(src/"perfume-composite-native.png").read_bytes()
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    for name in ("Projects","Proofs","Interface","Recordings","Originals","Enhancements","Provenance"):
        (output/name).mkdir()
    for name in SCREENSHOTS:
        shutil.copyfile(src/(name+".png"),output/"Interface"/(name+".png"))
    for name in ("workspace-0.webm","workspace-1.webm"):
        shutil.copyfile(src/name,output/"Recordings"/name)
    for name in ("perfume-layers.csproject","product-native.zip","caribbean-pair.zip","alps.jpg"):
        shutil.copyfile(src/name,output/("Projects" if name.endswith("csproject") else "Originals")/name)
    for label,(title,base,index,note) in PROJECTS.items():
        doc,assets=verified(src/(label+".csproject"))
        original,result=doc["assets"][index],doc["assets"][-1]
        assert result["settings"]["factor"]==4 and result["settings"]["operation"]=="enhance"
        for key,filename in [(result["source"],base+".png"),(result["src"],label+"-4x.png")]:
            with Image.open(io.BytesIO(assets[key])) as a, Image.open(src/filename) as b:
                assert a.size==b.size
                assert not any(high for _,high in ImageChops.difference(a.convert("RGBA"),b.convert("RGBA")).getextrema())
        (output/"Originals"/(label+"-source.png")).write_bytes(assets[original["src"]])
        shutil.copyfile(src/(base+".png"),output/"Originals"/(label+"-before.png"))
        shutil.copyfile(src/(label+"-4x.png"),output/"Enhancements"/(label+"-4x.png"))
        shutil.copyfile(src/(label+".csproject"),output/"Projects"/(label+".csproject"))
        shutil.copyfile(src/(label+"-compare.png"),output/"Interface"/(label+"-compare.png"))
        for path in (root/"crops").glob(label+"*.png"):
            shutil.copyfile(path,output/"Proofs"/path.name)
        assert (output/"Proofs"/(label+".png")).exists()
        (output/"Provenance"/(label+".json")).write_text(json.dumps(
            dict(gpu=r["gpu"],rate=r["rate"],project=doc,review=note),indent=2,ensure_ascii=False)+"\n")
    (output/"Provenance"/"browser.json").write_text(json.dumps(r,indent=2)+"\n")
    (output/"Review.html").write_text(Path(__file__).with_name("review.html").read_text().replace(
        "/*PROJECTS*/{}",json.dumps(PROJECTS,ensure_ascii=False)))

def seal(output):
    paths=sorted(p for p in output.rglob("*") if p.is_file() and p.name!="SHA256SUMS")
    assert not any(p.is_symlink() or "private-capture" in p.parts for p in paths)
    manifest=output/"SHA256SUMS"
    manifest.write_text("".join(sha(p.read_bytes())+"  "+p.relative_to(output).as_posix()+"\n" for p in paths))
    path=output.with_suffix(".zip")
    with zipfile.ZipFile(path,"x",compression=zipfile.ZIP_STORED) as target:
        for p in [*paths,manifest]:
            target.write(p,p.relative_to(output.parent))
    with zipfile.ZipFile(path) as check:
        assert check.testzip() is None
    with path.open("rb") as f:
        print(path.name,path.stat().st_size,hashlib.file_digest(f,"sha256").hexdigest())

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--seal",action="store_true")
    args=parser.parse_args()
    if not __debug__:
        parser.error("Verification is required")
    os.umask(0o077)
    if args.seal:
        seal(args.output)
    else:
        run(args.root,args.output)
