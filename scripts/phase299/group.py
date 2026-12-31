"""Private digital group tracking on the matched walk. Never change the source or synthesize a pose."""
import argparse
import json
from pathlib import Path

import av
import cv2
import numpy as np
from coresome import creator_media as media
from scripts.phase298.production import digest
from scripts.phase299.master import SIZE

# Three first-picture selections at one third resolution, in order from left to right.
SEEDS=((223,58),(320,67),(419,65))


def frames(path):
    with av.open(str(path)) as clip:
        v=clip.streams.video[0]
        if (v.width,v.height)!=SIZE or v.average_rate!=24 or not 48<=v.frames<=720:
            raise ValueError("Check clock and bounds")
        v.codec_context.thread_count=2
        for i,pic in enumerate(clip.decode(video=0)):
            if pic.pts*pic.time_base*24!=i:
                raise ValueError("Discontinuous picture clock")
            yield pic
        if i+1!=v.frames:
            raise ValueError("Partial source")


def match(ref,pic,previous):
    x,y,factor=previous
    cx,cy=round(x),round(y)
    left,top=max(cx-45,0),max(cy-45,0)
    area=pic[top:cy+45,left:cx+45]
    best=None
    for s in range(max(38,factor-4),min(72,factor+5),2):
        sample=cv2.resize(ref,(s,s),interpolation=cv2.INTER_AREA)
        if min(area.shape)<s:
            continue
        r=cv2.matchTemplate(area,sample,cv2.TM_CCOEFF_NORMED)
        _,score,_,(u,v)=cv2.minMaxLoc(r)
        if best is None or score>best[0]:
            def refine(a,b,c):
                den=2*b-a-c
                return float(np.clip(.5*(c-a)/den,-.5,.5)) if den>1e-6 else 0
            dx=refine(*r[v,u-1:u+2]) if 0<u<r.shape[1]-1 else 0
            dy=refine(*r[v-1:v+2,u]) if 0<v<r.shape[0]-1 else 0
            best=(score,(left+u+s/2+dx,top+v+s/2+dy,s))
    if not best or best[0]<.64 or np.hypot(x-best[1][0],y-best[1][1])>9:
        raise ValueError("Lost target or occlusion")
    return best


def observations(path):
    positions=[(x,y,60) for x,y in SEEDS]
    records=[]
    for i,frame in enumerate(frames(path)):
        image=frame.reformat(width=640,height=360,format="gray").to_ndarray()
        if not i:
            references=[image[y-30:y+30,x-30:x+30].copy() for x,y in SEEDS]
        pairs=[match(ref,image,prior) for ref,prior in zip(references,positions,strict=True)]
        positions=[p[1] for p in pairs]
        if min(np.diff([r[0] for r in positions]))<36:
            raise ValueError("Inspect subject crossing")
        records.append([list(r)+[p[0]] for r,p in zip(positions,pairs,strict=True)])
    return np.array(records)


def fit(obs):
    if obs.ndim!=3 or obs.shape[1:]!=(3,4) or not np.isfinite(obs).all():
        raise ValueError("Invalid group motion")
    span=obs[:,2,0]-obs[:,0,0]
    ratio=span/span[0]
    if np.min(ratio)<.67 or np.max(ratio)>1.12:
        raise ValueError("Group exceeds framing envelope")
    mid=(obs[:,0,0]+obs[:,2,0])*.5
    def steady(x):
        return cv2.GaussianBlur(x[:,None],(1,65),11,borderType=cv2.BORDER_REPLICATE)[:,0]
    # The faces and the space between them can change independently. Leave room
    # for the feet if the group compresses faster than the subjects recede.
    size=np.median(obs[:,:,2],axis=1)/60
    portion=np.maximum(.8,np.maximum(steady(ratio),steady(size)*.977))
    portion=np.minimum(portion,1)
    left=np.minimum(640*(1-portion),np.maximum(0,steady(mid)-320*portion))
    top=np.clip(steady(obs[:,0,1])-obs[0,0,1]*portion,0,360*(1-portion))
    return np.stack((steady(left),steady(top),steady(portion)),axis=1)


