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


ADAPTER_ARMS=("dual","step16")


def adapter_record(report):
    """Keep the one-branch adapter comparison separate from precision screening."""
    seeds=[31100,72103]
    require(report["adapter_outcome"]=="returned","Missing adapter results")
    runs=report["runs"]
    expected={f"{kind}-{seed}" for kind in ADAPTER_ARMS for seed in seeds}
    require(len(runs)==len(expected) and {r["name"] for r in runs}==expected,"Incomplete adapter pair")
    for seed in seeds:
        pair=[r for r in runs if r["seed"]==seed]
        require({r["name"] for r in pair}=={f"{kind}-{seed}" for kind in ADAPTER_ARMS} and
                len({r["initial"] for r in pair})==1,"Unmatched field")
    return dict(report,seeds=seeds,runs=[dict(run,diagnostic=False) for run in runs])


def prepare(folder,ffmpeg,weights,*,adapter=False):
    if adapter:
        from scripts.dual.results import audit
        record=adapter_record(audit(folder))
    else:
        record=gather(folder)
    return render(folder,ffmpeg,weights,record)


def render(folder,ffmpeg,weights,record):
    """Render a verified trial with the same crop and playout, independent of review design."""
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
        data=crop(source,native,ffmpeg,run["video"]["frames"],15,
                  exact_wan_clock=run["video"]["frames"]==17)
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
    count=len(paths)
    require(count in (2,3),"Expected a pair or precision triplet")
    argv=[str(ffmpeg),"-nostdin","-hide_banner","-loglevel","error","-n","-filter_complex_threads","2"]
    for p in paths:
        verify_video(p,30,30,[1920,1080])
        argv+=["-threads","2","-i",str(p)]
    chain="".join(f"[{i}:v]scale=960:540:flags=lanczos,setsar=1[v{i}];" for i in range(count))
    chain+="".join(f"[v{i}]" for i in range(count))+f"hstack=inputs={count}:shortest=1[out]"
    subprocess.run(argv+["-filter_complex",chain,"-map","[out]","-an","-map_metadata","-1","-c:v","libx264",
                   "-crf","10","-preset","fast","-threads","2","-pix_fmt","yuv420p","-movflags","+faststart",
                   str(target)],timeout=120,check=True)
    require(not verify_video(target,30,30,[960*count,540])["repeats"],"Repeated comparison frame")


def package(source,target):
    # Fixed timestamps inside the archive prevent order-of-generation clues.
    with zipfile.ZipFile(target,"x") as z:
        for path in sorted(source.rglob("*")):
            if path.is_file() and not path.is_symlink():
                info=zipfile.ZipInfo(path.relative_to(source).as_posix())
                z.writestr(info,path.read_bytes())
    with zipfile.ZipFile(target) as z:
        require(z.testzip() is None,"Damaged room")


def publish(folder,record,dest,ffmpeg,*,adapter=False):
    if dest.exists() or dest.is_symlink() or dest.with_suffix(".zip").exists():
        raise FileExistsError(dest)
    dest.mkdir(mode=0o700)
    original=folder/"Review"
    require(not original.resolve().is_relative_to(dest.resolve()),"Private receipts stay outside the blind room")
    key_path=original/"assignment.json"
    arms=ADAPTER_ARMS if adapter else ARMS
    codes="AB" if adapter else "ABC"
    if not key_path.exists():
        key={}
        for i,seed in enumerate(record["seeds"],1):
            order=list(arms)
            secrets.SystemRandom().shuffle(order)
            key[f"{i:02}"]=dict(seed=seed,codes=dict(zip(codes,order,strict=True)))
        write_new(key_path,json_bytes(key))
    key=json.loads(key_path.read_bytes())
    require([v["seed"] for v in key.values()]==record["seeds"],"Changed assignments")
    for number,case in key.items():
        require(number.isdigit() and set(case["codes"])==set(codes) and
                sorted(case["codes"].values())==sorted(arms),"Incomplete randomization")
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
        synchronized(sources,take/(codes+".mp4"),ffmpeg)
    template=Path(__file__).with_name("blind.html").read_text().replace("__CODES__",codes)
    write_new(dest/"index.html",template.replace("__GROUPS__",json.dumps(list(key))).replace("__ROOM__",record["receipt_sha256"][:12]).encode())
    hashes={str(p.relative_to(dest)):digest(p.read_bytes()) for p in sorted(dest.rglob("*")) if p.is_file()}
    write_new(dest/"SHA256SUMS","".join(f"{h}  {name}\n" for name,h in hashes.items()).encode())
    package(dest,dest.with_suffix(".zip"))


if __name__=="__main__":
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adapter",action="store_true",help="Audited paired Dual and publisher adapter trial")
    for name in ("folder","ffmpeg","weights","dest"):
        parser.add_argument(name,type=Path)
    a=parser.parse_args()
    record=prepare(a.folder,a.ffmpeg,a.weights,adapter=a.adapter)
    publish(a.folder,record,a.dest,a.ffmpeg,adapter=a.adapter)
