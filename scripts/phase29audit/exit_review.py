"""Frame-complete exit diagnostics for the three-color beach trajectory. No identity matching."""
import argparse
from collections import Counter
import json
from pathlib import Path

import av
import cv2
import numpy as np

from scripts.phase2912.quality import digest
from scripts.phase29audit.cases import read
from scripts.phase29audit.performance import POSE,MODEL,describe,visible_boxes

COLORS=("green","white","burgundy")


def wardrobe(image,body):
    """Sample inside, not around, the shoulder/hip quadrilateral. Abstain on weak evidence."""
    points=np.array(body["joints"])[[5,6,12,11]]
    if np.min(points[:,2])<.40:
        return None
    xy=points[:,:2]
    xy=xy*.63+xy.mean(axis=0)*.37
    area=np.zeros(image.shape[:2],dtype="uint8")
    cv2.fillConvexPoly(area,cv2.convexHull(xy.round().astype(np.int32)),255)
    if np.count_nonzero(area)<80:
        return None
    h,s,v=image[area>0].T
    masks=((h>35)&(h<101)&(s>57), (s<60)&(v>140), ((h>155)|(h<8))&(s>70)&(v<208))
    scores=[m.mean() for m in masks]
    return COLORS[int(np.argmax(scores))] if max(scores)>.50 else None


def spans(values):
    runs=[]
    for i,x in enumerate(values):
        if not i or x!=runs[-1][-1]:
            runs.append([i,i,x])
        else:
            runs[-1][1]=i
    return runs


def examine(rows,fps):
    """Fixed 0–10 s walk, 10–15 s turn, 15–25 s exit, final five seconds clear."""
    if len(rows)!=fps*30:
        raise ValueError("Expected complete scene")
    count=[len(r["bodies"]) for r in rows]
    flags=[]
    for i,(before,after) in enumerate(zip(count,count[1:]),1):
        if after>before:
            flags.append([i,"appearance"])
        if after<before:
            if i<fps*10:
                flags.append([i,"early loss"])
            if before-after>1:
                flags.append([i,"multiple losses"])
            # Leftmost visible box should intersect or approach the left edge before departure.
            x=min(b["box"][0] for b in rows[i-1]["bodies"])
            if x>640*.05:
                flags.append([i,"loss away from left border"])
    visible=[i for i,n in enumerate(count) if n]
    tail=len(rows)-1-visible[-1] if visible else len(rows)
    windows=[]
    for i in range(0,len(rows),5*fps):
        group=rows[i:i+5*fps]
        detail=describe(group,fps)
        expected=[r["color"] for r in group if len(r["bodies"])==3]
        windows.append(dict(start=i,counts=detail["bodies"],face_counts=detail["faces"],
            complete_color_matches=sum(tuple(c)==COLORS for c in expected),
            uncertain_color_frames=sum(None in c for c in expected),
            conflicting_color_frames=sum(any(tag and tag!=e for tag,e in zip(c,COLORS,strict=True)) for c in expected),
            changes=[[p+i for p in t["changes"]] for t in detail["tracks"]],
            ankle_correlations=detail["ankle_correlations"]))
    return dict(body_runs=spans(count),unexpected_start=[i for i,n in enumerate(count[:10*fps]) if n!=3],
                extras=[i for i,n in enumerate(count) if n>3],
                final_visible=sum(n>0 for n in count[-5*fps:]),empty_tail_frames=tail,
                empty_tail_face_hits=sum(r["faces"]>0 for r in rows[-tail:]) if tail else 0,
                count_events=flags,windows=windows)


def measure(clip,folder):
    evidence=folder.parent/"Motion"/(clip.parent.name+"-"+clip.stem+".json")
    pose=read(evidence)
    joins=read(clip.with_suffix(".json"))
    fps=15 if clip.name=="scene.mp4" else 24
    if (pose["body"]!=POSE or pose["face"]!=MODEL or pose["fps"]!=fps or pose["frames"]!=30*fps
            or pose["sha256"]!=joins["sha256"] or digest(clip)!=pose["sha256"]):
        raise ValueError("Evidence mismatch")
    rows=pose["observations"]
    cv2.setNumThreads(1)
    with av.open(str(clip)) as movie:
        v,=movie.streams.video
        rows=[visible_boxes(r,v.width,v.height) for r in rows]
        for i,(row,pic) in enumerate(zip(rows,movie.decode(video=0),strict=True)):
            assert row["frame"]==i and pic.pts*pic.time_base*fps==i
            hsv=cv2.cvtColor(pic.reformat(width=640,height=int(pic.height*640/pic.width),format="bgr24").to_ndarray(),cv2.COLOR_BGR2HSV)
            row["color"]=[wardrobe(hsv,b) for b in row["bodies"]]
    result=examine(rows,fps)
    result.update(source=pose["source"],sha256=pose["sha256"],pose_digest=digest(evidence),
        garment_runs=spans([r["color"] for r in rows]),joins=joins["inspect"],
        padding_exclusions=[dict(frame=i,box=b["box"]) for i,r in enumerate(rows) for b in r["outside_picture"]],
        note="Inclusive frame intervals. Torso color in left-to-right order, unknown on low confidence. Counts and exits need visual inspection. No positive identity or quality decision.")
    folder.mkdir(exist_ok=True)
    key=clip.parent.name if fps==15 else clip.stem
    (folder/(key+".json")).write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(clip.stem,"counts",Counter(len(r["bodies"]) for r in rows),"last five visible",result["final_visible"],
          "clear at end",result["empty_tail_frames"],"flags",len(result["count_events"]))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("videos",nargs="+",type=Path)
    for clip in p.parse_args().videos:
        measure(clip,clip.parent.parent/"Exits")
