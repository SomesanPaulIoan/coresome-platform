"""Private full-raster conform. Keep the unmodified model output and a verified HD viewing copy."""
import argparse
import json
from pathlib import Path
import re
import av
import numpy as np
from coresome import creator_media as media
from scripts.phase298.production import digest
from scripts.phase299.measure import direct

SIZE=(1920,1080)


def verified(root, reference):
    if not re.fullmatch(r"rig[124]-(first|long|seam|extend|session|coverage)/[a-z0-9-]+", reference):
        raise ValueError("Choose an internal take")
    src=root/(reference+".mp4")
    r=json.loads((src.parent/"trial.json").read_bytes())
    if not r["mining_restored"] or not r["storage_released"] or r["closed_intervals"]!=1 or src.is_symlink():
        raise ValueError("Missing recovery evidence")
    shot,=[s for b in r["batches"] for s in b["shots"] if s["output"]==src.name]
    interval=direct(r,shot)
    if digest(src)!=shot["sha256"]:
        raise ValueError("Master hash changed")
    return src,shot,interval


def conform(root, references, target, *, chain=False):
    if target.exists() or not (1<=len(references)<=8) or chain and len(references)<2:
        raise ValueError("Use a new delivery and valid references")
    inputs=[]
    cuts=[]
    length=0
    for i,reference in enumerate(references):
        src,shot,(a,b)=verified(root,reference)
        if chain and not i:
            if a!=0:
                raise ValueError("Start a chain at the original parent")
            a,b=a+1,b+1
        if chain and i:
            report=json.loads((src.parent/"trial.json").read_bytes())
            history=report["input_sha256"].get(shot["source"]) or report["artifacts"].get(shot["source"])
            if not a or shot["source"]!=inputs[-1].name or history!=cuts[-1]["sha256"]:
                raise ValueError("Incorrect continuation parent")
        inputs.append(src)
        cuts.append(dict(take=reference,sha256=shot["sha256"],start=a,stop=b,at=length))
        length+=b-a

    def stream(checkpoints):
        for path,cut in zip(inputs,cuts,strict=True):
            with av.open(str(path)) as clip:
                v=clip.streams.video[0]
                v.codec_context.thread_count=2
                if v.average_rate!=24 or (v.width,v.height)!=(1920,1088) or v.frames<cut["stop"]:
                    raise ValueError("Unexpected grid")
                for i,frame in enumerate(clip.decode(video=0)):
                    if frame.pts*frame.time_base*24!=i:
                        raise ValueError("Unexpected input clock")
                    if i>=cut["stop"]:
                        break
                    if i>=cut["start"]:
                        # Keep every selected luma and chroma sample at its
                        # original location. Four rows at each edge, no resize.
                        planes=frame.to_ndarray(format="yuv420p")
                        y=planes[:1088][4:-4]
                        u,v=planes[1088:].reshape(2,544,960)[:,2:-2]
                        pixels=np.concatenate([y,u.reshape(270,1920),v.reshape(270,1920)])
                        if i in (cut["start"],cut["stop"]-1):
                            checkpoints[cut["at"]+i-cut["start"]]=y.copy()
                        yield av.VideoFrame.from_ndarray(pixels,format="yuv420p")
    target.parent.mkdir(exist_ok=True,parents=True)
    checkpoints={}
    result=media.encode_mp4([],target,SIZE,24,lambda:None,
        edit=dict(crf=15,max_mbps=35,provenance="Coresome | internal direct grid 1920x1088 | crop y=4 | 24 fps"),
        composition=(length,stream(checkpoints)))
    errors={}
    with av.open(str(target)) as delivery:
        v=delivery.streams.video[0]
        v.codec_context.thread_count=2
        if v.frames!=length or v.average_rate!=24 or (v.width,v.height)!=SIZE:
            raise ValueError("Unexpected output grid")
        for i,frame in enumerate(delivery.decode(video=0)):
            if frame.pts*frame.time_base*24!=i:
                raise ValueError("Unexpected output clock")
            if i in checkpoints:
                y=frame.to_ndarray(format="yuv420p")[:1080]
                errors[i]=round(float(np.abs(y.astype(np.int16)-checkpoints[i]).mean()),4)
    if i+1!=length or errors.keys()!=checkpoints.keys() or max(errors.values())>=5:
        raise ValueError("Check delivered endpoints")
    result.update(cuts=cuts,sha256=digest(target),crop=[0,4,*SIZE],endpoint_luma_mae=errors,continuous_parent_chain=chain)
    target.with_suffix(".json").write_text(json.dumps(result,indent=2)+"\n")
    print(target.name,result["frames"],max(errors.values()),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("target",type=Path)
    p.add_argument("references",nargs="+")
    p.add_argument("--chain",action="store_true")
    args=p.parse_args()
    conform(args.root,args.references,args.target,chain=args.chain)
