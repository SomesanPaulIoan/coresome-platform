"""Frame-complete movement observations. Diagnostic only, no identification or face templates."""
from collections import Counter
import argparse
import json
from pathlib import Path

import av
import cv2
import numpy as np

from scripts.phase2912.cast import MODEL
from scripts.phase2912.quality import digest

POSE="5100a6db7bc18b16377c7761b9b796bd0cc5093660f7fcd181d3b4465b17ae44"


def visible_boxes(row,width,height):
    """Network input has right/bottom padding. Keep even a partial intersection at an exit."""
    scale=640/max(width,height)
    w,h=int(width*scale),int(height*scale)
    kept=[]
    outside=list(row.get("outside_picture",[]))
    for body in row["bodies"]:
        l,t,r,b=body["box"][:4]
        if min(w,r)>max(0,l) and min(h,b)>max(0,t):
            kept.append(body)
        else:
            outside.append(body)
    return dict(row,bodies=kept,outside_picture=outside)


class Detector:
    def __init__(self,body,face):
        import onnxruntime as rt
        if digest(body)!=POSE or digest(face)!=MODEL:
            raise ValueError("Unrecognized model")
        opts=rt.SessionOptions()
        opts.inter_op_num_threads=1
        opts.intra_op_num_threads=3
        self.pose=rt.InferenceSession(str(body),opts,providers=["CPUExecutionProvider"])
        self.face=cv2.FaceDetectorYN.create(str(face),"",(960,544),.62,.30,80)

    def detect(self,image):
        h,w=image.shape[:2]
        r=640/max(w,h)
        tensor=np.full((640,640,3),114,dtype=np.float32)
        tensor[:int(h*r),:int(w*r)]=cv2.resize(image,(int(w*r),int(h*r)))
        boxes,points=self.pose.run(["dets","keypoints"],{"input":tensor.transpose(2,0,1)[None]})
        subjects=[]
        for box,pose in zip(boxes[0],points[0],strict=True):
            if box[4]<.45:
                continue
            subject=dict(box=box.round(3).tolist(),joints=pose.round(3).tolist())
            subjects.append(subject)
        subjects.sort(key=lambda t:sum(t["box"][0:3:2]))
        _,faces=self.face.detect(cv2.resize(image,(960,544)))
        return subjects,0 if faces is None else len(faces)


def sequence(values,fps):
    """Hysteresis in normalized image coordinates. Break tracks across coverage gaps."""
    signs=[]
    last=0
    last_frame=None
    for i,x in enumerate(values):
        if x is None:
            continue
        if last_frame is not None and (i-last_frame)/fps>.20:
            last=0
        last_frame=i
        sign=1 if x>.023 else -1 if x<-.023 else 0
        if sign and last!=sign:
            if last:
                signs.append(i)
            last=sign
    return signs


def describe(rows,fps):
    signals=[[] for _ in range(3)]
    span=[[] for _ in range(3)]
    wrist=[[] for _ in range(3)]
    jumps=[]
    last={}
    for i,r in enumerate(rows):
        if len(r["bodies"])!=3:
            for track in signals:
                track.append(None)
            last.clear()
            continue
        for slot,person in enumerate(r["bodies"]):
            pts=np.array(person["joints"])
            h=person["box"][3]-person["box"][1]
            def visible(*joints):
                return h>50 and all(pts[j,2]>=.40 for j in joints)
            if visible(15,16):
                signals[slot].append(round(float((pts[15,1]-pts[16,1])/h),5))
            else:
                signals[slot].append(None)
            if h>50:
                span[slot].append(h)
            if visible(9,10,11,12):
                wrist[slot].append(float((pts[9,1]-pts[10,1])/h))
            for a,b in ((5,7),(6,8),(7,9),(8,10),(11,13),(12,14),(13,15),(14,16)):
                key=slot,a,b
                if visible(a,b):
                    size=float(np.linalg.norm(pts[a,:2]-pts[b,:2])/h)
                    if key in last and abs(size-last[key])>.10:
                        jumps.append([i,slot,a,b])
                    last[key]=size
                else:
                    last.pop(key,None)
    def spread(vals):
        x=[v for v in vals if v is not None]
        if len(x)<4:
            return None
        a,b=np.percentile(x,[10,90])
        return round(float(b-a),5)
    tracks=[dict(ankle_coverage=sum(v is not None for v in s),vertical_spread=spread(s),
                 changes=sequence(s,fps),wrist_spread=spread(w),height_spread=spread(h))
            for s,w,h in zip(signals,wrist,span,strict=True)]
    correlations=[]
    for a,b in ((0,1),(1,2),(0,2)):
        overlap=np.array([(x,y) for x,y in zip(signals[a],signals[b],strict=True) if x is not None and y is not None])
        correlations.append(round(float(np.corrcoef(overlap.T)[0,1]),4)
            if len(overlap)>=fps and min(np.std(overlap,axis=0))>.005 else None)
    return dict(tracks=tracks,ankle_correlations=correlations,limb_jump_cursors=jumps,
                bodies=dict(Counter(len(f["bodies"]) for f in rows)),faces=dict(Counter(f["faces"] for f in rows)),
                unexpected_counts=[n for n,f in enumerate(rows) if len(f["bodies"])!=3 or f["faces"]>3],
                exact_duplicates=[n for n,f in enumerate(rows) if f["identical"]],
                dark=[n for n,f in enumerate(rows) if f["luma"]<6])


def measure(path,detector,folder):
    rows=[]
    previous=None
    with av.open(str(path)) as clip:
        v,=clip.streams.video
        v.codec_context.thread_count=2
        fps=float(v.average_rate)
        for i,pic in enumerate(clip.decode(video=0)):
            assert i==pic.pts*pic.time_base*v.average_rate
            img=pic.to_ndarray(format="bgr24")
            subjects,faces=detector.detect(img)
            grey=cv2.cvtColor(img,cv2.COLOR_BGR2GRAY)
            row=dict(frame=i,faces=faces,bodies=subjects,luma=round(float(grey.mean()),3),
                     identical=previous is not None and np.array_equal(previous,grey))
            rows.append(visible_boxes(row,pic.width,pic.height))
            previous=grey
        assert len(rows)==v.frames
    stats=describe(rows,fps)
    result=dict(source=path.parent.name+"/"+path.name,sha256=digest(path),fps=fps,frames=len(rows),
                body=POSE,face=MODEL,summary=stats,observations=rows,
                note="Frame pointers only. Left-to-right slots do not prove identity. Joint lengths vary under foreshortening. Check all occlusions and contact by eye.")
    name=path.parent.name+"-"+path.stem+".json"
    (folder/name).write_text(json.dumps(result,allow_nan=False)+"\n")
    print(name,stats["bodies"],stats["faces"],[len(t["changes"]) for t in stats["tracks"]],stats["ankle_correlations"],flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("body","face","output"):
        p.add_argument(key,type=Path)
    p.add_argument("videos",nargs="+",type=Path)
    a=p.parse_args()
    cv2.setNumThreads(1)
    detector=Detector(a.body,a.face)
    a.output.mkdir(exist_ok=True,parents=True)
    for path in a.videos:
        measure(path,detector,a.output)
