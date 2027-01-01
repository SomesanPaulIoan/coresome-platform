"""One-second native and 30 fps screening copies. Keep assignments and raw experiment logs outside the package."""
import argparse
import json
import os
from pathlib import Path
import secrets
import subprocess
import time
import zipfile

from scripts.phase30.aperture import crop
from scripts.phase30.playout import encode,inspect,model
from scripts.phase30.verify import verify_video
from scripts.phase30.safepoint import digest,write_new,json_bytes
from scripts.phase30profile.receipts import gather,ARMS,require


def prepare(folder,ffmpeg,weights):
    record=gather(folder)
    dest=folder/"Review"
    dest.mkdir(exist_ok=True,mode=0o700)
    backend=None
    for run in record["runs"]:
        if run["diagnostic"]:
            continue
        key=run["name"]
        source=folder/(key+".mp4")
        native=dest/(key+"-native.mp4")
        final=dest/(key+"-play.mp4")
        receipt=dest/(key+".json")
        if receipt.exists():
            previous=json.loads(receipt.read_bytes())
            require(previous["native"]["source_sha256"]==run["video"]["sha256"] and
                    previous["native"]["sha256"]==digest(native.read_bytes()) and
                    previous["playback"]["video"]["sha256"]==digest(final.read_bytes()),"Changed presentation")
            continue
        data=crop(source,native,ffmpeg,run["video"]["frames"],15)
        require(data["source_sha256"]==run["video"]["sha256"],"Wrong native clip")
        if backend is None:
            backend=model(weights)
        start=time.monotonic()
        encode(native,final,15,None,backend,"symmetric")
        elapsed=time.monotonic()-start
        result=inspect(native,final,15,None)
        write_new(receipt,json_bytes(dict(native=data,playback=result,elapsed_s=elapsed,source_fps=15,
                    display_fps=30,method="RIFE 4.26 symmetric FP32 CPU",rate_scale=2,spatial_scale=1)))
    if not (dest/"verified.json").exists():
        write_new(dest/"verified.json",json_bytes(record))
    return record


def synchronized(paths,target,ffmpeg):
    argv=[str(ffmpeg),"-nostdin","-hide_banner","-loglevel","error","-n","-filter_complex_threads","2"]
    for p in paths:
        verify_video(p,30,30,[1920,1080])
        argv+=["-threads","2","-i",str(p)]
    chain="".join(f"[{i}:v]scale=960:540:flags=lanczos,setsar=1[v{i}];" for i in range(3))
    chain+="[v0][v1][v2]hstack=inputs=3:shortest=1[out]"
    subprocess.run(argv+["-filter_complex",chain,"-map","[out]","-an","-map_metadata","-1","-c:v","libx264",
                   "-crf","10","-preset","fast","-threads","2","-pix_fmt","yuv420p","-movflags","+faststart",
                   str(target)],timeout=120,check=True)
    require(not verify_video(target,30,30,[2880,540])["repeats"],"Repeated comparison frame")


def package(source,target):
    # Fixed timestamps inside the archive prevent order-of-generation clues.
    with zipfile.ZipFile(target,"x") as z:
        for path in sorted(source.rglob("*")):
            if path.is_file() and not path.is_symlink():
                info=zipfile.ZipInfo(path.relative_to(source).as_posix())
                z.writestr(info,path.read_bytes())
    with zipfile.ZipFile(target) as z:
        require(z.testzip() is None,"Damaged room")


def publish(folder,record,dest,ffmpeg):
    if dest.exists() or dest.is_symlink() or dest.with_suffix(".zip").exists():
        raise FileExistsError(dest)
    dest.mkdir(mode=0o700)
    original=folder/"Review"
    require(not original.resolve().is_relative_to(dest.resolve()),"Private receipts stay outside the blind room")
    key_path=original/"assignment.json"
    codes=list("ABC")
    if not key_path.exists():
        key={}
        for i,seed in enumerate(record["seeds"],1):
            order=list(ARMS)
            secrets.SystemRandom().shuffle(order)
            key[f"{i:02}"]=dict(seed=seed,codes=dict(zip(codes,order,strict=True)))
        write_new(key_path,json_bytes(key))
    key=json.loads(key_path.read_bytes())
    require([v["seed"] for v in key.values()]==record["seeds"],"Changed assignments")
    for number,case in key.items():
        require(number.isdigit() and sorted(case["codes"].values())==sorted(ARMS),"Incomplete randomization")
        take=dest/number
        take.mkdir()
        sources=[]
        for code in codes:
            stem=case["codes"][code]+"-"+str(case["seed"])
            meta=json.loads((original/(stem+".json")).read_bytes())
            for label,sha in (("native",meta["native"]["sha256"]),("play",meta["playback"]["video"]["sha256"])):
                source=original/(stem+"-"+label+".mp4")
                data=source.read_bytes()
                require(sha==digest(data),"Changed master")
                copy=take/(code+"-"+label+".mp4")
                write_new(copy,data)
                if label=="play":
                    sources.append(copy)
        synchronized(sources,take/"ABC.mp4",ffmpeg)
    template=Path(__file__).with_name("blind.html").read_text()
    write_new(dest/"index.html",template.replace("__GROUPS__",json.dumps(list(key))).replace("__ROOM__",record["receipt_sha256"][:12]).encode())
    hashes={str(p.relative_to(dest)):digest(p.read_bytes()) for p in sorted(dest.rglob("*")) if p.is_file()}
    write_new(dest/"SHA256SUMS","".join(f"{h}  {name}\n" for name,h in hashes.items()).encode())
    package(dest,dest.with_suffix(".zip"))


if __name__=="__main__":
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("folder","ffmpeg","weights","dest"):
        parser.add_argument(name,type=Path)
    a=parser.parse_args()
    record=prepare(a.folder,a.ffmpeg,a.weights)
    publish(a.folder,record,a.dest,a.ffmpeg)