def grade(obs):
    span=obs[:,2,0]-obs[:,0,0]
    delta=abs((obs[:,2,0]+obs[:,0,0])*.5-320)
    return dict(center_px=round(3*float(np.median(delta)),3),
        span_fraction=round(float(np.median(abs(span/span[0]-1))),5),
        weakest_match=round(float(obs[:,:,3].min()),5),
        max_offset_px=round(float(np.max(delta))*3,2),
        last_distance_px=round(3*float(span[-1]),2))


def apply(rgb,window):
    x,y,portion=window
    if not (.8-1e-7<=portion<=1+1e-7 and min(x,y)>=-1e-6
            and x+640*portion<=640.000001 and y+360*portion<=360.000001):
        raise ValueError("Camera footprint crossed the source edge")
    matrix=np.array([[portion,0,3*x],[0,portion,3*y]])
    return cv2.warpAffine(rgb,matrix,SIZE,flags=cv2.INTER_LANCZOS4|cv2.WARP_INVERSE_MAP,
                          borderMode=cv2.BORDER_REFLECT_101)


def run(src,dest,plan=False):
    cv2.setNumThreads(1)
    evidence=json.loads(src.with_suffix(".json").read_bytes())
    parent=src.parent.parent/"HD"/src.name
    direct=json.loads(parent.with_suffix(".json").read_bytes())
    if (not direct["continuous_parent_chain"] or digest(src)!=evidence["sha256"]
            or digest(parent)!=direct["sha256"] or src.is_symlink()):
        raise ValueError("Unverified source")
    if parent!=src and (src.parent.name not in ("cadence","supported") or
            evidence["input_sha256"]!=direct["sha256"] or evidence["source_cuts"]!=direct["cuts"] or
            evidence["frames"]!=direct["frames"] or not evidence["interpolated_pictures"]):
        raise ValueError("Check timing treatment")
    obs=observations(src)
    path=fit(obs)
    projected=obs.copy()
    projected[:,:,:2]=(obs[:,:,:2]-path[:,None,:2])/path[:,None,2:3]
    report=dict(source=evidence["sha256"],seeds=SEEDS,before=grade(obs),predicted=grade(projected),
        window=path.round(4).tolist(),max_zoom=round(1./float(min(path[:,2])),4),
        operation="Measured digital group crop. No new geometry.",visual_review_required=True)
    if parent!=src:
        report.update(original=direct["sha256"],timing=src.parent.name,
                      interpolated_pictures=evidence["interpolated_pictures"],
                      operation="Local motion interpolation at the join and digital group crop.")
    print(src.name,len(obs),report["before"],report["predicted"],report["max_zoom"],flush=True)
    if plan:
        return
    if dest.exists() or dest.with_suffix(".json").exists():
        raise ValueError("Choose a fresh treatment")
    dest.parent.mkdir(parents=True,exist_ok=True)
    def stream():
        for f,window in zip(frames(src),path,strict=True):
            rgb=apply(f.to_ndarray(format="rgb24"),window)
            yield av.VideoFrame.from_ndarray(rgb,format="rgb24").reformat(format="yuv420p")
    report.update(media.encode_mp4([],dest,SIZE,24,lambda:None,
        edit=dict(crf=14,max_mbps=35,provenance="Coresome | measured digital tracking | private"),
        composition=(len(obs),stream())))
    after=observations(dest)
    if len(after)!=len(obs):
        raise ValueError("Lost frames")
    report.update(sha256=digest(dest),after=grade(after))
    report["geometry_pass"]=bool(report["max_zoom"]<=1.25 and all(
        report["after"][k]*2<=report["before"][k] for k in ("center_px","span_fraction")))
    dest.with_suffix(".json").write_text(json.dumps(report,indent=2)+"\n")
    print(dest.name,report["after"],report["geometry_pass"],flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path)
    p.add_argument("target",type=Path)
    p.add_argument("--plan",action="store_true")
    args=p.parse_args()
    run(args.source,args.target,args.plan)
